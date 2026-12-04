/* Native mbedTLS regression probe, not ESP32 heap/transport emulation. */
#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "mbedtls/platform.h"
#include "mbedtls/ssl.h"
#include "mbedtls/net_sockets.h"
#include "mbedtls/entropy.h"
#include "mbedtls/ctr_drbg.h"

typedef union { max_align_t alignment; size_t bytes; } Header;
static size_t used, peak, limit = SIZE_MAX;
static void *tracked_calloc(size_t count, size_t size) {
    if (size && count > (SIZE_MAX - sizeof(Header)) / size) return NULL;
    size_t bytes = count * size;
    if (bytes > limit - used) return NULL;
    Header *p = calloc(1, sizeof(Header) + bytes);
    if (!p) return NULL;
    p->bytes = bytes;
    used += bytes;
    if (used > peak) peak = used;
    return p + 1;
}
static void tracked_free(void *ptr) {
    if (!ptr) return;
    Header *p = (Header *)ptr - 1;
    assert(used >= p->bytes);
    used -= p->bytes;
    free(p);
}
static void must(int rc, const char *stage) {
    if (rc) { fprintf(stderr, "%s: -0x%04x\n", stage, -rc); exit(1); }
}

static void setup_probe(void) {
    mbedtls_ssl_config cfg;
    mbedtls_ssl_context ssl[2];
    mbedtls_ssl_config_init(&cfg);
    must(mbedtls_ssl_config_defaults(&cfg, MBEDTLS_SSL_IS_CLIENT,
                                   MBEDTLS_SSL_TRANSPORT_STREAM,
                                   MBEDTLS_SSL_PRESET_DEFAULT), "config");
    for (int i = 0; i < 2; ++i) mbedtls_ssl_init(&ssl[i]);
    int first = mbedtls_ssl_setup(&ssl[0], &cfg);
    size_t one = used;
    int second = first ? first : mbedtls_ssl_setup(&ssl[1], &cfg);
    size_t two = used;
    for (int i = 0; i < 2; ++i) mbedtls_ssl_free(&ssl[i]);
    mbedtls_ssl_config_free(&cfg);
    assert(used == 0);
    printf("{\"firstRc\":%d,\"secondRc\":%d,\"oneBytes\":%zu,"
           "\"twoBytes\":%zu,\"peakBytes\":%zu,\"remainingBytes\":%zu}\n",
           first, second, one, two, peak, used);
}

static void transfer_probe(const char *ca_file, const char *port) {
    mbedtls_ssl_config cfg;
    mbedtls_x509_crt ca;
    mbedtls_entropy_context entropy;
    mbedtls_ctr_drbg_context rng;
    mbedtls_ssl_config_init(&cfg);
    mbedtls_x509_crt_init(&ca);
    mbedtls_entropy_init(&entropy);
    mbedtls_ctr_drbg_init(&rng);
    must(mbedtls_ctr_drbg_seed(&rng, mbedtls_entropy_func, &entropy,
                              (const unsigned char *)"ag-memory-test", 14), "rng");
    must(mbedtls_x509_crt_parse_file(&ca, ca_file), "ca");
    must(mbedtls_ssl_config_defaults(&cfg, MBEDTLS_SSL_IS_CLIENT,
                                   MBEDTLS_SSL_TRANSPORT_STREAM,
                                   MBEDTLS_SSL_PRESET_DEFAULT), "config");
    mbedtls_ssl_conf_authmode(&cfg, MBEDTLS_SSL_VERIFY_REQUIRED);
    mbedtls_ssl_conf_ca_chain(&cfg, &ca, NULL);
    mbedtls_ssl_conf_rng(&cfg, mbedtls_ctr_drbg_random, &rng);
    mbedtls_ssl_conf_read_timeout(&cfg, 5000);
    mbedtls_ssl_conf_min_version(&cfg, MBEDTLS_SSL_MAJOR_VERSION_3,
                                MBEDTLS_SSL_MINOR_VERSION_3);
    mbedtls_ssl_conf_max_version(&cfg, MBEDTLS_SSL_MAJOR_VERSION_3,
                                MBEDTLS_SSL_MINOR_VERSION_3);
    size_t idle = used, warmed_idle = used;
    int writes = 0;
    for (int round = 0; round < 2; ++round) {
        mbedtls_ssl_context ssl[2];
        mbedtls_net_context net[2];
        for (int i = 0; i < 2; ++i) {
            mbedtls_ssl_init(&ssl[i]);
            mbedtls_net_init(&net[i]);
            must(mbedtls_ssl_setup(&ssl[i], &cfg), "setup");
            must(mbedtls_ssl_set_hostname(&ssl[i], "mqtt-test.invalid"), "hostname");
            must(mbedtls_net_connect(&net[i], "127.0.0.1", port, MBEDTLS_NET_PROTO_TCP), "connect");
            mbedtls_ssl_set_bio(&ssl[i], &net[i], mbedtls_net_send,
                                mbedtls_net_recv, mbedtls_net_recv_timeout);
            must(mbedtls_ssl_handshake(&ssl[i]), "handshake");
            assert(mbedtls_ssl_get_verify_result(&ssl[i]) == 0);
        }
        /* Keep both authenticated connections alive while transferring records. */
        for (int i = 0; i < 2; ++i) {
            unsigned char tx[9216], rx[16384];
            memset(tx, 'A' + i, sizeof(tx));
            size_t sent = 0, got = 0;
            while (sent < sizeof(tx)) {
                int n = mbedtls_ssl_write(&ssl[i], tx + sent, sizeof(tx) - sent);
                if (n <= 0) must(n ? n : -1, "write");
                sent += (size_t)n; ++writes;
            }
            while (got < sizeof(rx)) {
                int n = mbedtls_ssl_read(&ssl[i], rx + got, sizeof(rx) - got);
                if (n <= 0) must(n ? n : -1, "read");
                got += (size_t)n;
            }
            for (size_t j = 0; j < sizeof(rx); ++j) assert(rx[j] == 'Z');
        }
        for (int i = 0; i < 2; ++i) {
            mbedtls_ssl_close_notify(&ssl[i]);
            mbedtls_net_free(&net[i]);
            mbedtls_ssl_free(&ssl[i]);
        }
        /* Certificate verification may cache RSA arithmetic in the shared CA.
         * Check steady-state reuse, then require all bytes freed with the CA. */
        if (round == 0) warmed_idle = used;
        else assert(used == warmed_idle);
    }
    mbedtls_ssl_config_free(&cfg);
    mbedtls_x509_crt_free(&ca);
    mbedtls_ctr_drbg_free(&rng);
    mbedtls_entropy_free(&entropy);
    assert(used == 0);
    printf("{\"authenticatedConnections\":4,\"concurrentConnections\":2,"
           "\"reconnectRounds\":2,\"writeCalls\":%d,\"receiveBytesPerConnection\":16384,"
           "\"sendBytesPerConnection\":9216,\"peakBytes\":%zu,"
           "\"sharedCaWarmupBytes\":%zu,\"remainingBytes\":0}\n", writes, peak, warmed_idle - idle);
}

int main(int argc, char **argv) {
    must(mbedtls_platform_set_calloc_free(tracked_calloc, tracked_free), "allocator");
    if (argc == 2) { limit = (size_t)strtoull(argv[1], NULL, 10); setup_probe(); }
    else if (argc == 3) transfer_probe(argv[1], argv[2]);
    else return 2;
    return 0;
}

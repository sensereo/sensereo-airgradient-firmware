#pragma once
#ifdef ESP32
#include <Arduino.h>
#include "esp_heap_caps.h"
#include "sdkconfig.h"
#if !defined(CONFIG_MBEDTLS_ASYMMETRIC_CONTENT_LEN) || \
    CONFIG_MBEDTLS_SSL_IN_CONTENT_LEN != 16384 || \
    CONFIG_MBEDTLS_SSL_OUT_CONTENT_LEN != 4096
#error "tls3 requires TLS receive/transmit buffers of 16384/4096 bytes"
#endif

// Fixed stage names only. No URI, credentials, payload, or dynamic String allocation.
// Samples are diagnostic snapshots, not an atomic measurement of all concurrent tasks.
inline void agTlsHeapLog(const char *stage) {
  const uint32_t caps = MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT;
  Serial.printf("[TlsHeap] %s free=%u largest=%u minimum=%u\n", stage,
                (unsigned)heap_caps_get_free_size(caps),
                (unsigned)heap_caps_get_largest_free_block(caps),
                (unsigned)heap_caps_get_minimum_free_size(caps));
}
#else
inline void agTlsHeapLog(const char *) {}
#endif

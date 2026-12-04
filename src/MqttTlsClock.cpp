#ifdef ESP32
#include "MqttTlsClock.h"
#include <Arduino.h>
#include <atomic>
#include "esp_sntp.h"
#include "sdkconfig.h"

#if !defined(CONFIG_MBEDTLS_HAVE_TIME_DATE) || !CONFIG_MBEDTLS_HAVE_TIME_DATE
#error "MQTT TLS requires mbedTLS built with certificate date verification"
#endif
#if defined(CONFIG_ESP_TLS_INSECURE) || defined(CONFIG_ESP_TLS_SKIP_SERVER_CERT_VERIFY)
#error "Insecure TLS builds are not supported"
#endif

static std::atomic<bool> clockSynchronized{false};
static std::atomic<bool> clockStarted{false};

bool mqttTlsClockReady() {
  if (!clockStarted.exchange(true)) {
    sntp_set_time_sync_notification_cb([](struct timeval *) {
      clockSynchronized.store(true);
    });
    configTime(0, 0, "time.cloudflare.com", "pool.ntp.org", "time.google.com");
  }
  return mqttTlsClockAcceptable(clockSynchronized.load(), time(nullptr));
}
#endif

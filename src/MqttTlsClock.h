#pragma once
#include <time.h>

// Reject an uninitialized or reset clock. Certificate validity is checked by mbedTLS.
inline bool mqttTlsClockAcceptable(bool synchronized, time_t now) {
  return synchronized && now >= 1767225600; // 2026-01-01 UTC
}
bool mqttTlsClockReady();

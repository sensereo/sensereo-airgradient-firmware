#!/usr/bin/env python3
"""Host checks for the patched AirGradient clock gate; never accesses hardware."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Patched AirGradient source root")
    args = parser.parse_args()
    source = args.source.resolve() / "src"
    if not (source / "MqttTlsClock.cpp").is_file():
        parser.error("source does not contain the TLS clock patch")
    with tempfile.TemporaryDirectory(prefix="airgradient-clock-") as temp:
        work = Path(temp)
        (work / "Arduino.h").write_text(
            "#pragma once\n"
            "void configTime(long, int, const char *, const char *, const char *);\n"
        )
        (work / "esp_sntp.h").write_text(
            "#pragma once\n#include <sys/time.h>\n"
            "void sntp_set_time_sync_notification_cb(void (*)(struct timeval *));\n"
        )
        (work / "sdkconfig.h").write_text("#define CONFIG_MBEDTLS_HAVE_TIME_DATE 1\n")
        (work / "check.cpp").write_text(r'''
#include "MqttTlsClock.h"
#include <cassert>
#include <sys/time.h>

static time_t clockValue = 0;
static int starts = 0;
static void (*notification)(struct timeval *) = nullptr;
extern "C" time_t time(time_t *out) {
  if (out) *out = clockValue;
  return clockValue;
}
void configTime(long, int, const char *, const char *, const char *) { ++starts; }
void sntp_set_time_sync_notification_cb(void (*cb)(struct timeval *)) {
  notification = cb;
}
int main() {
  assert(!mqttTlsClockReady()); // Boot without a clock must not start TLS.
  assert(starts == 1 && notification);
  clockValue = 1796025600;
  assert(!mqttTlsClockReady()); // A plausible timestamp alone is insufficient.
  clockValue = 0;
  notification(nullptr);
  assert(!mqttTlsClockReady()); // An invalid synchronization is insufficient.
  clockValue = 1767225599;
  assert(!mqttTlsClockReady());
  clockValue = 1767225600;
  assert(mqttTlsClockReady());
  clockValue = 1796025600;
  assert(mqttTlsClockReady()); // A subsequent retry can proceed without reboot.
  clockValue = 0;
  assert(!mqttTlsClockReady()); // A reset/backward-invalid clock blocks again.
  assert(starts == 1); // Polling must not repeatedly restart SNTP.
}
''')
        command = [
            "c++", "-std=c++11", "-DESP32", "-I" + str(work),
            "-I" + str(source), str(source / "MqttTlsClock.cpp"),
            str(work / "check.cpp"), "-o", str(work / "check"),
        ]
        subprocess.run(command, check=True, capture_output=True, text=True)
        subprocess.run([str(work / "check")], check=True)
        for config, expected in [
            ("", "requires mbedTLS built with certificate date verification"),
            ("#define CONFIG_MBEDTLS_HAVE_TIME_DATE 0\n",
             "requires mbedTLS built with certificate date verification"),
            ("#define CONFIG_MBEDTLS_HAVE_TIME_DATE 1\n"
             "#define CONFIG_ESP_TLS_INSECURE 1\n", "Insecure TLS builds"),
            ("#define CONFIG_MBEDTLS_HAVE_TIME_DATE 1\n"
             "#define CONFIG_ESP_TLS_SKIP_SERVER_CERT_VERIFY 1\n", "Insecure TLS builds"),
        ]:
            (work / "sdkconfig.h").write_text(config)
            result = subprocess.run(command, capture_output=True, text=True)
            assert result.returncode != 0 and expected in result.stderr
    print(json.dumps({"result": "passed", "clock_gate_scenarios": 8,
                      "rejected_build_configs": 4, "hardware_tested": False}))


if __name__ == "__main__":
    main()

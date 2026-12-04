# Sensereo tls3 source import

Date: 2026-12-04. Status: local source import and host validation passed; not a new firmware release.

Follow-up on 2026-12-04: [source review and binary comparison](tls3-build-comparison.md) identified embedded SDK path and build timestamp changes, including assertion-string relocation offsets. This explains observed build differences without establishing hardware acceptance or byte-for-byte reproduction.

Baseline: upstream tag `3.7.1`, commit `326a04e9af79ab8d5c4e073d63d6256619f3355e`.

The three reviewed local patches (MQTT CA/logging, certificate time checks, TLS memory) were applied in order to a fresh checkout. All ten resulting modified/added source and build files match the preserved tls3 candidate byte-for-byte. SDK defaults were regenerated from the pinned SDK seed. Original archives, backups, candidate outputs and device evidence were not moved into the repository.

The submodules remain pinned to:

- `airgradient-client`: `595e374780bd018161b296c976500ed3a6e62fdd`
- `airgradient-ota`: `8656a6fdbcad3eb996858b8db1e36da094c42f66`

Repository maintenance additions include explicit submodule URLs, build instructions, host test tools, artifact provenance recording and a CI workflow targeting this supported mixed Arduino/ESP-IDF build. The upstream Arduino-only example matrix is replaced in this fork because its precompiled SDK does not satisfy the new certificate-date requirement; broader example/platform support is not claimed.

Current verification:

- Source comparison with preserved candidate: passed for all ten patched files.
- Clock gate: 8 scenarios and 4 invalid build configurations passed.
- Independent ESP32-C3 build: passed using PlatformIO 6.1.18 and the pinned packages; firmware size 1,891,664 bytes, flash use 1,802,768 / 1,966,080 bytes.
- Native memory regression: passed, including two concurrent TLS connections and reconnect rounds; two-connection buffer savings 24,576 bytes.
- X509 regression: valid certificate accepted; expired, future and wrong-hostname certificates rejected.
- Hardware acceptance for the newly built image: not performed.

Historical pilot success or a source match must not be interpreted as acceptance of a newly compiled image. The independent build SHA-256 is `bc6a50fc59eb135d4ff4abdac5371ce379b5ef729b1fbeab8a061cdd942780c0`. It differs from the historical frozen image (`576c3c5a25c462b72a40d34aa98f63c164cb72fb22a67de21865087f7cdfc303`, 1,892,160 bytes). Byte-for-byte reproduction of that historical binary has not been established; do not substitute this new image in a historical flash procedure. Local raw build logs and manifests are ignored artifacts, not public device telemetry.

# Sensereo MQTT TLS firmware build

Verified: 2026-12-04. Scope: ESP32-C3, `OneOpenAir`, upstream `3.7.1` at `326a04e9af79ab8d5c4e073d63d6256619f3355e`. The imported firmware version is `3.7.1-sensereo-tls3`; it identifies the historical candidate, not TLS protocol version 3.

## Source and branch model

`upstream` is Open-Air-Foundation/firmware-one-openair. `origin` must point to the maintained fork before pushing. `sensereo/3.7.1` starts at the reviewed upstream baseline; `feat/mqtt-tls3` contains the candidate import for review. Open the PR inside the maintained fork, not against the upstream project. Do not merge automatically.

The original upstream README, license and submodule commits are preserved. Submodule URLs are absolute so initialization works independently of the fork owner. No runtime secrets are built into this adaptation; device configuration remains a separate concern.

## What the imported candidate changes

- Adds the public ISRG Root X1 trust anchor to the ESP32 MQTT client and preserves hostname verification.
- Defers MQTT TLS startup until a valid time synchronization has occurred, retrying without blocking sensor collection.
- Builds mbedTLS from ESP-IDF sources with certificate date verification enabled; rejects insecure SDK configurations at compile time.
- Uses 16 KiB receive and 4 KiB transmit TLS buffers to reduce simultaneous HTTPS/MQTT memory demand, and adds heap diagnostics.
- Redacts selected MQTT URL and configuration logging paths. This is not a complete firmware logging audit.
- Keeps the original partition table and sensor processing behavior.

## Rebuild

Use Python 3.11 with a virtual environment for a new installation, Git, and the host compiler/CMake for native tests. PlatformIO downloads the pinned ESP32 toolchain. Existing local Python 3.13.7/PlatformIO 6.1.18 is also used for the import verification; cross-host byte-for-byte equality is not assumed.

```sh
git submodule update --init --recursive
python3 -m venv .venv
.venv/bin/python -m pip install platformio==6.1.18
.venv/bin/python -m platformio run -e esp32-c3
.venv/bin/python tools/sensereo/write-build-manifest.py .scratch/build-manifest.json
```

`platformio.ini` pins Espressif32 6.12.0, Arduino 2.0.17 package `3.20017.241212+sha.dcc1105b`, ESP-IDF 4.4.7 package `3.40407.240606`, and the external library versions. The two submodule commits are recorded by Git.

`sdkconfig.defaults` is committed because it is part of the reviewed build input. It was generated from the pinned Arduino ESP32-C3 seed (SHA-256 `e740eb16af1ad13ff574638f646a163f03aa8e80003d19240c3d0a49d2f06c55`) using `prepare-firmware-time-build.py --asymmetric-tls`. The generator verifies the seed and refuses to overwrite different defaults. Generated `sdkconfig.esp32-c3` and `.pio/` stay ignored; an old generated configuration can override defaults, so use a fresh build tree after changing SDK options.

To reuse an existing PlatformIO installation, set `PLATFORMIO_CORE_DIR` explicitly. It is a machine-specific path and must not be committed. Never use `pio run -t upload` as part of a build check.

Outputs are under `.pio/build/esp32-c3/`: `firmware.bin`, `firmware.elf`, `bootloader.bin` and `partitions.bin`. The manifest checks key SDK options, application slot size, artifact hashes, Git commit and whether the source was dirty. A successful compile is not device acceptance.

## Host validation

```sh
python3 tools/sensereo/check-firmware-clock.py .
```

This checks eight clock-gate scenarios and four rejected build configurations without hardware. Additional tests require `cryptography` (local verification uses 46.0.7), a native compiler and CMake:

```sh
python3 -m pip install cryptography==46.0.7
python3 tools/sensereo/check-firmware-tls-memory.py /path/to/framework-espidf/components/mbedtls/mbedtls .scratch/tls-memory
python3 tools/sensereo/check-firmware-x509.py /path/to/framework-espidf/components/mbedtls/mbedtls .scratch/tls-memory/candidate
```

The memory test builds baseline and candidate host libraries, checks concurrent allocation behavior and runs a local TLS loopback exchange. It does not connect to the production broker. The X509 test checks valid, expired, future and wrong-hostname certificates. These host tests do not replace device tests.

## Release and device boundary

The historical frozen tls3 image is 1,892,160 bytes, SHA-256 `576c3c5a25c462b72a40d34aa98f63c164cb72fb22a67de21865087f7cdfc303`. It remains in local protected storage. Importing its source does not recreate a historical release or certify a new binary as byte-identical.

Before any future release: build a clean reviewed commit, record toolchain and artifacts, check partition/header compatibility, run certificate and reconnect tests plus sensor/display/official-cloud regression on an authorized test device, and verify rollback. Give changed firmware a new version. Publish binary artifacts and checksums through a release mechanism rather than committing them to Git. Keep device Flash backups and credentials private.

No device operation or production release is part of this source import. See [import validation](../reference/sensereo-tls3-import.md) for the current evidence and limitations.

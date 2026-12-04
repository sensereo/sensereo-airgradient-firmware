#!/usr/bin/env python3
"""Seed the AirGradient source-build SDK configuration from a pinned Arduino SDK."""
import argparse
import hashlib
from pathlib import Path

BASE_SHA256 = "e740eb16af1ad13ff574638f646a163f03aa8e80003d19240c3d0a49d2f06c55"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Patched firmware source root")
    parser.add_argument("arduino", type=Path, help="Pinned framework-arduinoespressif32 directory")
    parser.add_argument("--asymmetric-tls", action="store_true",
                        help="tls3: retain 16 KiB receive records, use 4 KiB transmit records")
    args = parser.parse_args()
    source = args.source.resolve()
    base = args.arduino / "tools/sdk/esp32c3/sdkconfig"
    raw = base.read_bytes()
    if hashlib.sha256(raw).hexdigest() != BASE_SHA256:
        parser.error("Arduino SDK seed differs from the reviewed version")
    if not (source / "src/MqttTlsClock.cpp").is_file():
        parser.error("source is missing the clock patch")
    text = raw.decode()
    replacements = {
        "# CONFIG_MBEDTLS_HAVE_TIME_DATE is not set": "CONFIG_MBEDTLS_HAVE_TIME_DATE=y",
        "CONFIG_PARTITION_TABLE_SINGLE_APP=y": "# CONFIG_PARTITION_TABLE_SINGLE_APP is not set",
        "# CONFIG_PARTITION_TABLE_CUSTOM is not set": "CONFIG_PARTITION_TABLE_CUSTOM=y",
        'CONFIG_PARTITION_TABLE_FILENAME="partitions_singleapp_coredump.csv"':
            'CONFIG_PARTITION_TABLE_FILENAME="partitions.csv"',
    }
    if args.asymmetric_tls:
        if not (source / "src/TlsHeapDiagnostics.h").is_file():
            parser.error("source is missing the tls3 memory diagnostics patch")
        replacements.update({
            "CONFIG_MBEDTLS_SSL_MAX_CONTENT_LEN=16384\n": "",
            "# CONFIG_MBEDTLS_ASYMMETRIC_CONTENT_LEN is not set":
                "CONFIG_MBEDTLS_ASYMMETRIC_CONTENT_LEN=y\n"
                "CONFIG_MBEDTLS_SSL_IN_CONTENT_LEN=16384\n"
                "CONFIG_MBEDTLS_SSL_OUT_CONTENT_LEN=4096",
        })
    for old, new in replacements.items():
        if text.count(old) != 1:
            parser.error("unexpected SDK seed layout")
        text = text.replace(old, new)
    destination = source / "sdkconfig.defaults"
    if destination.exists():
        if destination.read_text() != text:
            parser.error("refusing to overwrite different sdkconfig.defaults")
        print("SDK defaults already match the reviewed seed and overrides")
        return
    if list(source.glob("sdkconfig.*")) or (source / ".pio/build").exists():
        parser.error("use a fresh source directory; existing generated SDK configuration may override defaults")
    destination.write_text(text)
    print("Prepared SDK defaults: certificate dates enabled, original custom OTA table retained; "
          + ("TLS RX/TX=16384/4096" if args.asymmetric_tls else "original TLS buffers"))


if __name__ == "__main__":
    main()

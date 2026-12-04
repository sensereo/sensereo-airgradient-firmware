#!/usr/bin/env python3
"""Verify required SDK options and record a local build; never flashes hardware."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    build = root / '.pio/build/esp32-c3'
    binary = build / 'firmware.bin'
    config = root / 'sdkconfig.esp32-c3'
    expected = {
        'CONFIG_MBEDTLS_HAVE_TIME_DATE': 'y',
        'CONFIG_MBEDTLS_ASYMMETRIC_CONTENT_LEN': 'y',
        'CONFIG_MBEDTLS_SSL_IN_CONTENT_LEN': '16384',
        'CONFIG_MBEDTLS_SSL_OUT_CONTENT_LEN': '4096',
        'CONFIG_PARTITION_TABLE_CUSTOM': 'y',
    }
    actual = dict(line.split('=', 1) for line in config.read_text().splitlines()
                  if line.startswith('CONFIG_') and '=' in line)
    for key, value in expected.items():
        if actual.get(key) != value:
            raise SystemExit(f'Unexpected SDK option: {key}')
    for key in ('CONFIG_ESP_TLS_INSECURE', 'CONFIG_ESP_TLS_SKIP_SERVER_CERT_VERIFY'):
        if actual.get(key) == 'y':
            raise SystemExit(f'Forbidden SDK option: {key}')
    if binary.stat().st_size > 0x1E0000:
        raise SystemExit('Firmware exceeds the original application slot')

    def git(*command):
        return subprocess.check_output(['git', '-C', str(root), *command], text=True).strip()

    artifacts = {}
    for name in ('firmware.bin', 'firmware.elf', 'bootloader.bin', 'partitions.bin'):
        path = build / name
        artifacts[name] = {'sha256': sha256(path), 'bytes': path.stat().st_size}
    manifest = {
        'createdAt': datetime.now(timezone.utc).isoformat(),
        'sourceCommit': git('rev-parse', 'HEAD'),
        'sourceDirty': bool(git('status', '--porcelain')),
        'submodules': git('submodule', 'status', '--recursive').splitlines(),
        'sdkOptions': expected, 'sdkconfigSha256': sha256(config),
        'sdkconfigDefaultsSha256': sha256(root / 'sdkconfig.defaults'),
        'partitionSourceSha256': sha256(root / 'partitions.csv'),
        'artifacts': artifacts,
        'hardwareTestedInThisBuild': False,
        'note': 'A build manifest is not a release or a deployment receipt.',
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({'manifest': str(args.output), 'sourceDirty': manifest['sourceDirty'],
                      'firmware': artifacts['firmware.bin']}))


if __name__ == '__main__':
    main()

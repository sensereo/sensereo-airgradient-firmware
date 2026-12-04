#!/usr/bin/env python3
"""Check ESP-IDF's mbedTLS source built for the host; not a hardware TLS test.

Requires cryptography, a native compiler, and a native mbedTLS CMake build.
Only temporary public certificate fixtures are written; private keys stay in memory.
"""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import tempfile

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="ESP-IDF components/mbedtls/mbedtls")
    parser.add_argument("build", type=Path, help="Native mbedTLS CMake build directory")
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    leaf_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "AirGradient test CA")])

    def certificate(subject, public_key, start, end, is_ca):
        builder = (x509.CertificateBuilder().subject_name(subject).issuer_name(ca_name)
                   .public_key(public_key).serial_number(x509.random_serial_number())
                   .not_valid_before(start).not_valid_after(end)
                   .add_extension(x509.BasicConstraints(ca=is_ca, path_length=None), True))
        if not is_ca:
            builder = builder.add_extension(
                x509.SubjectAlternativeName([x509.DNSName("mqtt-test.invalid")]), False)
        return builder.sign(ca_key, hashes.SHA256()).public_bytes(serialization.Encoding.PEM)

    with tempfile.TemporaryDirectory(prefix="airgradient-x509-") as temp:
        work = Path(temp)
        (work / "ca.pem").write_bytes(certificate(
            ca_name, ca_key.public_key(), now - timedelta(days=365),
            now + timedelta(days=365), True))
        subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "mqtt-test.invalid")])
        for name, start, end in [
            ("valid", -1, 1), ("expired", -3, -1), ("future", 1, 3),
        ]:
            (work / (name + ".pem")).write_bytes(certificate(
                subject, leaf_key.public_key(), now + timedelta(days=start),
                now + timedelta(days=end), False))
        (work / "verify.c").write_text(r'''
#include <stdlib.h>
#include <stdint.h>
#include "mbedtls/x509_crt.h"
#if !defined(MBEDTLS_HAVE_TIME_DATE)
#error "Native verifier must validate certificate dates"
#endif
int main(int argc, char **argv) {
  if (argc != 5) return 2;
  mbedtls_x509_crt ca, leaf;
  uint32_t flags = 0;
  mbedtls_x509_crt_init(&ca);
  mbedtls_x509_crt_init(&leaf);
  if (mbedtls_x509_crt_parse_file(&ca, argv[1]) ||
      mbedtls_x509_crt_parse_file(&leaf, argv[2])) return 3;
  int rc = mbedtls_x509_crt_verify(&leaf, &ca, NULL, argv[3], &flags, NULL, NULL);
  uint32_t expected = (uint32_t)strtoul(argv[4], NULL, 0);
  mbedtls_x509_crt_free(&ca);
  mbedtls_x509_crt_free(&leaf);
  return flags == expected && ((rc == 0) == (expected == 0)) ? 0 : 1;
}
''')
        subprocess.run([
            "cc", "-I" + str(args.source.resolve() / "include"),
            str(work / "verify.c"), str(args.build.resolve() / "library/libmbedx509.a"),
            str(args.build.resolve() / "library/libmbedcrypto.a"), "-o", str(work / "verify"),
        ], check=True, capture_output=True, text=True)
        results = []
        for name, cert, hostname, expected in [
            ("valid_certificate", "valid", "mqtt-test.invalid", 0),
            ("expired_certificate_rejected", "expired", "mqtt-test.invalid", 1),
            ("future_certificate_rejected", "future", "mqtt-test.invalid", 512),
            ("wrong_hostname_rejected", "valid", "wrong.invalid", 4),
        ]:
            subprocess.run([str(work / "verify"), str(work / "ca.pem"),
                            str(work / (cert + ".pem")), hostname, str(expected)], check=True)
            results.append({"name": name, "passed": True, "verificationFlags": expected})
    print(json.dumps({"result": "passed", "scope": "native mbedTLS X509 verification",
                      "hardware_tested": False, "stages": results}))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Compare native mbedTLS TLS buffers and exercise two strict TLS connections.

Uses the pinned ESP-IDF mbedTLS source, but does not emulate ESP32 fragmentation,
Wi-Fi, Arduino HTTPClient, ESP-MQTT, or firmware task/stack memory. No device access.
Temporary test certificates/keys are generated locally and removed on exit.
"""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import tempfile
import threading

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="ESP-IDF components/mbedtls/mbedtls")
    parser.add_argument("output", type=Path, help="Dedicated native build/evidence directory")
    args = parser.parse_args()
    os.umask(0o077)
    source, output = args.source.resolve(), args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    probe = Path(__file__).resolve().parent / "tests/tls-memory-probe.c"
    programs, measured = {}, {}
    for name, out_size in [("baseline", 16384), ("candidate", 4096)]:
        build = output / name
        flags = ["-DMBEDTLS_PLATFORM_MEMORY", "-DMBEDTLS_SSL_IN_CONTENT_LEN=16384",
                 f"-DMBEDTLS_SSL_OUT_CONTENT_LEN={out_size}"]
        with (output / (name + "-build.log")).open("w") as log:
            subprocess.run(["cmake", "-S", str(source), "-B", str(build),
                            "-DENABLE_PROGRAMS=OFF", "-DENABLE_TESTING=OFF",
                            "-DCMAKE_C_FLAGS=" + " ".join(flags)], check=True,
                           stdout=log, stderr=subprocess.STDOUT)
            subprocess.run(["cmake", "--build", str(build), "--parallel", "4"],
                           check=True, stdout=log, stderr=subprocess.STDOUT)
            executable = output / (name + "-probe")
            subprocess.run(["cc", "-std=c11", *flags, "-I" + str(source / "include"),
                            str(probe), *[str(build / ("library/lib" + lib + ".a"))
                                          for lib in ["mbedtls", "mbedx509", "mbedcrypto"]],
                            "-o", str(executable)], check=True, stdout=log,
                           stderr=subprocess.STDOUT)
        programs[name] = executable
        measured[name] = json.loads(subprocess.check_output(
            [str(executable), str(2**63 - 1)], text=True))
        assert measured[name]["firstRc"] == measured[name]["secondRc"] == 0
    saved = measured["baseline"]["twoBytes"] - measured["candidate"]["twoBytes"]
    assert saved == 2 * (16384 - 4096)
    budget = measured["baseline"]["twoBytes"] - 1
    bounded = {name: json.loads(subprocess.check_output([str(exe), str(budget)], text=True))
               for name, exe in programs.items()}
    assert bounded["baseline"]["firstRc"] == 0
    assert bounded["baseline"]["secondRc"] == -0x7F00
    assert bounded["candidate"]["firstRc"] == bounded["candidate"]["secondRc"] == 0

    now = datetime.now(timezone.utc)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "AirGradient memory test CA")])

    def cert(subject, public_key, is_ca):
        b = (x509.CertificateBuilder().subject_name(subject).issuer_name(ca_name)
             .public_key(public_key).serial_number(x509.random_serial_number())
             .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
             .add_extension(x509.BasicConstraints(ca=is_ca, path_length=None), True))
        if not is_ca:
            b = b.add_extension(x509.SubjectAlternativeName([x509.DNSName("mqtt-test.invalid")]), False)
        return b.sign(ca_key, hashes.SHA256()).public_bytes(serialization.Encoding.PEM)

    failures, workers = [], []
    with tempfile.TemporaryDirectory(prefix="ag-tls-memory-") as temp:
        work = Path(temp)
        (work / "ca.pem").write_bytes(cert(ca_name, ca_key.public_key(), True))
        (work / "server.pem").write_bytes(cert(
            x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "mqtt-test.invalid")]),
            key.public_key(), False))
        (work / "key.pem").write_bytes(key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()))
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ctx.maximum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(work / "server.pem", work / "key.pem")

        def serve(raw):
            try:
                raw.settimeout(10)
                with ctx.wrap_socket(raw, server_side=True) as connection:
                    data = bytearray()
                    while len(data) < 9216:
                        chunk = connection.recv(9216 - len(data))
                        if not chunk:
                            raise RuntimeError("truncated client payload")
                        data.extend(chunk)
                    assert bytes(data) in [b"A" * 9216, b"B" * 9216]
                    # A full-size server record proves receive capacity was retained.
                    assert connection.send(b"Z" * 16384) == 16384
                    connection.recv(1)  # Wait for client close_notify.
            except BaseException as exc:
                failures.append(type(exc).__name__)
            finally:
                raw.close()

        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(4)
            listener.settimeout(15)
            port = listener.getsockname()[1]

            def accept():
                try:
                    for _ in range(4):
                        raw, _ = listener.accept()
                        worker = threading.Thread(target=serve, args=(raw,), daemon=True)
                        workers.append(worker)
                        worker.start()
                except BaseException as exc:
                    failures.append(type(exc).__name__)

            acceptor = threading.Thread(target=accept, daemon=True)
            acceptor.start()
            try:
                transport = json.loads(subprocess.check_output(
                    [str(programs["candidate"]), str(work / "ca.pem"), str(port)],
                    text=True, timeout=40))
            finally:
                acceptor.join(16)
                for worker in workers:
                    worker.join(12)
            assert not failures and not acceptor.is_alive() and all(not t.is_alive() for t in workers)
    assert transport["writeCalls"] == 12
    report = {"result": "passed", "hardwareTested": False,
              "scope": "native mbedTLS allocation and TLS 1.2 loopback regression",
              "unboundedSetup": measured, "savedBytesForTwoConnections": saved,
              "allocationBudgetBytes": budget, "boundedSetup": bounded,
              "transport": transport}
    (output / "summary.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report))


if __name__ == "__main__":
    main()

"""Self-signed TLS material for the render coordinator."""
from __future__ import annotations

import os
import socket
from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives.asymmetric import padding

from core.paths import data_dir


def certificate_paths() -> tuple[str, str]:
    folder = os.path.join(data_dir(), "render_tls")
    os.makedirs(folder, exist_ok=True)
    return (os.path.join(folder, "cert.pem"),
            os.path.join(folder, "key.pem"))


def _lan_ip() -> str:
    try:
        return socket.gethostbyname(socket.gethostname())
    except OSError:
        return "127.0.0.1"


def ensure_certificate() -> tuple[str, str]:
    cert_path, key_path = certificate_paths()
    if os.path.exists(cert_path) and os.path.exists(key_path):
        return cert_path, key_path
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, "Anime AI Studio Render"),
    ])
    now = datetime.now(timezone.utc)
    san = [x509.DNSName("localhost"),
           x509.IPAddress(__import__("ipaddress").ip_address("127.0.0.1"))]
    ip = _lan_ip()
    try:
        san.append(x509.IPAddress(__import__("ipaddress").ip_address(ip)))
    except ValueError:
        pass
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=365))
        .add_extension(x509.SubjectAlternativeName(san), critical=False)
        .sign(key, hashes.SHA256())
    )
    with open(key_path, "wb") as handle:
        handle.write(key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption()))
    with open(cert_path, "wb") as handle:
        handle.write(cert.public_bytes(serialization.Encoding.PEM))
    return cert_path, key_path


def fingerprint(cert_path: str) -> str:
    cert = x509.load_pem_x509_certificate(open(cert_path, "rb").read())
    digest = cert.fingerprint(hashes.SHA256())
    return ":".join(f"{byte:02X}" for byte in digest)

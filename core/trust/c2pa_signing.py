"""C2PA signing with a caller-supplied certificate and key.

A self-signed test identity can be generated, but only a CA-issued certificate
creates a trusted Content Credential. This module never claims trust.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa, ed25519
from cryptography.x509.oid import NameOID


@dataclass
class C2paIdentity:
    cert_path: str
    key_path: str


def generate_test_identity(folder: str) -> C2paIdentity:
    """Generate a self-signed C2PA-profile test certificate.

    This is not trusted. Only a CA-issued certificate creates a trusted
    Content Credential.
    """
    import shutil
    import subprocess
    os.makedirs(folder, exist_ok=True)
    openssl = shutil.which("openssl")
    if not openssl:
        for candidate in (
                r"C:\Program Files\Git\usr\bin\openssl.exe",
                r"C:\ProgramData\anaconda3\Library\bin\openssl.exe"):
            if os.path.exists(candidate):
                openssl = candidate
                break
    if not openssl:
        raise RuntimeError("openssl is required to generate a test identity")
    cert_path = os.path.join(folder, "c2pa_test_cert.pem")
    key_path = os.path.join(folder, "c2pa_test_key.pem")
    subprocess.run([
        openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes",
        "-keyout", key_path, "-out", cert_path, "-days", "365",
        "-subj", "/CN=Anime AI Studio Test/O=Anime AI Studio",
        "-addext", "keyUsage=critical,digitalSignature",
        "-addext", "extendedKeyUsage=emailProtection",
        "-addext", "basicConstraints=critical,CA:FALSE",
        "-addext", "subjectAltName=email:test@animeaistudio.local",
    ], check=True, capture_output=True)
    return C2paIdentity(cert_path, key_path)

def _manifest(title: str, generator: str) -> dict:
    return {
        "claim_generator": generator,
        "title": title,
        "format": "video/mp4",
        "assertions": [{
            "label": "c2pa.actions",
            "data": {"actions": [{
                "action": "c2pa.created",
                "digitalSourceType": "http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia",
            }]},
        }],
    }


def sign_file(source: str, destination: str, identity: C2paIdentity,
              title: str = "",
              generator: str = "Anime AI Studio") -> dict:
    """Embed a C2PA manifest; returns the signed manifest JSON."""
    try:
        import c2pa
    except Exception as exc:
        raise RuntimeError(
            "c2pa-python is not installed; install c2pa-python") from exc
    key = serialization.load_pem_private_key(
        open(identity.key_path, "rb").read(), password=None)
    certs = open(identity.cert_path, encoding="utf-8").read()

    def sign_callback(data: bytes) -> bytes:
        return key.sign(
            data,
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()),
                        salt_length=padding.PSS.DIGEST_LENGTH),
            hashes.SHA256())

    signer = c2pa.Signer.from_callback(
        sign_callback, c2pa.C2paSigningAlg.PS256, certs)
    builder = c2pa.Builder(_manifest(title or os.path.basename(source),
                                     generator))
    builder.sign_file(source, destination, signer)
    reader = c2pa.Reader(destination)
    return {
        "destination": destination,
        "manifest": reader.json(),
        "trusted": False,
    }


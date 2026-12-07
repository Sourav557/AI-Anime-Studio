# C2PA Signing

Anime AI Studio signs rendered MP4s with the official `c2pa-python` library.

## Sign

```powershell
venv\Scripts\python.exe tools\sign_c2pa.py `
  input.mp4 output.mp4 `
  --cert certificate-chain.pem `
  --key signer-key.pem `
  --title "Episode 1"
```

## Certificate requirements

The signer certificate must follow the C2PA profile:

```text
end-entity certificate
digitalSignature key usage
emailProtection extended key usage
subjectAltName with an email address
valid chain to a trusted root
```

A generated test identity is self-signed and is **not trusted**:

```python
from core.trust.c2pa_signing import generate_test_identity, sign_file
identity = generate_test_identity("test_identity")
result = sign_file("in.mp4", "out.mp4", identity, "test")
# result["trusted"] is False
```

## Verification

```python
import c2pa
reader = c2pa.Reader("output.mp4")
print(reader.json())
```

## Honest limitation

This workspace has no CA-issued certificate. Signing is real, certificate-backed and
validated as a manifest, but the generated test certificate is not a trusted identity.
C2PA trust requires a certificate from a recognized certificate authority and a public
trust list.

## Tests

```powershell
venv\Scripts\python.exe -m pytest -q tests\test_c2pa_signing.py
```

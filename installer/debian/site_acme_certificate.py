"""Validate a staged public TLS certificate before any service reload.

The caller must pass regular files from a separately verified lineage. This
module reads them and never copies keys or modifies the running server.
"""

import hashlib
import hmac
from pathlib import Path
import stat
import subprocess

from site_specs import domain_name


OPENSSL = '/usr/bin/openssl'
TRUST = Path('/etc/ssl/certs/ca-certificates.crt')
MIN_VALID_SECONDS = 30 * 24 * 60 * 60


def _regular(path: Path, limit: int, private: bool = False) -> Path:
    path = Path(path)
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size < 1 or
            info.st_size > limit or (private and stat.S_IMODE(info.st_mode) & 0o077)):
        raise ValueError('arquivo de certificado inseguro')
    return path


def _openssl(*args: str, input_data: bytes | None = None) -> bytes:
    result = subprocess.run([OPENSSL, *args], input=input_data, capture_output=True,
                            timeout=10, check=False)
    if result.returncode != 0:
        raise ValueError('validação OpenSSL recusada')
    return result.stdout


def validate(domain: str, cert: Path, chain: Path, key: Path, trust: Path = TRUST) -> dict:
    """Require server purpose, CA chain, SAN, expiry and matching private key."""
    domain_name(domain, local=False)
    cert = _regular(cert, 128 * 1024)
    chain = _regular(chain, 1024 * 1024)
    key = _regular(key, 128 * 1024, private=True)
    trust = _regular(trust, 1024 * 1024)
    _openssl('verify', '-purpose', 'sslserver', '-verify_hostname', domain,
             '-CAfile', str(trust), '-untrusted', str(chain), str(cert))
    _openssl('x509', '-in', str(cert), '-noout', '-checkend', str(MIN_VALID_SECONDS))
    public_pem = _openssl('x509', '-in', str(cert), '-pubkey', '-noout')
    cert_public = _openssl('pkey', '-pubin', '-outform', 'DER', input_data=public_pem)
    key_public = _openssl('pkey', '-in', str(key), '-pubout', '-outform', 'DER')
    if not hmac.compare_digest(hashlib.sha256(cert_public).digest(), hashlib.sha256(key_public).digest()):
        raise ValueError('chave privada não corresponde ao certificado')
    return {'domain': domain, 'certificate_sha256': hashlib.sha256(cert.read_bytes()).hexdigest()}

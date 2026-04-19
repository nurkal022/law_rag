"""Generate a self-signed PKCS#7 envelope over a given payload for tests."""
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization.pkcs7 import PKCS7SignatureBuilder, PKCS7Options
from datetime import datetime, timedelta, timezone


def make_test_envelope(payload_bytes: bytes, iin: str = '850101300123', name: str = 'Тест Тестов'):
    """Returns (der_envelope_bytes, cert). Envelope is detached-ish; payload is inline."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, name),
        x509.NameAttribute(NameOID.SERIAL_NUMBER, f'IIN{iin}'),
    ])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder()
            .subject_name(subject).issuer_name(issuer).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1))
            .not_valid_after(now + timedelta(days=365))
            .sign(key, hashes.SHA256()))
    env = (PKCS7SignatureBuilder()
           .set_data(payload_bytes)
           .add_signer(cert, key, hashes.SHA256())
           .sign(serialization.Encoding.DER, [PKCS7Options.NoCapabilities]))
    return env, cert

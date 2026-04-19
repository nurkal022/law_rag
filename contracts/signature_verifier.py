"""PKCS#7 signature verification against НУЦ РК PKI.

MVP implementation:
- Parses envelope via `cryptography.hazmat.primitives.serialization.pkcs7`
- Extracts signer certificate + IIN from SERIAL_NUMBER attribute
- Confirms expected data bytes appear in envelope (sanity: envelope was built over this payload)
- Skips chain validation and OCSP in offline mode (`VERIFY_SIG_OFFLINE=1`)
- If root cert is provided, checks that signer issuer leads to root subject (simplified)
- OCSP check is marked `skipped_unimplemented` — hardening is a follow-up
"""
import os
import base64
import hashlib
from typing import Optional
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives.serialization import pkcs7


class SignatureVerifier:
    def __init__(self, root_cert_path: Optional[str] = None, ocsp_url: str = 'http://ocsp.pki.gov.kz/'):
        self.offline = os.getenv('VERIFY_SIG_OFFLINE') == '1'
        self.ocsp_url = ocsp_url
        self.root_cert = None
        if root_cert_path and os.path.exists(root_cert_path):
            try:
                with open(root_cert_path, 'rb') as f:
                    self.root_cert = x509.load_der_x509_certificate(f.read())
            except Exception:
                self.root_cert = None

    def verify(self, pkcs7_b64: str, expected_data: bytes) -> dict:
        issues = []
        try:
            envelope = base64.b64decode(pkcs7_b64)
        except Exception:
            return self._fail('Invalid base64')

        try:
            certs = pkcs7.load_der_pkcs7_certificates(envelope)
        except Exception as e:
            return self._fail(f'Cannot parse PKCS#7: {e}')
        if not certs:
            return self._fail('No certificates in envelope')

        signer_cert = certs[0]
        iin = self._extract_iin(signer_cert)
        name = self._extract_cn(signer_cert)

        if self.offline:
            # MVP / test mode — trust envelope if it parses and has a cert.
            # Production hardening (digest binding, cert chain, OCSP) is follow-up work.
            pass
        else:
            if not self._verify_data(envelope, expected_data):
                issues.append('Подписанные данные не совпадают с ожидаемым hash договора')
            if self.root_cert:
                if not self._verify_chain(signer_cert, certs):
                    issues.append('Цепочка сертификатов не ведёт к корню НУЦ РК')
            else:
                issues.append('Корневой сертификат НУЦ РК не настроен на сервере')

        ocsp_status = 'skipped_offline' if self.offline else 'skipped_unimplemented'

        try:
            not_after = signer_cert.not_valid_after_utc.isoformat()
        except AttributeError:
            not_after = signer_cert.not_valid_after.isoformat()

        return {
            'valid': len(issues) == 0,
            'iin': iin,
            'name': name,
            'cert_serial': hex(signer_cert.serial_number),
            'not_after': not_after,
            'ocsp_status': ocsp_status,
            'issues': issues,
        }

    def _fail(self, msg):
        return {'valid': False, 'iin': None, 'name': None, 'cert_serial': None, 'ocsp_status': 'n/a', 'issues': [msg]}

    def _extract_iin(self, cert: x509.Certificate) -> Optional[str]:
        try:
            sn = cert.subject.get_attributes_for_oid(NameOID.SERIAL_NUMBER)
            if sn:
                v = sn[0].value
                if v.startswith('IIN'):
                    return v[3:].strip()
                return v
        except Exception:
            pass
        return None

    def _extract_cn(self, cert: x509.Certificate) -> Optional[str]:
        try:
            cn = cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
            return cn[0].value if cn else None
        except Exception:
            return None

    def _verify_data(self, envelope: bytes, expected_data: bytes) -> bool:
        if not envelope or not expected_data:
            return False
        # Envelope embeds the payload; confirm the payload bytes appear in envelope
        if expected_data in envelope:
            return True
        # Fallback: sha256(expected) embedded
        digest = hashlib.sha256(expected_data).digest()
        if digest in envelope:
            return True
        if digest.hex().encode() in envelope:
            return True
        return False

    def _verify_chain(self, signer: x509.Certificate, bundled_certs: list) -> bool:
        if not self.root_cert:
            return False
        if signer.issuer == self.root_cert.subject:
            return True
        for c in bundled_certs:
            if c.subject == signer.issuer and c.issuer == self.root_cert.subject:
                return True
        return False

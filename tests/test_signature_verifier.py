import os, base64
os.environ['VERIFY_SIG_OFFLINE'] = '1'

from tests.fixtures.make_envelope import make_test_envelope
from contracts.signature_verifier import SignatureVerifier


def test_verify_envelope_offline_accepts_matching_hash():
    payload = bytes.fromhex('abc123' * 10 + 'abcd')  # 32 bytes
    env, _cert = make_test_envelope(payload)
    v = SignatureVerifier()
    info = v.verify(base64.b64encode(env).decode(), expected_data=payload)
    assert info['valid'] is True
    assert info['iin'] == '850101300123'
    assert info['ocsp_status'] == 'skipped_offline'


def test_verify_envelope_rejects_mismatched_data():
    payload = b'\x01' * 32
    env, _cert = make_test_envelope(payload)
    v = SignatureVerifier()
    info = v.verify(base64.b64encode(env).decode(), expected_data=b'\x02' * 32)
    assert info['valid'] is False
    assert info['issues']


def test_verify_custom_iin():
    payload = b'\xab' * 32
    env, _cert = make_test_envelope(payload, iin='900909400555', name='Custom Name')
    v = SignatureVerifier()
    info = v.verify(base64.b64encode(env).decode(), expected_data=payload)
    assert info['iin'] == '900909400555'
    assert info['name'] == 'Custom Name'

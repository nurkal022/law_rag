import hashlib
import json


def test_verify_page_public(client):
    r = client.get('/verify')
    assert r.status_code == 200
    assert b'Hash' in r.data or b'hash' in r.data or b'SHA256' in r.data


def test_verify_api_requires_valid_hash(client):
    r = client.post('/api/verify',
                    data=json.dumps({'hash': 'not-hex'}),
                    content_type='application/json')
    assert r.status_code == 400


def test_verify_api_unanchored_when_chain_disabled(client):
    h = hashlib.sha256(b'nothing').hexdigest()
    r = client.post('/api/verify',
                    data=json.dumps({'hash': h}),
                    content_type='application/json')
    assert r.status_code == 200
    d = r.get_json()
    assert d['success'] is True
    assert d['anchored'] is False
    # In test env, blockchain_anchor is None → reason should be included
    assert 'reason' in d or d.get('chain') is not None


def test_verify_api_accepts_file(client):
    from io import BytesIO
    data = {'file': (BytesIO(b'some document bytes'), 'doc.txt')}
    r = client.post('/api/verify', data=data, content_type='multipart/form-data')
    assert r.status_code == 200
    d = r.get_json()
    assert d['success'] is True
    # hash is echoed back
    expected = hashlib.sha256(b'some document bytes').hexdigest()
    assert d['hash'] == expected

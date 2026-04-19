import json
from database.models import db, User
from contracts.storage import ContractStorage


def _reg(client, email='v2@u.kz'):
    client.post('/register', data={'email': email, 'password': 'pw12345', 'name': 'V'})
    return User.query.filter_by(email=email).first().id


def test_lock_requires_signers(client, app):
    uid = _reg(client)
    c = ContractStorage().save_generated(user_id=uid, contract_type='sale', text='T')
    r = client.post(f'/api/contracts/{c.id}/lock-for-signing',
                    data=json.dumps({}), content_type='application/json')
    assert r.status_code == 400


def test_lock_derives_from_parties(client, app):
    uid = _reg(client)
    c = ContractStorage().save_generated(
        user_id=uid, contract_type='sale', text='T',
        parties=[
            {'role': 'seller', 'name': 'A', 'iin_bin': '111'},
            {'role': 'buyer', 'name': 'B', 'iin_bin': '222'},
        ],
    )
    r = client.post(f'/api/contracts/{c.id}/lock-for-signing',
                    data=json.dumps({}), content_type='application/json')
    assert r.status_code == 200
    d = r.get_json()
    assert d['success'] is True
    assert d['contract']['status'] == 'ready_to_sign'
    assert len(d['contract']['required_signers']) == 2
    assert d['contract']['signed_hash'] == d['contract']['hash_sha256']


def test_lock_accepts_explicit_signers(client, app):
    uid = _reg(client)
    c = ContractStorage().save_generated(user_id=uid, contract_type='sale', text='T')
    body = {'required_signers': [{'role': 'seller', 'name': 'X', 'iin_bin': '999'}]}
    r = client.post(f'/api/contracts/{c.id}/lock-for-signing',
                    data=json.dumps(body), content_type='application/json')
    assert r.status_code == 200
    assert r.get_json()['contract']['status'] == 'ready_to_sign'


def test_cancel_returns_to_draft(client, app):
    uid = _reg(client)
    c = ContractStorage().save_generated(user_id=uid, contract_type='sale', text='T',
                                         parties=[{'role': 'seller', 'name': 'A', 'iin_bin': '1'}])
    client.post(f'/api/contracts/{c.id}/lock-for-signing',
                data=json.dumps({}), content_type='application/json')
    r = client.post(f'/api/contracts/{c.id}/cancel-signing')
    assert r.status_code == 200
    assert r.get_json()['contract']['status'] == 'draft'


def test_patch_text_rejected_after_lock(client, app):
    uid = _reg(client)
    c = ContractStorage().save_generated(user_id=uid, contract_type='sale', text='T',
                                         parties=[{'role': 'seller', 'name': 'A', 'iin_bin': '1'}])
    client.post(f'/api/contracts/{c.id}/lock-for-signing',
                data=json.dumps({}), content_type='application/json')
    r = client.patch(f'/api/contracts/{c.id}',
                     data=json.dumps({'text': 'NEW'}), content_type='application/json')
    assert r.status_code == 409


def test_patch_non_text_fields_allowed_after_lock(client, app):
    uid = _reg(client)
    c = ContractStorage().save_generated(user_id=uid, contract_type='sale', text='T', title='Old',
                                         parties=[{'role': 'seller', 'name': 'A', 'iin_bin': '1'}])
    client.post(f'/api/contracts/{c.id}/lock-for-signing',
                data=json.dumps({}), content_type='application/json')
    r = client.patch(f'/api/contracts/{c.id}',
                     data=json.dumps({'title': 'New title'}), content_type='application/json')
    assert r.status_code == 200
    assert r.get_json()['contract']['title'] == 'New title'


def test_lock_foreign_404(client, app):
    other = User(email='other@u.kz', name='O'); other.set_password('pw12345')
    db.session.add(other); db.session.commit()
    c = ContractStorage().save_generated(user_id=other.id, contract_type='sale', text='T',
                                         parties=[{'role': 'seller', 'name': 'X', 'iin_bin': '1'}])
    _reg(client, 'mine@u.kz')
    r = client.post(f'/api/contracts/{c.id}/lock-for-signing',
                    data=json.dumps({}), content_type='application/json')
    assert r.status_code == 404

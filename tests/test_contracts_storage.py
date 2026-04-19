import hashlib
from database.models import db, User, Contract


def _user(email='u@u.kz'):
    u = User(email=email, name='U')
    u.set_password('pw12345')
    db.session.add(u); db.session.commit()
    return u


def test_contract_create_with_hash(app):
    u = _user()
    c = Contract(user_id=u.id, contract_type='sale', title='T', text='ABC', source='generated')
    c.update_hash()
    db.session.add(c); db.session.commit()
    assert c.id is not None
    assert c.hash_sha256 == hashlib.sha256('ABC'.encode()).hexdigest()
    assert c.status == 'draft'


def test_contract_hash_updates_on_text_change(app):
    u = _user()
    c = Contract(user_id=u.id, contract_type='nda', text='first')
    c.update_hash(); db.session.add(c); db.session.commit()
    h1 = c.hash_sha256
    c.text = 'second'; c.update_hash(); db.session.commit()
    assert c.hash_sha256 != h1


def test_contract_json_fields_roundtrip(app):
    u = _user()
    c = Contract(
        user_id=u.id, contract_type='sale', text='X',
        parties=[{'role': 'buyer', 'name': 'B'}],
        obligations=[{'party': 'buyer', 'action': 'pay', 'amount': 100}],
        financial_terms={'amount': 100, 'currency': 'KZT'},
    )
    c.update_hash(); db.session.add(c); db.session.commit()
    reread = Contract.query.get(c.id)
    assert reread.parties[0]['name'] == 'B'
    assert reread.financial_terms['currency'] == 'KZT'


from contracts.storage import ContractStorage


def test_storage_save_generated(app):
    u = _user('g@g.kz')
    storage = ContractStorage()
    c = storage.save_generated(
        user_id=u.id, contract_type='sale', text='TEXT', title='My', language='ru'
    )
    assert c.id is not None
    assert c.source == 'generated'
    assert c.hash_sha256


def test_storage_save_uploaded_with_analysis(app):
    u = _user('up@u.kz')
    storage = ContractStorage()
    c = storage.save_uploaded(
        user_id=u.id, text='Uploaded', contract_type='nda',
        analysis={'overall_score': 80}, title='Uploaded NDA'
    )
    assert c.source == 'uploaded'
    assert c.analysis['overall_score'] == 80


def test_storage_ownership_isolation(app):
    storage = ContractStorage()
    a = _user('a@a.kz'); b = _user('b@b.kz')
    c = storage.save_generated(user_id=a.id, contract_type='sale', text='T')
    assert storage.get_for_user(c.id, user_id=a.id) is not None
    assert storage.get_for_user(c.id, user_id=b.id) is None


def test_storage_update_recomputes_hash(app):
    u = _user('upd@u.kz'); storage = ContractStorage()
    c = storage.save_generated(user_id=u.id, contract_type='sale', text='OLD')
    old = c.hash_sha256
    storage.update(c.id, user_id=u.id, text='NEW')
    reread = storage.get_for_user(c.id, user_id=u.id)
    assert reread.hash_sha256 != old


def test_storage_delete_owner_only(app):
    storage = ContractStorage()
    a = _user('da@a.kz'); b = _user('db@b.kz')
    c = storage.save_generated(user_id=a.id, contract_type='sale', text='T')
    assert storage.delete(c.id, user_id=b.id) is False
    assert storage.delete(c.id, user_id=a.id) is True
    assert storage.get_for_user(c.id, user_id=a.id) is None


def test_storage_list_filters_by_type_and_status(app):
    u = _user('l@l.kz'); storage = ContractStorage()
    storage.save_generated(user_id=u.id, contract_type='sale', text='S')
    c2 = storage.save_generated(user_id=u.id, contract_type='nda', text='N')
    storage.update(c2.id, user_id=u.id, status='ready')
    res = storage.list_for_user(user_id=u.id, contract_type='sale')
    assert len(res) == 1 and res[0].contract_type == 'sale'
    res2 = storage.list_for_user(user_id=u.id, status='ready')
    assert len(res2) == 1 and res2[0].status == 'ready'


def test_contract_new_fields_roundtrip(app):
    u = _user('nf@u.kz')
    c = Contract(
        user_id=u.id, contract_type='sale', text='T',
        required_signers=[{'iin_bin': '850101300123', 'role': 'seller', 'status': 'pending'}],
        signed_hash='abc123',
        pkcs7_envelopes=[],
        blockchain_tx=None,
    )
    c.update_hash(); db.session.add(c); db.session.commit()
    r = Contract.query.get(c.id)
    assert r.required_signers[0]['iin_bin'] == '850101300123'
    assert r.signed_hash == 'abc123'
    assert r.pkcs7_envelopes == []
    assert r.blockchain_tx is None

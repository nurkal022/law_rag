import json
from database.models import db, User


def _register(client, email='r@r.kz', password='pw12345'):
    client.post('/register', data={'email': email, 'password': password, 'name': 'R'})


def test_contracts_page_requires_login(client):
    r = client.get('/contracts', follow_redirects=False)
    assert r.status_code in (302, 303)
    assert '/login' in r.headers.get('Location', '')


def test_api_my_empty(client):
    _register(client)
    r = client.get('/api/contracts/my')
    assert r.status_code == 200
    data = r.get_json()
    assert data['success'] and data['contracts'] == []


def test_api_get_foreign_contract_returns_404(client, app):
    from contracts.storage import ContractStorage
    a = User(email='a@a.kz', name='A'); a.set_password('pw12345')
    db.session.add(a); db.session.commit()
    c = ContractStorage().save_generated(user_id=a.id, contract_type='sale', text='T')
    _register(client, 'b@b.kz')
    r = client.get(f'/api/contracts/{c.id}')
    assert r.status_code == 404


def test_api_patch_updates_text_and_recomputes_hash(client, app):
    _register(client)
    from contracts.storage import ContractStorage
    uid = User.query.filter_by(email='r@r.kz').first().id
    c = ContractStorage().save_generated(user_id=uid, contract_type='sale', text='OLD')
    old_hash = c.hash_sha256
    r = client.patch(f'/api/contracts/{c.id}',
                     data=json.dumps({'text': 'NEW', 'status': 'ready'}),
                     content_type='application/json')
    assert r.status_code == 200
    data = r.get_json()
    assert data['contract']['status'] == 'ready'
    assert data['contract']['hash_sha256'] != old_hash


def test_api_delete(client, app):
    _register(client)
    from contracts.storage import ContractStorage
    uid = User.query.filter_by(email='r@r.kz').first().id
    c = ContractStorage().save_generated(user_id=uid, contract_type='sale', text='T')
    r = client.delete(f'/api/contracts/{c.id}')
    assert r.status_code == 200
    assert ContractStorage().get_for_user(c.id, user_id=uid) is None

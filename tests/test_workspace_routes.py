from database.models import db, User
from contracts.storage import ContractStorage


def _register(client, email='ws@u.kz'):
    client.post('/register', data={'email': email, 'password': 'pw12345', 'name': 'W'})


def test_workspace_requires_login(client):
    r = client.get('/contracts/1', follow_redirects=False)
    assert r.status_code in (302, 303)


def test_workspace_404_for_foreign(client, app):
    a = User(email='ao@a.kz', name='A'); a.set_password('pw12345')
    db.session.add(a); db.session.commit()
    c = ContractStorage().save_generated(user_id=a.id, contract_type='sale', text='T')
    _register(client, 'b@b.kz')
    r = client.get(f'/contracts/{c.id}')
    assert r.status_code == 404


def test_workspace_renders_for_owner(client, app):
    _register(client, 'o@o.kz')
    uid = User.query.filter_by(email='o@o.kz').first().id
    c = ContractStorage().save_generated(user_id=uid, contract_type='sale', text='# Title\nbody')
    r = client.get(f'/contracts/{c.id}')
    assert r.status_code == 200
    assert b'contract-text' in r.data
    assert b'ws-split' in r.data

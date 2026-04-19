from database.models import db, User


def test_user_password_hashing(app):
    u = User(email='a@b.kz', name='Test')
    u.set_password('secret123')
    db.session.add(u)
    db.session.commit()
    assert u.password_hash != 'secret123'
    assert u.check_password('secret123')
    assert not u.check_password('wrong')


def test_user_email_unique(app):
    u1 = User(email='x@y.kz', name='A'); u1.set_password('p1')
    db.session.add(u1); db.session.commit()
    u2 = User(email='x@y.kz', name='B'); u2.set_password('p2')
    db.session.add(u2)
    import pytest
    from sqlalchemy.exc import IntegrityError
    with pytest.raises(IntegrityError):
        db.session.commit()


def test_register_creates_user(client):
    r = client.post('/register', data={
        'email': 'new@u.kz', 'password': 'pw12345', 'name': 'New'
    }, follow_redirects=False)
    assert r.status_code in (302, 303)
    from database.models import User
    assert User.query.filter_by(email='new@u.kz').first() is not None


def test_register_duplicate_email_shows_error(client):
    client.post('/register', data={'email': 'dup@u.kz', 'password': 'pw12345', 'name': 'A'})
    r = client.post('/register', data={'email': 'dup@u.kz', 'password': 'pw67890', 'name': 'B'})
    assert r.status_code == 200  # re-rendered form with error


def test_login_success_sets_session(client):
    client.post('/register', data={'email': 'log@u.kz', 'password': 'pw12345', 'name': 'L'})
    client.get('/logout')
    r = client.post('/login', data={'email': 'log@u.kz', 'password': 'pw12345'}, follow_redirects=False)
    assert r.status_code in (302, 303)


def test_login_wrong_password(client):
    client.post('/register', data={'email': 'wp@u.kz', 'password': 'pw12345', 'name': 'W'})
    client.get('/logout')
    r = client.post('/login', data={'email': 'wp@u.kz', 'password': 'WRONG'})
    assert r.status_code == 200


def test_logout(client):
    client.post('/register', data={'email': 'lo@u.kz', 'password': 'pw12345', 'name': 'L'})
    r = client.get('/logout', follow_redirects=False)
    assert r.status_code in (302, 303)

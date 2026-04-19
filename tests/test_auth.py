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

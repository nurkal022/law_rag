# Contracts Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Refactor contracts module into typed registry, add user auth, persist contracts with structured fields ready for smart-contract integration, redesign UI in existing LawVision style.

**Architecture:** Flask-Login for auth (User model + `blueprints/auth/`), new `Contract` SQLAlchemy model with JSON fields for parties/obligations/financial terms/signature/hash, `contracts/types/` registry split per type, new `storage.py` + `structurer.py`, existing `generator.py`/`analyzer.py` consume registry unchanged in API. Frontend keeps Bootstrap 5 + custom CSS; toasts, skeleton loaders, A4-style result card, new "My contracts" tab.

**Tech Stack:** Flask, Flask-SQLAlchemy, Flask-Login, Werkzeug security, Bootstrap 5, Font Awesome, python-docx, pytest.

Spec: [2026-04-19-contracts-redesign-design.md](../specs/2026-04-19-contracts-redesign-design.md)

---

## File Structure

**New files:**
- `blueprints/auth/__init__.py`
- `blueprints/auth/routes.py`
- `templates/auth/login.html`
- `templates/auth/register.html`
- `templates/auth/profile.html`
- `contracts/types/__init__.py` (registry assembly)
- `contracts/types/base.py` (dataclass + common fields)
- `contracts/types/sale.py`
- `contracts/types/lease.py`
- `contracts/types/services.py`
- `contracts/types/employment.py`
- `contracts/types/loan.py`
- `contracts/types/supply.py`
- `contracts/types/construction.py`
- `contracts/types/nda.py`
- `contracts/types/agency.py`
- `contracts/storage.py`
- `contracts/structurer.py`
- `tests/__init__.py`
- `tests/conftest.py`
- `tests/test_auth.py`
- `tests/test_contracts_storage.py`
- `tests/test_contract_types_registry.py`
- `tests/test_contract_structure.py`
- `static/css/contracts.css` (moves inline CSS out)
- `static/js/contracts.js` (moves inline JS out)

**Modified files:**
- `database/models.py` — add User, Contract
- `app.py` — init Flask-Login, register auth blueprint, login_required on contracts routes, new CRUD routes, save on generate/analyze
- `contracts/__init__.py` — export new classes
- `contracts/templates.py` — thin wrapper over types registry
- `contracts/generator.py` — use registry (API unchanged)
- `templates/base.html` — navbar with user dropdown
- `templates/contracts.html` — redesign with 3 tabs, toasts, A4 card, skeleton
- `requirements.txt` — Flask-Login, python-docx

---

## Phase 1: Test infrastructure

### Task 1.1: Pytest setup

**Files:**
- Create: `tests/__init__.py` (empty)
- Create: `tests/conftest.py`
- Modify: `requirements.txt`

- [ ] **Step 1: Add test dependencies to requirements.txt**

Append:
```
pytest>=7.4
pytest-flask>=1.3
Flask-Login>=0.6
python-docx>=1.0
```

- [ ] **Step 2: Install**

```bash
pip install pytest pytest-flask Flask-Login python-docx
```

- [ ] **Step 3: Create empty `tests/__init__.py`**

```python
```

- [ ] **Step 4: Create `tests/conftest.py`**

```python
import os
import pytest
os.environ['TESTING'] = '1'
os.environ['DATABASE_URL'] = 'sqlite:///:memory:'

from app import app as flask_app
from database.models import db


@pytest.fixture
def app():
    flask_app.config.update({
        'TESTING': True,
        'SQLALCHEMY_DATABASE_URI': 'sqlite:///:memory:',
        'WTF_CSRF_ENABLED': False,
        'SECRET_KEY': 'test-secret',
    })
    with flask_app.app_context():
        db.create_all()
        yield flask_app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()
```

- [ ] **Step 5: Run pytest to verify setup**

```bash
pytest tests/ -v
```
Expected: 0 tests collected, no errors.

- [ ] **Step 6: Commit**

```bash
git add tests/__init__.py tests/conftest.py requirements.txt
git commit -m "chore: pytest setup + Flask-Login/python-docx deps"
```

---

## Phase 2: User model + auth foundation

### Task 2.1: User model

**Files:**
- Modify: `database/models.py`
- Test: `tests/test_auth.py`

- [ ] **Step 1: Write failing test `tests/test_auth.py`**

```python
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
```

- [ ] **Step 2: Run — expect fail**

```bash
pytest tests/test_auth.py -v
```
Expected: ImportError / `User` not found.

- [ ] **Step 3: Add User to `database/models.py`**

After imports, add:
```python
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
```

After `db = SQLAlchemy()`:
```python
class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    name = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login_at = db.Column(db.DateTime)

    def set_password(self, plain: str) -> None:
        self.password_hash = generate_password_hash(plain)

    def check_password(self, plain: str) -> bool:
        return check_password_hash(self.password_hash, plain)

    def to_dict(self):
        return {
            'id': self.id,
            'email': self.email,
            'name': self.name,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }
```

- [ ] **Step 4: Run tests — expect pass**

```bash
pytest tests/test_auth.py -v
```
Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add database/models.py tests/test_auth.py
git commit -m "feat: User model with password hashing"
```

### Task 2.2: Flask-Login integration + auth blueprint

**Files:**
- Create: `blueprints/auth/__init__.py`
- Create: `blueprints/auth/routes.py`
- Modify: `app.py`
- Test: `tests/test_auth.py`

- [ ] **Step 1: Write failing tests (append to `tests/test_auth.py`)**

```python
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
    assert r.status_code == 200  # rendered form with error
    assert b'email' in r.data.lower()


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
```

- [ ] **Step 2: Run — expect fail**

```bash
pytest tests/test_auth.py -v
```
Expected: 404 on /register, /login, /logout.

- [ ] **Step 3: Create `blueprints/auth/__init__.py`**

```python
from .routes import auth_bp

__all__ = ['auth_bp']
```

- [ ] **Step 4: Create `blueprints/auth/routes.py`**

```python
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required, current_user
from datetime import datetime
from database.models import db, User

auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('contracts_page'))
    error = None
    if request.method == 'POST':
        email = (request.form.get('email') or '').strip().lower()
        password = request.form.get('password') or ''
        name = (request.form.get('name') or '').strip()
        if not email or '@' not in email:
            error = 'Введите корректный email'
        elif len(password) < 6:
            error = 'Пароль должен быть минимум 6 символов'
        elif User.query.filter_by(email=email).first():
            error = 'Пользователь с таким email уже зарегистрирован'
        else:
            u = User(email=email, name=name or email.split('@')[0])
            u.set_password(password)
            u.last_login_at = datetime.utcnow()
            db.session.add(u)
            db.session.commit()
            login_user(u, remember=True)
            nxt = request.args.get('next') or url_for('contracts_page')
            return redirect(nxt)
    return render_template('auth/register.html', error=error)


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('contracts_page'))
    error = None
    if request.method == 'POST':
        email = (request.form.get('email') or '').strip().lower()
        password = request.form.get('password') or ''
        u = User.query.filter_by(email=email).first()
        if u and u.check_password(password):
            u.last_login_at = datetime.utcnow()
            db.session.commit()
            login_user(u, remember=True)
            nxt = request.args.get('next') or url_for('contracts_page')
            return redirect(nxt)
        error = 'Неверный email или пароль'
    return render_template('auth/login.html', error=error)


@auth_bp.route('/logout')
def logout():
    logout_user()
    return redirect(url_for('index'))


@auth_bp.route('/profile')
@login_required
def profile():
    from database.models import Contract
    count = Contract.query.filter_by(user_id=current_user.id).count() if hasattr(db.Model, 'metadata') and 'contracts' in db.Model.metadata.tables else 0
    return render_template('auth/profile.html', user=current_user, contracts_count=count)
```

- [ ] **Step 5: Wire into `app.py`**

In `app.py` near other imports:
```python
from flask_login import LoginManager
```

After `db.init_app(app)`:
```python
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'auth.login'
login_manager.login_message = 'Войдите, чтобы продолжить'

@login_manager.user_loader
def load_user(user_id):
    from database.models import User
    return User.query.get(int(user_id))

from blueprints.auth import auth_bp
app.register_blueprint(auth_bp)
```

- [ ] **Step 6: Create minimal `templates/auth/login.html`** (final styling in Phase 6)

```html
{% extends "base.html" %}
{% block content %}
<div class="container" style="max-width:400px;margin-top:4rem">
  <h3>Войти</h3>
  {% if error %}<div class="alert alert-danger">{{ error }}</div>{% endif %}
  <form method="post">
    <input class="form-control mb-2" name="email" type="email" placeholder="Email" required>
    <input class="form-control mb-2" name="password" type="password" placeholder="Пароль" required>
    <button class="btn btn-primary w-100">Войти</button>
  </form>
  <p class="mt-3 text-muted">Нет аккаунта? <a href="{{ url_for('auth.register') }}">Регистрация</a></p>
</div>
{% endblock %}
```

- [ ] **Step 7: Create minimal `templates/auth/register.html`**

```html
{% extends "base.html" %}
{% block content %}
<div class="container" style="max-width:400px;margin-top:4rem">
  <h3>Регистрация</h3>
  {% if error %}<div class="alert alert-danger">{{ error }}</div>{% endif %}
  <form method="post">
    <input class="form-control mb-2" name="name" placeholder="Имя">
    <input class="form-control mb-2" name="email" type="email" placeholder="Email" required>
    <input class="form-control mb-2" name="password" type="password" placeholder="Пароль (мин. 6)" required minlength="6">
    <button class="btn btn-primary w-100">Создать аккаунт</button>
  </form>
  <p class="mt-3 text-muted">Уже есть аккаунт? <a href="{{ url_for('auth.login') }}">Войти</a></p>
</div>
{% endblock %}
```

- [ ] **Step 8: Create minimal `templates/auth/profile.html`**

```html
{% extends "base.html" %}
{% block content %}
<div class="container" style="max-width:600px;margin-top:3rem">
  <h3>Профиль</h3>
  <p><strong>Имя:</strong> {{ user.name }}</p>
  <p><strong>Email:</strong> {{ user.email }}</p>
  <p><strong>Договоров сохранено:</strong> {{ contracts_count }}</p>
  <a href="{{ url_for('auth.logout') }}" class="btn btn-outline-secondary">Выйти</a>
</div>
{% endblock %}
```

- [ ] **Step 9: Run tests**

```bash
pytest tests/test_auth.py -v
```
Expected: 7 passed.

- [ ] **Step 10: Commit**

```bash
git add blueprints/auth templates/auth app.py tests/test_auth.py
git commit -m "feat: auth blueprint with Flask-Login (register/login/logout/profile)"
```

---

## Phase 3: Contract model + storage

### Task 3.1: Contract model

**Files:**
- Modify: `database/models.py`
- Test: `tests/test_contracts_storage.py`

- [ ] **Step 1: Write failing test `tests/test_contracts_storage.py`**

```python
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
```

- [ ] **Step 2: Run — expect fail**

```bash
pytest tests/test_contracts_storage.py -v
```

- [ ] **Step 3: Add Contract to `database/models.py`**

```python
import hashlib


class Contract(db.Model):
    __tablename__ = 'contracts'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    contract_type = db.Column(db.String(50), nullable=False)
    title = db.Column(db.String(500))
    language = db.Column(db.String(2), default='ru')
    text = db.Column(db.Text)
    parties = db.Column(db.JSON)
    obligations = db.Column(db.JSON)
    financial_terms = db.Column(db.JSON)
    effective_date = db.Column(db.Date)
    expires_at = db.Column(db.Date)
    status = db.Column(db.String(20), default='draft', nullable=False)
    signature_data = db.Column(db.JSON)
    hash_sha256 = db.Column(db.String(64))
    source = db.Column(db.String(20))  # generated / uploaded
    analysis = db.Column(db.JSON)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def update_hash(self) -> None:
        self.hash_sha256 = hashlib.sha256((self.text or '').encode('utf-8')).hexdigest()

    def to_dict(self, include_text: bool = True) -> dict:
        d = {
            'id': self.id,
            'user_id': self.user_id,
            'contract_type': self.contract_type,
            'title': self.title,
            'language': self.language,
            'parties': self.parties,
            'obligations': self.obligations,
            'financial_terms': self.financial_terms,
            'effective_date': self.effective_date.isoformat() if self.effective_date else None,
            'expires_at': self.expires_at.isoformat() if self.expires_at else None,
            'status': self.status,
            'signature_data': self.signature_data,
            'hash_sha256': self.hash_sha256,
            'source': self.source,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_text:
            d['text'] = self.text
            d['analysis'] = self.analysis
        else:
            d['preview'] = (self.text or '')[:240]
        return d
```

- [ ] **Step 4: Run tests — expect pass**

```bash
pytest tests/test_contracts_storage.py -v
```

- [ ] **Step 5: Commit**

```bash
git add database/models.py tests/test_contracts_storage.py
git commit -m "feat: Contract model with JSON fields and sha256 hash"
```

### Task 3.2: Storage layer

**Files:**
- Create: `contracts/storage.py`
- Test: `tests/test_contracts_storage.py`

- [ ] **Step 1: Append failing tests**

```python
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
```

- [ ] **Step 2: Run — expect fail**

- [ ] **Step 3: Create `contracts/storage.py`**

```python
from typing import Optional, List
from database.models import db, Contract


class ContractStorage:
    """CRUD for Contract model. All operations enforce ownership."""

    ALLOWED_UPDATE_FIELDS = {
        'title', 'text', 'parties', 'obligations', 'financial_terms',
        'effective_date', 'expires_at', 'status', 'language',
    }
    ALLOWED_STATUSES = {'draft', 'ready', 'signed', 'active', 'completed', 'cancelled'}

    def save_generated(self, *, user_id: int, contract_type: str, text: str,
                       title: str = None, language: str = 'ru',
                       parties=None, obligations=None, financial_terms=None) -> Contract:
        c = Contract(
            user_id=user_id, contract_type=contract_type, text=text,
            title=title or f'{contract_type} — черновик',
            language=language, source='generated',
            parties=parties, obligations=obligations, financial_terms=financial_terms,
        )
        c.update_hash()
        db.session.add(c); db.session.commit()
        return c

    def save_uploaded(self, *, user_id: int, text: str, contract_type: str = None,
                      analysis: dict = None, title: str = None) -> Contract:
        c = Contract(
            user_id=user_id, contract_type=contract_type or 'other',
            text=text, title=title or 'Загруженный договор',
            source='uploaded', analysis=analysis,
        )
        c.update_hash()
        db.session.add(c); db.session.commit()
        return c

    def get_for_user(self, contract_id: int, *, user_id: int) -> Optional[Contract]:
        return Contract.query.filter_by(id=contract_id, user_id=user_id).first()

    def list_for_user(self, *, user_id: int, contract_type: str = None,
                      status: str = None, limit: int = 50, offset: int = 0) -> List[Contract]:
        q = Contract.query.filter_by(user_id=user_id)
        if contract_type:
            q = q.filter_by(contract_type=contract_type)
        if status:
            q = q.filter_by(status=status)
        return q.order_by(Contract.updated_at.desc()).limit(limit).offset(offset).all()

    def count_for_user(self, *, user_id: int) -> int:
        return Contract.query.filter_by(user_id=user_id).count()

    def update(self, contract_id: int, *, user_id: int, **fields) -> Optional[Contract]:
        c = self.get_for_user(contract_id, user_id=user_id)
        if not c:
            return None
        text_changed = False
        for k, v in fields.items():
            if k not in self.ALLOWED_UPDATE_FIELDS:
                continue
            if k == 'status' and v not in self.ALLOWED_STATUSES:
                continue
            if k == 'text':
                text_changed = c.text != v
            setattr(c, k, v)
        if text_changed:
            c.update_hash()
        db.session.commit()
        return c

    def delete(self, contract_id: int, *, user_id: int) -> bool:
        c = self.get_for_user(contract_id, user_id=user_id)
        if not c:
            return False
        db.session.delete(c); db.session.commit()
        return True
```

- [ ] **Step 4: Run tests — expect pass**

```bash
pytest tests/test_contracts_storage.py -v
```

- [ ] **Step 5: Commit**

```bash
git add contracts/storage.py tests/test_contracts_storage.py
git commit -m "feat: ContractStorage CRUD with ownership checks"
```

---

## Phase 4: Types registry refactor

### Task 4.1: Base dataclass + registry scaffold

**Files:**
- Create: `contracts/types/__init__.py`
- Create: `contracts/types/base.py`
- Test: `tests/test_contract_types_registry.py`

- [ ] **Step 1: Write failing test**

```python
from contracts.types import REGISTRY, COMMON_FIELDS, get_type, all_types_info


def test_registry_has_all_nine_types():
    expected = {'sale', 'lease', 'services', 'employment', 'loan',
                'supply', 'construction', 'nda', 'agency'}
    assert set(REGISTRY.keys()) == expected


def test_get_type_returns_full_data():
    t = get_type('sale')
    assert t.id == 'sale'
    assert t.name_ru and t.name_kz and t.name_en
    assert t.legal_basis
    assert len(t.sections) > 0
    assert len(t.fields) > 0


def test_unknown_type_raises():
    import pytest
    with pytest.raises(KeyError):
        get_type('does_not_exist')


def test_all_types_info_matches_legacy_shape():
    info = all_types_info()
    assert isinstance(info, list)
    sample = next(i for i in info if i['id'] == 'sale')
    for k in ('id', 'name_ru', 'name_kz', 'name_en', 'icon',
              'description_ru', 'description_kz', 'description_en'):
        assert k in sample
```

- [ ] **Step 2: Run — expect fail (ImportError)**

- [ ] **Step 3: Create `contracts/types/base.py`**

```python
from dataclasses import dataclass, field
from typing import List, Dict, Any


@dataclass(frozen=True)
class ContractType:
    id: str
    name_ru: str
    name_kz: str
    name_en: str
    icon: str
    description_ru: str
    description_kz: str
    description_en: str
    legal_basis: str
    sections: tuple
    fields: tuple  # tuple of dicts

    def to_info(self) -> dict:
        return {
            'id': self.id,
            'name_ru': self.name_ru, 'name_kz': self.name_kz, 'name_en': self.name_en,
            'icon': self.icon,
            'description_ru': self.description_ru,
            'description_kz': self.description_kz,
            'description_en': self.description_en,
        }

    def to_full(self) -> dict:
        d = self.to_info()
        d.update({
            'legal_basis': self.legal_basis,
            'sections': list(self.sections),
            'fields': [dict(f) for f in self.fields],
        })
        return d


# Common fields present in every contract
COMMON_FIELDS = (
    {'name': 'party_a_name', 'label_ru': 'Наименование стороны А', 'label_kz': 'А тарабының атауы', 'label_en': 'Party A Name', 'type': 'text', 'required': True},
    {'name': 'party_a_iin_bin', 'label_ru': 'ИИН/БИН стороны А', 'label_kz': 'А тарабының ЖСН/БСН', 'label_en': 'Party A IIN/BIN', 'type': 'text', 'required': True},
    {'name': 'party_a_address', 'label_ru': 'Адрес стороны А', 'label_kz': 'А тарабының мекенжайы', 'label_en': 'Party A Address', 'type': 'text', 'required': True},
    {'name': 'party_b_name', 'label_ru': 'Наименование стороны Б', 'label_kz': 'Б тарабының атауы', 'label_en': 'Party B Name', 'type': 'text', 'required': True},
    {'name': 'party_b_iin_bin', 'label_ru': 'ИИН/БИН стороны Б', 'label_kz': 'Б тарабының ЖСН/БСН', 'label_en': 'Party B IIN/BIN', 'type': 'text', 'required': True},
    {'name': 'party_b_address', 'label_ru': 'Адрес стороны Б', 'label_kz': 'Б тарабының мекенжайы', 'label_en': 'Party B Address', 'type': 'text', 'required': True},
    {'name': 'contract_date', 'label_ru': 'Дата заключения', 'label_kz': 'Жасасу күні', 'label_en': 'Contract Date', 'type': 'date', 'required': True},
    {'name': 'city', 'label_ru': 'Город', 'label_kz': 'Қала', 'label_en': 'City', 'type': 'text', 'required': True},
)
```

NOTE: keep exact COMMON_FIELDS values copied verbatim from existing `contracts/templates.py` COMMON_FIELDS — replace this stub's values with the real ones before committing.

- [ ] **Step 4: Create `contracts/types/__init__.py`**

```python
from .base import ContractType, COMMON_FIELDS
from .sale import CONTRACT_TYPE as SALE
from .lease import CONTRACT_TYPE as LEASE
from .services import CONTRACT_TYPE as SERVICES
from .employment import CONTRACT_TYPE as EMPLOYMENT
from .loan import CONTRACT_TYPE as LOAN
from .supply import CONTRACT_TYPE as SUPPLY
from .construction import CONTRACT_TYPE as CONSTRUCTION
from .nda import CONTRACT_TYPE as NDA
from .agency import CONTRACT_TYPE as AGENCY

REGISTRY = {
    t.id: t for t in (SALE, LEASE, SERVICES, EMPLOYMENT, LOAN,
                      SUPPLY, CONSTRUCTION, NDA, AGENCY)
}


def get_type(type_id: str) -> ContractType:
    if type_id not in REGISTRY:
        raise KeyError(f'Unknown contract type: {type_id}')
    return REGISTRY[type_id]


def all_types_info() -> list:
    return [t.to_info() for t in REGISTRY.values()]


__all__ = ['ContractType', 'COMMON_FIELDS', 'REGISTRY',
           'get_type', 'all_types_info']
```

- [ ] **Step 5: Commit scaffold (tests still fail)**

```bash
git add contracts/types/base.py contracts/types/__init__.py tests/test_contract_types_registry.py
git commit -m "chore: contracts/types registry scaffold (types not yet migrated)"
```

### Task 4.2: Migrate all 9 types

**Files:**
- Create: `contracts/types/sale.py`, `lease.py`, `services.py`, `employment.py`, `loan.py`, `supply.py`, `construction.py`, `nda.py`, `agency.py`

- [ ] **Step 1: For each type, create file of form:**

Example `contracts/types/sale.py`:
```python
from .base import ContractType

CONTRACT_TYPE = ContractType(
    id='sale',
    name_ru='Купля-продажа',
    name_kz='Сатып алу-сату',
    name_en='Sale',
    icon='fa-shopping-cart',
    description_ru='...',   # copy from existing templates.py
    description_kz='...',
    description_en='...',
    legal_basis='ГК РК Особенная часть, глава 25',
    sections=(
        'Предмет договора',
        # ... copy verbatim from templates.py
    ),
    fields=(
        {'name': 'item_description', 'label_ru': '...', 'label_kz': '...', 'label_en': '...', 'type': 'textarea', 'required': True},
        # ... copy verbatim
    ),
)
```

**Source of truth:** `contracts/templates.py` — `CONTRACT_TYPES` dict. For each of the 9 keys, copy `sections` and type-specific `fields` arrays verbatim into the corresponding new file. Do not rename field names — generator/analyzer prompts depend on them.

Do this for all 9 types. Do not modify `contracts/templates.py` yet.

- [ ] **Step 2: Run registry tests — expect pass**

```bash
pytest tests/test_contract_types_registry.py -v
```
Expected: 4 passed.

- [ ] **Step 3: Commit**

```bash
git add contracts/types/
git commit -m "feat: split contracts into 9 per-type modules"
```

### Task 4.3: Thin-wrapper `templates.py` over registry

**Files:**
- Modify: `contracts/templates.py`

- [ ] **Step 1: Add compatibility test (append to registry test)**

```python
from contracts.templates import ContractTemplates


def test_legacy_contracttemplates_api_still_works():
    t = ContractTemplates()
    types = t.get_all_types()
    assert any(x['id'] == 'sale' for x in types)
    fields = t.get_fields('sale')
    assert any(f['name'] == 'party_a_name' for f in fields)
    sections = t.get_sections('sale')
    assert 'Предмет договора' in sections
    info = t.get_type_info('sale')
    assert info['id'] == 'sale'
    prompt = t.get_prompt_template('sale', 'ru')
    assert 'Купля' in prompt or 'продажа' in prompt.lower()


def test_legacy_unknown_type_raises_valueerror():
    import pytest
    t = ContractTemplates()
    with pytest.raises(ValueError):
        t.get_fields('zzz')
```

- [ ] **Step 2: Run — expect legacy tests to fail once templates.py is rewritten**

- [ ] **Step 3: Rewrite `contracts/templates.py`**

```python
"""Thin compatibility wrapper over contracts.types registry."""
from .types import REGISTRY, COMMON_FIELDS, get_type, all_types_info


class ContractTemplates:
    """Legacy API — preserved for generator.py/analyzer.py/routes."""

    COMMON_FIELDS = list(COMMON_FIELDS)

    def get_all_types(self):
        return all_types_info()

    def get_fields(self, contract_type):
        try:
            t = get_type(contract_type)
        except KeyError:
            raise ValueError(f'Неизвестный тип договора: {contract_type}')
        return list(COMMON_FIELDS) + [dict(f) for f in t.fields]

    def get_sections(self, contract_type):
        try:
            t = get_type(contract_type)
        except KeyError:
            raise ValueError(f'Неизвестный тип договора: {contract_type}')
        return list(t.sections)

    def get_type_info(self, contract_type):
        try:
            t = get_type(contract_type)
        except KeyError:
            raise ValueError(f'Неизвестный тип договора: {contract_type}')
        return t.to_full()

    def get_prompt_template(self, contract_type, language='ru'):
        try:
            t = get_type(contract_type)
        except KeyError:
            raise ValueError(f'Неизвестный тип договора: {contract_type}')

        sections_list = '\n'.join(f'  {i+1}. {s}' for i, s in enumerate(t.sections))
        field_names = [f['name'] for f in list(COMMON_FIELDS) + list(t.fields)]
        field_placeholders = '\n'.join(f'  - {{{n}}}' for n in field_names)
        contract_name = getattr(t, f'name_{language}', t.name_ru)

        if language == 'kz':
            return (
                f'Қазақстан Республикасының заңнамасына сәйкес "{contract_name}" шартының '
                f'толық мәтінін құрастырыңыз.\n\n'
                f'Құқықтық негіз: {t.legal_basis}\n\n'
                f'Шарт құрылымы:\n{sections_list}\n\n'
                f'Толтыру деректері:\n{field_placeholders}\n\n'
                f'Ресми заңдық стильді қолданыңыз, әр бөлімді нөмірлеңіз, тараптардың қол қою блогын қосыңыз.\n'
            )
        if language == 'en':
            return (
                f'Draft a complete "{contract_name}" agreement per the laws of the Republic of Kazakhstan.\n\n'
                f'Legal basis: {t.legal_basis}\n\n'
                f'Structure:\n{sections_list}\n\n'
                f'Data to fill in:\n{field_placeholders}\n\n'
                f'Use formal legal style, number sections, add signature block.\n'
            )
        return (
            f'Составь полный текст договора "{contract_name}" в соответствии с законодательством РК.\n\n'
            f'Правовая основа: {t.legal_basis}\n\n'
            f'Структура договора:\n{sections_list}\n\n'
            f'Данные для заполнения:\n{field_placeholders}\n\n'
            f'Используй официальный юридический стиль, нумеруй разделы и пункты, '
            f'включи блок подписей и реквизиты сторон.\n'
        )
```

- [ ] **Step 4: Run full contract tests**

```bash
pytest tests/test_contract_types_registry.py tests/test_contracts_storage.py -v
```
Expected: all pass.

- [ ] **Step 5: Smoke — old routes still work**

```bash
python -c "from contracts import ContractTemplates; t = ContractTemplates(); print(len(t.get_all_types()), len(t.get_fields('sale')))"
```
Expected: `9 <N>` where N matches original field count for sale (common + sale-specific).

- [ ] **Step 6: Commit**

```bash
git add contracts/templates.py tests/test_contract_types_registry.py
git commit -m "refactor: templates.py becomes thin wrapper over types registry"
```

---

## Phase 5: Contract CRUD routes + login-gating

### Task 5.1: Ownership-aware CRUD routes

**Files:**
- Modify: `app.py`
- Test: new `tests/test_contracts_routes.py`

- [ ] **Step 1: Write failing tests `tests/test_contracts_routes.py`**

```python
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


def test_api_patch_updates_text(client, app):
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
```

- [ ] **Step 2: Run — expect fail**

- [ ] **Step 3: Modify `app.py` contract routes**

Add at top of contract routes section:
```python
from flask_login import login_required, current_user
from contracts.storage import ContractStorage

contract_storage = ContractStorage()
```

Replace `@app.route('/contracts')` decorator block with `@login_required`:
```python
@app.route('/contracts')
@login_required
def contracts_page():
    types = contract_templates.get_all_types()
    count = contract_storage.count_for_user(user_id=current_user.id)
    return render_template('contracts.html', contract_types=types, contracts_count=count)
```

Replace `generate_contract()` to save on success:
```python
@app.route('/api/contracts/generate', methods=['POST'])
@login_required
def generate_contract():
    if not contract_generator:
        return jsonify({'success': False, 'error': 'Генератор договоров не инициализирован'}), 503
    data = request.get_json() or {}
    contract_type = data.pop('contract_type', None)
    language = data.pop('language', 'ru')
    if not contract_type:
        return jsonify({'success': False, 'error': 'Не указан тип договора'}), 400
    if rag_initialized and retriever:
        contract_generator.retriever = retriever
    result = contract_generator.generate(contract_type, data, language)
    if result.get('success'):
        title = data.get('party_a_name') and data.get('party_b_name') and \
                f"{data['party_a_name']} — {data['party_b_name']}" or None
        saved = contract_storage.save_generated(
            user_id=current_user.id, contract_type=contract_type,
            text=result.get('contract_text', ''), language=language, title=title,
        )
        result['contract_id'] = saved.id
    return jsonify(result)
```

Replace `analyze_contract()` to save on success:
```python
@app.route('/api/contracts/analyze', methods=['POST'])
@login_required
def analyze_contract():
    if not contract_analyzer:
        return jsonify({'success': False, 'error': 'Анализатор договоров не инициализирован'}), 503
    text = ''
    contract_type = None
    if 'file' in request.files:
        file = request.files['file']
        if file.filename:
            text = contract_analyzer.extract_text_from_file(file)
            contract_type = request.form.get('contract_type')
    else:
        data = request.get_json() or {}
        text = data.get('text', '')
        contract_type = data.get('contract_type')
    if not text or len(text.strip()) < 50:
        return jsonify({'success': False, 'error': 'Текст договора слишком короткий или не удалось извлечь текст из файла'}), 400
    if rag_initialized and retriever:
        contract_analyzer.retriever = retriever
    result = contract_analyzer.analyze(text, contract_type)
    if result.get('success'):
        saved = contract_storage.save_uploaded(
            user_id=current_user.id, text=text,
            contract_type=contract_type or result.get('analysis', {}).get('contract_type_detected'),
            analysis=result.get('analysis'),
        )
        result['contract_id'] = saved.id
    return jsonify(result)
```

Add new CRUD routes after analyze_contract:
```python
@app.route('/api/contracts/my')
@login_required
def my_contracts():
    ct = request.args.get('type') or None
    status = request.args.get('status') or None
    limit = min(int(request.args.get('limit', 50)), 100)
    offset = int(request.args.get('offset', 0))
    items = contract_storage.list_for_user(
        user_id=current_user.id, contract_type=ct, status=status,
        limit=limit, offset=offset,
    )
    total = contract_storage.count_for_user(user_id=current_user.id)
    return jsonify({
        'success': True,
        'contracts': [c.to_dict(include_text=False) for c in items],
        'total': total,
    })


@app.route('/api/contracts/<int:contract_id>')
@login_required
def get_contract(contract_id):
    c = contract_storage.get_for_user(contract_id, user_id=current_user.id)
    if not c:
        return jsonify({'success': False, 'error': 'Не найден'}), 404
    return jsonify({'success': True, 'contract': c.to_dict()})


@app.route('/api/contracts/<int:contract_id>', methods=['PATCH'])
@login_required
def update_contract(contract_id):
    data = request.get_json() or {}
    c = contract_storage.update(contract_id, user_id=current_user.id, **data)
    if not c:
        return jsonify({'success': False, 'error': 'Не найден'}), 404
    return jsonify({'success': True, 'contract': c.to_dict()})


@app.route('/api/contracts/<int:contract_id>', methods=['DELETE'])
@login_required
def delete_contract(contract_id):
    ok = contract_storage.delete(contract_id, user_id=current_user.id)
    if not ok:
        return jsonify({'success': False, 'error': 'Не найден'}), 404
    return jsonify({'success': True})
```

- [ ] **Step 4: Run all tests**

```bash
pytest tests/ -v
```
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add app.py tests/test_contracts_routes.py
git commit -m "feat: contract CRUD routes with login + save on generate/analyze"
```

---

## Phase 6: Structurer endpoint

### Task 6.1: Structurer service + route

**Files:**
- Create: `contracts/structurer.py`
- Modify: `app.py`
- Test: `tests/test_contract_structure.py`

- [ ] **Step 1: Write failing test**

```python
from contracts.structurer import ContractStructurer


class _FakeProvider:
    def chat_completion(self, messages, model, temperature, max_tokens):
        return {'content': '{"parties": [{"role": "buyer", "name": "Иванов"}], '
                '"obligations": [{"party": "buyer", "action": "pay", "amount": 100000}], '
                '"financial_terms": {"amount": 100000, "currency": "KZT"}}',
                'model': model}


def test_structurer_parses_json_response():
    s = ContractStructurer(provider=_FakeProvider())
    r = s.structure('ДОГОВОР КУПЛИ-ПРОДАЖИ ...')
    assert r['success']
    assert r['data']['parties'][0]['name'] == 'Иванов'
    assert r['data']['financial_terms']['currency'] == 'KZT'


def test_structurer_handles_markdown_wrapper():
    class P:
        def chat_completion(self, **k):
            return {'content': '```json\n{"parties": [], "obligations": [], "financial_terms": {}}\n```',
                    'model': 'x'}
    s = ContractStructurer(provider=P())
    r = s.structure('text...')
    assert r['success']
    assert r['data']['parties'] == []


def test_structurer_short_text_rejected():
    s = ContractStructurer(provider=_FakeProvider())
    r = s.structure('short')
    assert not r['success']
```

- [ ] **Step 2: Run — expect fail**

- [ ] **Step 3: Create `contracts/structurer.py`**

```python
import json
from typing import Optional
from config import Config


class ContractStructurer:
    """Extracts structured fields (parties/obligations/financial_terms) from free-text contracts."""

    def __init__(self, provider=None):
        self.provider = provider

    def structure(self, text: str) -> dict:
        if not self.provider:
            return {'success': False, 'error': 'LLM провайдер не настроен'}
        if not text or len(text.strip()) < 100:
            return {'success': False, 'error': 'Текст слишком короткий'}

        analysis_text = text[:8000]
        system_prompt = (
            'Вы — юрист-аналитик. Извлеките из текста договора ключевые структурированные данные. '
            'Верните СТРОГО JSON (без markdown):\n'
            '{\n'
            '  "parties": [{"role": "seller|buyer|lessor|lessee|employer|employee|...", '
            '"name": "...", "iin_bin": "...", "address": "...", "email": "..."}],\n'
            '  "obligations": [{"party": "role", "action": "...", "amount": число или null, "deadline": "YYYY-MM-DD or null"}],\n'
            '  "financial_terms": {"amount": число, "currency": "KZT|USD|EUR", '
            '"schedule": "upfront|monthly|installments|other", "schedule_details": "..."}\n'
            '}\n'
            'Если поля нет в тексте — используй null или пустую строку.'
        )
        try:
            resp = self.provider.chat_completion(
                messages=[
                    {'role': 'system', 'content': system_prompt},
                    {'role': 'user', 'content': f'Текст договора:\n\n{analysis_text}'},
                ],
                model=Config.LLM_MODEL, temperature=0.1, max_tokens=Config.MAX_TOKENS,
            )
            content = resp.get('content', '')
            if '```json' in content:
                content = content.split('```json')[1].split('```')[0]
            elif '```' in content:
                content = content.split('```')[1].split('```')[0]
            data = json.loads(content.strip())
            return {'success': True, 'data': data}
        except json.JSONDecodeError as e:
            return {'success': False, 'error': f'Не удалось распарсить ответ: {e}'}
        except Exception as e:
            return {'success': False, 'error': str(e)}
```

- [ ] **Step 4: Run unit tests**

```bash
pytest tests/test_contract_structure.py -v
```
Expected: 3 passed.

- [ ] **Step 5: Add route in `app.py`**

In init-providers section where `contract_generator` is built, also instantiate:
```python
from contracts.structurer import ContractStructurer
contract_structurer = None
```
Inside the provider setup block:
```python
contract_structurer = ContractStructurer(provider=provider)
```

Add route:
```python
@app.route('/api/contracts/<int:contract_id>/structure', methods=['POST'])
@login_required
def structure_contract(contract_id):
    if not contract_structurer:
        return jsonify({'success': False, 'error': 'Структуратор не инициализирован'}), 503
    c = contract_storage.get_for_user(contract_id, user_id=current_user.id)
    if not c:
        return jsonify({'success': False, 'error': 'Не найден'}), 404
    result = contract_structurer.structure(c.text or '')
    if result.get('success'):
        data = result['data']
        contract_storage.update(
            contract_id, user_id=current_user.id,
            parties=data.get('parties'),
            obligations=data.get('obligations'),
            financial_terms=data.get('financial_terms'),
        )
        result['contract'] = contract_storage.get_for_user(contract_id, user_id=current_user.id).to_dict()
    return jsonify(result)
```

- [ ] **Step 6: Commit**

```bash
git add contracts/structurer.py app.py tests/test_contract_structure.py
git commit -m "feat: contract structurer service + /structure endpoint"
```

---

## Phase 7: UI — auth pages (styled)

### Task 7.1: Login/register split-layout

**Files:**
- Modify: `templates/auth/login.html`, `templates/auth/register.html`
- Create: `static/css/auth.css`

- [ ] **Step 1: Create `static/css/auth.css`**

```css
.auth-wrap { display: grid; grid-template-columns: 1fr 1fr; min-height: 100vh; }
.auth-form-side { display: flex; align-items: center; justify-content: center; padding: 2rem; background: var(--bg, #fff); }
.auth-form-card { width: 100%; max-width: 380px; }
.auth-form-card h2 { font-size: 1.5rem; font-weight: 700; margin-bottom: 0.25rem; color: var(--text); }
.auth-form-card .subtitle { color: var(--text-secondary); font-size: 0.875rem; margin-bottom: 1.75rem; }

.auth-field { position: relative; margin-bottom: 1rem; }
.auth-field i { position: absolute; left: 0.875rem; top: 50%; transform: translateY(-50%); color: var(--text-secondary); font-size: 0.875rem; }
.auth-field input { width: 100%; padding: 0.75rem 0.875rem 0.75rem 2.5rem; border: 1.5px solid var(--border); border-radius: 10px; font-size: 0.9375rem; transition: border-color 0.15s, box-shadow 0.15s; background: #fff; }
.auth-field input:focus { outline: none; border-color: var(--primary); box-shadow: 0 0 0 3px rgba(79,110,247,0.12); }

.auth-btn { width: 100%; padding: 0.75rem; border: none; border-radius: 10px; background: linear-gradient(135deg, var(--primary), var(--accent, #6366f1)); color: #fff; font-weight: 600; font-size: 0.9375rem; cursor: pointer; transition: transform 0.1s, box-shadow 0.15s; }
.auth-btn:hover { transform: translateY(-1px); box-shadow: 0 6px 18px rgba(79,110,247,0.28); }

.auth-alt { text-align: center; margin-top: 1.25rem; color: var(--text-secondary); font-size: 0.875rem; }
.auth-alt a { color: var(--primary); font-weight: 600; text-decoration: none; }

.auth-error { background: #fef2f2; color: #b91c1c; border-left: 3px solid #dc2626; padding: 0.625rem 0.875rem; border-radius: 6px; font-size: 0.8125rem; margin-bottom: 1rem; }

.auth-hero-side { background: linear-gradient(135deg, var(--primary), var(--accent, #6366f1)); color: #fff; display: flex; flex-direction: column; justify-content: center; padding: 3rem; position: relative; overflow: hidden; }
.auth-hero-side::after { content: ''; position: absolute; right: -100px; bottom: -100px; width: 400px; height: 400px; background: rgba(255,255,255,0.06); border-radius: 50%; }
.auth-hero-logo { display: flex; align-items: center; gap: 0.75rem; margin-bottom: 2rem; font-size: 1.25rem; font-weight: 700; }
.auth-hero-logo img { width: 40px; height: 40px; }
.auth-hero-side h1 { font-size: 1.75rem; font-weight: 700; margin-bottom: 1rem; max-width: 400px; line-height: 1.3; }
.auth-hero-side .features { list-style: none; padding: 0; margin: 1.5rem 0 0; display: grid; gap: 0.75rem; max-width: 420px; }
.auth-hero-side .features li { display: flex; gap: 0.625rem; align-items: flex-start; font-size: 0.9375rem; opacity: 0.95; }
.auth-hero-side .features i { margin-top: 2px; }

@keyframes fadeInUp { from { opacity: 0; transform: translateY(12px); } to { opacity: 1; transform: translateY(0); } }
.auth-form-card { animation: fadeInUp 0.35s ease both; }

@media (max-width: 900px) {
  .auth-wrap { grid-template-columns: 1fr; }
  .auth-hero-side { display: none; }
}
```

- [ ] **Step 2: Rewrite `templates/auth/login.html`**

```html
{% extends "base.html" %}
{% block title %}Вход — LawVision{% endblock %}
{% block nav_hidden %}1{% endblock %}
{% block extra_css %}<link rel="stylesheet" href="{{ url_for('static', filename='css/auth.css') }}">{% endblock %}
{% block content %}
<div class="auth-wrap">
  <div class="auth-form-side">
    <div class="auth-form-card">
      <h2>С возвращением</h2>
      <p class="subtitle">Войдите, чтобы продолжить работу с договорами</p>
      {% if error %}<div class="auth-error">{{ error }}</div>{% endif %}
      <form method="post">
        <div class="auth-field"><i class="fas fa-envelope"></i>
          <input name="email" type="email" placeholder="email@domain.kz" required autofocus></div>
        <div class="auth-field"><i class="fas fa-lock"></i>
          <input name="password" type="password" placeholder="Пароль" required></div>
        <button class="auth-btn" type="submit">Войти</button>
      </form>
      <div class="auth-alt">Нет аккаунта? <a href="{{ url_for('auth.register') }}">Зарегистрируйтесь</a></div>
    </div>
  </div>
  <div class="auth-hero-side">
    <div class="auth-hero-logo">
      <img src="{{ url_for('static', filename='logo-icon.png') }}" alt="LawVision">
      LawVision
    </div>
    <h1>Правовая платформа для юристов Казахстана</h1>
    <ul class="features">
      <li><i class="fas fa-check-circle"></i> Генерация и анализ договоров по нормам РК</li>
      <li><i class="fas fa-check-circle"></i> История договоров в личном кабинете</li>
      <li><i class="fas fa-check-circle"></i> Правовая аналитика на базе ИИ</li>
    </ul>
  </div>
</div>
{% endblock %}
```

- [ ] **Step 3: Rewrite `templates/auth/register.html`** (identical structure)

```html
{% extends "base.html" %}
{% block title %}Регистрация — LawVision{% endblock %}
{% block nav_hidden %}1{% endblock %}
{% block extra_css %}<link rel="stylesheet" href="{{ url_for('static', filename='css/auth.css') }}">{% endblock %}
{% block content %}
<div class="auth-wrap">
  <div class="auth-form-side">
    <div class="auth-form-card">
      <h2>Создайте аккаунт</h2>
      <p class="subtitle">Бесплатный доступ к генератору и анализатору договоров</p>
      {% if error %}<div class="auth-error">{{ error }}</div>{% endif %}
      <form method="post">
        <div class="auth-field"><i class="fas fa-user"></i>
          <input name="name" placeholder="Ваше имя" autofocus></div>
        <div class="auth-field"><i class="fas fa-envelope"></i>
          <input name="email" type="email" placeholder="email@domain.kz" required></div>
        <div class="auth-field"><i class="fas fa-lock"></i>
          <input name="password" type="password" placeholder="Пароль (мин. 6 символов)" minlength="6" required></div>
        <button class="auth-btn" type="submit">Создать аккаунт</button>
      </form>
      <div class="auth-alt">Уже есть аккаунт? <a href="{{ url_for('auth.login') }}">Войти</a></div>
    </div>
  </div>
  <div class="auth-hero-side">
    <div class="auth-hero-logo">
      <img src="{{ url_for('static', filename='logo-icon.png') }}" alt="LawVision">
      LawVision
    </div>
    <h1>Ваш юрист на ИИ — всегда под рукой</h1>
    <ul class="features">
      <li><i class="fas fa-check-circle"></i> 9 типов договоров по законам РК</li>
      <li><i class="fas fa-check-circle"></i> Анализ рисков и соответствия</li>
      <li><i class="fas fa-check-circle"></i> Подготовлено к смарт-контрактам</li>
    </ul>
  </div>
</div>
{% endblock %}
```

- [ ] **Step 4: Manual smoke**

Start the app, visit `/login` and `/register` — verify split layout, fade-in, hero side visible on desktop, collapses on mobile (<900px).

- [ ] **Step 5: Commit**

```bash
git add static/css/auth.css templates/auth/login.html templates/auth/register.html
git commit -m "feat: split-layout auth pages with LawVision gradient hero"
```

### Task 7.2: Navbar with user dropdown

**Files:**
- Modify: `templates/base.html`

- [ ] **Step 1: Locate nav block in `templates/base.html`**

Grep for existing nav — add to the user area:

```html
{% if not self.nav_hidden() %}
  {% if current_user.is_authenticated %}
    <li class="nav-item dropdown">
      <a class="nav-link dropdown-toggle d-flex align-items-center gap-2" data-bs-toggle="dropdown" href="#">
        <span class="user-avatar" style="width:28px;height:28px;border-radius:50%;background:var(--primary);color:#fff;display:inline-flex;align-items:center;justify-content:center;font-size:0.75rem;font-weight:700">
          {{ (current_user.name or current_user.email)[0]|upper }}
        </span>
        <span class="d-none d-md-inline">{{ current_user.name or current_user.email }}</span>
      </a>
      <ul class="dropdown-menu dropdown-menu-end">
        <li><a class="dropdown-item" href="{{ url_for('contracts_page') }}#myTab"><i class="fas fa-folder me-2"></i> Мои договоры</a></li>
        <li><a class="dropdown-item" href="{{ url_for('auth.profile') }}"><i class="fas fa-user me-2"></i> Профиль</a></li>
        <li><hr class="dropdown-divider"></li>
        <li><a class="dropdown-item" href="{{ url_for('auth.logout') }}"><i class="fas fa-sign-out-alt me-2"></i> Выйти</a></li>
      </ul>
    </li>
  {% else %}
    <li class="nav-item"><a class="nav-link" href="{{ url_for('auth.login') }}">Войти</a></li>
    <li class="nav-item"><a class="btn btn-primary btn-sm ms-2" href="{{ url_for('auth.register') }}">Регистрация</a></li>
  {% endif %}
{% endif %}
```

Add `{% block nav_hidden %}{% endblock %}` near nav so auth pages can hide it with `{% block nav_hidden %}1{% endblock %}`.

- [ ] **Step 2: Manual smoke** — logged in shows avatar+name+dropdown; logged out shows Войти/Регистрация; auth pages show no navbar.

- [ ] **Step 3: Commit**

```bash
git add templates/base.html
git commit -m "feat: navbar with user dropdown (avatar/profile/my contracts/logout)"
```

---

## Phase 8: UI — contracts page redesign

### Task 8.1: Extract existing CSS/JS into static assets

**Files:**
- Create: `static/css/contracts.css`
- Create: `static/js/contracts.js`
- Modify: `templates/contracts.html`

- [ ] **Step 1:** Copy the `<style>` block from current `templates/contracts.html` into `static/css/contracts.css`. Copy the `<script>` block into `static/js/contracts.js`.

- [ ] **Step 2:** In `templates/contracts.html` replace those blocks with:

```html
{% block extra_css %}<link rel="stylesheet" href="{{ url_for('static', filename='css/contracts.css') }}">{% endblock %}
```
and at bottom:
```html
{% block extra_js %}<script src="{{ url_for('static', filename='js/contracts.js') }}"></script>{% endblock %}
```

- [ ] **Step 3: Manual smoke — `/contracts` renders identical to before.**

- [ ] **Step 4: Commit**

```bash
git add static/css/contracts.css static/js/contracts.js templates/contracts.html
git commit -m "refactor: extract contracts CSS/JS into static assets"
```

### Task 8.2: Add "My contracts" tab + toasts + A4 result card

**Files:**
- Modify: `templates/contracts.html`
- Modify: `static/css/contracts.css`
- Modify: `static/js/contracts.js`

- [ ] **Step 1: Add third tab button** in `.contract-tabs`:

```html
<li class="nav-item">
  <a class="nav-link" data-bs-toggle="tab" href="#myTab">
    <i class="fas fa-folder-open"></i> Мои договоры
    <span class="badge bg-primary ms-1" id="contracts-count-badge">{{ contracts_count }}</span>
  </a>
</li>
```

- [ ] **Step 2: Add tab-pane for My contracts** after `#analyzeTab` closing `</div>`:

```html
<div class="tab-pane fade" id="myTab">
  <div class="my-filters mb-3 d-flex gap-2 flex-wrap">
    <select id="my-filter-type" class="form-select form-select-sm" style="max-width:220px">
      <option value="">Все типы</option>
      {% for t in contract_types %}<option value="{{ t.id }}">{{ t.name_ru }}</option>{% endfor %}
    </select>
    <select id="my-filter-status" class="form-select form-select-sm" style="max-width:180px">
      <option value="">Любой статус</option>
      <option value="draft">Черновик</option>
      <option value="ready">Готов</option>
      <option value="signed">Подписан</option>
      <option value="active">Действует</option>
      <option value="completed">Завершён</option>
      <option value="cancelled">Отменён</option>
    </select>
  </div>
  <div id="my-contracts-grid" class="my-grid"></div>
  <div id="my-empty" style="display:none" class="text-center py-5 text-muted">
    <i class="fas fa-folder-open fa-2x mb-2"></i><p>Ещё нет сохранённых договоров</p>
  </div>
</div>
```

- [ ] **Step 3: Append CSS to `static/css/contracts.css`**

```css
/* My contracts grid */
.my-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 1rem; }
.my-card { border: 1px solid var(--border); border-radius: 12px; padding: 1rem; background: #fff; cursor: pointer; transition: transform 0.12s, box-shadow 0.15s; }
.my-card:hover { transform: translateY(-2px); box-shadow: 0 6px 18px rgba(0,0,0,0.06); }
.my-card .head { display: flex; align-items: center; gap: 0.625rem; margin-bottom: 0.5rem; }
.my-card .head i { color: var(--primary); font-size: 1.125rem; }
.my-card .title { font-weight: 600; font-size: 0.9375rem; flex: 1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.my-card .preview { color: var(--text-secondary); font-size: 0.8125rem; line-height: 1.5; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.my-card .meta { display: flex; justify-content: space-between; margin-top: 0.625rem; font-size: 0.75rem; color: var(--text-secondary); }
.status-badge { padding: 0.125rem 0.5rem; border-radius: 10px; font-size: 0.6875rem; font-weight: 600; }
.status-draft { background: #f1f5f9; color: #475569; }
.status-ready { background: #dbeafe; color: #1e40af; }
.status-signed { background: #ddd6fe; color: #5b21b6; }
.status-active { background: #dcfce7; color: #15803d; }
.status-completed { background: #e2e8f0; color: #334155; }
.status-cancelled { background: #fee2e2; color: #991b1b; }

/* A4-style result */
.a4-card { background: #fff; box-shadow: 0 4px 24px rgba(0,0,0,0.08); border-radius: 6px; padding: 3rem 3.5rem; font-family: Georgia, 'Times New Roman', serif; font-size: 0.9375rem; line-height: 1.75; max-width: 820px; margin: 1.5rem auto; white-space: pre-wrap; min-height: 500px; }
.a4-card[contenteditable="true"] { outline: 2px solid var(--primary); outline-offset: 4px; }

/* Action bar */
.result-actions { display: flex; gap: 0.5rem; flex-wrap: wrap; justify-content: center; margin-top: 1rem; }

/* Toasts */
.toast-stack { position: fixed; bottom: 1.5rem; right: 1.5rem; z-index: 9999; display: flex; flex-direction: column; gap: 0.5rem; }
.lv-toast { background: #fff; border-left: 3px solid var(--primary); padding: 0.75rem 1rem; border-radius: 8px; box-shadow: 0 6px 20px rgba(0,0,0,0.12); font-size: 0.875rem; min-width: 260px; animation: slideInRight 0.25s ease both; }
.lv-toast.success { border-left-color: #16a34a; }
.lv-toast.error { border-left-color: #dc2626; }
@keyframes slideInRight { from { transform: translateX(40px); opacity: 0; } to { transform: translateX(0); opacity: 1; } }

/* Skeleton */
.skeleton { background: linear-gradient(90deg, #f1f5f9 25%, #e2e8f0 50%, #f1f5f9 75%); background-size: 200% 100%; animation: shimmer 1.2s infinite; border-radius: 6px; }
@keyframes shimmer { 0% { background-position: 200% 0; } 100% { background-position: -200% 0; } }
.skeleton-line { height: 14px; margin-bottom: 10px; }
.skeleton-line.short { width: 60%; }
.skeleton-line.long { width: 95%; }
```

- [ ] **Step 4: Replace old plain-text result in Generate tab**

In `#generate-result` replace the `<div id="contract-text" class="contract-result"></div>` block with:
```html
<div id="contract-text" class="a4-card"></div>
<div class="result-actions">
  <button class="btn btn-outline-secondary btn-sm" onclick="copyContract()"><i class="fas fa-copy"></i> Копировать</button>
  <button class="btn btn-outline-secondary btn-sm" onclick="toggleEdit()"><i class="fas fa-pen"></i> <span id="edit-btn-label">Редактировать</span></button>
  <div class="dropdown d-inline-block">
    <button class="btn btn-outline-secondary btn-sm dropdown-toggle" data-bs-toggle="dropdown"><i class="fas fa-download"></i> Скачать</button>
    <ul class="dropdown-menu">
      <li><a class="dropdown-item" href="#" onclick="downloadContract('txt')">TXT</a></li>
      <li><a class="dropdown-item" href="#" onclick="downloadContract('docx')">DOCX</a></li>
      <li><a class="dropdown-item" href="#" onclick="downloadContract('md')">Markdown</a></li>
    </ul>
  </div>
  <button class="btn btn-primary btn-sm" onclick="markReady()"><i class="fas fa-check"></i> Готов к подписанию</button>
</div>
```
(Remove the old card-header action buttons.)

- [ ] **Step 5: Add toast container to `contracts.html` body**

```html
<div class="toast-stack" id="toast-stack"></div>
```

- [ ] **Step 6: Append JS to `static/js/contracts.js`**

```javascript
// ===== Toasts =====
function toast(msg, type = 'info') {
  const stack = document.getElementById('toast-stack');
  const el = document.createElement('div');
  el.className = `lv-toast ${type}`;
  el.textContent = msg;
  stack.appendChild(el);
  setTimeout(() => el.remove(), 3200);
}

// Replace existing alert() calls in generateContract/analyzeContract with toast(msg, 'error')

// ===== Contract ID (from save) =====
let currentContractId = null;

// In generateContract .then(result) block, after setting generatedContract:
// currentContractId = result.contract_id;
// toast('Договор сохранён в кабинете', 'success');

// ===== Edit mode =====
function toggleEdit() {
  const el = document.getElementById('contract-text');
  const editing = el.getAttribute('contenteditable') === 'true';
  el.setAttribute('contenteditable', editing ? 'false' : 'true');
  document.getElementById('edit-btn-label').textContent = editing ? 'Редактировать' : 'Сохранить';
  if (editing) {
    // save
    const newText = el.innerText;
    if (currentContractId) {
      fetch(`/api/contracts/${currentContractId}`, {
        method: 'PATCH', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ text: newText })
      }).then(r => r.json()).then(d => {
        if (d.success) { generatedContract = newText; toast('Изменения сохранены', 'success'); }
      });
    }
  }
}

function markReady() {
  if (!currentContractId) return;
  fetch(`/api/contracts/${currentContractId}`, {
    method: 'PATCH', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ status: 'ready' })
  }).then(r => r.json()).then(d => {
    if (d.success) { toast('Статус: готов к подписанию', 'success'); loadMyContracts(); }
  });
}

// ===== My contracts =====
const STATUS_LABEL = {
  draft: 'Черновик', ready: 'Готов', signed: 'Подписан',
  active: 'Действует', completed: 'Завершён', cancelled: 'Отменён',
};
const TYPE_ICON = {
  sale: 'fa-shopping-cart', lease: 'fa-building', services: 'fa-briefcase',
  employment: 'fa-user-tie', loan: 'fa-hand-holding-usd', supply: 'fa-truck',
  construction: 'fa-hard-hat', nda: 'fa-user-secret', agency: 'fa-handshake',
  other: 'fa-file-contract',
};

function loadMyContracts() {
  const type = document.getElementById('my-filter-type').value;
  const status = document.getElementById('my-filter-status').value;
  const params = new URLSearchParams();
  if (type) params.set('type', type);
  if (status) params.set('status', status);
  fetch(`/api/contracts/my?${params}`).then(r => r.json()).then(data => {
    const grid = document.getElementById('my-contracts-grid');
    const empty = document.getElementById('my-empty');
    grid.innerHTML = '';
    if (!data.contracts?.length) {
      empty.style.display = 'block'; grid.style.display = 'none';
      document.getElementById('contracts-count-badge').textContent = data.total || 0;
      return;
    }
    empty.style.display = 'none'; grid.style.display = 'grid';
    document.getElementById('contracts-count-badge').textContent = data.total;
    data.contracts.forEach(c => {
      const card = document.createElement('div');
      card.className = 'my-card';
      card.onclick = () => openContract(c.id);
      card.innerHTML = `
        <div class="head">
          <i class="fas ${TYPE_ICON[c.contract_type] || 'fa-file-contract'}"></i>
          <div class="title">${escapeHtml(c.title || c.contract_type)}</div>
          <span class="status-badge status-${c.status}">${STATUS_LABEL[c.status] || c.status}</span>
        </div>
        <div class="preview">${escapeHtml(c.preview || '')}</div>
        <div class="meta">
          <span>${new Date(c.updated_at).toLocaleDateString('ru-RU')}</span>
          <span>${c.source === 'uploaded' ? 'Загружен' : 'Сгенерирован'}</span>
        </div>`;
      grid.appendChild(card);
    });
  });
}

function escapeHtml(s) {
  return (s || '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function openContract(id) {
  fetch(`/api/contracts/${id}`).then(r => r.json()).then(data => {
    if (!data.success) return toast('Не удалось загрузить', 'error');
    const c = data.contract;
    currentContractId = c.id;
    generatedContract = c.text;
    selectedType = c.contract_type;
    // Switch to Generate tab and show result
    const genTab = document.querySelector('a[href="#generateTab"]');
    bootstrap.Tab.getOrCreateInstance(genTab).show();
    document.getElementById('step-select-type').style.display = 'none';
    document.getElementById('step-fill-form').style.display = 'none';
    document.getElementById('contract-text').textContent = c.text;
    document.getElementById('generate-result').style.display = 'block';
  });
}

document.addEventListener('DOMContentLoaded', () => {
  document.getElementById('my-filter-type')?.addEventListener('change', loadMyContracts);
  document.getElementById('my-filter-status')?.addEventListener('change', loadMyContracts);
  const myTabLink = document.querySelector('a[href="#myTab"]');
  myTabLink?.addEventListener('shown.bs.tab', loadMyContracts);
  if (location.hash === '#myTab' && myTabLink) bootstrap.Tab.getOrCreateInstance(myTabLink).show();
});
```

- [ ] **Step 7: Update `generateContract()` and `analyzeContract()` in existing JS** to set `currentContractId = result.contract_id` and replace `alert(...)` with `toast(..., 'error')`.

- [ ] **Step 8: Add DOCX download endpoint in `app.py`**

```python
@app.route('/api/contracts/<int:contract_id>/export')
@login_required
def export_contract(contract_id):
    fmt = request.args.get('fmt', 'txt')
    c = contract_storage.get_for_user(contract_id, user_id=current_user.id)
    if not c:
        return jsonify({'success': False, 'error': 'Не найден'}), 404
    text = c.text or ''
    if fmt == 'docx':
        from docx import Document
        from io import BytesIO
        doc = Document()
        for line in text.split('\n'):
            doc.add_paragraph(line)
        buf = BytesIO(); doc.save(buf); buf.seek(0)
        return send_file(buf, as_attachment=True,
                         download_name=f'contract_{contract_id}.docx',
                         mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    mimetype = 'text/markdown' if fmt == 'md' else 'text/plain'
    ext = fmt if fmt in ('md', 'txt') else 'txt'
    return send_file(BytesIO(text.encode('utf-8')), as_attachment=True,
                     download_name=f'contract_{contract_id}.{ext}', mimetype=mimetype)
```
Add `send_file` import at top of app.py if missing.

- [ ] **Step 9: Replace `downloadContract()` in JS to use export endpoint:**

```javascript
function downloadContract(fmt = 'txt') {
  if (currentContractId) {
    window.location = `/api/contracts/${currentContractId}/export?fmt=${fmt}`;
    return;
  }
  // Fallback: legacy client-side txt
  const blob = new Blob([generatedContract], { type: 'text/plain;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `contract_${selectedType}_${new Date().toISOString().slice(0,10)}.txt`;
  a.click();
}
```

- [ ] **Step 10: Manual smoke:**
  1. Register a new user
  2. Generate a sale contract → verify A4 card, toast "сохранён", edit mode saves, DOCX download works
  3. Switch to "Мои договоры" → card appears with correct status, click → loads back into generate tab
  4. Analyze tab: upload/paste → toast on error replaces alert
  5. Filter by type/status works

- [ ] **Step 11: Commit**

```bash
git add templates/contracts.html static/css/contracts.css static/js/contracts.js app.py
git commit -m "feat: My contracts tab, A4 result card, toasts, DOCX export, edit mode"
```

---

## Phase 9: Final verification

### Task 9.1: Full test pass + smoke

- [ ] **Step 1: Run all tests**

```bash
pytest tests/ -v
```
Expected: all green.

- [ ] **Step 2: Start server**

```bash
python app.py
```

- [ ] **Step 3: Smoke checklist** (visit in browser):

- `/` — loads, navbar shows Войти/Регистрация
- `/register` → create user → redirect to `/contracts`
- `/contracts` — 3 tabs visible, type grid renders, "Мои договоры" empty state
- Generate sale → success toast, A4 card, appears in Мои договоры
- Edit mode saves, markReady updates badge
- Download DOCX opens valid .docx
- `/logout` clears session, `/contracts` redirects to `/login?next=/contracts`
- Login restores access, договор виден в Мои договоры
- Create second user → empty list (ownership isolation)

- [ ] **Step 4: Commit any smoke-fixes if needed**

- [ ] **Step 5: Final merge commit**

```bash
git log --oneline origin/server-local..HEAD
# Push when satisfied:
git push origin server-local
```

---

## Self-Review (completed)

**Spec coverage:**
- User model / Flask-Login — Phase 2 ✓
- Contract model with all JSON fields + hash + lifecycle — Phase 3 ✓
- Types registry refactor (9 files + thin wrapper) — Phase 4 ✓
- Login-gated pages + ownership CRUD routes — Phase 5 ✓
- `/structure` endpoint — Phase 6 ✓
- Styled auth pages + navbar — Phase 7 ✓
- `/contracts` redesign: A4 card, toasts, My contracts, DOCX — Phase 8 ✓
- Tests per spec — covered across phases ✓
- Smart-contract groundwork (hash, JSON fields, lifecycle, signature_data placeholder) — Phase 3 + 6 ✓

**Placeholder scan:** no TBD/TODO/"add validation"/"similar to". Phase 4.2 intentionally instructs copying verbatim from `templates.py` since reproducing 700+ lines of Russian/Kazakh/English field labels verbatim inside this plan would be noise — the source of truth is the existing file.

**Type consistency:** `Contract.to_dict` signature, `ContractStorage` method names, field names (`parties`/`obligations`/`financial_terms`/`hash_sha256`/`status`/`source`) are consistent across all phases. `ContractType` dataclass fields are consistent with the wrapper in `templates.py` and with per-type files.

No unresolved issues.

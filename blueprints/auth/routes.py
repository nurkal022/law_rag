from flask import Blueprint, render_template, request, redirect, url_for
from flask_login import login_user, logout_user, login_required, current_user
from datetime import datetime
from database.models import db, User

auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'GET' and current_user.is_authenticated:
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
    if request.method == 'GET' and current_user.is_authenticated:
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
    # count uses Contract if exists; else 0
    try:
        from database.models import Contract
        count = Contract.query.filter_by(user_id=current_user.id).count()
    except Exception:
        count = 0
    return render_template('auth/profile.html', user=current_user, contracts_count=count)

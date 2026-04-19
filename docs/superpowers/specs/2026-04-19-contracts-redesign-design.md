# Contracts module redesign — design spec

**Date:** 2026-04-19
**Scope:** Refactor contracts backend, add user auth, persist contracts with structured data model, redesign contract UI — groundwork for future smart contract integration.

## Goals

1. Break the 823-line `contracts/templates.py` monolith into per-type modules
2. Introduce minimal user auth (register/login/logout) via Flask-Login
3. Persist generated and uploaded contracts in DB with structured fields (parties, obligations, financial terms, lifecycle status, SHA256 hash)
4. Redesign `/contracts` UI plus add auth pages and "My contracts" history, keeping the existing LawVision style
5. Prepare groundwork for future smart contract integration — no smart contract code in this iteration

## Non-goals

- Actual smart contract/on-chain code (Solidity, web3 libs)
- OAuth / third-party auth providers
- Password recovery / email verification
- Full contract diffing or version history (only current state stored)

## Architecture

Three layers:

### 1. Auth (new)

- Extend `database/models.py` with `User` model
- New blueprint `blueprints/auth/` with routes `/login`, `/register`, `/logout`, `/profile`
- Flask-Login for session management
- Templates `templates/auth/login.html`, `register.html`, `profile.html` styled like `admin_login.html` (split-layout with LawVision gradient panel)

### 2. Contracts backend (refactor)

```
contracts/
  __init__.py              # public exports
  types/
    __init__.py            # REGISTRY dict assembled from all type modules
    base.py                # ContractType dataclass
    sale.py                # CONTRACT_TYPE = ContractType(id="sale", ...)
    lease.py
    services.py
    employment.py
    loan.py
    supply.py
    construction.py
    nda.py
    agency.py
  templates.py             # thin wrapper over types.REGISTRY — preserves old API
  generator.py             # unchanged API, uses REGISTRY
  analyzer.py              # unchanged API
  storage.py               # NEW: CRUD for Contract model
  structurer.py            # NEW: LLM extracts parties/obligations from text
```

### 3. Contract model (new)

Persisted in `database/models.py`. Structured JSON fields let future smart contract layer map directly to on-chain structs without schema changes.

## Data model

### User

```python
class User(db.Model):
    id = Integer, PK
    email = String(255), unique, not null, index
    password_hash = String(255), not null
    name = String(255)
    created_at = DateTime, default=utcnow
    last_login_at = DateTime, nullable
```

Methods: `set_password(plain)`, `check_password(plain)` using `werkzeug.security`.
Implements Flask-Login's `UserMixin`.

### Contract

```python
class Contract(db.Model):
    id = Integer, PK
    user_id = Integer, FK(User.id), not null, index
    contract_type = String(50), not null      # sale/lease/services/employment/loan/supply/construction/nda/agency
    title = String(500)
    language = String(2), default='ru'
    text = Text                                # final contract text
    parties = JSON                             # [{role, name, iin_bin, address, email}]
    obligations = JSON                         # [{party, action, amount, deadline}]
    financial_terms = JSON                     # {amount, currency, schedule}
    effective_date = Date, nullable
    expires_at = Date, nullable
    status = String(20), default='draft'       # draft/ready/signed/active/completed/cancelled
    signature_data = JSON                      # filled by future smart contract layer
    hash_sha256 = String(64)                   # sha256(text) — anchor for on-chain linking
    source = String(20)                        # generated/uploaded
    analysis = JSON, nullable                  # analyzer result if source=uploaded
    created_at = DateTime, default=utcnow
    updated_at = DateTime, onupdate=utcnow
```

`hash_sha256` recomputed on every text change. `updated_at` auto-updated by SQLAlchemy.

## API routes

### Auth (blueprint `auth`)

- `GET /register` — render form
- `POST /register` — create user, auto-login, redirect to `/contracts`
- `GET /login` — render form
- `POST /login` — authenticate, redirect to `next` or `/contracts`
- `POST /logout` — logout, redirect to `/`
- `GET /profile` — `@login_required` — user info + contracts count

### Contracts (updated)

All require `@login_required`:

- `GET /contracts` — page (existing, now gated)
- `GET /api/contracts/types` — existing, unchanged
- `GET /api/contracts/fields/<type>` — existing, unchanged
- `POST /api/contracts/generate` — generates, **saves with owner=current_user**, returns `{..., contract_id}`
- `POST /api/contracts/analyze` — analyzes, **saves with source=uploaded**, returns `{..., contract_id}`
- `GET /api/contracts/my?type=&status=` — paginated list of user's contracts (20/page)
- `GET /api/contracts/<id>` — single contract (owner-only)
- `PATCH /api/contracts/<id>` — update text/title/parties/obligations/financial_terms/status; recompute `hash_sha256` if text changed
- `DELETE /api/contracts/<id>`
- `POST /api/contracts/<id>/structure` — LLM extracts structured fields from `text`, saves into `parties`/`obligations`/`financial_terms`

Ownership check: every `/api/contracts/<id>/*` verifies `contract.user_id == current_user.id`, returns 404 otherwise (not 403, to avoid leaking existence).

## Smart contract groundwork

No smart contract code in this iteration, but the following are in place for the future layer:

1. **`hash_sha256`** on every save — on-chain anchor
2. **JSON structured fields** (`parties`, `obligations`, `financial_terms`) — direct mapping targets for Solidity structs/events
3. **Lifecycle `status`** mirrors typical on-chain flow: `draft → ready → signed → active → completed/cancelled`
4. **`signature_data` JSON** — reserved for `{wallet_address, tx_hash, signed_at, chain_id}`; future work fills this
5. **`structurer.py` + `/structure` endpoint** — converts free-text contract into structured fields; essential for uploaded (unstructured) contracts before they can reach an on-chain layer

## UI redesign

### Style system

Use existing LawVision variables (`--primary`, `--accent`, `--border`, `--text`, `--text-secondary`). No new frameworks. Bootstrap 5 + custom CSS only.

### Auth pages

Split layout:

- **Left panel:** form (email, password, name on register), floating labels, inline error below field, gradient primary submit button
- **Right panel:** LawVision logo, gradient background (`--primary` → `--accent`), 3 feature bullets, slogan
- Mobile: right panel collapses, stacked
- Fade-in on load

### Navbar

- Logged-out: "Войти" / "Регистрация" buttons
- Logged-in: avatar (circle with initials from `name`, colored background derived from email hash) + name + caret; dropdown with "Мои договоры", "Профиль", divider, "Выйти"
- Mobile: avatar only

### `/contracts` page

Three tabs: **Генерация**, **Анализ**, **Мои договоры**.

#### Generate tab

- Type grid — cards with hover lift, colored top border when selected
- Form split into accordion sections: **Стороны** · **Условия** · **Платежи** · **Дополнительно**
- Generated contract rendered in an A4-style card (serif font, shadow, 3rem padding) — not a raw `<pre>` block
- Floating action bar under result: Copy · Download (txt/docx/md) · Сохранить в кабинет (already auto-saved on generate, button toggles status to `ready`) · Редактировать
- Edit mode: `contenteditable` with autosave on blur (debounced 1s)

#### Analyze tab

- Upload zone with shimmer animation on drag-over
- After upload: side preview panel with first 2000 chars
- Result: circular SVG gauge for score (animated fill), risk cards with severity gradient, progress bars for compliance

#### Мои договоры tab

- Grid of contract cards: type icon, title, status badge (color-coded by lifecycle), date, 2-line preview
- Filters (chips): type, status
- Click card → modal with full text + actions (edit, download, archive)
- Empty state: illustration + "Ещё нет сохранённых договоров" + CTA "Создать"

### Toasts

Replace `alert()` with Bootstrap Toast (bottom-right) for success/error.

### Loading states

Skeleton loaders in content area during generation/analysis — no blocking modal.

### Micro-animations

- Hover lift on cards (`translateY(-2px)`, stronger shadow)
- Tab fade transitions
- Result fade-in-up
- Button spinner on async actions

## Testing

- `tests/test_auth.py` — register, login, logout, duplicate email rejection, password hashing
- `tests/test_contracts_storage.py` — create, read, update, delete; ownership isolation (user A cannot read user B's contract)
- `tests/test_contract_types_registry.py` — all 9 types load, fields/sections match legacy API
- `tests/test_contract_structure.py` — structurer extracts parties from sample contract text

## Migration

- New tables `users`, `contracts` created automatically on startup via `db.create_all()`
- No data migration needed (no pre-existing contracts)
- `/contracts` gated by login: unauthenticated users redirected to `/login?next=/contracts`

## Dependencies

Add to `requirements.txt`:
- `Flask-Login>=0.6`
- `python-docx>=1.0` (for docx download)

Already have: `werkzeug.security`, `Flask-SQLAlchemy`, Bootstrap 5, Font Awesome.

## Rollout order (informational; detailed plan comes next)

1. Auth foundation (User model + blueprint + templates + navbar integration)
2. Contract model + storage + types refactor (backend ready, old API preserved)
3. Contract routes wired (generate/analyze/CRUD with ownership)
4. UI redesign (contracts page + My contracts tab + toasts + polish)
5. Structurer endpoint
6. Tests + smoke run

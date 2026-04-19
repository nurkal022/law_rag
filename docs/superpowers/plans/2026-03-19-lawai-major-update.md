# LawAI Major Update: PostgreSQL, PDF, i18n, Mobile, Auto-RAG

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Migrate LawAI from SQLite to PostgreSQL (Docker), add PDF document support, trilingual UI (RU/KZ/EN), auto-language LLM responses, mobile-adaptive design, and auto-RAG initialization on startup.

**Architecture:** PostgreSQL via Docker Compose with pgvector for vector search. PDF parsing via pdfplumber. Client-side i18n via JSON translation files + JS switcher. System prompts updated to respond in user's query language. RAG initializes eagerly at app startup.

**Tech Stack:** PostgreSQL 16 + pgvector, Docker Compose, pdfplumber, psycopg2-binary, Flask-SQLAlchemy (unchanged ORM), vanilla JS i18n

---

## File Structure

### New files
| File | Responsibility |
|------|---------------|
| `docker-compose.yml` | PostgreSQL + pgvector container |
| `static/i18n/ru.json` | Russian translations |
| `static/i18n/kz.json` | Kazakh translations |
| `static/i18n/en.json` | English translations |
| `static/js/i18n.js` | Language switcher + translation engine |

### Modified files
| File | Changes |
|------|---------|
| `config.py` | PostgreSQL URI, DOCUMENTS_DIR → `docs`, remove SQLite config |
| `.env` | Add DATABASE_URL for PostgreSQL |
| `requirements.txt` | Add `psycopg2-binary`, `pdfplumber`, `pgvector` |
| `database/models.py` | Remove SQLite-specific code, add pgvector embedding column |
| `embeddings/processor.py` | Add PDF parsing (pdfplumber), update `bulk_load_documents_from_directory` to handle .pdf + .txt |
| `rag/retriever.py` | Use pgvector for similarity search instead of in-memory numpy |
| `rag/generator.py` | Remove hardcoded "Отвечайте на русском языке", add auto-language instruction |
| `app.py` | Call `initialize_rag_system()` at startup, remove manual init routes |
| `templates/base.html` | Add language switcher in navbar, load i18n.js, add mobile meta tags |
| `templates/chat.html` | Add `data-i18n` attributes, improve mobile CSS |
| `templates/index.html` | Add `data-i18n` attributes, responsive cards |
| `templates/chat_simple.html` | Add `data-i18n` attributes |
| `templates/about.html` | Add `data-i18n` attributes |
| `templates/tools.html` | Add `data-i18n` attributes |
| `templates/law_generator.html` | Add `data-i18n` attributes, mobile form |
| `templates/legal_analytics.html` | Add `data-i18n` attributes, responsive tables |

### Deleted files
| File | Reason |
|------|--------|
| `database/law_database.db` | SQLite database — replaced by PostgreSQL |
| `current/*.txt` | Old documents — replaced by PDF pipeline |

---

## Task 1: Docker PostgreSQL + pgvector

**Files:**
- Create: `docker-compose.yml`
- Modify: `config.py`
- Modify: `.env`
- Modify: `requirements.txt`

- [ ] **Step 1: Create docker-compose.yml**

```yaml
version: '3.8'

services:
  postgres:
    image: pgvector/pgvector:pg16
    container_name: lawai-postgres
    restart: unless-stopped
    environment:
      POSTGRES_DB: lawai
      POSTGRES_USER: lawai
      POSTGRES_PASSWORD: lawai_dev_2026
    ports:
      - "5432:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data

volumes:
  pgdata:
```

- [ ] **Step 2: Start PostgreSQL container**

Run: `docker compose up -d`
Expected: Container `lawai-postgres` running, port 5432 open

- [ ] **Step 3: Verify connection**

Run: `docker exec lawai-postgres psql -U lawai -d lawai -c "CREATE EXTENSION IF NOT EXISTS vector; SELECT extversion FROM pg_extension WHERE extname='vector';"`
Expected: pgvector extension created successfully

- [ ] **Step 4: Add dependencies to requirements.txt**

Add `psycopg2-binary>=2.9.9`, `pdfplumber>=0.11.0`, and `pgvector>=0.3.0` to `requirements.txt`.

Run: `pip install psycopg2-binary pdfplumber pgvector`

- [ ] **Step 5: Update .env with DATABASE_URL**

Add line:
```
DATABASE_URL=postgresql://lawai:lawai_dev_2026@localhost:5432/lawai
```

- [ ] **Step 6: Update config.py — PostgreSQL URI**

Replace SQLite config block with:
```python
# База данных
DATABASE_URL = os.getenv('DATABASE_URL', 'postgresql://lawai:lawai_dev_2026@localhost:5432/lawai')
SQLALCHEMY_DATABASE_URI = DATABASE_URL
SQLALCHEMY_TRACK_MODIFICATIONS = False
SQLALCHEMY_ENGINE_OPTIONS = {
    'pool_size': 10,
    'pool_timeout': 30,
    'pool_recycle': 1800,
    'pool_pre_ping': True
}
```

Also change: `DOCUMENTS_DIR = 'docs'` (was `'current'`).

Keep `DATABASE_PATH` for now — it will be removed in Task 2 together with the code that references it.

- [ ] **Step 7: Commit**

```bash
git add docker-compose.yml config.py .env requirements.txt
git commit -m "feat: PostgreSQL via Docker with pgvector"
```

---

## Task 2: Migrate database models to PostgreSQL + pgvector

**Files:**
- Modify: `database/models.py`

- [ ] **Step 1: Update DocumentChunk model — use pgvector**

Replace `embedding = db.Column(db.LargeBinary)` with pgvector column. Update `get_embedding()` / `set_embedding()` methods.

Key changes in `database/models.py`:
- Add `from pgvector.sqlalchemy import Vector` import
- `DocumentChunk.embedding`: change from `LargeBinary` to `Vector(384)`
- `get_embedding()`: return `np.array(self.embedding)` if self.embedding else None
- `set_embedding()`: `self.embedding = embedding.tolist()` if embedding is not None

- [ ] **Step 2: Update DatabaseManager — remove SQLite-specific code**

In `ensure_database_exists()`:
- Remove `os.makedirs(os.path.dirname(Config.DATABASE_PATH), exist_ok=True)` (no file path for PostgreSQL)
- Remove `Config.DATABASE_PATH` from `config.py` (was kept in Task 1 for safety)
- Add `db.session.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))` BEFORE `db.create_all()` to ensure pgvector extension exists
- Keep `db.create_all()` and `_auto_populate_if_empty()`

In `_auto_populate_if_empty()`:
- Change hardcoded `'current'` to `Config.DOCUMENTS_DIR` so it reads from `docs/`

In `bulk_load_documents_from_directory()`:
- Change `glob.glob(os.path.join(directory, '*.txt'))` to also include `*.pdf`
- Add PDF text extraction using `import pdfplumber` directly (not via DocumentProcessor to avoid circular import)
- For `.pdf` files: use `pdfplumber.open(file_path)` to extract text
- For `.txt` files: keep existing `open(file_path, 'r')` logic

- [ ] **Step 3: Delete old SQLite database**

Run: `rm -f database/law_database.db`

- [ ] **Step 4: Test model creation**

Run: `python -c "from app import app; from database.models import db; app.app_context().push(); db.create_all(); print('OK')"`
Expected: Tables created in PostgreSQL, pgvector extension active

- [ ] **Step 5: Commit**

```bash
git add database/models.py
git commit -m "feat: migrate models to PostgreSQL with pgvector"
```

---

## Task 3: PDF document support + load documents

**Files:**
- Modify: `embeddings/processor.py`
- Modify: `database/models.py` (bulk_load method)

- [ ] **Step 1: Add PDF parsing to processor.py**

Add method to `DocumentProcessor`:
```python
def extract_text_from_pdf(self, filepath: str) -> str:
    """Extract text from PDF file using pdfplumber"""
    import pdfplumber
    text_parts = []
    with pdfplumber.open(filepath) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)
    return '\n'.join(text_parts)
```

- [ ] **Step 2: Update bulk_load_documents_from_directory in models.py**

Change to scan for both `.txt` and `.pdf`:
```python
txt_files = glob.glob(os.path.join(directory, '*.txt'))
pdf_files = glob.glob(os.path.join(directory, '*.pdf'))
all_files = txt_files + pdf_files
```

For PDF files, use pdfplumber to extract text before storing content.

- [ ] **Step 3: Clear old documents from current/ directory**

Run: `rm -rf current/`

Ensure `.gitignore` has `current/` entry (already does from server-local merge).

- [ ] **Step 4: Test PDF loading**

Run: `python -c "from embeddings.processor import DocumentProcessor; dp = DocumentProcessor(None); text = dp.extract_text_from_pdf('docs/k950001000_.01-01-2023.rus.pdf'); print(f'Extracted {len(text)} chars')"`
Expected: Text extracted from PDF

- [ ] **Step 5: Commit**

```bash
git add embeddings/processor.py database/models.py
git commit -m "feat: PDF document support via pdfplumber"
```

---

## Task 4: pgvector-based retriever (replace in-memory search)

**Files:**
- Modify: `rag/retriever.py`

- [ ] **Step 1: Replace in-memory cosine similarity with pgvector query**

Current flow: load ALL embeddings into RAM → numpy cosine similarity.
New flow: SQL query with pgvector `<=>` (cosine distance) operator.

Key changes to `DocumentRetriever`:
- Remove `_load_chunks_cache()` that loads all 340k embeddings into RAM
- Remove numpy-based `search_similar_chunks()`
- Add `search_similar_chunks()` using pgvector SQL:

```python
def search_similar_chunks(self, query: str, top_k: int = 5) -> List[Dict]:
    """Semantic search using pgvector"""
    query_embedding = self.embedding_model.encode(query).tolist()

    results = db.session.query(DocumentChunk).join(Document).filter(
        DocumentChunk.embedding.isnot(None)
    ).order_by(
        DocumentChunk.embedding.cosine_distance(query_embedding)
    ).limit(top_k).all()

    return [self._chunk_to_result(chunk, query_embedding) for chunk in results]
```

- Keep keyword search and hybrid_search deduplication logic

- [ ] **Step 1b: Rewrite get_document_context() to use SQLAlchemy**

Current code at line 293 uses raw `sqlite3.connect()` which will crash with PostgreSQL. Replace with SQLAlchemy ORM query:
```python
def get_document_context(self, chunk_id: int, context_size: int = 2) -> Dict:
    chunk = self.db_manager.get_chunk_by_id(chunk_id)
    if not chunk:
        return {}

    from database.models import DocumentChunk, db
    context_chunks = db.session.query(DocumentChunk).filter(
        DocumentChunk.document_id == chunk['document_id'],
        DocumentChunk.chunk_index.between(
            max(0, chunk['chunk_index'] - context_size),
            chunk['chunk_index'] + context_size
        )
    ).order_by(DocumentChunk.chunk_index).all()

    return {
        'main_chunk': chunk,
        'context_chunks': [
            {'chunk_index': c.chunk_index, 'content': c.content,
             'start_position': c.start_position, 'end_position': c.end_position}
            for c in context_chunks
        ]
    }
```

- [ ] **Step 2: Add pgvector index for fast search**

After `db.create_all()`, create an IVFFlat or HNSW index:
```sql
CREATE INDEX IF NOT EXISTS idx_chunks_embedding
ON document_chunks USING hnsw (embedding vector_cosine_ops);
```

- [ ] **Step 3: Test retriever**

Run: start app, initialize RAG, send a test query, verify results come from pgvector.

- [ ] **Step 4: Commit**

```bash
git add rag/retriever.py
git commit -m "feat: pgvector-based semantic search, remove in-memory embeddings"
```

---

## Task 5: Auto-RAG initialization on startup

**Files:**
- Modify: `app.py`

- [ ] **Step 1: Call initialize_rag_system() in initialize_app()**

At the end of `initialize_app()`, after stats check, add:
```python
# Auto-initialize RAG system
if stats['chunks_with_embeddings'] > 0:
    print("\n🔄 Автоматическая инициализация ИИ системы...")
    initialize_rag_system()
```

- [ ] **Step 2: Auto-process documents if DB is empty**

In `initialize_app()`, after `_auto_populate_if_empty()` loads documents, trigger processing:
```python
if stats['documents_count'] == 0:
    # Documents were just loaded, process them
    print("🔄 Обработка новых документов...")
    initialize_rag_system()
    if doc_processor:
        # Process all unprocessed documents
        doc_processor.process_all_documents()
```

- [ ] **Step 3: Remove manual init warning messages**

Remove/simplify the "Перейдите в /admin для обработки" messages since it's automatic now.

- [ ] **Step 4: Test startup**

Run: `python app.py`
Expected: RAG initializes automatically, embeddings loaded, ready for queries immediately.

- [ ] **Step 5: Commit**

```bash
git add app.py
git commit -m "feat: auto-initialize RAG on startup"
```

---

## Task 6: LLM responds in user's query language

**Files:**
- Modify: `rag/generator.py`

- [ ] **Step 1: Update system prompts**

In `generate_response()` (line 77): replace `"6. Отвечайте на русском языке"` with:
```
6. Отвечайте на том языке, на котором задан вопрос пользователем. Если вопрос на казахском — отвечайте на казахском, на русском — на русском, на английском — на английском.
```

In `generate_response()` no-context branch (line 94): replace `"5. Отвечайте на русском языке"` with:
```
5. Отвечайте на том языке, на котором задан вопрос пользователем.
```

In `generate_response_without_rag()` (line 215): same change:
```
4. Отвечайте на том языке, на котором задан вопрос пользователем.
```

In `generate_summary()` (line 331): replace `"- На русском языке"` with:
```
- На том языке, на котором задан запрос
```

- [ ] **Step 2: Test with queries in different languages**

Test with:
- Russian: "Какие права имеют граждане?"
- Kazakh: "Азаматтардың қандай құқықтары бар?"
- English: "What rights do citizens have?"

Expected: Each response in the language of the query.

- [ ] **Step 3: Commit**

```bash
git add rag/generator.py
git commit -m "feat: LLM responds in user's query language"
```

---

## Task 7: Trilingual UI — translation files + JS engine

**Files:**
- Create: `static/i18n/ru.json`
- Create: `static/i18n/kz.json`
- Create: `static/i18n/en.json`
- Create: `static/js/i18n.js`

- [ ] **Step 1: Create Russian translation file (source of truth)**

`static/i18n/ru.json`:
```json
{
  "nav.home": "Главная",
  "nav.chat": "Юридический консультант",
  "nav.chat_simple": "Быстрый чат",
  "nav.tools": "Инструменты",
  "nav.about": "О платформе",
  "nav.law_generator": "Генератор законопроектов",
  "nav.legal_analytics": "Правовая аналитика",
  "nav.lang": "Язык",

  "hero.title": "LawAI — Интеллектуальный Правовой Помощник",
  "hero.subtitle": "ИИ-платформа для анализа законодательства Республики Казахстан",

  "chat.placeholder": "Задайте юридический вопрос...",
  "chat.send": "Отправить",
  "chat.sources": "Источники",
  "chat.confidence": "Уверенность",
  "chat.thinking": "Думаю...",
  "chat.welcome": "Здравствуйте! Я ваш юридический ИИ-ассистент.",
  "chat.welcome_desc": "Задайте мне вопрос о законодательстве Республики Казахстан, и я помогу найти ответ с указанием источников.",

  "footer.description": "Интеллектуальный правовой помощник на базе ИИ",
  "footer.links": "Полезные ссылки",
  "footer.contacts": "Контакты",
  "footer.rights": "Все права защищены"
}
```

- [ ] **Step 2: Create Kazakh translation file**

`static/i18n/kz.json` — translate all keys to Kazakh.

- [ ] **Step 3: Create English translation file**

`static/i18n/en.json` — translate all keys to English.

- [ ] **Step 4: Create i18n.js engine**

`static/js/i18n.js`:
```javascript
const I18n = {
    currentLang: localStorage.getItem('lang') || 'ru',
    translations: {},

    async init() {
        await this.loadLanguage(this.currentLang);
        this.applyTranslations();
        this.updateLangSwitcher();
    },

    async loadLanguage(lang) {
        const resp = await fetch(`/static/i18n/${lang}.json`);
        this.translations = await resp.json();
        this.currentLang = lang;
        localStorage.setItem('lang', lang);
    },

    async switchLanguage(lang) {
        await this.loadLanguage(lang);
        this.applyTranslations();
        this.updateLangSwitcher();
    },

    applyTranslations() {
        document.querySelectorAll('[data-i18n]').forEach(el => {
            const key = el.getAttribute('data-i18n');
            if (this.translations[key]) {
                if (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') {
                    el.placeholder = this.translations[key];
                } else {
                    el.textContent = this.translations[key];
                }
            }
        });
        document.querySelectorAll('[data-i18n-placeholder]').forEach(el => {
            const key = el.getAttribute('data-i18n-placeholder');
            if (this.translations[key]) {
                el.placeholder = this.translations[key];
            }
        });
    },

    t(key) {
        return this.translations[key] || key;
    },

    updateLangSwitcher() {
        document.querySelectorAll('.lang-option').forEach(el => {
            el.classList.toggle('active', el.dataset.lang === this.currentLang);
        });
    }
};

document.addEventListener('DOMContentLoaded', () => I18n.init());
```

- [ ] **Step 5: Commit**

```bash
git add static/i18n/ static/js/i18n.js
git commit -m "feat: i18n engine with RU/KZ/EN translations"
```

---

## Task 8: Add language switcher to base template + data-i18n attributes

**Files:**
- Modify: `templates/base.html`
- Modify: `templates/index.html`
- Modify: `templates/chat.html`
- Modify: `templates/chat_simple.html`
- Modify: `templates/about.html`
- Modify: `templates/tools.html`
- Modify: `templates/law_generator.html`
- Modify: `templates/legal_analytics.html`

- [ ] **Step 1: Add language switcher to base.html navbar**

Add before the closing `</nav>` or in the navbar-nav, a language dropdown:
```html
<div class="lang-switcher ms-3">
    <span class="lang-option" data-lang="ru" onclick="I18n.switchLanguage('ru')">RU</span>
    <span class="lang-option" data-lang="kz" onclick="I18n.switchLanguage('kz')">KZ</span>
    <span class="lang-option" data-lang="en" onclick="I18n.switchLanguage('en')">EN</span>
</div>
```

Add CSS for `.lang-switcher`:
```css
.lang-switcher { display: flex; gap: 0.5rem; align-items: center; }
.lang-option { cursor: pointer; padding: 0.25rem 0.5rem; border-radius: 4px; font-size: 0.85rem; color: var(--text-secondary); transition: all 0.2s; }
.lang-option:hover, .lang-option.active { color: var(--primary); font-weight: 600; }
```

Add `<script src="/static/js/i18n.js"></script>` before `</body>`.

Add inline script in `<head>` to prevent flash of untranslated content:
```html
<script>
    const lang = localStorage.getItem('lang') || 'ru';
    if (lang !== 'ru') document.documentElement.style.visibility = 'hidden';
</script>
```
And in `i18n.js` `init()`, after `applyTranslations()`:
```javascript
document.documentElement.style.visibility = '';
```

- [ ] **Step 2: Add data-i18n attributes to base.html nav links**

```html
<a ... data-i18n="nav.home">Главная</a>
<a ... data-i18n="nav.chat">Юридический консультант</a>
<!-- etc -->
```

- [ ] **Step 3: Add data-i18n to remaining templates**

Go through each template and add `data-i18n="key"` to translatable text elements. Keep hardcoded text as fallback (Russian).

Priority templates: `chat.html`, `index.html`, `about.html`, `tools.html`, `404.html`, `500.html`.
Admin templates (`admin.html`, `admin_login.html`, `admin_questions.html`) can stay Russian-only.

- [ ] **Step 4: Test language switching**

Open browser → click KZ → verify UI switches to Kazakh.
Open browser → click EN → verify UI switches to English.
Refresh page → verify language persists (localStorage).

- [ ] **Step 5: Commit**

```bash
git add templates/
git commit -m "feat: trilingual UI with RU/KZ/EN switcher"
```

---

## Task 9: Mobile-adaptive design improvements

**Files:**
- Modify: `templates/base.html`
- Modify: `templates/chat.html`
- Modify: `templates/index.html`
- Modify: `templates/law_generator.html`
- Modify: `templates/legal_analytics.html`

- [ ] **Step 1: Ensure proper mobile meta tags in base.html**

Verify `<head>` has:
```html
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<meta name="apple-mobile-web-app-capable" content="yes">
```

- [ ] **Step 2: Improve chat.html mobile layout**

Key mobile CSS additions at `@media (max-width: 768px)`:
```css
/* Input area */
.chat-input-area { padding: 0.5rem; }
.chat-input-area textarea { font-size: 16px; /* prevents iOS zoom */ }

/* Message bubbles */
.msg-bubble { max-width: 92%; font-size: 0.95rem; }

/* Sources panel */
.sources-panel { max-height: 40vh; overflow-y: auto; }

/* Suggestion cards */
.suggestions-grid { grid-template-columns: 1fr; gap: 0.5rem; }
```

- [ ] **Step 3: Improve index.html card layout for mobile**

Ensure cards use responsive grid:
```css
@media (max-width: 768px) {
    .tools-grid { grid-template-columns: 1fr; }
    .hero-section h1 { font-size: 1.75rem; }
    .hero-section p { font-size: 1rem; }
}
```

- [ ] **Step 4: Improve law_generator.html form for mobile**

```css
@media (max-width: 768px) {
    .form-container { padding: 1rem; }
    .step-nav { flex-direction: column; }
}
```

- [ ] **Step 5: Improve legal_analytics.html tables**

```css
@media (max-width: 768px) {
    .table-responsive { overflow-x: auto; -webkit-overflow-scrolling: touch; }
    .chart-container { height: 250px; }
}
```

- [ ] **Step 6: Test on mobile viewport**

Use Chrome DevTools → Toggle device toolbar → iPhone 14 Pro.
Check: chat, index, law generator, analytics pages.

- [ ] **Step 7: Commit**

```bash
git add templates/
git commit -m "feat: improved mobile-adaptive design"
```

---

## Task 10: Full integration test + cleanup

**Files:**
- Modify: `app.py` (if needed)

- [ ] **Step 1: Ensure Docker PostgreSQL is running**

Run: `docker compose up -d`
Expected: `lawai-postgres` container healthy

- [ ] **Step 2: Start fresh — create tables and load documents**

Run: `python app.py`
Expected:
- Tables created in PostgreSQL
- PDF documents from `docs/` auto-loaded
- Chunks created + embeddings generated
- RAG initialized automatically
- Server ready at http://localhost:5003

- [ ] **Step 3: Test chat in all 3 languages**

1. Open http://localhost:5003/chat
2. Ask in Russian: "Какие права граждан?"
3. Ask in Kazakh: "Азаматтардың құқықтары қандай?"
4. Ask in English: "What are citizen rights?"
5. Verify: responses in matching languages, sources shown, no duplicates

- [ ] **Step 4: Test language switcher**

1. Click RU/KZ/EN in navbar
2. Verify all UI text changes
3. Refresh page — language persists

- [ ] **Step 5: Test mobile view**

1. Open DevTools → mobile viewport
2. Navigate through all pages
3. Test chat on mobile

- [ ] **Step 6: Final commit**

```bash
git add -A
git commit -m "feat: LawAI v2 — PostgreSQL, PDF, i18n, mobile, auto-RAG"
```

---

## Server Deployment (after local testing)

When ready to deploy to lawvision.kz:

1. SSH to server
2. Install Docker if not present
3. `cd /home/kaznu2025/PycharmProjects/llm-law/law_rag`
4. `git checkout main && git pull origin main`
5. `docker compose up -d` (starts PostgreSQL)
6. Update `.env` on server: set `DATABASE_URL`, keep `LLM_PROVIDER_TYPE=ollama`
7. `pip install psycopg2-binary pdfplumber pgvector`
8. `systemctl --user restart lawvision.service`
9. Documents auto-load on first start

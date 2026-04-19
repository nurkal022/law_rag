# Contract Analysis & Generation Tool

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a full-featured contract analysis and generation tool to LawAI — users select a contract type, fill a form, and get a legally-structured contract for RK; or upload an existing contract for AI-powered risk/compliance analysis.

**Architecture:** New `contracts/` module following the same pattern as `law_generator/` (generator, analyzer, templates, export). Single page with two tabs: Generate and Analyze. LLM generates contracts via system prompts with contract templates. Analysis uses LLM + RAG context from legal documents. All UI trilingual (RU/KZ/EN) from day one.

**Tech Stack:** Flask routes, existing LLM provider (OpenAI/Ollama), existing RAG retriever for legal compliance, pdfplumber for PDF upload parsing, reportlab for PDF export, existing i18n system.

---

## File Structure

### New files
| File | Responsibility |
|------|---------------|
| `contracts/__init__.py` | Module exports: ContractGenerator, ContractAnalyzer |
| `contracts/generator.py` | Contract generation via LLM with structured prompts |
| `contracts/analyzer.py` | Contract analysis: risk detection, compliance check via LLM + RAG |
| `contracts/templates.py` | Contract structure templates for each type (sale, lease, employment, etc.) |
| `templates/contracts.html` | UI page — two tabs (Generate / Analyze), form, results |

### Modified files
| File | Changes |
|------|---------|
| `app.py` | Add `/contracts` page route + 4 API routes (`/api/contracts/generate`, `/api/contracts/analyze`, `/api/contracts/types`, `/api/contracts/export`) |
| `templates/base.html` | Add "Договоры" nav link |
| `templates/tools.html` | Add contract tool card (4th card) |
| `templates/index.html` | Add contract tool to homepage tools |
| `static/i18n/ru.json` | Add `contracts.*` and `nav.contracts` keys |
| `static/i18n/kz.json` | Add `contracts.*` and `nav.contracts` keys |
| `static/i18n/en.json` | Add `contracts.*` and `nav.contracts` keys |

---

## Task 1: Contract templates module

**Files:**
- Create: `contracts/__init__.py`
- Create: `contracts/templates.py`

- [ ] **Step 1: Create `contracts/__init__.py`**

```python
"""
Модуль анализа и генерации договоров для Республики Казахстан
"""

from .generator import ContractGenerator
from .analyzer import ContractAnalyzer
from .templates import ContractTemplates

__all__ = ['ContractGenerator', 'ContractAnalyzer', 'ContractTemplates']
```

- [ ] **Step 2: Create `contracts/templates.py`**

Define `ContractTemplates` class with:
- `CONTRACT_TYPES` dict — all contract types with metadata (id, name_ru, name_kz, name_en, required_fields, sections)
- Types: `sale` (купля-продажа), `lease` (аренда), `services` (оказание услуг), `employment` (трудовой), `loan` (займ), `supply` (поставка), `construction` (подряд), `nda` (конфиденциальность), `agency` (поручение/агентский)
- Each type defines: required fields list, section structure, legal references (articles of GK RK)
- `get_prompt_template(contract_type)` — returns structured prompt for LLM generation
- `get_fields(contract_type)` — returns form fields with labels (ru/kz/en), types, required flag

Contract structure sections per type (example for `sale`):
1. Преамбула (стороны, реквизиты)
2. Предмет договора
3. Цена и порядок расчётов
4. Права и обязанности сторон
5. Ответственность сторон
6. Форс-мажор
7. Порядок разрешения споров
8. Срок действия
9. Заключительные положения
10. Реквизиты и подписи сторон

Common fields for all types: `party1_name`, `party1_address`, `party1_iin_bin`, `party2_name`, `party2_address`, `party2_iin_bin`, `city`, `date`.

- [ ] **Step 3: Commit**

```bash
git add contracts/
git commit -m "feat: contract templates module with 9 contract types"
```

---

## Task 2: Contract generator

**Files:**
- Create: `contracts/generator.py`

- [ ] **Step 1: Create `contracts/generator.py`**

`ContractGenerator` class:
- `__init__(self, provider, retriever=None)` — takes LLM provider and optional RAG retriever
- `generate(self, contract_type: str, data: dict, language: str = 'ru') -> dict` — main method
  1. Validates contract_type exists in CONTRACT_TYPES
  2. Gets template from `ContractTemplates`
  3. Builds system prompt: "Вы — юридический эксперт по договорному праву РК. Составьте договор..."
  4. If retriever provided, fetches relevant legal context via RAG
  5. Calls LLM with structured prompt + user data
  6. Returns `{'success': True, 'contract_text': str, 'sections': dict, 'legal_references': list, 'metadata': dict}`
- `get_available_types(self) -> list` — returns list of contract types with names
- System prompt includes: respond in the language of the request, use proper legal terminology, reference specific articles of GK RK

- [ ] **Step 2: Commit**

```bash
git add contracts/generator.py
git commit -m "feat: contract generator with LLM integration"
```

---

## Task 3: Contract analyzer

**Files:**
- Create: `contracts/analyzer.py`

- [ ] **Step 1: Create `contracts/analyzer.py`**

`ContractAnalyzer` class:
- `__init__(self, provider, retriever=None)` — takes LLM provider and optional RAG retriever
- `analyze(self, text: str, contract_type: str = None) -> dict` — main method
  1. If contract_type not specified, first detect it from text
  2. Build analysis prompt asking LLM to evaluate:
     - Risk assessment (list of risks with severity: high/medium/low)
     - Missing clauses (mandatory sections not found)
     - Legal compliance (references to specific RK laws)
     - Recommendations (specific improvements)
     - Overall score (0-100)
  3. If retriever provided, fetch relevant legal documents for compliance check
  4. Returns `{'success': True, 'analysis': dict}` with structured results
- `extract_text_from_file(self, file_storage) -> str` — extract text from uploaded PDF/DOCX/TXT
  - PDF: use pdfplumber
  - DOCX: use python-docx (already in deps as part of weasyprint chain) or simple text extraction
  - TXT: direct read

- [ ] **Step 2: Commit**

```bash
git add contracts/analyzer.py
git commit -m "feat: contract analyzer with risk detection and compliance check"
```

---

## Task 4: Flask routes

**Files:**
- Modify: `app.py`

- [ ] **Step 1: Add imports and initialization**

Near existing law_generator imports, add:
```python
from contracts import ContractGenerator, ContractAnalyzer, ContractTemplates
```

After law_generator initialization:
```python
contract_templates = ContractTemplates()
contract_generator = ContractGenerator(provider=provider, retriever=None)
contract_analyzer = ContractAnalyzer(provider=provider, retriever=None)
```

- [ ] **Step 2: Add page route**

```python
@app.route('/contracts')
def contracts_page():
    """Страница анализа и генерации договоров"""
    types = contract_templates.get_all_types()
    return render_template('contracts.html', contract_types=types)
```

- [ ] **Step 3: Add API routes**

```python
@app.route('/api/contracts/types')
def get_contract_types():
    """Список типов договоров"""
    return jsonify({'success': True, 'types': contract_templates.get_all_types()})

@app.route('/api/contracts/fields/<contract_type>')
def get_contract_fields(contract_type):
    """Поля формы для конкретного типа договора"""
    fields = contract_templates.get_fields(contract_type)
    if not fields:
        return jsonify({'success': False, 'error': 'Неизвестный тип договора'}), 404
    return jsonify({'success': True, 'fields': fields})

@app.route('/api/contracts/generate', methods=['POST'])
def generate_contract():
    """Генерация договора"""
    data = request.get_json()
    contract_type = data.pop('contract_type', None)
    language = data.pop('language', 'ru')
    if not contract_type:
        return jsonify({'success': False, 'error': 'Не указан тип договора'}), 400
    # Pass retriever if RAG is initialized
    if rag_initialized and retriever:
        contract_generator.retriever = retriever
    result = contract_generator.generate(contract_type, data, language)
    return jsonify(result)

@app.route('/api/contracts/analyze', methods=['POST'])
def analyze_contract():
    """Анализ загруженного договора"""
    if 'file' in request.files:
        file = request.files['file']
        text = contract_analyzer.extract_text_from_file(file)
    else:
        data = request.get_json()
        text = data.get('text', '')
    if not text:
        return jsonify({'success': False, 'error': 'Нет текста для анализа'}), 400
    contract_type = request.form.get('contract_type') or (request.get_json() or {}).get('contract_type')
    if rag_initialized and retriever:
        contract_analyzer.retriever = retriever
    result = contract_analyzer.analyze(text, contract_type)
    return jsonify(result)
```

- [ ] **Step 4: Commit**

```bash
git add app.py
git commit -m "feat: contract routes — page, generate, analyze, types APIs"
```

---

## Task 5: UI template

**Files:**
- Create: `templates/contracts.html`

- [ ] **Step 1: Create contracts.html**

Template extends `base.html`. Two-tab layout:

**Tab 1 — Генерация:**
- Left sidebar: contract type selector (cards/list), language select
- Main area: dynamic form (loads fields via `/api/contracts/fields/<type>` on type change)
- Generate button → shows loading modal → displays result with sections accordion
- Export buttons: copy text, download TXT

**Tab 2 — Анализ:**
- File upload zone (drag & drop or file input, accept .pdf,.docx,.txt)
- Optional: contract type selector for more accurate analysis
- Analyze button → loading → displays:
  - Overall score with color badge
  - Risk list (severity-colored cards)
  - Missing clauses list
  - Legal compliance notes
  - Recommendations

Design: same style as `law_generator.html` — dashboard cards, compact fonts, primary blue accent.

All visible text uses `data-i18n` attributes.

- [ ] **Step 2: Commit**

```bash
git add templates/contracts.html
git commit -m "feat: contracts UI with generate and analyze tabs"
```

---

## Task 6: Navigation + i18n + tools page

**Files:**
- Modify: `templates/base.html`
- Modify: `templates/tools.html`
- Modify: `templates/index.html`
- Modify: `static/i18n/ru.json`
- Modify: `static/i18n/kz.json`
- Modify: `static/i18n/en.json`

- [ ] **Step 1: Add nav link to base.html**

Add between existing nav links (after "Инструменты"):
```html
<a class="nav-link {% block nav_contracts %}{% endblock %}" href="/contracts" data-i18n="nav.contracts">Договоры</a>
```

Also add to footer links section.

- [ ] **Step 2: Add contract card to tools.html**

Add a 4th tool card (update grid to `repeat(4, 1fr)`):
```html
<div class="tool-card">
    <div class="tc-icon" style="background: rgba(5,150,105,0.08); color: #059669;">
        <i class="fas fa-file-contract"></i>
    </div>
    <h3 data-i18n="tools.contracts_title">Договоры</h3>
    <p class="tc-desc" data-i18n="tools.contracts_desc">Генерация и анализ договоров по законодательству РК</p>
    <div class="tc-tags">
        <span class="tc-tag" data-i18n="tools.tag_generation">Генерация</span>
        <span class="tc-tag" data-i18n="tools.tag_analysis">Анализ</span>
        <span class="tc-tag">9 типов</span>
    </div>
    <a href="/contracts" class="tc-link tc-link-blue"><span data-i18n="common.open">Открыть</span> <i class="fas fa-arrow-right"></i></a>
</div>
```

Update tools.title from "Три ИИ-инструмента" to "Четыре ИИ-инструмента" (and grid back to 4 columns).

- [ ] **Step 3: Add contract tool card to index.html**

Add similar card to the tools section on the homepage.

- [ ] **Step 4: Add i18n keys to all 3 JSON files**

Keys to add:
```json
"nav.contracts": "Договоры" / "Шарттар" / "Contracts",
"contracts.title": "Анализ и генерация договоров" / ... / ...,
"contracts.subtitle": "Создание и проверка договоров по стандартам РК",
"contracts.tab_generate": "Генерация" / "Құрастыру" / "Generate",
"contracts.tab_analyze": "Анализ" / "Талдау" / "Analyze",
"contracts.select_type": "Выберите тип договора",
"contracts.generate_btn": "Сгенерировать договор",
"contracts.analyze_btn": "Проанализировать",
"contracts.upload_file": "Загрузите файл договора",
"contracts.upload_hint": "PDF, DOCX или TXT",
"contracts.or_paste": "Или вставьте текст договора",
"contracts.result_title": "Договор",
"contracts.risks": "Риски",
"contracts.missing": "Пропущенные пункты",
"contracts.compliance": "Соответствие законодательству",
"contracts.recommendations": "Рекомендации",
"contracts.score": "Оценка",
"contracts.copy": "Копировать",
"contracts.download": "Скачать",
"tools.contracts_title": "Договоры" / "Шарттар" / "Contracts",
"tools.contracts_desc": "Генерация и анализ договоров по законодательству РК",
"tools.tag_generation": "Генерация" / "Құрастыру" / "Generation",
"tools.tag_analysis": "Анализ" / "Талдау" / "Analysis"
```

- [ ] **Step 5: Commit**

```bash
git add templates/base.html templates/tools.html templates/index.html static/i18n/
git commit -m "feat: contracts in nav, tools page, i18n translations"
```

---

## Task 7: Integration test

- [ ] **Step 1: Start the app**

```bash
python app.py
```

Verify: no import errors, `/contracts` page loads.

- [ ] **Step 2: Test contract generation**

Open http://localhost:5003/contracts
1. Select "Купля-продажа" type
2. Fill form fields
3. Click generate
4. Verify contract text appears with sections

- [ ] **Step 3: Test contract analysis**

1. Switch to "Анализ" tab
2. Paste sample contract text
3. Click analyze
4. Verify risks, compliance, recommendations appear

- [ ] **Step 4: Test i18n**

Switch language to EN and KZ — verify all contract page text translates.

- [ ] **Step 5: Test mobile view**

Open DevTools → mobile viewport → check contracts page layout.

- [ ] **Step 6: Final commit**

```bash
git add -A
git commit -m "feat: contract analysis and generation tool"
```

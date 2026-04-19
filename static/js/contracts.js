let selectedType = null;
let currentFields = [];
let generatedContract = '';

// ===== Markdown rendering =====
function renderContractMarkdown(md) {
  const el = document.getElementById('contract-text');
  if (!el) return;
  if (typeof marked !== 'undefined') {
    el.innerHTML = marked.parse(md || '');
    el.classList.add('md-rendered');
  } else {
    el.textContent = md || '';
    el.classList.remove('md-rendered');
  }
}

function selectContractType(typeId) {
    selectedType = typeId;
    document.querySelectorAll('.type-card').forEach(c => c.classList.remove('selected'));
    document.querySelector(`.type-card[data-type="${typeId}"]`).classList.add('selected');

    // Load fields
    fetch(`/api/contracts/fields/${typeId}`)
        .then(r => r.json())
        .then(data => {
            if (data.success) {
                currentFields = data.fields;
                renderFormFields(data.fields);
                document.getElementById('selected-type-name').textContent = data.type_info.name_ru;
                document.getElementById('selected-type-legal').textContent = data.type_info.legal_basis || '';

                // Set icon from the clicked card
                const card = document.querySelector(`.type-card[data-type="${typeId}"]`);
                const iconClass = card?.querySelector('.type-icon i')?.className || '';
                const iconOnly = iconClass.replace(/^fas\s*/, '');
                document.getElementById('selected-type-icon').className = 'fas ' + iconOnly;

                document.getElementById('step-select-type').style.display = 'none';
                document.getElementById('step-fill-form').style.display = 'block';
                document.getElementById('generate-result').style.display = 'none';
            }
        });
}

function backToTypeSelect() {
    document.getElementById('step-select-type').style.display = 'block';
    document.getElementById('step-fill-form').style.display = 'none';
    document.getElementById('generate-result').style.display = 'none';
}

function renderFormFields(fields) {
  const parties = document.getElementById('form-fields-parties');
  const main = document.getElementById('form-fields-main');
  parties.innerHTML = ''; main.innerHTML = '';
  fields.forEach(f => {
    const target = f.name.startsWith('party_') ? parties : main;
    const colClass = f.type === 'textarea' ? 'col-md-12' : 'col-md-6';
    let input = '';
    if (f.type === 'textarea') {
      input = `<textarea class="form-control" name="${f.name}" rows="3" placeholder="${f.label_ru}" ${f.required ? 'required' : ''}></textarea>`;
    } else if (f.type === 'date') {
      input = `<input type="date" class="form-control" name="${f.name}" ${f.required ? 'required' : ''}>`;
    } else if (f.type === 'number') {
      input = `<input type="number" class="form-control" name="${f.name}" placeholder="${f.label_ru}" ${f.required ? 'required' : ''}>`;
    } else if (f.type === 'select' && f.options) {
      input = `<select class="form-select" name="${f.name}" ${f.required ? 'required' : ''}><option value="">Выберите...</option>${f.options.map(o => `<option value="${o}">${o}</option>`).join('')}</select>`;
    } else {
      input = `<input type="text" class="form-control" name="${f.name}" placeholder="${f.label_ru}" ${f.required ? 'required' : ''}>`;
    }
    target.insertAdjacentHTML('beforeend', `<div class="${colClass} mb-3"><label class="form-label">${f.label_ru}${f.required ? '<span class="req">*</span>' : ''}</label>${input}</div>`);
  });
}

function generateContract() {
    const form = document.getElementById('contract-form');
    const formData = new FormData(form);
    const data = { contract_type: selectedType, language: document.getElementById('contract-language').value };
    for (let [key, value] of formData.entries()) {
        if (value.trim()) data[key] = value.trim();
    }

    showGenSkeleton();

    fetch('/api/contracts/generate', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(data)
    })
    .then(r => r.json())
    .then(result => {
        hideGenSkeleton();
        if (result.success) {
            generatedContract = result.contract_text;
            currentContractId = result.contract_id || null;
            renderContractMarkdown(generatedContract);
            document.getElementById('generate-result').style.display = 'block';
            document.getElementById('generate-result').scrollIntoView({behavior: 'smooth'});
            toast(result.contract_id ? 'Договор сгенерирован и сохранён' : 'Договор сгенерирован', 'success');
        } else {
            toast(result.error || 'Ошибка генерации', 'error');
        }
    })
    .catch(() => { hideGenSkeleton(); toast('Ошибка сети', 'error'); });
}

function copyContract() {
    navigator.clipboard.writeText(generatedContract).then(() => {
        const btn = event.target.closest('button');
        const orig = btn.innerHTML;
        btn.innerHTML = '<i class="fas fa-check"></i> OK';
        setTimeout(() => btn.innerHTML = orig, 1500);
        toast('Скопировано в буфер обмена', 'success');
    });
}

// ===== ANALYZE =====

document.addEventListener('DOMContentLoaded', () => {
    const uploadZone = document.getElementById('upload-zone');
    if (uploadZone) {
        uploadZone.addEventListener('dragover', e => { e.preventDefault(); uploadZone.classList.add('dragover'); });
        uploadZone.addEventListener('dragleave', () => uploadZone.classList.remove('dragover'));
        uploadZone.addEventListener('drop', e => {
            e.preventDefault();
            uploadZone.classList.remove('dragover');
            if (e.dataTransfer.files.length) {
                document.getElementById('file-input').files = e.dataTransfer.files;
                handleFileSelect(document.getElementById('file-input'));
            }
        });
    }

    // My contracts tab filters
    const typeSel = document.getElementById('my-filter-type');
    const statusSel = document.getElementById('my-filter-status');
    typeSel?.addEventListener('change', loadMyContracts);
    statusSel?.addEventListener('change', loadMyContracts);
    const myTabLink = document.getElementById('myTabLink');
    myTabLink?.addEventListener('shown.bs.tab', loadMyContracts);
    // Deep link: #myTab opens the tab
    if (location.hash === '#myTab' && myTabLink) bootstrap.Tab.getOrCreateInstance(myTabLink).show();
});

function handleFileSelect(input) {
    if (input.files.length) {
        document.getElementById('file-name').textContent = input.files[0].name;
        document.getElementById('file-info').style.display = 'block';
    }
}

function analyzeContract() {
    const fileInput = document.getElementById('file-input');
    const textInput = document.getElementById('contract-text-input');
    const contractType = document.getElementById('analyze-type').value;

    let fetchPromise;
    if (fileInput.files.length) {
        const formData = new FormData();
        formData.append('file', fileInput.files[0]);
        if (contractType) formData.append('contract_type', contractType);
        fetchPromise = fetch('/api/contracts/analyze', { method: 'POST', body: formData });
    } else if (textInput.value.trim()) {
        fetchPromise = fetch('/api/contracts/analyze', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ text: textInput.value.trim(), contract_type: contractType || null })
        });
    } else {
        toast('Загрузите файл или вставьте текст договора', 'error');
        return;
    }

    toast('Анализируем договор...', 'info');

    fetchPromise
        .then(r => r.json())
        .then(result => {
            if (result.success) {
                displayAnalysisResult(result.analysis);
                toast('Анализ завершён', 'success');
            } else {
                toast(result.error || 'Ошибка анализа', 'error');
            }
        })
        .catch(() => { toast('Ошибка сети', 'error'); });
}

function displayAnalysisResult(analysis) {
    document.getElementById('analysis-result').style.display = 'block';

    // Score
    const score = analysis.overall_score || 0;
    const scoreEl = document.getElementById('score-circle');
    scoreEl.textContent = score;
    scoreEl.className = 'score-circle ' + (score >= 70 ? 'score-high' : score >= 40 ? 'score-medium' : 'score-low');
    document.getElementById('score-summary').textContent = analysis.summary || '';

    // Risks
    const risksEl = document.getElementById('risks-container');
    risksEl.innerHTML = '';
    (analysis.risks || []).forEach(r => {
        risksEl.innerHTML += `<div class="risk-card ${r.severity}"><div class="risk-title">${r.title}</div><div class="risk-desc">${r.description}</div><small class="text-muted"><i class="fas fa-lightbulb"></i> ${r.recommendation || ''}</small></div>`;
    });
    if (!analysis.risks?.length) risksEl.innerHTML = '<p class="text-muted mb-0" style="font-size:0.8125rem">Риски не обнаружены</p>';

    // Missing clauses
    const missingEl = document.getElementById('missing-container');
    missingEl.innerHTML = '';
    (analysis.missing_clauses || []).forEach(m => {
        const badge = m.importance === 'critical' ? 'bg-danger' : m.importance === 'recommended' ? 'bg-warning' : 'bg-secondary';
        missingEl.innerHTML += `<div class="mb-2 p-2 border rounded"><div class="d-flex justify-content-between"><strong style="font-size:0.8125rem">${m.clause}</strong><span class="badge ${badge}" style="font-size:0.65rem">${m.importance}</span></div><small class="text-muted">${m.reason || ''}</small></div>`;
    });
    if (!analysis.missing_clauses?.length) missingEl.innerHTML = '<p class="text-muted mb-0" style="font-size:0.8125rem">Все обязательные пункты присутствуют</p>';

    // Compliance
    const compEl = document.getElementById('compliance-container');
    compEl.innerHTML = '';
    (analysis.compliance || []).forEach(c => {
        const icon = c.status === 'compliant' ? 'fa-check-circle text-success' : c.status === 'warning' ? 'fa-exclamation-triangle text-warning' : 'fa-times-circle text-danger';
        compEl.innerHTML += `<div class="mb-2"><i class="fas ${icon}"></i> <strong style="font-size:0.8125rem">${c.law}</strong><br><small class="text-muted">${c.note || ''}</small></div>`;
    });
    if (!analysis.compliance?.length) compEl.innerHTML = '<p class="text-muted mb-0" style="font-size:0.8125rem">Нет данных о соответствии</p>';

    // Recommendations
    const recEl = document.getElementById('recommendations-container');
    recEl.innerHTML = '';
    (analysis.recommendations || []).forEach(r => {
        const badge = r.priority === 'high' ? 'bg-danger' : r.priority === 'medium' ? 'bg-warning' : 'bg-info';
        recEl.innerHTML += `<div class="mb-2 p-2 border rounded"><div class="d-flex justify-content-between"><strong style="font-size:0.8125rem">${r.title}</strong><span class="badge ${badge}" style="font-size:0.65rem">${r.priority}</span></div><small class="text-muted">${r.description || ''}</small></div>`;
    });
    if (!analysis.recommendations?.length) recEl.innerHTML = '<p class="text-muted mb-0" style="font-size:0.8125rem">Нет рекомендаций</p>';

    document.getElementById('analysis-result').scrollIntoView({behavior: 'smooth'});
}

// ===== Toasts =====
function toast(msg, type = 'info') {
    const stack = document.getElementById('toast-stack');
    if (!stack) return;
    const el = document.createElement('div');
    el.className = `lv-toast ${type}`;
    const icon = type === 'success' ? 'fa-check-circle' : type === 'error' ? 'fa-exclamation-circle' : 'fa-info-circle';
    el.innerHTML = `<i class="fas ${icon} toast-icon"></i><div>${msg}</div>`;
    stack.appendChild(el);
    setTimeout(() => { el.classList.add('hiding'); setTimeout(() => el.remove(), 220); }, 3200);
}

// ===== Contract id tracking =====
let currentContractId = null;

// ===== Skeleton helpers =====
function showGenSkeleton() {
    const sk = document.getElementById('gen-skeleton');
    const res = document.getElementById('generate-result');
    if (sk) sk.style.display = 'block';
    if (res) res.style.display = 'none';
}
function hideGenSkeleton() {
    const sk = document.getElementById('gen-skeleton');
    if (sk) sk.style.display = 'none';
}

// ===== Edit mode =====
function toggleEdit() {
  const el = document.getElementById('contract-text');
  if (!el) return;
  const editing = el.getAttribute('contenteditable') === 'true';
  const label = document.getElementById('edit-btn-label');
  if (editing) {
    const newText = el.innerText;
    el.setAttribute('contenteditable', 'false');
    if (label) label.textContent = 'Редактировать';
    if (currentContractId && newText !== generatedContract) {
      fetch(`/api/contracts/${currentContractId}`, {
        method: 'PATCH', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ text: newText }),
      }).then(r => r.json()).then(d => {
        if (d.success) { generatedContract = newText; toast('Изменения сохранены', 'success'); }
        else toast('Не удалось сохранить', 'error');
      });
    } else {
      generatedContract = newText;
    }
    renderContractMarkdown(generatedContract);
  } else {
    el.classList.remove('md-rendered');
    el.textContent = generatedContract;
    el.setAttribute('contenteditable', 'true');
    el.focus();
    if (label) label.textContent = 'Сохранить';
  }
}

function markReady() {
    if (!currentContractId) { toast('Сначала сгенерируйте договор', 'info'); return; }
    fetch(`/api/contracts/${currentContractId}`, {
        method: 'PATCH',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ status: 'ready' }),
    }).then(r => r.json()).then(d => {
        if (d.success) { toast('Статус: готов к подписанию', 'success'); loadMyContracts(); }
        else toast('Не удалось обновить статус', 'error');
    });
}

// ===== Download =====
function downloadContract(fmt = 'docx') {
    if (currentContractId) {
        window.location = `/api/contracts/${currentContractId}/export?fmt=${encodeURIComponent(fmt)}`;
        return;
    }
    // Fallback: no id yet — trigger server-side generation not possible, offer plain download
    const blob = new Blob([generatedContract], { type: 'text/plain;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `contract_${selectedType || 'doc'}_${new Date().toISOString().slice(0,10)}.txt`;
    a.click();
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

function escapeHtml(s) {
    return (s || '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function loadMyContracts() {
    const type = document.getElementById('my-filter-type')?.value || '';
    const status = document.getElementById('my-filter-status')?.value || '';
    const params = new URLSearchParams();
    if (type) params.set('type', type);
    if (status) params.set('status', status);
    const grid = document.getElementById('my-contracts-grid');
    const empty = document.getElementById('my-empty');
    const loading = document.getElementById('my-loading');
    if (!grid) return;
    loading.style.display = 'block';
    grid.style.display = 'none';
    empty.style.display = 'none';
    fetch(`/api/contracts/my?${params}`)
        .then(r => r.json())
        .then(data => {
            loading.style.display = 'none';
            grid.innerHTML = '';
            const badge = document.getElementById('contracts-count-badge');
            if (badge) badge.textContent = data.total ?? 0;
            if (!data.contracts?.length) { empty.style.display = 'block'; return; }
            grid.style.display = 'grid';
            data.contracts.forEach(c => {
                const card = document.createElement('div');
                card.className = 'my-card';
                card.onclick = () => openContract(c.id);
                card.innerHTML = `
                    <div class="head">
                        <span class="type-icon"><i class="fas ${TYPE_ICON[c.contract_type] || 'fa-file-contract'}"></i></span>
                        <div class="title">${escapeHtml(c.title || c.contract_type)}</div>
                        <span class="status-badge status-${c.status}">${STATUS_LABEL[c.status] || c.status}</span>
                    </div>
                    <div class="preview">${escapeHtml(c.preview || '')}</div>
                    <div class="meta">
                        <span>${new Date(c.updated_at).toLocaleDateString('ru-RU', { day: '2-digit', month: 'short', year: 'numeric' })}</span>
                        <span class="source-tag">${c.source === 'uploaded' ? '📎 Загружен' : '✨ Сгенерирован'}</span>
                    </div>`;
                grid.appendChild(card);
            });
        })
        .catch(() => { loading.style.display = 'none'; toast('Не удалось загрузить договоры', 'error'); });
}

function openContract(id) {
    fetch(`/api/contracts/${id}`).then(r => r.json()).then(data => {
        if (!data.success) return toast('Не удалось загрузить', 'error');
        const c = data.contract;
        currentContractId = c.id;
        generatedContract = c.text;
        selectedType = c.contract_type;
        const genTab = document.querySelector('a[href="#generateTab"]');
        if (genTab) bootstrap.Tab.getOrCreateInstance(genTab).show();
        document.getElementById('step-select-type').style.display = 'none';
        document.getElementById('step-fill-form').style.display = 'none';
        renderContractMarkdown(generatedContract);
        document.getElementById('generate-result').style.display = 'block';
        document.getElementById('generate-result').scrollIntoView({ behavior: 'smooth' });
    });
}

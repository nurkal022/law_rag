// Workspace — runs on /contracts/<id>
(function(){
  const root = document.querySelector('.ws-wrap');
  if (!root) return;
  const contractId = root.dataset.contractId;
  const explorerUrl = root.dataset.explorerUrl || '';
  let contract = JSON.parse(document.getElementById('contract-data').textContent);
  window._wsContract = contract;

  function statusLabel(s) {
    const map = { draft: 'Черновик', ready_to_sign: 'Ждёт подписи', partially_signed: 'Частично подписан', signed: 'Подписан', on_chain: 'В блокчейне', cancelled: 'Отменён', active: 'Действует', completed: 'Завершён' };
    return map[s] || s || 'draft';
  }

  function renderDoc() {
    const el = document.getElementById('contract-text');
    if (typeof marked !== 'undefined') { el.innerHTML = marked.parse(contract.text || ''); el.classList.add('md-rendered'); }
    else { el.textContent = contract.text || ''; el.classList.remove('md-rendered'); }
    document.getElementById('ws-hash').textContent = (contract.hash_sha256 || '').slice(0, 16) + '…';
    const badge = document.getElementById('ws-status-badge');
    badge.textContent = statusLabel(contract.status);
    badge.className = 'status-badge status-' + (contract.status || 'draft');
  }

  function renderStructure() {
    const panel = document.getElementById('ws-structure-panel');
    const body = document.getElementById('ws-structure-body');
    const hasStruct = (contract.parties?.length) || (contract.obligations?.length) || (contract.financial_terms && Object.keys(contract.financial_terms).length);
    if (!hasStruct) { panel.style.display = 'none'; return; }
    panel.style.display = 'block';
    const parts = [];
    if (contract.parties?.length) {
      parts.push('<div><b>Стороны:</b><ul style="margin:0.25rem 0 0.5rem 1rem">' + contract.parties.map(p => `<li>${escapeHtml(p.role || '')} — ${escapeHtml(p.name || '')}${p.iin_bin ? ` (${escapeHtml(p.iin_bin)})` : ''}</li>`).join('') + '</ul></div>');
    }
    if (contract.obligations?.length) {
      parts.push('<div><b>Обязательства:</b><ul style="margin:0.25rem 0 0.5rem 1rem">' + contract.obligations.map(o => `<li>${escapeHtml(o.party || '')}: ${escapeHtml(o.action || '')}${o.amount ? ` — ${o.amount}` : ''}</li>`).join('') + '</ul></div>');
    }
    if (contract.financial_terms && Object.keys(contract.financial_terms).length) {
      const f = contract.financial_terms;
      parts.push(`<div><b>Финансы:</b> ${f.amount ?? '—'} ${f.currency || ''} ${f.schedule ? `(${escapeHtml(f.schedule)})` : ''}</div>`);
    }
    body.innerHTML = parts.join('');
  }

  function renderSigning() {
    const body = document.getElementById('ws-sign-body');
    const s = contract.status || 'draft';
    if (s === 'draft') {
      body.innerHTML = `
        <p class="text-muted" style="font-size:0.8125rem">Когда текст готов — запустите подписание. После запуска текст будет зафиксирован.</p>
        <button class="btn btn-primary btn-sm" onclick="wsLockForSigning()"><i class="fas fa-lock me-1"></i>Запустить подписание</button>`;
      return;
    }
    const signers = contract.required_signers || [];
    const signed = contract.pkcs7_envelopes || [];
    const signedRoles = new Set(signed.map(e => e.party_role));
    const rows = signers.map(sig => `
      <div class="signer-row">
        <i class="fas ${signedRoles.has(sig.role) ? 'fa-check-circle text-success' : 'fa-circle-notch text-muted'}"></i>
        <div class="who"><div class="name">${escapeHtml(sig.name || sig.role || '')}</div><div class="iin">${escapeHtml(sig.iin_bin || '—')} · ${escapeHtml(sig.role || '')}</div></div>
        <span class="status-badge status-${signedRoles.has(sig.role) ? 'signed' : 'draft'}">${signedRoles.has(sig.role) ? 'Подписано' : 'Ожидает'}</span>
      </div>`).join('');
    const myRolePending = signers.find(sig => !signedRoles.has(sig.role));
    const canCancel = signed.length === 0 && (s === 'ready_to_sign');
    const signButtons = (s === 'ready_to_sign' || s === 'partially_signed') && myRolePending ? `
      <div class="row-actions mt-2">
        <button class="btn btn-primary btn-sm" onclick="wsSignNCALayer('${escapeHtml(myRolePending.role)}')"><i class="fas fa-signature me-1"></i>Подписать через NCALayer</button>
        <button class="btn btn-outline-secondary btn-sm" onclick="wsOpenEgovStub()"><i class="fas fa-qrcode me-1"></i>eGov Mobile — скоро</button>
      </div>` : '';
    body.innerHTML = `
      <div>${rows || '<p class="text-muted" style="font-size:0.8125rem">Список подписантов пуст</p>'}</div>
      ${signButtons}
      ${canCancel ? '<div class="mt-2"><button class="btn btn-outline-danger btn-sm" onclick="wsCancelSigning()"><i class="fas fa-xmark me-1"></i>Отменить подписание</button></div>' : ''}`;
  }

  function renderChain() {
    const body = document.getElementById('ws-chain-body');
    const s = contract.status;
    if (!contract.blockchain_tx && s !== 'signed') {
      body.innerHTML = '<p class="text-muted" style="font-size:0.8125rem">Станет доступно после сбора всех подписей.</p>';
      return;
    }
    if (!contract.blockchain_tx) {
      body.innerHTML = `<p style="font-size:0.8125rem">Зафиксируйте hash и метаданные в смарт-контракте. Сам документ НЕ записывается.</p>
        <button class="btn btn-primary btn-sm" onclick="wsAnchor()"><i class="fas fa-link me-1"></i>Зафиксировать в blockchain</button>`;
      return;
    }
    const tx = contract.blockchain_tx;
    const explorerLink = explorerUrl && tx.tx_hash ? `<a href="${explorerUrl}/tx/${tx.tx_hash}" target="_blank" rel="noopener">открыть в explorer</a>` : '';
    body.innerHTML = `
      <div class="kv"><span>Сеть</span><b>${escapeHtml(tx.chain || '')}</b></div>
      <div class="kv"><span>Блок</span><b>${tx.block_number ?? '—'}</b></div>
      <div class="kv"><span>Подписантов</span><b>${tx.signature_count ?? (contract.pkcs7_envelopes || []).length}</b></div>
      <div class="chain-tx" title="tx hash">${escapeHtml(tx.tx_hash || '')}</div>
      ${explorerLink ? `<div style="font-size:0.8125rem">${explorerLink}</div>` : ''}`;
  }

  function renderAll() { renderDoc(); renderStructure(); renderSigning(); renderChain(); }

  async function refresh() {
    const r = await fetch(`/api/contracts/${contractId}`); const d = await r.json();
    if (d.success) { contract = d.contract; window._wsContract = contract; renderAll(); }
  }

  window.wsToggleEdit = async function() {
    const el = document.getElementById('contract-text');
    const label = document.getElementById('ws-edit-label');
    const editing = el.getAttribute('contenteditable') === 'true';
    if (editing) {
      const newText = el.innerText;
      el.setAttribute('contenteditable', 'false'); label.textContent = 'Редактировать';
      if (newText !== contract.text) {
        const r = await fetch(`/api/contracts/${contractId}`, { method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ text: newText }) });
        const d = await r.json();
        if (d.success) { contract = d.contract; toast('Сохранено', 'success'); }
        else toast(d.error || 'Ошибка', 'error');
      }
      renderDoc();
    } else {
      if (contract.status && contract.status !== 'draft') { toast('Текст заблокирован — договор в процессе подписания', 'error'); return; }
      el.classList.remove('md-rendered'); el.textContent = contract.text || '';
      el.setAttribute('contenteditable', 'true'); el.focus(); label.textContent = 'Сохранить';
    }
  };

  window.wsStructure = async function() {
    toast('Извлекаем структуру...', 'info');
    const r = await fetch(`/api/contracts/${contractId}/structure`, { method: 'POST' });
    const d = await r.json();
    if (d.success) { await refresh(); toast('Структура извлечена', 'success'); }
    else toast(d.error || 'Не удалось', 'error');
  };

  window.wsLockForSigning = async function() {
    const r = await fetch(`/api/contracts/${contractId}/lock-for-signing`, { method: 'POST', headers: {'Content-Type':'application/json'}, body: '{}' });
    const d = await r.json();
    if (d.success) { contract = d.contract; renderAll(); toast('Подписание запущено', 'success'); }
    else toast(d.error || 'Не удалось', 'error');
  };

  window.wsCancelSigning = async function() {
    if (!confirm('Вернуть в черновик? Подписей пока нет.')) return;
    const r = await fetch(`/api/contracts/${contractId}/cancel-signing`, { method: 'POST' });
    const d = await r.json();
    if (d.success) { contract = d.contract; renderAll(); toast('Возвращено в черновик', 'success'); }
    else toast(d.error || 'Не удалось', 'error');
  };

  window.wsSignNCALayer = async function(partyRole) {
    if (typeof NCALayerClient === 'undefined') { toast('NCALayer клиент ещё не загружен (Phase 6)', 'error'); return; }
    try {
      toast('Открываю NCALayer…', 'info');
      const pkcs7 = await new NCALayerClient().sign(b64FromHex(contract.signed_hash || contract.hash_sha256));
      const r = await fetch(`/api/contracts/${contractId}/signatures`, { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({ party_role: partyRole, pkcs7_b64: pkcs7 }) });
      const d = await r.json();
      if (d.success) { contract = d.contract; renderAll(); toast('Подписано', 'success'); }
      else toast(d.error || 'Ошибка проверки подписи', 'error');
    } catch (e) { toast(e.message || 'Ошибка подписи', 'error'); }
  };

  window.wsOpenEgovStub = function() { new bootstrap.Modal(document.getElementById('egov-qr-modal')).show(); };

  window.wsAnchor = async function() {
    toast('Отправляем транзакцию...', 'info');
    const r = await fetch(`/api/contracts/${contractId}/anchor`, { method: 'POST' });
    const d = await r.json();
    if (d.success) { contract = d.contract; renderAll(); toast('Зафиксировано в блокчейне', 'success'); }
    else toast(d.error || 'Ошибка блокчейна', 'error');
  };

  window.wsDownload = function(fmt) { window.location = `/api/contracts/${contractId}/export?fmt=${fmt}`; };
  window.wsCopyHash = function() { navigator.clipboard.writeText(contract.hash_sha256 || ''); toast('Hash скопирован', 'success'); };
  window.wsDelete = async function() {
    if (!confirm('Удалить договор? Действие необратимо.')) return;
    const r = await fetch(`/api/contracts/${contractId}`, { method: 'DELETE' });
    const d = await r.json();
    if (d.success) { window.location = '/contracts'; } else toast(d.error, 'error');
  };

  function escapeHtml(s) { return (s || '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }
  function b64FromHex(hex) { const b = new Uint8Array(hex.length / 2); for (let i = 0; i < hex.length; i += 2) b[i / 2] = parseInt(hex.substr(i, 2), 16); return btoa(String.fromCharCode(...b)); }

  renderAll();
})();

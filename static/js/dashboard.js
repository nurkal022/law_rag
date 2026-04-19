const STATUS_LABEL_DASH = {
  draft: 'Черновик', ready_to_sign: 'Ждёт подписи', partially_signed: 'Частично подписан',
  signed: 'Подписан', on_chain: 'В блокчейне', active: 'Действует', completed: 'Завершён', cancelled: 'Отменён',
};
const TYPE_ICON_DASH = {
  sale: 'fa-shopping-cart', lease: 'fa-building', services: 'fa-briefcase',
  employment: 'fa-user-tie', loan: 'fa-hand-holding-usd', supply: 'fa-truck',
  construction: 'fa-hard-hat', nda: 'fa-user-secret', agency: 'fa-handshake',
  other: 'fa-file-contract',
};

function escapeHtmlDash(s) {
  return (s || '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function loadDashList() {
  const type = document.getElementById('dash-filter-type').value;
  const status = document.getElementById('dash-filter-status').value;
  const params = new URLSearchParams();
  if (type) params.set('type', type);
  if (status) params.set('status', status);
  fetch(`/api/contracts/my?${params}`).then(r => r.json()).then(data => {
    const grid = document.getElementById('dash-grid');
    const empty = document.getElementById('dash-empty');
    grid.innerHTML = '';
    if (!data.contracts?.length) { empty.style.display = 'block'; grid.style.display = 'none'; return; }
    empty.style.display = 'none'; grid.style.display = 'grid';
    data.contracts.forEach(c => {
      const card = document.createElement('div');
      card.className = 'my-card';
      card.onclick = () => { location.href = `/contracts/${c.id}`; };
      card.innerHTML = `
        <div class="head">
          <span class="type-icon"><i class="fas ${TYPE_ICON_DASH[c.contract_type] || 'fa-file-contract'}"></i></span>
          <div class="title">${escapeHtmlDash(c.title || c.contract_type)}</div>
          <span class="status-badge status-${c.status}">${STATUS_LABEL_DASH[c.status] || c.status}</span>
        </div>
        <div class="preview">${escapeHtmlDash(c.preview || '')}</div>
        <div class="meta">
          <span>${new Date(c.updated_at).toLocaleDateString('ru-RU', { day: '2-digit', month: 'short', year: 'numeric' })}</span>
          <span class="source-tag">${c.source === 'uploaded' ? '📎 Загружен' : '✨ Сгенерирован'}</span>
        </div>`;
      grid.appendChild(card);
    });
  });
}

document.addEventListener('DOMContentLoaded', () => {
  document.getElementById('dash-filter-type').addEventListener('change', loadDashList);
  document.getElementById('dash-filter-status').addEventListener('change', loadDashList);
  document.querySelectorAll('.tile').forEach(t => {
    t.addEventListener('click', () => {
      const s = t.dataset.filter;
      const sel = document.getElementById('dash-filter-status');
      document.querySelectorAll('.tile').forEach(x => x.classList.remove('active'));
      if (sel.value === s) { sel.value = ''; }
      else { sel.value = s; t.classList.add('active'); }
      loadDashList();
    });
  });
  loadDashList();
});

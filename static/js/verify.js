async function doVerify(file) {
  const result = document.getElementById('v-result');
  result.style.display = 'none';
  toast('Проверяем...', 'info');
  let res;
  try {
    if (file) {
      const fd = new FormData(); fd.append('file', file);
      res = await fetch('/api/verify', { method: 'POST', body: fd });
    } else {
      const h = (document.getElementById('vh').value || '').trim().toLowerCase();
      if (h.length !== 64) { toast('SHA256 должен быть 64 hex-символа', 'error'); return; }
      res = await fetch('/api/verify', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ hash: h }),
      });
    }
  } catch (e) { toast('Ошибка сети', 'error'); return; }

  const d = await res.json();
  if (!d.success) { toast(d.error || 'Ошибка', 'error'); return; }

  const ok = d.anchored;
  result.className = 'v-result ' + (ok ? 'v-ok' : 'v-fail');
  result.style.display = 'block';
  const when = ok && d.timestamp ? new Date(d.timestamp * 1000).toLocaleString('ru-RU') : '—';
  const rows = [
    `<span>Hash документа</span><code>${esc(d.hash)}</code>`,
  ];
  if (d.chain) rows.push(`<span>Сеть</span><code class="plain">${esc(d.chain)}</code>`);
  if (d.contract_address) rows.push(`<span>Смарт-контракт</span><code>${esc(d.contract_address)}</code>`);
  if (ok) {
    rows.push(`<span>Timestamp</span><code class="plain">${esc(when)}</code>`);
    rows.push(`<span>Подписантов</span><code class="plain">${d.signature_count}</code>`);
  }
  if (d.reason) rows.push(`<span>Примечание</span><code class="plain">${esc(d.reason)}</code>`);

  const icon = ok ? '<i class="fas fa-circle-check"></i>' : '<i class="fas fa-circle-xmark"></i>';
  const title = ok ? 'Документ зафиксирован в блокчейне' : 'Hash не найден в блокчейне';
  result.innerHTML = `<h3>${icon} ${title}</h3><div class="v-kv">${rows.join('')}</div>`;
}

function esc(s) { return (s == null ? '' : String(s)).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }

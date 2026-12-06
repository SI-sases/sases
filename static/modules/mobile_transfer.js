// Mobile transfer card logic extracted from app_shell.html
export function initMobileTransfer({ api, token, esc, reload }) {
  const btn = document.getElementById('txBtn');
  if (btn) btn.onclick = async function () {
    const target = (document.getElementById('txTarget').value || '').trim();
    const amt = parseFloat(document.getElementById('txAmount').value || '0');
    const msg = document.getElementById('txMsg');
    if (!target || !(amt > 0)) { msg.textContent = '请输入对方 ID 和数量'; return; }
    try {
      const key = (window.crypto && crypto.randomUUID) ? crypto.randomUUID() : String(Date.now());
      const r = await api('/credits/transfer', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token },
        body: JSON.stringify({ target_sases_id: target, amount: amt, idempotency_key: key })
      });
      if (r.detail || r.error) { msg.textContent = '转账失败: ' + String(r.detail || r.error); return; }
      msg.textContent = r.status === 'pending' ? ('已提交，单号 ' + r.tx_id) : '转账成功';
      if (r.status !== 'pending') setTimeout(reload, 800);
    } catch (e) { msg.textContent = '转账失败: ' + (e.message || e); }
  };

  api('/credits/transfers?limit=10').then(function (d) {
    const box = document.getElementById('txList'); if (!box) return;
    const rows = d.transfers || [];
    box.innerHTML = rows.length ? rows.map(function (x) {
      return '<div style="padding:4px 0">' + esc(x.status) + ' ' + esc(x.amount) + ' → ' +
        esc(x.target_sases || '') + (x.status === 'pending' ?
        ' <button class="txretry" data-id="' + esc(x.tx_id) + '">重试</button>' : '') + '</div>';
    }).join('') : '暂无转账';
    box.querySelectorAll('.txretry').forEach(function (b) {
      b.onclick = async function () {
        b.disabled = true;
        try {
          await api('/credits/transfer/' + encodeURIComponent(b.dataset.id) + '/retry',
            { method: 'POST', headers: { 'Authorization': 'Bearer ' + token } });
          b.textContent = '已提交';
        } catch (e) { b.textContent = '失败'; }
      };
    });
  }).catch(function () {
    const box = document.getElementById('txList'); if (box) box.textContent = '加载失败';
  });
}

// Render pending chat-tool approvals inside the chat window.
const token = () => localStorage.getItem('sases_token') || '';

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[c]));
}

function addCard(msgs, key, title, detail, onAllow, onDeny, promptOnly) {
  if (document.querySelector(`[data-approval="${key}"]`)) return;
  const card = document.createElement('div');
  card.className = 'message assistant';
  card.dataset.approval = key;
  card.innerHTML = '<div style="font-weight:650;margin-bottom:6px;">⚠️ ' + esc(title) + '</div>' +
    '<div style="font-size:13px;color:#555;">' + detail + '</div>' +
    (promptOnly
      ? '<div style="font-size:12px;color:#6b7280;margin-top:8px;">回复“允许”或“拒绝”，也可以直接点下面。</div>' +
        '<div style="margin-top:6px;"><button data-a="allow-once" style="margin-right:6px;">允许一次</button>' +
        '<button data-a="allow-session" style="margin-right:6px;">本会话允许</button>' +
        '<button data-a="deny">拒绝</button></div>'
      : '<div style="margin-top:8px;"><button data-a="allow" style="margin-right:6px;">允许</button><button data-a="deny">拒绝</button></div>');
  msgs.appendChild(card);
  msgs.scrollTop = msgs.scrollHeight;
  if (promptOnly) {
    const once = card.querySelector('[data-a="allow-once"]');
    const session = card.querySelector('[data-a="allow-session"]');
    const deny = card.querySelector('[data-a="deny"]');
    if (once) once.onclick = () => onAllow(card, 'once');
    if (session) session.onclick = () => onAllow(card, 'session');
    if (deny) deny.onclick = () => onDeny(card, 'once');
  } else {
    card.querySelector('[data-a="allow"]').onclick = () => onAllow(card);
    card.querySelector('[data-a="deny"]').onclick = () => onDeny(card);
  }
}

async function decideRun(runId, stepId, decision, card, scope = 'once') {
  try {
    const r = await fetch('/supervisor/runs/' + runId + '/approve', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token() },
      body: JSON.stringify({ step_id: String(stepId), decision, scope })
    });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    card.innerHTML = '<div style="font-weight:600;">' + (decision === 'allow' ? '✅ 已允许' : '⛔ 已拒绝') + '</div>';
    setTimeout(() => card.remove(), 2500);
  } catch (e) {
    card.insertAdjacentHTML('beforeend', '<div style="color:#d93025;font-size:12px;">提交失败</div>');
  }
}

async function loadCoreApprovals(msgs) {
  try {
    const r = await fetch('/supervisor/approvals', { headers: { 'Authorization': 'Bearer ' + token() } });
    if (!r.ok) return;
    const data = await r.json();
    const items = data.items || [];
    const keys = new Set(items.map(x => 'core-' + x.run_id + '-' + x.step_id));
    document.querySelectorAll('[data-approval^="core-"]').forEach((card) => {
      if (!keys.has(card.dataset.approval)) card.remove();
    });
    if (!items.length) window.__sasesApprovalPrompt = null;
    items.forEach((item) => {
      const key = 'core-' + item.run_id + '-' + item.step_id;
      addCard(msgs, key,
        '需要确认：' + (item.tool_id || 'tool'),
        '<div>目标：' + esc(item.target || '（未提供）') + '</div>' +
        '<div>风险：' + esc(item.risk || 'unknown') + '</div>' +
        '<div>原因：' + esc(item.reason || '') + '</div>' +
        '<div>影响：' + esc(item.impact || '') + '</div>' +
        '<div>建议：' + (item.recommendation === 'deny' ? '拒绝' : '允许一次') + '</div>' +
        '<div style="color:#6b7280;margin-top:6px;">run #' + item.run_id + ' · step ' + item.step_id + '</div>',
        (card, scope) => decideRun(item.run_id, item.step_id, 'allow', card, scope),
        (card, scope) => decideRun(item.run_id, item.step_id, 'deny', card, scope),
        true);
      window.__sasesApprovalPrompt = { runId: item.run_id, stepId: String(item.step_id), card: document.querySelector(`[data-approval="${key}"]`) };
    });
  } catch (e) {}
}

async function loadMainAgiApprovals(msgs) {
  if (!window.chatState || window.chatState.agentId !== '__main_agi__') return;
  try {
    const r = await fetch('/agi/approvals', { headers: { 'Authorization': 'Bearer ' + token() } });
    if (!r.ok) return;
    const data = await r.json();
    (data.approvals || []).forEach((item) => {
      addCard(msgs, 'agi-' + item.id, '需要审批：' + (item.tool || 'AGI'),
        esc(item.description || '') + '<br>风险：' + esc(item.risk || 'high'),
        (card) => decideAgi(item.id, 'allow', card),
        (card) => decideAgi(item.id, 'deny', card));
    });
  } catch (e) {}
}

async function decideAgi(id, decision, card) {
  try {
    const r = await fetch('/agi/approvals/decide', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token() },
      body: JSON.stringify({ id, decision })
    });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    card.innerHTML = '<div style="font-weight:600;">' + (decision === 'allow' ? '✅ 已允许' : '⛔ 已拒绝') + '</div>';
    setTimeout(() => card.remove(), 2500);
  } catch (e) {}
}

window.__sasesDecideApproval = async function (decision, reason = '') {
  const p = window.__sasesApprovalPrompt;
  if (!p) return false;
  const r = await fetch('/supervisor/runs/' + p.runId + '/approve', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token() },
    body: JSON.stringify({ step_id: String(p.stepId), decision, scope: 'once', reason })
  });
  if (!r.ok) return false;
  if (p.card) p.card.remove();
  window.__sasesApprovalPrompt = null;
  return true;
};

export async function loadAgiApprovals() {
  const msgs = document.getElementById('chat-messages');
  if (!msgs) return;
  await loadCoreApprovals(msgs);
  await loadMainAgiApprovals(msgs);
}

if (typeof window !== 'undefined') {
  window.loadAgiApprovals = loadAgiApprovals;
  if (!window.__sasesApprovalPoll) {
    window.__sasesApprovalPoll = setInterval(() => {
      if (window.chatState) loadAgiApprovals().catch(() => {});
    }, 10000);
  }
}

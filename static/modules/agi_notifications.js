// static/modules/agi_notifications.js
// Poll main-AGI failure/notification events and surface them in the chat.
const token = () => localStorage.getItem('sases_token') || '';
let lastId = 0;
let timer = null;
let approvalTimer = null;
const seenApprovals = new Set();

async function poll() {
  if (!token() || document.hidden) return;
  const cid = window.chatState && window.chatState.conversationId;
  const q = new URLSearchParams({ after: String(lastId) });
  if (cid) q.set('conversation_id', String(cid));
  try {
    const r = await fetch('/agi/notifications?' + q.toString(), {
      headers: { 'Authorization': 'Bearer ' + token() }
    });
    if (!r.ok) return;
    const data = await r.json();
    const rows = data.notifications || [];
    if (!rows.length) return;
    lastId = Math.max(lastId, ...rows.map((x) => Number(x.id) || 0));
    rows.forEach((row) => {
      window.dispatchEvent(new CustomEvent('sases_agi_notification', { detail: row }));
    });
    await fetch('/agi/notifications/read', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token() },
      body: JSON.stringify({ ids: rows.map((x) => x.id) })
    }).catch(() => {});
  } catch (e) {}
}

function processApprovals(rows, seed = false) {
  (rows || []).forEach((a) => {
    const id = String(a.id);
    if (seenApprovals.has(id)) return;
    seenApprovals.add(id);
    if (seed) return;
    window.dispatchEvent(new CustomEvent('sases_agi_notification', {
      detail: {
        id: 'approval-' + id,
        message: '待审批 #' + id + '：' + (a.description || a.tool || ''),
        source: 'approval'
      }
    }));
  });
}

function connectApprovalSocket() {
  try {
    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    const ws = new WebSocket(proto + '//' + location.host + '/agi/ws/approvals');
    ws.onmessage = (ev) => {
      try {
        const data = JSON.parse(ev.data || '{}');
        if (data.approvals) processApprovals(data.approvals, false);
      } catch (e) {}
    };
    ws.onclose = () => { setTimeout(connectApprovalSocket, 5000); };
  } catch (e) {}
}

async function pollApprovals(seed = false) {
  if (!token() || document.hidden) return;
  try {
    const r = await fetch('/agi/approvals', { headers: { 'Authorization': 'Bearer ' + token() } });
    if (!r.ok) return;
    const data = await r.json();
    processApprovals(data.approvals || [], seed);
  } catch (e) {}
}

export function initAgiNotifications() {
  if (timer) return;
  timer = setInterval(poll, 8000);
  poll();
  approvalTimer = setInterval(() => pollApprovals(false), 8000);
  pollApprovals(true);
  connectApprovalSocket();
}

if (typeof window !== 'undefined') window.initAgiNotifications = initAgiNotifications;

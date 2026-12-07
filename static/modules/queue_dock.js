// Queue dock for accepted/queued chat prompts.
let _cid = null;
let _timer = null;

function _container() {
  return document.getElementById('queue-dock');
}

export async function refreshQueue(cid = _cid) {
  const box = _container();
  if (!box || !cid) return;
  const token = localStorage.getItem('sases_token') || '';
  try {
    const r = await fetch('/messages/' + cid + '/inbox', { headers: { Authorization: 'Bearer ' + token } });
    if (!r.ok) return;
    const data = await r.json();
    const items = data.items || [];
    box.innerHTML = items.length ? ('<div style="margin-bottom:4px;"><button data-clear-queue>清空队列</button></div>' + items.map(x =>
      `<div class="queue-row"><span>${String(x.content || '').slice(0, 80)}</span><b>${x.status}</b><button data-edit-item="${x.id}" data-content="${encodeURIComponent(String(x.content || ''))}" title="编辑" style="margin-left:6px;border:0;background:transparent;color:#1a73e8;cursor:pointer;">✎</button><button data-cancel-item="${x.id}" title="删除" style="margin-left:6px;border:0;background:transparent;color:#d93025;cursor:pointer;">×</button></div>`
    ).join('')) : '';
    box.querySelectorAll('[data-edit-item]').forEach(btn => {
      btn.onclick = async () => {
        const text = prompt('编辑排队消息', decodeURIComponent(btn.getAttribute('data-content') || ''));
        if (!text || !text.trim()) return;
        await fetch('/messages/' + cid + '/inbox/' + btn.getAttribute('data-edit-item'), {
          method: 'PATCH', headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
          body: JSON.stringify({ content: text })
        });
        await refreshQueue(cid);
      };
    });
    box.querySelectorAll('[data-cancel-item]').forEach(btn => {
      btn.onclick = async () => {
        await fetch('/messages/' + cid + '/inbox/' + btn.getAttribute('data-cancel-item') + '/cancel', { method: 'POST', headers: { Authorization: 'Bearer ' + token } });
        await refreshQueue(cid);
      };
    });
    const clear = box.querySelector('[data-clear-queue]');
    if (clear) clear.onclick = async () => {
      await fetch('/messages/' + cid + '/inbox/clear', { method: 'POST', headers: { Authorization: 'Bearer ' + token } });
      await refreshQueue(cid);
    };
    box.style.display = items.length ? 'block' : 'none';
  } catch (e) {}
}

export function setQueueConversation(cid) {
  _cid = cid;
  if (_timer) clearInterval(_timer);
  _timer = null;
  refreshQueue(cid);
  if (cid && localStorage.getItem('sases_chat_protocol') === 'events') {
    _timer = setInterval(() => refreshQueue(cid), 2500);
  }
}

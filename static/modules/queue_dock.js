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
    box.innerHTML = items.length ? items.map(x =>
      `<div class="queue-row"><span>${String(x.content || '').slice(0, 80)}</span><b>${x.status}</b></div>`
    ).join('') : '';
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

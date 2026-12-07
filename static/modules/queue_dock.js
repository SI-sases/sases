// Queue dock for accepted/queued chat prompts.
let _cid = null;
let _timer = null;
let _expanded = false;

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
    if (!items.length) {
      _expanded = false;
      box.innerHTML = '';
      box.style.display = 'none';
      return;
    }

    if (!_expanded) {
      box.innerHTML = `<div class="queue-summary" style="cursor:pointer;color:#6b7280;font-size:12px;">还有 ${items.length} 条消息在排队</div>`;
      const summary = box.querySelector('.queue-summary');
      if (summary && window.chatState && window.chatState.agentId === '__main_agi__') { summary.onclick = () => { _expanded = true; refreshQueue(cid); }; } else if (summary) { summary.style.cursor = 'default'; summary.onclick = null; }
      box.style.display = 'block';
      return;
    }

    if (!window.chatState || window.chatState.agentId !== '__main_agi__') { _expanded = false; return refreshQueue(cid); }
    box.innerHTML = '<div style="margin-bottom:4px;">' +
      '<button data-collapse-queue>收起</button>' +
      '<button data-clear-queue style="margin-left:8px;">清空队列</button>' +
      '</div>' +
      items.map(x => `<div class="queue-row"><span>${String(x.content || '').slice(0, 80)}</span><b>${x.status}</b>` +
        `<button data-edit-item="${x.id}" data-content="${encodeURIComponent(String(x.content || ''))}" title="编辑" style="margin-left:6px;border:0;background:transparent;color:#1a73e8;cursor:pointer;">✎</button>` +
        `<button data-cancel-item="${x.id}" title="删除" style="margin-left:6px;border:0;background:transparent;color:#d93025;cursor:pointer;">×</button></div>`).join('');

    const collapse = box.querySelector('[data-collapse-queue]');
    if (collapse) collapse.onclick = () => { _expanded = false; refreshQueue(cid); };

    box.querySelectorAll('[data-edit-item]').forEach(btn => {
      btn.onclick = async () => {
        const text = prompt('编辑排队消息', decodeURIComponent(btn.getAttribute('data-content') || ''));
        if (!text || !text.trim()) return;
        await fetch('/messages/' + cid + '/inbox/' + btn.getAttribute('data-edit-item'), {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
          body: JSON.stringify({ content: text })
        });
        await refreshQueue(cid);
      };
    });

    box.querySelectorAll('[data-cancel-item]').forEach(btn => {
      btn.onclick = async () => {
        await fetch('/messages/' + cid + '/inbox/' + btn.getAttribute('data-cancel-item') + '/cancel', {
          method: 'POST', headers: { Authorization: 'Bearer ' + token }
        });
        await refreshQueue(cid);
      };
    });

    const clear = box.querySelector('[data-clear-queue]');
    if (clear) clear.onclick = async () => {
      await fetch('/messages/' + cid + '/inbox/clear', {
        method: 'POST', headers: { Authorization: 'Bearer ' + token }
      });
      await refreshQueue(cid);
    };
    box.style.display = 'block';
  } catch (e) {}
}

export function setQueueConversation(cid) {
  _cid = cid;
  _expanded = false;
  if (_timer) clearInterval(_timer);
  _timer = null;
  refreshQueue(cid);
  if (cid && localStorage.getItem('sases_chat_protocol') === 'events') {
    _timer = setInterval(() => refreshQueue(cid), 2500);
  }
}

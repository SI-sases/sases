// Conversation list rendering extracted from app_shell.html
export function renderConversations(list, items, { esc, onOpen }) {
  list.innerHTML = items.map(c => {
    const name = esc(c.title || c.friend_name || '会话');
    const last = esc((c.last_message || '').slice(0, 60));
    const unread = Number(c.unread_count || 0);
    return '<div class="item" data-id="' + (c.id || '') + '"><div class="avatar">' +
      name.slice(0, 1).toUpperCase() + '</div><div class="meta"><div class="name">' + name +
      '</div><div class="last">' + last + '</div></div>' +
      (unread > 0 ? '<span style="background:#ef4444;color:#fff;border-radius:10px;padding:1px 7px;font-size:11px">' + unread + '</span>' : '') +
      '</div>';
  }).join('');
  list.querySelectorAll('.item').forEach(el => {
    el.onclick = () => onOpen(el.dataset.id, el.querySelector('.name').textContent);
  });
  const si = document.getElementById('searchConv');
  if (si && !si._b) {
    si._b = 1;
    si.oninput = function () {
      const q = String(si.value || '').toLowerCase();
      list.querySelectorAll('.item').forEach(function (el) {
        el.style.display = String(el.innerText || '').toLowerCase().indexOf(q) >= 0 ? '' : 'none';
      });
    };
  }
}

(function () {
  'use strict';
  var KEY = 'sases_conversation_colors';

  function readMap() {
    try { return JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { return {}; }
  }
  function saveMap(map) {
    try { localStorage.setItem(KEY, JSON.stringify(map)); } catch (e) {}
  }
  function keyFor(row) {
    if (row.dataset.type === 'group') return 'group:' + row.dataset.groupId;
    return 'single:' + row.dataset.conversationId;
  }
  function apply(row, color) {
    row.style.borderLeft = color ? '4px solid ' + color : '';
    var av = row.querySelector('.session-avatar');
    if (av) {
      av.style.background = color ? color + '22' : '';
      av.style.border = color ? '1px solid ' + color + '55' : '';
    }
    var btn = row.querySelector('.session-color-btn');
    if (btn) {
      var dot = btn.querySelector('span');
      if (dot) dot.style.background = color || '#c7c7cc';
    }
  }
  function palette(btn, row) {
    var old = document.getElementById('__color_palette__');
    if (old) old.remove();
    var box = document.createElement('div');
    box.id = '__color_palette__';
    box.style.cssText = 'position:fixed;z-index:99999;background:#fff;border:1px solid #ddd;border-radius:10px;padding:8px;display:flex;gap:8px;box-shadow:0 6px 24px rgba(0,0,0,.18)';
    var colors = ['#ff3b30', '#ff9500', '#ffcc00', '#34c759', '#007aff', '#af52de', '#8e8e93', ''];
    colors.forEach(function (c) {
      var b = document.createElement('button');
      b.type = 'button';
      b.title = c || '清除';
      b.style.cssText = 'width:24px;height:24px;border-radius:50%;border:1px solid rgba(0,0,0,.12);cursor:pointer;background:' + (c || '#fff');
      b.onclick = function (e) {
        e.stopPropagation();
        var map = readMap();
        var k = keyFor(row);
        if (c) map[k] = c; else delete map[k];
        saveMap(map);
        apply(row, c);
        box.remove();
      };
      box.appendChild(b);
    });
    document.body.appendChild(box);
    var r = btn.getBoundingClientRect();
    box.style.left = Math.max(8, r.right - 200) + 'px';
    box.style.top = (r.bottom + 6) + 'px';
    setTimeout(function () {
      document.addEventListener('click', function close(ev) {
        if (!box.contains(ev.target)) { box.remove(); document.removeEventListener('click', close); }
      });
    }, 0);
  }

  async function refreshNames() {
    var token = localStorage.getItem('sases_token') || '';
    if (!token) return;
    try {
      var res = await fetch('/messages/conversations', { headers: { Authorization: 'Bearer ' + token } });
      if (!res.ok) return;
      var data = await res.json();
      var map = {};
      (data.conversations || []).forEach(function (c) {
        var n = c.agent_name || c.model_name || '';
        if (n) map[String(c.id)] = n;
      });
      document.querySelectorAll('.session-item[data-type="single"]').forEach(function (row) {
        var nameEl = row.querySelector('.session-name');
        var id = row.dataset.conversationId;
        if (!nameEl || !map[id]) return;
        var txt = (nameEl.textContent || '').trim();
        if (!txt || txt === '对话' || txt === '新对话') nameEl.textContent = map[id];
      });
    } catch (e) {}
  }

  function decorate() {
    document.querySelectorAll('.session-item').forEach(function (row) {
      if (row.querySelector('.session-color-btn')) return;
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'session-color-btn';
      btn.title = '颜色';
      btn.style.cssText = 'background:none;border:none;cursor:pointer;padding:4px;';
      btn.innerHTML = '<span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:#c7c7cc;"></span>';
      btn.onclick = function (e) { e.stopPropagation(); palette(btn, row); };
      var more = row.querySelector('.session-more-btn');
      if (more && more.parentNode) more.parentNode.insertBefore(btn, more);
      else row.appendChild(btn);
      var map = readMap();
      apply(row, map[keyFor(row)] || '');
    });
  }

  var pending = false;
  function schedule() {
    if (pending) return;
    pending = true;
    requestAnimationFrame(function () { pending = false; decorate(); });
  }
  new MutationObserver(schedule).observe(document.body, { childList: true, subtree: true });
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', schedule);
  else schedule();
  setInterval(decorate, 1000);
  setInterval(refreshNames, 3000);
  refreshNames();
})();

  // Desktop contacts: device rows must stay in the app, not jump to mobile transfer.html.
  document.addEventListener('click', function (e) {
    var row = e.target && e.target.closest ? e.target.closest('.device-row') : null;
    if (!row) return;
    e.preventDefault();
    e.stopPropagation();
    if (typeof window.openMyDevices === 'function') window.openMyDevices();
  }, true);

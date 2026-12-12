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


  function openRemotePanel() {
    var old = document.getElementById('__remote_panel__');
    if (old) { old.remove(); return; }
    var wrap = document.createElement('div');
    wrap.id = '__remote_panel__';
    wrap.style.cssText = 'position:fixed;inset:0;z-index:100000;background:rgba(0,0,0,.35);display:flex;align-items:center;justify-content:center';
    var panel = document.createElement('div');
    panel.style.cssText = 'width:min(760px,94vw);height:min(720px,88vh);background:#fff;border-radius:14px;overflow:hidden;box-shadow:0 24px 80px rgba(0,0,0,.35);position:relative';
    var close = document.createElement('button');
    close.textContent = '关闭';
    close.style.cssText = 'position:absolute;right:10px;top:8px;z-index:2;border:0;background:#f2f3f5;border-radius:8px;padding:6px 10px;cursor:pointer';
    close.onclick = function(){ wrap.remove(); };
    var frame = document.createElement('iframe');
    frame.src = '/static/link.html?embed=1&v=20261212capsule';
    frame.style.cssText = 'width:100%;height:100%;border:0';
    panel.appendChild(frame); panel.appendChild(close); wrap.appendChild(panel);
    wrap.onclick = function(e){ if (e.target === wrap) wrap.remove(); };
    document.body.appendChild(wrap);
  }
  function addRemotePill() {
    if (document.getElementById('remote-help-pill')) return;
    var anchor = document.getElementById('personality-pill');
    if (!anchor || !anchor.parentNode) return;
    var pill = document.createElement('span');
    pill.id = 'remote-help-pill';
    pill.className = 'param-pill';
    pill.textContent = '🔗 远程协助';
    pill.title = '设备与远程';
    pill.style.cssText = 'cursor:pointer;margin-left:6px';
    pill.onclick = openRemotePanel;
    anchor.parentNode.insertBefore(pill, anchor.nextSibling);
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
  setInterval(addRemotePill, 1500);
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

  // Keep the device list on the agent page, but route device actions to 设备与远程.
  window.openMyDevices = async function () {
    var token = localStorage.getItem('sases_token') || sessionStorage.getItem('sases_token');
    if (!token) return;
    try {
      await fetch('/devices/register', {method:'POST', headers:{'Content-Type':'application/json','Authorization':'Bearer '+token}, body:JSON.stringify({device_id:'desktop',name:'电脑',device_type:'desktop'})});
      var r = await fetch('/devices', {headers:{Authorization:'Bearer '+token}});
      var d = await r.json(); var items = d.devices || [];
      var rows = items.length ? items.map(function (x) {
        return '<div class="me-menu-item device-row" data-device-id="'+String(x.device_id||'')+'" style="cursor:pointer"><span class="menu-icon">'+(x.device_type==='mobile'?'📱':'💻')+'</span><span class="menu-label">'+String(x.name||x.device_id)+'<div style="font-size:12px;color:#999">'+String(x.device_type||'')+' · '+(x.online?'在线':'离线')+' · '+String(x.device_id||'')+'</div></span><span class="menu-arrow">›</span></div>';
      }).join('') : '<div style="text-align:center;color:#999;padding:20px">暂无设备</div>';
      var html = '<div class="me-menu"><div class="me-menu-item" id="open-devices-remote" style="cursor:pointer"><span class="menu-icon">🔗</span><span class="menu-label">设备与远程<div style="font-size:12px;color:#999">配对、允许远程协助、验证码</div></span><span class="menu-arrow">›</span></div>'+rows+'</div>';
      if (typeof window.openSubpage !== 'function') return;
      window.openSubpage('我的设备', html);
      setTimeout(function () {
        function openRemote(id) {
          var src = '/static/link.html?embed=1' + (id ? '&device=' + encodeURIComponent(id) : '');
          window.openSubpage('设备与远程', '<iframe src="'+src+'" style="width:100%;height:calc(100vh - 120px);border:0;border-radius:12px;background:#fff"></iframe>');
        }
        var entry = document.getElementById('open-devices-remote');
        if (entry) entry.onclick = function () { openRemote(''); };
        document.querySelectorAll('.device-row').forEach(function (row) { row.onclick = function () { openRemote(row.dataset.deviceId || ''); }; });
      }, 120);
    } catch (e) {}
  };

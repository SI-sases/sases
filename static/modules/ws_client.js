// static/modules/ws_client.js
// 用户级 WebSocket：接收单聊消息推送

let _ws = null;
let _reconnectTimer = null;

export function connectUserWs() {
  if (_ws && _ws.readyState <= 1) return;
  fetch('/auth/me', {
    headers: { 'Authorization': 'Bearer ' + (localStorage.getItem('sases_token') || '') }
  }).then(r => {
    if (r.status === 401 || r.status === 404) {
      localStorage.removeItem('sases_token');
      localStorage.removeItem('sases_username');
      localStorage.removeItem('sases_user_id');
      localStorage.removeItem('sases_sas_id');
      window.location.reload();
      return null;
    }
    return r.ok ? r.json() : null;
  }).then(me => {
    const uid = me && me.user_id;
    if (!uid) return;
    _openWs(uid);
  }).catch(() => {});
}

function _openWs(uid) {
  try {
    const proto = location.protocol === 'https:' ? 'wss://' : 'ws://';
    const url = proto + location.host + '/ws/user/' + uid;
    _ws = new WebSocket(url);
    
    // 【关键修复】：暴露给全局，方便在 Console 调试
    window._ws = _ws; 

    _ws.onopen = () => {
      console.log('[user-ws] connected for user', uid);
      if (_ws._hb) clearInterval(_ws._hb);
      _ws._hb = setInterval(() => {
        if (_ws && _ws.readyState === 1) _ws.send('ping');
      }, 25000);
    };
    _ws.onmessage = (e) => {
      try {
        const d = JSON.parse(e.data);
        // 兼容不同的推送类型名称
        if (d && d.type === 'friend_request') {
          window.dispatchEvent(new CustomEvent('sases_friend_request', { detail: d }));
        }
        if (d && (d.type === 'new_message' || d.type === 'sases_new_message')) {
          window.dispatchEvent(new CustomEvent('sases_new_message', { detail: d }));
        }
        if (d && d.type === 'sases_task_trace') {
          window.dispatchEvent(new CustomEvent('sases_task_trace', { detail: d }));
        }
        if (d && d.type === 'sases_run_update') {
          window.dispatchEvent(new CustomEvent('sases_run_update', { detail: d }));
        }
        if (d && d.type === 'approval_request') {
          window.dispatchEvent(new CustomEvent('sases_approval_request', { detail: d }));
        }
        if (d && d.type === 'sases_schedule_created') {
          window.dispatchEvent(new CustomEvent('sases_schedule_created', { detail: d }));
        }
        if (d && d.type === 'sases_a2a_progress') {
          window.dispatchEvent(new CustomEvent('sases_a2a_progress', { detail: d }));
        }
        if (d && d.type === 'sases_ask_user') {
          window.dispatchEvent(new CustomEvent('sases_ask_user', { detail: d }));
        }
      } catch (err) {}
    };
    _ws.onclose = () => {
      console.log('[user-ws] closed, will reconnect in 3s');
      if (_ws && _ws._hb) clearInterval(_ws._hb);
      _ws = null;
      if (_reconnectTimer) clearTimeout(_reconnectTimer);
      _reconnectTimer = setTimeout(() => _openWs(uid), 3000);
    };
    _ws.onerror = () => {};
  } catch (e) {
    console.warn('[user-ws] open failed:', e);
  }
}
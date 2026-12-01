// static/modules/schedule_panel.js
// 定时任务面板：#5 的可视化版本（每天 / 每周 / 每 N 小时），创建时保存胶囊快照
import { openSubpage, registerSubpageRoute } from './subpage.js';
import { t } from './i18n.js';
import { api } from './api.js';

let _root = null;

function _token() { return localStorage.getItem('sases_token') || ''; }

async function _json(path, opts) {
  const r = await fetch(path, opts);
  let data = null;
  try { data = await r.json(); } catch (e) {}
  if (!r.ok) throw new Error((data && (data.detail || data.message)) || ('HTTP ' + r.status));
  return data;
}

function _css() {
  if (document.getElementById('sched-style')) return;
  const s = document.createElement('style');
  s.id = 'sched-style';
  s.textContent = `
#sched-root{padding:12px;font-family:system-ui,-apple-system,sans-serif;font-size:13px;color:#222}
.sched-card{background:#fff;border:1px solid #eee;border-radius:10px;padding:12px;margin-bottom:12px}
.sched-card h3{margin:0 0 8px;font-size:14px}
.sched-row{display:flex;gap:8px;align-items:center;margin:6px 0;flex-wrap:wrap}
.sched-input{flex:1;min-width:120px;border:1px solid #ddd;border-radius:6px;padding:6px 8px;font-size:12px}
.sched-btn{border:1px solid #ddd;background:#fff;border-radius:6px;padding:5px 10px;cursor:pointer;font-size:12px}
.sched-btn.primary{background:#007aff;border-color:#007aff;color:#fff}
.sched-item{display:flex;gap:8px;align-items:center;padding:8px 4px;border-bottom:1px solid #f4f4f4}
.sched-item:last-child{border-bottom:none}
.sched-main{flex:1;min-width:0}
.sched-name{font-weight:600}
.sched-sub{color:#999;font-size:11px;margin-top:2px}
.sched-badge{font-size:10px;padding:1px 6px;border-radius:8px;background:#eef4ff;color:#1a73e8;margin-left:6px}
.sched-badge.off{background:#f2f2f2;color:#888}
.sched-empty{color:#999;text-align:center;padding:16px}
.sched-err{color:#d93025;font-size:12px;margin-top:6px}
`;
  document.head.appendChild(s);
}

function _currentCid() {
  return (window.chatState && window.chatState.conversationId) || null;
}

function _snapshot() {
  return {
    apis: (window.currentSessionAPIs || []).slice(),
    tools: (window.currentSessionTools || []).slice(),
    skills: (window.currentSessionSkills || []).slice(),
  };
}

function _cron(freq, time, weekday, interval) {
  const parts = (time || '05:00').split(':');
  const h = Math.max(0, Math.min(23, parseInt(parts[0], 10) || 0));
  const m = Math.max(0, Math.min(59, parseInt(parts[1], 10) || 0));
  if (freq === 'once') return 'once';
  if (freq === 'weekly') return m + ' ' + h + ' * * ' + String(weekday);
  if (freq === 'interval') return m + ' */' + String(Math.max(1, interval || 6)) + ' * * *';
  return m + ' ' + h + ' * * *';
}

function _listHtml(tasks) {
  if (!tasks.length) return `<div class="sched-empty">${t('sch_empty')}</div>`;
  let html = '';
  tasks.forEach(t => {
    const on = t.enabled ? '' : 'off';
    html += `<div class="sched-item" data-id="${t.id}">
      <div class="sched-main">
        <div class="sched-name">${_esc(t.name || t.task_template)}<span class="sched-badge ${on}">${t.enabled ? t('sch_running') : t('sch_paused')}</span>${t.last_run_status === 'running' ? '<span class="sched-badge">running</span>' : (t.queued ? '<span class="sched-badge">queued #' + (t.queue_position || '') + '</span>' : '')}</div>
        <div class="sched-sub">${_esc(t.task_template)} · ${_esc(t.cron_expr)} · ${t('sch_next')} ${_esc((t.next_run_at || '').replace('T', ' ').slice(0, 16))}${t.last_run_status ? ' · ' + _esc(t.last_run_status) : ''}</div>
      </div>
      <button class="sched-btn" data-act="edit">${t('sch_edit') || 'Edit'}</button>
      <button class="sched-btn" data-act="run">${t('sch_run_now') || 'Run now'}</button>
      <button class="sched-btn" data-act="runs">${t('sch_history') || 'History'}</button>
      <button class="sched-btn" data-act="toggle">${t.enabled ? t('sch_pause') : t('sch_enable')}</button>
      <button class="sched-btn" data-act="delete" style="color:#d93025">${t('sch_delete')}</button>
    </div>`;
  });
  return html;
}

function _esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

async function _refresh() {
  try {
    const data = await _json('/scheduled/list', { headers: { Authorization: 'Bearer ' + _token() } });
    const box = document.getElementById('sched-list');
    if (box) {
      box.innerHTML = _listHtml(data.tasks || []);
      box.querySelectorAll('.sched-item').forEach(el => {
        const id = el.dataset.id;
        const del = el.querySelector('[data-act="delete"]');
        const tog = el.querySelector('[data-act="toggle"]');
        const editBtn = el.querySelector('[data-act="edit"]');
        const runBtn = el.querySelector('[data-act="run"]');
        const runsBtn = el.querySelector('[data-act="runs"]');
        if (del) del.onclick = async () => {
          if (!confirm(t('sch_delete_confirm'))) return;
          await _json('/scheduled/' + id, { method: 'DELETE', headers: { Authorization: 'Bearer ' + _token() } });
          _refresh();
        };
        if (editBtn) editBtn.onclick = () => _openTaskEdit(t);
        if (runBtn) runBtn.onclick = async () => {
          if (!confirm(t('sch_run_confirm') || 'Run this task now?')) return;
          try { await _json('/scheduled/' + id + '/run-now', { method: 'POST', headers: { Authorization: 'Bearer ' + _token() } }); _refresh(); }
          catch (e) { alert(e.message); }
        };
        if (runsBtn) runsBtn.onclick = () => _openTaskRuns(id);
        if (tog) tog.onclick = async () => {
          const paused = el.querySelector('.sched-badge').classList.contains('off');
          await _json('/scheduled/' + id + '/toggle', {
            method: 'PATCH',
            headers: { Authorization: 'Bearer ' + _token(), 'Content-Type': 'application/json' },
            body: JSON.stringify({ enabled: paused }),
          });
          _refresh();
        };
      });
    }
  } catch (e) {
    const box = document.getElementById('sched-list');
    if (box) box.innerHTML = '<div class="sched-err">' + t('sch_load_failed') + '：' + _esc(e.message) + '</div>';
  }
}


async function _openTaskEdit(task) {
  const id = task.id;
  const _cp = String(task.cron_expr || '').trim().split(/\s+/);
  const _time = _cp.length >= 2 && /^\d+$/.test(_cp[0]) && /^\d+$/.test(_cp[1])
    ? String(_cp[1]).padStart(2, '0') + ':' + String(_cp[0]).padStart(2, '0') : '05:00';
  const _freq = _cp.length >= 5 && _cp[4] !== '*' ? 'weekly' : 'daily';
  const html = `
    <div class="me-menu">
      <div class="me-menu-item"><span class="menu-label">${t('name') || 'Name'}</span><input class="inline-input" id="edit-task-name" value="${_esc(task.name || '')}"></div>
      <div class="me-menu-item"><span class="menu-label">${t('sch_template_ph') || 'Task'}</span><input class="inline-input" id="edit-task-template" value="${_esc(task.task_template || '')}"></div>
      <div class="me-menu-item"><span class="menu-label">${t('sch_freq') || '频率'}</span><select class="inline-input" id="edit-task-freq"><option value="daily">${t('sch_daily')}</option><option value="weekly">${t('sch_weekly')}</option></select></div>
      <div class="me-menu-item"><span class="menu-label">${t('sch_time') || '时间'}</span><input class="inline-input" id="edit-task-time" type="time" value="${_time}"></div>
      <div class="me-menu-item"><span class="menu-label">${t('sch_target') || '目标'}</span><select class="inline-input" id="edit-task-target"><option value="conversation">${t('sch_target_conversation') || '会话'}</option><option value="sases_web">${t('sch_target_web') || 'SASES 网页'}</option></select></div>
    </div>
    <button class="save-btn" id="edit-task-save">${t('save') || 'Save'}</button>`;
  window.openSubpage(t('sch_edit') || 'Edit task', html, { route: 'schedule-edit', routeArgs: { id } });
  setTimeout(() => {
    document.getElementById('edit-task-freq').value = _freq;
    document.getElementById('edit-task-target').value = task.target_type || 'conversation';
    document.getElementById('edit-task-save').onclick = async () => {
      const name = document.getElementById('edit-task-name').value.trim();
      const task_template = document.getElementById('edit-task-template').value.trim();
      const freq = document.getElementById('edit-task-freq').value;
      const time = document.getElementById('edit-task-time').value || '05:00';
      const target = document.getElementById('edit-task-target').value;
      const body = { name, task_template };
      if (freq !== 'once') body.cron_expr = _cron(freq, time, _cp[4] || 1, 6);
      if (target !== (task.target_type || 'conversation')) {
        body.target_type = target;
        body.target_config = target === 'sases_web'
          ? Object.assign({}, task.target_config || {}, { conversation_id: 0 }) : {};
      }
      try { await _json('/scheduled/' + id, { method: 'PATCH', headers: { Authorization: 'Bearer ' + _token(), 'Content-Type': 'application/json' }, body: JSON.stringify(body) }); window.closeSubpage(); _refresh(); }
      catch (e) { alert(e.message); }
    };
  }, 50);
}

async function _openTaskRuns(id) {
  try {
    const d = await _json('/scheduled/' + id + '/runs', { headers: { Authorization: 'Bearer ' + _token() } });
    const rows = (d.runs || []);
    let html = '<div class="me-menu">';
    if (!rows.length) html += `<div class="subpage-placeholder">${t('sch_no_runs') || 'No runs'}</div>`;
    rows.forEach(r => {
      let shot = '';
      try { shot = (JSON.parse(r.result_json || '{}').target_result || {}).screenshot || ''; } catch (e) {}
      html += `<div class="me-menu-item" style="display:block;">
        <div class="menu-label">${r.created_at || ''} · ${r.status || ''}</div>
        <div class="menu-desc" style="color:#999;">${r.error || ''}</div>
        ${shot ? `<a href="/scheduled/runs/${r.id}/artifact" target="_blank"><img src="/scheduled/runs/${r.id}/artifact" style="max-width:100%;max-height:180px;border-radius:6px;margin-top:6px;"></a>` : ''}
      </div>`;
    });
    html += '</div>';
    window.openSubpage(t('sch_history') || 'History', html, { route: 'schedule-history', routeArgs: { id } });
  } catch (e) { alert(e.message); }
}

async function _openTaskById(id) {
  const d = await _json('/scheduled/list', { headers: { Authorization: 'Bearer ' + _token() } });
  const task = (d.tasks || []).find(x => x.id === id);
  if (!task) throw new Error('task not found');
  return task;
}

export async function openSchedule() {
  _css();
  openSubpage(t('sch_title'), `
    <div id="sched-root">
      <div class="sched-card">
        <h3>${t('sch_new_task')}</h3>
        <div class="sched-row"><input class="sched-input" id="sched-template" placeholder="${t('sch_template_ph')}"></div>
        <div class="sched-row">
          <select class="sched-input" id="sched-freq" style="flex:0 0 110px">
            <option value="daily">${t('sch_daily')}</option>
            <option value="weekly">${t('sch_weekly')}</option>
            <option value="interval">${t('sch_interval')}</option>
            <option value="once">${t('sch_once') || 'Once'}</option>
          </select>
          <input class="sched-input" id="sched-time" type="time" value="05:00" style="flex:0 0 110px">
          <select class="sched-input" id="sched-weekday" style="flex:0 0 100px;display:none">
            <option value="0">${t('sch_mon')}</option><option value="1">${t('sch_tue')}</option><option value="2">${t('sch_wed')}</option>
            <option value="3">${t('sch_thu')}</option><option value="4">${t('sch_fri')}</option><option value="5">${t('sch_sat')}</option><option value="6">${t('sch_sun')}</option>
          </select>
          <input class="sched-input" id="sched-interval" type="number" min="1" max="23" value="6" style="flex:0 0 80px;display:none">
        </div>
        <div class="sched-row">
          <select class="sched-input" id="sched-target" style="flex:0 0 190px">
            <option value="sases_web">当前 SASES 网页</option>
            <option value="conversation">当前 SASES 会话</option>
            <option value="agent_goal">Agent 目标（复用 Agent 循环）</option>
            <option value="http">HTTP Webhook</option>
            <option value="browser_page">浏览器页面</option>
          </select>
        </div>
        <div id="sched-web-fields" style="display:none">
          <div class="sched-row"><select class="sched-input" id="sched-web-cid"><option value="">新建会话</option></select></div>
          <div class="sched-row"><select class="sched-input" id="sched-web-agent"><option value="">当前智能体</option></select></div>
        </div>
        <div id="sched-http-fields" style="display:none">
          <div class="sched-row"><input class="sched-input" id="sched-http-url" placeholder="https://example.com/webhook"></div>
        </div>
        <div id="sched-browser-fields" style="display:none">
          <div class="sched-row"><input class="sched-input" id="sched-browser-url" placeholder="https://example.com/page"></div>
          <div class="sched-row"><input class="sched-input" id="sched-browser-selector" placeholder="输入框 selector"></div>
          <div class="sched-row"><input class="sched-input" id="sched-browser-send" placeholder="发送按钮 selector"></div>
        </div>
        <div id="sched-desktop-fields" style="display:none">
          <div class="sched-row"><input class="sched-input" id="sched-window" list="sched-windows" placeholder="窗口标题，例如 DeepSeek Harness">
          <datalist id="sched-windows"></datalist></div>
        </div>
        <div class="sched-row">
          <button class="sched-btn primary" id="sched-create">${t('sch_create')}</button>
          <span class="sched-err" id="sched-err"></span>
        </div>
        <div class="sched-sub" id="sched-snap"></div>
      </div>
      <div class="sched-card"><h3>${t('sch_my_tasks')}</h3><div id="sched-list"><div class="sched-empty">${t('sch_loading')}</div></div></div>
    </div>`);
  _root = document.getElementById('sched-root');

  const snap = _snapshot();
  const snapEl = document.getElementById('sched-snap');
  if (snapEl) snapEl.textContent = t('sch_snapshot') + '：' + t('sch_tools') + ' ' + snap.tools.length + ' / ' + t('sch_apis') + ' ' + snap.apis.length + ' / ' + t('sch_skills') + ' ' + snap.skills.length;

  fetch('/scheduled/windows', { headers: { Authorization: 'Bearer ' + _token() } })
    .then(r => r.json()).then(d => {
      const dl = document.getElementById('sched-windows');
      (d.windows || []).forEach(w => { const o = document.createElement('option'); o.value = w.title; dl.appendChild(o); });
    }).catch(() => {});
  api.listConversations().then(d => {
    const sel = document.getElementById('sched-web-cid');
    (d.conversations || []).slice(0, 30).forEach(c => {
      const o = document.createElement('option');
      o.value = c.id;
      o.textContent = (c.title || c.name || ('#' + c.id));
      sel.appendChild(o);
    });
  }).catch(() => {});
  api.listMyAgents().then(d => {
    const sel = document.getElementById('sched-web-agent');
    (d.agents || []).forEach(a => {
      const o = document.createElement('option');
      o.value = a.agent_id || a.id;
      o.textContent = (a.name || a.agent_id || a.id);
      sel.appendChild(o);
    });
  }).catch(() => {});
  const targetEl = document.getElementById('sched-target');
  const desktopFields = document.getElementById('sched-desktop-fields');
  const webFields = document.getElementById('sched-web-fields');
  const httpFields = document.getElementById('sched-http-fields');
  const browserFields = document.getElementById('sched-browser-fields');
  targetEl.onchange = () => {
    desktopFields.style.display = ['desktop_window', 'desktop_agent', 'agent_goal'].includes(targetEl.value) ? 'block' : 'none';
    webFields.style.display = targetEl.value === 'sases_web' ? 'block' : 'none';
    httpFields.style.display = targetEl.value === 'http' ? 'block' : 'none';
    browserFields.style.display = targetEl.value === 'browser_page' ? 'block' : 'none';
  };
  const freq = document.getElementById('sched-freq');
  const weekday = document.getElementById('sched-weekday');
  const interval = document.getElementById('sched-interval');
  const timeEl = document.getElementById('sched-time');
  freq.onchange = () => {
    weekday.style.display = freq.value === 'weekly' ? 'block' : 'none';
    interval.style.display = freq.value === 'interval' ? 'block' : 'none';
    timeEl.style.display = freq.value === 'interval' ? 'none' : 'block';
  };

  const btn = document.getElementById('sched-create');
  btn.onclick = async () => {
    const err = document.getElementById('sched-err');
    const template = document.getElementById('sched-template').value.trim();
    const cid = _currentCid();
    const sid = (window.chatState && (window.chatState.senderAgentId || window.chatState.agentId)) || '';
    if (!template) { err.textContent = t('sch_task_required'); return; }
    const targetType = targetEl.value;
    const targetConfig = {};
    let targetConfirmed = false;
    if (targetType === 'sases_web') {
      const webCid = parseInt(document.getElementById('sched-web-cid').value, 10) || 0;
      const webAgent = (document.getElementById('sched-web-agent').value || '').trim() || sid || '';
      if (!webAgent) { err.textContent = t('sch_select_agent_required'); return; }
      targetConfig.conversation_id = webCid || 0;
      targetConfig.agent_id = webAgent;
    } else if (targetType === 'agent_goal') {
      targetConfig.window = (document.getElementById('sched-window').value || '').trim();
      if (!targetConfig.window) { err.textContent = '请填写窗口标题'; return; }
      if (!confirm('允许 SASES 用 Agent 工具操作这个桌面窗口吗？')) return;
      targetConfirmed = true;
    } else if (targetType === 'http') {
      targetConfig.url = (document.getElementById('sched-http-url').value || '').trim();
      if (!targetConfig.url) { err.textContent = '请填写 Webhook URL'; return; }
    } else if (targetType === 'browser_page') {
      targetConfig.url = (document.getElementById('sched-browser-url').value || '').trim();
      targetConfig.selector = (document.getElementById('sched-browser-selector').value || '').trim();
      targetConfig.send_selector = (document.getElementById('sched-browser-send').value || '').trim();
      if (!targetConfig.url) { err.textContent = '请填写页面 URL'; return; }
    } else {
      if (!cid) { err.textContent = t('sch_open_chat_required'); return; }
      if (!sid) { err.textContent = t('sch_select_agent_required'); return; }
    }
    const cron = _cron(freq.value, timeEl.value, weekday.value, parseInt(interval.value, 10));
    let oneTimeAt = null;
    if (freq.value === 'once') {
      const parts = (timeEl.value || '05:00').split(':');
      const dt = new Date();
      dt.setHours(parseInt(parts[0], 10) || 0, parseInt(parts[1], 10) || 0, 0, 0);
      if (dt.getTime() <= Date.now()) { err.textContent = t('sch_once_passed') || 'This time has passed today'; return; }
      // local wall-clock, not UTC: backend stores/compares local ISO
      const _p = n => String(n).padStart(2, '0');
      oneTimeAt = dt.getFullYear() + '-' + _p(dt.getMonth() + 1) + '-' + _p(dt.getDate()) + 'T' + _p(dt.getHours()) + ':' + _p(dt.getMinutes());
    }
    try {
      await _json('/scheduled/create', {
        method: 'POST',
        headers: { Authorization: 'Bearer ' + _token(), 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: template.slice(0, 12),
          cron_expr: cron,
          task_template: template,
          conversation_id: cid || 0,
          supervisor_id: sid || '',
          target_type: targetType,
          target_config: targetConfig,
          target_confirmed: targetConfirmed,
          timezone: 'Asia/Shanghai',
          capsule_snapshot: _snapshot(),
          one_time_at: oneTimeAt,
        }),
      });
      err.textContent = t('sch_created');
      document.getElementById('sched-template').value = '';
      _refresh();
    } catch (e) {
      err.textContent = e.message;
    }
  };

  _refresh();
}

window.SASES = window.SASES || {};
window.SASES.schedule = { open: openSchedule };
window.openSchedule = openSchedule;

if (typeof window !== 'undefined') registerSubpageRoute('schedule', openSchedule, { title: t('sch_title') });

registerSubpageRoute('schedule-edit', async (args) => _openTaskEdit(await _openTaskById((args || {}).id)), { title: 'schedule-edit' });
registerSubpageRoute('schedule-history', (args) => _openTaskRuns((args || {}).id), { title: 'schedule-history' });

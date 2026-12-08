// static/modules/child_window.js
// One drawer for subagents, background tasks and approvals.
import { resolveAvatarUrl } from './avatar.js';
import { t } from './i18n.js';
import { chatSessionStore } from './chat_session_store.js';
import { showPromptSheet, showConfirmSheet } from './ui_sheet.js';
const $ = (id) => document.getElementById(id);
const token = () => localStorage.getItem('sases_token') || '';

let _storeBound = false;
let _storeCid = null;

const state = {
  open: false,
  tab: 'agents',
  agents: [],
  overview: [],
  backlog: [],
  tasks: [],
  approvals: [],
  localWorker: null,
  timer: null,
  selected: null,
  messages: {},
  runtimeChildren: [],
};

function applyChildI18n() {
  const title = document.querySelector('.child-window-title');
  if (title) title.textContent = t('child_window_title');
  const labels = { agents: 'child_agents', backlog: 'child_backlog', overview: 'child_overview', tasks: 'child_tasks', approvals: 'child_approvals' };
  document.querySelectorAll('.child-tab').forEach((btn) => {
    const key = labels[btn.dataset.childTab];
    if (!key) return;
    const node = [...btn.childNodes].find((n) => n.nodeType === 3);
    if (node) node.nodeValue = t(key) + ' ';
  });
}

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[c]));
}

async function getJSON(path) {
  const r = await fetch(path, { headers: { 'Authorization': 'Bearer ' + token() } });
  if (!r.ok) throw new Error('HTTP ' + r.status);
  return r.json();
}

async function postJSON(path, body) {
  const r = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token() },
    body: JSON.stringify(body || {})
  });
  if (!r.ok) throw new Error('HTTP ' + r.status);
  return r.json();
}

function statusText(s) {
  return ({ active: '运行中', running: '运行中', done: '已完成', failed: '失败',
    cancelled: '已取消', queued: '排队中', needs_approval: '待审批', quota_blocked: '配额等待' })[s] || s || '未知';
}

function activeCount() {
  const live = (x) => x.status === 'active' || x.status === 'queued';
  return state.agents.filter(live).length + state.tasks.filter(live).length;
}

function badgeCount() {
  return activeCount() + state.approvals.length;
}

export function renderChildWindow() {
  const badge = $('child-menu-badge');
  if (badge) {
    const n = badgeCount();
    badge.textContent = String(n);
    badge.hidden = n === 0;
  }
  const ca = $('child-count-agents');
  const ct = $('child-count-tasks');
  const cp = $('child-count-approvals');
  if (ca) ca.textContent = String(state.agents.filter((a) => a.status === 'active' || a.status === 'queued').length);
  if (ct) ct.textContent = String(state.tasks.filter((t) => t.status === 'active').length);
  if (cp) cp.textContent = String(state.approvals.length);
  const sub = $('child-window-sub');
  if (sub) {
    const last = state.localWorker && state.localWorker.last_seen;
    const online = last && (Date.now() / 1000 - Number(last) < 15);
    let text = t('child_sub') + ' · ' + (online ? t('child_online') : t('child_offline'));
    try {
      const r = JSON.parse((state.localWorker && state.localWorker.last_result) || '{}');
      const m = r.metrics || {};
      if (m.last_browser_wait_ms != null) {
        text += ' · 浏览器等待 ' + Math.round(Number(m.last_browser_wait_ms)) + 'ms';
      }
      if (m.last_browser_exec_ms != null) {
        text += ' / 执行 ' + Math.round(Number(m.last_browser_exec_ms)) + 'ms';
      }
    } catch (e) {}
    sub.textContent = text;
  }
  renderCapsules();
  renderPanel();
}

function renderCapsules() {
  const box = $('subagent-capsules');
  if (!box) return;
  const items = [
    ...state.agents.filter((a) => a.status === 'active' || a.status === 'queued').slice(0, 2).map((a) => ({
      label: '🤖 ' + (a.name || a.goal || '子智能体'), tab: 'agents', id: a.agent_id
    })),
    ...state.tasks.filter((t) => t.status === 'active' || t.status === 'queued').slice(0, 1).map((t) => ({
      label: '⚙ ' + (t.name || t.goal || '后台任务'), tab: 'tasks', id: t.agent_id
    }))
  ];
  box.innerHTML = items.map((it) =>
    `<button class="subagent-capsule running" data-capsule-tab="${it.tab}" data-capsule-id="${esc(it.id)}">` +
    `<span class="dot"></span>${esc(it.label)}</button>`).join('');
  box.querySelectorAll('[data-capsule-tab]').forEach((btn) => {
    btn.onclick = () => {
      state.tab = btn.dataset.capsuleTab;
      state.selected = btn.dataset.capsuleId;
      openChildWindow(state.tab, state.selected);
    };
  });
}

function agentCard(a, kind) {
  const id = a.agent_id || '';
  const st = statusText(a.status);
  const active = a.status === 'active';
  const canCancel = (active || a.status === 'queued') && kind === 'agents';
  const avatarUrl = resolveAvatarUrl('agent', a.name || a.goal || '', a.avatar_url);
  const msgs = state.messages[id];
  let ctxId = '';
  try { ctxId = (JSON.parse(a.context_json || '{}') || {}).context_id || ''; } catch (e) {}
  return `<div class="child-agent-card" data-agent-card="${esc(id)}">
    <div class="child-agent-top">
      <div class="child-agent-name">${avatarUrl ? `<img src="${avatarUrl}" alt="" style="width:28px;height:28px;border-radius:50%;object-fit:cover;vertical-align:middle;margin-right:6px;">` : (kind === 'tasks' ? '⚙ ' : '🤖 ')}${esc(a.name || a.goal || '未命名')}</div>
      <div class="child-agent-status ${active ? 'active' : ''}">${esc(st)}</div>
    </div>
    <div class="child-agent-goal">${esc(a.goal || a.task_json || '')}</div>
    <div class="child-agent-meta">${esc(a.progress || '')}${a.progress ? ' · ' : ''}${esc(a.node_id || '-')}${a.trace_id ? ' · ' + esc(a.trace_id) : ''}</div>
    <div class="child-agent-actions">
      <button data-act="messages" data-id="${esc(id)}">消息</button>
      ${ctxId ? `<button data-act="context" data-id="${esc(id)}" data-context-id="${esc(ctxId)}">上下文</button>` : ''}
      ${ctxId ? `<button data-act="fork" data-context-id="${esc(ctxId)}" data-parent-id="${esc(id)}">派生</button>` : ''}
      <button data-act="trace" data-id="${esc(id)}">轨迹</button>
      ${a.status === 'done' ? `<button data-act="result" data-id="${esc(id)}">结果</button>` : ''}
      ${a.status === 'queued' ? `<button data-act="run" data-id="${esc(id)}">执行</button>` : ''}
      ${canCancel ? `<button class="danger" data-act="cancel" data-id="${esc(id)}">取消</button>` : ''}
    </div>
    ${msgs ? `<div class="child-message-list">${msgs.length ? msgs.map((m) =>
      `<div class="child-message"><b>${esc(m.direction === 'parent_to_child' ? '我' : '子')}</b> ${esc(m.payload_json || '')}</div>`).join('') :
      '<div class="child-message">暂无消息</div>'}</div>
      <div class="child-steer-row"><input data-steer-input="${esc(id)}" placeholder="发消息纠偏…"><button data-act="steer" data-id="${esc(id)}">发送</button></div>` : ''}
  </div>`;
}

function runtimeCard(r) {
  const id = r.id;
  let result = null;
  try { result = typeof r.result === 'string' ? JSON.parse(r.result) : r.result; } catch (e) {}
  const summary = (result && result.summary) || '';
  return `<div class="child-agent-card" data-runtime-card="${esc(id)}">
    <div class="child-agent-top"><div class="child-agent-name">▣ 子任务 #${esc(id)}</div>
      <div class="child-agent-status">${esc(statusText(r.status))}</div></div>
    <div class="child-agent-goal">${esc(r.goal || '')}</div>
    <div class="child-agent-meta">parent=${esc(r.parent_run_id || '-')} · depth=${esc(r.depth || 0)}</div>
    ${summary ? `<div class="child-agent-desc">${esc(String(summary).slice(0, 300))}</div>` : ''}
    <div class="child-agent-actions"><button data-runtime-result="${esc(id)}">结果</button>
      ${(r.status === 'running' || r.status === 'queued' || r.status === 'pending') ? `<button class="danger" data-runtime-cancel="${esc(id)}">取消</button>` : ''}
      ${(r.status === 'failed' || r.status === 'cancelled') ? `<button data-runtime-retry="${esc(id)}">重试</button>` : ''}</div>
  </div>`;
}

function renderPanel() {
  const body = $('child-window-body');
  if (!body) return;
  document.querySelectorAll('.child-tab').forEach((b) => {
    b.classList.toggle('active', b.dataset.childTab === state.tab);
  });
  if (state.tab === 'backlog') {
    const rows = state.backlog || [];
    body.innerHTML = rows.length ? rows.map((b) => {
      const score = (b.urgency||0)*40 + (b.impact||0)*30 + (b.priority||0)*20 - (b.effort||0)*10 - (b.risk||0)*20;
      return `<div class="child-agent-card"><div class="child-agent-top"><b>#${b.id}</b><span>${esc(b.status||'')}</span></div>` +
        `<div class="child-agent-desc">${esc(b.goal||'')}</div>` +
        `<div class="child-agent-desc">score=${score} · ${esc(b.blocked_reason||'')} · verify=${esc((b.verification&&b.verification.status)||'-')}</div>` +
        (b.verification && b.verification.result ? `<details><summary>验证详情</summary><pre style="white-space:pre-wrap;font-size:10px;max-height:120px;overflow:auto;">${esc(String(b.verification.result).slice(0,2000))}</pre></details>` : '') +
        `<div><button data-bk="priority" data-id="${b.id}">+优先级</button> ` +
        `<button data-bk="skip" data-id="${b.id}">跳过</button> ` +
        `<button data-bk="retry" data-id="${b.id}">重试</button> ` +
        `<button data-bk="park" data-id="${b.id}">暂停</button> ` +
        `<button data-bk="cancel" data-id="${b.id}">取消</button></div></div>`;
    }).join('') : '<div class="child-empty">Backlog 为空</div>';
    body.querySelectorAll('[data-bk]').forEach((btn) => {
      btn.onclick = async () => {
        btn.disabled = true;
        const id = btn.dataset.id;
        const action = btn.dataset.bk;
        const payload = action === 'priority' ? { action, priority: 9 } : { action };
        try {
          await fetch(`/agi/backlog/${id}/action`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token() },
            body: JSON.stringify(payload)
          });
          await refreshChildWindow();
        } catch (e) { btn.disabled = false; }
      };
    });
    return;
  }
  if (state.tab === 'overview') {
    const rows = state.overview || [];
    body.innerHTML = rows.length ? rows.map((a) => {
      const sig = (a.signals && a.signals.signals || []).map((s) => s.type).join(', ') || '无';
      const inc = a.incident ? `${a.incident.failure_type} · ${a.incident.status}` : '无';
      return `<div class="child-agent-card"><div class="child-agent-top"><b>${esc(a.agent_id || '')}</b><span>${esc(a.status || '')}</span></div>` +
        `<div class="child-agent-desc">${esc(a.goal || '')}</div>` +
        `<div class="child-agent-desc">信号：${esc(sig)}</div>` +
        `<div class="child-agent-desc">Incident：${esc(inc)}</div></div>`;
    }).join('') : '<div class="child-empty">没有 agent</div>';
    return;
  }
  if (state.tab === 'approvals') {
    body.innerHTML = state.approvals.length ? state.approvals.map((a) => {
      let preview = (a.args_json || '').slice(0, 600);
      try {
        const args = JSON.parse(a.args_json || '{}');
        if (a.tool === 'fs.edit') preview = `- ${args.old || ''}\n+ ${args.new || ''}`;
        else if (a.tool === 'fs.write') preview = args.content || '';
        else if (a.tool === 'office.write') preview = (args.lines || []).join('\n');
        else if (a.tool === 'shell.write') preview = args.command || '';
      } catch (e) {}
      return `<div class="child-approval-card"><div class="child-agent-name">⚠️ ${esc(a.description || a.tool)}</div>
      <pre style="white-space:pre-wrap;background:#f8fafc;border-radius:6px;padding:6px;font-size:10px;color:#475569;max-height:120px;overflow:auto;">${esc(preview)}</pre>
       <div class="child-approval-desc">风险：${esc(a.risk || 'high')} · ${esc(a.tool || '')}</div>
       <button class="primary" data-approve="${a.id}" data-decision="allow">允许</button>
       <button data-approve="${a.id}" data-decision="deny">拒绝</button></div>`; }).join('') :
      '<div class="child-empty">没有待审批项</div>';
    body.querySelectorAll('[data-approve]').forEach((btn) => {
      btn.onclick = async () => {
        try {
          const res = await postJSON('/agi/approvals/decide', { id: Number(btn.dataset.approve), decision: btn.dataset.decision });
          if (res && res.write_result) {
            const card = btn.closest('.child-approval-card');
            if (card) {
              const note = document.createElement('div');
              note.style.cssText = 'font-size:10px;color:' + (res.write_result.ok ? '#15803d' : '#b91c1c') + ';margin-top:4px;';
              note.textContent = res.write_result.ok ? '已执行' : ('执行失败: ' + (res.write_result.error || ''));
              card.appendChild(note);
            }
          }
          await refreshChildWindow();
        } catch (e) { btn.disabled = true; }
      };
    });
    return;
  }
  const rows = state.tab === 'tasks' ? state.tasks : state.agents;
  const runtimeRows = state.tab === 'agents' ? (state.runtimeChildren || []) : [];
  if (!rows.length && !runtimeRows.length) {
    body.innerHTML = state.tab === 'tasks' ?
      '<div class="child-empty">暂无后台任务</div>' :
      '<div class="child-empty">暂无子任务<br>让主 AGI 派生一个子任务试试</div>';
    return;
  }
  body.innerHTML = runtimeRows.map(runtimeCard).join('') + rows.map((a) => agentCard(a, state.tab)).join('');
  body.querySelectorAll('[data-runtime-result]').forEach((btn) => {
    btn.onclick = async () => {
      btn.disabled = true;
      try {
        const data = await getJSON(`/agent-runtime/runs/${encodeURIComponent(btn.dataset.runtimeResult)}`);
        const card = btn.closest('[data-runtime-card]');
        let pre = card.querySelector('.child-result');
        if (!pre) { pre = document.createElement('pre'); pre.className = 'child-result'; card.appendChild(pre); }
        const out = typeof data.result === 'string' ? data.result : JSON.stringify(data.result || {}, null, 2);
        pre.textContent = out.slice(0, 4000);
        pre.style.cssText = 'white-space:pre-wrap;background:#f8fafc;border-radius:8px;padding:8px;font-size:10px;color:#475569;max-height:220px;overflow:auto;';
        try {
          const art = await getJSON(`/agent-runtime/runs/${encodeURIComponent(btn.dataset.runtimeResult)}/artifacts`);
          (art.artifacts || []).forEach(function (a) {
            const b = document.createElement('button');
            b.textContent = '查看报告';
            b.style.cssText = 'margin:6px 4px 0 0;font-size:11px;';
            b.onclick = async function () {
              b.disabled = true;
              try {
                const d = await getJSON(`/agent-runtime/runs/${encodeURIComponent(btn.dataset.runtimeResult)}/artifacts/${encodeURIComponent(a.id)}`);
                pre.textContent = String(d.content || '').slice(0, 20000);
                pre.style.maxHeight = '360px';
              } catch (e) { b.textContent = '读取失败'; }
            };
            card.appendChild(b);
          });
        } catch (e) {}
      } catch (e) { btn.textContent = '加载失败'; }
    };
  });
  body.querySelectorAll('[data-runtime-cancel]').forEach((btn) => {
    btn.onclick = async () => {
      btn.disabled = true;
      try {
        await postJSON(`/agent-runtime/runs/${encodeURIComponent(btn.dataset.runtimeCancel)}/cancel`, {});
        await refreshChildWindow();
      } catch (e) { btn.textContent = '取消失败'; }
    };
  });
  body.querySelectorAll('[data-runtime-retry]').forEach((btn) => {
    btn.onclick = async () => {
      btn.disabled = true;
      try {
        await postJSON(`/agent-runtime/runs/${encodeURIComponent(btn.dataset.runtimeRetry)}/retry`, {});
        await refreshChildWindow();
      } catch (e) { btn.textContent = '重试失败'; }
    };
  });
  body.querySelectorAll('[data-act="messages"]').forEach((btn) => {
    btn.onclick = async () => {
      btn.disabled = true;
      try {
        const data = await getJSON(`/agi/agents/${encodeURIComponent(btn.dataset.id)}/messages`);
        state.messages[btn.dataset.id] = data.messages || [];
        renderPanel();
      } catch (e) { btn.disabled = false; }
    };
  });
  body.querySelectorAll('[data-act="fork"]').forEach((btn) => {
    btn.onclick = async () => {
      const goal = (await showPromptSheet('派生目标', '继续这个任务', '继续这个任务') || '').trim();
      if (!goal) return;
      btn.disabled = true;
      try {
        await postJSON('/agi/agents/fork', { context_id: btn.dataset.contextId, goal,
          parent_agent_id: btn.dataset.parentId, depth: 1 });
        await refreshChildWindow();
        openChildWindow('agents');
      } catch (e) { btn.disabled = false; }
    };
  });
  body.querySelectorAll('[data-act="context"]').forEach((btn) => {
    btn.onclick = async () => {
      try {
        const data = await getJSON(`/agi/context/${encodeURIComponent(btn.dataset.contextId)}`);
        const card = btn.closest('[data-agent-card]');
        let pre = card.querySelector('.child-context');
        if (!pre) { pre = document.createElement('pre'); pre.className = 'child-context'; card.appendChild(pre); }
        const c = data.context || {};
        pre.textContent = JSON.stringify({ goal: c.goal, acceptance: c.acceptance, constraints: c.constraints,
          facts: c.facts, artifacts: c.artifacts, history: c.history_summary }, null, 2).slice(0, 4000);
        pre.style.cssText = 'white-space:pre-wrap;background:#f0f9ff;border-radius:8px;padding:8px;font-size:10px;color:#075985;max-height:220px;overflow:auto;';
      } catch (e) { btn.disabled = true; }
    };
  });
  body.querySelectorAll('[data-act="trace"]').forEach((btn) => {
    btn.onclick = async () => {
      try {
        const data = await getJSON(`/agi/agents/${encodeURIComponent(btn.dataset.id)}/trace`);
        const card = btn.closest('[data-agent-card]');
        let pre = card.querySelector('.child-trace');
        if (!pre) { pre = document.createElement('pre'); pre.className = 'child-trace'; card.appendChild(pre); }
        pre.textContent = JSON.stringify(data.trace || [], null, 2).slice(0, 4000);
        pre.style.cssText = 'white-space:pre-wrap;background:#f8fafc;border-radius:8px;padding:8px;font-size:10px;color:#475569;max-height:220px;overflow:auto;';
      } catch (e) { btn.disabled = true; }
    };
  });
  body.querySelectorAll('[data-act="result"]').forEach((btn) => {
    btn.onclick = async () => {
      try {
        const data = await getJSON(`/agi/agents/${encodeURIComponent(btn.dataset.id)}/result`);
        const card = btn.closest('[data-agent-card]');
        let pre = card.querySelector('.child-result');
        if (!pre) { pre = document.createElement('pre'); pre.className = 'child-result'; card.appendChild(pre); }
        pre.textContent = JSON.stringify(data.result, null, 2).slice(0, 4000);
        pre.style.cssText = 'white-space:pre-wrap;background:#f8fafc;border-radius:8px;padding:8px;font-size:10px;color:#475569;max-height:220px;overflow:auto;';
      } catch (e) { btn.disabled = true; }
    };
  });
  body.querySelectorAll('[data-act="run"]').forEach((btn) => {
    btn.onclick = async () => {
      btn.disabled = true;
      try { await postJSON('/agi/worker/run', {}); await refreshChildWindow(); }
      catch (e) { btn.disabled = false; }
    };
  });
  body.querySelectorAll('[data-act="cancel"]').forEach((btn) => {
    btn.onclick = async () => {
      if (!(await showConfirmSheet('取消子智能体', '取消这个子智能体？', '取消', '返回'))) return;
      try {
        await postJSON(`/agi/agents/${encodeURIComponent(btn.dataset.id)}/cancel`, {});
        await refreshChildWindow();
      } catch (e) { btn.disabled = true; }
    };
  });
  body.querySelectorAll('[data-act="steer"]').forEach((btn) => {
    btn.onclick = async () => {
      const id = btn.dataset.id;
      const input = body.querySelector(`[data-steer-input="${CSS.escape(id)}"]`);
      const text = (input && input.value || '').trim();
      if (!text) return;
      try {
        await postJSON(`/agi/agents/${encodeURIComponent(id)}/message`, { message: text });
        input.value = '';
        const data = await getJSON(`/agi/agents/${encodeURIComponent(id)}/messages`);
        state.messages[id] = data.messages || [];
        renderPanel();
      } catch (e) { btn.disabled = true; }
    };
  });
}

export async function refreshChildWindow() {
  try {
    const [agents, tasks, approvals, local, overview, backlog] = await Promise.all([
      getJSON('/agi/agents').catch(() => ({ agents: [] })),
      getJSON('/agi/background-tasks').catch(() => ({ tasks: [] })),
      getJSON('/agi/approvals').catch(() => ({ approvals: [] })),
      getJSON('/agi/local-worker/status').catch(() => ({ workers: [] })),
      getJSON('/agi/observability/agents').catch(() => ({ agents: [] })),
      getJSON('/agi/backlog').catch(() => ({ backlog: [] }))
    ]);
    state.agents = agents.agents || [];
    state.tasks = tasks.tasks || [];
    state.approvals = approvals.approvals || [];
    state.localWorker = (local.workers || [])[0] || null;
    state.overview = overview.agents || [];
    state.backlog = backlog.backlog || [];
    state.runtimeChildren = [];
    try {
      const cid = chatSessionStore.activeCid;
      if (cid) {
        const rt = await getJSON('/agent-runtime/conversations/' + encodeURIComponent(cid) + '/children');
        state.runtimeChildren = rt.children || [];
      }
    } catch (e) {}
    renderChildWindow();
  } catch (e) {
    const body = $('child-window-body');
    if (body && state.open) {
      body.innerHTML = '<div class="child-empty">主 AGI 暂不可用<br>稍后再试</div>';
    }
  }
}

export function openChildWindow(tab = 'agents', selected = null) {
  const win = $('child-window');
  if (!win) return;
  state.open = true;
  state.tab = tab || 'agents';
  state.selected = selected || null;
  win.style.display = 'block';
  win.setAttribute('aria-hidden', 'false');
  requestAnimationFrame(() => win.classList.add('open'));
  refreshChildWindow();
  if (state.timer) clearInterval(state.timer);
  state.timer = setInterval(() => {
    if (state.open && !document.hidden) refreshChildWindow();
  }, 2500);
}

export function closeChildWindow() {
  const win = $('child-window');
  if (!win) return;
  state.open = false;
  win.classList.remove('open');
  win.setAttribute('aria-hidden', 'true');
  setTimeout(() => { win.style.display = 'none'; }, 200);
  if (state.timer) { clearInterval(state.timer); state.timer = null; }
}

export function initChildWindow() {
  const menu = $('menu-child-window');
  if (menu) menu.onclick = () => {
    try { window.closeSideDrawer && window.closeSideDrawer(); } catch (e) {}
    const drawer = $('side-drawer');
    if (drawer) { drawer.classList.remove('open'); setTimeout(() => drawer.style.display = 'none', 250); }
    openChildWindow('agents');
  };
  const close = $('child-window-close');
  if (close) close.onclick = closeChildWindow;
  const overlay = $('child-window-overlay');
  if (overlay) overlay.onclick = closeChildWindow;
  document.querySelectorAll('.child-tab').forEach((btn) => {
    btn.onclick = () => { state.tab = btn.dataset.childTab; renderPanel(); };
  });
  applyChildI18n();
  window.addEventListener('langchange', applyChildI18n);
  window.addEventListener('sases_child_update', () => refreshChildWindow());
  window.addEventListener('sases_new_message', () => {
    if (state.open) refreshChildWindow();
  });
  if (!_storeBound) {
    _storeBound = true;
    chatSessionStore.subscribe((s) => {
      if (s.activeCid && s.activeCid !== _storeCid) {
        _storeCid = s.activeCid;
        if (state.open) refreshChildWindow();
      }
    });
  }
  refreshChildWindow();
}

if (typeof window !== 'undefined') {
  window.openChildWindow = openChildWindow;
  window.closeChildWindow = closeChildWindow;
  window.refreshChildWindow = refreshChildWindow;
}

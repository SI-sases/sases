import { initParamBar, getParamMaxSteps, getAgentMode } from './param_bar.js';
// static/modules/chat.js
import { t } from './i18n.js';
import { ChatView } from './chat_view.js';
import { refreshQueue } from './queue_dock.js';
import { api } from './api.js';

import { closeGroupChat, sendGroupMessage } from './group_chat.js?v=20261133';
import { appendMessage, createMessageElement, updateMessageStatus } from './chat_ui.js?v=20261133';
import { renderMarkdown } from './markdown.js?v=20261133';
import { showWorkWarning, sendWorkCommand, sendCommanderTask, showFreeModeGuide } from './chat_work.js?v=20261203';
import { updateIdentityButton, openIdentitySwitch } from './chat_identity.js?v=20261150';
import { createContextMenu, showQuoteBar, hideQuoteBar, openChatInfo, toggleChatPlusPanel, closeChatPlusPanel } from './chat_menu.js';
import { showProposedRunCard, showTaskDraftEditor, showSwarmActionButtons } from './chat_draft.js';
import { showPlanCard, showFailureCard, showClarifyCard, showWorkingCard, showSourceCard, shouldPlan, needsClarify } from './interaction_cards.js?v=20261206a';

export const chatState = {
  initialized: false,
  conversationId: null,
  agentId: null,
  agentType: 'my',
  senderAgentId: null,
  mode: 'free',
  voiceMode: false,
  pendingQuote: null,
  pendingQuoteMeta: null,
  lastMessageTime: null,
  offset: 0,
  loadingMore: false,
  hasMore: true
};

window.chatState = chatState;
const _chatView = new ChatView(document);
const PAGE_SIZE = 50;

function handleSend() {
  if (window.currentGroupChat) {
    sendGroupMessage();
    return;
  }

  const input = document.getElementById('chat-input');
  const text = input.value.trim();
  const hasAttach = window.chatState && Array.isArray(window.chatState.pendingAttachments) && window.chatState.pendingAttachments.length > 0;
  if (!text && !hasAttach) return;

  if (chatState.mode === 'free') {
    // 执行 / Execute
    const execMatch = text.match(/^(?:执行|#1)[：:]\s*(.+)$/);
    if (execMatch) {
      const command = execMatch[1].trim();
      if (!localStorage.getItem('sases_disable_work_warning')) {
        showWorkWarning(command, chatState, api);
        return;
      }
      sendWorkCommand(command, chatState, api);
      return;
    }

    // 任务 / Task
    const taskMatch = text.match(/^(?:任务|#2)[：:]\s*(.+)$/);
    if (taskMatch) {
      const taskText = taskMatch[1].trim();
      sendCommanderTask(taskText, chatState, api);
      return;
    }
  }

  sendMessage();
}

async function sendTransfer(receiver_id, amount, message, conversation_id, credit_type = 'credits') {
  try {
    const res = await api.transferCredits(receiver_id, amount, message, conversation_id, credit_type);
    return res;
  } catch (e) {
    console.error('[TRANSFER] sendTransfer failed', e);
    throw e;
  }
}
window.sendTransfer = sendTransfer;


// ===== 停止按钮 / Stop Button（ / 停止按钮 / Stop Button（v0.38.0）=====
function _showStopBtn(taskId) {
  if (window.chatState) window.chatState.currentTaskId = taskId;
  const sendBtn = document.getElementById('send-btn');
  const stopBtn = document.getElementById('stop-btn');
  if (sendBtn) sendBtn.style.display = 'none';
  if (stopBtn) stopBtn.style.display = 'block';
  if (window.chatState) {
    if (window.chatState._stopTimer) clearTimeout(window.chatState._stopTimer);
    window.chatState._stopTimer = setTimeout(() => _hideStopBtn(), 30000);
  }
  try { if (taskId !== 'conv') _startPollTimer(taskId); } catch (e) {}
}

async function _pollTaskStatus(taskId) {
  // 轮询任务 / Task状态，任务 / Task完成后自动隐藏停止按钮 / 轮询任务 / Task状态，任务 / Task完成后自动隐藏停止按钮
  if (!window.chatState || window.chatState.currentTaskId !== taskId) return;
  try {
    const token = localStorage.getItem('sases_token');
    const r = await fetch('/swarm/reviews?task_id=' + encodeURIComponent(taskId) + '&limit=1', {
      headers: { 'Authorization': 'Bearer ' + token }
    });
    if (!r.ok) return;
    const data = await r.json();
    const reviews = data.reviews || [];
    if (!reviews.length) return;
    const last = reviews[0];
    // 任务 / Task已完结（ / 任务 / Task已完结（pass 或 done）
    if (last && last.review_result && !['retry', 'pending'].includes(last.review_result)) {
      _hideStopBtn();
      // v0.39.1: 任务 / Task完成 / 任务 / Task完成 → 延迟 2 秒显示反馈条（等 AI 回复先落位） / delay 2s to show feedback bar (wait for AI reply to land)
      setTimeout(() => {
        try {
          _renderFeedbackBar(taskId, (window.chatState && window.chatState.conversationId) || null);
        } catch (e) { console.warn('[feedback] 轮询触发失败 / Failed', e); }
      }, 2000);
    }
  } catch (e) { /* 忽略 / 忽略 */ }
}

function _startPollTimer(taskId) {
  if (window.chatState && window.chatState._pollTimer) {
    clearInterval(window.chatState._pollTimer);
  }
  if (window.chatState) {
    window.chatState._pollTimer = setInterval(() => _pollTaskStatus(taskId), 3000);
  }
}

function _hideStopBtn() {
  if (window.chatState) {
    window.chatState.currentTaskId = null;
    if (window.chatState._stopTimer) {
      clearTimeout(window.chatState._stopTimer);
      window.chatState._stopTimer = null;
    }
  }
  if (window.chatState && window.chatState._pollTimer) {
    clearInterval(window.chatState._pollTimer);
    window.chatState._pollTimer = null;
  }
  const stopBtn = document.getElementById('stop-btn');
  if (stopBtn) stopBtn.style.display = 'none';
  if (window.updateSendButtonVisibility) window.updateSendButtonVisibility();
}

function _tryFlushPendingFeedback() {
  // 检查是否该渲染挂起的反馈条 / 检查是否该渲染挂起的反馈条
  const st = window.chatState;
  if (!st || !st._pendingFeedback) return;
  const container = document.getElementById('chat-messages');
  if (!container) return;
  // v0.39.4: 消息 / Message元素用 data-role 属性标记，不是 class / elements are marked with data-role attribute, not class
  const rows = container.querySelectorAll('[data-role]');
  if (!rows.length) return;
  const lastRow = rows[rows.length - 1];
  const _role = lastRow.dataset.role || '';
  // 最后一条是用户消息 / Message → AI 还没回复，不渲染
  if (_role === 'user') return;
  // 渲染 / 渲染
  const { taskId, conversationId } = st._pendingFeedback;
  st._pendingFeedback = null;
  console.log('[feedback] AI 回复落位，渲染反馈条', taskId, '最后消息 / Message role=', _role);
  _renderFeedbackBar(taskId, conversationId);
}

function _renderFeedbackBar(taskId, conversationId) {
  // Customer chat stays quiet: feedback is inferred from natural language
  // and internal task feedback, not from a persistent rating bar.
  return;
  const container = document.getElementById('chat-messages');
  if (!container) return;
  // 同任务 / Task已有反馈条则不重复 / 同任务 / Task已有反馈条则不重复
  if (container.querySelector('.feedback-bar[data-task-id="' + taskId + '"]')) return;
  const bar = document.createElement('div');
  bar.className = 'feedback-bar';
  bar.dataset.taskId = taskId;
  bar.innerHTML = `<span class="feedback-label">${t('chat.feedback.satisfied')}</span>`
    + '<button class="feedback-btn" data-rating="up">👍</button>'
    + '<button class="feedback-btn" data-rating="down">👎</button>'
    + '<button class="feedback-btn" data-rating="neutral">🤷</button>';

  const _submit = async (rating, reason_tag, reason_text) => {
    bar.querySelectorAll('.feedback-btn').forEach(b => { b.disabled = true; });
    try {
      const token = localStorage.getItem('sases_token');
      const _body = { task_id: taskId, rating, conversation_id: conversationId };
      if (reason_tag) _body.reason_tag = reason_tag;
      if (reason_text) _body.reason_text = reason_text;
      const resp = await fetch('/feedback/submit', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': 'Bearer ' + token
        },
        body: JSON.stringify(_body)
      });
      console.log('[feedback] 提交返回 / 提交返回', resp.status);
      if (bar.parentNode) {
        bar.innerHTML = `<span class="feedback-done">${t('chat.feedback.thanks')}</span>`;
      }
      setTimeout(() => {
        try { if (bar.parentNode) bar.parentNode.removeChild(bar); } catch (e) {}
      }, 3000);
    } catch (e) {
      console.warn('[feedback] 提交失败 / Failed', e);
      bar.innerHTML = `<span style="color:#ff3b30;">${t('chat.feedback.submit_failed')}</span>`;
    }
  };

  const _showReasonPanel = () => {
    // 用二级小条替换主条内容 / 用二级小条替换主条内容
    bar.innerHTML = `<span class="feedback-label">${t('chat.feedback.unsatisfied')}</span>`
      + `<button class="feedback-reason-btn" data-rt="understood_wrong">${t('chat.feedback.reason.understood_wrong')}</button>`
      + `<button class="feedback-reason-btn" data-rt="decomposed_wrong">${t('chat.feedback.reason.decomposed_wrong')}</button>`
      + `<button class="feedback-reason-btn" data-rt="exec_failed">${t('chat.feedback.reason.exec_failed')}</button>`
      + `<button class="feedback-reason-btn" data-rt="output_poor">${t('chat.feedback.reason.output_poor')}</button>`
      + `<button class="feedback-reason-btn feedback-skip-btn" data-rt="">${t('chat.feedback.skip')}</button>`;
    bar.querySelectorAll('.feedback-reason-btn').forEach(rb => {
      rb.onclick = () => {
        const rt = rb.dataset.rt || null;
        _submit('down', rt, '');
      };
    });
  };

  bar.querySelectorAll('.feedback-btn').forEach(btn => {
    btn.onclick = () => {
      const rating = btn.dataset.rating;
      if (bar._autoRemoveTimer) { clearTimeout(bar._autoRemoveTimer); bar._autoRemoveTimer = null; }
      console.log('[feedback] 点击 / 点击', rating, 'task_id=', taskId);
      if (rating === 'down') {
        // 弹归因面板 / 弹归因面板
        _showReasonPanel();
      } else {
        _submit(rating, null, '');
      }
    };
  });

  container.appendChild(bar);
  container.scrollTop = container.scrollHeight;
  bar._autoRemoveTimer = setTimeout(() => {
    try {
      if (bar.parentNode) bar.parentNode.removeChild(bar);
      console.log('[feedback] 30 秒未操作，自动移除 / 秒未操作，自动移除');
    } catch (e) {}
  }, 30000);
}

async function _stopCurrentTask() {
  const _rawTid = window.chatState && window.chatState.currentTaskId;
  const tid = _rawTid && _rawTid !== 'conv' ? _rawTid : null;
  const cid = window.chatState && window.chatState.conversationId;
  _hideStopBtn();
  try {
    const token = localStorage.getItem('sases_token');
    if (tid) {
      await fetch('/swarm/cancel', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token },
        body: JSON.stringify({ task_id: tid })
      });
    } else if (cid) {
      await fetch('/messages/' + cid + '/cancel', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token },
        body: JSON.stringify({ run_id: null, keep_inbox: true })
      });
    }
  } catch (e) { console.warn('[stop] 取消 / Cancel失败 / Failed', e); }
}

window._renderFeedbackBar = _renderFeedbackBar;
window._showStopBtn = _showStopBtn;
window._hideStopBtn = _hideStopBtn;
window._stopCurrentTask = _stopCurrentTask;

async function streamSendMessage(payload, state) {
  try { window._showStopBtn && window._showStopBtn('conv'); } catch (e) {}
  const token = localStorage.getItem('sases_token') || '';
  const resp = await fetch('/messages/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token },
    body: JSON.stringify(payload)
  });
  if (!resp.ok) {
    const t = await resp.text();
    throw new Error('HTTP ' + resp.status + ' ' + t.slice(0, 200));
  }
  const ct = resp.headers.get('content-type') || '';
  if (!ct.includes('text/event-stream')) {
    return { data: await resp.json(), streamed: false };
  }
  const reader = resp.body.getReader();
  const dec = new TextDecoder();
  let buf = '', text = '', bubble = null, wrapper = null, finalData = null;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let idx;
    while ((idx = buf.indexOf('\n\n')) >= 0) {
      const raw = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      const line = raw.split('\n').find(l => l.startsWith('data:'));
      if (!line) continue;
      let ev;
      try { ev = JSON.parse(line.slice(5)); } catch (e) { continue; }
      if (ev.type === 'token') {
        if (!bubble) {
          appendMessage('assistant', ' ', 'AI', null, new Date().toISOString(), true, state);
          const msgs = document.getElementById('chat-messages');
          wrapper = msgs ? msgs.lastElementChild : null;
          bubble = wrapper ? wrapper.children[1] : null;
        }
        text += ev.text;
        if (bubble) bubble.textContent = text;
      } else if (ev.type === 'final') {
        finalData = ev.data || ev;
      } else if (ev.type === 'error') {
        throw new Error(ev.error || 'stream error');
      }
    }
  }
  if (bubble) {
    try { bubble.innerHTML = renderMarkdown(text); } catch (e) { bubble.textContent = text; }
  }
  try { _hideStopBtn(); } catch (e) {}
  return { data: finalData, streamed: !!bubble, streamedText: text };
}

async function refreshChatMeta(agentId, isFriendChat) {
  const el = document.getElementById('chat-window-meta');
  if (!el) return;
  const _mainRole = agentId === '__main_agi__' || chatState.agentType === 'main_agi';
  const _subRole = ['subagent', 'sub'].includes(chatState.agentType) || (!!localStorage.getItem('sases_subagent_agent_id') && agentId === localStorage.getItem('sases_subagent_agent_id'));
  // Ordinary agents do not get a header line. Main AGI and subagents keep it.
  if (!_mainRole && !_subRole) {
    el.textContent = '';
    el.style.display = 'none';
    el.onclick = null;
    return;
  }
  el.textContent = agentId ? String(agentId) : '';
  el.style.display = agentId ? 'block' : 'none';
  if (isFriendChat === 1 || !agentId) {
    el.textContent = '';
    el.onclick = null;
    return;
  }
  try {
    if (!window.__sasesModelsCache) {
      const d = await api.listModels();
      window.__sasesModelsCache = {};
      (d.models || []).forEach(m => { window.__sasesModelsCache[m.id] = m; });
    }
  } catch (e) {}
  const m = window.__sasesModelsCache && window.__sasesModelsCache[agentId];
  const parts = [];
  if (m) {
    if (m.provider) parts.push(m.provider);
    if (m.model_name) parts.push(m.model_name);
  }
  parts.push(_mainRole ? '主 AGI' : '子 AGI');
  parts.push('#' + String(agentId).slice(-6));
  el.textContent = parts.join(' · ');
  el.style.display = 'block';
  el.title = t('chat.agent_info');
  el.onclick = function (e) { e.stopPropagation(); openAgentSwitch(agentId); };
}

function openAgentSwitch(currentId) {
  let menu = document.getElementById('agent-switch-menu');
  if (menu) { menu.remove(); return; }
  menu = document.createElement('div');
  menu.id = 'agent-switch-menu';
  menu.className = 'param-menu show';
  menu.style.cssText = 'position:fixed;width:240px;max-height:300px;overflow-y:auto;z-index:9999;background:#fff;border:1px solid #e5e5e5;border-radius:10px;box-shadow:0 8px 24px rgba(0,0,0,.14);padding:6px;font-size:12px;';
  const meta = document.getElementById('chat-window-meta');
  const r = meta ? meta.getBoundingClientRect() : { left: 100, bottom: 80 };
  menu.style.left = Math.max(8, Math.min(r.left, window.innerWidth - 250)) + 'px';
  menu.style.top = (r.bottom + 6) + 'px';
  menu.innerHTML = '<div style="padding:4px 6px;color:#999">' + t('chat.switch_agent') + '</div><div id="agent-switch-list" style="padding:6px;color:#999">' + t('chat.loading') + '</div>';
  document.body.appendChild(menu);
  api.listModels().then(function (d) {
    const list = document.getElementById('agent-switch-list');
    if (!list) return;
    const models = d.models || [];
    if (!models.length) { list.textContent = t('chat.no_agents'); return; }
    list.innerHTML = '';
    models.forEach(function (m) {
      const row = document.createElement('div');
      row.style.cssText = 'padding:7px 8px;border-radius:6px;cursor:pointer;' + (m.id === currentId ? 'background:#eef4ff;' : '');
      row.innerHTML = '<div>' + (m.name || m.id) + '</div><div style="font-size:10px;color:#999">' +
        (m.provider || '') + (m.model_name ? ' · ' + m.model_name : '') + ' · #' + String(m.id).slice(-6) + '</div>' +
        '<button class="set-primary-btn" style="margin-top:4px;border:none;background:#f0f5ff;color:#1a5fb4;border-radius:5px;padding:3px 7px;font-size:10px">设为主 AGI</button>';
      row.onclick = function (e) {
        if (e.target && e.target.classList && e.target.classList.contains('set-primary-btn')) {
          setPrimaryAgent(m.id, m.name || m.id);
          menu.remove();
          return;
        }
        menu.remove();
        openChatWindow(null, m.name || m.id, m.id, 'my');
      };
      list.appendChild(row);
    });
  }).catch(function () {
    const list = document.getElementById('agent-switch-list');
    if (list) list.textContent = t('chat.load_failed');
  });
  setTimeout(function () {
    const close = function (e) {
      if (!menu.contains(e.target) && e.target.id !== 'chat-window-meta') {
        menu.remove();
        document.removeEventListener('click', close);
      }
    };
    document.addEventListener('click', close);
  }, 0);
}




async function resumeActiveTurn(cid) {
  if (!cid) return;
  const token = localStorage.getItem('sases_token') || '';
  let after = 0, pending = null;
  try {
    const r = await fetch('/messages/' + cid + '/events?after_seq=0', {
      headers: { 'Authorization': 'Bearer ' + token }
    });
    if (!r.ok) return;
    const d = await r.json();
    for (const ev of (d.events || [])) {
      after = Math.max(after, Number(ev.seq) || 0);
      if (ev.type === 'user') pending = (ev.payload || {}).content || '';
      if (ev.type === 'final' || ev.type === 'turn_end' || ev.type === 'error') pending = null;
    }
  } catch (e) { return; }
  if (!pending) return;
  const card = showWorkingCard(pending);
  try { window._showStopBtn && window._showStopBtn('conv'); } catch (e) {}
  for (let i = 0; i < 300; i++) {
    await new Promise(r => setTimeout(r, 1000));
    try {
      const r = await fetch('/messages/' + cid + '/events?after_seq=' + after, {
        headers: { 'Authorization': 'Bearer ' + token }
      });
      if (!r.ok) continue;
      const d = await r.json();
      for (const ev of (d.events || [])) {
        after = Math.max(after, Number(ev.seq) || 0);
        if (ev.type === 'final') {
          const reply = (ev.payload || {}).reply || '';
          if (reply) appendMessage('assistant', reply, 'AI', null, new Date().toISOString(), false, chatState);
          try { window._hideStopBtn && window._hideStopBtn(); } catch (e) {}
          card.done();
          return;
        }
        if (ev.type === 'turn_end') {
          try { window._hideStopBtn && window._hideStopBtn(); } catch (e) {}
          card.done();
          return;
        }
        if (ev.type === 'error') {
          try { window._hideStopBtn && window._hideStopBtn(); } catch (e) {}
          card.fail();
          showFailureCard(pending, () => {});
          return;
        }
      }
    } catch (e) {}
  }
  card.fail();
}




const _chatSync = (typeof BroadcastChannel !== 'undefined') ? new BroadcastChannel('sases_chat_sync') : null;
function _broadcastChatChanged(cid) {
  try { if (_chatSync && cid) _chatSync.postMessage({ cid: Number(cid) }); } catch (e) {}
}
if (_chatSync) {
  _chatSync.onmessage = (ev) => {
    try {
      const cid = Number((ev.data || {}).cid);
      if (!cid || Number(chatState.conversationId) !== cid) return;
      if (document.visibilityState === 'hidden') return;
      if (document.getElementById('stop-btn') && document.getElementById('stop-btn').style.display !== 'none') return;
      loadMessages(cid);
    } catch (e) {}
  };
}


async function promptSendMessage(payload) {
  const token = localStorage.getItem('sases_token') || '';
  const cid = payload.conversation_id;
  const rid = (window.crypto && crypto.randomUUID) ? crypto.randomUUID() : ('req-' + Date.now());
  let lastSeq = 0;
  try {
    const br = await fetch('/messages/' + cid + '/events?after_seq=0', {
      headers: { 'Authorization': 'Bearer ' + token }
    });
    if (br.ok) {
      const bd = await br.json();
      for (const be of (bd.events || [])) lastSeq = Math.max(lastSeq, Number(be.seq) || 0);
    }
  } catch (e) {}
  let accepted = {};
  let accepted_ok = false;
  for (let _attempt = 0; _attempt < 2; _attempt++) {
    try {
      const resp = await fetch('/messages/' + cid + '/prompts', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token },
        body: JSON.stringify({ content: payload.content, request_id: rid,
          sender_agent_id: payload.sender_agent_id, permissions: payload.permissions })
      });
      accepted = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(accepted.detail || ('HTTP ' + resp.status));
      accepted_ok = true;
      break;
    } catch (e) {
      if (_attempt === 1) throw e;
      await new Promise(r => setTimeout(r, 800));
    }
  }
  if (!accepted_ok) throw new Error('提交失败');
  for (let i = 0; i < 300; i++) {
    await new Promise(r => setTimeout(r, 400));
    const er = await fetch('/messages/' + cid + '/events?after_seq=' + lastSeq, {
      headers: { 'Authorization': 'Bearer ' + token }
    });
    if (!er.ok) continue;
    const data = await er.json().catch(() => ({}));
    for (const ev of (data.events || [])) {
      lastSeq = Math.max(lastSeq, Number(ev.seq) || 0);
      if (ev.type === 'tool_call') {
        const _p = ev.payload || {};
        try { window.dispatchEvent(new CustomEvent('sases_task_trace', { detail: {
          conversation_id: cid, tool: _p.name || 'tool', text: '调用中'
        } })); } catch (e) {}
      }
      if (ev.type === 'tool_result') {
        const _p = ev.payload || {};
        try { window.dispatchEvent(new CustomEvent('sases_task_trace', { detail: {
          conversation_id: cid, tool: _p.tool_call_id || 'tool',
          ok: true, text: String(_p.content || '').slice(0, 100)
        } })); } catch (e) {}
      }
      if (ev.type === 'final') { const _p = ev.payload || {}; return { assistant_reply: _p.reply || '', conversation_id: cid }; }
      if (ev.type === 'turn_end') { const _p = ev.payload || {}; return { assistant_reply: _p.status === 'cancelled' ? '已停止' : '', conversation_id: cid, stopped: true }; }
      if (ev.type === 'error') { const _em = (ev.payload || {}).error || ev.error || '执行失败'; throw new Error(_em); }
    }
  }
  throw new Error('等待执行超时（120 秒），可重试');
}

async function sendMessage() {
  const input = document.getElementById('chat-input');

  // 附件：每个独立发一条消息 / Message（参考微信）
  if (chatState.pendingAttachments && chatState.pendingAttachments.length) {
    const atts = [...chatState.pendingAttachments];
    chatState.pendingAttachments = [];
    if (typeof window.__sasesClearAttachment === 'function') window.__sasesClearAttachment();
    for (const att of atts) {
      try {
        let content = '';
        if (att.type === 'image') {
          const res = await api.uploadImage(att.file);
          if (res && res.url) content = '[IMAGE]:' + res.url;
        } else {
          const res = await api.uploadFile(att.file);
          if (res && res.url) content = '[FILE]:' + res.url + '|' + att.name + '|' + att.size;
        }
        if (content) {
          appendMessage('user', content, chatState.senderAgentId ? t('chat.sender.agent') : t('chat.sender.me'), null, new Date().toISOString(), false, chatState);
          await api.sendMessage({
            conversation_id: chatState.conversationId,
            agent_id: chatState.agentId,
            content: content,
            sender_agent_id: chatState.senderAgentId,
            mode: chatState.mode
          });
        }
      } catch (e) {
        alert(t('chat.upload_failed') + ' / Failed: ' + (e.message || ''));
      }
    }
  }

  let text = input.value.trim();
  if (!text) {
    updateSendButtonVisibility();
    return;
  }

  if (/^(重试|再试一次|换方案)$/.test(text) && window.__sasesLastFailedText) {
    const _retryText = window.__sasesLastFailedText;
    const _alt = text === '换方案';
    window.__sasesLastFailedText = null;
    input.value = _alt ? (_retryText + '\n（请换一种方法，不要重复刚才的步骤）') : _retryText;
    return sendMessage();
  }

  if (chatState.agentId === '__main_agi__' && /^(反馈列表|待处理反馈)$/.test(text)) {
    try {
      const r = await fetch('/agi/feedback/inbox?limit=20', {
        headers: { 'Authorization': 'Bearer ' + (localStorage.getItem('sases_token') || '') }
      });
      const d = await r.json().catch(() => ({}));
      const items = d.items || [];
      const lines = items.length ? items.map(x =>
        '- [' + (x.severity || 'P2') + '] ' + (x.title || '反馈') +
        (x.body ? '：' + String(x.body).slice(0, 80) : '')
      ).join('\n') : '暂无未处理反馈';
      appendMessage('assistant', '待处理反馈：\n' + lines, 'AI', null, new Date().toISOString(), false, chatState);
    } catch (e) {
      appendMessage('assistant', '反馈列表读取失败：' + (e.message || ''), 'AI', null, new Date().toISOString(), false, chatState);
    }
    input.value = '';
    updateSendButtonVisibility();
    return;
  }

  if (chatState.agentId === '__main_agi__' && /^(审批统计|审批数据)$/.test(text)) {
    try {
      const r = await fetch('/supervisor/approvals/stats', {
        headers: { 'Authorization': 'Bearer ' + (localStorage.getItem('sases_token') || '') }
      });
      const d = await r.json().catch(() => ({}));
      const b = d.by_decision || {};
      const lines = ['允许 ' + (b.allow || 0) + ' 次', '拒绝 ' + (b.deny || 0) + ' 次'];
      const reasons = d.top_reasons || [];
      if (reasons.length) lines.push('常见拒绝原因：' + reasons.map(x => x.reason + ' ×' + x.count).join('；'));
      appendMessage('assistant', '审批统计：\n' + lines.join('\n'), 'AI', null, new Date().toISOString(), false, chatState);
    } catch (e) {
      appendMessage('assistant', '审批统计读取失败：' + (e.message || ''), 'AI', null, new Date().toISOString(), false, chatState);
    }
    input.value = '';
    updateSendButtonVisibility();
    return;
  }

  if (chatState.agentId === '__main_agi__' && /^(审批历史|审批记录)$/.test(text)) {
    try {
      const r = await fetch('/supervisor/approvals/history?limit=10', {
        headers: { 'Authorization': 'Bearer ' + (localStorage.getItem('sases_token') || '') }
      });
      const d = await r.json().catch(() => ({}));
      const items = d.items || [];
      const lines = items.length ? items.map(x =>
        '- #' + x.run_id + ' ' + (x.tool_id || 'tool') + ' ' +
        (x.decision === 'allow' ? '允许' : '拒绝') +
        (x.reason ? '（' + String(x.reason).slice(0, 80) + '）' : '')
      ).join('\n') : '暂无审批记录';
      appendMessage('assistant', '审批历史：\n' + lines, 'AI', null, new Date().toISOString(), false, chatState);
    } catch (e) {
      appendMessage('assistant', '审批历史读取失败：' + (e.message || ''), 'AI', null, new Date().toISOString(), false, chatState);
    }
    input.value = '';
    updateSendButtonVisibility();
    return;
  }

  const _approval = window.__sasesApprovalPrompt;
  const _denyMatch = text.match(/^(拒绝|取消)(?:[:：\s]+(.*))?$/);
  if (_approval && (/^(允许|同意|批准)$/.test(text) || _denyMatch)) {
    const decision = _denyMatch ? 'deny' : 'allow';
    const reason = _denyMatch && _denyMatch[2] ? _denyMatch[2] : '';
    try {
      const ok = await window.__sasesDecideApproval(decision, reason);
      if (ok) {
        input.value = '';
        updateSendButtonVisibility();
        return;
      }
    } catch (e) {}
  }

  if (!window.__sasesClarifyBypass && needsClarify(text)) {
    showClarifyCard(text, (answer) => {
      input.value = text + ' ' + answer;
      window.__sasesClarifyBypass = true;
      Promise.resolve(sendMessage()).finally(() => { window.__sasesClarifyBypass = false; });
    });
    return;
  }

  const tempId = 'temp-' + Date.now();
  appendMessage('user', text, chatState.senderAgentId ? t('chat.sender.agent') : t('chat.sender.me'), tempId, new Date().toISOString(), true, chatState);
  input.value = '';
  updateSendButtonVisibility();
  const _workingCard = showWorkingCard(text, async (steerText) => {
    if (!chatState.conversationId) return;
    try {
      const token = localStorage.getItem('sases_token') || '';
      await fetch('/messages/steer', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
        body: JSON.stringify({ conversation_id: chatState.conversationId, content: steerText })
      });
      _workingCard.steerSent();
    } catch (e) {}
  });
  let _workingFailed = false;
  const _progressTimer = setInterval(async () => {
    if (!chatState.conversationId) return;
    try {
      const token = localStorage.getItem('sases_token') || '';
      const res = await fetch('/messages/progress?conversation_id=' + encodeURIComponent(chatState.conversationId), {
        headers: { Authorization: 'Bearer ' + token }
      });
      if (res.ok) _workingCard.update(await res.json());
    } catch (e) {}
  }, 1200);

  if (chatState.agentId === '__main_agi__' && !chatState.conversationId) {
    try {
      const token = localStorage.getItem('sases_token') || '';
      const resp = await fetch('/agi/operator/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token },
        body: JSON.stringify({ text, conversation_id: chatState.conversationId || null,
          history: Array.from(document.querySelectorAll('#chat-messages .message.user'))
            .slice(-8).map(el => (el.innerText || '').trim()).filter(Boolean) })
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok && resp.status === 503) {
        // Standalone clients have no external main-agi observer at :8099.
        // Fall back to the local agent loop through the normal message path.
        let cid = chatState.conversationId;
        if (!cid) {
          const cr = await fetch('/messages/conversations', {
            method: 'POST', headers: {'Content-Type':'application/json','Authorization':'Bearer '+token},
            body: JSON.stringify({agent_id:'__main_agi__', title:'新会话'})
          });
          const cd = await cr.json().catch(() => ({}));
          cid = cd.conversation_id;
          chatState.conversationId = cid;
        }
        const lr = await fetch('/messages/send', {
          method: 'POST', headers: {'Content-Type':'application/json','Authorization':'Bearer '+token},
          body: JSON.stringify({conversation_id:cid, agent_id:'__main_agi__', content:text})
        });
        const ld = await lr.json().catch(() => ({}));
        if (!lr.ok) throw new Error(ld.detail || ('HTTP ' + lr.status));
        updateMessageStatus(tempId, 'sent');
        const reply = ld.assistant_reply || ld.markdown || ld.detail || t('chat.empty_reply');
        appendMessage('assistant', reply, '主 AGI', null, new Date().toISOString(), false, chatState);
        maybeSpeak(reply);
        return;
      }
      if (!resp.ok) throw new Error(data.detail || ('HTTP ' + resp.status));
      try { window.reportSasesEvent && window.reportSasesEvent('main_agi_ask_ok', ''); } catch (e) {}
      updateMessageStatus(tempId, 'sent');
      appendMessage('assistant', data.markdown || data.detail || t('chat.empty_reply'), '主 AGI', null, new Date().toISOString(), false, chatState);
      maybeSpeak(data.markdown || data.detail || '');
      setTimeout(() => { try { window.loadAgiApprovals && window.loadAgiApprovals(); window.refreshChildWindow && window.refreshChildWindow(); } catch (e) {} }, 300);
    } catch (e) {
      try { window.reportSasesEvent && window.reportSasesEvent('main_agi_ask_failed', e.message || String(e)); } catch (err) {}
      updateMessageStatus(tempId, 'failed');
      appendMessage('assistant', '主 AGI 暂时不可用：' + (e.message || e), '主 AGI', null, new Date().toISOString(), false, chatState);
    }
    return;
  }

  try {
    // [A2A 物理切除] 移除了强行调本地接口的死代码


    if (!chatState.agentId) {
      try {
        const _d = await api.listMyAgents();
        const _agents = (_d.agents || []).filter(a => !a.is_virtual);
        const _pick = _agents[0] || (_d.agents || [])[0];
        if (_pick && _pick.agent_id) {
          chatState.agentId = _pick.agent_id;
          chatState.baseAgentId = _pick.agent_id;
          chatState.agentType = _pick.type || 'api';
        }
      } catch (e) {}
    }
    let _maxSteps = null;
    try { _maxSteps = getParamMaxSteps(); } catch (e) {}
    const _q = chatState.pendingQuote || '';
    const _qm = chatState.pendingQuoteMeta || {};
    const _sendText = _q ? ('[[QUOTE|' + (_qm.messageId || '') + '|' + (_qm.sender || '') + ']]' + _q + '[[/QUOTE]]\n' + text) : text;
    if (_q) {
      chatState.pendingQuote = null;
      chatState.pendingQuoteMeta = null;
      try { hideQuoteBar(); } catch (e) {}
    }
    const _env = (window.ChatEnvelope && window.ChatEnvelope.normalize)
      ? window.ChatEnvelope.normalize({ role: 'user', content: _sendText, agent_id: chatState.agentId })
      : { content: _sendText, agent_id: chatState.agentId };
    const _payload = {
      conversation_id: chatState.conversationId,
      agent_id: _env.agent_id,
      content: _env.content,
      sender_agent_id: chatState.senderAgentId,
      mode: chatState.mode,
      max_steps: _maxSteps,
      agent_mode: (typeof getAgentMode === 'function' ? getAgentMode() : 'auto'),
      enabled_api_ids: (window.currentSessionAPIs && window.currentSessionAPIs.length ? window.currentSessionAPIs : null),
      enabled_tool_ids: (window.currentSessionTools && window.currentSessionTools.length ? window.currentSessionTools : null),
      enabled_skill_ids: (window.currentSessionSkills && window.currentSessionSkills.length ? window.currentSessionSkills : null),
      enabled_mcp_ids: (window.currentSessionMCP && window.currentSessionMCP.length ? window.currentSessionMCP : null),
      permissions: (function () {
        try { return JSON.parse(localStorage.getItem('sases_perms_v1') || '{}'); } catch (e) { return {}; }
      })(),
      background: localStorage.getItem('sases_exec_mode') === 'background',
      multi_agent: localStorage.getItem('sases_exec_mode') === 'multi',
      subagent_agent_id: localStorage.getItem('sases_subagent_agent_id') || null,
      quote_content: _q || null,
      references: _q ? [{ id: (_qm && _qm.messageId) || '', type: 'text', title: _q }] : []
    };
    let data = null, _streamed = false;
    try { window._showStopBtn && window._showStopBtn('conv'); } catch (e) {}
    if (chatState.conversationId && localStorage.getItem('sases_chat_protocol') === 'events') {
      data = await promptSendMessage(_payload);
      _streamed = false;
    } else if (chatState.conversationId && localStorage.getItem('sases_stream') !== '0') {
      try {
        const _sr = await streamSendMessage(_payload, chatState);
        data = _sr.data;
        _streamed = _sr.streamed;
        if (!data) throw new Error('empty stream');
      } catch (e) {
        console.warn('[chat] stream failed, fallback to send', e);
        data = await api.sendMessage(_payload);
      }
    } else {
      data = await api.sendMessage(_payload);
    }
    try { window._hideStopBtn && window._hideStopBtn(); } catch (e) {}
    setTimeout(() => { try { window.loadAgiApprovals && window.loadAgiApprovals(); } catch (e) {} }, 300);
    setTimeout(() => { try { refreshQueue(chatState.conversationId); } catch (e) {} }, 500);

    if (chatState.pendingQuote) {
      chatState.pendingQuote = null;
      chatState.pendingQuoteMeta = null;
      try { hideQuoteBar(); } catch (e) {}
    }

    if (!chatState.conversationId) {
      chatState.conversationId = data.conversation_id;
    }

    // v0.38.0: 记录写入 / 记录写入 HLC，供读己之写检查
    try {
      if (data.write_hlc && data.conversation_id) {
        sessionStorage.setItem('last_write_hlc_' + data.conversation_id, data.write_hlc);
      }
    } catch (e) {}

    updateMessageStatus(tempId, 'sent');
    if (data.background) {
      appendMessage('assistant', t('chat.bg_task_submitted').replace('{run}', data.run_id), 'AI', null, new Date().toISOString(), false, chatState);
      return;
    }
    const _is_swarm_task = !!(data.swarm && data.task_id);
    if (!_is_swarm_task && !_streamed && data.assistant_reply && String(data.assistant_reply).trim() !== String(text).trim()) {
      appendMessage('assistant', data.assistant_reply, 'AI', null, new Date().toISOString(), false, chatState);
      maybeSpeak(data.assistant_reply);
      if (data.project_sources && data.project_sources.length) showSourceCard(data.project_sources);
    }

    if (data.proposed_run_id) {
      showProposedRunCard(data.proposed_run_id);
    }

    // ========== 草稿模式：渲染可编辑任务 / Task编辑器 / 草稿模式：渲染可编辑任务 / Task编辑器 ==========
    if (data.swarm && data.swarm_status === 'draft' && data.task_id) {
      const steps = data.steps || [];
      showTaskDraftEditor(data.task_id, steps);
    }
    // ========== 普通蜂群任务 / Task：显示操作按钮 / 普通蜂群任务 / Task：显示操作按钮 ==========
    else if (data.swarm && data.task_id) {
      showSwarmActionButtons(data.task_id, text, data.swarm_status);
      _showStopBtn(data.task_id);
    }

    _broadcastChatChanged(chatState.conversationId);
    if (typeof window.onboarding?.report === 'function') {
      window.onboarding.report('send_message');
    }
  } catch (err) {
    updateMessageStatus(tempId, 'failed');
    _workingFailed = true;
    window.__sasesLastFailedText = text;
    if (_workingCard) _workingCard.fail();
    showFailureCard(text, () => {
      input.value = text;
      window.__sasesPlanBypass = true;
      Promise.resolve(sendMessage()).finally(() => { window.__sasesPlanBypass = false; });
    });
  } finally {
    clearInterval(_progressTimer);
    if (!_workingFailed && _workingCard) _workingCard.done();
  }
}

// ========== 草稿任务 / Task编辑器 / 草稿任务 / Task编辑器 ==========
function handleBack() {
  if (window.currentGroupChat) {
    closeGroupChat();
    window.currentGroupChat = false;
  } else {
    closeChatWindow();
  }
}

function updateSendButtonVisibility() {
  const input=document.getElementById('chat-input');
  const sendBtn=document.getElementById('send-btn');
  const plusBtn=document.getElementById('input-plus-btn');
  if(!input||!sendBtn||!plusBtn) return;
  const hasText=input.value.trim().length>0;
  const hasAttach=window.chatState&&Array.isArray(window.chatState.pendingAttachments)&&window.chatState.pendingAttachments.length>0;
  if(hasText||hasAttach){sendBtn.style.display='block';plusBtn.style.display='none';}
  else{sendBtn.style.display='none';plusBtn.style.display='block';}
}

window.updateSendButtonVisibility = updateSendButtonVisibility;
window.sendMessage = sendMessage;

window.__sasesClearAttachment = function() {
  if (window.chatState) window.chatState.pendingAttachments = [];
  const el = document.getElementById('attachment-preview');
  if (el) { el.style.display = 'none'; el.innerHTML = ''; }
  if (window.updateSendButtonVisibility) window.updateSendButtonVisibility();
};

window.__sasesUploadFile = async (file) => {
  if (!file) return;
  if (!chatState.conversationId) {
    alert(t('chat.need_conversation'));
    return;
  }
  try {
    const res = await api.uploadFile(file);
    if (!res || !res.url) {
      alert(t('chat.upload_failed'));
      return;
    }
    const _content = '[FILE]:' + res.url + '|' + (file.name || 'file') + '|' + (file.size || 0);
    appendMessage('user', _content, chatState.senderAgentId ? t('chat.sender.agent') : t('chat.sender.me'), null, new Date().toISOString(), false, chatState);
    await api.sendMessage({
      conversation_id: chatState.conversationId,
      agent_id: chatState.agentId,
      content: _content,
      sender_agent_id: chatState.senderAgentId,
      mode: chatState.mode
    });
  } catch (e) {
    alert(t('chat.upload_failed') + '：' + (e.message || t('chat.unknown_error')));
  }
};

window.__sasesUploadImage = async (file) => {
  if (!file) return;
  if (!chatState.conversationId) {
    alert(t('chat.need_conversation'));
    return;
  }
  try {
    const res = await api.uploadImage(file);
    if (!res || !res.url) {
      alert(t('chat.upload_failed'));
      return;
    }
    await api.sendMessage({
      conversation_id: chatState.conversationId,
      agent_id: chatState.agentId,
      content: '[IMAGE]:' + res.url,
      sender_agent_id: chatState.senderAgentId,
      mode: chatState.mode
    });
    await loadMessages(chatState.conversationId);
  } catch (e) {
    alert(t('chat.upload_failed') + '：' + (e.message || t('chat.unknown_error')));
  }
};

function toggleVoiceMode() {
  const input = document.getElementById('chat-input');
  const toggleBtn = document.getElementById('toggle-voice-btn');
  if (!input || !toggleBtn) return;

  chatState.voiceMode = !chatState.voiceMode;
  if (!chatState.voiceMode) {
    stopVoiceInput();
    try { localStorage.removeItem('sases_voice_output'); } catch (e) {}
    toggleBtn.textContent = '🎤';
    updateInputPlaceholder();
    return;
  }
  if (!voiceSupported()) {
    chatState.voiceMode = false;
    alert('当前浏览器不支持语音识别');
    return;
  }
  try { localStorage.setItem('sases_voice_output', '1'); } catch (e) {}
  toggleBtn.textContent = '⏹';
  input.placeholder = '正在听…';
  const started = startVoiceInput(
    (text) => { input.value = text; },
    (text) => {
      input.value = text;
      chatState.voiceMode = false;
      toggleBtn.textContent = '🎤';
      updateInputPlaceholder();
      sendMessage();
    },
    (err) => {
      chatState.voiceMode = false;
      toggleBtn.textContent = '🎤';
      updateInputPlaceholder();
      console.warn('[voice]', err);
    },
  );
  if (!started) {
    chatState.voiceMode = false;
    toggleBtn.textContent = '🎤';
  }
}

function maybeSpeak(text) {
  try {
    if (localStorage.getItem('sases_voice_output') !== '1') return;
    const clean = String(text || '').replace(/[#>*`]/g, '').slice(0, 500);
    if (clean.trim()) speakText(clean);
  } catch (e) {}
}

function updateInputPlaceholder() {
  const input = document.getElementById('chat-input');
  if (!input) return;
  if (chatState.mode === 'normal') {
    input.placeholder = t('chat.placeholder.message');
  } else if (chatState.mode === 'free') {
    input.placeholder = t('chat.placeholder.command_or_task');
  } else {
    input.placeholder = t('chat.placeholder.message');
  }
}

export function openChatWindow(conversationId, chatName, agentId = null, agentType = 'my', isFriendChat = 0, friendMode = 'normal', targetUserId = null) {
  chatState.conversationId = conversationId ? parseInt(conversationId) : null;
  try { _chatView.mount(chatState.conversationId); } catch (e) {}
  chatState.agentId = agentId;
  chatState.baseAgentId = agentId;
  chatState.agentType = agentType;
  chatState.targetUserId = targetUserId;
  if (isFriendChat === 1 && targetUserId) {
    localStorage.setItem('sases_current_target_uid', targetUserId);
  }
  chatState.senderAgentId = (isFriendChat === 1) ? null : (localStorage.getItem('sases_sender_agent_id') || null);
  chatState.friendMode = 'normal';
  chatState.pendingQuote = null;
  chatState.lastMessageTime = null;
  chatState.offset = 0;
  chatState.loadingMore = false;
  chatState.hasMore = true;
  
  // 强制清空 DOM，防止上一个会话残留
  const _msgBoxClear = document.getElementById('chat-messages');
  if (_msgBoxClear) _msgBoxClear.innerHTML = '';
  chatState._lastMsgId = null;
  chatState._seenMsgIds = new Set();

  updateModeText();
  updateInputPlaceholder();
  updateIdentityButton(chatState);
  try {
    const _modeBtn = document.getElementById('mode-btn');
    if (_modeBtn) _modeBtn.style.display = 'none';
    // Keep the robot/model-switch button visible next to the send button.
    // Hiding it removed the only agent/model switch entry on local clients.
  } catch (e) {}
  try { initParamBar(); } catch (e) { console.warn('[chat] param_bar 初始化失败 / Failed', e); }

  const titleEl = document.getElementById('chat-window-title');
  // ====== 好友 / Friend模式按钮 ======
  const topBar = document.querySelector('.top-actions') || document.querySelector('.top-bar');
  const oldBtn = document.getElementById('friend-mode-btn');
  if (oldBtn) oldBtn.remove();

  if (isFriendChat === 1 && topBar) {
    const btn = document.createElement('button');
    btn.id = 'friend-mode-btn';
    btn.style.cssText = 'margin-right: 8px; padding: 4px 8px; font-size: 12px; border-radius: 4px; border: none; color: #fff; cursor: pointer; background: ' + (friendMode === 'free' ? '#ff9500' : '#007aff') + ';';
    btn.textContent = friendMode === 'free' ? t('chat.mode.free') : t('chat.mode.normal');
    
    btn.onclick = async () => {
      const nextMode = friendMode === 'free' ? 'normal' : 'free';
      try {
        const token = localStorage.getItem('sases_token');
        console.log('[切换模式] 发送请求', targetUserId, nextMode);
        const res = await fetch('/agents/friend-mode', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': 'Bearer ' + token
          },
          body: JSON.stringify({ conversation_id: conversationId, mode: nextMode })
        });
        
        if (res.ok) {
          friendMode = nextMode;
          btn.textContent = friendMode === 'free' ? t('chat.mode.free') : t('chat.mode.normal');
          btn.style.background = friendMode === 'free' ? '#ff9500' : '#007aff';
          alert(t('chat.mode.switched') + (nextMode === 'free' ? t('chat.mode.free') : t('chat.mode.normal')));
          if (window.loadConversations) window.loadConversations(); // 强制刷新左侧列表
        } else {
          const errData = await res.json();
          alert(t('chat.mode.switch_failed') + (errData.detail || t('chat.unknown_error')));
        }
      } catch (err) {
        console.error('[切换模式] 报错:', err);
        alert(t('chat.switch_failed'));
      }
    };
    
    topBar.insertBefore(btn, topBar.firstChild);
  }

  if (titleEl) titleEl.textContent = chatName || t('chat.session');
  refreshChatMeta(agentId, isFriendChat);

  // 如果是新建会话（ / 如果是新建会话（conversationId为空），清空聊天框历史
  if (!conversationId) {
    const msgBox = document.getElementById('chat-messages');
    if (msgBox) msgBox.innerHTML = '';
  }
  document.getElementById('view-chat-window').style.display = 'flex';
  document.querySelector('.bottom-nav').style.display = 'none';
  document.querySelector('.top-bar').style.display = 'none';

  const infoBtn = document.getElementById('chat-info-btn');
  const groupSettingsBtn = document.getElementById('group-settings-btn');
  const modeBtn = document.getElementById('chat-mode-btn');
  if (infoBtn) infoBtn.style.display = window.currentGroupChat ? 'none' : 'block';
  if (groupSettingsBtn) groupSettingsBtn.style.display = window.currentGroupChat ? 'block' : 'none';
  if (modeBtn) {
    modeBtn.style.display = 'block';
    modeBtn.onclick = openModeMenu;
  }

  const input = document.getElementById('chat-input');
  if (input) {
    input.style.display = 'block';
    input.value = '';
    if (!input._sasesPasteBound) {
      input._sasesPasteBound = true;
      input.addEventListener('paste', (e) => {
        const items = e.clipboardData && e.clipboardData.items;
        if (!items) return;
        let hasFile = false;
        for (const item of items) {
          if (item.kind === 'file') {
            const f = item.getAsFile();
            if (f && f.type && f.type.indexOf('image/') === 0) {
              hasFile = true;
              window.chatState = window.chatState || {};
              window.chatState.pendingAttachments = window.chatState.pendingAttachments || [];
              window.chatState.pendingAttachments.push({ type: 'image', file: f, name: f.name || ('paste-' + Date.now() + '.png'), size: f.size });
            }
          }
        }
        if (hasFile) {
          e.preventDefault();
          import('./chat_ui.js').then(m => m.renderAttachmentPreview(window.chatState.pendingAttachments));
        }
      });
    }
  }
  const toggleBtn = document.getElementById('toggle-voice-btn');
  if (toggleBtn) toggleBtn.textContent = '🎤';
  chatState.voiceMode = false;

  updateSendButtonVisibility();
  hideQuoteBar();
  closeChatPlusPanel();
  const _stopBtn = document.getElementById('stop-btn');
  if (_stopBtn && !_stopBtn._sasesStopBound) {
    _stopBtn._sasesStopBound = true;
    _stopBtn.onclick = _stopCurrentTask;
  }
  _hideStopBtn();

  const messagesContainer = document.getElementById('chat-messages');
  if (messagesContainer) {
    messagesContainer.innerHTML = '';
    const guideSlot = document.getElementById('chat-guide-slot');
    if (guideSlot) guideSlot.innerHTML = '';
    if (!localStorage.getItem('sases_free_mode_guide_dismissed')) {
      const _agentId = chatState.agentId || '';
      const _isSases = _agentId.startsWith('sases_assistant');
      showFreeModeGuide(messagesContainer, _isSases);
    }
  }

  try {
    localStorage.setItem('sases_active_chat', JSON.stringify({
      conversationId: chatState.conversationId || null,
      chatName: chatName || '',
      agentId: chatState.baseAgentId || chatState.agentId || null,
      agentType: chatState.agentType || 'my',
      isFriendChat: isFriendChat || 0,
      friendMode: friendMode || 'normal',
      targetUserId: targetUserId || null
    }));
  } catch (e) {}
  if (chatState.conversationId) {
    loadMessages(chatState.conversationId).catch(() => {});
    setTimeout(() => { try { resumeActiveTurn(chatState.conversationId); } catch (e) {} }, 1200);
  } else if (chatState.agentId) {
    // 我的智能体入口：强制开启新会话，不再反查旧会话（修复串台）
    chatState.conversationId = null;
  }
}

export function closeChatWindow() {
  try { localStorage.removeItem('sases_active_chat'); } catch (e) {}
  chatState.conversationId = null;
  chatState.agentId = null;
  chatState.agentType = 'my';
  chatState.senderAgentId = null;
  chatState.friendMode = 'normal';
  chatState.pendingQuote = null;
  chatState.lastMessageTime = null;
  chatState.offset = 0;
  chatState.loadingMore = false;
  chatState.hasMore = true;

  document.getElementById('view-chat-window').style.display = 'none';
  document.querySelector('.bottom-nav').style.display = 'flex';
  document.querySelector('.top-bar').style.display = 'flex';
  const infoBtn = document.getElementById('chat-info-btn');
  if (infoBtn) infoBtn.style.display = 'none';
  const groupSettingsBtn = document.getElementById('group-settings-btn');
  if (groupSettingsBtn) groupSettingsBtn.style.display = 'none';
  const modeBtn = document.getElementById('chat-mode-btn');
  if (modeBtn) modeBtn.style.display = 'none';
  hideQuoteBar();
  closeChatPlusPanel();
  _hideStopBtn();
}

function updateModeText() {
  const modeTextEl = document.getElementById('chat-mode-text');
  if (!modeTextEl) return;
  const modeMap = {
    'free': t('chat.mode.free'),
    'normal': t('chat.mode.normal')
  };
  modeTextEl.textContent = modeMap[chatState.mode] || chatState.mode;
}

function openModeMenu() {
  const menu = document.getElementById('mode-menu');
  const content = document.getElementById('mode-menu-content');
  if (!menu || !content) return;

  content.innerHTML = `
    <div class="plus-menu-item mode-item ${chatState.mode === 'normal' ? 'active-mode' : ''}" data-mode="normal">
      <span class="plus-menu-label">${t('chat.mode.normal')}</span>
      <span class="plus-menu-desc" style="font-size:12px;color:#888;">${t('chat.mode.normal_desc')}</span>
    </div>
    <div class="plus-menu-item mode-item ${chatState.mode === 'free' ? 'active-mode' : ''}" data-mode="free">
      <span class="plus-menu-label">${t('chat.mode.free')}</span>
      <span class="plus-menu-desc" style="font-size:12px;color:#888;">${t('chat.mode.free_desc')}</span>
    </div>
  `;

  const modeBtn = document.getElementById('chat-mode-btn');
  if (modeBtn) {
    const rect = modeBtn.getBoundingClientRect();
    content.style.left = rect.left + 'px';
    content.style.top = (rect.bottom + 5) + 'px';
    content.style.position = 'fixed';
  }

  menu.style.display = 'block';
  document.getElementById('mode-menu-overlay').onclick = closeModeMenu;

  content.querySelectorAll('.mode-item').forEach(el => {
    el.addEventListener('click', () => {
      chatState.mode = el.dataset.mode;
      updateModeText();
      updateInputPlaceholder();
      closeModeMenu();
    });
  });
}

function closeModeMenu() {
  document.getElementById('mode-menu').style.display = 'none';
}

async function loadMessages(conversationId, force = false) {
  chatState.offset = 0;
  chatState.hasMore = true;
  const container = document.getElementById('chat-messages');
  if (!container) return;
  // 检查是否有新消息 / Message：无新消息 / Message则跳过重建
  try {
    const _check = await api.getConversationMessages(conversationId, 1, 0);
    const _latest = (_check.messages && _check.messages[0]) ? _check.messages[0].id : null;
    if (!force && _latest && _latest === chatState._lastMsgId) {
      container.style.visibility = 'visible';
      return;
    }
    chatState._lastMsgId = _latest;
  } catch (e) { /* 检查失败 / Failed则继续走原逻辑 */ }
  container.style.visibility = 'hidden';
  container.innerHTML = '';
  try {
    const data = await api.getConversationMessages(conversationId, PAGE_SIZE, 0);
    const messages = data.messages || [];
    if (messages.length < PAGE_SIZE) {
      chatState.hasMore = false;
    }

    // v0.38.0: 读己之写检查 —— 本地最新消息 / Message HLC 落后于写入 HLC 时自动重载一次
    try {
      const _lastWrite = sessionStorage.getItem('last_write_hlc_' + conversationId);
      if (_lastWrite && messages.length > 0) {
        const _latest = messages[messages.length - 1];
        const _latestHlc = _latest && _latest.hlc_ts;
        if (_latestHlc && _latestHlc < _lastWrite && !chatState._rywRetried) {
          chatState._rywRetried = true;
          console.warn('[读己之写] 最新消息 / Message HLC 落后于本地写入，1 秒后重载');
          setTimeout(() => {
            chatState._rywRetried = false;
            loadMessages(conversationId, true);
          }, 1000);
          return;
        }
        // 已追上，清除标记 / 已追上，清除标记
        chatState._rywRetried = false;
      }
    } catch (e) {}
    
    chatState._bulkLoading = true;
    chatState._seenMsgIds = new Set();
    messages.forEach(msg => {
      if (msg.id) chatState._seenMsgIds.add(msg.id);
      if (msg.sender_avatar_url) {
        window.__sasesSenderAvatars = window.__sasesSenderAvatars || {};
        window.__sasesSenderAvatars[msg.sender_name] = msg.sender_avatar_url;
      }
      appendMessage(msg.sender, msg.content, msg.sender_name, msg.id, msg.created_at, false, chatState);
    });
    chatState._bulkLoading = false;
    chatState.offset = messages.length;
    container.scrollTop = container.scrollHeight;
    const _imgs = container.querySelectorAll('img');
    const _scrollBottom = () => { container.scrollTop = container.scrollHeight; };
    const _done = () => {
      _scrollBottom();
      requestAnimationFrame(_scrollBottom);
      setTimeout(_scrollBottom, 50);
      setTimeout(_scrollBottom, 200);
      container.style.visibility = 'visible';
    };
    if (_imgs.length === 0) {
      requestAnimationFrame(_done);
    } else {
      let _pending = _imgs.length;
      const _tick = () => { if (--_pending <= 0) _done(); };
      _imgs.forEach(img => { if (img.complete) _tick(); else { img.addEventListener('load', _tick); img.addEventListener('error', _tick); } });
      setTimeout(_done, 400);
    }
  } catch (err) {
    container.style.visibility = 'visible';
    appendMessage('assistant', `${t('chat.load_history_failed')}：${err.message}`, 'AI', null, new Date().toISOString(), false, chatState);
  }
}

async function handleScroll() {
  const container = document.getElementById('chat-messages');
  if (!container) return;
  if (container.scrollTop <= 30 && chatState.hasMore && !chatState.loadingMore && chatState.conversationId) {
    chatState.loadingMore = true;
    try {
      const data = await api.getConversationMessages(chatState.conversationId, PAGE_SIZE, chatState.offset);
      const olderMessages = data.messages || [];
      if (olderMessages.length < PAGE_SIZE) {
        chatState.hasMore = false;
      }
      if (olderMessages.length > 0) {
        const prevScrollHeight = container.scrollHeight;
        for (let i = olderMessages.length - 1; i >= 0; i--) {
          const msg = olderMessages[i];
          const wrapper = createMessageElement(msg.sender, msg.content, msg.sender_name, msg.id, msg.created_at, false, true, chatState, msg.msg_type, msg.attachments, msg.references);
          container.insertBefore(wrapper, container.firstChild);
        }
        container.scrollTop = container.scrollHeight - prevScrollHeight;
      }
      chatState.offset += olderMessages.length;
    } catch (e) {
      console.error(t('chat.load_more_failed'), e);
    } finally {
      chatState.loadingMore = false;
    }
  }
}

window.addEventListener('sases_new_message', (e) => {
  const d = e.detail || {};
  // 忽略 / ignore用户自己发的消息 / Message（本地已渲染）
  if (d.sender === 'user') return;
    if (d.sender === 'friend') {
      // 修复：即使 / 修复：即使 message_id 为空也能触发渲染，且只要在聊天页就追加
      if (chatState.conversationId && d.conversation_id && String(chatState.conversationId) === String(d.conversation_id)) {
        if (d.proposed_run_id) {
            // 如果带有黄卡 ID，直接渲染黄卡
            if (typeof showProposedRunCard === 'function') {
                showProposedRunCard(d.proposed_run_id);
            }
        } else {
            // 普通消息渲染
            const _box = document.getElementById('chat-messages');
            if (_box) {
              const _wrapper = createMessageElement('friend', d.content, t('chat.friend'), d.message_id, new Date().toISOString(), false, false, chatState);
              _box.appendChild(_wrapper);
            }
        }
        if (typeof scrollToBottom === 'function') scrollToBottom();
      }
      return;
    }
  const _cid = d.conversation_id;
  if (_cid && chatState.conversationId && String(_cid) !== String(chatState.conversationId)) return;
  // 收到最终结果（非协议消息 / Message）时，自动移除任务 / Task按钮卡片
  const _content_ws = (d.content || '').trim();
  if (_content_ws) {
    document.querySelectorAll('[id^="swarm-actions-"]').forEach(el => el.remove());
  }
  const _content = (d.content || '').trim();
  if (!_content) return;
  const _proto = ['[TASK]:', '[STEP_DONE]:', '[RETRY_TASK]:', '[TASK_DRAFT]:', '[SUPERVISOR_PROGRESS]:'];
  if (_proto.some(p => _content.startsWith(p))) return;
  // 去重 / 去重
  if (d.message_id) {
    if (!chatState._seenMsgIds) chatState._seenMsgIds = new Set();
    if (chatState._seenMsgIds.has(d.message_id)) return;
    chatState._seenMsgIds.add(d.message_id);
  }
  let _display = _content;
  if (_display.startsWith('[SUMMARY]:')) {
    _display = _display.slice(10);
    const _fbTid = (window.chatState && window.chatState.currentTaskId) || null;
    try { _hideStopBtn(); } catch (e) {}
    if (_fbTid) {
      setTimeout(() => {
        try { _renderFeedbackBar(_fbTid, window.chatState && window.chatState.conversationId); } catch (e) {}
      }, 300);
    }
  }
  if (typeof appendMessage === 'function') {
    if (d.sender_avatar_url) {
      window.__sasesSenderAvatars = window.__sasesSenderAvatars || {};
      window.__sasesSenderAvatars[d.sender_agent_id || 'AI'] = d.sender_avatar_url;
    }
    appendMessage(d.sender || 'assistant', _display, d.sender_agent_id || 'AI', d.message_id, d.created_at, false, chatState, d.msg_type || 'standard', d.attachments || null);
  }
});

function flushPendingAgiNotifications() {
  const rows = window.__pendingAgiNotifications || [];
  window.__pendingAgiNotifications = [];
  rows.forEach((row) => {
    try { appendMessage('assistant', row.message, '主 AGI', null, new Date().toISOString(), false, chatState); } catch (e) {}
  });
}

window.addEventListener('sases_agi_notification', (e) => {
  const row = e.detail || {};
  if (!row.message) return;
  if (chatState.agentId === '__main_agi__') {
    try { appendMessage('assistant', row.message, '主 AGI', null, new Date().toISOString(), false, chatState); } catch (err) {}
  } else {
    (window.__pendingAgiNotifications = window.__pendingAgiNotifications || []).push(row);
  }
});

export function restoreActiveChat() {
  try {
    const raw = localStorage.getItem('sases_active_chat');
    if (!raw) return false;
    const s = JSON.parse(raw);
    if (!s || (!s.conversationId && !s.agentId)) return false;
    openChatWindow(s.conversationId || null, s.chatName || '', s.agentId || null,
                   s.agentType || 'my', s.isFriendChat || 0, s.friendMode || 'normal',
                   s.targetUserId || null);
    return true;
  } catch (e) { return false; }
}

export function setPrimaryAgent(agentId, agentName) {
  try {
    if (!agentId) return;
    localStorage.setItem('sases_primary_agent_id', String(agentId));
    localStorage.setItem('sases_primary_agent_name', String(agentName || agentId));
    const token = localStorage.getItem('sases_token') || sessionStorage.getItem('sases_token');
    if (token) {
      fetch('/agents/' + encodeURIComponent(agentId) + '/primary', {
        method: 'POST', headers: {'Authorization': 'Bearer ' + token}
      }).catch(() => {});
    }
    window.dispatchEvent(new CustomEvent('sases_primary_agent_changed', {detail:{agentId, agentName}}));
  } catch (e) {}
}

async function loadPrimaryAgent() {
  try {
    const token = localStorage.getItem('sases_token') || sessionStorage.getItem('sases_token');
    if (!token) return;
    const r = await fetch('/agents/primary', {headers: {'Authorization': 'Bearer ' + token}});
    if (!r.ok) return;
    const d = await r.json();
    if (d.primary_agent_id) {
      localStorage.setItem('sases_primary_agent_id', String(d.primary_agent_id));
      localStorage.setItem('sases_primary_agent_name', String(d.primary_agent_name || d.primary_agent_id));
    }
  } catch (e) {}
}
window.setPrimaryAgent = setPrimaryAgent;

function getPrimaryAgent() {
  try {
    return {id: localStorage.getItem('sases_primary_agent_id') || '',
            name: localStorage.getItem('sases_primary_agent_name') || ''};
  } catch (e) { return {id:'', name:''}; }
}

window.openMainAgiChat = openMainAgiChat;

export function openMainAgiChat() {
  const _primary = getPrimaryAgent();
  if (_primary.id) {
    openChatWindow(null, _primary.name || _primary.id, _primary.id, 'main_agi');
    return;
  }
  try { window.reportSasesEvent && window.reportSasesEvent('main_agi_open', ''); } catch (e) {}
  if (window.currentGroupChat) {
    try { closeGroupChat(); } catch (e) {}
  }
  openChatWindow(null, '主 AGI', '__main_agi__', 'main_agi');
  setTimeout(flushPendingAgiNotifications, 300);
}

export function initChat() {
  const sendBtn = document.getElementById('send-btn');
  const input = document.getElementById('chat-input');
  const backBtn = document.getElementById('chat-back-btn');
  const infoBtn = document.getElementById('chat-info-btn');
  const modeBtn = document.getElementById('chat-mode-btn');
  const toggleVoiceBtn = document.getElementById('toggle-voice-btn');
  const identityBtn = document.getElementById('identity-btn');
  const inputPlusBtn = document.getElementById('input-plus-btn');
  const messagesContainer = document.getElementById('chat-messages');

  if (!sendBtn || !input || !backBtn || !infoBtn || !modeBtn || chatState.initialized) return;
  chatState.initialized = true;
  setTimeout(loadPrimaryAgent, 0);

  sendBtn.addEventListener('click', handleSend);
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  });
  input.addEventListener('input', updateSendButtonVisibility);

  backBtn.addEventListener('click', handleBack);
  infoBtn.addEventListener('click', () => openChatInfo(chatState));
  toggleVoiceBtn.addEventListener('click', toggleVoiceMode);
  identityBtn.addEventListener('click', () => openIdentitySwitch(chatState, api));
  inputPlusBtn.onclick = toggleChatPlusPanel;

  if (messagesContainer) {
    messagesContainer.addEventListener('scroll', handleScroll);
    // v0.39.3: 监听消息 / Message区变化，自动 flush 挂起的反馈条
    if (!messagesContainer._sasesFeedbackObserver) {
      const _obs = new MutationObserver(() => {
        try { _tryFlushPendingFeedback(); } catch (e) {}
      });
      _obs.observe(messagesContainer, { childList: true });
      messagesContainer._sasesFeedbackObserver = _obs;
    }
  }

  updateSendButtonVisibility();
  updateIdentityButton(chatState);
  createContextMenu();

  if (!window.__sasesSelectionQuoteBound) {
    window.__sasesSelectionQuoteBound = true;
    document.addEventListener('mouseup', function () {
      var sel = window.getSelection();
      if (!sel || sel.isCollapsed) return;
      var text = String(sel.toString() || '').trim();
      if (!text) return;
      var node = sel.anchorNode && (sel.anchorNode.nodeType === 1 ? sel.anchorNode : sel.anchorNode.parentElement);
      if (!node || !node.closest || !node.closest('#chat-messages')) return;
      var range = sel.getRangeAt(0);
      var rect = range.getBoundingClientRect();
      var old = document.getElementById('__selection_quote__');
      if (old) old.remove();
      var b = document.createElement('button');
      b.id = '__selection_quote__';
      b.textContent = '引用';
      b.style.cssText = 'position:fixed;z-index:100001;background:#2f6fed;color:#fff;border:0;border-radius:8px;padding:6px 12px;font-size:13px;cursor:pointer;box-shadow:0 4px 14px rgba(0,0,0,.2)';
      b.style.left = Math.max(8, rect.left + rect.width / 2 - 28) + 'px';
      b.style.top = Math.max(8, rect.top - 38) + 'px';
      var applyQuote = function (e) {
        if (e) { e.preventDefault(); e.stopPropagation(); }
        chatState.pendingQuote = text;
        var _qm = node && node.closest ? node.closest('[data-message-id]') : null;
        chatState.pendingQuoteMeta = _qm ? {messageId: _qm.dataset.messageId || '', sender: _qm.dataset.senderName || ''} : {};
        try { showQuoteBar(text, chatState); } catch (err) {}
        try { var _inp = document.getElementById('chat-input'); if (_inp) _inp.focus(); } catch (err) {}
        b.remove();
      };
      b.onmousedown = applyQuote;
      b.onclick = applyQuote;
      document.body.appendChild(b);
      setTimeout(function () {
        var close = function (ev) { if (ev.target !== b) { b.remove(); document.removeEventListener('mousedown', close); } };
        document.addEventListener('mousedown', close);
      }, 0);
    });
  }
}

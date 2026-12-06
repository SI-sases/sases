// static/modules/chat_actions.js
// Chat action drafts: reply and execute share one confirm card.
import { t } from './i18n.js';

async function planAction(kind, payload) {
  const token = localStorage.getItem('sases_token') || '';
  const resp = await fetch('/chat/actions/plan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token },
    body: JSON.stringify({ kind, ...payload }),
  });
  if (!resp.ok) throw new Error('plan failed HTTP ' + resp.status);
  return resp.json();
}

function collectRecentMessages(limit = 5) {
  const container = document.getElementById('chat-messages');
  const rows = container ? Array.from(container.querySelectorAll('.message-row')).slice(-limit) : [];
  const out = [];
  for (const row of rows) {
    const bubble = row.querySelector('.message');
    const text = bubble ? String(bubble.textContent || '').trim() : '';
    if (text) out.push({ role: row.classList.contains('user') ? 'user' : 'assistant', content: text });
  }
  return out;
}

function closeCard() {
  const old = document.getElementById('chat-action-card');
  if (old) old.remove();
}

function applyToInput(text) {
  const input = document.getElementById('chat-input');
  if (!input) return;
  input.value = text;
  input.dispatchEvent(new Event('input', { bubbles: true }));
  input.focus();
  input.setSelectionRange(input.value.length, input.value.length);
  if (typeof window.updateSendButtonVisibility === 'function') window.updateSendButtonVisibility();
}

function showCard({ kind, title, text, regenerate }) {
  closeCard();
  const overlay = document.createElement('div');
  overlay.id = 'chat-action-card';
  overlay.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.35);z-index:10050;display:flex;align-items:center;justify-content:center;';
  const box = document.createElement('div');
  box.style.cssText = 'width:min(560px,92vw);background:#fff;border-radius:14px;padding:18px;box-shadow:0 12px 40px rgba(0,0,0,.25);';
  const h = document.createElement('div');
  h.textContent = title;
  h.style.cssText = 'font-size:16px;font-weight:700;margin-bottom:10px;';
  const ta = document.createElement('textarea');
  ta.value = text || '';
  ta.style.cssText = 'width:100%;min-height:140px;box-sizing:border-box;border:1px solid #dbe2ea;border-radius:10px;padding:10px;font:14px/1.6 system-ui;resize:vertical;';
  const hint = document.createElement('div');
  hint.textContent = kind === 'execute'
    ? '确认后只会填入输入框，不会自动执行；发送前请检查步骤和风险。'
    : '确认后只会填入输入框，不会自动发送。';
  hint.style.cssText = 'font-size:12px;color:#7a8797;margin:8px 0 12px;';
  const row = document.createElement('div');
  row.style.cssText = 'display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap;';
  const mk = (label, style, fn) => {
    const b = document.createElement('button');
    b.textContent = label;
    b.style.cssText = 'border:0;border-radius:9px;padding:8px 14px;cursor:pointer;font-size:14px;' + style;
    b.onclick = fn;
    row.appendChild(b);
  };
  mk(t('cm_action_cancel') || '取消', 'background:#eef2f7;color:#334155;', closeCard);
  if (regenerate) mk(t('cm_action_regenerate') || '重新生成', 'background:#e8f1ff;color:#2563eb;', async () => {
    closeCard();
    await regenerate();
  });
  mk(t('cm_action_apply') || '填入输入框', 'background:#2563eb;color:#fff;', () => {
    applyToInput(ta.value);
    closeCard();
  });
  box.append(h, ta, hint, row);
  overlay.appendChild(box);
  overlay.onclick = (e) => { if (e.target === overlay) closeCard(); };
  document.body.appendChild(overlay);
  ta.focus();
  return { box, ta };
}

export async function replyForMe(wrapper, chatState) {
  const content = String(wrapper.dataset.content || '');
  if (!content) return;
  if (chatState && chatState.isGroup && chatState.groupId && typeof window.openGroupAgentPickerForReply === 'function') {
    return window.openGroupAgentPickerForReply(content, chatState.groupId);
  }
  const run = async () => {
    const data = await planAction('reply', {
      text: content,
      agent_id: (chatState && (chatState.agentId || chatState.senderAgentId)) || '',
      personality: localStorage.getItem('sases_personality') || '',
    });
    const draft = data && data.draft;
    if (!draft || !String(draft).trim()) throw new Error(t('cm_no_suggestion'));
    showCard({ kind: 'reply', title: t('cm_reply_draft') || '回复草稿', text: String(draft), regenerate: run });
  };
  try { await run(); } catch (e) { alert((t('cm_generate_failed') || '生成回复失败：') + (e.message || e)); }
}

export async function executeForMe(wrapper) {
  const content = String(wrapper.dataset.content || '');
  const recent = collectRecentMessages(5);
  if (!recent.length && content) recent.push({ role: 'user', content });
  if (!recent.length) return;
  const run = async () => {
    const data = await planAction('execute', { messages: recent, text: content });
    const instruction = data && data.draft;
    if (!instruction || !String(instruction).trim()) throw new Error(t('chatMenu.emptyInstruction') || '请输入指令');
    showCard({ kind: 'execute', title: t('cm_execute_plan') || '执行计划', text: String(instruction), regenerate: run });
  };
  try { await run(); } catch (e) { alert((t('cm_generate_failed') || '生成失败：') + (e.message || e)); }
}

// static/modules/interaction_cards.js
import { t } from './i18n.js';

function _container() {
  return document.getElementById('chat-messages');
}

function _card(html) {
  const box = document.createElement('div');
  box.style.cssText = 'margin:10px 12px;background:#fff;border:1px solid #d8e0ea;border-radius:12px;padding:14px;box-shadow:0 2px 8px rgba(0,0,0,.05);';
  box.innerHTML = html;
  const parent = _container();
  if (parent) {
    parent.appendChild(box);
    parent.scrollTop = parent.scrollHeight;
  }
  return box;
}

export function showPlanCard(text, onConfirm, onCancel) {
  const steps = [
    t('plan_step_understand'),
    t('plan_step_context'),
    t('plan_step_execute'),
    t('plan_step_verify'),
  ];
  const box = _card(`
    <div style="font-weight:600;font-size:15px;color:#1f2937;margin-bottom:6px;">${t('plan_title')}</div>
    <div style="font-size:13px;color:#4b5563;margin-bottom:8px;">${String(text || '').slice(0, 240)}</div>
    <ol style="margin:0 0 10px 20px;padding:0;font-size:13px;color:#374151;line-height:1.8;">
      ${steps.map(s => `<li>${s}</li>`).join('')}
    </ol>
    <div style="display:flex;gap:8px;justify-content:flex-end;">
      <button data-plan-cancel style="padding:7px 14px;border:1px solid #d1d5db;border-radius:8px;background:#fff;color:#374151;">${t('plan_cancel')}</button>
      <button data-plan-confirm style="padding:7px 16px;border:none;border-radius:8px;background:#007aff;color:#fff;">${t('plan_confirm')}</button>
    </div>`);
  const confirm = box.querySelector('[data-plan-confirm]');
  const cancel = box.querySelector('[data-plan-cancel]');
  if (confirm) confirm.onclick = () => { box.remove(); if (onConfirm) onConfirm(); };
  if (cancel) cancel.onclick = () => { box.remove(); if (onCancel) onCancel(); };
  return box;
}

export function showFailureCard(text, onRetry, onDismiss) {
  const box = _card(`
    <div style="font-weight:600;font-size:14px;color:#ff3b30;margin-bottom:6px;">${t('failure_title')}</div>
    <div style="font-size:13px;color:#4b5563;margin-bottom:10px;">${String(text || '').slice(0, 240)}</div>
    <div style="display:flex;gap:8px;justify-content:flex-end;">
      <button data-failure-dismiss style="padding:7px 14px;border:1px solid #d1d5db;border-radius:8px;background:#fff;color:#374151;">${t('failure_dismiss')}</button>
      <button data-failure-retry style="padding:7px 16px;border:none;border-radius:8px;background:#007aff;color:#fff;">${t('failure_retry')}</button>
    </div>`);
  const retry = box.querySelector('[data-failure-retry]');
  const dismiss = box.querySelector('[data-failure-dismiss]');
  if (retry) retry.onclick = () => { box.remove(); if (onRetry) onRetry(); };
  if (dismiss) dismiss.onclick = () => { box.remove(); if (onDismiss) onDismiss(); };
  return box;
}

const _AUTONOMOUS = /根据建议和优先级执行|按建议和优先级|直接执行|不用确认|不要问|别问|自主执行/;

export function shouldPlan(text) {
  const s = String(text || '').trim();
  if (_AUTONOMOUS.test(s)) return false;
  if (!s || s.startsWith('#') || s.startsWith('执行：')) return false;
  const verbs = ['打开', '执行', '运行', '启动', '部署', '安装', '创建', '修改', '修复', '删除',
    '上传', '下载', '发送', '根据前面', '能做到吗'];
  return verbs.some(v => s.includes(v));
}


export function needsClarify(text) {
  const s = String(text || '').trim();
  if (_AUTONOMOUS.test(s)) return false;
  if (!s || s.length > 20) return false;
  const action = /^(打开|执行|运行|删除|修改|发送|部署|安装|点击|关闭)/.test(s);
  const pointer = /(那个|这个|它|那边|前面那个)$/.test(s);
  return action && pointer;
}

export function showClarifyCard(text, onSubmit) {
  const box = _card(`
    <div style="font-weight:600;font-size:15px;color:#1f2937;margin-bottom:6px;">${t('clarify_title')}</div>
    <div style="font-size:13px;color:#4b5563;margin-bottom:8px;">${String(text || '')}</div>
    <input data-clarify-input placeholder="${t('clarify_placeholder')}" style="width:100%;box-sizing:border-box;padding:8px;border:1px solid #d1d5db;border-radius:8px;margin-bottom:10px;">
    <div style="display:flex;gap:8px;justify-content:flex-end;">
      <button data-clarify-cancel style="padding:7px 14px;border:1px solid #d1d5db;border-radius:8px;background:#fff;color:#374151;">${t('plan_cancel')}</button>
      <button data-clarify-submit style="padding:7px 16px;border:none;border-radius:8px;background:#007aff;color:#fff;">${t('clarify_submit')}</button>
    </div>`);
  const input = box.querySelector('[data-clarify-input]');
  box.querySelector('[data-clarify-submit]').onclick = () => {
    const answer = (input.value || '').trim();
    if (!answer) return;
    box.remove();
    if (onSubmit) onSubmit(answer);
  };
  box.querySelector('[data-clarify-cancel]').onclick = () => box.remove();
  setTimeout(() => input && input.focus(), 30);
  return box;
}


export function showWorkingCard(text, onSteer) {
  const box = _card(`
    <div style="font-weight:600;font-size:14px;color:#1f2937;margin-bottom:6px;">${t('working_title')} <span data-working-elapsed style="font-weight:400;color:#6b7280;font-size:12px;">0s</span></div>
    <div style="font-size:13px;color:#4b5563;margin-bottom:8px;">${String(text || '').slice(0, 180)}</div>
    <div id="working-steps" style="font-size:13px;color:#374151;line-height:1.8;">
      <div data-step="0">▶ ${t('working_step_understand')}</div>
      <div data-step="1">○ ${t('working_step_execute')}</div>
      <div data-step="2">○ ${t('working_step_verify')}</div>
    </div>
    <div data-working-events style="font-size:12px;color:#4b5563;margin-top:6px;line-height:1.7;"></div>
    <div data-working-detail style="font-size:12px;color:#6b7280;margin-top:4px;"></div>
    <div style="text-align:right;margin-top:8px;"><button data-working-steer style="padding:5px 10px;border:1px solid #d1d5db;border-radius:7px;background:#fff;color:#374151;font-size:12px;">${t('working_steer')}</button></div>`);
  const _startedAt = Date.now();
  const _elapsedEl = box.querySelector('[data-working-elapsed]');
  const _elapsedTimer = setInterval(() => {
    if (_elapsedEl) _elapsedEl.textContent = Math.floor((Date.now() - _startedAt) / 1000) + 's';
  }, 1000);
  const steerBtn = box.querySelector('[data-working-steer]');
  if (steerBtn) steerBtn.onclick = () => {
    const text = prompt(t('steer_prompt'));
    if (text && text.trim() && onSteer) onSteer(text.trim());
  };
  const set = (idx, mark) => {
    const el = box.querySelector(`[data-step="${idx}"]`);
    if (el) el.textContent = mark + ' ' + el.textContent.replace(/^[▶○✓✕]\s*/, '');
  };
  const api = {
    update(data) {
      const run = data && data.run;
      if (!run) return;
      const events = box.querySelector('[data-working-events]');
      if (events) {
        const lines = (run.events || []).slice(-6).map(e => e.text).filter(Boolean);
        events.innerHTML = lines.map(x => '<div>• ' + String(x).slice(0, 160) + '</div>').join('');
      }
      const detail = box.querySelector('[data-working-detail]');
      if (detail) {
        detail.textContent = run.current_round && run.max_rounds
          ? ('step ' + run.current_round + '/' + run.max_rounds) : '';
      }
      if (run.current_round && run.max_rounds) {
        const el = box.querySelector('[data-step="1"]');
        if (el) el.textContent = '▶ ' + t('working_step_execute') + ' ' + run.current_round + '/' + run.max_rounds;
      }
    },
    pushEvent(ev) {
      if (!ev || !ev.tool) return;
      const events = box.querySelector('[data-working-events]');
      if (!events) return;
      const row = document.createElement('div');
      row.textContent = '• ' + String(ev.tool) + (ev.ok === false ? ' ✕' : ' ✓') + (ev.text ? ' ' + String(ev.text).slice(0, 120) : '');
      events.appendChild(row);
      while (events.children.length > 6) events.removeChild(events.firstChild);
    },
    steerSent() {
      if (steerBtn) { steerBtn.disabled = true; steerBtn.textContent = t('steer_sent') || '已提交'; }
    },
    done() { set(0, '✓'); set(1, '✓'); set(2, '✓'); setTimeout(() => box.remove(), 1200); },
    fail() { set(1, '✕'); box.style.borderColor = '#ffb3ad'; setTimeout(() => box.remove(), 3000); },
    remove() { clearInterval(_elapsedTimer); box.remove(); },
  };
  const _onTrace = (e) => {
    const d = e && e.detail;
    if (!d) return;
    if (d.conversation_id && window.chatState && window.chatState.conversationId &&
        String(d.conversation_id) !== String(window.chatState.conversationId)) return;
    api.pushEvent(d);
  };
  window.addEventListener('sases_task_trace', _onTrace);
  const _origDone = api.done, _origRemove = api.remove;
  api.done = () => { window.removeEventListener('sases_task_trace', _onTrace); _origDone(); };
  api.remove = () => { window.removeEventListener('sases_task_trace', _onTrace); _origRemove(); };
  return api;
}


export function showSourceCard(sources) {
  if (!sources || !sources.length) return null;
  const rows = sources.map(s => `<div style="font-size:12px;color:#4b5563;margin:4px 0;">• ${s.source_file || ''}${s.section_path ? ' / ' + s.section_path : ''}${s.score ? ' · ' + Number(s.score).toFixed(3) : ''}</div>`).join('');
  return _card(`<div style="font-weight:600;font-size:13px;color:#1f2937;margin-bottom:6px;">${t('source_title')}</div>${rows}`);
}

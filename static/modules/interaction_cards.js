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
    <div style="font-size:13px;color:#4b5563;margin-bottom:8px;">${_friendlyError(text)}</div>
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

function _friendlyError(text) {
  const s = String(text || "");
  if (/503|service unavailable/i.test(s)) return "服务暂时不可用，已记录，稍后会自动重试。";
  if (/404|not found/i.test(s)) return "没有找到对应的内容，可能已经被移动或删除。";
  if (/timeout|timed out|超时/i.test(s)) return "响应超时，正在换一种方式重试。";
  if (/connection|network|ECONN|reset|refused/i.test(s)) return "网络连接不稳定，正在重试。";
  if (/permission|denied|forbidden|403/i.test(s)) return "没有权限完成这个操作。";
  return "这次没成功，已记录，可以回复“重试”或“换方案”。";
}

export function showFailureCard(text, onRetry, onDismiss) {
  const box = _card(`
    <div style="font-weight:600;font-size:14px;color:#ff3b30;margin-bottom:6px;">${t('failure_title')}</div>
    <div style="font-size:13px;color:#4b5563;">${String(text || '').slice(0, 240)}</div>
    <div style="font-size:12px;color:#6b7280;margin-top:8px;">回复“重试”继续，或说“换方案”。</div>`);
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

export function showClarifyCard(text, onSubmit, options) {
  const opts = (options && options.length) ? options : [
    { label: '按上下文推荐执行', value: '按上下文推荐执行', recommended: true },
    { label: '先说明我的目标', value: '先说明我的目标' }
  ];
  const buttons = opts.map((o, i) =>
    '<button data-clarify-option="' + i + '" style="margin:4px 6px 4px 0;padding:7px 12px;border:1px solid ' +
    (o.recommended ? '#007aff' : '#d1d5db') + ';border-radius:8px;background:' +
    (o.recommended ? '#eef5ff' : '#fff') + ';color:#1f2937;">' +
    (o.recommended ? '推荐：' : '') + o.label + '</button>').join('');
  const box = _card(`
    <div style="font-weight:600;font-size:15px;color:#1f2937;margin-bottom:6px;">${t('clarify_title')}</div>
    <div style="font-size:13px;color:#4b5563;margin-bottom:10px;">${String(text || '')}</div>
    <div>${buttons}</div>
    <div style="display:flex;gap:8px;margin-top:8px;">
      <input data-clarify-input placeholder="${t('clarify_placeholder')}" style="flex:1;box-sizing:border-box;padding:8px;border:1px solid #d1d5db;border-radius:8px;">
      <button data-clarify-submit style="padding:7px 14px;border:none;border-radius:8px;background:#007aff;color:#fff;">${t('clarify_submit')}</button>
    </div>`);
  const input = box.querySelector('[data-clarify-input]');
  const finish = (answer) => {
    const v = String(answer || '').trim();
    if (!v) return;
    box.remove();
    if (onSubmit) onSubmit(v);
  };
  box.querySelectorAll('[data-clarify-option]').forEach((b) => {
    b.onclick = () => finish(opts[Number(b.getAttribute('data-clarify-option'))].value);
  });
  box.querySelector('[data-clarify-submit]').onclick = () => finish(input && input.value);
  return box;
}


export function showWorkingCard(text, onSteer) {
  const box = _card(`
    <div style="font-weight:600;font-size:14px;color:#1f2937;">${t('working_title')} <span data-working-elapsed style="font-weight:400;color:#6b7280;font-size:12px;">0s</span></div>
    <div id="working-steps" style="display:none;">
      <div data-step="0"></div><div data-step="1"></div><div data-step="2"></div>
    </div>
    <div data-working-events style="display:none;"></div>
    <div data-working-detail style="display:none;"></div>
    <div style="display:none;"><button data-working-steer></button></div>`);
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
    if (el) el.textContent = mark + ' ' + el.textContent.replace(/^[^\s]+\s*/, '');
  };
  const api = {
    update(data) {
      const run = data && data.run;
      if (!run) return;
    },
    pushEvent(ev) {},
    steerSent() {
      if (steerBtn) { steerBtn.disabled = true; }
    },
    done() { set(0, '✓'); set(1, '✓'); set(2, '✓'); setTimeout(() => box.remove(), 1200); },
    fail() { set(1, '✕'); box.style.borderColor = '#ffb3ad'; setTimeout(() => box.remove(), 3000); },
    remove() { clearInterval(_elapsedTimer); box.remove(); },
  };
  return api;
}

export function showSourceCard(sources) {
  if (!sources || !sources.length) return null;
  const rows = sources.map(s => `<div style="font-size:12px;color:#4b5563;margin:4px 0;">• ${s.source_file || ''}${s.section_path ? ' / ' + s.section_path : ''}${s.score ? ' · ' + Number(s.score).toFixed(3) : ''}</div>`).join('');
  return _card(`<div style="font-weight:600;font-size:13px;color:#1f2937;margin-bottom:6px;">${t('source_title')}</div>${rows}`);
}

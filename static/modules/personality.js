// Shared personality state for the side menu and capsule.
import { openSubpage } from './subpage.js';
import { t } from './i18n.js';

const KEY = 'sases_personality_v1';
const FALLBACK = [
  ['default', '默认'], ['gentle', '温柔共情'], ['fish', '软萌大肥鱼'],
  ['humor', '幽默搭子'], ['direct', '直接高效'], ['professional', '专业理性'],
];

let state = { mode: 'default', custom: '', avatar: '', options: FALLBACK.map(([id, label]) => ({ id, label })) };
const DEFAULT_AVATAR = '/static/assets/personality/fish.jpg';

function token() { return localStorage.getItem('sases_token') || ''; }

export function getPersonality() { return state; }

function optionLabel(opt) {
  const key = 'personality_opt_' + opt.id;
  const translated = t(key);
  return translated && translated !== key ? translated : opt.label;
}

export function personalityLabel() {
  if (state.mode === 'custom') return t('personality_custom') || '自定义';
  const found = (state.options || []).find(x => x.id === state.mode);
  return found ? optionLabel(found) : '默认';
}

function saveLocal() {
  try { localStorage.setItem(KEY, JSON.stringify({ mode: state.mode, custom: state.custom, avatar: state.avatar })); } catch (e) {}
}

function updateChip() {
  const chip = document.getElementById('personality-pill');
  if (!chip) return;
  chip.textContent = '🎭 ' + (t('personality_short') || '性格') + '：' + personalityLabel();
  const x = document.createElement('span');
  x.textContent = ' ×';
  x.style.marginLeft = '2px';
  x.onclick = (e) => {
    e.stopPropagation();
    savePersonality('default', '', '').catch(() => {});
  };
  chip.appendChild(x);
  chip.title = t('personality_change') || '选择性格';
}

export function applyPersonality(data) {
  if (!data) return;
  state.mode = data.mode || 'default';
  state.custom = data.custom || '';
  state.avatar = data.avatar || '';
  if (Array.isArray(data.options) && data.options.length) state.options = data.options;
  saveLocal();
  updateChip();
  window.dispatchEvent(new CustomEvent('sases_personality_change', { detail: getPersonality() }));
}

export async function loadPersonality() {
  try {
    const old = localStorage.getItem(KEY);
    if (old) { const d = JSON.parse(old); if (d && d.mode) state.mode = d.mode; if (d && d.custom) state.custom = d.custom; if (d && d.avatar) state.avatar = d.avatar; }
  } catch (e) {}
  if (!token()) { updateChip(); return; }
  try {
    const r = await fetch('/user/personality', { headers: { Authorization: 'Bearer ' + token() } });
    if (r.ok) applyPersonality(await r.json());
  } catch (e) { updateChip(); }
}

export async function savePersonality(mode, custom, avatar) {
  const body = { mode, custom: custom || '', avatar: avatar == null ? state.avatar : avatar };
  const r = await fetch('/user/personality', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token() },
    body: JSON.stringify(body),
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || ('HTTP ' + r.status));
  applyPersonality(data);
  return data;
}

export function personalityAvatar() { return state.avatar || DEFAULT_AVATAR; }

export function openPersonalityPanel() {
  const rows = (state.options || []).map(x => `
    <div class="me-menu-item personality-option" data-mode="${x.id}" style="cursor:pointer;">
      <span class="menu-label">${optionLabel(x)}${state.mode === x.id ? ' ✓' : ''}</span>
    </div>`).join('');
  const custom = state.mode === 'custom' ? state.custom : '';
  const html = `
    <div style="display:flex;align-items:center;gap:12px;padding:6px 2px 10px;">
      <img id="personality-avatar" src="${personalityAvatar()}" style="width:64px;height:64px;border-radius:50%;object-fit:cover;border:1px solid #eee;background:#fafafa;">
      <div>
        <label class="sched-btn" style="display:inline-block;cursor:pointer;">${t('personality_avatar') || '更换头像'}
          <input id="personality-avatar-file" type="file" accept="image/*" style="display:none;">
        </label>
        <button class="sched-btn" id="personality-avatar-reset" style="margin-left:6px;">${t('personality_avatar_reset') || '恢复默认'}</button>
      </div>
    </div>
    <div style="padding:4px 2px;color:#888;font-size:12px;line-height:1.6;">
      ${t('personality_hint') || '只影响说话方式，不影响工具、审批和安全策略。默认保持现在的交互。'}
    </div>
    <div class="me-menu" style="margin-top:8px;">${rows}
      <div class="me-menu-item personality-option" data-mode="custom" style="cursor:pointer;">
        <span class="menu-label">${t('personality_custom') || '自定义'}${state.mode === 'custom' ? ' ✓' : ''}</span>
      </div>
    </div>
    <div id="personality-custom-wrap" style="display:${state.mode === 'custom' ? 'block' : 'none'};">
      <textarea id="personality-custom-input" maxlength="500" placeholder="${t('personality_custom_ph') || '例如：像冷静的工程师，先给结论，再解释原因，不要用表情。'}"
        style="width:100%;box-sizing:border-box;min-height:90px;border:1px solid #ddd;border-radius:8px;padding:8px;font-size:13px;">${custom.replace(/</g,'&lt;')}</textarea>
    </div>
    <button class="save-btn" id="personality-save" style="margin-top:10px;">${t('save') || '保存'}</button>
    <button class="sched-btn" id="personality-reset" style="margin-top:8px;width:100%;">${t('personality_reset') || '恢复默认'}</button>`;
  openSubpage(t('personality_title') || '性格', html, { route: 'personality' });
  setTimeout(() => {
    let selected = state.mode;
    document.querySelectorAll('.personality-option').forEach(el => {
      el.onclick = () => {
        selected = el.dataset.mode;
        document.querySelectorAll('.personality-option').forEach(x => {
          const base = x.querySelector('.menu-label').textContent.replace(/ ✓$/, '');
          x.querySelector('.menu-label').textContent = base + (x.dataset.mode === selected ? ' ✓' : '');
        });
        const wrap = document.getElementById('personality-custom-wrap');
        if (wrap) wrap.style.display = selected === 'custom' ? 'block' : 'none';
      };
    });
    let pendingAvatar = state.avatar;
    const avatarImg = document.getElementById('personality-avatar');
    const file = document.getElementById('personality-avatar-file');
    if (file) file.onchange = () => {
      const f = file.files && file.files[0];
      if (!f) return;
      if (f.size > 500000) { alert(t('personality_avatar_too_large') || '头像不能超过 500KB'); return; }
      const reader = new FileReader();
      reader.onload = () => { pendingAvatar = String(reader.result || ''); if (avatarImg) avatarImg.src = pendingAvatar || DEFAULT_AVATAR; };
      reader.readAsDataURL(f);
    };
    const avatarReset = document.getElementById('personality-avatar-reset');
    if (avatarReset) avatarReset.onclick = () => { pendingAvatar = ''; if (avatarImg) avatarImg.src = DEFAULT_AVATAR; };
    const save = document.getElementById('personality-save');
    if (save) save.onclick = async () => {
      const custom = (document.getElementById('personality-custom-input') || {}).value || '';
      try { await savePersonality(selected, custom, pendingAvatar); window.closeSubpage(); updateChip(); }
      catch (e) { alert(e.message); }
    };
    const reset = document.getElementById('personality-reset');
    if (reset) reset.onclick = async () => {
      try { await savePersonality('default', '', ''); window.closeSubpage(); updateChip(); }
      catch (e) { alert(e.message); }
    };
  }, 50);
}

export function initPersonality() {
  loadPersonality();
  window.addEventListener('sases_personality_change', updateChip);
}

if (typeof window !== 'undefined') {
  window.getPersonality = getPersonality;
  window.openPersonalityPanel = openPersonalityPanel;
  window.personalityApi = { getPersonality, personalityLabel, openPersonalityPanel, savePersonality, personalityAvatar };
}

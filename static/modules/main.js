console.log('[main] loaded');
// static/modules/main.js
// 会话胶囊：后台任务 / 子智能体 / 权限
import './session_pills.js?v=20261204';
import './api_pill.js';
import './frontend_errors.js?v=20261133';
import './agi_approval.js?v=20261134';
import { initChildWindow } from './child_window.js?v=20261142';
import { initAgiNotifications } from './agi_notifications.js?v=20261136';
import { login, register, isLoggedIn } from './auth.js';
import { api } from './api.js';
import { initMessages } from './messages.js';
import { initChat, openChatWindow, closeChatWindow, restoreActiveChat } from './chat.js';
import { initContacts } from './contacts.js?v=20261150';
import { initDiscover } from './discover.js?v=20261144';
import { initMe } from './me.js?v=20261205';
import './me_models.js?v=20261211';
import './me_wallet.js';
import './compute_wallet.js';
import './me_settings.js';
import './me_memory.js';
import './pet.js';
import './base.js';
import './chat_trace.js?v=2';
import './chat_history_rail.js?v=20261132';
import './onboarding.js';
import { openSubpage, closeSubpage, restoreLastSubpage } from './subpage.js?v=20261213';
import { openGroupChat, closeGroupChat } from './group_chat.js';
import { openGlobalSearch } from './search.js';
import { initSideDrawer } from './sidebar.js?v=13';
import { showPlusMenu } from './plus_menu.js';
import { t, setLang, getLang } from './i18n.js';
import { initPersonality, openPersonalityPanel } from './personality.js?v=4';
import { showToast } from './ui_sheet.js';

window.initMe = initMe;
if (typeof window !== 'undefined' && !window.__sasesAlertToast) {
  window.__sasesAlertToast = true;
  window.alert = (msg) => showToast(String(msg == null ? '' : msg), 3600);
}
window.openChatWindow = openChatWindow;
window.closeChatWindow = closeChatWindow;

document.addEventListener('DOMContentLoaded', function () {
  var dlBtn = document.getElementById('download-client-btn');
  if (!dlBtn) return;
  
  // 直接修改 href 为相对路径，避免写死 IP 导致跨域或 404
  dlBtn.href = 'http://127.0.0.1:8001/static/downloads/sases-portable.zip';
  dlBtn.setAttribute('download', 'sases.zip');
  
  // 移除之前拦截点击并弹窗的黑框逻辑，让浏览器直接下载
  dlBtn.addEventListener('click', function (e) {
    // 不再 preventDefault，直接走 <a> 标签的原生下载
    console.log("[Download] 开始下载客户端...");
  });
});

document.addEventListener('DOMContentLoaded', () => {
  console.log('[main] DOMContentLoaded');
  window.currentGroupChat = false;
  applyLanguage();
  // 语言切换后重新应用静态文案（登录页/底部导航/顶栏等），
  // 之前只有 sidebar/discover 监听 langchange，主界面文案不会刷新。
  window.addEventListener('langchange', () => {
    applyLanguage();
    // me 页文案是 innerHTML 缓存的，必须强制重绘，否则切语言后仍是旧语言
    const meView = document.getElementById('view-me');
    const meVisible = meView && meView.classList.contains('active');
    if (meVisible && typeof window.initMe === 'function') window.initMe(true);
    // 已打开的子页（设置/语言选择等）文案同样是快照，直接关闭避免显示旧语言
    const subpage = document.getElementById('view-subpage');
    if (subpage && subpage.classList.contains('active') && typeof window.closeSubpage === 'function') {
      window.closeSubpage();
    }
  });
  initLoginUI();
  initBottomNav();
  initTopActions();
  if (!localStorage.getItem('sases_chat_protocol')) {
    try {
      const _tok = localStorage.getItem('sases_token') || '';
      fetch('/messages/protocol', { headers: { Authorization: 'Bearer ' + _tok } })
        .then(r => r.ok ? r.json() : null)
        .then(d => { if (d && d.protocol) localStorage.setItem('sases_chat_protocol', d.protocol); })
        .catch(() => {});
    } catch (e) {}
  }
  initChat();
  initSideDrawer();
  window.openPersonalityPanel = openPersonalityPanel;
  checkAuthState();
  _ensureDeviceIdentity().catch(() => {});
  const _later = () => {
    initPersonality();
    initChildWindow();
    initAgiNotifications();
  };
  if ('requestIdleCallback' in window) requestIdleCallback(_later, { timeout: 1500 });
  else setTimeout(_later, 600);
});

function applyLanguage() {
  const lang = getLang();
  const isEn = lang === 'en';

  // 语言按钮激活态与当前语言保持一致（刷新后也正确）
  document.querySelectorAll('.lang-btn').forEach(b => {
    b.classList.toggle('active', b.dataset.lang === lang);
  });

  // ========== 登录界面 ==========
  const loginTitle = document.getElementById('login-title');
  if (loginTitle) loginTitle.textContent = t('login_title');
  const loginSubtitle = document.getElementById('login-subtitle');
  if (loginSubtitle) loginSubtitle.textContent = t('login_subtitle');
  const loginUsername = document.getElementById('login-username');
  if (loginUsername) loginUsername.placeholder = t('login_username_placeholder');
  const loginPassword = document.getElementById('login-password');
  if (loginPassword) loginPassword.placeholder = t('login_password_placeholder');
  const loginBtn = document.getElementById('login-btn');
  if (loginBtn) loginBtn.textContent = t('login_button');

  // 注册 / 找回密码
  const goRegister = document.getElementById('go-register');
  if (goRegister) goRegister.textContent = t('register_link');
  const forgotPassword = document.getElementById('forgot-password');
  if (forgotPassword) forgotPassword.textContent = t('forgot_password');

  // 用户协议行
  const agreementText = document.getElementById('agreement-text');
  if (agreementText) {
    const userAgreementLink = document.getElementById('user-agreement-link');
    const privacyPolicyLink = document.getElementById('privacy-policy-link');
    if (userAgreementLink) userAgreementLink.textContent = t('user_agreement');
    if (agreementText) agreementText.innerHTML = isEn
      ? `I have read and agree to <a href="/static/agreement.html" target="_blank" id="user-agreement-link" style="color:#4a90e2;">${t('user_agreement')}</a> and <a href="/static/privacy.html" target="_blank" id="privacy-policy-link" style="color:#4a90e2;">${t('privacy_policy')}</a>`
      : `${t('main.read_agree')} <a href="/static/agreement.html" target="_blank" id="user-agreement-link" style="color:#4a90e2;">${t('user_agreement')}</a> ${t('main.and')} <a href="/static/privacy.html" target="_blank" id="privacy-policy-link" style="color:#4a90e2;">${t('privacy_policy')}</a>`;
  }

  // ========== 底部导航 ==========
  document.querySelectorAll('.nav-btn').forEach(btn => {
    const view = btn.dataset.view;
    if (view === 'messages') btn.textContent = t('nav_messages');
    else if (view === 'contacts') btn.textContent = t('nav_contacts');
    else if (view === 'discover') btn.textContent = t('nav_discover');
    else if (view === 'me') btn.textContent = t('nav_me');
  });

  // ========== 顶部标题 ==========
  const activeView = document.querySelector('.nav-btn.active')?.dataset.view;
  if (activeView) {
    const titles = {
      messages: t('nav_messages'),
      contacts: t('nav_contacts'),
      discover: t('nav_discover'),
      me: t('nav_me')
    };
    const topTitle = document.getElementById('top-title');
    if (topTitle) topTitle.textContent = titles[activeView] || 'SASES';
  }
}

function initLoginUI() {
  const loginBtn = document.getElementById('login-btn');
  const usernameInput = document.getElementById('login-username');
  const passwordInput = document.getElementById('login-password');
  const agreeCheckbox = document.getElementById('agree-checkbox');
  const langButtons = document.querySelectorAll('.lang-btn');

  if (!loginBtn || !usernameInput || !passwordInput || !agreeCheckbox) return;

  function showLoginForm(name) {
    document.querySelectorAll('.login-form').forEach(el => el.classList.remove('active'));
    const target = document.getElementById('form-' + name);
    if (target) target.classList.add('active');
  }

  const goRegister = document.getElementById('go-register');
  if (goRegister) goRegister.addEventListener('click', (e) => { e.preventDefault(); showLoginForm('register'); });

  const goForgot = document.getElementById('forgot-password');
  if (goForgot) goForgot.addEventListener('click', (e) => { e.preventDefault(); showLoginForm('reset'); });

  const regBack = document.getElementById('reg-back');
  if (regBack) regBack.addEventListener('click', (e) => { e.preventDefault(); showLoginForm('login'); });

  const resetBack = document.getElementById('reset-back');
  if (resetBack) resetBack.addEventListener('click', (e) => { e.preventDefault(); showLoginForm('login'); });

  const regSubmit = document.getElementById('reg-submit');
  if (regSubmit) regSubmit.addEventListener('click', async () => {
    const u = document.getElementById('reg-username').value.trim();
    const p = document.getElementById('reg-password').value;
    const p2 = document.getElementById('reg-password2').value;
    const em = document.getElementById('reg-email').value.trim();
    if (!u || !p) { alert(t('main.user_pwd_required')); return; }
    if (p !== p2) { alert(t('main.pwd_mismatch')); return; }
    try {
      const res = await fetch('/auth/register', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ username: u, password: p, email: em || null }) });
      const data = await res.json();
      if (!res.ok) { const msg = data.error || data.message || (Array.isArray(data.detail) ? data.detail[0]?.msg : data.detail) || t('main.register_failed'); alert(msg); return; }
      localStorage.setItem('sases_token', data.access_token);
      localStorage.setItem('sases_username', data.username);
      localStorage.setItem('sases_user_id', data.user_id);
      localStorage.setItem('sases_sas_id', data.sases_id || '');
      window.location.reload();
    } catch (err) { alert(t('main.network_error') + ': ' + err.message); }
  });

  const resetSubmit = document.getElementById('reset-submit');
  if (resetSubmit) resetSubmit.addEventListener('click', async () => {
    const u = document.getElementById('reset-username').value.trim();
    const em = document.getElementById('reset-email').value.trim();
    const p = document.getElementById('reset-password').value;
    if (!u || !em || !p) { alert(t('main.all_fields_required')); return; }
    try {
      const res = await fetch('/auth/reset-password', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ username: u, email: em, new_password: p }) });
      const data = await res.json();
      if (!res.ok) { const msg = data.error || data.message || (Array.isArray(data.detail) ? data.detail[0]?.msg : data.detail) || t('main.reset_failed'); alert(msg); return; }
      alert(data.message || t('main.pwd_reset_ok'));
      showLoginForm('login');
    } catch (err) { alert(t('main.network_error') + ': ' + err.message); }
  });

  langButtons.forEach(btn => {
    btn.addEventListener('click', () => {
      const lang = btn.dataset.lang;
      if (lang === getLang()) return;
      // 切换语言前先保存用户已输入的内容，避免刷新/重绘丢失
      const draft = {
        username: usernameInput.value,
        password: passwordInput.value,
        agree: agreeCheckbox.checked,
        activeForm: (document.querySelector('.login-form.active') || {}).id || 'form-login'
      };
      setLang(lang);
      applyLanguage();
      langButtons.forEach(b => b.classList.toggle('active', b.dataset.lang === lang));
      // 回填用户输入
      usernameInput.value = draft.username;
      passwordInput.value = draft.password;
      agreeCheckbox.checked = draft.agree;
      const form = document.getElementById(draft.activeForm);
      if (form) {
        document.querySelectorAll('.login-form').forEach(el => el.classList.remove('active'));
        form.classList.add('active');
      }
    });
  });

  loginBtn.addEventListener('click', async () => {
    if (!agreeCheckbox.checked) {
      alert(t('main.agree_required'));
      return;
    }
    const username = usernameInput.value.trim();
    const password = passwordInput.value;
    if (!username || !password) {
      alert(t('main.login_required'));
      return;
    }
    try {
      await login(username, password);
      enterMainApp();
    } catch (e) {
      alert(t('main.login_failed') + ': ' + e.message);
    }
  });

  passwordInput.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') loginBtn.click();
  });
}

function checkAuthState() {
  if (isLoggedIn()) {
    enterMainApp();
  } else {
    showLogin();
  }
}

function showLogin() {
  document.getElementById('view-login').style.display = 'flex';
  document.getElementById('main-app').style.display = 'none';
  
  // 显示下载按钮
  var dlBtn = document.getElementById('download-client-btn');
  if (dlBtn) dlBtn.style.display = 'block';
}

function enterMainApp() {
  document.getElementById('view-login').style.display = 'none';
  document.getElementById('main-app').style.display = 'flex';
  
  // 隐藏下载按钮，防止遮挡聊天界面或影响手机端操作
  var dlBtn = document.getElementById('download-client-btn');
  if (dlBtn) dlBtn.style.display = 'none';

  const savedView = (() => { try { return localStorage.getItem('sases_active_view'); } catch (e) { return ''; } })();
  const allowedViews = ['messages', 'contacts', 'discover', 'me'];
  let _savedChat = null, _savedSub = null;
  try { _savedChat = localStorage.getItem('sases_active_chat'); } catch (e) {}
  try { _savedSub = localStorage.getItem('sases_active_subpage'); } catch (e) {}
  activateMainView(allowedViews.includes(savedView) ? savedView : 'messages');
  if (_savedSub) {
    try { localStorage.setItem('sases_active_subpage', _savedSub); } catch (e) {}
    if (restoreLastSubpage()) {
      // subpage restored on top of the active main view
    } else if (_savedChat) {
      try { localStorage.setItem('sases_active_chat', _savedChat); } catch (e) {}
      restoreActiveChat();
    }
  } else if (_savedChat) {
    try { localStorage.setItem('sases_active_chat', _savedChat); } catch (e) {}
    restoreActiveChat();
  }
  import('./ws_client.js').then(m => m.connectUserWs()).catch(() => {});
}

window.activateMainView = function activateMainView(viewName) {
  const allowedViews = ['messages', 'contacts', 'discover', 'me'];
  if (allowedViews.includes(viewName)) {
    try { localStorage.setItem('sases_active_view', viewName); } catch (e) {}
  }
  closeChatWindow();
  window.__currentReturnAction = null;
  closeSubpage();

  document.querySelectorAll('.nav-btn').forEach(btn => btn.classList.toggle('active', btn.dataset.view === viewName));
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  const target = document.getElementById(`view-${viewName}`);
  if (target) target.classList.add('active');

  const titles = {
    messages: t('nav_messages'),
    contacts: t('nav_contacts'),
    discover: t('nav_discover'),
    link: '节点',
    me: t('nav_me')
  };
  const topTitle = document.getElementById('top-title');
  if (topTitle) topTitle.textContent = titles[viewName] || 'SASES';

  const topLeft = document.getElementById('top-left');
  if (topLeft) {
    topLeft.style.display = viewName === 'messages' ? 'flex' : 'none';
  }

  const topActions = document.getElementById('top-actions');
  if (topActions) {
    topActions.style.display = viewName !== 'me' ? 'flex' : 'none';
  }

  if (viewName === 'messages') initMessages();
  if (viewName === 'contacts') initContacts();
  if (viewName === 'discover') initDiscover();
  if (viewName === 'me') initMe();
}

function initBottomNav() {
  const nav = document.querySelector('.bottom-nav');
  if (!nav) return;
  nav.addEventListener('click', (e) => {
    const btn = e.target.closest('.nav-btn');
    if (!btn) return;
    activateMainView(btn.dataset.view);
  });
}

function initTopActions() {
  const searchBtn = document.getElementById('top-search-btn');
  const plusBtn = document.getElementById('top-plus-btn');
  if (searchBtn) searchBtn.addEventListener('click', openGlobalSearch);
  if (plusBtn) plusBtn.addEventListener('click', showPlusMenu);

}


// ====== 节点选择：本地桌面与公网分开处理 ======
async function checkNodeSpeedAndRedirect() {
    const hostname = window.location.hostname;
    const isLocal = hostname === '127.0.0.1' || hostname === 'localhost';

    // Desktop/local: stay on the local node.
    if (isLocal) {
        console.log("[Node Selector] 本地环境，使用本地节点");
        return;
    }

    // Public web: never redirect to loopback.  Stay on the current origin
    // unless a deployment explicitly provides public nodes.
    const publicNodes = Array.isArray(window.SASES_PUBLIC_NODES) ? window.SASES_PUBLIC_NODES : [];
    if (!publicNodes.length) {
        console.log("[Node Selector] 公网模式，保持当前域名");
        return;
    }

    const currentHost = window.location.host;
    let fastestNode = publicNodes.find(n => n.host === currentHost) || publicNodes[0];
    let minTime = 9999;
    for (const node of publicNodes) {
        const start = performance.now();
        try {
            const controller = new AbortController();
            const timeoutId = setTimeout(() => controller.abort(), 2000);
            await fetch(`${node.protocol}//${node.host}/static/favicon.svg?t=${Date.now()}`, {
                mode: 'no-cors',
                signal: controller.signal
            });
            clearTimeout(timeoutId);
            const time = performance.now() - start;
            if (time < minTime) {
                minTime = time;
                fastestNode = node;
            }
        } catch (e) {}
    }
    if (fastestNode.host !== currentHost) {
        window.location.href = `${fastestNode.protocol}//${fastestNode.host}/static/index.html${window.location.hash}`;
    }
}
setTimeout(checkNodeSpeedAndRedirect, 1500);
// ==============================

async function _ensureDeviceIdentity() {
  try {
    const tok = localStorage.getItem('sases_token') || sessionStorage.getItem('sases_token');
    if (!tok) return;
    const headers = { 'Authorization': 'Bearer ' + tok };
    let ident = { node_id: 'desktop', display_name: '我的电脑' };
    const ir = await fetch('/devices/identity', { headers });
    if (ir.ok) ident = await ir.json();
    const _deviceId = ident.node_id || 'desktop';
    await fetch('/devices/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...headers },
      body: JSON.stringify({ device_id: _deviceId, name: ident.display_name || '我的电脑', device_type: 'desktop' })
    });
    if (!window.__sasesDeviceHeartbeat) {
      window.__sasesDeviceHeartbeat = setInterval(() => {
        fetch('/devices/heartbeat', {method:'POST', headers:{'Content-Type':'application/json', ...headers}, body:JSON.stringify({device_id:_deviceId})}).catch(()=>{});
      }, 60000);
    }
  } catch (e) {}
}
window.ensureDeviceIdentity = _ensureDeviceIdentity;


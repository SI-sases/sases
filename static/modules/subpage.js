// static/modules/subpage.js
import { t } from './i18n.js';

const SUBPAGE_KEY = 'sases_active_subpage';
const routeRegistry = new Map();


export function registerSubpageRoute(route, opener, meta = {}) {
  const key = String(route || '').trim();
  if (!key || typeof opener !== 'function') return;
  routeRegistry.set(key, { opener, title: String(meta.title || '') });
}


function _routeForState(state) {
  if (!state) return '';
  const explicit = String((state.options || {}).route || '').trim();
  if (explicit) return explicit;
  const title = String(state.title || '');
  for (const [route, item] of routeRegistry.entries()) {
    if (item.title && item.title === title) return route;
  }
  return String(TITLE_ROUTES[title] || '');
}
const TITLE_ROUTES = {
  '设置': 'settings', 'Settings': 'settings',
  '模型管理': 'models', 'Model management': 'models', 'Model Management': 'models',
  '个人信息': 'personal', 'Personal info': 'personal', 'Personal Info': 'personal',
  '积分中心': 'wallet', 'Credits Center': 'wallet', 'Credits': 'wallet',
  '个人知识库': 'knowledge', 'Knowledge': 'knowledge',
  '能力设置': 'capabilities', 'Capability Settings': 'capabilities',
  '技能': 'skills', 'Skills': 'skills',
  'MCP': 'mcp',
  '定时任务': 'schedule', 'Schedule': 'schedule', '调度': 'schedule',
  '关于 SASES': 'about', 'About SASES': 'about',
  '节点身份': 'node', 'Node identity': 'node',
  '添加技能': 'add_skill', 'Add skill': 'add_skill',
  '添加 MCP 服务': 'add_mcp', 'Add MCP server': 'add_mcp',
  '添加 API': 'add_api', 'Add API': 'add_api',
};
let current = null;
let previous = null;
let restoring = false;

function save(state) {
  if (!state) return;
  try {
    localStorage.setItem(SUBPAGE_KEY, JSON.stringify({
      title: String(state.title || ''),
      route: _routeForState(state),
      args: (state.options && state.options.routeArgs) || {}
    }));
  } catch (e) {}
}

function render(state) {
  const subpageTitle = document.getElementById('subpage-title');
  const subpageContent = document.getElementById('subpage-content');
  const viewSubpage = document.getElementById('view-subpage');
  if (!subpageTitle || !subpageContent) return;

  current = state;
  window.__currentReturnAction = (state.options || {}).returnAction || null;
  subpageTitle.textContent = state.title;
  subpageContent.innerHTML = state.html;
  if ((state.options || {}).route === 'wisdom' && typeof window.__wisdomAfterRestore === 'function') {
    setTimeout(() => { try { window.__wisdomAfterRestore(); } catch (e) {} }, 0);
  }
  if (viewSubpage) {
    viewSubpage.classList.add('active');
    const full = !!(state.options || {}).fullscreen;
    viewSubpage.classList.toggle('subpage-full', full);
    viewSubpage.style.display = 'flex';
    if (full) {
      viewSubpage.style.padding = '0';
      viewSubpage.style.background = '#070b14';
      const card = viewSubpage.querySelector('.subpage-card');
      if (card) {
        card.style.width = '100vw';
        card.style.height = '100vh';
        card.style.maxWidth = 'none';
        card.style.maxHeight = 'none';
        card.style.borderRadius = '0';
        card.style.boxShadow = 'none';
      }
    }
  }
  save(state);

  const backBtn = document.getElementById('subpage-back-btn');
  if (backBtn) backBtn.onclick = goBackSubpage;

  const bottomNav = document.querySelector('.bottom-nav');
  const topBar = document.querySelector('.top-bar');
  if (bottomNav) bottomNav.style.display = 'none';
  if (topBar) topBar.style.display = 'none';

  const avatarEl = document.getElementById('subpage-avatar');
  if (avatarEl) {
    if ((state.options || {}).avatarHtml) {
      avatarEl.innerHTML = state.options.avatarHtml;
      avatarEl.style.display = 'flex';
    } else {
      avatarEl.style.display = 'none';
    }
  }

  const moreBtn = document.getElementById('subpage-more-btn');
  if (moreBtn) {
    if ((state.options || {}).showMore) {
      moreBtn.style.display = 'block';
      moreBtn.onclick = state.options.onMore || (() => alert(t('sp_more_wip')));
    } else {
      moreBtn.style.display = 'none';
      moreBtn.onclick = null;
    }
  }

  const rightBtn = document.getElementById('subpage-right-btn');
  if (rightBtn) {
    if ((state.options || {}).rightBtn) {
      rightBtn.textContent = state.options.rightBtn.text;
      rightBtn.style.display = 'block';
      rightBtn.onclick = state.options.rightBtn.onclick;
    } else {
      rightBtn.style.display = 'none';
      rightBtn.onclick = null;
    }
  }
}

export function openSubpage(title, contentHtml, options = {}) {
  const view = document.getElementById('view-subpage');
  const active = !!(view && (view.classList.contains('active') || view.style.display === 'flex'));
  if (active && current && !restoring && (current.title !== title || current.html !== contentHtml)) {
    previous = current;
  }
  render({ title, contentHtml, html: contentHtml, options: options || {} });
}

export function goBackSubpage() {
  if (previous) {
    const state = previous;
    previous = null;
    render(state);
    return;
  }
  closeSubpage();
}

export function restoreLastSubpage() {
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem(SUBPAGE_KEY) || 'null'); } catch (e) {}
  if (!saved) return false;
  const title = String(saved.title || '');
  const route = String(saved.route || '');
  const savedArgs = saved.args && typeof saved.args === 'object' ? saved.args : {};
  const routes = window.__subpageRoutes || {};
  restoring = true;
  try {
    const registered = route && routeRegistry.get(route);
    if (registered) {
      registered.opener(savedArgs);
      return true;
    }
    if (route && typeof routes[route] === 'function') {
      routes[route]();
      return true;
    }
    const byRoute = {
      settings: () => window.openSettings && window.openSettings(),
      models: () => window.openModelManagement && window.openModelManagement(),
      personal: () => window.openPersonalInfo && window.openPersonalInfo(),
      wallet: () => window.openWallet && window.openWallet(),
      knowledge: () => window.openKnowledgeBase && window.openKnowledgeBase(),
      capabilities: () => window.openCapabilitySettings && window.openCapabilitySettings(),
      skills: () => window.openCapabilitySkillInfo && window.openCapabilitySkillInfo(),
      mcp: () => window.openCapabilityMcpInfo && window.openCapabilityMcpInfo(),
      schedule: () => window.openSchedule && window.openSchedule(),
      about: () => window.openAboutPage && window.openAboutPage(),
      node: () => window.openNodeIdentity && window.openNodeIdentity(),
      add_skill: () => window.__addSkillForm && window.__addSkillForm(),
      add_mcp: () => window.__addMcpForm && window.__addMcpForm(),
      add_api: () => window.__openAddApiModal && window.__openAddApiModal(),
    };
    if (route && byRoute[route]) {
      byRoute[route]();
      return true;
    }
    const byTitle = {
      '模型管理': () => window.openModelManagement && window.openModelManagement(),
      '设置': () => window.openSettings && window.openSettings(),
      '个人信息': () => window.openPersonalInfo && window.openPersonalInfo(),
      '积分中心': () => window.openWallet && window.openWallet(),
      '个人知识库': () => window.openKnowledgeBase && window.openKnowledgeBase(),
      '能力设置': () => window.openCapabilitySettings && window.openCapabilitySettings(),
      '技能': () => window.openCapabilitySkillInfo && window.openCapabilitySkillInfo(),
      'MCP': () => window.openCapabilityMcpInfo && window.openCapabilityMcpInfo(),
    };
    if (byTitle[title]) {
      byTitle[title]();
      return true;
    }
    return false;
  } finally {
    restoring = false;
  }
}

export function closeSubpage() {
  current = null;
  previous = null;
  try { localStorage.removeItem(SUBPAGE_KEY); } catch (e) {}
  const viewSubpage = document.getElementById('view-subpage');
  if (viewSubpage) {
    viewSubpage.classList.remove('active');
    viewSubpage.style.display = 'none';
  }

  const bottomNav = document.querySelector('.bottom-nav');
  const topBar = document.querySelector('.top-bar');
  if (bottomNav) bottomNav.style.display = 'flex';
  if (topBar) topBar.style.display = 'flex';

  if (window.__currentReturnAction && typeof window.__currentReturnAction === 'function') {
    const action = window.__currentReturnAction;
    window.__currentReturnAction = null;
    action();
  } else {
    window.__currentReturnAction = null;
  }
}

window.openSubpage = openSubpage;
window.closeSubpage = closeSubpage;
window.goBackSubpage = goBackSubpage;

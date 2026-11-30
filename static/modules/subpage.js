// static/modules/subpage.js
import { t } from './i18n.js';

const SUBPAGE_KEY = 'sases_active_subpage';

export function openSubpage(title, contentHtml, options = {}) {
  try {
    localStorage.setItem(SUBPAGE_KEY, JSON.stringify({ title: String(title || ''),
      route: String(options.route || '') }));
  } catch (e) {}
  const subpageTitle = document.getElementById('subpage-title');
  const subpageContent = document.getElementById('subpage-content');
  const viewSubpage = document.getElementById('view-subpage');
  
  if (!subpageTitle || !subpageContent) return;

  window.__currentReturnAction = options.returnAction || null;

  subpageTitle.textContent = title;
  subpageContent.innerHTML = contentHtml;
  
  if (viewSubpage) {
      viewSubpage.classList.add('active');
      viewSubpage.style.display = 'flex';
  }

  const backBtn = document.getElementById('subpage-back-btn');
  if (backBtn) {
      backBtn.onclick = closeSubpage;
  }

  const bottomNav = document.querySelector('.bottom-nav');
  const topBar = document.querySelector('.top-bar');
  if (bottomNav) bottomNav.style.display = 'none';
  if (topBar) topBar.style.display = 'none';

  const avatarEl = document.getElementById('subpage-avatar');
  if (avatarEl) {
    if (options.avatarHtml) {
      avatarEl.innerHTML = options.avatarHtml;
      avatarEl.style.display = 'flex';
    } else {
      avatarEl.style.display = 'none';
    }
  }

  const moreBtn = document.getElementById('subpage-more-btn');
  if (moreBtn) {
    if (options.showMore) {
      moreBtn.style.display = 'block';
      moreBtn.onclick = options.onMore || (() => alert(t('sp_more_wip')));
    } else {
      moreBtn.style.display = 'none';
      moreBtn.onclick = null;
    }
  }

  const rightBtn = document.getElementById('subpage-right-btn');
  if (rightBtn) {
    if (options.rightBtn) {
      rightBtn.textContent = options.rightBtn.text;
      rightBtn.style.display = 'block';
      rightBtn.onclick = options.rightBtn.onclick;
    } else {
      rightBtn.style.display = 'none';
      rightBtn.onclick = null;
    }
  }
}

export function restoreLastSubpage() {
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem(SUBPAGE_KEY) || 'null'); } catch (e) {}
  if (!saved) return false;
  const title = String(saved.title || '');
  const route = String(saved.route || '');
  const routes = window.__subpageRoutes || {};
  if (route && typeof routes[route] === 'function') {
    routes[route]();
    return true;
  }
  const byTitle = {
    '模型管理': () => window.openModelManagement && window.openModelManagement(),
    '设置': () => window.openSettings && window.openSettings(),
    '个人信息': () => window.openPersonalInfo && window.openPersonalInfo(),
    '积分中心': () => window.openWallet && window.openWallet(),
    '个人知识库': () => window.openKnowledgeBase && window.openKnowledgeBase(),
  };
  if (byTitle[title]) { byTitle[title](); return true; }
  return false;
}

export function closeSubpage() {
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

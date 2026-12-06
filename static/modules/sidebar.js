// static/modules/sidebar.js
import { t } from './i18n.js';
import { isCommunity } from './edition.js';
import { openMarketPage } from './market.js';
import { openToolMarket } from './tool_market.js';
import { openPersonalityPanel } from './personality.js?v=4';

export function initSideDrawer() {
  const hamburgerBtn = document.getElementById('hamburger-btn');
  const drawer = document.getElementById('side-drawer');
  const overlay = document.getElementById('side-drawer-overlay');
  if (!hamburgerBtn || !drawer || !overlay) return;

  hamburgerBtn.addEventListener('click', () => {
    updateSidebarTexts();
    drawer.style.display = 'block';
    setTimeout(() => drawer.classList.add('open'), 10);
  });

  overlay.addEventListener('click', () => {
    drawer.classList.remove('open');
    setTimeout(() => drawer.style.display = 'none', 300);
  });

  const menuLink = document.getElementById('menu-link');
  const menuHarness = document.getElementById('menu-harness');
  const menuMarket = document.getElementById('menu-market');
  const menuExternalApi = document.getElementById('menu-external-api');
  const menuPersonality = document.getElementById('menu-personality');
  const pollinationToggle = document.getElementById('pollination-toggle');
  isCommunity().then((_c) => { if (_c && menuMarket) menuMarket.remove(); });

  if (menuLink) {
    menuLink.addEventListener('click', () => {
      closeSideDrawer();
      const html = '<div style="height:calc(100% + 32px);margin:-16px;overflow:hidden;"><iframe src="/static/link.html?embed=1" title="SASES Link 节点" style="width:100%;height:100%;border:0;display:block;background:#0f141b;"></iframe></div>';
      if (window.openSubpage) window.openSubpage('SASES Link 节点', html);
      else window.open('/static/link.html', '_blank');
    });
  }
  if (menuHarness) {
    menuHarness.addEventListener('click', () => {
      closeSideDrawer();
      openToolMarket();
    });
  }
  if (menuMarket) {
    menuMarket.addEventListener('click', () => {
      closeSideDrawer();
      openMarketPage();
    });
  }
  if (menuPersonality) menuPersonality.addEventListener('click', () => { closeSideDrawer(); openPersonalityPanel(); });
  if (menuExternalApi) {
    menuExternalApi.addEventListener('click', () => {
      closeSideDrawer();
      setTimeout(() => {
        if (window.openCapabilitySettings) window.openCapabilitySettings();
        else if (window.__openExternalApiPage) window.__openExternalApiPage();
      }, 50);
    });
  }
  // v0.18.2: 授粉已自动化，移除手动开关

  // 初始更新文本
  updateSidebarTexts();

  // 监听语言变化
  window.addEventListener('langchange', updateSidebarTexts);
}

function updateSidebarTexts() {
  // 更新标题
  const headerSpan = document.querySelector('.side-drawer-header span');
  if (headerSpan) headerSpan.textContent = t('side_menu');

  // 更新各菜单项的标签文本
  const setLabel = (selector, key) => {
    const item = document.querySelector(selector);
    if (item) {
      // 找到除了图标和箭头以外的 span
      const labels = item.querySelectorAll('span:not(.menu-icon):not(.menu-arrow)');
      if (labels.length > 0) {
        // 通常只有一个标签，取第一个
        labels[0].textContent = t(key);
      }
    }
  };

  setLabel('#menu-child-window', 'side_child_window');
  setLabel('#menu-link', 'side_nodes');
  setLabel('#menu-personality', 'side_personality');
  setLabel('#menu-external-api', 'side_external_api');
  setLabel('#menu-harness', 'harness_tools');
  setLabel('#menu-pollination-switch', 'pollination_switch');
  setLabel('#menu-market', 'market');
  setLabel('#menu-mini-apps', 'mini_apps');
}

function closeSideDrawer() {
  const drawer = document.getElementById('side-drawer');
  if (drawer) {
    drawer.classList.remove('open');
    setTimeout(() => drawer.style.display = 'none', 300);
  }
}


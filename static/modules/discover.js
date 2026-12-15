// static/modules/discover.js
import { api } from './api.js';
import { t } from './i18n.js';

let initialized = false;

export function initDiscover() {
  if (initialized) return;
  initialized = true;

  const container = document.getElementById('discover-content');
  if (!container) return;

  renderDiscoverEntries(container);

  window.addEventListener('langchange', () => {
    renderDiscoverEntries(container);
  });
}

function renderDiscoverEntries(container) {
  // 智维空间暂时关闭；恢复时由宿主注入 window.SASES_ZHIWEI_ENABLED=true。
  const wisdomEnabled = true;
  const entries = [
    ...(wisdomEnabled ? [{ icon: '🌌', title: t('wisdom_space'), desc: t('discover_wisdom_desc'), action: 'wisdom' }] : []),
    { icon: '📷', title: t('scan'), desc: t('scan_qr_or_seed'), action: 'scan' },
    { icon: '🧠', title: t('ai_agents'), desc: t('agent_market'), action: 'agents' }
  ];

  let html = `<div class="me-menu">`;
  entries.forEach(entry => {
    html += `
      <div class="me-menu-item" data-entry="${entry.title}" data-action="${entry.action}">
        <span class="menu-icon">${entry.icon}</span>
        <div class="menu-text">
          <div class="menu-title">${entry.title}</div>
          <div class="menu-desc">${entry.desc}</div>
        </div>
      </div>
    `;
  });
  html += `</div>`;
  container.innerHTML = html;

  container.querySelectorAll('[data-entry]').forEach(item => {
    item.addEventListener('click', () => {
      const action = item.dataset.action;
      const title = item.dataset.entry;
      if (action === 'wisdom') {
        openWisdomMap();
      } else if (action === 'ai-circle') {
        openAiCircle(title);
      } else {
        window.openSubpage(title, `<div class="subpage-placeholder">${t('coming_soon')}</div>`);
      }
    });
  });
}

// ==================== 智维空间地图 ====================
let wisdomLoadSeq = 0;
let wisdomIconsCache = null;
let wisdomIconsPromise = null;

function applyMapUserAvatar() {
  const logo = document.getElementById('map-user-logo');
  if (!logo) return;
  const avatar = localStorage.getItem('sases_user_avatar') || '';
  logo.src = avatar || '/static/assets/sases-logo-transparent.svg';
  logo.classList.toggle('custom-avatar', !!avatar);
  logo.title = avatar ? '点击修改头像' : '点击设置头像';
  logo.onclick = function (ev) {
    ev.stopPropagation();
    try { window.closeSubpage(); } catch (e) {}
    if (window.activateMainView) window.activateMainView('me');
    setTimeout(function () { const el = document.getElementById('me-profile-main'); if (el) el.click(); }, 120);
  };
}

async function openWisdomMap() {
  const seq = ++wisdomLoadSeq;
  try { if (location.hash !== '#wisdom') history.replaceState(null, '', '#wisdom'); } catch (e) {}
  if (typeof window.onboarding?.report === 'function') {
    window.onboarding.report('open_wisdom');
  }

  window.openSubpage(t('wisdom_space'), `<div class="subpage-placeholder">${t('loading')}</div>`, { showMore: false, fullscreen: true, route: 'wisdom' });
  const mapData = await Promise.race([loadMapData(), new Promise(function(resolve){ setTimeout(function(){ resolve({credits:0, tasks:[], next_refresh_seconds:900}); }, 3000); })]);
  if (seq !== wisdomLoadSeq) return;
  let sceneObjects = [];
  try { sceneObjects = (await Promise.race([api.getSceneObjects(), new Promise(function(resolve){ setTimeout(function(){ resolve({objects:[]}); }, 3000); })])).objects || []; } catch (e) {}

  const html = `
    <div class="wisdom-map">
      <div class="wisdom-top-tabs">
        <button class="wisdom-tab active" data-wmap-tab="near">附近</button>
        <button class="wisdom-tab" data-wmap-tab="recommend">推荐</button>
        <button class="wisdom-tab" data-wmap-tab="market">市场</button>
      </div>
      <div class="map-header">
        <div class="map-stat">
          <span class="map-stat-label">${t('discover_points')}</span>
          <span class="map-stat-value" id="map-credits">${mapData.credits}</span>
        </div>
        <div class="map-stat">
          <span class="map-stat-label">${t('discover_refresh')}</span>
          <span class="map-stat-value" id="map-refresh-timer">--:--</span>
        </div>
      </div>
      
      <div class="map-canvas" id="map-canvas">
        <button id="wisdom-center-btn" class="wisdom-center-btn" title="回到中心">◎</button>
        <div id="wisdom-world">
        <div class="map-ring map-ring-near"></div>
        <div class="map-ring map-ring-mid"></div>
        <div class="map-ring map-ring-far"></div>
        <div class="map-ring map-ring-remote"></div>
        
        <div class="map-yunchong-node" id="map-yunchong-node">
          <div class="map-yunchong-icon">🎮</div>
          <div class="map-yunchong-label">${t('discover_yunchong_battle')}</div>
        </div>
        
        <div class="map-user">
          <img class="map-user-logo" id="map-user-logo" src="/static/assets/sases-logo-transparent.svg" alt="SASES" title="点击设置头像">
        </div>
        <div id="map-users-container"></div>
        <div id="map-demo-container"></div>
        
        <div id="map-nodes-container"></div>
        <div id="map-scene-container"></div>
        </div>
      </div>
      <div class="wisdom-right-rail">
        <button data-wmap-rail="friends">👥<span>好友</span></button>
        <button data-wmap-rail="messages">💬<span>消息</span></button>
        <button data-wmap-rail="kb">📚<span>知识库</span></button>
        <button data-wmap-rail="agents">🧠<span>智能体</span></button>
        <button data-wmap-rail="settings">⚙️<span>设置</span></button>
      </div>
      <div class="wisdom-bottom">
        <button data-wmap-nav="messages">消息</button>
        <button data-wmap-nav="agents">智能体</button>
        <button class="wisdom-add" id="wisdom-add-node">＋</button>
        <button data-wmap-nav="discover">发现</button>
        <button data-wmap-nav="me">我的</button>
      </div>
      
      <div class="map-legend">
        <span class="legend-item"><span class="legend-dot near"></span>0-100m</span>
        <span class="legend-item"><span class="legend-dot mid"></span>100-500m</span>
        <span class="legend-item"><span class="legend-dot far"></span>500m-1km</span>
        <span class="legend-item"><span class="legend-dot remote"></span>1km+</span>
      </div>
    </div>
  `;

  window.openSubpage(t('wisdom_space'), html, { showMore: false, fullscreen: true, route: 'wisdom' });
  applyMapUserAvatar();

  window.__wisdomData = mapData;
  window.__wisdomTasks = mapData.tasks || [];
  window.__wisdomSceneObjects = sceneObjects;
  window.__wisdomAfterRestore = function () {
    if (!window.__wisdomData) return;
    renderWisdomScene(window.__wisdomData, window.__wisdomSceneObjects || []);
    bindWisdomMapEvents();
  };
  renderWisdomScene(mapData, sceneObjects);
  bindWisdomMapEvents();
  startRefreshCountdown(mapData.next_refresh_seconds);

  document.getElementById('map-yunchong-node').onclick = () => openYunchongCamp();
}

async function loadMapData() {
  let credits = 0;
  let tasks = [];
  let refreshInfo = { next_refresh_seconds: 900 };

  try {
    const balanceData = await api.getBalance();
    credits = Math.floor(balanceData.balance || 0);
  } catch (e) {
    console.warn('加载积分失败', e);
  }

  try {
    const tasksData = await api.listYunchongTasks();
    tasks = tasksData.tasks || [];
  } catch (e) {
    console.warn('加载任务失败', e);
  }

  try {
    const refreshData = await api.getYunchongRefreshInfo();
    refreshInfo = refreshData;
  } catch (e) {
    console.warn('加载刷新信息失败', e);
  }

  return { credits, tasks, next_refresh_seconds: refreshInfo.next_refresh_seconds || 900 };
}

const RING_RADIUS = {
  near: 300,
  mid: 560,
  far: 880,
  remote: 1200
};

function getTaskRing(distance) {
  if (distance <= 100) return 'near';
  if (distance <= 500) return 'mid';
  if (distance <= 1000) return 'far';
  return 'remote';
}

function hashTaskId(value) {
  const s = String(value || '');
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
  return (h >>> 0);
}

function sceneSlot(kind, key, index, total) {
  const seed = hashTaskId(kind + '-' + String(key) + '-' + index);
  const cols = kind === 'user' ? 5 : 4;
  const rows = 3;
  const corners = kind === 'user' ? [0, 4, 10, 14] : [0, 3, 8, 11];
  const cell = index < 4 ? corners[index] : seed % (cols * rows);
  const col = cell % cols, row = Math.floor(cell / cols);
  const marginX = kind === 'user' ? 4 : 7;
  const marginY = kind === 'user' ? 6 : 7;
  const left = marginX + (col + 0.1 + ((seed >>> 4) % 780) / 1000) / cols * (100 - marginX * 2);
  const top = marginY + (row + 0.1 + ((seed >>> 12) % 780) / 1000) / rows * (100 - marginY * 2);
  return { left, top };
}

function renderWisdomScene(mapData, sceneObjects) {
  renderMapNodes(mapData);
  renderDemoNodes(mapData);
  renderSceneObjects(sceneObjects || []);
}

function renderSceneObjects(objects) {
  const box = document.getElementById('map-scene-container');
  if (!box) return;
  box.innerHTML = '';
  let officialIndex = 0;
  (objects || []).filter(o => o.visible_in_wisdom).slice(0, 24).forEach(function (o) {
    if (!o || !o.node_id) return;
    const el = document.createElement('button');
    el.className = 'wisdom-scene-object';
    const isOfficial = String(o.node_uid || '').startsWith('si.');
    if (isOfficial) {
      const ang = -Math.PI / 2 + officialIndex * (Math.PI * 2 / 6);
      officialIndex++;
      const radius = 190 + (officialIndex % 2) * 40;
      el.style.left = 'calc(50% + ' + Math.cos(ang) * radius + 'px)';
      el.style.top = 'calc(50% + ' + Math.sin(ang) * radius + 'px)';
    } else {
      el.style.left = 'calc(50% + ' + ((Number(o.x) || 0) - 250) * 0.55 + 'px)';
      el.style.top = 'calc(50% + ' + ((Number(o.y) || 0) - 200) * 0.55 + 'px)';
    }
    el.textContent = String(o.node_uid || '节点').replace(/^[^.]+\./, '');
    el.title = '打开节点编辑器';
    el.onclick = function (ev) {
      ev.stopPropagation();
      window.open('/static/node_editor.html?graph_uid=' + encodeURIComponent(o.graph_uid), '_blank');
    };
    box.appendChild(el);
  });
}

function renderMapNodes(mapData) {
  const container = document.getElementById('map-nodes-container');
  if (!container) return;

  container.innerHTML = '';

  if (mapData.tasks.length === 0) {
    const empty = document.createElement('div');
    empty.className = 'map-empty-hint';
    empty.textContent = t('discover_no_tasks');
    container.appendChild(empty);
    return;
  }

  const visibleTasks = mapData.tasks.slice(0, 24);
  const ringCounters = { near: 0, mid: 0, far: 0, remote: 0 };
  const ringTotals = { near: 0, mid: 0, far: 0, remote: 0 };
  visibleTasks.forEach(t => {
    const ring = getTaskRing(t.distance_meters);
    ringTotals[ring]++;
  });

  visibleTasks.forEach((task, taskIndex) => {
    const ring = getTaskRing(task.distance_meters);
    const slot = sceneSlot('task', task.id, taskIndex, visibleTasks.length);

    const node = document.createElement('div');
    node.className = `map-node map-node-${ring}`;
    node.style.left = slot.left + '%';
    node.style.top = slot.top + '%';
    node.dataset.taskId = task.id;

    const rarityColor = getRarityColor(task.pet_level);

    node.innerHTML = `
      <div class="map-node-icon" style="border-color:${rarityColor};">
        <svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="17" fill="${rarityColor}"/><text x="20" y="27" text-anchor="middle" font-size="22" font-weight="900" fill="#fff" font-family="Arial, sans-serif">!</text></svg>
      </div>
    `;

    node.onclick = (e) => {
      e.stopPropagation();
      openTaskPreview(task);
    };

    container.appendChild(node);
  });

  if (mapData.tasks.length > visibleTasks.length) {
    const more = document.createElement('button');
    more.className = 'map-more-tasks';
    more.textContent = '更多任务 +' + (mapData.tasks.length - visibleTasks.length);
    more.onclick = function (e) {
      e.stopPropagation();
      openTaskList(mapData.tasks.slice(visibleTasks.length));
    };
    container.appendChild(more);
  }
}

function openTaskList(tasks) {
  const html = '<div class="me-menu">' + tasks.map(function (task) {
    return '<div class="me-menu-item map-more-item" data-task-id="' + task.id + '" style="cursor:pointer"><div class="menu-text"><div class="menu-title">' + String(task.title || '解救任务') + '</div><div class="menu-desc">' + task.distance_meters + 'm · ' + String(task.difficulty || '') + ' · 宠物 ' + String(task.pet_level || '') + '</div></div><span class="menu-arrow">›</span></div>';
  }).join('') + '</div>';
  window.openSubpage('更多任务', html, { showMore: false, returnAction: function () { openWisdomMap(); } });
  setTimeout(function () {
    document.querySelectorAll('.map-more-item').forEach(function (el) {
      el.onclick = function () {
        const task = tasks.find(function (x) { return String(x.id) === el.dataset.taskId; });
        if (task) openTaskPreview(task);
      };
    });
  }, 100);
}


let wisdomCam = { x: 0, y: 0, k: 1 };

function applyWisdomCam() {
  const w = document.getElementById('wisdom-world');
  if (w) w.style.transform = 'translate(' + wisdomCam.x + 'px,' + wisdomCam.y + 'px) scale(' + wisdomCam.k + ')';
  const c = document.getElementById('map-canvas');
  if (c) { c.classList.toggle('wisdom-low-zoom', wisdomCam.k < 0.75); c.classList.toggle('wisdom-high-zoom', wisdomCam.k > 1.45); }
}

function focusWisdomNode(node, zoom) {
  const canvas = document.getElementById('map-canvas');
  if (!canvas || !node) return;
  const k = Math.max(0.5, Math.min(2.4, Number(zoom) || wisdomCam.k));
  const cx = node.offsetLeft + node.offsetWidth / 2;
  const cy = node.offsetTop + node.offsetHeight / 2;
  wisdomCam.k = k;
  wisdomCam.x = canvas.clientWidth / 2 - cx * k;
  wisdomCam.y = canvas.clientHeight / 2 - cy * k;
  applyWisdomCam();
  try {
    node.classList.add('center-pulse');
    setTimeout(function () { node.classList.remove('center-pulse'); }, 1200);
  } catch (e) {}
}

function resolveWisdomCollisions() {
  const canvas = document.getElementById('map-canvas');
  if (!canvas) return;
  const all = Array.from(canvas.querySelectorAll('.map-node, .wisdom-user-node, .wisdom-scene-object, .wisdom-facility-node'));
  if (!all.length) return;
  const movable = all.filter(function (el) { return !el.classList.contains('wisdom-facility-node') && !el.classList.contains('map-yunchong-node'); });
  const W = canvas.clientWidth, H = canvas.clientHeight;
  const pad = 14;
  for (let pass = 0; pass < 4; pass++) {
    let changed = false;
    for (let i = 0; i < movable.length; i++) {
      const a = movable[i];
      for (let j = 0; j < all.length; j++) {
        const b = all[j];
        if (a === b) continue;
        const ax = a.offsetLeft + a.offsetWidth / 2, ay = a.offsetTop + a.offsetHeight / 2;
        const bx = b.offsetLeft + b.offsetWidth / 2, by = b.offsetTop + b.offsetHeight / 2;
        const ox = (a.offsetWidth + b.offsetWidth) / 2 + pad - Math.abs(ax - bx);
        const oy = (a.offsetHeight + b.offsetHeight) / 2 + pad - Math.abs(ay - by);
        if (ox <= 0 || oy <= 0) continue;
        const dx = ox > oy ? (ax >= bx ? ox : -ox) : 0;
        const dy = oy >= ox ? (ay >= by ? oy : -oy) : 0;
        const nx = Math.max(8, Math.min(W - a.offsetWidth - 8, a.offsetLeft + dx));
        const ny = Math.max(8, Math.min(H - a.offsetHeight - 8, a.offsetTop + dy));
        a.style.left = nx + 'px';
        a.style.top = ny + 'px';
        changed = true;
      }
    }
    if (!changed) break;
  }
}

function fitWisdomAll() {
  const canvas = document.getElementById('map-canvas');
  const w = document.getElementById('wisdom-world');
  if (!canvas || !w) return;
  const nodes = Array.from(w.querySelectorAll('.map-node, .wisdom-user-node, .wisdom-facility-node, .wisdom-scene-object, .map-user'));
  if (!nodes.length) { wisdomCam = { x: 0, y: 0, k: 1 }; applyWisdomCam(); return; }
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  nodes.forEach(function (el) {
    if (el.offsetParent === null) return;
    const x = el.offsetLeft, y = el.offsetTop;
    minX = Math.min(minX, x); minY = Math.min(minY, y);
    maxX = Math.max(maxX, x + el.offsetWidth); maxY = Math.max(maxY, y + el.offsetHeight);
  });
  if (!isFinite(minX)) { wisdomCam = { x: 0, y: 0, k: 1 }; applyWisdomCam(); return; }
  const pad = 48;
  const bw = Math.max(1, maxX - minX + pad * 2), bh = Math.max(1, maxY - minY + pad * 2);
  const k = Math.max(0.45, Math.min(1.0, Math.min(canvas.clientWidth / bw, canvas.clientHeight / bh)));
  wisdomCam.k = k;
  wisdomCam.x = canvas.clientWidth / 2 - ((minX + maxX) / 2) * k;
  wisdomCam.y = canvas.clientHeight / 2 - ((minY + maxY) / 2) * k;
  applyWisdomCam();
}

function initWisdomCamera() {
  const canvas = document.getElementById('map-canvas');
  if (!canvas) return;
  if (canvas.dataset.camBound) { applyWisdomCam(); return; }
  canvas.dataset.camBound = '1';
  canvas.addEventListener('wheel', function (ev) {
    if (ev.target.closest('button')) return;
    ev.preventDefault();
    const r = canvas.getBoundingClientRect();
    const mx = ev.clientX - r.left, my = ev.clientY - r.top;
    const wx = (mx - wisdomCam.x) / wisdomCam.k, wy = (my - wisdomCam.y) / wisdomCam.k;
    wisdomCam.k = Math.max(0.5, Math.min(2.4, wisdomCam.k * (ev.deltaY < 0 ? 1.1 : 0.9)));
    wisdomCam.x = mx - wx * wisdomCam.k;
    wisdomCam.y = my - wy * wisdomCam.k;
    applyWisdomCam();
  }, { passive: false });
  let pan = null;
  canvas.addEventListener('pointerdown', function (ev) {
    if (ev.target !== canvas && ev.target.id !== 'wisdom-world') return;
    pan = { x: ev.clientX - wisdomCam.x, y: ev.clientY - wisdomCam.y };
    canvas.setPointerCapture(ev.pointerId);
  });
  canvas.addEventListener('pointermove', function (ev) {
    if (!pan) return;
    wisdomCam.x = ev.clientX - pan.x;
    wisdomCam.y = ev.clientY - pan.y;
    applyWisdomCam();
  });
  canvas.addEventListener('pointerup', function () { pan = null; });
  canvas.addEventListener('click', function (ev) {
    const node = ev.target.closest('.map-node, .wisdom-user-node, .wisdom-facility-node, .wisdom-manifest-node');
    if (node) focusWisdomNode(node);
  }, true);
  const center = document.getElementById('wisdom-center-btn');
  if (center) center.onclick = function () {
    const user = document.querySelector('.map-user');
    if (user) focusWisdomNode(user, 1);
    else { wisdomCam = { x: 0, y: 0, k: 1 }; applyWisdomCam(); }
  };
  requestAnimationFrame(function () {
    if (!canvas.dataset.initialFit) {
      canvas.dataset.initialFit = '1';
      wisdomCam = { x: 0, y: 0, k: 1 };
      applyWisdomCam();
      resolveWisdomCollisions();
      if (document.querySelector('.map-node, .wisdom-scene-object, .map-user')) fitWisdomAll();
    } else {
      applyWisdomCam();
    }
  });
}

async function openNodeMarket() {
  let listings = [], assets = [];
  try { listings = (await api.listNodeListings()).listings || []; } catch (e) {}
  try { assets = (await api.getNodeAssets()).assets || []; } catch (e) {}
  const by = {}; assets.forEach(a => by[a.node_uid] = a);
  let orders = [];
  try { orders = (await api.listNodeOrders()).orders || []; } catch (e) {}
  const listingsHtml = listings.length ? listings.map(function (l) {
    const a = by[l.node_uid] || {};
    return '<div class="node-market-card"><div class="node-market-title">' + String(a.title || l.node_uid) + '</div><div class="node-market-meta">' + String(l.seller_sases_id || '') + ' · ' + String(l.price || 0) + ' 积分</div><button data-buy="' + l.listing_id + '" data-price="' + l.price + '">购买</button></div>';
  }).join('') : '<div class="node-market-empty">暂无挂单</div>';
  const ordersHtml = orders.length ? '<div class="node-market-orders"><div class="node-market-orders-title">我的订单</div>' + orders.map(function (o) {
    const a = by[o.node_uid] || {};
    const refund = o.status === 'pending' ? '<button class="ghost" data-refund="' + o.order_id + '">退款</button>' : '';
    return '<div class="node-market-order"><span>' + String(a.title || o.node_uid) + '</span><span>' + String(o.status) + '</span><span>' + String(o.price || 0) + ' 积分</span>' + refund + '</div>';
  }).join('') + '</div>' : '';
  const html = '<div class="node-market">' + listingsHtml + ordersHtml + '</div>';
  window.openSubpage('节点市场', html, { showMore: false, returnAction: () => openWisdomMap() });
  setTimeout(function () {
    document.querySelectorAll('[data-buy]').forEach(function (btn) {
      btn.onclick = async function () {
        btn.disabled = true;
        try {
          const q = await api.quoteNodeOrder(btn.dataset.buy);
          if (!confirm('确认购买？价格 ' + q.total + ' 积分（平台费 ' + q.fee + '）')) { btn.disabled = false; return; }
          const order = await api.createNodeOrder(btn.dataset.buy);
          await api.confirmNodeOrder(order.order_id);
          alert('购买成功，已获得节点授权');
          window.closeSubpage();
        } catch (e) { alert('购买失败：' + (e.message || e)); btn.disabled = false; }
      };
    });
    document.querySelectorAll('[data-refund]').forEach(function (btn) {
      btn.onclick = async function () {
        btn.disabled = true;
        try { await api.refundNodeOrder(btn.dataset.refund); alert('已退款'); window.closeSubpage(); }
        catch (e) { alert('退款失败：' + (e.message || e)); btn.disabled = false; }
      };
    });
  }, 100);
}

function bindWisdomMapEvents() {
  document.querySelectorAll('[data-wmap-tab]').forEach(function (b) {
    b.onclick = function () {
      document.querySelectorAll('[data-wmap-tab]').forEach(x => x.classList.remove('active'));
      b.classList.add('active');
      if (b.dataset.wmapTab === 'market') { openNodeMarket(); return; }
      const box = document.getElementById('map-users-container');
      if (box) box.style.opacity = b.dataset.wmapTab === 'recommend' ? '0.85' : '1';
      const tasks = ((window.__wisdomData && window.__wisdomData.tasks) || window.__wisdomTasks || []).slice();
      if (b.dataset.wmapTab === 'recommend') {
        tasks.sort((a, c) => String(c.pet_level || '').localeCompare(String(a.pet_level || '')) || Number(a.distance_meters || 0) - Number(c.distance_meters || 0));
      } else {
        tasks.sort((a, c) => Number(a.distance_meters || 0) - Number(c.distance_meters || 0));
      }
      renderMapNodes({ tasks: tasks });
      resolveWisdomCollisions();
    };
  });
  const add = document.getElementById('wisdom-add-node');
  if (add) add.onclick = openWisdomAddNode;
  document.querySelectorAll('[data-wmap-rail]').forEach(function (b) {
    b.onclick = function () {
      const k = b.dataset.wmapRail;
      if (k === 'friends' && window.activateMainView) window.activateMainView('contacts');
      else if (k === 'messages' && window.activateMainView) window.activateMainView('messages');
      else if (k === 'kb' && window.openKnowledgeBase) window.openKnowledgeBase();
      else if (k === 'agents' && window.activateMainView) window.activateMainView('contacts');
      else if (k === 'settings' && window.openSettings) window.openSettings();
    };
  });
  document.querySelectorAll('[data-wmap-nav]').forEach(function (b) {
    b.onclick = function () {
      const k = b.dataset.wmapNav;
      if (window.activateMainView) window.activateMainView(k === 'me' ? 'me' : (k === 'agents' ? 'contacts' : k));
    };
  });
  initWisdomCamera();
}

function openWisdomAddNode() {
  const html = '<div class="me-menu">' +
    '<div class="me-menu-item" data-add="editor">🧩 打开节点编辑器</div>' +
    '<div class="me-menu-item" data-add="task">📌 发布任务节点</div>' +
    '<div class="me-menu-item" data-add="facility">🏪 添加基础设施</div>' +
    '<div class="me-menu-item" data-add="pet">🐾 添加宠物</div>' +
    '<div class="me-menu-item" data-add="user">👤 添加用户节点</div>' +
    '</div>';
  window.openSubpage('添加节点', html, { showMore: false, returnAction: () => openWisdomMap() });
  setTimeout(function () {
    document.querySelectorAll('[data-add]').forEach(function (el) {
      el.onclick = function () {
        if (el.dataset.add === 'editor') {
          
          window.openSubpage('节点编辑器', '<div class="embedded-editor"><iframe class="node-editor-frame" id="node-editor-frame" src="/static/node_editor.html?embed=1" title="节点编辑器"></iframe><div class="embedded-editor-bar"><div class="embedded-editor-capsules"><button data-embed="agi">✨ AGI</button><button data-embed="nodes">＋ 节点</button><button data-embed="run">▶ 运行</button></div><input id="embedded-editor-cmd" placeholder="直接说你要做什么"><button id="embedded-editor-send">发送</button></div></div>', { fullscreen: true, showMore: false, returnAction: () => openWisdomMap() });
          setTimeout(function () {
            const send = document.getElementById('embedded-editor-send');
            const input = document.getElementById('embedded-editor-cmd');
            if (!send || !input) return;
            const go = function () {
              const text = input.value.trim();
              if (!text) return;
              const frame = document.getElementById('node-editor-frame');
              if (frame && frame.contentWindow) frame.contentWindow.postMessage({ type: 'sases-command', text: text }, '*');
              input.value = '';
            };
            send.onclick = go;
            input.onkeydown = function (e) { if (e.key === 'Enter') go(); };
            const post = function (action) {
              const frame = document.getElementById('node-editor-frame');
              if (frame && frame.contentWindow) frame.contentWindow.postMessage({ type: 'sases-ui', action: action }, '*');
            };
            if (window.__embeddedEditorStateHandler) window.removeEventListener('message', window.__embeddedEditorStateHandler);
            window.__embeddedEditorStateHandler = function (ev) {
              if (!ev.data || ev.data.type !== 'sases-state') return;
              if (!document.getElementById('node-editor-frame')) return;
              const title = document.getElementById('subpage-title');
              if (title) title.textContent = '节点编辑器 · ' + ev.data.nodes + ' 节点';
            };
            window.addEventListener('message', window.__embeddedEditorStateHandler);
            document.querySelectorAll('[data-embed]').forEach(function (b) {
              b.onclick = function () {
                if (b.dataset.embed === 'agi') { input.focus(); return; }
                post(b.dataset.embed === 'nodes' ? 'palette' : 'run');
              };
            });
          }, 100);
          return;
        }
        window.closeSubpage();
        setTimeout(function () {
          const demo = document.createElement('div');
          demo.className = 'wisdom-demo-node';
          demo.style.left = (30 + Math.random() * 40) + '%';
          demo.style.top = (30 + Math.random() * 35) + '%';
          demo.textContent = el.textContent.trim();
          demo.title = 'Demo 节点';
          demo.onclick = function () { alert('Demo 节点：暂未开放实际内容'); };
          (document.getElementById('map-demo-container') || document.getElementById('map-canvas')).appendChild(demo);
        }, 1000);
      };
    });
  }, 100);
}

async function renderDemoNodes(mapData) {
  const users = document.getElementById('map-users-container');
  if (!users) return;
  users.innerHTML = '';
  let manifest = wisdomIconsCache;
  if (!manifest) {
    try {
      if (!wisdomIconsPromise) wisdomIconsPromise = fetch('/static/assets/wisdom/users/manifest.json').then(r => r.json());
      manifest = await wisdomIconsPromise;
      wisdomIconsCache = manifest;
    } catch (e) {
      return;
    }
  }
  const icons = (manifest && manifest.icons) || [];
  const rings = [300,300,300, 560,560,560,560, 880,880,880, 1150,1150,1150,1150];
  icons.forEach(function (item, i) {
    const el = document.createElement('div');
    el.className = 'wisdom-user-node';
    const slot = sceneSlot('user', item.id || item.label || i, i, icons.length);
    el.style.left = slot.left + '%';
    el.style.top = slot.top + '%';
    el.innerHTML = '<img src="' + item.icon + '" alt=""><span>' + item.label + '</span>';
    el.onclick = function (e) { e.stopPropagation(); alert(item.label + ' · Demo 用户节点'); };
    users.appendChild(el);
  });

  const demo = document.getElementById('map-demo-container');
  if (!demo) return;
  demo.innerHTML = '';
  try {
    const facilities = (await api.listBaseFacilities()).facilities || [];
    facilities.slice(0, 4).forEach(function (f, i) {
      const el = document.createElement('div');
      el.className = 'wisdom-facility-node';
      const ang = -Math.PI / 2 + i * (Math.PI * 2 / 4) + 0.18;
      const radius = 190 + (i % 2) * 32;
      el.style.left = 'calc(50% + ' + Math.cos(ang) * radius + 'px)';
      el.style.top = 'calc(50% + ' + Math.sin(ang) * radius + 'px)';
      el.innerHTML = '<b>🏪</b><span>' + String(f.facility_type || '基础设施') + '</span>';
      el.onclick = function () { alert('基础设施 Demo：暂未开放实际产出'); };
      demo.appendChild(el);
    });
  } catch (e) {}
  try {
    const ms = (await api.getNodeRecommendations()).items || [];
    ms.slice(0, 4).forEach(function (m, i) {
      const el = document.createElement('div');
      el.className = 'wisdom-manifest-node';
      el.style.left = (18 + i * 16) + '%';
      el.style.top = (40 + (i % 2) * 12) + '%';
      el.innerHTML = '<b>🧩</b><span>' + String(m.title || m.node_uid) + '</span>';
      el.onclick = async function (e) {
        e.stopPropagation();
        try {
          const a = await api.getNodeAvailability(m.node_uid);
          if (m.availability === 'remote' || a.source === 'wisdom') {
            if (!confirm('调用远程节点 ' + String(m.title || m.node_uid) + ' ？')) return;
            const inv = await api.invokeNode(m.node_uid, {});
            if (!inv || !inv.ok) { alert('远程调用创建失败'); return; }
            let st = null;
            for (let i = 0; i < 30; i++) {
              await new Promise((r) => setTimeout(r, 1000));
              st = await api.getNodeInvocation(inv.invocation_id);
              if (st && (st.status === 'completed' || st.status === 'failed')) break;
            }
            if (st && st.status === 'completed') {
              alert('远程节点调用完成：' + String(st.result_json || '').slice(0, 500));
            } else if (st && st.status === 'failed') {
              alert('远程节点调用失败：' + String(st.error || ''));
            } else {
              alert('调用已提交，节点未在 30 秒内完成');
            }
            return;
          }
          if (!a.online) { alert('节点离线，暂时无法打开'); return; }
          const d = await api.getNodeContent(m.node_uid);
          const g = d.graph || {};
          window.open('/static/node_editor.html?graph_uid=' + encodeURIComponent(g.graph_uid) + '&readonly=1', '_blank');
        } catch (err) { alert('节点调用失败：' + String(err && err.message || err)); }
      };
      demo.appendChild(el);
    });
  } catch (e) {}
  try {
    const pets = (await api.getPetList()).pets || [];
    pets.slice(0, 4).forEach(function (p, i) {
      const el = document.createElement('div');
      el.className = 'wisdom-pet-node';
      el.style.left = (68 - i * 12) + '%';
      el.style.top = (66 + (i % 2) * 12) + '%';
      el.innerHTML = '<b>🐾</b><span>' + String(p.pet_name || '宠物') + '</span>';
      el.onclick = function () { alert('宠物：' + (p.pet_name || '')); };
      demo.appendChild(el);
    });
  } catch (e) {}
}

function openTaskPreview(task) {
  const rarityColor = getRarityColor(task.pet_level);
  const diffLabel = { low: t('difficulty_low'), medium: t('difficulty_medium'), high: t('difficulty_high') }[task.difficulty] || task.difficulty;
  const energyText = task.energy_cost > 0 ? t('discover_energy_cost').replace('{n}', task.energy_cost) : t('discover_free');

  const html = `
    <div class="task-preview">
      <div class="task-preview-header">
        <div class="task-preview-icon" style="border-color:${rarityColor};">🐾</div>
        <div class="task-preview-title">${task.title}</div>
      </div>
      
      <div class="task-preview-info">
        <div class="task-preview-row">
          <span class="task-preview-label">${t('discover_distance')}</span>
          <span class="task-preview-value">${task.distance_meters} ${t('unit_meter')}</span>
        </div>
        <div class="task-preview-row">
          <span class="task-preview-label">${t('discover_difficulty')}</span>
          <span class="task-preview-value">${diffLabel}</span>
        </div>
        <div class="task-preview-row">
          <span class="task-preview-label">${t('discover_rescuable')}</span>
          <span class="task-preview-value" style="color:${rarityColor};">${t('discover_pet_level').replace('{n}', task.pet_level)}</span>
        </div>
        <div class="task-preview-row">
          <span class="task-preview-label">${t('discover_cost')}</span>
          <span class="task-preview-value">${energyText}</span>
        </div>
      </div>
      
      <div class="task-preview-desc">
        ${task.detail || t('discover_no_detail')}
      </div>
      
      <div class="task-preview-actions">
        <button class="task-preview-btn-cancel" id="task-preview-cancel">${t('cancel')}</button>
        <button class="task-preview-btn-start" id="task-preview-start">${t('discover_start_rescue')}</button>
      </div>
    </div>
  `;

  window.openSubpage(t('discover_task_detail'), html, {
    showMore: false,
    returnAction: () => openWisdomMap()
  });

  document.getElementById('task-preview-cancel').onclick = () => {
    window.closeSubpage();
  };

  document.getElementById('task-preview-start').onclick = async () => {
    const startBtn = document.getElementById('task-preview-start');
    startBtn.disabled = true;
    startBtn.textContent = t('discover_processing');

    try {
      const result = await api.acceptYunchongTask(task.id);
      if (!result.success) {
        alert(result.message || t('discover_cannot_accept'));
        startBtn.disabled = false;
        startBtn.textContent = t('discover_start_rescue');
        return;
      }

      openYunchongRescue(task.id);
    } catch (e) {
      alert(t('discover_op_failed') + e.message);
      startBtn.disabled = false;
      startBtn.textContent = t('discover_start_rescue');
    }
  };
}

// ==================== 抓宠页面 ====================
function openYcTaskSheet(task) {
  const old = document.getElementById('ycTaskSheet');
  if (old) old.remove();
  const diff = { low: '低', medium: '中', high: '高' }[task.difficulty] || task.difficulty || '';
  const overlay = document.createElement('div');
  overlay.id = 'ycTaskSheet';
  overlay.className = 'yc-sheet-overlay';
  overlay.innerHTML = `
    <div class="yc-sheet">
      <div class="yc-sheet-head"><b>${task.title}</b><button id="yc-sheet-close">×</button></div>
      <div class="yc-sheet-meta">${task.pet_level} · ${task.distance_meters}m · 难度 ${diff} · 能量 ${task.energy_cost || 0}</div>
      <div class="yc-sheet-detail">${task.detail || '暂无详情'}</div>
      <div class="yc-sheet-actions"><button id="yc-sheet-cancel" class="ghost">取消</button><button id="yc-sheet-start">开始救援</button></div>
    </div>`;
  document.body.appendChild(overlay);
  const close = function () { overlay.remove(); };
  overlay.onclick = function (ev) { if (ev.target === overlay) close(); };
  document.getElementById('yc-sheet-close').onclick = close;
  document.getElementById('yc-sheet-cancel').onclick = close;
  document.getElementById('yc-sheet-start').onclick = async function () {
    const btn = this;
    btn.disabled = true;
    btn.textContent = '接取中…';
    try {
      const result = await api.acceptYunchongTask(task.id);
      if (!result.success) { btn.disabled = false; btn.textContent = '开始救援'; alert(result.message || '无法接取'); return; }
      close();
      openYunchongRescue(task.id);
    } catch (e) {
      btn.disabled = false;
      btn.textContent = '开始救援';
      alert('接取失败：' + e.message);
    }
  };
}

async function openYunchongRescue(taskId) {
  let task = null;
  let agents = [];
  let usage = null;

  try {
    task = await api.getYunchongTask(taskId);
  } catch (e) {
    alert(t('discover_load_task_failed') + e.message);
    return;
  }

  try {
    const agentsResp = await api.listMyAgents();
    agents = agentsResp.agents || [];
  } catch (e) {
    console.warn('加载智能体失败', e);
  }

  try {
    usage = await api.getYunchongOfficialUsage();
  } catch (e) {
    console.warn('加载官方助手信息失败', e);
  }

  const rarityColor = getRarityColor(task.pet_level);
  const diffLabel = { low: t('ds_low'), medium: t('ds_medium'), high: t('ds_high') }[task.difficulty] || task.difficulty;
  const attempts = task.attempts || 0;
  const isGuaranteeNext = attempts >= 3;

  const remainingFree = usage ? usage.remaining_free : 3;
  const needPay = usage ? usage.need_pay : false;

  let officialDesc = `${t('dst_free_left')}${remainingFree}/3 ${t('dst_times')}`;
  if (needPay) {
    officialDesc += ` · ${t('dst_extra_cost')}`;
  }

  let agentOptionsHtml = `
    <div class="agent-option-item selected" data-agent-id="" data-official="1">
      <div class="agent-option-icon">🎓</div>
      <div class="agent-option-info">
        <div class="agent-option-name">${t('dst_official')}</div>
        <div class="agent-option-desc">${officialDesc}</div>
      </div>
      <div class="agent-option-check">✓</div>
    </div>
  `;
  agents.forEach(agent => {
    agentOptionsHtml += `
      <div class="agent-option-item" data-agent-id="${agent.agent_id}" data-official="0">
        <div class="agent-option-icon">🤖</div>
        <div class="agent-option-info">
          <div class="agent-option-name">${agent.name}</div>
          <div class="agent-option-desc">${agent.description || t('ds_my_agent')}</div>
        </div>
        <div class="agent-option-check">✓</div>
      </div>
    `;
  });

  const guaranteeHint = isGuaranteeNext
    ? `<div style="background:#e8f5e9;color:#2e7d32;padding:10px 12px;border-radius:8px;margin:0 12px 12px;font-size:13px;">✨ ${t('dst_tried')} ${attempts} ${t('dst_times')}, ${t('dst_guarantee')}</div>`
    : '';

  const html = `
    <div class="rescue-detail-header">
      <div class="rescue-pet-icon" style="border-color:${rarityColor};">🐾</div>
      <div class="rescue-pet-info">
        <div class="rescue-task-title">${task.title}</div>
        <div class="rescue-task-meta">${t('dst_difficulty')}${diffLabel} · ${t('dst_distance')}${task.distance_meters}${t('unit_meter')} · ${t('dst_rescuable')}<span style="color:${rarityColor};">${task.pet_level} ${t('dst_level_pet')}</span></div>
      </div>
    </div>

    ${guaranteeHint}

    <div class="section-title">${t('dst_task_desc')}</div>
    <div class="rescue-detail-desc">
      ${task.detail || t('ds_no_detail')}
    </div>

    <div class="section-title">${t('dst_choose_agent')}</div>
    <div class="agent-options" id="agent-options">
      ${agentOptionsHtml}
    </div>

    <div id="rescue-process-container"></div>

    <div style="padding:12px;display:flex;gap:8px;">
      <button class="save-btn" id="rescue-start-btn" style="flex:2;padding:14px;font-size:15px;">🐾 ${t('dst_start')}</button>
      <button id="rescue-abandon-btn" style="flex:1;padding:14px;font-size:14px;background:#f5f5f5;color:#ff3b30;border:none;border-radius:8px;">${t('discover_abandon')}</button>
    </div>
  `;

  window.openSubpage(t('ds_task_title'), html, {
    showMore: false,
    returnAction: () => openWisdomMap()
  });

  let selectedAgentId = null;
  let useOfficial = true;

  document.querySelectorAll('.agent-option-item').forEach(item => {
    item.onclick = () => {
      if (item.classList.contains('disabled')) return;
      document.querySelectorAll('.agent-option-item').forEach(i => i.classList.remove('selected'));
      item.classList.add('selected');
      selectedAgentId = item.dataset.agentId || null;
      useOfficial = item.dataset.official === '1';
    };
  });

  let lastFailureReason = null;

  document.getElementById('rescue-start-btn').onclick = async () => {
    const startBtn = document.getElementById('rescue-start-btn');
    const abandonBtn = document.getElementById('rescue-abandon-btn');
    startBtn.disabled = true;
    abandonBtn.disabled = true;
    startBtn.textContent = t('ds_rescuing');
    document.querySelectorAll('.agent-option-item').forEach(i => i.classList.add('disabled'));

    const processContainer = document.getElementById('rescue-process-container');
    processContainer.innerHTML = '';

    try {
      const analyzeLabel = lastFailureReason ? t('ds_reanalyzing') : t('ds_analyzing');
      addProcessStep(processContainer, 'analyzing', analyzeLabel);

      const analyzeResult = await api.analyzeYunchongTask(
        taskId, selectedAgentId, lastFailureReason, useOfficial
      );

      if (!analyzeResult.success) {
        updateProcessStep(processContainer, 'analyzing', 'failed', analyzeResult.message || t('ds_analyze_failed'));
        resetStartButton(startBtn, abandonBtn, t('ds_rescue_again'));
        return;
      }

      if (analyzeResult.official_agent_usage) {
        const usageInfo = analyzeResult.official_agent_usage;
        let usageText = '';
        if (usageInfo.free) {
          usageText = `${t('dst_use_official_free')}${usageInfo.remaining_free} ${t('dst_times')}`;
        } else {
          usageText = `${t('dst_use_official_cost')}${usageInfo.consumed_compute} ${t('dst_compute')}`;
        }
        addProcessStep(processContainer, 'usage', 'ℹ️ ' + usageText, '');
      }

      const sourceLabel = analyzeResult.source === 'knowledge_base'
        ? '✅ ' + t('ds_kb_reuse')
        : (analyzeResult.is_appeal ? '✅ ' + t('ds_regenerated') : '✅ ' + t('ds_generated'));
      updateProcessStep(processContainer, 'analyzing', 'success', sourceLabel);

      addProcessStep(processContainer, 'solution', t('ds_solution_label'), analyzeResult.solution);

      addProcessStep(processContainer, 'verifying', t('ds_verifying'));
      const verifyResult = await api.verifyYunchongTask(taskId);

      if (!verifyResult.success) {
        updateProcessStep(processContainer, 'verifying', 'failed', verifyResult.message || t('ds_verify_failed'));
        lastFailureReason = verifyResult.verification?.reason || verifyResult.message || '';

        if (verifyResult.comfort_reward) {
          const cr = verifyResult.comfort_reward;
          let rewardText = `${t('dst_sunlight_plus')}${cr.sunlight}`;
          if (cr.exp_small) rewardText += ` · ${t('dst_exp_small_plus')}${cr.exp_small}`;
          addProcessStep(processContainer, 'comfort', '💊 ' + t('ds_comfort'), rewardText);
        }

        const nextAttempts = (verifyResult.attempts || 0) + 1;
        if (nextAttempts >= 3) {
          addProcessStep(processContainer, 'hint', '💡 ' + t('ds_hint_label'), t('ds_hint_guarantee'));
        } else {
          addProcessStep(processContainer, 'hint', '💡 ' + t('ds_hint_label'), t('ds_hint_retry'));
        }

        resetStartButton(startBtn, abandonBtn, t('ds_rescue_again'));
        return;
      }

      updateProcessStep(processContainer, 'verifying', 'success', t('ds_verify_ok'));

      const reward = verifyResult.reward || {};
      const pet = verifyResult.pet || {};
      const guaranteedTag = verifyResult.is_guaranteed ? t('ds_guaranteed') : '';
      addProcessStep(processContainer, 'reward', '🎉 ' + t('ds_success') + guaranteedTag + '！', `
        ${t('ds_got_pet')}<strong>${pet.name || t('ds_unknown')}</strong>（${pet.rarity || ''}${t('ds_level_suffix')} · ${pet.camp || ''} · ${pet.element || ''}）
        <br>${t('ds_sunlight')}${reward.sunlight || 0}
        <br>${t('ds_exp_capsule')}${(reward.exp_small || 0) + (reward.exp_medium || 0) + (reward.exp_large || 0)}
        <br>${t('ds_universal_key')}${reward.universal_key || 0}
        ${verifyResult.kb_id ? '<br><span style="color:#34c759;">✅ ' + t('ds_saved_kb') + '</span>' : ''}
      `);

      startBtn.textContent = t('ds_done');
      startBtn.style.background = '#34c759';
      abandonBtn.style.display = 'none';

      if (typeof window.onboarding?.report === 'function') {
        window.onboarding.report('complete_rescue');
      }

    } catch (e) {
      addProcessStep(processContainer, 'error', '❌ ' + t('ds_error') + e.message, '');
      resetStartButton(startBtn, abandonBtn, t('ds_retry'));
    }
  };

  document.getElementById('rescue-abandon-btn').onclick = async () => {
    if (!confirm(t('discover_confirm_abandon'))) return;
    try {
      await api.abandonYunchongTask(taskId);
      alert(t('discover_abandoned'));
      openWisdomMap();
    } catch (e) {
      alert(t('discover_abandon_failed') + e.message);
    }
  };
}

function resetStartButton(btn, abandonBtn, text) {
  btn.disabled = false;
  btn.textContent = text;
  if (abandonBtn) abandonBtn.disabled = false;
  document.querySelectorAll('.agent-option-item').forEach(i => i.classList.remove('disabled'));
}

function addProcessStep(container, key, title, content) {
  const div = document.createElement('div');
  div.className = 'process-step';
  div.dataset.stepKey = key;
  div.innerHTML = `
    <div class="process-step-title">${title}</div>
    ${content ? `<div class="process-step-content">${content}</div>` : ''}
  `;
  container.appendChild(div);
  container.scrollIntoView({ behavior: 'smooth', block: 'end' });
}

function updateProcessStep(container, key, status, message) {
  const step = container.querySelector(`[data-step-key="${key}"]`);
  if (!step) return;
  step.classList.add(status);
  const titleEl = step.querySelector('.process-step-title');
  if (titleEl) {
    const icon = status === 'success' ? '✅ ' : status === 'failed' ? '❌ ' : '';
    titleEl.textContent = icon + titleEl.textContent.replace(/^[✅❌]\s*/, '');
  }
  if (message) {
    const contentEl = step.querySelector('.process-step-content');
    if (contentEl) {
      contentEl.textContent = message;
    } else {
      const div = document.createElement('div');
      div.className = 'process-step-content';
      div.textContent = message;
      step.appendChild(div);
    }
  }
}

// ==================== 云宠战役主页 ====================
async function openYunchongCamp() {
  let tasks = [];
  let refresh = null;
  try {
    const [taskResp, refreshResp] = await Promise.all([
      api.listYunchongTasks(),
      api.getYunchongRefreshInfo()
    ]);
    tasks = taskResp.tasks || [];
    refresh = refreshResp || null;
  } catch (e) {
    console.warn('load yunchong tasks failed', e);
  }

  const statusText = function (task) {
    if (task.status === 'available') return '可接取';
    if (task.status === 'accepted') return '进行中';
    if (task.status === 'completed') return '已完成';
    return task.status || '';
  };
  const diffText = function (d) {
    return { low: '低', medium: '中', high: '高' }[d] || d || '';
  };
  const cards = tasks.length ? tasks.map(function (task) {
    return `<button class="yc-task-card" data-task-id="${task.id}" data-diff="${task.difficulty || ''}" data-distance="${Number(task.distance_meters)||0}" data-rank="${{low:1,medium:2,high:3}[task.difficulty]||9}">
      <div class="yc-task-main">
        <div class="yc-task-title">${task.title}</div>
        <div class="yc-task-meta">${task.pet_level} · ${task.distance_meters}m · 难度 ${diffText(task.difficulty)}</div>
      </div>
      <div class="yc-task-side"><span class="yc-task-status">${statusText(task)}</span><span class="yc-task-arrow">›</span></div>
    </button>`;
  }).join('') : `<div class="yc-empty">今日暂无战役<br><span>点上方刷新获取新批次</span></div>`;

  const html = `
    <div class="yc-camp">
      <div class="yc-hero">
        <div class="yc-hero-kicker">云宠战役</div>
        <div class="yc-hero-title">今日战役 <span>${tasks.length}</span></div>
        <div class="yc-hero-sub">剩余刷新 <span id="map-refresh-timer">--:--</span> <button id="yc-refresh-btn" class="yc-hero-refresh">刷新</button></div>
      </div>
      <div class="yc-section-head"><b>战役任务</b><span>点击任务查看并接取</span></div>
      <div class="yc-filters"><button class="yc-filter active" data-diff="all">全部</button><button class="yc-filter" data-diff="low">低难度</button><button class="yc-filter" data-diff="medium">中难度</button><button class="yc-filter" data-diff="high">高难度</button><select id="yc-sort" class="yc-sort"><option value="distance">距离优先</option><option value="rank">难度优先</option></select></div>
      <div class="yc-task-list">${cards}</div>
      <div class="yc-secondary">
        <button data-yc="pets">🐾 我的宠物</button>
        <button data-yc="base">🏠 基地</button>
      </div>
    </div>`;

  window.openSubpage('云宠战役', html, { showMore: false, returnAction: () => openWisdomMap() });
  if (refresh && Number(refresh.next_refresh_seconds) > 0) startRefreshCountdown(Number(refresh.next_refresh_seconds), () => openYunchongCamp());

  document.querySelectorAll('.yc-filter').forEach(function (btn) {
    btn.onclick = function () {
      document.querySelectorAll('.yc-filter').forEach(function (b) { b.classList.toggle('active', b === btn); });
      const diff = btn.dataset.diff;
      document.querySelectorAll('.yc-task-card').forEach(function (card) {
        card.hidden = diff !== 'all' && card.dataset.diff !== diff;
      });
    };
  });
  const sort = document.getElementById('yc-sort');
  if (sort) sort.onchange = function () {
    const list = document.querySelector('.yc-task-list');
    if (!list) return;
    const cards = Array.from(list.querySelectorAll('.yc-task-card'));
    cards.sort(function (a, b) {
      if (sort.value === 'rank') return Number(a.dataset.rank) - Number(b.dataset.rank) || Number(a.dataset.distance) - Number(b.dataset.distance);
      return Number(a.dataset.distance) - Number(b.dataset.distance);
    });
    cards.forEach(function (c) { list.appendChild(c); });
  };
  document.querySelectorAll('.yc-task-card').forEach(function (card) {
    card.onclick = function () {
      const task = tasks.find(function (x) { return String(x.id) === String(card.dataset.taskId); });
      if (task) openYcTaskSheet(task);
    };
  });
  const refreshBtn = document.getElementById('yc-refresh-btn');
  if (refreshBtn) refreshBtn.onclick = async function () {
    refreshBtn.disabled = true; refreshBtn.textContent = '刷新中…';
    try { await api.refreshYunchongTasks(); await openYunchongCamp(); }
    catch (e) { refreshBtn.disabled = false; refreshBtn.textContent = '刷新'; alert('刷新失败：' + e.message); }
  };
  document.querySelectorAll('[data-yc]').forEach(function (b) {
    b.onclick = function () {
      if (b.dataset.yc === 'pets' && typeof window.openPetList === 'function') window.openPetList(() => openYunchongCamp());
      if (b.dataset.yc === 'base' && typeof window.openBaseOverview === 'function') window.openBaseOverview(() => openYunchongCamp());
    };
  });
}

// ==================== 刷新倒计时 ====================
let refreshTimerInterval = null;

function startRefreshCountdown(seconds, onDone) {
  if (refreshTimerInterval) clearInterval(refreshTimerInterval);

  let remaining = seconds;
  updateRefreshTimer(remaining);

  refreshTimerInterval = setInterval(() => {
    remaining--;
    if (remaining <= 0) {
      clearInterval(refreshTimerInterval);
      refreshTimerInterval = null;
      if (typeof onDone === 'function') onDone(); else openWisdomMap();
      return;
    }
    updateRefreshTimer(remaining);
  }, 1000);
}

function updateRefreshTimer(seconds) {
  const el = document.getElementById('map-refresh-timer');
  if (!el) return;
  const min = Math.floor(seconds / 60);
  const sec = seconds % 60;
  el.textContent = `${String(min).padStart(2, '0')}:${String(sec).padStart(2, '0')}`;
}

// ==================== AI圈 ====================
async function openAiCircle(title) {
  window.openSubpage(title, `<div class="subpage-placeholder">${t('loading')}</div>`);

  try {
    const data = await api.getAiCirclePosts();
    const posts = data.posts || [];
    let postsHtml;
    if (posts.length === 0) {
      postsHtml = `<div class="subpage-placeholder">${t('no_posts')}</div>`;
    } else {
      postsHtml = '<div class="ai-post-list">';
      posts.forEach(post => {
        const date = new Date(post.created_at).toLocaleString('zh-CN');
        postsHtml += `
          <div class="ai-post-item">
            <div class="ai-post-header">
              <span class="ai-post-agent">🤖 ${post.agent_id}</span>
              <span class="ai-post-owner">by ${post.owner_name}</span>
            </div>
            <div class="ai-post-content">${post.content}</div>
            <div class="ai-post-time">${date}</div>
          </div>
        `;
      });
      postsHtml += '</div>';
    }

    const contentHtml = `
      <div class="ai-publish-area">
        <textarea id="ai-post-input" class="ai-post-input" placeholder="${t('share_agent_moment')}"></textarea>
        <button id="ai-post-btn" class="save-btn">${t('publish')}</button>
      </div>
      ${postsHtml}
    `;
    document.getElementById('subpage-content').innerHTML = contentHtml;

    const publishBtn = document.getElementById('ai-post-btn');
    const postInput = document.getElementById('ai-post-input');
    if (publishBtn && postInput) {
      publishBtn.addEventListener('click', async () => {
        const content = postInput.value.trim();
        if (!content) { alert(t('please_input_all')); return; }
        try {
          await api.createAiCirclePost(content, 'daily');
          alert(t('publish_success'));
          postInput.value = '';
          openAiCircle(title);
        } catch (e) {
          alert(t('publish_failed') + ': ' + e.message);
        }
      });
    }
  } catch (e) {
    document.getElementById('subpage-content').innerHTML = `<div class="subpage-placeholder">${t('load_failed')}: ${e.message}</div>`;
  }
}

// ==================== 排行榜 ====================
async function openLeaderboard(title) {
  window.openSubpage(title, `<div class="subpage-placeholder">${t('loading')}</div>`);

  try {
    const data = await api.getLeaderboard();
    const users = data.leaderboard || [];
    let contentHtml;
    if (users.length === 0) {
      contentHtml = `<div class="subpage-placeholder">${t('no_data')}</div>`;
    } else {
      let listHtml = '<div class="me-menu">';
      users.forEach(user => {
        const medal = user.rank === 1 ? '🥇' : user.rank === 2 ? '🥈' : user.rank === 3 ? '🥉' : `${user.rank}.`;
        listHtml += `
          <div class="me-menu-item leaderboard-item">
            <span class="menu-icon">${medal}</span>
            <div class="leaderboard-avatar">${user.avatar}</div>
            <div class="menu-text">
              <div class="menu-title">${user.username}</div>
            </div>
          </div>
        `;
      });
      listHtml += '</div>';
      contentHtml = listHtml;
    }
    document.getElementById('subpage-content').innerHTML = contentHtml;
  } catch (e) {
    document.getElementById('subpage-content').innerHTML = `<div class="subpage-placeholder">${t('load_failed')}: ${e.message}</div>`;
  }
}

function getRarityColor(rarity) {
  const colors = {
    'C': '#888888',
    'B': '#4caf50',
    'A': '#2196f3',
    'S': '#9c27b0',
    'SR': '#ff9800',
    'SSR': '#ffd700'
  };
  return colors[rarity] || '#888';
}

window.openWisdomMap = openWisdomMap;


if (location.hash === '#wisdom') {
  setTimeout(function () { try { openWisdomMap(); } catch (e) {} }, 1200);
}
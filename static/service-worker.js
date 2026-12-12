// static/service-worker.js
const CACHE_NAME = 'sases-cache-v140';
const STATIC_ASSETS = [
  '/static/index.html',
  '/static/offline.html',
  '/static/favicon.svg',
  '/static/modules/main.js',
  '/static/modules/api.js',
  '/static/modules/auth.js',
  '/static/modules/messages.js',
  '/static/modules/chat.js',
  '/static/modules/chat_actions.js',
  '/static/modules/contacts.js',
  '/static/modules/discover.js',
  '/static/modules/me.js',
  '/static/modules/utils.js'
];

// 安装：预缓存静态资源
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      return cache.addAll(STATIC_ASSETS);
    })
  );
  self.skipWaiting();
});

// 激活：清理旧缓存
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => {
      return Promise.all(
        keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
      );
    })
  );
  self.clients.claim();
});

// 请求拦截：只处理 http/https 请求，静态资源缓存优先，API 网络优先
self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);

  // 忽略非 http/https 协议（如 chrome-extension://）
  if (url.protocol !== 'http:' && url.protocol !== 'https:') {
    return;
  }

  // 跳过跨域请求（unpkg / cdn 等），交给浏览器直接处理
  if (url.origin !== location.origin) {
    return;
  }

  // 不缓存 API 请求
  if (
    url.pathname.startsWith('/token') ||
    url.pathname.startsWith('/agent') ||
    url.pathname.startsWith('/messages') ||
    url.pathname.startsWith('/group') ||
    url.pathname.startsWith('/upload') ||
    url.pathname.startsWith('/push') ||
    url.pathname.startsWith('/models') ||
    url.pathname.startsWith('/credits') ||
    url.pathname.startsWith('/knowledge') ||
    url.pathname.startsWith('/stats') ||
    url.pathname.startsWith('/auth') ||
    url.pathname.startsWith('/api') ||
    url.pathname.startsWith('/seeds') ||
    url.pathname.startsWith('/devices') ||
    url.pathname.startsWith('/transfer') ||
    url.pathname.startsWith('/agi') ||
    url.pathname.startsWith('/user') ||
    url.pathname.startsWith('/friends') ||
    url.pathname.startsWith('/health') ||
    url.pathname.endsWith('/link.html')
  ) {
    return;
  }

  const networkFirst = event.request.method === 'GET' && (
    event.request.destination === 'document' ||
    url.pathname.endsWith('.html') ||
    url.pathname.endsWith('.js')
  );
  event.respondWith(
    (networkFirst
      ? fetch(event.request).then((response) => {
          if (response.status === 200) {
            const clone = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone));
          }
          return response;
        }).catch(() => caches.match(event.request).then(function(r){return r || (event.request.destination === 'document' ? caches.match('/static/offline.html') : undefined);}))
      : caches.match(event.request).then((cached) => {
          if (cached) return cached;
          return fetch(event.request).then((response) => {
            if (response.status === 200 && event.request.method === 'GET') {
              const clone = response.clone();
              caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone));
            }
            return response;
          });
        })
    )
  );
});
self.addEventListener('push', function (event) {
  let data = {};
  try { data = event.data ? event.data.json() : {}; } catch (e) { data = { body: event.data ? event.data.text() : '' }; }
  event.waitUntil(self.registration.showNotification(data.title || 'SASES', {
    body: data.body || '', icon: '/static/icon-192.png', data: { url: data.url || '/static/app_shell.html' }
  }));
});
self.addEventListener('notificationclick', function (event) {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || '/static/app_shell.html';
  event.waitUntil(clients.matchAll({type: 'window', includeUncontrolled: true}).then(function (list) {
    for (const c of list) { if ('focus' in c) { c.navigate(url); return c.focus(); } }
    if (clients.openWindow) return clients.openWindow(url);
  }));
});

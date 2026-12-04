console.log('[boot] loaded'); window.__boot_loaded = true;
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/static/service-worker.js', {scope:'/static/', updateViaCache:'none'})
    .then(function(r){ console.log('[sw] registered', r.scope); })
    .catch(function(e){ console.error('[sw]', e); });
}
import('/static/modules/main.js?v=20261204e').then(function () {
  if (document.readyState !== 'loading') {
    document.dispatchEvent(new Event('DOMContentLoaded', { bubbles: true }));
  }
}).catch(function (e) { console.error('[boot]', e); });

import('/static/modules/main.js?v=20261204d').then(function () {
  if (document.readyState !== 'loading') {
    document.dispatchEvent(new Event('DOMContentLoaded', { bubbles: true }));
  }
}).catch(function (e) { console.error('[boot]', e); });

// Shared bottom-sheet prompt/confirm used by mobile pages.
// Keeps native browser prompt()/confirm() out of the product UI.

function _ensureStyle() {
  if (document.getElementById('sases-sheet-style')) return;
  const style = document.createElement('style');
  style.id = 'sases-sheet-style';
  style.textContent = `
    .sases-sheet-mask{position:fixed;inset:0;background:rgba(0,0,0,.35);z-index:12000;display:flex;align-items:flex-end;justify-content:center}
    .sases-sheet{width:min(100%,720px);background:#fff;border-radius:16px 16px 0 0;padding:18px 18px calc(18px + env(safe-area-inset-bottom));box-shadow:0 -4px 24px rgba(0,0,0,.18);font-family:system-ui,-apple-system,'Microsoft YaHei',sans-serif}
    .sases-sheet h3{margin:0 0 14px;font-size:17px;color:#111;text-align:center;font-weight:600}
    .sases-sheet p{margin:0 0 14px;color:#333;font-size:15px;line-height:1.5;text-align:center}
    .sases-sheet input{width:100%;box-sizing:border-box;border:1px solid #e5e5e5;border-radius:10px;background:#f7f7f7;padding:12px 14px;font-size:16px;color:#111;outline:none}
    .sases-sheet input:focus{border-color:#07c160;background:#fff}
    .sases-sheet-actions{display:flex;gap:12px;margin-top:16px}
    .sases-sheet-actions button{flex:1;border:0;border-radius:10px;padding:12px;font-size:16px;cursor:pointer}
    .sases-sheet-actions .cancel{background:#f2f2f2;color:#333}
    .sases-sheet-actions .ok{background:#07c160;color:#fff;font-weight:500}
  `;
  document.head.appendChild(style);
}

function _open(html, onMount) {
  _ensureStyle();
  const mask = document.createElement('div');
  mask.className = 'sases-sheet-mask';
  mask.innerHTML = `<div class="sases-sheet">${html}</div>`;
  document.body.appendChild(mask);
  return new Promise((resolve) => {
    const done = (value) => { mask.remove(); resolve(value); };
    mask.addEventListener('click', (e) => { if (e.target === mask) done(null); });
    onMount(mask, done);
  });
}

export function showPromptSheet(title, value = '', placeholder = '') {
  const safeTitle = String(title || '');
  const safeValue = String(value || '').replace(/"/g, '&quot;');
  const safePlaceholder = String(placeholder || '').replace(/"/g, '&quot;');
  return _open(
    `<h3>${safeTitle}</h3><input id="sases-sheet-input" value="${safeValue}" placeholder="${safePlaceholder}">
     <div class="sases-sheet-actions"><button class="cancel" id="sases-sheet-cancel">取消</button><button class="ok" id="sases-sheet-ok">保存</button></div>`,
    (mask, done) => {
      const input = mask.querySelector('#sases-sheet-input');
      mask.querySelector('#sases-sheet-cancel').onclick = () => done(null);
      mask.querySelector('#sases-sheet-ok').onclick = () => done(input.value.trim());
      input.focus();
      input.select();
      input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') done(input.value.trim());
        if (e.key === 'Escape') done(null);
      });
    }
  );
}

export function showConfirmSheet(title, message = '', okText = '确定', cancelText = '取消') {
  const safeTitle = String(title || '');
  const safeMessage = String(message || '');
  return _open(
    `<h3>${safeTitle}</h3>${safeMessage ? `<p>${safeMessage}</p>` : ''}
     <div class="sases-sheet-actions"><button class="cancel" id="sases-sheet-cancel">${cancelText}</button><button class="ok" id="sases-sheet-ok">${okText}</button></div>`,
    (mask, done) => {
      mask.querySelector('#sases-sheet-cancel').onclick = () => done(false);
      mask.querySelector('#sases-sheet-ok').onclick = () => done(true);
    }
  );
}

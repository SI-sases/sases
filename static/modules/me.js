
function _showWxEditModal(title, defaultValue, isMultiline = false, options = null) {
  return new Promise((resolve) => {
    const overlay = document.createElement('div');
    overlay.style.cssText = 'position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.5);z-index:9999;display:flex;align-items:flex-end;transition:opacity 0.3s;';
    
    const panel = document.createElement('div');
    panel.style.cssText = 'width:100%;background:#fff;border-radius:16px 16px 0 0;padding:20px;transform:translateY(100%);transition:transform 0.3s;box-sizing:border-box;';
    
    let inputHtml = '';
    if (options) {
      inputHtml = `<select id="_wx_edit_input" style="width:100%;font-size:16px;padding:12px;border:1px solid #eee;border-radius:8px;outline:none;background:#f9f9f9;">` + 
        options.map(o => `<option value="${o}" ${o===defaultValue?'selected':''}>${o}</option>`).join('') + `</select>`;
    } else if (isMultiline) {
      inputHtml = `<textarea id="_wx_edit_input" style="width:100%;height:100px;font-size:16px;padding:12px;border:1px solid #eee;border-radius:8px;outline:none;background:#f9f9f9;resize:none;">${defaultValue}</textarea>`;
    } else {
      inputHtml = `<input type="text" id="_wx_edit_input" value="${defaultValue}" style="width:100%;font-size:16px;padding:12px;border:1px solid #eee;border-radius:8px;outline:none;background:#f9f9f9;box-sizing:border-box;">`;
    }

    panel.innerHTML = `
      <div style="text-align:center;font-size:16px;font-weight:600;margin-bottom:20px;">${title}</div>
      ${inputHtml}
      <div style="display:flex;gap:12px;margin-top:24px;">
        <button id="_wx_edit_cancel" style="flex:1;padding:12px;border:none;border-radius:8px;background:#f2f2f2;color:#333;font-size:16px;">${t('cancel')}</button>
        <button id="_wx_edit_save" style="flex:1;padding:12px;border:none;border-radius:8px;background:#07c160;color:#fff;font-size:16px;">${t('save')}</button>
      </div>
    `;
    overlay.appendChild(panel);
    document.body.appendChild(overlay);
    
    setTimeout(() => { panel.style.transform = 'translateY(0)'; }, 10);

    const close = (val) => {
      panel.style.transform = 'translateY(100%)';
      overlay.style.opacity = '0';
      setTimeout(() => { overlay.remove(); resolve(val); }, 300);
    };

    document.getElementById('_wx_edit_cancel').onclick = () => close(null);
    document.getElementById('_wx_edit_save').onclick = () => close(document.getElementById('_wx_edit_input').value.trim());
  });
}

// static/modules/me.js
import { api } from './api.js';
import { t } from './me_i18n.js';

window.openMyDevices = async function() {
  const token = localStorage.getItem('sases_token') || sessionStorage.getItem('sases_token');
  if (!token) return;
  try {
    let _ident = {node_id:'desktop',display_name:'我的电脑'};
    try { const _ir = await fetch('/devices/identity', {headers:{Authorization:'Bearer '+token}}); if(_ir.ok) _ident = await _ir.json(); } catch(e) {}
    await fetch('/devices/register', {method:'POST', headers:{'Content-Type':'application/json','Authorization':'Bearer '+token}, body:JSON.stringify({device_id:_ident.node_id||'desktop',name:_ident.display_name||'我的电脑',device_type:'desktop'})});
    const r = await fetch('/devices', {headers:{Authorization:'Bearer '+token}});
    const d = await r.json(); const items = d.devices || [];
    let _rm = {remote_enabled:false};
    try { const _r = await fetch('/devices/remote-mode', {headers:{Authorization:'Bearer '+token}}); if(_r.ok) _rm = await _r.json(); } catch(e) {}
    const _toggle = '<div class="me-menu-item" id="remote-mode-toggle"><span class="menu-icon">🛰️</span><span class="menu-label">允许远程协助<div style="font-size:12px;color:#999">'+(_rm.remote_enabled?'已开启':'未开启')+'</div></span></div>';
    const html = '<div class="me-menu">' + _toggle + (items.length ? items.map(x => '<div class="me-menu-item"><span class="menu-icon">'+(x.device_type==='mobile'?'📱':'💻')+'</span><span class="menu-label">'+String(x.name||x.device_id)+'<div style="font-size:12px;color:#999">'+String(x.device_type||'')+' · '+(x.online?'在线':'离线')+' · '+String(x.device_id||'')+'</div></span></div>').join('') : '<div style="text-align:center;color:#999;padding:20px">暂无设备</div>') + '</div>';
    window.openSubpage('我的设备', html);
    setTimeout(() => {
      const el = document.getElementById('remote-mode-toggle');
      if (!el) return;
      el.onclick = async () => {
        try {
          const cur = await (await fetch('/devices/remote-mode', {headers:{Authorization:'Bearer '+token}})).json();
          const next = !cur.remote_enabled;
          await fetch('/devices/remote-mode', {method:'POST', headers:{'Content-Type':'application/json','Authorization':'Bearer '+token}, body:JSON.stringify({enabled:next})});
          alert(next ? '已开启远程协助，重启 SASES 后生效' : '已关闭远程协助');
          window.openMyDevices();
        } catch(e) { alert('设置失败: '+e.message); }
      };
    }, 120);
  } catch(e) { alert('设备加载失败: '+e.message); }
};

let initialized = false;

window.openMyCard = function() {
  var cardUrl = 'http://127.0.0.1:8001/static/u.html?id=' + (sasesId || '');
  var name = (displayName || username || '');
  var handle = (username || '');
  var html = '<div style="padding:24px;text-align:center;">' +
    '<div style="font-size:20px;font-weight:600;margin-bottom:6px;">' + name + '</div>' +
    '<div style="color:#888;margin-bottom:20px;">@' + handle + '</div>' +
    '<div id="qrcode-container" style="display:inline-block;padding:12px;background:#fff;border-radius:12px;"></div>' +
    '<div style="margin-top:20px;"><button id="copy-card-link" style="padding:10px 24px;border:none;border-radius:8px;background:#07c160;color:#fff;font-size:15px;">' + t('copy_link') + '</button></div>' +
    '</div>';
  window.openSubpage(t('my_card'), html, { returnAction: function() { openMe(); } });
  setTimeout(function() {
    var el = document.getElementById('qrcode-container');
    if (el && typeof QRCode !== 'undefined') {
      new QRCode(el, { text: cardUrl, width: 180, height: 180 });
    }
    var btn = document.getElementById('copy-card-link');
    if (btn) {
      btn.onclick = function() {
        navigator.clipboard.writeText(cardUrl).then(function() {
          if (typeof showToast === 'function') { showToast(t('link_copied')); }
        });
      };
    }
  }, 100);
}


export function initMe(force) {

  var myCardEl = document.getElementById('menu-my-card');
  if (myCardEl) { myCardEl.onclick = openMyCard; }

  // force=true 时忽略 initialized 缓存，强制按当前语言重绘（语言切换后调用）
  if (initialized && !force) return;

  const container = document.getElementById('me-content');
  if (!container) return;
  // 容器存在才标记已初始化，避免容器未挂载时被永久锁死
  initialized = true;


  const username = localStorage.getItem('sases_username') || t('user');
  const sasesId = localStorage.getItem('sases_sas_id') || t('not_set');
  const credits = localStorage.getItem('sases_credits_cache') || '0';

  container.innerHTML = `
    <div class="me-profile-card">
      <div class="me-profile-main" id="me-profile-main">
        <div class="me-avatar" id="me-avatar" style="background-size:cover;background-position:center;">${username.charAt(0).toUpperCase()}</div>
        <div class="me-info">
          <div class="me-name">${username}</div>
          <div class="me-id">${t('sases_id')}: ${sasesId}</div>
          <div class="me-credits">${t('seed_credits')}: ${credits}</div>
        </div>
        <div class="me-qrcode" id="me-qrcode">${t('qr_code')}</div>
        <div class="me-edit" id="me-edit-profile">✏️</div>
      </div>
    </div>
    <div class="me-menu">
      <div class="me-menu-item" id="menu-models">
        <span class="menu-icon">🤖</span>
        <span class="menu-label">${t('model_management')}</span>
        <span class="menu-arrow">›</span>
      </div>
      <div class="me-menu-item" id="menu-wallet">
        <span class="menu-icon">💰</span>
        <span class="menu-label">${t('wallet')}</span>
        <span class="menu-arrow">›</span>
      </div>
      <div class="me-menu-item" id="menu-knowledge">
        <span class="menu-icon">📚</span>
        <span class="menu-label">${t('personal_knowledge')}</span>
        <span class="menu-arrow">›</span>
      </div>
      <div class="me-menu-item" id="menu-settings">
        <span class="menu-icon">⚙️</span>
        <span class="menu-label">${t('settings')}</span>
        <span class="menu-arrow">›</span>
      </div>
    </div>
  `;

  const _meAvatar = localStorage.getItem('sases_user_avatar') || '';
  const _meAvatarEl = document.getElementById('me-avatar');
  if (_meAvatarEl && _meAvatar) {
    _meAvatarEl.style.backgroundImage = "url('" + _meAvatar + "')";
    _meAvatarEl.textContent = '';
  }
  document.getElementById('me-profile-main').addEventListener('click', openPersonalInfo);
  document.getElementById('me-edit-profile').addEventListener('click', (e) => {
    e.stopPropagation();
    openPersonalInfo();
  });
  document.getElementById('me-qrcode').addEventListener('click', (e) => {
    e.stopPropagation();
    window.openSubpage(t('qr_code'), `
      <div style="text-align:center;padding:40px 20px;">
        <div style="font-size:16px;margin-bottom:20px;">${t('scan_add_friend')}</div>
        <div style="width:200px;height:200px;margin:0 auto;background:#fff;border-radius:12px;display:flex;align-items:center;justify-content:center;font-size:80px;">🔳</div>
        <div style="margin-top:16px;color:#888;font-size:13px;">${t('sases_id')}: ${sasesId}</div>
      </div>
    `);
  });

  document.getElementById('menu-models').addEventListener('click', () => {
    if (typeof window.openModelManagement === 'function') window.openModelManagement();
    else alert(t('model_management') + ' - ' + t('coming_soon'));
  });
  document.getElementById('menu-wallet').addEventListener('click', () => {
    if (typeof window.openWallet === 'function') window.openWallet();
    else alert(t('wallet') + ' - ' + t('coming_soon'));
  });
  const _el_knowledge = document.getElementById('menu-knowledge');
  if (_el_knowledge) _el_knowledge.addEventListener('click', openKnowledgeBase);
  const _el_contrib = document.getElementById('menu-contributions');
  if (_el_contrib) _el_contrib.addEventListener('click', openContributions);
  const _el_settings = document.getElementById('menu-settings');
  if (_el_settings) _el_settings.addEventListener('click', () => {
    if (typeof window.openSettings === 'function') window.openSettings();
    else alert(t('settings') + ' - ' + t('coming_soon'));
  });
  api.getBalance().then(data => {
    localStorage.setItem('sases_credits_cache', data.balance);
    const creditEl = document.querySelector('.me-credits');
    if (creditEl) creditEl.textContent = `${t('seed_credits')}: ${data.balance}`;
  }).catch(() => {});
}

// ==================== 个人资料 ====================

function cropAvatarFile(file, size = 512) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = reject;
    reader.onload = () => {
      const img = new Image();
      img.onerror = reject;
      img.onload = () => {
        const side = Math.min(img.width, img.height);
        const sx = (img.width - side) / 2;
        const sy = (img.height - side) / 2;
        const canvas = document.createElement('canvas');
        canvas.width = size; canvas.height = size;
        canvas.getContext('2d').drawImage(img, sx, sy, side, side, 0, 0, size, size);
        resolve(canvas.toDataURL('image/jpeg', 0.9));
      };
      img.src = String(reader.result || '');
    };
    reader.readAsDataURL(file);
  });
}

async function openPersonalInfo() {
  let profile = null;
  try {
    profile = await api.getUserProfile();
  } catch (e) {
    console.warn('获取资料失败', e);
  }

  const username = profile?.username || localStorage.getItem('sases_username') || t('user');
  const sasesId = profile?.sases_id || localStorage.getItem('sases_sas_id') || t('not_set');
  const gender = profile?.gender || localStorage.getItem('sases_gender') || t('not_set');
  const region = profile?.region || localStorage.getItem('sases_region') || t('not_set');
  const signature = profile?.signature || localStorage.getItem('sases_signature') || t('not_set');

  const contentHtml = `
    <div class="personal-info-header">
      <div class="personal-info-avatar" id="personal-avatar" title="更换头像" style="cursor:pointer;overflow:hidden;background-size:cover;background-position:center;">${username.charAt(0).toUpperCase()}</div>
      <input id="avatar-upload" type="file" accept="image/*" style="display:none;">
      <div class="personal-info-name">${username}</div>
      <div class="personal-info-id">${t('sases_id')}: ${sasesId}</div>
    </div>
    <div class="me-menu">
      <div class="me-menu-item" id="edit-nickname">
        <span class="menu-label">${t('nickname')}</span>
        <span class="menu-value">${username}</span>
        <span class="menu-arrow">›</span>
      </div>
      <div class="me-menu-item" id="edit-sases-id">
        <span class="menu-label">${t('sases_id')}</span>
        <span class="menu-value">${sasesId}</span>
        <span class="menu-arrow">›</span>
      </div>
      <div class="me-menu-item" id="edit-gender">
        <span class="menu-label">${t('gender')}</span>
        <span class="menu-value">${gender}</span>
        <span class="menu-arrow">›</span>
      </div>
      <div class="me-menu-item" id="edit-region">
        <span class="menu-label">${t('region')}</span>
        <span class="menu-value">${region}</span>
        <span class="menu-arrow">›</span>
      </div>
      <div class="me-menu-item" id="edit-signature">
        <span class="menu-label">${t('signature')}</span>
        <span class="menu-value">${signature}</span>
        <span class="menu-arrow">›</span>
      </div>
      <div class="me-menu-item" id="edit-ai-avatar">
        <span class="menu-label">${t('main_agi_avatar')}</span>
        <span class="menu-value" id="ai-avatar-preview" style="width:32px;height:32px;border-radius:8px;background:#e8f0fe;background-size:cover;background-position:center;"></span>
        <span class="menu-arrow">›</span>
      </div>
      <input id="ai-avatar-upload" type="file" accept="image/*" style="display:none;">
    </div>
  `;
  window.openSubpage(t('personal_info'), contentHtml);

  setTimeout(() => {
    const avatarEl = document.getElementById('personal-avatar');
    const avatarInput = document.getElementById('avatar-upload');
    let savedAvatar = (profile && profile.avatar_url) || localStorage.getItem('sases_user_avatar') || '';
    if (profile && profile.avatar_url) {
      localStorage.setItem('sases_user_avatar', profile.avatar_url);
    } else if (savedAvatar.startsWith('data:') && profile) {
      // migrate an old localStorage avatar to the backend once
      api.uploadAvatar({ original_name: 'avatar.jpg',
        base64_data: savedAvatar.split(',')[1] || '' }).then((res) => {
        if (res && res.avatar_url) {
          savedAvatar = res.avatar_url;
          localStorage.setItem('sases_user_avatar', res.avatar_url);
          if (avatarEl) {
            avatarEl.style.backgroundImage = "url('" + res.avatar_url + "')";
            avatarEl.textContent = '';
          }
        }
      }).catch(() => {});
    }
    if (savedAvatar && avatarEl) {
      avatarEl.style.backgroundImage = "url('" + savedAvatar + "')";
      avatarEl.textContent = '';
    }
    if (avatarEl && avatarInput) {
      avatarEl.onclick = () => avatarInput.click();
      avatarInput.onchange = async () => {
        const file = avatarInput.files && avatarInput.files[0];
        if (!file) return;
        if (file.size > 2 * 1024 * 1024) { alert('头像不能超过 2MB'); return; }
        try {
          const url = await cropAvatarFile(file);
          avatarEl.style.backgroundImage = "url('" + url + "')";
          avatarEl.textContent = '';
          const res = await api.uploadAvatar({ original_name: file.name,
            base64_data: url.split(',')[1] || '' });
          const remote = res.avatar_url || url;
          localStorage.setItem('sases_user_avatar', remote);
          avatarEl.style.backgroundImage = "url('" + remote + "')";
          const meAvatarEl = document.getElementById('me-avatar');
          if (meAvatarEl) { meAvatarEl.style.backgroundImage = "url('" + remote + "')"; meAvatarEl.textContent = ''; }
        } catch (e) {}
      };
      const aiPreview = document.getElementById('ai-avatar-preview');
      const aiInput = document.getElementById('ai-avatar-upload');
      const savedAi = (profile && profile.ai_avatar_url) || localStorage.getItem('sases_ai_avatar') || '';
      if (savedAi && aiPreview) {
        aiPreview.style.backgroundImage = "url('" + savedAi + "')";
        localStorage.setItem('sases_ai_avatar', savedAi);
      }
      if (aiPreview && aiInput) {
        aiPreview.onclick = () => aiInput.click();
        aiInput.onchange = async () => {
          const file = aiInput.files && aiInput.files[0];
          if (!file) return;
          if (file.size > 2 * 1024 * 1024) { alert('头像不能超过 2MB'); return; }
          try {
            const url = await cropAvatarFile(file);
            aiPreview.style.backgroundImage = "url('" + url + "')";
            const res = await api.uploadAiAvatar({ original_name: file.name,
              base64_data: url.split(',')[1] || '' });
            const remote = res.avatar_url || url;
            localStorage.setItem('sases_ai_avatar', remote);
            aiPreview.style.backgroundImage = "url('" + remote + "')";
          } catch (e) {}
        };
      }
    }
    document.getElementById('edit-nickname').onclick = async () => {
      const newName = await _showWxEditModal(t('nickname'), username);
      if (newName && newName.trim()) {
        try {
          await api.updateUserProfile({ nickname: newName.trim() });
          localStorage.setItem('sases_username', newName.trim());
          alert(t('update_success'));
        if (window.loadConversations) window.loadConversations();
        if (window.renderContacts) window.renderContacts();
        // 强制刷新页面以防底层组件未挂载，如果不需要刷新页面可注释掉下面这行
        // window.location.reload();
          window.closeSubpage();
          initMe();
        } catch (e) { alert(t('update_failed') + ': ' + e.message); }
      }
    };
    document.getElementById('edit-sases-id').onclick = () => alert(t('sases_id') + ' ' + t('not_set'));
    document.getElementById('edit-gender').onclick = async () => {
      const newGender = await _showWxEditModal(t('gender'), gender, false, [t('male'), t('female'), t('secret')]);
      if (newGender) {
        try {
          await api.updateUserProfile({ gender: newGender });
          localStorage.setItem('sases_gender', newGender);
          alert(t('update_success'));
          window.closeSubpage();
          openPersonalInfo();
        } catch (e) { alert(t('update_failed') + ': ' + e.message); }
      }
    };
    document.getElementById('edit-region').onclick = async () => {
      const newRegion = await _showWxEditModal(t('region'), region);
      if (newRegion) {
        try {
          await api.updateUserProfile({ region: newRegion });
          localStorage.setItem('sases_region', newRegion);
          alert(t('update_success'));
          window.closeSubpage();
          openPersonalInfo();
        } catch (e) { alert(t('update_failed') + ': ' + e.message); }
      }
    };
    document.getElementById('edit-signature').onclick = async () => {
      const newSignature = await _showWxEditModal(t('signature'), signature, true);
      if (newSignature) {
        try {
          await api.updateUserProfile({ signature: newSignature });
          localStorage.setItem('sases_signature', newSignature);
          alert(t('update_success'));
          window.closeSubpage();
          openPersonalInfo();
        } catch (e) { alert(t('update_failed') + ': ' + e.message); }
      }
    };
  }, 100);
}

// ==================== 知识库 ====================
async function openKnowledgeBase() {

  let myDocsHtml = '';
  try {
    const token = localStorage.getItem('sases_token');
    const _r = await fetch('/knowledge/my-docs', { headers: { 'Authorization': 'Bearer ' + token } });
    const _d = await _r.json();
    const _docs = _d.documents || [];
    if (_docs.length === 0) {
      myDocsHtml = '<div class="subpage-placeholder">' + t('me_kb_no_docs') + '</div>';
    } else {
      myDocsHtml = '<div class="me-menu">';
      _docs.forEach(function(d, idx) {
        myDocsHtml += '<div class="me-menu-item" data-doc-index="' + idx + '" style="cursor:pointer;"><span class="menu-icon">📄</span><div class="menu-text"><div class="menu-title">' + (d.source_file || t('me_kb_untitled')) + '</div><div class="menu-desc">' + (d.chunk_count || 0) + ' ' + t('me_chunks') + '</div></div><span class="menu-arrow">›</span></div>';
      });
      myDocsHtml += '</div>';
      window._myDocsCache = _docs;
    }
  } catch (_e) {
    myDocsHtml = '<div class="subpage-placeholder">' + t('load_failed') + '</div>';
  }
  window.openSubpage(t('me_kb_title'), myDocsHtml);

  setTimeout(function() {
    const _rows = document.querySelectorAll('#subpage-content [data-doc-index]');
    _rows.forEach(function(el) {
      const _idx = parseInt(el.getAttribute('data-doc-index'));
      const _doc = (window._myDocsCache || [])[_idx];
      if (!_doc) return;
      const _src = _doc.source_file;
      el.addEventListener('click', function() { openMyDoc(_src); });
      el.addEventListener('contextmenu', function(ev) { ev.preventDefault(); showDocContextMenu(ev.clientX, ev.clientY, _src); });
      let _lp = null;
      el.addEventListener('touchstart', function(ev) {
        const _t = ev.touches[0];
        _lp = setTimeout(function() { showDocContextMenu(_t.clientX, _t.clientY, _src); }, 800);
      }, { passive: true });
      el.addEventListener('touchend', function() { if (_lp) clearTimeout(_lp); });
      el.addEventListener('touchmove', function() { if (_lp) clearTimeout(_lp); });
    });
  }, 50);

  return;

  let knowledgeHtml = '';
  try {
    const data = await api.listKnowledge();
    const knowledge = data.knowledge || [];
    if (knowledge.length === 0) knowledgeHtml = `<div class="subpage-placeholder">${t('no_knowledge')}</div>`;
    else {
      knowledgeHtml = '<div class="me-menu">';
      knowledge.forEach(item => {
        const verifiedIcon = item.verified ? '✅' : '❌';
        knowledgeHtml += `<div class="me-menu-item"><span class="menu-icon">${verifiedIcon}</span><div class="menu-text"><div class="menu-title">${item.task}</div><div class="menu-desc">${item.solution.substring(0, 50)}...</div></div></div>`;
      });
      knowledgeHtml += '</div>';
    }
  } catch (e) { knowledgeHtml = `<div class="subpage-placeholder">${t('loading_failed')}</div>`; }
  window.openSubpage(t('knowledge_base'), knowledgeHtml);
}

async function openMyDoc(sourceFile) {
  try {
    const token = localStorage.getItem('sases_token');
    const url = '/knowledge/my-docs/' + encodeURIComponent(sourceFile);
    const r = await fetch(url, { headers: { 'Authorization': 'Bearer ' + token } });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const d = await r.json();
    const content = d.content || t('me_kb_empty_content');
    const html = '<div style="padding:12px;"><div style="font-size:13px;color:#888;margin-bottom:12px;">' + (d.source_file || '') + ' · ' + (d.chunk_count || 0) + ' ' + t('me_chunks_short') + '</div><pre style="white-space:pre-wrap;word-break:break-word;font-size:14px;line-height:1.6;font-family:inherit;">' + content.replace(/</g, '&lt;') + '</pre></div>';
    window.openSubpage(sourceFile, html);
  } catch (e) {
    alert(t('me_open_failed') + e.message);
  }
}



// ==================== 我的贡献 ====================
async function openContributions() {
  let contribHtml = '';
  try {
    const data = await api.getCreditHistory(50);
    const history = data.history || [];
    if (history.length === 0) contribHtml = `<div class="subpage-placeholder">${t('no_history')}</div>`;
    else {
      contribHtml = '<div class="me-menu">';
      history.forEach(item => {
        const date = new Date(item.created_at).toLocaleString('en-US');
        contribHtml += `<div class="me-menu-item"><span class="menu-label">${item.action || t('my_contributions')}</span><span class="menu-value">${item.points > 0 ? '+' : ''}${item.points}</span></div><div style="padding:0 12px 8px;font-size:12px;color:#999;">${date} · ${item.detail || ''}</div>`;
      });
      contribHtml += '</div>';
    }
  } catch (e) { contribHtml = `<div class="subpage-placeholder">${t('loading_failed')}</div>`; }
  window.openSubpage(t('my_contributions'), contribHtml);
}

// 导出全局（供其他模块调用或挂载）
window.openPersonalInfo = openPersonalInfo;
window.openKnowledgeBase = openKnowledgeBase;
window.openContributions = openContributions;


async function deleteDocAndRefresh(sourceFile) {
  try {
    await api.deleteMyDoc(sourceFile);
    alert(t('me.deleted'));
    openKnowledgeBase();
  } catch (e) {
    alert(t('me.delete_failed') + e.message);
  }
}


function showDocContextMenu(x, y, sourceFile) {
  const _old = document.getElementById('doc-context-menu');
  if (_old) _old.remove();
  const _menu = document.createElement('div');
  _menu.id = 'doc-context-menu';
  _menu.className = 'message-context-menu';
  _menu.style.position = 'fixed';
  _menu.style.left = x + 'px';
  _menu.style.top = y + 'px';
  _menu.style.display = 'block';
  _menu.innerHTML = '<div class="context-menu-item" data-action="open">' + t('open_document') + '</div>' + '<div class="context-menu-item" data-action="delete" style="color:#e64340;">' + t('delete') + '</div>';
  document.body.appendChild(_menu);
  _menu.querySelector('[data-action="open"]').addEventListener('click', function() {
    _menu.remove();
    openMyDoc(sourceFile);
  });
  _menu.querySelector('[data-action="delete"]').addEventListener('click', function() {
    _menu.remove();
    if (confirm(t('confirm_delete_doc') + sourceFile + t('delete_irreversible'))) {
      deleteDocAndRefresh(sourceFile);
    }
  });
  setTimeout(function() {
    const _close = function(ev) {
      if (!_menu.contains(ev.target)) {
        _menu.remove();
        document.removeEventListener('click', _close);
      }
    };
    document.addEventListener('click', _close);
  }, 50);
}



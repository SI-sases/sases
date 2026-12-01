import { t } from './i18n.js';
import { registerSubpageRoute } from './subpage.js';
window.__openExternalApiPage = async function() {
    let html = `
        <div class="me-menu" style="margin-bottom: 20px;">
            <div class="me-menu-item" onclick="window.__openAddApiModal()" style="justify-content: center; color: #007aff;">
                <span style="font-weight: bold;">+ ${t('mea_add_title')}</span>
            </div>
        </div>
        <div id="external-api-list">
            <div style="text-align: center; color: #999; padding: 20px;">${t('mea2_loading')}</div>
        </div>
    `;
    window.openSubpage('🔌 ' + t('mea_title'), html);
    loadApiList();
};

async function loadApiList() {
    const listDiv = document.getElementById('external-api-list');
    if (!listDiv) return;
    try {
        const token = localStorage.getItem('sases_token');
        const res = await fetch('/api/user-api/list', { headers: { 'Authorization': 'Bearer ' + token } });
        const data = await res.json();
        if (!data.apis || data.apis.length === 0) {
            listDiv.innerHTML = '<div style="text-align: center; color: #999; padding: 20px;">' + t('mea_empty') + '</div>';
            return;
        }
        let html = '<div class="me-menu">';
        for (let a of data.apis) {
            html += `
                <div class="me-menu-item">
                    <div class="menu-label">
                        <div style="font-size: 15px; color: #333;">${a.api_name}</div>
                        <div style="font-size: 12px; color: #999;">${a.method} ${a.endpoint}</div>
                    </div>
                    <button class="save-btn" style="background: #ff3b30; padding: 4px 8px; font-size: 12px;" onclick="window.__deleteApi(${a.id})">${t('mea2_delete')}</button>
                </div>
            `;
        }
        html += '</div>';
        listDiv.innerHTML = html;
    } catch (e) {
        listDiv.innerHTML = '<div style="text-align: center; color: #ff3b30; padding: 20px;">' + t('mea_load_failed') + ': ' + e.message + '</div>';
    }
}

window.__deleteApi = async function(id) {
    if (!confirm(t('mea_delete_confirm'))) return;
    const token = localStorage.getItem('sases_token');
    await fetch('/api/user-api/' + id, { method: 'DELETE', headers: { 'Authorization': 'Bearer ' + token } });
    loadApiList();
};

window.__openAddApiModal = function() {
    let html = `
        <div style="padding: 15px;">
            <input type="text" id="api-name" placeholder="${t('mea2_name_ph')}" style="width:100%; margin-bottom:10px; padding:8px;">
            <input type="text" id="api-url" placeholder="${t('mea2_url_ph')}" style="width:100%; margin-bottom:10px; padding:8px;">
            <select id="api-method" style="width:100%; margin-bottom:10px; padding:8px;">
                <option value="GET">GET</option>
                <option value="POST">POST</option>
            </select>
            <select id="api-task-mode" style="width:100%; margin-bottom:10px; padding:8px;" onchange="document.getElementById('async-spec-div').style.display = this.value === 'async' ? 'block' : 'none';">
                <option value="sync">${t('mea2_sync')}</option>
                <option value="async">${t('mea2_async')}</option>
            </select>
            <div id="async-spec-div" style="display:none; margin-bottom:10px;">
                <textarea id="api-async-spec" placeholder='${t('mea_async_spec')}:&#10;{&#10;  "submit": {"endpoint": "/gen", "method": "POST", "handle_path": "$.id"},&#10;  "poll": {"endpoint": "/status/{handle}", "done_values": ["done"]}&#10;}' style="width:100%; height:100px; padding:8px; font-family:monospace;"></textarea>
            </div>
            <button class="save-btn" onclick="window.__saveApi()" style="width:100%;">${t('mea2_save')}</button>
        </div>
    `;
    window.openSubpage(t('mea_add_title'), html, { returnAction: () => window.__openExternalApiPage() });
};

window.__saveApi = async function() {
    const name = document.getElementById('api-name').value;
    const url = document.getElementById('api-url').value;
    const method = document.getElementById('api-method').value;
    const task_mode = document.getElementById('api-task-mode').value;
    const async_spec = document.getElementById('api-async-spec').value;
    
    if(!name || !url) return alert(t('mea_name_url_required'));
    
    const token = localStorage.getItem('sases_token');
    await fetch('/api/user-api/add', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token },
        body: JSON.stringify({ api_name: name, endpoint: url, method: method, task_mode: task_mode, async_spec: async_spec })
    });
    window.__openExternalApiPage();
};

window.__saveApi = async function() {
    const name = document.getElementById('api-name').value;
    const url = document.getElementById('api-url').value;
    const method = document.getElementById('api-method').value;
    if(!name || !url) return alert(t('mea_name_url_required'));
    const token = localStorage.getItem('sases_token');
    await fetch('/api/user-api/add', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token },
        body: JSON.stringify({ api_name: name, endpoint: url, method: method })
    });
    window.__openExternalApiPage();
};

// Capability settings (configuration) is separate from chat capsule selection.
window.openCapabilitySettings = function () {
  const html = `
    <div class="me-menu">
      <div class="me-menu-item" id="cap-settings-api" onclick="window.__openExternalApiPage && window.__openExternalApiPage()"><span class="menu-icon">🔌</span><span class="menu-label">${t('cap_external_api')}</span><span class="menu-arrow">›</span></div>
      <div class="me-menu-item" id="cap-settings-skill" onclick="window.openCapabilitySkillInfo && window.openCapabilitySkillInfo()"><span class="menu-icon">🧠</span><span class="menu-label">${t('cap_skills')}</span><span class="menu-arrow">›</span></div>
      <div class="me-menu-item" id="cap-settings-mcp" onclick="window.openCapabilityMcpInfo && window.openCapabilityMcpInfo()"><span class="menu-icon">🔗</span><span class="menu-label">${t('cap_mcp')}</span><span class="menu-arrow">›</span></div>
    </div>`;
  window.openSubpage(t('capability_settings'), html);
};

window.openCapabilitySkillInfo = async function () {
  const token = localStorage.getItem('sases_token');
  try {
    const res = await fetch('/skills', { headers: { Authorization: 'Bearer ' + token } });
    const data = await res.json();
    const skills = data.skills || [];
    let html = `<div class="me-menu"><div class="me-menu-item" id="skill-add" style="justify-content:center;color:#007aff;">+ ${t('cap_add_skill')}</div></div>`;
    html += skills.length ? '<div class="me-menu">' + skills.map(s => `<div class="me-menu-item"><div class="menu-label">${s.name || s.title || s.id}<div class="menu-desc">${s.description || ''}</div></div><button class="save-btn" style="background:#ff3b30;padding:4px 8px;font-size:12px;" onclick="window.__deleteSkill('${s.name || s.id}')">${t('cap_delete')}</button></div>`).join('') + '</div>' : `<div class="subpage-placeholder">${t('cap_no_skills')}</div>`;
    window.openSubpage(t('cap_skills'), html);
    const _skillAdd = document.getElementById('skill-add');
    if (_skillAdd) _skillAdd.onclick = () => window.__addSkillForm();
  } catch (e) {
    window.openSubpage(t('cap_skills'), `<div class="subpage-placeholder">${t('cap_load_failed')}</div>`);
  }
};

window.__addSkillForm = function () {
  const html = `
    <div style="padding:15px;">
      <input id="skill-name" placeholder="${t('cap_skill_name_ph')}" style="width:100%;margin-bottom:10px;padding:8px;">
      <textarea id="skill-content" placeholder="${t('cap_skill_content_ph')}" style="width:100%;height:300px;padding:8px;font-family:monospace;"></textarea>
      <button class="save-btn" id="skill-save" style="width:100%;margin-top:10px;">${t('cap_save_skill')}</button>
    </div>`;
  window.openSubpage(t('cap_add_skill_title'), html, { returnAction: () => window.openCapabilitySkillInfo() });
  setTimeout(() => {
    document.getElementById('skill-save').onclick = async () => {
      const token = localStorage.getItem('sases_token');
      const name = document.getElementById('skill-name').value.trim();
      const content = document.getElementById('skill-content').value;
      if (!name || !content.trim()) { alert(t('cap_fill_skill')); return; }
      try {
        const res = await fetch('/skills', { method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token }, body: JSON.stringify({ name, content }) });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
        window.closeSubpage();
        window.openCapabilitySkillInfo();
      } catch (e) { alert(t('cap_save_failed') + ': ' + e.message); }
    };
  }, 50);
};

window.__deleteSkill = async function (name) {
  if (!confirm(t('cap_delete_skill') + ' ' + name + '?')) return;
  const token = localStorage.getItem('sases_token');
  await fetch('/skills/' + encodeURIComponent(name), { method: 'DELETE', headers: { Authorization: 'Bearer ' + token } });
  window.openCapabilitySkillInfo();
};

window.openCapabilityMcpInfo = async function () {
  const token = localStorage.getItem('sases_token');
  try {
    const res = await fetch('/mcp/servers', { headers: { Authorization: 'Bearer ' + token } });
    const data = await res.json();
    if (!res.ok) {
      window.openSubpage(t('cap_mcp'), `<div class="subpage-placeholder">${data.detail || t('cap_mcp_disabled')}</div>`);
      return;
    }
    const servers = data.servers || [];
    let html = `<div class="me-menu"><div class="me-menu-item" id="mcp-add" style="justify-content:center;color:#007aff;">+ ${t('cap_add_mcp')}</div></div>`;
    html += servers.length ? '<div class="me-menu">' + servers.map(s => `<div class="me-menu-item"><div class="menu-label">${s.name || s.id}<div class="menu-desc">${s.command || ''} ${(s.args || []).join(' ')}</div></div><button class="save-btn" style="background:#34c759;padding:4px 8px;font-size:12px;margin-right:4px;" onclick="window.__testMcp(${s.id})">${t('cap_test')}</button><button class="save-btn" style="background:#ff3b30;padding:4px 8px;font-size:12px;" onclick="window.__deleteMcp(${s.id})">${t('cap_delete')}</button></div>`).join('') + '</div>' : `<div class="subpage-placeholder">${t('cap_no_mcp')}</div>`;
    window.openSubpage(t('cap_mcp'), html);
    const _mcpAdd = document.getElementById('mcp-add');
    if (_mcpAdd) _mcpAdd.onclick = () => window.__addMcpForm();
  } catch (e) {
    window.openSubpage(t('cap_mcp'), `<div class="subpage-placeholder">${t('cap_mcp_load_failed')}</div>`);
  }
};

window.__addMcpForm = function () {
  const html = `
    <div style="padding:15px;">
      <input id="mcp-name" placeholder="${t('cap_mcp_name_ph')}" style="width:100%;margin-bottom:10px;padding:8px;">
      <input id="mcp-command" placeholder="${t('cap_mcp_command_ph')}" style="width:100%;margin-bottom:10px;padding:8px;">
      <input id="mcp-args" placeholder="${t('cap_mcp_args_ph')}" style="width:100%;margin-bottom:10px;padding:8px;">
      <button class="save-btn" id="mcp-save" style="width:100%;">${t('cap_save')}</button>
    </div>`;
  window.openSubpage(t('cap_add_mcp_title'), html, { returnAction: () => window.openCapabilityMcpInfo() });
  setTimeout(() => {
    document.getElementById('mcp-save').onclick = async () => {
      const token = localStorage.getItem('sases_token');
      const name = document.getElementById('mcp-name').value.trim();
      const command = document.getElementById('mcp-command').value.trim();
      const args = document.getElementById('mcp-args').value.trim().split(/\s+/).filter(Boolean);
      if (!name || !command) { alert(t('cap_fill_mcp')); return; }
      try {
        const res = await fetch('/mcp/servers', { method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token }, body: JSON.stringify({ name, command, args, env: {} }) });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
        window.closeSubpage();
        window.openCapabilityMcpInfo();
      } catch (e) { alert(t('cap_add_failed') + ': ' + e.message); }
    };
  }, 50);
};

window.__deleteMcp = async function (id) {
  if (!confirm(t('cap_delete_mcp') + '?')) return;
  const token = localStorage.getItem('sases_token');
  await fetch('/mcp/servers/' + id, { method: 'DELETE', headers: { Authorization: 'Bearer ' + token } });
  window.openCapabilityMcpInfo();
};

window.__capShowResult = function (ok, title, text) {
  const old = document.getElementById('cap-result-modal');
  if (old) old.remove();
  const wrap = document.createElement('div');
  wrap.id = 'cap-result-modal';
  wrap.style.cssText = 'position:fixed;inset:0;z-index:10000;background:rgba(0,0,0,.35);display:flex;align-items:center;justify-content:center;';
  wrap.innerHTML = `<div style="width:min(460px,90vw);background:#fff;border-radius:12px;padding:18px;box-shadow:0 10px 30px rgba(0,0,0,.2);">
    <div style="font-weight:600;font-size:16px;color:${ok ? '#34c759' : '#ff3b30'};margin-bottom:8px;">${title}</div>
    <pre style="white-space:pre-wrap;word-break:break-word;max-height:260px;overflow:auto;background:#f7f8fa;padding:10px;border-radius:8px;font-size:12px;">${text}</pre>
    <button id="cap-result-close" style="width:100%;margin-top:12px;padding:8px;border:none;border-radius:8px;background:#007aff;color:#fff;">${t('cap_close')}</button>
  </div>`;
  document.body.appendChild(wrap);
  document.getElementById('cap-result-close').onclick = () => wrap.remove();
  wrap.onclick = (e) => { if (e.target === wrap) wrap.remove(); };
};

window.__testMcp = async function (id) {
  const token = localStorage.getItem('sases_token');
  try {
    const res = await fetch('/mcp/servers/' + id + '/test', { method: 'POST', headers: { Authorization: 'Bearer ' + token } });
    const data = await res.json();
    window.__capShowResult(res.ok, res.ok ? t('cap_test_success') : t('cap_test_failed'), JSON.stringify(data, null, 2).slice(0, 2000));
  } catch (e) {
    window.__capShowResult(false, t('cap_test_failed'), e.message || String(e));
  }
};

if (typeof window !== 'undefined' && window.openCapabilitySettings) registerSubpageRoute('capabilities', window.openCapabilitySettings, { title: t('capability_settings') });
if (typeof window !== 'undefined' && window.openCapabilitySkillInfo) registerSubpageRoute('skills', window.openCapabilitySkillInfo, { title: t('cap_skills') });
if (typeof window !== 'undefined' && window.openCapabilityMcpInfo) registerSubpageRoute('mcp', window.openCapabilityMcpInfo, { title: t('cap_mcp') });

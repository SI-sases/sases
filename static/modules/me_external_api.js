import { t } from './i18n.js';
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
      <div class="me-menu-item" id="cap-settings-api"><span class="menu-icon">🔌</span><span class="menu-label">${t('cap_external_api')}</span><span class="menu-arrow">›</span></div>
      <div class="me-menu-item" id="cap-settings-skill"><span class="menu-icon">🧠</span><span class="menu-label">${t('cap_skills')}</span><span class="menu-arrow">›</span></div>
      <div class="me-menu-item" id="cap-settings-mcp"><span class="menu-icon">🔗</span><span class="menu-label">${t('cap_mcp')}</span><span class="menu-arrow">›</span></div>
    </div>`;
  window.openSubpage(t('capability_settings'), html);
  setTimeout(() => {
    const apiEntry = document.getElementById('cap-settings-api');
    if (apiEntry) apiEntry.onclick = () => window.__openExternalApiPage && window.__openExternalApiPage();
    const skillEntry = document.getElementById('cap-settings-skill');
    if (skillEntry) skillEntry.onclick = () => window.openCapabilitySkillInfo && window.openCapabilitySkillInfo();
    const mcpEntry = document.getElementById('cap-settings-mcp');
    if (mcpEntry) mcpEntry.onclick = () => window.openCapabilityMcpInfo && window.openCapabilityMcpInfo();
  }, 50);
};

window.openCapabilitySkillInfo = async function () {
  window.openSubpage(t('cap_skills'), '<div class="subpage-placeholder">加载中...</div>');
  try {
    const token = localStorage.getItem('sases_token');
    const res = await fetch('/skills', { headers: { Authorization: 'Bearer ' + token } });
    const data = await res.json();
    const skills = data.skills || [];
    const html = skills.length ? '<div class="me-menu">' + skills.map(s => `<div class="me-menu-item"><div class="menu-label">${s.name || s.id}</div><div class="menu-desc">${s.description || ''}</div></div>`).join('') + '</div>' : '<div class="subpage-placeholder">暂无技能，放入 data/skills/&lt;name&gt;/SKILL.md</div>';
    window.openSubpage(t('cap_skills'), html);
  } catch (e) {
    window.openSubpage(t('cap_skills'), '<div class="subpage-placeholder">加载失败</div>');
  }
};

window.openCapabilityMcpInfo = async function () {
  window.openSubpage(t('cap_mcp'), '<div class="subpage-placeholder">加载中...</div>');
  try {
    const token = localStorage.getItem('sases_token');
    const res = await fetch('/mcp/servers', { headers: { Authorization: 'Bearer ' + token } });
    const data = await res.json();
    const servers = data.servers || [];
    const html = servers.length ? '<div class="me-menu">' + servers.map(s => `<div class="me-menu-item"><div class="menu-label">${s.name || s.id}</div><div class="menu-desc">${s.url || ''}</div></div>`).join('') + '</div>' : '<div class="subpage-placeholder">暂无 MCP 服务</div>';
    window.openSubpage(t('cap_mcp'), html);
  } catch (e) {
    window.openSubpage(t('cap_mcp'), '<div class="subpage-placeholder">MCP 未启用或加载失败</div>');
  }
};

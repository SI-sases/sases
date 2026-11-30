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
      <div class="me-menu-item" id="cap-settings-api" onclick="window.__openExternalApiPage && window.__openExternalApiPage()"><span class="menu-icon">🔌</span><span class="menu-label">${t('cap_external_api')}</span><span class="menu-arrow">›</span></div>
      <div class="me-menu-item" id="cap-settings-skill" onclick="window.openCapabilitySkillInfo && window.openCapabilitySkillInfo()"><span class="menu-icon">🧠</span><span class="menu-label">${t('cap_skills')}</span><span class="menu-arrow">›</span></div>
      <div class="me-menu-item" id="cap-settings-mcp" onclick="window.openCapabilityMcpInfo && window.openCapabilityMcpInfo()"><span class="menu-icon">🔗</span><span class="menu-label">${t('cap_mcp')}</span><span class="menu-arrow">›</span></div>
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
  const token = localStorage.getItem('sases_token');
  try {
    const res = await fetch('/skills', { headers: { Authorization: 'Bearer ' + token } });
    const data = await res.json();
    const skills = data.skills || [];
    let html = '<div class="me-menu"><div class="me-menu-item" id="skill-add"><span class="menu-label">+ 添加技能</span></div></div>';
    html += skills.length ? '<div class="me-menu">' + skills.map(s => `<div class="me-menu-item"><div class="menu-label">${s.name || s.title || s.id}<div class="menu-desc">${s.description || ''}</div></div><button class="save-btn" style="background:#ff3b30;padding:4px 8px;font-size:12px;" onclick="window.__deleteSkill('${s.name || s.id}')">删除</button></div>`).join('') + '</div>' : '<div class="subpage-placeholder">暂无技能，放入 data/skills/&lt;name&gt;/SKILL.md</div>';
    window.openSubpage(t('cap_skills'), html);
    document.getElementById('skill-add').onclick = () => window.__addSkillForm();
  } catch (e) {
    window.openSubpage(t('cap_skills'), '<div class="subpage-placeholder">加载失败</div>');
  }
};

window.__addSkillForm = function () {
  const html = `
    <div style="padding:15px;">
      <input id="skill-name" placeholder="技能名，例如 my-skill" style="width:100%;margin-bottom:10px;padding:8px;">
      <textarea id="skill-content" placeholder="SKILL.md 内容，需包含 name / description frontmatter" style="width:100%;height:300px;padding:8px;font-family:monospace;"></textarea>
      <button class="save-btn" id="skill-save" style="width:100%;margin-top:10px;">保存技能</button>
    </div>`;
  window.openSubpage('添加技能', html, { returnAction: () => window.openCapabilitySkillInfo() });
  setTimeout(() => {
    document.getElementById('skill-save').onclick = async () => {
      const token = localStorage.getItem('sases_token');
      const name = document.getElementById('skill-name').value.trim();
      const content = document.getElementById('skill-content').value;
      if (!name || !content.trim()) { alert('请填写技能名和内容'); return; }
      try {
        const res = await fetch('/skills', { method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token }, body: JSON.stringify({ name, content }) });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
        window.closeSubpage();
        window.openCapabilitySkillInfo();
      } catch (e) { alert('保存失败: ' + e.message); }
    };
  }, 50);
};

window.__deleteSkill = async function (name) {
  if (!confirm('删除技能 ' + name + '？')) return;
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
      window.openSubpage(t('cap_mcp'), `<div class="subpage-placeholder">${data.detail || 'MCP 未启用'}</div>`);
      return;
    }
    const servers = data.servers || [];
    let html = '<div class="me-menu"><div class="me-menu-item" id="mcp-add"><span class="menu-label">+ 添加 MCP 服务</span></div></div>';
    html += servers.length ? '<div class="me-menu">' + servers.map(s => `<div class="me-menu-item"><div class="menu-label">${s.name || s.id}<div class="menu-desc">${s.command || ''} ${(s.args || []).join(' ')}</div></div><button class="save-btn" style="background:#34c759;padding:4px 8px;font-size:12px;margin-right:4px;" onclick="window.__testMcp(${s.id})">测试</button><button class="save-btn" style="background:#ff3b30;padding:4px 8px;font-size:12px;" onclick="window.__deleteMcp(${s.id})">删除</button></div>`).join('') + '</div>' : '<div class="subpage-placeholder">暂无 MCP 服务</div>';
    window.openSubpage(t('cap_mcp'), html);
    document.getElementById('mcp-add').onclick = () => window.__addMcpForm();
  } catch (e) {
    window.openSubpage(t('cap_mcp'), '<div class="subpage-placeholder">MCP 未启用或加载失败</div>');
  }
};

window.__addMcpForm = function () {
  const html = `
    <div style="padding:15px;">
      <input id="mcp-name" placeholder="名称，例如 filesystem" style="width:100%;margin-bottom:10px;padding:8px;">
      <input id="mcp-command" placeholder="命令，例如 npx" style="width:100%;margin-bottom:10px;padding:8px;">
      <input id="mcp-args" placeholder="参数，空格分隔，例如 -y @modelcontextprotocol/server-filesystem D:/" style="width:100%;margin-bottom:10px;padding:8px;">
      <button class="save-btn" id="mcp-save" style="width:100%;">保存</button>
    </div>`;
  window.openSubpage('添加 MCP 服务', html, { returnAction: () => window.openCapabilityMcpInfo() });
  setTimeout(() => {
    document.getElementById('mcp-save').onclick = async () => {
      const token = localStorage.getItem('sases_token');
      const name = document.getElementById('mcp-name').value.trim();
      const command = document.getElementById('mcp-command').value.trim();
      const args = document.getElementById('mcp-args').value.trim().split(/\s+/).filter(Boolean);
      if (!name || !command) { alert('请填写名称和命令'); return; }
      try {
        const res = await fetch('/mcp/servers', { method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token }, body: JSON.stringify({ name, command, args, env: {} }) });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
        window.closeSubpage();
        window.openCapabilityMcpInfo();
      } catch (e) { alert('添加失败: ' + e.message); }
    };
  }, 50);
};

window.__deleteMcp = async function (id) {
  if (!confirm('删除这个 MCP 服务？')) return;
  const token = localStorage.getItem('sases_token');
  await fetch('/mcp/servers/' + id, { method: 'DELETE', headers: { Authorization: 'Bearer ' + token } });
  window.openCapabilityMcpInfo();
};


window.__testMcp = async function (id) {
  const token = localStorage.getItem('sases_token');
  try {
    const res = await fetch('/mcp/servers/' + id + '/test', { method: 'POST', headers: { Authorization: 'Bearer ' + token } });
    const data = await res.json();
    alert(res.ok ? ('测试成功: ' + JSON.stringify(data).slice(0, 300)) : ('测试失败: ' + (data.detail || res.status)));
  } catch (e) { alert('测试失败: ' + e.message); }
};

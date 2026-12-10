// Extracted from groups.html

const token=(sessionStorage.getItem('sases_token')||localStorage.getItem('sases_token'));if(!token)location.href='/static/login.html';const $=id=>document.getElementById(id);const esc=s=>String(s||'').replace(/[<>&]/g,c=>({'<':'&lt;','>':'&gt;','&':'&amp;'}[c]));
async function api(p,o){const r=await fetch(p,Object.assign({headers:{Authorization:'Bearer '+token}},o||{}));if(r.status===401){localStorage.clear();location.href='/static/login.html';}return r.json();}
let gid=null;

function loadTasks(){var b=$('tasksBtn');if(b){b.click();b.click();}}
async function loadRedPackets(){
 if(!gid)return; const box=$('redBox'); if(!box)return;
 try{
  const d=await api('/group/'+gid+'/red-packets/active'); const a=d.packets||[];
  if(!a.length){box.style.display='none';return;}
  box.style.display='block'; box.innerHTML='<b>红包</b> <button id="expireRed" style="font-size:11px">清理过期</button>'+a.map(function(x){return '<div style="padding:4px 0">#'+x.id+' 剩余 '+x.remaining_count+'/'+x.total_count+' <button class="claimRed" data-id="'+x.id+'" style="background:#ef4444;padding:2px 6px;font-size:11px">抢</button><button class="redDetail" data-id="'+x.id+'" style="padding:2px 6px;font-size:11px">详情</button></div>';}).join('');
  box.querySelectorAll('.claimRed').forEach(function(b){b.onclick=async function(){try{const r=await api('/group/red-packets/'+b.dataset.id+'/claim',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:'{}'});alert('抢到: '+(r.amount||r.credits||'ok'));loadRedPackets();}catch(e){alert('领取失败: '+e.message);}};});box.querySelectorAll('.redDetail').forEach(function(b){b.onclick=async function(){try{const d=await api('/group/red-packets/'+b.dataset.id);alert('红包 #'+d.id+'\n总额: '+(d.total_amount||'')+'\n剩余: '+(d.remaining_count||0)+'/'+(d.total_count||0)+'\n状态: '+(d.status||''));}catch(e){alert('详情失败: '+e.message);}};});
 }catch(e){box.style.display='none';}
}

$('redBox').addEventListener('click', async function(ev){if(ev.target.id!=='expireRed')return;try{const r=await api('/group/red-packets/expire',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:'{}'});alert('已清理: '+(r.expired||r.count||'ok'));loadRedPackets();}catch(e){alert('清理失败: '+e.message);}});
async function load(){try{const d=await api('/group/list');const a=d.groups||[];$('list').innerHTML=a.length?a.map(g=>'<div class="item" data-id="'+g.id+'" data-name="'+esc(g.name)+'"><div class="name">'+esc(g.name)+'</div><div class="small">'+g.member_count+' 人 · 未读 '+g.unread_count+'</div></div>').join(''):'<div class="empty">暂无群组</div>';$('list').querySelectorAll('.item').forEach(el=>el.onclick=()=>openG(el.dataset.id,el.dataset.name));}catch(e){$('list').innerHTML='<div class="empty">加载失败</div>';}}
async function openG(id,name){gid=id;$('title').textContent=name;$('chat').classList.add('show');$('msgs').innerHTML='加载中...';try{const d=await api('/group/'+id+'/messages');paint(d.messages||[]);loadRedPackets();}catch(e){$('msgs').textContent='加载失败';}}
function paint(a){$('msgs').innerHTML=a.map(m=>'<div class="msg '+(String(m.sender_id||'')===String(localStorage.getItem('sases_user_id')||'')?'me':'')+'">'+esc(m.content)+'</div>').join('');$('msgs').scrollTop=$('msgs').scrollHeight;}






$('settingsBtn').onclick=async()=>{if(!gid)return;const box=$('settingsBox');if(box.style.display==='block'){box.style.display='none';return;}box.style.display='block';try{const d=await api('/group/'+gid+'/info');$('setMode').value=d.mode||'normal';$('setAnn').value=d.announcement||'';}catch(e){}};
$('saveSet').onclick=async()=>{if(!gid)return;try{await api('/group/'+gid+'/mode',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify({mode:$('setMode').value})});await api('/group/'+gid+'/announcement',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify({content:$('setAnn').value})});alert('已保存');}catch(e){alert('保存失败: '+e.message);}};

$('modeBtn').onclick=async()=>{if(!gid)return;const m=prompt('群模式：normal 或 swarm','normal');if(!m)return;try{await api('/group/'+gid+'/mode',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify({mode:m})});alert('已切换: '+m);}catch(e){alert('切换失败: '+e.message);}};

$('redBtn').onclick=async()=>{if(!gid)return;const total=prompt('红包总积分');if(!total)return;const count=prompt('红包个数','1');if(!count)return;try{const r=await api('/group/'+gid+'/red-packets/create',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify({total_amount:Number(total),total_count:Number(count),message:'手气红包',source_type:'user',packet_type:'lucky'})});alert('红包已创建: '+(r.id||r.packet_id||'ok'));loadRedPackets();}catch(e){alert('发红包失败: '+e.message);}};

$('annBtn').onclick=async()=>{if(!gid)return;try{const d=await api('/group/'+gid+'/announcement');const box=$('annBox');box.style.display='block';box.textContent='公告：'+(d.announcement||'暂无');if(confirm('编辑群公告？')){const txt=prompt('群公告内容',d.announcement||'');if(txt!==null){await api('/group/'+gid+'/announcement',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify({content:txt})});box.textContent='公告：'+txt;}}}catch(e){alert('公告失败: '+e.message);}};

$('tasksBtn').onclick=async()=>{const box=$('tasksBox');if(box.style.display==='block'){box.style.display='none';return;}if(!gid)return;box.style.display='block';box.textContent='加载中...';try{const d=await api('/group/'+gid+'/tasks');const a=d.tasks||[];box.innerHTML='<button id="publishTask" style="margin-bottom:6px">发布任务</button>'+(a.length?a.map(x=>'<div style="padding:4px 0">#'+x.id+' '+esc(x.title||x.content||'任务')+' · '+esc(x.status||'')+' <button class="submitTask" data-id="'+x.id+'" style="background:#2563eb;padding:2px 6px;font-size:11px">提交</button><button class="taskDetail" data-id="'+x.id+'" style="padding:2px 6px;font-size:11px">详情</button></div>').join(''):'<div>暂无任务</div>');var pb=document.getElementById('publishTask');if(pb)pb.onclick=async function(){var title=prompt('任务标题');if(!title)return;var reward=prompt('奖励积分（至少10）','10')||'10';try{await api('/group/'+gid+'/tasks/publish',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify({title:title,description:'',category:'general',reward:Number(reward)})});alert('任务已发布');$('tasksBtn').click();$('tasksBtn').click();}catch(e){alert('发布失败: '+e.message);}};}catch(e){box.textContent='加载失败';}};

$('tasksBox').addEventListener('click', async function(ev){
 var st=ev.target.closest('.submitTask');
 if(st){var txt=prompt('提交内容');if(!txt)return;try{await api('/group/tasks/'+st.dataset.id+'/submit',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify({content:txt,content_type:'text'})});alert('已提交');st.disabled=true;}catch(e){alert('提交失败: '+e.message);}return;}
 var td=ev.target.closest('.taskDetail');
 if(td){try{var d=await api('/group/tasks/'+td.dataset.id);var s=d.submissions||[];var h='<b>#'+d.id+' '+esc(d.title||'')+'</b><div>状态: '+esc(d.status||'')+'</div><div>奖励: '+esc(d.reward_credits||0)+'</div>';s.forEach(function(x){h+='<div style="padding:6px 0;border-top:1px solid #eee">#'+x.id+' '+esc(x.submitter_name||'匿名')+': '+esc(String(x.content||'').slice(0,120))+(d.status==='open'?' <button class="selectSub" data-task="'+d.id+'" data-sub="'+x.id+'" style="background:#2563eb;padding:2px 6px;font-size:11px">选标</button>':'')+'</div>';});if(d.status==='open')h+='<button class="rejectTask" data-task="'+d.id+'" style="background:#ef4444;margin-top:6px">拒绝全部</button>';h+='<button class="closeTaskDetail" style="margin-top:6px">关闭</button>';$('tasksBox').innerHTML=h;}catch(e){alert('详情失败: '+e.message);}return;}
 var ss=ev.target.closest('.selectSub');
 if(ss){try{await api('/group/tasks/'+ss.dataset.task+'/select',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify({submission_id:Number(ss.dataset.sub)})});alert('已选标');$('tasksBtn').click();$('tasksBtn').click();}catch(e){alert('选标失败: '+e.message);}return;}
 var rj=ev.target.closest('.rejectTask');
 if(rj){var reason=prompt('拒绝原因','不符合要求');if(reason===null)return;try{await api('/group/tasks/'+rj.dataset.task+'/reject',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify({reason:reason})});alert('已拒绝');$('tasksBtn').click();$('tasksBtn').click();}catch(e){alert('拒绝失败: '+e.message);}return;}
 if(ev.target.closest('.closeTaskDetail')){$('tasksBtn').click();$('tasksBtn').click();}
});

$('membersBtn').onclick=async()=>{
 const box=$('membersBox');
 if(box.style.display==='block'){box.style.display='none';return;}
 if(!gid)return;
 box.style.display='block'; box.textContent='加载中...';
 try{const d=await api('/group/'+gid+'/members');const a=d.members||[];box.innerHTML=a.map(function(m){var me=String(localStorage.getItem('sases_user_id')||'');var rm=(String(m.user_id)!==me)?' <button class="rm" data-u="'+esc(String(m.user_id))+'" style="background:#ef4444;padding:2px 6px;font-size:11px">移除</button>':'';var roleSel=(String(m.user_id)!==me)?' <select class="role" data-u="'+esc(String(m.user_id))+'"><option value="member"'+((m.role||'member')==='member'?' selected':'')+'>member</option><option value="admin"'+(m.role==='admin'?' selected':'')+'>admin</option></select>':'';return '<div style="padding:4px 0">'+esc(m.display_name||m.user_id)+' · '+roleSel+rm+'</div>';}).join('')||'暂无成员';box.querySelectorAll('.rm').forEach(function(b){b.onclick=async function(ev){ev.stopPropagation();if(!confirm('移除此成员？'))return;try{await api('/group/'+gid+'/remove-member',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify({username_or_id:b.dataset.u})});$('membersBtn').click();$('membersBtn').click();}catch(e){alert('移除失败: '+e.message);}};});box.querySelectorAll('.role').forEach(function(b){b.onchange=async function(ev){ev.stopPropagation();try{await api('/group/'+gid+'/members/role',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify({username_or_id:b.dataset.u,role:b.value})});}catch(e){alert('角色修改失败: '+e.message);}};});}
 catch(e){box.textContent='加载失败';}
};


$('createGroup').onclick=async()=>{const n=$('newGroup').value.trim();if(!n)return;try{await api('/group/create',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify({name:n})});$('newGroup').value='';load();}catch(e){alert('创建失败: '+e.message);}};
$('inviteBtn').onclick=async()=>{if(!gid)return;const u=prompt('用户名或 SASES ID');if(!u)return;try{await api('/group/invite',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify({group_id:Number(gid),username_or_id:u})});alert('已邀请');}catch(e){alert('邀请失败: '+e.message);}};

$('dismissBtn').onclick=async()=>{if(!gid)return;if(!confirm('确定解散该群？'))return;try{await api('/group/'+gid+'/dismiss',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:'{}'});$('chat').classList.remove('show');gid=null;load();}catch(e){alert('解散失败: '+e.message);}};

$('leaveBtn').onclick=async()=>{if(!gid)return;if(!confirm('退出该群？'))return;try{await api('/group/'+gid+'/leave',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:'{}'});$('chat').classList.remove('show');gid=null;load();}catch(e){alert('退出失败: '+e.message);}};

$('back').onclick=()=>{$('chat').classList.remove('show');gid=null;};
$('send').onclick=async()=>{const text=$('input').value.trim();if(!text||!gid)return;$('input').value='';try{await api('/group/'+gid+'/messages',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify({content:text})});await new Promise(r=>setTimeout(r,400));const d=await api('/group/'+gid+'/messages');paint(d.messages||[]);}catch(e){alert('发送失败: '+e.message);}};
$('input').addEventListener('keypress',e=>{if(e.key==='Enter')$('send').click();});
load();

export const ready = true;

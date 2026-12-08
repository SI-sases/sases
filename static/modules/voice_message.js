// Hold-to-record voice messages for group / direct chats.
import { api } from './api.js';

let recorder = null;
let timer = null;
let chunks = [];
let startedAt = 0;

function _toast(text) {
  if (window.showToast) window.showToast(text, 2600);
  else if (window.alert) window.alert(text);
}

function _overlay() {
  let box = document.getElementById('voice-record-overlay');
  if (box) return box;
  box = document.createElement('div');
  box.id = 'voice-record-overlay';
  box.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.35);z-index:12600;display:flex;align-items:flex-end;justify-content:center;';
  box.innerHTML = '<div style="width:min(100%,520px);background:#fff;border-radius:16px 16px 0 0;padding:20px;text-align:center;font-family:system-ui">'
    + '<div style="font-size:16px;font-weight:600;margin-bottom:8px">录音中</div>'
    + '<div id="voice-record-time" style="color:#07c160;font-size:28px;margin:14px 0">0"</div>'
    + '<button id="voice-stop-btn" style="width:100%;border:0;border-radius:10px;background:#ff3b30;color:#fff;padding:13px;font-size:16px">停止并发送</button>'
    + '<button id="voice-cancel-btn" style="width:100%;border:0;border-radius:10px;background:#f2f2f2;color:#333;padding:12px;font-size:15px;margin-top:8px">取消</button>'
    + '</div>';
  document.body.appendChild(box);
  return box;
}

function _cleanup() {
  if (timer) clearInterval(timer);
  timer = null;
  const box = document.getElementById('voice-record-overlay');
  if (box) box.remove();
  if (recorder && recorder.stream) {
    recorder.stream.getTracks().forEach(track => track.stop());
  }
  recorder = null;
  chunks = [];
}

export async function recordVoiceMessage() {
  const isGroup = !!window.currentGroupId;
  const conversationId = window.chatState && window.chatState.conversationId;
  if (!isGroup && !conversationId) { _toast('请先打开聊天'); return; }
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.MediaRecorder) {
    _toast('当前浏览器不支持录音'); return;
  }
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (e) {
    _toast('无法获取麦克风权限'); return;
  }
  try {
    const mime = MediaRecorder.isTypeSupported('audio/webm;codecs=opus') ? 'audio/webm;codecs=opus' : '';
    recorder = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
  } catch (e) {
    _toast('录音初始化失败'); stream.getTracks().forEach(t => t.stop()); return;
  }
  chunks = [];
  startedAt = Date.now();
  recorder.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
  recorder.start();
  const box = _overlay();
  const timeEl = box.querySelector('#voice-record-time');
  timer = setInterval(() => {
    const sec = Math.min(60, Math.floor((Date.now() - startedAt) / 1000));
    if (timeEl) timeEl.textContent = sec + '"';
    if (sec >= 60 && recorder && recorder.state === 'recording') recorder.stop();
  }, 250);
  const stop = () => { if (recorder && recorder.state === 'recording') recorder.stop(); };
  box.querySelector('#voice-stop-btn').onclick = stop;
  box.querySelector('#voice-cancel-btn').onclick = () => { _cleanup(); };
  recorder.onstop = async () => {
    const duration = Math.max(1, Math.round((Date.now() - startedAt) / 1000));
    const mime = recorder.mimeType || 'audio/webm';
    const blob = new Blob(chunks, { type: mime });
    _cleanup();
    if (!blob.size) { _toast('录音为空'); return; }
    try {
      const ext = mime.includes('mp4') ? 'm4a' : 'webm';
      const file = new File([blob], 'voice.' + ext, { type: mime });
      const up = await api.uploadFile(file);
      if (!up || !up.url) throw new Error('upload failed');
      const content = '[VOICE]:' + up.url + '|' + duration + '|' + mime;
      if (isGroup) await api.sendGroupMessage(window.currentGroupId, content, window.currentAgentId || null);
      else await api.sendMessage({ conversation_id: conversationId, content });
      if (window.showToast) window.showToast('已发送语音', 1800);
    } catch (e) {
      _toast('语音发送失败');
    }
  };
}

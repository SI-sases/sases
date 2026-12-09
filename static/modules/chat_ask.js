// static/modules/chat_ask.js
// ask_user v2: model question card with options + custom input.
(function () {
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  }

  function show(d) {
    var box = document.getElementById('chat-messages');
    if (!box || !d || !d.question) return;
    var st = window.chatState || {};
    if (d.conversation_id && st.conversationId && String(d.conversation_id) !== String(st.conversationId)) return;
    var opts = Array.isArray(d.options) ? d.options.filter(function (o) { return o && o.label; }) : [];
    var allowInput = d.allow_input !== false;
    var multi = !!d.multi_select;
    var card = document.createElement('div');
    card.className = 'ask-card';
    card.style.cssText = 'margin:10px 14px;background:#f5f8ff;border:1px solid #cfe0ff;border-radius:10px;' +
      'padding:10px 12px;font-family:system-ui;font-size:12px;color:#333';
    var optsHtml = opts.map(function (o, i) {
      var rec = o.recommended ? 'border-color:#007aff;background:#eef5ff;' : 'border-color:#d1d5db;background:#fff;';
      return '<button class="ask-option" data-i="' + i + '" style="margin:4px 6px 4px 0;padding:7px 12px;border:1px solid;' +
        'border-radius:8px;' + rec + 'color:#1f2937;cursor:pointer">' +
        (o.recommended ? '推荐 · ' : '') + esc(o.label) + '</button>';
    }).join('');
    card.innerHTML =
      '<div style="font-weight:600;color:#1a5fb4;margin-bottom:4px">' + esc(t('ask_need_more')) + '</div>' +
      '<div style="margin-bottom:8px;white-space:pre-wrap">' + esc(d.question) + '</div>' +
      (optsHtml ? '<div class="ask-options">' + optsHtml + '</div>' : '') +
      (allowInput ? '<div style="display:flex;gap:6px;margin-top:4px">' +
        '<input class="ask-input" style="flex:1;border:1px solid #ddd;border-radius:6px;padding:6px 8px;font-size:12px" placeholder="' + esc(t('ask_input_ph')) + '">' +
        '<button class="ask-send" style="border:none;background:#007aff;color:#fff;border-radius:6px;padding:6px 12px;font-size:12px;cursor:pointer">' + esc(t('ask_send')) + '</button>' +
        '</div>' : '') +
      (multi ? '<button class="ask-multi-send" style="margin-top:8px;border:none;background:#007aff;color:#fff;border-radius:6px;padding:7px 12px;font-size:12px;cursor:pointer">提交选择</button>' : '');
    box.appendChild(card);
    box.scrollTop = box.scrollHeight;
    var input = card.querySelector('.ask-input');
    var picked = {};
    if (input) input.focus();

    function submit(text) {
      text = String(text || '').trim();
      if (!text) return;
      card.querySelectorAll('button').forEach(function (b) { b.disabled = true; });
      function fallbackSend() {
        var chatInput = document.getElementById('chat-input');
        var sendBtn = document.getElementById('send-btn');
        if (!chatInput || !sendBtn) return;
        chatInput.value = text;
        chatInput.dispatchEvent(new Event('input', { bubbles: true }));
        card.style.opacity = '0.75';
        sendBtn.click();
      }
      fetch('/agent/questions/' + encodeURIComponent(d.question_id) + '/answer', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': 'Bearer ' + (localStorage.getItem('sases_token') || '')
        },
        body: JSON.stringify({ answer: text })
      }).then(function (r) { return r.json(); }).then(function (j) {
        if (j && j.resumed) card.style.opacity = '0.75';
        else fallbackSend();
      }).catch(function () { fallbackSend(); });
    }

    card.querySelectorAll('.ask-option').forEach(function (b) {
      b.onclick = function () {
        var o = opts[Number(b.getAttribute('data-i'))];
        if (multi) {
          var key = String(o.value || o.label);
          if (picked[key]) { delete picked[key]; b.style.outline = ''; }
          else { picked[key] = true; b.style.outline = '2px solid #007aff'; }
          return;
        }
        submit(o.value || o.label);
      };
    });
    var multiBtn = card.querySelector('.ask-multi-send');
    if (multiBtn) multiBtn.onclick = function () { submit(Object.keys(picked).join('、')); };
    var btn = card.querySelector('.ask-send');
    if (btn) btn.onclick = function () { submit(input && input.value); };
    if (input) input.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') { e.preventDefault(); submit(input.value); }
    });
  }

  window.addEventListener('sases_ask_user', function (e) { show(e.detail || {}); });
})();

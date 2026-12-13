// Shared chat message renderer for SASES chat and node editor.
(function (w) {
  function el(tag, cls, text) {
    var e = document.createElement(tag); if (cls) e.className = cls;
    if (text != null) e.textContent = String(text); return e;
  }
  function render(role, content, opts) {
    opts = opts || {};
    var row = el("div", "message-row " + (role || "assistant"));
    var av = el("div", "message-avatar", role === "user" ? "我" : "AI");
    var bubble = el("div", "message");
    var refs = Array.isArray(opts.references) ? opts.references : [];
    if (refs.length) {
      var q = el("div", "chat-quote");
      q.textContent = "引用 " + refs.length + " 项：" + refs.map(function (r) { return String(r.title || r.id || ""); }).join("、");
      bubble.appendChild(q);
    }
    bubble.appendChild(el("div", "message-text", content));
    (opts.attachments || []).forEach(function (a) {
      var box = el("div", "chat-imgs"); var im = document.createElement("img");
      im.src = a.dataUrl || a.url; im.alt = a.name || "附件"; box.appendChild(im); bubble.appendChild(box);
    });
    if (typeof opts.onQuote === "function") {
      var b = el("button", "msg-quote", "引用"); b.onclick = function (ev) { ev.stopPropagation(); opts.onQuote(); };
      bubble.appendChild(b);
    }
    row.appendChild(av); row.appendChild(bubble); return row;
  }
  w.SasesChatMessage = { render: render };
})(window);

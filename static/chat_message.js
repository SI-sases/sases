// Shared chat message renderer for SASES chat and node editor.
(function (w) {
  function el(tag, cls, text) {
    var e = document.createElement(tag); if (cls) e.className = cls;
    if (text != null) e.textContent = String(text); return e;
  }
  function renderReferences(refs, opts) {
    opts = opts || {}; refs = Array.isArray(refs) ? refs : [];
    var q = el("div", "chat-quote");
    q.textContent = opts.text || ("引用 " + refs.length + " 项：" + refs.map(function (r) { return String(r.title || r.id || ""); }).join("、"));
    if (typeof opts.onClick === "function") q.onclick = opts.onClick;
    if (opts.title) q.title = opts.title;
    return q;
  }
  function renderAttachments(atts) {
    var box = el("div", "chat-imgs");
    (atts || []).forEach(function (a) {
      var type = String(a.type || "").toLowerCase();
      var src = a.dataUrl || a.url || "";
      if (type.indexOf("image/") === 0) {
        var im = document.createElement("img"); im.src = src; im.alt = a.name || "附件"; box.appendChild(im);
      } else if (type.indexOf("audio/") === 0) {
        var au = document.createElement("audio"); au.controls = true; au.src = src; au.className = "chat-audio"; box.appendChild(au);
      } else if (type.indexOf("video/") === 0) {
        var vd = document.createElement("video"); vd.controls = true; vd.src = src; vd.className = "chat-video"; box.appendChild(vd);
      } else {
        var f = document.createElement("a"); f.className = "chat-file"; f.href = src || "#"; f.target = "_blank";
        f.textContent = (type === "application/pdf" ? "📄 预览 PDF：" : "📄 ") + String(a.name || "附件"); box.appendChild(f);
      }
    });
    return box;
  }
  function render(role, content, opts) {
    opts = opts || {};
    var row = el("div", "message-row " + (role || "assistant"));
    var av = el("div", "message-avatar", role === "user" ? "我" : "AI");
    var bubble = el("div", "message");
    var refs = Array.isArray(opts.references) ? opts.references : [];
    if (refs.length) bubble.appendChild(renderReferences(refs));
    bubble.appendChild(el("div", "message-text", content));
    if ((opts.attachments || []).length) bubble.appendChild(renderAttachments(opts.attachments));
    var _copy = el("button", "msg-quote", "复制"); _copy.onclick = function (ev) { ev.stopPropagation(); try { navigator.clipboard.writeText(String(content || "")); } catch (e) {} };
    bubble.appendChild(_copy);
    if (typeof opts.onQuote === "function") {
      var b = el("button", "msg-quote", "引用"); b.onclick = function (ev) { ev.stopPropagation(); opts.onQuote(); };
      bubble.appendChild(b);
    }
    row.appendChild(av); row.appendChild(bubble); return row;
  }
  w.SasesChatMessage = { render: render, renderReferences: renderReferences, renderAttachments: renderAttachments };
})(window);

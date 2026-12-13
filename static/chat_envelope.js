// Shared chat envelope for SASES chat and node editor.
(function (w) {
  function text(v, n) { return String(v == null ? "" : v).slice(0, n); }
  function list(v) { return Array.isArray(v) ? v : []; }
  function refs(v) {
    return list(v).filter(function (r) { return r && typeof r === "object"; }).slice(0, 20).map(function (r) {
      return { id: text(r.id, 200), type: text(r.type, 100), title: text(r.title, 300),
        config: r.config && typeof r.config === "object" ? r.config : {},
        result: text(r.result, 4000) };
    });
  }
  function atts(v) {
    return list(v).filter(function (a) { return a && typeof a === "object"; }).slice(0, 20).map(function (a) {
      return { file_id: text(a.file_id, 200), url: text(a.url, 1000), name: text(a.name, 300) };
    });
  }
  function normalize(p) {
    p = p || {};
    var role = p.role === "assistant" || p.role === "system" ? p.role : "user";
    return { role: role, content: text(p.content, 20000), attachments: atts(p.attachments),
      references: refs(p.references), agent_id: text(p.agent_id, 100) };
  }
  w.ChatEnvelope = { normalize: normalize };
})(window);

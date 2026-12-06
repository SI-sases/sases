// DSH-style chat event client. No DOM access.
async function jsonFetch(url, options, token) {
  const headers = Object.assign({}, (options && options.headers) || {});
  if (token) headers.Authorization = 'Bearer ' + token;
  const resp = await fetch(url, Object.assign({}, options, { headers }));
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) throw new Error(data.detail || ('HTTP ' + resp.status));
  return data;
}

export async function acceptPrompt(cid, payload, token) {
  return jsonFetch('/messages/' + cid + '/prompts', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  }, token);
}

export async function fetchEvents(cid, afterSeq, token) {
  return jsonFetch('/messages/' + cid + '/events?after_seq=' + (afterSeq || 0), {}, token);
}

export async function cancelTurn(cid, turnId, token, keepInbox = true) {
  return jsonFetch('/messages/' + cid + '/cancel', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ run_id: null, keep_inbox: keepInbox, turn_id: turnId })
  }, token);
}

// static/modules/edition.js
let _edition = null;

export async function getEdition() {
  if (_edition) return _edition;
  try {
    const r = await fetch('/api/edition', { headers: { Accept: 'application/json' } });
    if (r.ok) {
      const d = await r.json();
      _edition = d.edition || 'cloud';
    }
  } catch (e) {}
  if (!_edition) _edition = 'cloud';
  return _edition;
}

export async function isCommunity() {
  return (await getEdition()) === 'community';
}

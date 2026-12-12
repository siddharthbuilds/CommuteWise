// ── Backend API call ────────────────────────────────────────────────────────
// Backend URL: set window.COMMUTEWISE_API_URL in js/config.js to override.
const API_BASE = (window.COMMUTEWISE_API_URL || 'http://localhost:8000').replace(/\/+$/, '');

async function fetchRoutes(source, destination, date, time) {
  const res = await fetch(`${API_BASE}/api/routes`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ source, destination, date, time })
  });
  if (!res.ok) {
    let detail = '';
    try { detail = (await res.json()).detail; } catch { /* non-JSON error body */ }
    // FastAPI sends a string for our errors and a list of objects for validation errors.
    if (Array.isArray(detail)) detail = detail.map(d => d.msg).join('; ');
    throw new Error(typeof detail === 'string' && detail ? detail : `Server error: ${res.status}`);
  }
  return res.json();  // { routes: [...] }
}

async function checkBackendHealth() {
  try {
    const res = await fetch(`${API_BASE}/api/home`);
    return res.ok;
  } catch {
    return false;
  }
}

const API_BASE = import.meta.env.VITE_API_URL || '';

async function parseJson(r, fallbackMsg = 'Serveur API indisponible ou en démarrage.') {
  const txt = await r.text();
  if (!txt) return {};
  try {
    return JSON.parse(txt);
  } catch {
    throw new Error(fallbackMsg);
  }
}

export async function askAssistant(message, context) {
  const r = await fetch(`${API_BASE}/api/assistant`, {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({message, context}),
  });
  const data = await parseJson(r, 'The assistant is unavailable. Please try again.');
  if (!r.ok) throw new Error(data.message || 'The request could not be completed.');
  return data;
}

export async function fetchHealth() {
  const r = await fetch(`${API_BASE}/api/health`);
  const data = await parseJson(r);
  if (!r.ok) throw new Error(data.message || 'API non prête');
  return data;
}

export async function fetchPois(params = {}) {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v) qs.set(k, v);
  });
  const r = await fetch(`${API_BASE}/api/pois?${qs.toString()}`);
  const data = await parseJson(r, 'Impossible de charger les lieux.');
  if (!r.ok) throw new Error(data.message || 'Failed to load POIs');
  return data;
}

export async function fetchEvents() {
  const r = await fetch(`${API_BASE}/api/events`);
  if (!r.ok) throw new Error('Agenda indisponible.');
  return parseJson(r);
}

export async function fetchTrails() {
  const r = await fetch(`${API_BASE}/api/trails`);
  if (!r.ok) return { trails: [] };
  return parseJson(r);
}

export async function generateItinerary(payload) {
  const r = await fetch(`${API_BASE}/api/itinerary`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await parseJson(r);
  if (!r.ok) {
    const err = new Error(data.message || 'Erreur serveur (API indisponible ?)');
    err.code = data.code;
    err.suggestion = data.suggestion;
    throw err;
  }
  return data;
}

export async function submitFeedback(payload) {
  const r = await fetch(`${API_BASE}/api/feedback`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await parseJson(r);
  if (!r.ok) throw new Error(data.message || 'Feedback error');
  return data;
}

export async function fetchWikiImage(name) {
  try {
    const url = `https://en.wikipedia.org/w/api.php?action=query&titles=${encodeURIComponent(
      name
    )}&prop=pageimages&format=json&pithumbsize=400&origin=*`;
    const r = await fetch(url);
    const data = await r.json();
    const page = Object.values(data?.query?.pages || {})[0];
    return page?.thumbnail?.source || null;
  } catch {
    return null;
  }
}

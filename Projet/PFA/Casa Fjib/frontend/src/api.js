import { i18n } from './i18n';

const API_BASE = import.meta.env.VITE_API_URL || '';

async function request(url, options, networkMsg) {
  try {
    return await fetch(url, options);
  } catch {
    throw new Error(networkMsg);
  }
}

async function parseJson(r, fallbackMsg = i18n('en', 'err_network')) {
  let txt = '';
  try {
    txt = await r.text();
  } catch {
    throw new Error(fallbackMsg);
  }
  if (!txt) return {};
  try {
    return JSON.parse(txt);
  } catch {
    throw new Error(fallbackMsg);
  }
}

export async function askAssistant(message, context, language) {
  const lang = language || 'en';
  const body = { message, context };
  if (language) body.language = language;
  const r = await request(`${API_BASE}/api/assistant`, {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body),
  }, i18n(lang, 'err_assistant'));
  const data = await parseJson(r, i18n(lang, 'err_assistant'));
  if (!r.ok) throw new Error(data.message || i18n(lang, 'err_assistant'));
  return data;
}

export async function fetchHealth() {
  const r = await request(`${API_BASE}/api/health`, undefined, i18n('en', 'err_network'));
  const data = await parseJson(r);
  if (!r.ok) throw new Error(data.message || i18n('en', 'err_network'));
  return data;
}

export async function fetchPois(params = {}, language = 'fr') {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v) qs.set(k, v);
  });
  const r = await request(`${API_BASE}/api/pois?${qs.toString()}`, undefined, i18n(language, 'err_places'));
  const data = await parseJson(r, i18n(language, 'err_places'));
  if (!r.ok) throw new Error(data.message || i18n(language, 'err_places'));
  return data;
}

export async function fetchEvents(language = 'fr') {
  const r = await request(`${API_BASE}/api/events?lang=${encodeURIComponent(language)}`, undefined, i18n(language, 'err_events'));
  if (!r.ok) throw new Error(i18n(language, 'err_events'));
  return parseJson(r, i18n(language, 'err_events'));
}

export async function fetchTrails() {
  try {
    const r = await fetch(`${API_BASE}/api/trails`);
    if (!r.ok) return { trails: [] };
    return await parseJson(r);
  } catch {
    return { trails: [] };
  }
}

export async function generateItinerary(payload) {
  const lang = payload?.language || 'fr';
  const r = await request(`${API_BASE}/api/itinerary`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  }, i18n(lang, 'err_network'));
  const data = await parseJson(r, i18n(lang, 'err_network'));
  if (!r.ok) {
    const err = new Error(data.message || i18n(lang, 'err_itinerary'));
    err.code = data.code;
    err.suggestion = data.suggestion;
    throw err;
  }
  return data;
}

export async function generateDirectRoute(payload) {
  const lang = payload?.language || 'fr';
  const r = await request(`${API_BASE}/api/route`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  }, i18n(lang, 'err_network'));
  const data = await parseJson(r, i18n(lang, 'err_network'));
  if (!r.ok) {
    const err = new Error(data.message || i18n(lang, 'err_route'));
    err.code = data.code;
    throw err;
  }
  return data;
}

export async function submitFeedback(payload) {
  const lang = payload?.language || 'fr';
  const r = await request(`${API_BASE}/api/feedback`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  }, i18n(lang, 'err_feedback'));
  const data = await parseJson(r, i18n(lang, 'err_feedback'));
  if (!r.ok) throw new Error(data.message || i18n(lang, 'err_feedback'));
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

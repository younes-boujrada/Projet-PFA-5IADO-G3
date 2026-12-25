import Home from './Home';
import Assistant from './Assistant';
import { eventDate } from './eventDate';
import { locationSupportIssue, locationSuccessMessage, requestPosition } from './geolocation';
import { useEffect, useRef, useState } from 'react';
import QRCode from 'qrcode';
import MapView from './MapView';
import {
  fetchEvents,
  fetchHealth,
  fetchPois,
  fetchTrails,
  fetchWikiImage,
  generateItinerary,
  submitFeedback,
} from './api';

const ZONE_CENTROIDS = {
  Maarif: { lat: 33.5835, lon: -7.6338 },
  Gauthier: { lat: 33.5890, lon: -7.6260 },
  Racine: { lat: 33.5910, lon: -7.6420 },
  'Anfa/Corniche': { lat: 33.5980, lon: -7.6560 },
  'Ain Diab': { lat: 33.5850, lon: -7.6880 },
  'Old Medina': { lat: 33.6015, lon: -7.6185 },
  Habous: { lat: 33.5786, lon: -7.6067 },
  Californie: { lat: 33.5350, lon: -7.6250 },
  'Sidi Maarouf': { lat: 33.5250, lon: -7.6450 },
  'Ain Sebaa': { lat: 33.6050, lon: -7.5350 },
  'Hay Hassani': { lat: 33.5600, lon: -7.6800 },
  Bouskoura: { lat: 33.4550, lon: -7.6500 },
  'Casa Port/Centre': { lat: 33.5985, lon: -7.6120 },
};
const ZONES = Object.keys(ZONE_CENTROIDS);
// Fallback start point + radius used to reject a geolocation far outside Casablanca
// (an origin 50 km away would otherwise return an empty itinerary).
const CASA_CENTER = { lat: 33.5731, lon: -7.5898 };
const CASA_RADIUS_KM = 60;

function distanceKm(a, b) {
  const rad = (d) => (d * Math.PI) / 180;
  const dLat = rad(b.lat - a.lat);
  const dLon = rad(b.lon - a.lon);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(dLon / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.min(1, Math.sqrt(h)));
}

const SECTIONS = [
  { id: '', label: 'Tous' },
  { id: 'restaurants', label: 'Restaurants' },
  { id: 'events', label: 'Events' },
  { id: 'activities', label: 'Activities' },
  { id: 'things_to_do', label: 'Things to Do' },
  { id: 'museums', label: 'Museums' },
];

function WalkingDirections({ from, to }) {
  const route = [from, to].map(point => `${point.lat},${point.lon}`).join(';');
  const url = new URL('https://www.openstreetmap.org/directions');
  url.searchParams.set('engine', 'fossgis_osrm_foot');
  url.searchParams.set('route', route);
  return <a href={url.href} target="_blank" rel="noreferrer" aria-label={`Itinéraire à pied vers ${to.name}`}>Itinéraire à pied ↗</a>;
}

export default function App() {
  const isPlanner = () => location.hash === '#planner' || (!location.hash && new URLSearchParams(location.search).has('stops'));
  const [planner, setPlanner] = useState(isPlanner);
  const [showResults, setShowResults] = useState(location.hash === '#results');
  const [initialQuestion, setInitialQuestion] = useState(null);
  const discover = (question = '') => {
    setInitialQuestion({text:question});
    location.hash = 'results';
    setShowResults(true);
    window.scrollTo({top:0, behavior:'instant'});
  };
  const [discovery, setDiscovery] = useState({});
  useEffect(() => {
    const sync = () => {setPlanner(isPlanner()); setShowResults(location.hash === '#results');};
    window.addEventListener('hashchange', sync);
    return () => window.removeEventListener('hashchange', sync);
  }, []);
  const routeRequest = useRef(0);
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState(null);
  const [placesStatus, setPlacesStatus] = useState('loading');
  const clearRoute = () => {
    routeRequest.current++;
    setItinerary(null);
    setError(null);
    setLoading(false);
    setQrDataUrl(null);
    setExcludeIds([]);
    setRefinementText('');
  };
  const clearSelection = () => {
    clearRoute();
    setLockedIds([]);
    setSelected(null);
  };
  const choosePlace = place => {
    clearRoute();
    setSelected(place);
    setLockedIds([place.id]);
    setFreeText(place.name);
  };
  const openPlanner = (filter = {}) => {
    if (filter.place) choosePlace(filter.place);
    else clearSelection();
    setPlanNotice(null);
    setSearch('');
    setDiscovery(filter);
    setActiveSection(filter.section || '');
    setMealTime(filter.meal || '');
    setZoneFilter(filter.zone || '');
    if (ZONE_CENTROIDS[filter.zone]) {
      setOrigin(ZONE_CENTROIDS[filter.zone]);
      setOriginAccuracy(null);
    }
    location.hash = 'planner';
    setPlanner(true);
    window.scrollTo({top:0,behavior:'instant'});
  };
  const [health, setHealth] = useState(null);
  const [activeSection, setActiveSection] = useState('');
  const [mealTime, setMealTime] = useState('');
  const [zoneFilter, setZoneFilter] = useState('');
  const [pois, setPois] = useState([]);
  const [eventsData, setEventsData] = useState(null);

  const [origin, setOrigin] = useState({ lat: 33.5883, lon: -7.6114 });
  // Accuracy (metres) of the last geolocation fix; null when the origin was picked manually.
  const [originAccuracy, setOriginAccuracy] = useState(null);
  // geolocation: idle -> locating -> granted | denied | unavailable | outside | insecure | unsupported
  const [geoStatus, setGeoStatus] = useState('idle');
  const [planNotice, setPlanNotice] = useState(null);
  const [durationMin, setDurationMin] = useState(180);
  const [budgetMad, setBudgetMad] = useState(150);
  // Only send duration/budget when the user actually chose a value, so free-text
  // intent ("3h", "200 DH") can fill them on the server otherwise.
  const [durationTouched, setDurationTouched] = useState(false);
  const [budgetTouched, setBudgetTouched] = useState(false);
  const [transport, setTransport] = useState('foot');
  const [language, setLanguage] = useState('fr');
  const [travellerMode, setTravellerMode] = useState('default');
  const [halalMode, setHalalMode] = useState(false);
  const [freeText, setFreeText] = useState('');
  const [lockedIds, setLockedIds] = useState(() => {
    const raw = new URLSearchParams(window.location.search).get('stops');
    return raw ? raw.split(',').map((s) => s.trim()).filter(Boolean).slice(0, 12) : [];
  });
  const [excludeIds, setExcludeIds] = useState([]);
  const [days, setDays] = useState(1);
  const [refinementText, setRefinementText] = useState('');

  const [itinerary, setItinerary] = useState(() => {
    try {
      const saved = localStorage.getItem('casafjib_last_itinerary');
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [photos, setPhotos] = useState({});
  const [feedbackSent, setFeedbackSent] = useState({});
  const [trails, setTrails] = useState([]);
  const [qrDataUrl, setQrDataUrl] = useState(null);
  const [speakingId, setSpeakingId] = useState(null);

  // Poll health until backend finishes preloading embeddings, then load trails
  useEffect(() => {
    let active = true;
    let timer;
    const check = () => {
      fetchHealth()
        .then((h) => {
          if (!active) return;
          setHealth(h);
          if (h?.status === 'ok') {
            fetchTrails().then((d) => active && setTrails(d?.trails || [])).catch(() => {});
          } else {
            timer = setTimeout(check, 3000);
          }
        })
        .catch(() => {
          if (!active) return;
          setHealth({ status: 'offline' });
          timer = setTimeout(check, 3000);
        });
    };
    check();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, []);

  useEffect(() => {
    if (health?.status !== 'ok') return;
    let active = true;
    fetchEvents().then(d => { if (active) setEventsData(d); })
      .catch(() => { if (active) setEventsData({error:true, note:'Agenda indisponible.'}); });
    return () => { active = false; };
  }, [health?.status]);

  useEffect(() => {
    if (!planner || health?.status !== 'ok') return;
    let active = true;
    setPois([]);
    setPlacesStatus('loading');
    const params = {section: activeSection, zone: zoneFilter, meal_time: mealTime, q: search.trim() || discovery.place?.name, limit:400};
    const categories = discovery.categories || [discovery.category];
    const timer = setTimeout(() => Promise.all(categories.map(category => fetchPois({...params,category})))
      .then(groups => { if (active) { setPois(groups.flat()); setPlacesStatus("ready"); } })
      .catch(() => { if (active) setPlacesStatus("error"); }), search.trim() ? 180 : 0);
    return () => { active = false; clearTimeout(timer); };
  }, [search, planner, health?.status, activeSection, zoneFilter, mealTime, discovery]);

  // Preload lazy Wikimedia thumbnails for itinerary stops
  useEffect(() => {
    if (!itinerary?.stops) return;
    itinerary.stops.forEach(async (s) => {
      if (photos[s.poi_id] !== undefined) return;
      const url = await fetchWikiImage(s.name);
      setPhotos((prev) => ({ ...prev, [s.poi_id]: url }));
    });
  }, [itinerary]);

  const handleVoice = () => {
    const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Rec) {
      alert('Reconnaissance vocale non supportée sur ce navigateur (utilisez Chrome).');
      return;
    }
    const rec = new Rec();
    rec.lang = language === 'ar' || language === 'darija' ? 'ar-MA' : language === 'en' ? 'en-US' : 'fr-FR';
    rec.onresult = (e) => setFreeText(e.results[0][0].transcript);
    rec.start();
  };

  // Ask the browser for the user's current position (precise, then coarse fallback).
  // Always resolves (never rejects) with { point, status, accuracy }: point is a
  // Casablanca coordinate, or null when denied/unavailable/outside/insecure/unsupported.
  const requestLocation = async () => {
    const supportIssue = locationSupportIssue({
      isSecureContext: typeof window === 'undefined' ? true : window.isSecureContext !== false,
      hasGeolocation: typeof navigator !== 'undefined' && Boolean(navigator.geolocation),
    });
    if (supportIssue) {
      setGeoStatus(supportIssue);
      return { point: null, status: supportIssue, accuracy: null };
    }
    setGeoStatus('locating');
    const result = await requestPosition(navigator.geolocation);
    if (result.status === 'granted' && result.point) {
      if (distanceKm(result.point, CASA_CENTER) > CASA_RADIUS_KM) {
        setGeoStatus('outside');
        return { ...result, point: null, status: 'outside' };
      }
      setOrigin(result.point);
      setOriginAccuracy(result.accuracy);
      setGeoStatus('granted');
      return result;
    }
    setGeoStatus(result.status);
    return result;
  };

  const GEO_MESSAGES = {
    insecure: 'Localisation indisponible sur cette adresse : les navigateurs ne l’autorisent qu’en HTTPS ou sur http://localhost. Ouvrez l’application sur cet ordinateur via http://localhost, ou choisissez un quartier / cliquez sur la carte pour placer votre point de départ.',
    unsupported: 'Ce navigateur ne propose pas la géolocalisation. Utilisez Chrome, Edge, Firefox ou Safari récent, ou choisissez un quartier / cliquez sur la carte pour placer votre point de départ.',
    denied: 'Localisation refusée par le navigateur. Autorisez la position pour ce site (icône dans la barre d’adresse), ou choisissez un quartier / cliquez sur la carte pour placer votre point de départ.',
    unavailable: 'Position indisponible : les services de localisation de l’appareil sont peut-être désactivés (sur Windows : Paramètres > Confidentialité et sécurité > Localisation). Choisissez un quartier ou cliquez sur la carte pour placer votre point de départ.',
    outside: 'Vous semblez être hors de Casablanca : itinéraire calculé depuis le centre-ville.',
  };

  const useMyLocation = async () => {
    const result = await requestLocation();
    if (result.point) {
      clearRoute();
      setPlanNotice(null);
    }
    return result;
  };

  const runItinerary = async (overrides = {}) => {
    const request = ++routeRequest.current;
    setLoading(true);
    setError(null);
    setQrDataUrl(null);
    // Explicit overrides let the planner run immediately after setting state (e.g. from
    // the assistant) without waiting for React to re-render with the new values.
    const start = overrides.origin ?? origin;
    const text = overrides.freeText ?? freeText;
    const section = overrides.section ?? activeSection;
    const meal = overrides.meal ?? mealTime;
    const zone = overrides.fresh ? null : overrides.zone !== undefined ? overrides.zone || null : zoneFilter || null;
    const duration = overrides.durationMin ?? (durationTouched ? Number(durationMin) : undefined);
    const budget = overrides.budgetMad ?? (budgetTouched ? Number(budgetMad) : undefined);
    try {
      const payload = {
        lat: start.lat,
        lon: start.lon,
        transport: overrides.transport ?? transport,
        language,
        free_text: text,
        sections: overrides.fresh ? [] : section && section !== 'events' ? [section] : [],
        meal_time: !overrides.fresh && section === 'restaurants' && meal ? meal : null,
        halal_mode: halalMode,
        traveller_mode: travellerMode,
        zone,
        locked_poi_ids: overrides.locked ?? lockedIds,
        exclude_poi_ids: overrides.exclude ?? excludeIds,
        days: Number(overrides.days ?? days),
        refinement_text: overrides.refine ?? refinementText,
      };
      if (duration !== undefined && duration !== null && !Number.isNaN(duration)) payload.duration_min = Number(duration);
      if (budget !== undefined && budget !== null && !Number.isNaN(budget)) payload.budget_mad = Number(budget);
      const data = await generateItinerary(payload);
      if (request !== routeRequest.current) return;
      setItinerary(data);
      try {
        localStorage.setItem('casafjib_last_itinerary', JSON.stringify(data));
      } catch {}
    } catch (err) {
      if (request === routeRequest.current) setError(err);
    } finally {
      if (request === routeRequest.current) setLoading(false);
    }
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    runItinerary();
  };

  const handleSwapStop = (poiId) => {
    const nextExclude = [...new Set([...excludeIds, poiId])];
    // shortcut: only Day-1 stops are locked on server (day_locked applies to day 1)
    const nextLocked = (itinerary?.stops || [])
      .filter((s) => s.day === 1 && s.poi_id !== poiId)
      .map((s) => s.poi_id);
    setExcludeIds(nextExclude);
    setLockedIds(nextLocked);
    runItinerary({ locked: nextLocked, exclude: nextExclude });
  };

  const handleAudio = (stop) => {
    if (!window.speechSynthesis || !stop.audio_story) return;
    window.speechSynthesis.cancel();
    if (speakingId === stop.poi_id) {
      setSpeakingId(null);
      return;
    }
    const utter = new SpeechSynthesisUtterance(`${stop.name}. ${stop.audio_story}`);
    utter.lang = 'fr-FR';
    utter.onend = () => setSpeakingId(null);
    setSpeakingId(stop.poi_id);
    window.speechSynthesis.speak(utter);
  };

  const toggleLock = (pid) => {
    setLockedIds((prev) => (prev.includes(pid) ? prev.filter((x) => x !== pid) : [...prev, pid]));
  };

  const handleExportGPX = () => {
    if (!itinerary?.stops?.length) return;
    const trkpts = itinerary.stops
      .map((s) => `<trkpt lat="${s.lat}" lon="${s.lon}"><name>${s.name.replace(/&/g, '&amp;')}</name></trkpt>`)
      .join('\n      ');
    const gpx = `<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="Casa Fjib">\n  <trk><name>Casa Fjib Circuit</name><trkseg>\n      ${trkpts}\n  </trkseg></trk>\n</gpx>`;
    const blob = new Blob([gpx], { type: 'application/gpx+xml' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `casafjib_${itinerary.itinerary_id}.gpx`;
    a.click();
  };

  const handleShare = async () => {
    if (!itinerary?.stops?.length) return;
    const url = `${window.location.origin}/?stops=${itinerary.stops.map((s) => s.poi_id).join(',')}`;
    navigator.clipboard?.writeText(url);
    try {
      const qr = await QRCode.toDataURL(url, { width: 160, margin: 1 });
      setQrDataUrl((prev) => (prev ? null : qr));
    } catch {
      alert(`Lien copié : ${url}`);
    }
  };

  const handleReport = async (poiId) => {
    const correction = window.prompt('Signaler une correction (ex: fermé le lundi, tarif 50 DH) :');
    if (!correction || correction.trim().length < 2) return;
    try {
      await submitFeedback({ poi_id: poiId, field: 'opening_hours', correction });
      setFeedbackSent((prev) => ({ ...prev, [poiId]: true }));
    } catch {
      alert('Quota quotidien de signalements atteint ou erreur.');
    }
  };

  const applyTrail = t => {
    openPlanner({zone:t.zone});
    setDurationMin(t.duration_min);
    setDurationTouched(true);
    setTransport(t.transport);
    setFreeText(t.story_fr);
    setLockedIds(t.poi_ids);
  };
  // "Create an itinerary" from the assistant: ask for the current location, then build
  // the itinerary immediately instead of dropping the user on an empty planner page.
  const planFromQuestion = async (question, criteria = {}) => {
    const q = (question || '').trim() || freeText.trim();
    const zone = criteria.area || ZONES.find(z => q.toLowerCase().includes(z.toLowerCase()));
    const chosenZone = ZONES.includes(zone) ? zone : '';
    openPlanner({ zone: chosenZone });
    setShowResults(false);
    setPlanNotice(null);
    setFreeText(q);

    const hours = q.match(/(\d+(?:[.,]\d+)?)\s*(?:hours?|heures?|h\b)/i);
    let nextDuration = durationTouched ? Number(durationMin) : undefined;
    if (/half.day|demi.journée|نصف يوم/i.test(q)) nextDuration = 240;
    else if (hours) nextDuration = Math.min(480, Math.max(30, Number(hours[1].replace(',', '.')) * 60));
    if (nextDuration !== undefined) {
      setDurationMin(nextDuration);
      setDurationTouched(true);
    }

    const budget = criteria.budget ?? q.match(/(\d+)\s*(?:mad|dh|درهم)/i)?.[1];
    let nextBudget = budgetTouched ? Number(budgetMad) : undefined;
    if (budget != null) {
      nextBudget = Number(budget);
      setBudgetMad(nextBudget);
      setBudgetTouched(true);
    }

    let nextTransport = transport;
    if (/tram/i.test(q)) nextTransport = 'tram';
    else if (/taxi/i.test(q)) nextTransport = 'taxi';
    else if (/walk|pied|foot/i.test(q)) nextTransport = 'foot';
    setTransport(nextTransport);

    // Browser permission prompt happens here (user gesture), then the itinerary is built.
    const { point: located, status, accuracy } = await requestLocation();
    if (!located) {
      const fallback = chosenZone ? ZONE_CENTROIDS[chosenZone] : CASA_CENTER;
      setOrigin(fallback);
      setOriginAccuracy(null);
      setPlanNotice(GEO_MESSAGES[status] || 'Localisation indisponible : itinéraire calculé depuis le centre de Casablanca.');
    } else {
      setPlanNotice(locationSuccessMessage(accuracy));
    }

    await runItinerary({
      origin: located || (chosenZone ? ZONE_CENTROIDS[chosenZone] : CASA_CENTER),
      freeText: q,
      zone: chosenZone,
      section: '',
      meal: '',
      transport: nextTransport,
      durationMin: nextDuration,
      budgetMad: nextBudget,
      locked: [],
      exclude: [],
      refine: '',
      days: 1,
    });
  };
  const assistant = <Assistant active={showResults} seed={initialQuestion} onOpen={discover} onPlan={planFromQuestion}/>;
  if (showResults) return <>{assistant}</>;
  if (!planner) return <>{assistant}<Home {...{openPlanner, freeText, setFreeText, language, setLanguage, trails, health, setBudgetMad}}
    events={eventsData} selectTrail={applyTrail} generate={() => discover(freeText)} /></>;

  return (
    <>{assistant}<div className="app-shell">
      <header className="topbar">
        <div>
          <a href="#home" style={{color:"inherit"}}>← Casa Fjib</a> <span className="subtitle">Casablanca Smart Navigator</span>
        </div>
        <div className="badges">
          <span className={`pill ${health?.status === 'ok' ? 'ok' : 'warn'}`}>
            {health?.status === 'ok' ? `${health.pois_loaded} POI vérifiés` : 'Connexion API...'}
          </span>
        </div>
      </header>

      <nav className="section-tabs">
        {SECTIONS.map((s) => (
          <button
            key={s.id}
            className={activeSection === s.id ? 'tab active' : 'tab'}
            onClick={() => {
              clearSelection();
              setSearch('');
              setDiscovery({});
              setActiveSection(s.id);
              if (s.id !== 'restaurants') setMealTime('');
            }}
          >
            {s.label}
          </button>
        ))}

        {activeSection === 'restaurants' && (
          <div className="subtabs">
            <button className={mealTime === 'breakfast_brunch' ? 'chip active' : 'chip'} onClick={() => {clearSelection(); setMealTime(mealTime === 'breakfast_brunch' ? '' : 'breakfast_brunch'); }}>
              Breakfast &amp; Brunch
            </button>
            <button className={mealTime === 'lunch_dinner' ? 'chip active' : 'chip'} onClick={() => {clearSelection(); setMealTime(mealTime === 'lunch_dinner' ? '' : 'lunch_dinner'); }}>
              Lunch &amp; Dinner
            </button>
          </div>
        )}

        <select
          className="zone-select"
          value={zoneFilter}
          onChange={(e) => {
            const z = e.target.value;
            clearSelection();
            setDiscovery({...discovery, place: undefined});
            setZoneFilter(z);
            setPlanNotice(null);
            if (ZONE_CENTROIDS[z]) {
              setOrigin(ZONE_CENTROIDS[z]);
              setOriginAccuracy(null);
            }
          }}
        >
          <option value="">Tous les quartiers (13 zones)</option>
          {ZONES.map((z) => (
            <option key={z} value={z}>{z}</option>
          ))}
        </select>
      </nav>

      <main className="split-layout">
        <aside className="sidebar">
          {activeSection !== 'events' && <section className="place-search">
            <label htmlFor="find-place">Rechercher un lieu</label>
            <input id="find-place" type="search" placeholder="Nom du lieu ou quartier" value={search}
              onChange={e => {clearSelection(); setDiscovery({...discovery, place:undefined}); setSearch(e.target.value);}} />
            {selected ? <div className="destination">
              <small>Destination sélectionnée</small><strong>{selected.name}</strong>
              <span>{selected.zone} · {selected.category}</span>
              <WalkingDirections from={origin} to={selected} />
            </div> : <div aria-live="polite">
              {health?.status === 'offline' || placesStatus === 'error' ? 'Les lieux sont temporairement indisponibles.' :
                placesStatus === 'loading' ? 'Chargement des lieux…' :
                pois.length ? <ul>{pois.slice(0, 15).map(p => <li key={p.id}><button onClick={() => choosePlace(p)}>{p.name}<small>{p.zone} · {p.category}</small></button></li>)}</ul> : 'Aucun lieu pour cette recherche.'}
            </div>}
          </section>}
          {activeSection === 'events' && (
            <div className="notice-card">
              <strong>Agenda Casablanca :</strong> {eventsData?.note || 'Chargement...'}
              {eventsData?.events?.length > 0 && (
                <ul className="events-list">
                  {eventsData.events.map((ev, i) => (
                    <li key={i}>
                      <a href={ev.url} target="_blank" rel="noreferrer">{ev.title}</a>
                      <span className="meta-tag"> · {ev.source} ({eventDate(ev, 'fr')})</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          <form onSubmit={handleSubmit} className="planner-form">
            {trails.length > 0 && (
              <label>
                Parcours thématique rapide
                <select
                  defaultValue=""
                  onChange={(e) => {
                    const t = trails.find((x) => x.id === e.target.value);
                    if (!t) {
                      setLockedIds([]);
                      return;
                    }
                    applyTrail(t);
                  }}
                >
                  <option value="">-- Choisir un circuit guidé --</option>
                  {trails.map((t) => (
                    <option key={t.id} value={t.id}>{t.title}</option>
                  ))}
                </select>
              </label>
            )}
            <div className="row-3">
              <label>
                Durée ({durationMin} min)
                <input type="range" min="30" max="480" step="15" value={durationMin} onChange={(e) => { setDurationMin(e.target.value); setDurationTouched(true); }} />
              </label>
              <label>
                Budget (MAD)
                <input type="number" min="0" max="5000" value={budgetMad} onChange={(e) => { setBudgetMad(e.target.value); setBudgetTouched(true); }} />
              </label>
              <label>
                Jours
                <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
                  <option value={1}>1 jour</option>
                  <option value={2}>2 jours</option>
                  <option value={3}>3 jours</option>
                </select>
              </label>
            </div>

            <div className="row-3">
              <label>
                Transport
                <select value={transport} onChange={(e) => setTransport(e.target.value)}>
                  <option value="foot">À pied</option>
                  <option value="tram">Tramway</option>
                  <option value="taxi">Petit Taxi</option>
                </select>
              </label>
              <label>
                Langue
                <select value={language} onChange={(e) => setLanguage(e.target.value)}>
                  <option value="fr">FR</option>
                  <option value="ar">AR</option>
                  <option value="darija">Darija</option>
                  <option value="en">EN</option>
                </select>
              </label>
              <label>
                Mode
                <select value={travellerMode} onChange={(e) => setTravellerMode(e.target.value)}>
                  <option value="default">Standard</option>
                  <option value="family">Famille</option>
                  <option value="student">Étudiant (≤100)</option>
                  <option value="accessibility">Accessibilité</option>
                  <option value="solo_night">Solo soir</option>
                </select>
              </label>
            </div>

            <label className="inline-check">
              <input type="checkbox" checked={halalMode} onChange={(e) => setHalalMode(e.target.checked)} />
              Mode Halal / Sans alcool
            </label>

            <button
              type="button"
              className="locate-btn"
              disabled={geoStatus === 'locating'}
              onClick={async () => {
                setPlanNotice(null);
                const { point, status, accuracy } = await useMyLocation();
                if (!point) setPlanNotice(GEO_MESSAGES[status] || 'Localisation indisponible.');
                else setPlanNotice(locationSuccessMessage(accuracy));
              }}
            >
              {geoStatus === 'locating' ? '📍 Localisation…' : '📍 Utiliser ma position actuelle'}
            </button>
            {/* Feedback sits right under the locate button so a click never looks inert. */}
            {geoStatus === 'locating' && (
              <div className="notice-card plan-progress" role="status" aria-live="polite">
                📍 Localisation en cours… autorisez l’accès à votre position dans le navigateur (et Windows/macOS si demandé).
              </div>
            )}
            {planNotice && <div className="notice-card" role="status" aria-live="polite">{planNotice}</div>}
            {loading && !itinerary && (
              <div className="notice-card plan-progress" role="status" aria-live="polite">
                🧭 Création de votre itinéraire…
              </div>
            )}

            <label>
              Vos envies (FR / AR / EN / Darija)
              <div className="input-voice">
                <textarea dir="auto" rows="2" maxLength={400} value={freeText} onChange={(e) => setFreeText(e.target.value)} />
                <button type="button" className="voice-btn" onClick={handleVoice} title="Saisie vocale">🎙️</button>
              </div>
            </label>

            <button type="submit" className="submit-btn" disabled={loading}>
              {loading ? 'Calcul en cours...' : 'Générer mon itinéraire IA'}
            </button>
          </form>

          {error && (
            <div className="error-box">
              <strong>{error.code || 'ERREUR'} :</strong> {error.message}
              {error.suggestion && <div>{error.suggestion}</div>}
            </div>
          )}

          {itinerary && (
            <section className="results">
              <div className="feasibility-bar">
                <span>
                  {itinerary.constraint_satisfied ? '✅ Faisable' : '⚠️ Ajusté'} ·{' '}
                  {itinerary.total_visit_min + itinerary.total_walk_min} min · {itinerary.total_cost_mad} MAD
                </span>

              </div>

              <div className="actions-bar">
                <button type="button" onClick={handleShare}>QR / Partager</button>
                <button type="button" onClick={handleExportGPX}>Export GPX</button>
              </div>

              {qrDataUrl && (
                <div className="qr-box">
                  <img src={qrDataUrl} alt="QR Code itinéraire" />
                  <span className="meta-tag">Lien copié · Scannez pour ouvrir sur mobile</span>
                </div>
              )}

              <div className="refine-bar">
                <input
                  type="text"
                  placeholder="Affiner (ex: vue mer, garde le reste)..."
                  value={refinementText}
                  onChange={(e) => setRefinementText(e.target.value)}
                />
                <button type="button" disabled={loading} onClick={() => runItinerary()}>Ajuster</button>
              </div>

              {itinerary.warnings?.length > 0 && (
                <ul className="warnings">
                  {itinerary.warnings.map((w, idx) => <li key={idx}>{w}</li>)}
                </ul>
              )}

              {itinerary.stops.map((s, idx) => (
                <div key={s.poi_id} className="stop-card">
                  <div className="stop-header">
                    <span className="stop-num">{idx + 1}</span>
                    <div>
                      <strong>{s.name}</strong> {s.name_ar && <span className="ar-name">({s.name_ar})</span>}
                      <div className="stop-meta">
                        {days > 1 && <strong>Jour {s.day} · </strong>}
                        {s.category} · {s.zone} · {s.visit_min} min · {s.source_confidence}
                      </div>
                    </div>
                  </div>

                  {photos[s.poi_id] && <img src={photos[s.poi_id]} alt={s.name} className="stop-thumb" />}

                  <p className="why">{s.why_this_stop}</p>
                  {s.audio_story && <div className="local-tip">🏛️ {s.audio_story}</div>}

                  <div className="stop-badges">
                    <span className="badge">{s.price_min_mad_est}-{s.price_max_mad_est} MAD {s.price_is_estimated ? '(est.)' : ''}</span>
                    <span className={s.hours_verified ? 'badge ok' : 'badge warn'}>
                      {s.hours_verified ? `🕒 ${s.opening_hours}` : s.opening_hours ? `ℹ️ ${s.opening_hours}` : 'Horaires à vérifier'}
                    </span>
                    {s.planned_time_slot && <span className="badge ok">⏰ {s.planned_time_slot}</span>}
                    {s.weather_warning && <span className="badge warn">🌤️ {s.weather_warning}</span>}
                    {idx > 0 && (
                      <span className="badge">
                        🚶 {s.walk_from_prev_min} min ({s.walk_from_prev_m} m · {s.leg_transport} {s.leg_cost_mad} DH)
                      </span>
                    )}
                  </div>

                  {s.local_tip && <div className="local-tip">💡 {s.local_tip}</div>}

                  <div className="stop-actions">
                    <WalkingDirections from={idx && itinerary.stops[idx - 1].day === s.day ? itinerary.stops[idx - 1] : origin} to={s} />
                    <button type="button" onClick={() => toggleLock(s.poi_id)}>
                      {lockedIds.includes(s.poi_id) ? '🔒 Verrouillé' : '🔓 Verrouiller'}
                    </button>
                    <button type="button" onClick={() => handleSwapStop(s.poi_id)}>🔄 Remplacer</button>
                    {s.audio_story && (
                      <button type="button" onClick={() => handleAudio(s)}>
                        {speakingId === s.poi_id ? '⏹ Stop' : '🔊 Audio'}
                      </button>
                    )}
                    <button type="button" disabled={feedbackSent[s.poi_id]} onClick={() => handleReport(s.poi_id)}>
                      {feedbackSent[s.poi_id] ? '✓ Signalé' : 'Signaler erreur'}
                    </button>
                  </div>
                </div>
              ))}
            </section>
          )}
        </aside>

        <section className="map-pane">
          <MapView origin={origin} originAccuracy={originAccuracy} onOriginPick={point => {clearRoute(); setOrigin(point); setOriginAccuracy(null); setPlanNotice(null);}} selected={selected} onPlacePick={choosePlace} pois={pois} itinerary={itinerary} />
        </section>
      </main>
    </div></>
  );
}


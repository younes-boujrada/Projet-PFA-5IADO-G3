import Home from './Home';
import Assistant from './Assistant';
import { i18n } from './i18n';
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
  generateDirectRoute,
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
  { id: '', key: 'section_all' },
  { id: 'restaurants', key: 'section_restaurants' },
  { id: 'events', key: 'section_events' },
  { id: 'activities', key: 'section_activities' },
  { id: 'things_to_do', key: 'section_things' },
  { id: 'museums', key: 'section_museums' },
];
const DATE_LOCALES = { fr: 'fr-FR', en: 'en-GB', ar: 'ar-MA', darija: 'ar-MA' };

function WalkingDirections({ from, to, onDirections, language }) {
  const route = [from, to].map(point => `${point.lat},${point.lon}`).join(';');
  const url = new URL('https://www.openstreetmap.org/directions');
  url.searchParams.set('engine', 'fossgis_osrm_foot');
  url.searchParams.set('route', route);
  const label = i18n(language, 'walk_route_btn', '🚶 Walking route');
  const aria = i18n(language, 'osm_external_aria', 'Open the walking route to {name} on OpenStreetMap').replace('{name}', to.name);
  return (
    <span className="directions-group">
      {onDirections && (
        <button type="button" className="directions-btn" onClick={() => onDirections(from, to)}>
          {label}
        </button>
      )}
      <a className="directions-ext" href={url.href} target="_blank" rel="noreferrer" aria-label={aria}>
        OSM ↗
      </a>
    </span>
  );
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
    if (ZONE_CENTROIDS[filter.zone] && originSource === 'default') {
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
  // 'default' | 'located' | 'picked' — keeps user's located/picked position across Ask Casa Fjib
  const [originSource, setOriginSource] = useState('default');
  // Accuracy (metres) of the last geolocation fix; null when the origin was picked manually.
  const [originAccuracy, setOriginAccuracy] = useState(null);
  // geolocation: idle -> locating -> granted | denied | unavailable | outside | insecure | unsupported
  const [geoStatus, setGeoStatus] = useState('idle');
  const [planNotice, setPlanNotice] = useState(null);
  const [recording, setRecording] = useState(false);
  const [voiceError, setVoiceError] = useState(null);
  const recognitionRef = useRef(null);
  const voiceBaseRef = useRef('');
  const [durationMin, setDurationMin] = useState(180);
  const [budgetMad, setBudgetMad] = useState(150);
  // Only send duration/budget when the user actually chose a value, so free-text
  // intent ("3h", "200 DH") can fill them on the server otherwise.
  const [durationTouched, setDurationTouched] = useState(false);
  const [budgetTouched, setBudgetTouched] = useState(false);
  const [transport, setTransport] = useState('foot');
  const [language, setLanguage] = useState('fr');
  const t = (key, fallback = '') => i18n(language, key, fallback);
  const categoryLabel = (value) => {
    if (!value) return t('cat_other');
    return i18n(language, `cat_${value}`, String(value).replaceAll('_', ' '));
  };
  // HTML lang/dir for the whole app
  useEffect(() => {
    const html = document.documentElement;
    const langMap = { fr: 'fr', en: 'en', ar: 'ar-MA', darija: 'ar-MA' };
    const dirMap = { fr: 'ltr', en: 'ltr', ar: 'rtl', darija: 'rtl' };
    html.setAttribute('lang', langMap[language] || 'fr');
    html.setAttribute('dir', dirMap[language] || 'ltr');
  }, [language]);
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
    fetchEvents(language).then(d => { if (active) setEventsData(d); })
      .catch(() => { if (active) setEventsData({ error: true, note: i18n(language, 'events_unavailable') }); });
    return () => { active = false; };
  }, [health?.status, language]);

  useEffect(() => {
    if (!planner || health?.status !== 'ok') return;
    let active = true;
    setPois([]);
    setPlacesStatus('loading');
    const params = {section: activeSection, zone: zoneFilter, meal_time: mealTime, q: search.trim() || discovery.place?.name, limit:400};
    const categories = discovery.categories || [discovery.category];
    const timer = setTimeout(() => Promise.all(categories.map(category => fetchPois({...params,category, language}, language)))
      .then(groups => { if (active) { setPois(groups.flat()); setPlacesStatus("ready"); } })
      .catch(() => { if (active) setPlacesStatus("error"); }), search.trim() ? 180 : 0);
    return () => { active = false; clearTimeout(timer); };
  }, [search, planner, health?.status, activeSection, zoneFilter, mealTime, discovery, language]);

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
    if (recording && recognitionRef.current) {
      recognitionRef.current.stop();
      setRecording(false);
      return;
    }
    setVoiceError(null);
    const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Rec) {
      setVoiceError(t('voice_unsupported', 'Speech recognition is not supported in this browser (use Chrome or Edge).'));
      return;
    }
    const rec = new Rec();
    rec.lang = language === 'ar' || language === 'darija' ? 'ar-MA' : language === 'en' ? 'en-US' : 'fr-FR';
    rec.continuous = true;
    rec.interimResults = true;
    voiceBaseRef.current = freeText.trim();
    rec.onresult = (e) => {
      const spoken = Array.from(e.results)
        .map((r) => r[0]?.transcript || '')
        .join(' ')
        .trim();
      const base = voiceBaseRef.current;
      setFreeText(base && spoken ? `${base} ${spoken}` : spoken || base);
    };
    rec.onerror = (e) => {
      const msg = e?.error === 'not-allowed'
        ? t('voice_denied', 'Microphone access denied.')
        : e?.error === 'no-speech'
        ? t('voice_no_speech', 'No speech detected.')
        : t('voice_error', 'Voice input error.');
      setVoiceError(msg);
      setRecording(false);
      recognitionRef.current = null;
    };
    rec.onend = () => {
      setRecording(false);
      recognitionRef.current = null;
    };
    recognitionRef.current = rec;
    setRecording(true);
    try {
      rec.start();
    } catch {
      setRecording(false);
      recognitionRef.current = null;
      setVoiceError(t('voice_start_failed', 'Could not start the microphone.'));
    }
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
      setOriginSource('located');
      setOriginAccuracy(result.accuracy);
      setGeoStatus('granted');
      return result;
    }
    setGeoStatus(result.status);
    return result;
  };

  const GEO_MESSAGES = {
    insecure: t('geo_insecure'),
    unsupported: t('geo_unsupported'),
    denied: t('geo_denied'),
    unavailable: t('geo_unavailable'),
    outside: t('geo_outside'),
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

  const buildDirectRoute = async (fromPoint, dest, nextTransport = 'foot') => {
    if (!dest || !Number.isFinite(dest.lat) || !Number.isFinite(dest.lon)) return;
    const start = fromPoint || origin;
    const request = ++routeRequest.current;
    setLoading(true);
    setError(null);
    setQrDataUrl(null);
    try {
      const data = await generateDirectRoute({
        start_lat: start.lat,
        start_lon: start.lon,
        dest_lat: dest.lat,
        dest_lon: dest.lon,
        dest_id: dest.id || dest.poi_id || null,
        dest_name: dest.name || 'Destination',
        dest_zone: dest.zone || dest.location || 'Casablanca',
        dest_category: dest.category || 'attraction',
        transport: nextTransport,
        language,
      });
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
      alert(t('share_copied_alert', 'Link copied: {url}').replace('{url}', url));
    }
  };

  const handleReport = async (poiId) => {
    const correction = window.prompt(t('report_prompt'));
    if (!correction || correction.trim().length < 2) return;
    try {
      await submitFeedback({ poi_id: poiId, field: 'opening_hours', correction, language });
      setFeedbackSent((prev) => ({ ...prev, [poiId]: true }));
    } catch {
      alert(t('report_failed'));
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
  // "Create an itinerary" from the assistant: reuse the user's known location if already
  // located/picked, or ask once, then route directly to the selected place (or build a tour).
  const planFromQuestion = async (question, criteria = {}, targetCard = null) => {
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

    let startPoint = origin;
    if (originSource === 'located' || originSource === 'picked') {
      if (originSource === 'located') {
        setPlanNotice(locationSuccessMessage(originAccuracy, language));
      }
    } else {
      const { point: located, status, accuracy } = await requestLocation();
      if (!located) {
        startPoint = chosenZone ? ZONE_CENTROIDS[chosenZone] : CASA_CENTER;
        setOrigin(startPoint);
        setOriginAccuracy(null);
        setPlanNotice(GEO_MESSAGES[status] || t('geo_centre_fallback'));
      } else {
        startPoint = located;
        setPlanNotice(locationSuccessMessage(accuracy, language));
      }
    }

    if (targetCard && Number.isFinite(targetCard.lat) && Number.isFinite(targetCard.lon)) {
      const dest = {
        id: targetCard.id,
        name: targetCard.name,
        lat: targetCard.lat,
        lon: targetCard.lon,
        zone: targetCard.location || chosenZone || 'Casablanca',
        category: targetCard.category || 'attraction',
      };
      choosePlace(dest);
      await buildDirectRoute(startPoint, dest, nextTransport || 'foot');
      return;
    }

    await runItinerary({
      origin: startPoint,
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
  const assistant = <Assistant active={showResults} seed={initialQuestion} onOpen={discover} onPlan={planFromQuestion} language={language}/>;
  if (showResults) return <>{assistant}</>;
  if (!planner) return <>{assistant}<Home {...{openPlanner, freeText, setFreeText, language, setLanguage, trails, health, setBudgetMad}}
    events={eventsData} selectTrail={applyTrail} generate={() => discover(freeText)} /></>;

  return (
    <>{assistant}<div
      className={`app-shell ${language === 'ar' || language === 'darija' ? 'rtl' : ''}`}
      lang={language === 'ar' || language === 'darija' ? 'ar-MA' : language === 'en' ? 'en' : 'fr'}
      dir={language === 'ar' || language === 'darija' ? 'rtl' : 'ltr'}
    >
      <header className="topbar">
        <div>
          <a href="#home" style={{color:"inherit"}}>← Casa Fjib</a> <span className="subtitle">{t('planner_subtitle')}</span>
        </div>
        <div className="badges">
          <span className={`pill ${health?.status === 'ok' ? 'ok' : 'warn'}`}>
            {health?.status === 'ok' ? t('poi_verified').replace('{count}', health.pois_loaded) : t('api_connecting')}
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
            {t(s.key)}
          </button>
        ))}

        {activeSection === 'restaurants' && (
          <div className="subtabs">
            <button className={mealTime === 'breakfast_brunch' ? 'chip active' : 'chip'} onClick={() => {clearSelection(); setMealTime(mealTime === 'breakfast_brunch' ? '' : 'breakfast_brunch'); }}>
              {t('meal_breakfast_brunch')}
            </button>
            <button className={mealTime === 'lunch_dinner' ? 'chip active' : 'chip'} onClick={() => {clearSelection(); setMealTime(mealTime === 'lunch_dinner' ? '' : 'lunch_dinner'); }}>
              {t('meal_lunch_dinner')}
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
              setOriginSource('picked');
              setOriginAccuracy(null);
            }
          }}
        >
          <option value="">{t('all_zones')}</option>
          {ZONES.map((z) => (
            <option key={z} value={z}>{z}</option>
          ))}
        </select>
      </nav>

      <main className="split-layout">
        <aside className="sidebar">
          {activeSection !== 'events' && <section className="place-search">
            <label htmlFor="find-place">{t('search_place_label')}</label>
            <input id="find-place" type="search" placeholder={t('search_place_placeholder')} value={search}
              onChange={e => {clearSelection(); setDiscovery({...discovery, place:undefined}); setSearch(e.target.value);}} />
            {selected ? <div className="destination">
              <small>{t('destination_selected')}</small><strong>{selected.name}</strong>
              <span>{selected.zone} · {categoryLabel(selected.category)}</span>
              <WalkingDirections from={origin} to={selected} language={language} onDirections={(from, to) => buildDirectRoute(from, to, 'foot')} />
            </div> : <div aria-live="polite">
              {health?.status === 'offline' || placesStatus === 'error' ? t('places_unavailable') :
                placesStatus === 'loading' ? t('places_loading') :
                pois.length ? <ul>{pois.slice(0, 15).map(p => <li key={p.id}><button onClick={() => choosePlace(p)}>{p.name}<small>{p.zone} · {categoryLabel(p.category)}</small></button></li>)}</ul> : t('no_places')}
            </div>}
          </section>}
          {activeSection === 'events' && (
            <div className="notice-card">
              <strong>{t('events_agenda')}</strong> {eventsData?.note || t('events_loading')}
              {eventsData?.events?.length > 0 && (
                <ul className="events-list">
                  {eventsData.events.map((ev, i) => (
                    <li key={i}>
                      <a href={ev.url} target="_blank" rel="noreferrer">{ev.title}</a>
                      <span className="meta-tag"> · {ev.source} ({eventDate(ev, DATE_LOCALES[language] || 'fr-FR')})</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          <form onSubmit={handleSubmit} className="planner-form">
            {trails.length > 0 && (
              <label>
                {t('quick_trails')}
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
                  <option value="">{t('choose_trail')}</option>
                  {trails.map((t) => (
                    <option key={t.id} value={t.id}>{t.title}</option>
                  ))}
                </select>
              </label>
            )}
            <div className="row-3">
              <label>
                {t('duration_label').replace('{min}', durationMin)}
                <input type="range" min="30" max="480" step="15" value={durationMin} onChange={(e) => { setDurationMin(e.target.value); setDurationTouched(true); }} />
              </label>
              <label>
                {t('budget_mad')}
                <input type="number" min="0" max="5000" value={budgetMad} onChange={(e) => { setBudgetMad(e.target.value); setBudgetTouched(true); }} />
              </label>
              <label>
                {t('days')}
                <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
                  <option value={1}>{t('day_one')}</option>
                  <option value={2}>{t('day_two')}</option>
                  <option value={3}>{t('day_three')}</option>
                </select>
              </label>
            </div>

            <div className="row-3">
              <label>
                {t('transport_label')}
                <select value={transport} onChange={(e) => setTransport(e.target.value)}>
                  <option value="foot">{t('transport_foot')}</option>
                  <option value="tram">{t('transport_tram')}</option>
                  <option value="taxi">{t('transport_taxi')}</option>
                </select>
              </label>
              <label>
                {t('language')}
                <select value={language} onChange={(e) => setLanguage(e.target.value)}>
                  <option value="fr">{t('lang_fr')}</option>
                  <option value="ar">{t('lang_ar')}</option>
                  <option value="darija">{t('lang_darija')}</option>
                  <option value="en">{t('lang_en')}</option>
                </select>
              </label>
              <label>
                {t('mode_label')}
                <select value={travellerMode} onChange={(e) => setTravellerMode(e.target.value)}>
                  <option value="default">{t('mode_default')}</option>
                  <option value="family">{t('mode_family')}</option>
                  <option value="student">{t('mode_student')}</option>
                  <option value="accessibility">{t('mode_accessibility')}</option>
                  <option value="solo_night">{t('mode_solo_night')}</option>
                </select>
              </label>
            </div>

            <label className="inline-check">
              <input type="checkbox" checked={halalMode} onChange={(e) => setHalalMode(e.target.checked)} />
              {t('halal_mode')}
            </label>

            <button
              type="button"
              className="locate-btn"
              disabled={geoStatus === 'locating'}
              onClick={async () => {
                setPlanNotice(null);
                const { point, status, accuracy } = await useMyLocation();
                if (!point) setPlanNotice(GEO_MESSAGES[status] || t('location_unavailable'));
                else setPlanNotice(locationSuccessMessage(accuracy, language));
              }}
            >
              {geoStatus === 'locating' ? t('locating') : t('locate_btn')}
            </button>
            {/* Feedback sits right under the locate button so a click never looks inert. */}
            {geoStatus === 'locating' && (
              <div className="notice-card plan-progress" role="status" aria-live="polite">
                {t('locate_progress')}
              </div>
            )}
            {planNotice && <div className="notice-card" role="status" aria-live="polite">{planNotice}</div>}
            {loading && !itinerary && (
              <div className="notice-card plan-progress" role="status" aria-live="polite">
                {t('itinerary_loading')}
              </div>
            )}

            <label>
              {t('free_text_label')}
              <div className="input-voice">
                <textarea dir="auto" rows="2" maxLength={400} value={freeText} onChange={(e) => setFreeText(e.target.value)} />
                <button
                  type="button"
                  className={recording ? 'voice-btn recording' : 'voice-btn'}
                  onClick={handleVoice}
                  aria-pressed={recording}
                  aria-label={recording ? t('voice_stop_aria') : t('voice_input_aria')}
                  title={recording ? t('voice_stop_title') : t('voice_input_title')}
                >
                  {recording ? '⏹' : '🎙️'}
                </button>
              </div>
              {recording && (
                <div className="notice-card plan-progress" role="status" aria-live="polite">
                  {t('listening_msg')}
                </div>
              )}
              {voiceError && <div className="notice-card" role="status">{voiceError}</div>}
            </label>

            <button type="submit" className="submit-btn" disabled={loading}>
              {loading ? t('generating_btn') : t('generate_btn')}
            </button>
          </form>

          {error && (
            <div className="error-box">
              <strong>{error.code || t('error_word', 'Error')} :</strong> {error.message}
              {error.suggestion && <div>{error.suggestion}</div>}
            </div>
          )}

          {itinerary && (
            <section className="results">
              <div className="feasibility-bar">
                <span>
                  {itinerary.constraint_satisfied ? t('feasible') : t('adjusted')} ·{' '}
                  {itinerary.total_visit_min + itinerary.total_walk_min} {t('minutes_abbr')} · {itinerary.total_cost_mad} {t('currency', 'MAD')}
                </span>

              </div>

              <div className="actions-bar">
                <button type="button" onClick={handleShare}>{t('share_qr')}</button>
                <button type="button" onClick={handleExportGPX}>{t('export_gpx')}</button>
              </div>

              {qrDataUrl && (
                <div className="qr-box">
                  <img src={qrDataUrl} alt={t('qr_alt')} />
                  <span className="meta-tag">{t('qr_hint')}</span>
                </div>
              )}

              <div className="refine-bar">
                <input
                  type="text"
                  placeholder={t('refine_placeholder')}
                  value={refinementText}
                  onChange={(e) => setRefinementText(e.target.value)}
                />
                <button type="button" disabled={loading} onClick={() => runItinerary()}>{t('adjust_btn')}</button>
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
                        {days > 1 && <strong>{t('day_number').replace('{n}', s.day)} · </strong>}
                        {categoryLabel(s.category)} · {s.zone} · {s.visit_min} {t('minutes_abbr')} · {s.source_confidence}
                      </div>
                    </div>
                  </div>

                  {photos[s.poi_id] && <img src={photos[s.poi_id]} alt={s.name} className="stop-thumb" />}

                  <p className="why">{s.why_this_stop}</p>
                  {s.audio_story && <div className="local-tip">🏛️ {s.audio_story}</div>}

                  <div className="stop-badges">
                    <span className="badge">{s.price_min_mad_est}-{s.price_max_mad_est} {t('currency')} {s.price_is_estimated ? `(${t('est_abbr')})` : ''}</span>
                    <span className={s.hours_verified ? 'badge ok' : 'badge warn'}>
                      {s.hours_verified ? `🕒 ${s.opening_hours}` : s.opening_hours ? `ℹ️ ${s.opening_hours}` : t('hours_to_verify')}
                    </span>
                    {s.planned_time_slot && <span className="badge ok">⏰ {s.planned_time_slot}</span>}
                    {s.weather_warning && <span className="badge warn">🌤️ {s.weather_warning}</span>}
                    {s.walk_from_prev_m > 0 && (
                      <span className="badge">
                        🚶 {s.walk_from_prev_min} {t('minutes_abbr')} ({s.walk_from_prev_m} m · {s.leg_transport} {s.leg_cost_mad} {t('currency')})
                      </span>
                    )}
                  </div>

                  {s.local_tip && <div className="local-tip">💡 {s.local_tip}</div>}

                  <div className="stop-actions">
                    <WalkingDirections
                      from={idx && itinerary.stops[idx - 1].day === s.day ? itinerary.stops[idx - 1] : origin}
                      to={s}
                      language={language}
                      onDirections={(from, to) => buildDirectRoute(from, to, 'foot')}
                    />
                    <button type="button" onClick={() => toggleLock(s.poi_id)}>
                      {lockedIds.includes(s.poi_id) ? `🔒 ${t('locked')}` : `🔓 ${t('lock')}`}
                    </button>
                    <button type="button" onClick={() => handleSwapStop(s.poi_id)}>🔄 {t('replace')}</button>
                    {s.audio_story && (
                      <button type="button" onClick={() => handleAudio(s)}>
                        {speakingId === s.poi_id ? `⏹ ${t('stop')}` : `🔊 ${t('audio')}`}
                      </button>
                    )}
                    <button type="button" disabled={feedbackSent[s.poi_id]} onClick={() => handleReport(s.poi_id)}>
                      {feedbackSent[s.poi_id] ? `✓ ${t('reported')}` : t('report_error')}
                    </button>
                  </div>
                </div>
              ))}
            </section>
          )}
        </aside>

        <section className="map-pane">
          <MapView language={language} origin={origin} originAccuracy={originAccuracy} onOriginPick={point => {clearRoute(); setOrigin(point); setOriginSource('picked'); setOriginAccuracy(null); setPlanNotice(null);}} selected={selected} onPlacePick={choosePlace} pois={pois} itinerary={itinerary} />
        </section>
      </main>
    </div></>
  );
}


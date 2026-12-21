"""Spatial/semantic POI search and OSRM/ORS/Haversine routing tools."""
import asyncio
import json
import logging
import math
import os
import re
import threading
import time
import unicodedata
import xml.etree.ElementTree as ET
from datetime import date, datetime
from zoneinfo import ZoneInfo

import httpx
import numpy as np
from scipy.spatial import cKDTree

log = logging.getLogger("casafjib.tools")

_TRANSIT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "transit_stops.json")
_TRANSIT_STOPS: list[dict] | None = None

# 24h in-memory route cache: (tuple(poi_ids), transport) -> (coords, leg_dists_m, leg_mins, used_fallback, ts)
_ROUTE_CACHE: dict[tuple, tuple] = {}
ROUTE_CACHE_TTL_S = 86400

# 30-min in-memory Open-Meteo cache for Casablanca; failures are cached briefly so
# offline/slow requests do not pay the HTTP timeout on every itinerary call.
_WEATHER_CACHE: tuple[dict | None, float] = (None, 0.0)
WEATHER_CACHE_TTL_S = 1800
WEATHER_FAIL_TTL_S = 120

# 1h in-memory RSS cultural events cache
_EVENTS_CACHE: tuple[list[dict], float] = ([], 0.0)
EVENTS_CACHE_TTL_S = 3600

_ENCODER = None
_ENCODER_LOCK = threading.Lock()
_QUERY_VEC_CACHE: dict[tuple[str, str], np.ndarray] = {}


def _get_transit_stops() -> list[dict]:
    global _TRANSIT_STOPS
    if _TRANSIT_STOPS is None:
        if os.path.exists(_TRANSIT_PATH):
            with open(_TRANSIT_PATH, "r", encoding="utf-8") as f:
                _TRANSIT_STOPS = json.load(f)
        else:
            _TRANSIT_STOPS = []
    return _TRANSIT_STOPS


def _nearest_transit(lat: float, lon: float, max_m: float = 900.0) -> dict | None:
    best, best_d = None, max_m
    for s in _get_transit_stops():
        d = haversine_m(lat, lon, s["lat"], s["lon"])
        if d <= best_d:
            best, best_d = s, d
    return best


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def encode_polyline(coords: list[list[float]]) -> str:
    """Minimal Google-format encoded polyline for API contract compatibility."""
    out: list[str] = []
    prev_lat, prev_lon = 0, 0
    for lat, lon in coords:
        ilat, ilon = int(round(lat * 1e5)), int(round(lon * 1e5))
        for val in (ilat - prev_lat, ilon - prev_lon):
            v = ~(val << 1) if val < 0 else (val << 1)
            while v >= 0x20:
                out.append(chr((0x20 | (v & 0x1F)) + 63))
                v >>= 5
            out.append(chr(v + 63))
        prev_lat, prev_lon = ilat, ilon
    return "".join(out)


_QUERY_STOPWORDS = frozenset({
    "a", "au", "aux", "avec", "casa", "casablanca", "dans", "de", "des", "du", "en",
    "et", "foot", "in", "la", "le", "les", "of", "on", "par", "pied", "pour", "sur",
    "taxi", "the", "to", "tram", "un", "une", "voiture", "walk",
})


def _norm_text(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii").lower()
    s = re.sub(r"\bii\b", "2", s)
    return re.sub(r"\bmosquee\b", "mosque", s)


def lexical_match_score(name: str, free_text: str) -> float:
    """Fraction of meaningful query tokens present in POI name (0.0..1.0)."""
    if not free_text or not name:
        return 0.0
    toks = [t for t in re.findall(r"[a-z0-9]+", _norm_text(free_text)) if t not in _QUERY_STOPWORDS and (len(t) >= 3 or t.isdigit())]
    if not toks:
        return 0.0
    pname = _norm_text(name)
    return sum(1 for t in toks if t in pname) / len(toks)


# OSM-derived catalogs contain non-visitable nodes (flat listings, offices, schools, street
# segments, transit stations) tagged as `attraction` upstream. They are valid geodata but make
# poor itinerary stops ("Location appartement" instead of a landmark), so they are excluded
# from candidate ranking.
_JUNK_VENUE_RE = re.compile(
    r"\b(location|appartement|appart|studio|residence|immeuble|immobiliere|immobilier|"
    r"promotion immobiliere|programme neuf|lotissement|agence|sarl|societe|"
    r"parking|pharmacie|banque|clinique|hopital|faculte|universite|ecole|lycee|college|"
    r"garage|station service|bureau de poste|commissariat|tribunal|mairie|centre d appel|"
    r"gare)\b|^(\d+\s+)?(rue|avenue|boulevard|bd|derb|impasse|route|autoroute|lot|n)\b"
)


# Upstream OSM->category mapping mislabels some retail/service subcategories as leisure
# categories (e.g. furniture_store / hardware_store under "park", barber / public_school under
# "bar"). Those are never places to visit.
_NON_VISITABLE_SUBCATEGORIES = frozenset({
    "furniture_store", "home_goods_store", "hardware_store", "lighting_store", "carpet_store",
    "home_improvement_store", "mattress_store", "building_supply_store", "appliance_store",
    "nursery_and_gardening_store", "linen_store", "barber", "public_school", "police_station",
    "public_utility", "public_relations",
})


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii").lower()


def is_junk_poi(poi: dict) -> bool:
    """True when the POI name denotes a listing/office/infrastructure rather than a venue to visit."""
    name = _fold(poi.get("name", ""))
    if not name.strip():
        return True
    if (poi.get("subcategory") or "") in _NON_VISITABLE_SUBCATEGORIES:
        return True
    return bool(_JUNK_VENUE_RE.search(name))


def venue_quality(poi: dict) -> float:
    """0..1 confidence that this POI is a real, visitable venue rather than an OSM artifact."""
    if is_junk_poi(poi):
        return 0.0
    q = 0.55
    if poi.get("website"):
        q += 0.14
    if poi.get("phone"):
        q += 0.10
    if poi.get("opening_hours"):
        q += 0.12
    if "overture" in (poi.get("sources") or ""):
        q += 0.10
    q += (float(poi.get("popularity_score", 0.5)) - 0.5) * 0.3
    return round(min(1.0, max(0.0, q)), 3)


def _get_encoder():
    global _ENCODER
    if _ENCODER is not None or os.getenv("DISABLE_SEMANTIC_SEARCH", "0") == "1":
        return _ENCODER
    with _ENCODER_LOCK:
        if _ENCODER is None:
            from sentence_transformers import SentenceTransformer

            model_name = os.getenv("EMBEDDING_MODEL", "paraphrase-multilingual-MiniLM-L12-v2")
            # Prefer the local cache (fast, works offline); only hit HuggingFace on a cold cache.
            try:
                _ENCODER = SentenceTransformer(model_name, device="cpu", local_files_only=True)
            except Exception:
                _ENCODER = SentenceTransformer(model_name, device="cpu")
    return _ENCODER


def _encoder_if_ready():
    """Return the encoder only if it is already warm.

    Loading the model inside a request would block the event loop for seconds (the
    server's global 12s request timeout then turns other concurrent calls into 504s).
    Background warmup (`warm_encoder`) owns loading; requests use semantics when ready.
    """
    if os.getenv("DISABLE_SEMANTIC_SEARCH", "0") == "1":
        return None
    return _ENCODER


def warm_encoder() -> bool:
    """Best-effort warmup called from a background task so startup never blocks on model loading."""
    try:
        return _get_encoder() is not None
    except Exception as exc:
        log.warning("encoder_warmup_failed error=%s", str(exc)[:120])
        return False


def _encode_query(enc, text: str) -> np.ndarray:
    model_name = os.getenv("EMBEDDING_MODEL", "paraphrase-multilingual-MiniLM-L12-v2")
    key = (model_name, text)
    cached = _QUERY_VEC_CACHE.get(key)
    if cached is not None:
        return cached
    vec = enc.encode([text], normalize_embeddings=True, show_progress_bar=False)[0]
    if len(_QUERY_VEC_CACHE) >= 512:
        _QUERY_VEC_CACHE.clear()
    _QUERY_VEC_CACHE[key] = vec
    return vec


def search_pois(
    pois: list[dict],
    kdtree: cKDTree,
    lat: float,
    lon: float,
    radius_km: float = 4.0,
    categories: list[str] | None = None,
    sections: list[str] | None = None,
    zones: list[str] | None = None,
    exclude_alcohol: bool = False,
    meal_time: str | None = None,
    require_wheelchair: bool = False,
    free_text: str = "",
    vectors: np.ndarray | None = None,
    top_k: int = 80,
) -> list[dict]:
    """Filter POIs via cKDTree spatial index + optional semantic embedding boost."""
    # ~1 deg lat/lon is ~111 km at Casablanca lat (33.5N); pad degree radius slightly, refine by Haversine
    effective_km = float(radius_km)
    indices = kdtree.query_ball_point([lat, lon], r=effective_km / 90.0)

    # Expand search once if sparse area (e.g., Bouskoura); the Haversine filter below
    # uses the same effective radius so both stay consistent.
    if len(indices) < 25:
        effective_km = float(radius_km) * 2.5
        indices = kdtree.query_ball_point([lat, lon], r=effective_km / 90.0)

    cat_set = set(categories) if categories else None
    sec_set = set(sections) if sections else None
    zone_set = set(zones) if zones else None

    sem_scores: np.ndarray | None = None
    if free_text.strip() and vectors is not None and os.getenv("DISABLE_SEMANTIC_SEARCH", "0") != "1":
        try:
            enc = _encoder_if_ready()
            if enc is not None:
                q_vec = _encode_query(enc, free_text)
                sem_scores = np.dot(vectors, q_vec)
        except Exception as exc:
            log.warning("semantic_search_skipped error=%s", str(exc)[:100])

    filtered: list[tuple[float, dict]] = []
    for idx in indices:
        p = pois[idx]
        if p["category"] == "accommodation" and (not cat_set or "accommodation" not in cat_set):
            continue
        if exclude_alcohol and p["category"] in ("bar", "nightclub"):
            continue
        if require_wheelchair and p.get("wheelchair") not in ("yes", "limited"):
            continue
        if cat_set and p["category"] not in cat_set:
            continue
        if sec_set and p.get("section") not in sec_set:
            continue
        if zone_set and p["zone"] not in zone_set:
            continue
        if meal_time and p["category"] in ("restaurant", "cafe", "fast_food"):
            if meal_time not in p.get("meal_tags", []):
                continue
        if is_junk_poi(p):
            continue

        dist_m = haversine_m(lat, lon, p["lat"], p["lon"])
        if dist_m > effective_km * 1000.0:
            continue

        pop = p.get("popularity_score", 0.5)
        sem = float(sem_scores[idx]) if sem_scores is not None else 0.0
        lex = lexical_match_score(p["name"], free_text)
        quality = venue_quality(p)
        rank_score = pop + (2.0 * (quality - 0.55)) + (1.5 * max(0.0, sem)) + (3.0 * lex) - (dist_m / 15000.0)
        filtered.append((rank_score, p))

    filtered.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in filtered[:top_k]]


def estimate_leg_mobility(lat1: float, lon1: float, lat2: float, lon2: float, transport: str) -> tuple[str, int, int]:
    """Return (leg_mode, leg_cost_mad, fallback_duration_min) using real OSM tram/train stations."""
    dist_km = (haversine_m(lat1, lon1, lat2, lon2) * 1.3) / 1000.0
    if transport == "tram" and dist_km > 0.8:
        s1 = _nearest_transit(lat1, lon1)
        s2 = _nearest_transit(lat2, lon2)
        if s1 and s2 and s1["name"] != s2["name"]:
            kind = "train" if s1["type"] == "train" and s2["type"] == "train" else "tram"
            cost = 10 if kind == "train" else 7
            return f"{kind} ({s1['name']} -> {s2['name']})", cost, max(4, int(round(dist_km * 3.5 + 4)))
        return "foot", 0, max(1, int(round(dist_km * 13)))
    if transport in ("taxi", "car"):
        cost = round(4 + dist_km * 2.5) if transport == "taxi" else 0
        return ("petit taxi" if transport == "taxi" else "car"), cost, max(2, int(round(dist_km * 2.5)))
    return "foot", 0, max(1, int(round(dist_km * 13)))


def _align_legs(
    leg_dists_raw: list[int], leg_mins_raw: list[int], has_origin: bool, n_stops: int
) -> tuple[list[int], list[int]]:
    """Align routed legs to stops: index 0 is origin -> first stop when origin is provided."""
    if has_origin:
        return leg_dists_raw[:n_stops], leg_mins_raw[:n_stops]
    return [0] + leg_dists_raw[: max(0, n_stops - 1)], [0] + leg_mins_raw[: max(0, n_stops - 1)]


async def build_route(
    stops: list[dict], transport: str, origin: tuple[float, float] | None = None
) -> tuple[list[list[float]], list[int], list[int], bool]:
    """Compute real polyline and leg distances/times via ORS -> OSRM -> Haversine fallback.

    `origin` is an optional (lat, lon) start point. When provided, leg index 0 is the
    origin -> first stop leg (same convention as the solver's feasibility accounting).
    Returns: (polyline_coords, leg_distances_m, leg_durations_min, used_fallback)
    """
    if not stops:
        return [], [], [], False
    n_stops = len(stops)
    has_origin = origin is not None

    cache_key = (origin, tuple(s["id"] for s in stops), transport)
    now = time.time()
    cached = _ROUTE_CACHE.get(cache_key)
    if cached and (now - cached[4]) < ROUTE_CACHE_TTL_S:
        return cached[0], cached[1], cached[2], cached[3]

    if n_stops == 1 and not has_origin:
        return [[stops[0]["lat"], stops[0]["lon"]]], [0], [0], False

    profile_ors = "foot-walking" if transport == "foot" else "driving-car"
    profile_osrm = "foot" if transport == "foot" else "driving"
    ors_key = os.getenv("ORS_API_KEY", "").strip()
    points = ([{"lat": origin[0], "lon": origin[1]}] if has_origin else []) + stops

    # 1. Try OpenRouteService if API key is configured
    if ors_key:
        try:
            body = {"coordinates": [[s["lon"], s["lat"]] for s in points]}
            async with httpx.AsyncClient(timeout=3.5) as client:
                r = await client.post(
                    f"https://api.openrouteservice.org/v2/directions/{profile_ors}/geojson",
                    headers={"Authorization": ors_key},
                    json=body,
                )
                r.raise_for_status()
                feat = r.json()["features"][0]
                coords = [[c[1], c[0]] for c in feat["geometry"]["coordinates"]]
                segs = feat["properties"]["segments"]
                leg_dists, leg_mins = _align_legs(
                    [int(round(seg["distance"])) for seg in segs],
                    [max(1, int(round(seg["duration"] / 60))) for seg in segs],
                    has_origin,
                    n_stops,
                )
                _ROUTE_CACHE[cache_key] = (coords, leg_dists, leg_mins, False, now)
                return coords, leg_dists, leg_mins, False
        except Exception as exc:
            log.warning("ors_failed error=%s", str(exc)[:100])

    # 2. Try OSRM public demo unless disabled (shortcut: OSRM fair-use only, fallback Haversine)
    if os.getenv("DISABLE_PUBLIC_OSRM", "0") != "1":
        try:
            coord_str = ";".join(f"{s['lon']},{s['lat']}" for s in points)
            url = f"https://router.project-osrm.org/route/v1/{profile_osrm}/{coord_str}"
            async with httpx.AsyncClient(timeout=3.0) as client:
                r = await client.get(url, params={"overview": "full", "geometries": "geojson"})
                r.raise_for_status()
                route = r.json()["routes"][0]
                coords = [[c[1], c[0]] for c in route["geometry"]["coordinates"]]
                legs = route["legs"]
                leg_dists, leg_mins = _align_legs(
                    [int(round(leg["distance"])) for leg in legs],
                    [max(1, int(round(leg["duration"] / 60))) for leg in legs],
                    has_origin,
                    n_stops,
                )
                _ROUTE_CACHE[cache_key] = (coords, leg_dists, leg_mins, False, now)
                return coords, leg_dists, leg_mins, False
        except Exception as exc:
            log.warning("osrm_failed error=%s", str(exc)[:100])

    # 3. Deterministic Haversine x 1.3 fallback (always succeeds in <1 ms)
    coords = ([[origin[0], origin[1]]] if has_origin else []) + [[s["lat"], s["lon"]] for s in stops]
    leg_dists = [0] * n_stops
    leg_mins = [0] * n_stops
    for i in range(n_stops):
        if i == 0 and not has_origin:
            continue
        prev_lat, prev_lon = origin if i == 0 else (stops[i - 1]["lat"], stops[i - 1]["lon"])
        d_m = int(round(haversine_m(prev_lat, prev_lon, stops[i]["lat"], stops[i]["lon"]) * 1.3))
        _, _, m_est = estimate_leg_mobility(prev_lat, prev_lon, stops[i]["lat"], stops[i]["lon"], transport)
        leg_dists[i] = d_m
        leg_mins[i] = max(1, m_est)

    _ROUTE_CACHE[cache_key] = (coords, leg_dists, leg_mins, True, now)
    return coords, leg_dists, leg_mins, True


async def get_casablanca_weather() -> dict | None:
    """Fetch current Casablanca weather via Open-Meteo (30-min cache, fails open)."""
    global _WEATHER_CACHE
    if os.getenv("DISABLE_WEATHER", "0") == "1":
        return None
    now = time.time()
    cached_data, cached_ts = _WEATHER_CACHE
    ttl = WEATHER_CACHE_TTL_S if cached_data is not None else WEATHER_FAIL_TTL_S
    if cached_ts and (now - cached_ts) < ttl:
        return cached_data

    url = (
        "https://api.open-meteo.com/v1/forecast"
        "?latitude=33.5731&longitude=-7.5898"
        "&current=temperature_2m,precipitation,wind_speed_10m,weather_code"
    )
    try:
        async with httpx.AsyncClient(timeout=1.5) as client:
            r = await client.get(url)
            r.raise_for_status()
            cur = r.json().get("current") or {}
            _WEATHER_CACHE = (cur, now)
            return cur
    except Exception as exc:
        log.warning("open_meteo_failed error=%s", str(exc)[:100])
        _WEATHER_CACHE = (None, now)
        return None


def weather_warning_for_poi(poi: dict, weather: dict | None) -> str | None:
    """Return a concise advisory only for outdoor stops under rain, high wind, or heat."""
    if not weather or poi.get("category") not in ("beach", "park", "attraction"):
        return None
    precip = float(weather.get("precipitation") or 0.0)
    wind = float(weather.get("wind_speed_10m") or 0.0)
    temp = float(weather.get("temperature_2m") or 20.0)
    if precip > 0.5:
        return f"Pluie ({precip:.1f} mm) : prévoyez un plan B couvert (musée/café)."
    if wind >= 35.0:
        return f"Vent fort ({wind:.0f} km/h) sur la côte/extérieur."
    if temp >= 33.0:
        return f"Forte chaleur ({temp:.0f}°C) : eau et ombre recommandées."
    return None


def parse_rss_events(xml_text: str, source: str) -> list[dict]:
    """Extract clean non-placeholder event items from an RSS XML feed."""
    items: list[dict] = []
    root = ET.fromstring(xml_text)
    for el in root.findall(".//item")[:10]:
        title = (el.findtext("title") or "").strip()
        if not title or title.lower() in ("test", "article", "casaevents", "zohor"):
            continue
        namespace = "{http://purl.org/rss/1.0/modules/event/}"
        start = el.findtext(namespace + "startdate")
        if not start:
            continue
        end = el.findtext(namespace + "enddate") or start
        items.append(
            {
                "title": title,
                "date": start[:10],
                "end_date": end[:10],
                "source": source,
                "url": (el.findtext("link") or "").strip(),
            }
        )
    return items


def upcoming_events(events: list[dict], today: date) -> list[dict]:
    upcoming = {}
    for event in events:
        try:
            start = date.fromisoformat(event["date"])
            end = date.fromisoformat(event.get("end_date") or event["date"])
        except (KeyError, ValueError, TypeError):
            continue
        if start <= end and end >= today:
            upcoming.setdefault((event["title"].casefold(), start), event)
    return sorted(upcoming.values(), key=lambda event: (event["date"], event["title"]))


async def get_casablanca_events(fallback_events: list[dict] | None = None) -> list[dict]:
    """Fetch public Casablanca cultural/tourism RSS feeds with 1h cache."""
    global _EVENTS_CACHE
    today = datetime.now(ZoneInfo("Africa/Casablanca")).date()
    verified = fallback_events or []
    if os.getenv("DISABLE_EVENTS_LIVE", "0") == "1":
        return upcoming_events(verified, today)
    now = time.time()
    cached_items, cached_ts = _EVENTS_CACHE
    if cached_ts and (now - cached_ts) < EVENTS_CACHE_TTL_S:
        return upcoming_events([*verified, *cached_items], today)

    feeds = (
        ("casaevents.ma", "https://casaevents.ma/feed/"),
        ("visitcasablanca.ma", "https://visitcasablanca.ma/feed/"),
    )

    async def _fetch_feed(client: httpx.AsyncClient, src: str, url: str) -> list[dict]:
        try:
            r = await client.get(url, headers={"User-Agent": "CasaFjib-PFA/1.0"})
            if r.status_code == 200:
                return parse_rss_events(r.text, src)
        except Exception as exc:
            log.warning("rss_feed_skipped source=%s error=%s", src, str(exc)[:80])
        return []

    collected: list[dict] = []
    try:
        # Fetch feeds concurrently so /api/events latency is the slowest feed, not the sum.
        async with httpx.AsyncClient(timeout=2.0, follow_redirects=True) as client:
            batches = await asyncio.gather(*(_fetch_feed(client, src, url) for src, url in feeds))
        for batch in batches:
            collected.extend(batch)
    except Exception:
        pass

    _EVENTS_CACHE = (collected, now)
    return upcoming_events([*verified, *collected], today)

"""FastAPI application for Casa Fjib (Greater Casablanca tourist itinerary agent)."""
import asyncio
import hashlib
import json
import logging
import os
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager

import numpy as np
from dotenv import load_dotenv
from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from scipy.spatial import cKDTree

from backend.assistant import Question, recommend
from backend.llm_client import build_why_stop, extract_intent
from backend.schemas import (
    DirectRouteRequest,
    ErrorResponse,
    FeedbackRequest,
    ItineraryRequest,
    ItineraryResponse,
    LanguageType,
    POIStop,
    POISummary,
)
from backend.solver import assign_time_slots, select_stops
from backend.tools import (
    build_route,
    encode_polyline,
    estimate_leg_mobility,
    get_casablanca_events,
    get_casablanca_weather,
    search_pois,
    warm_encoder,
    weather_warning_for_poi,
)

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("casafjib.api")

PROJ_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJ_DIR, "data")

ZONE_CENTROIDS = {
    "Maarif": (33.5835, -7.6338),
    "Gauthier": (33.5890, -7.6260),
    "Racine": (33.5910, -7.6420),
    "Anfa/Corniche": (33.5980, -7.6560),
    "Ain Diab": (33.5850, -7.6880),
    "Old Medina": (33.6015, -7.6185),
    "Habous": (33.5786, -7.6067),
    "Californie": (33.5350, -7.6250),
    "Sidi Maarouf": (33.5250, -7.6450),
    "Ain Sebaa": (33.6050, -7.5350),
    "Hay Hassani": (33.5600, -7.6800),
    "Bouskoura": (33.4550, -7.6500),
    "Casa Port/Centre": (33.5985, -7.6120),
}

MODE_OVERRIDES = {
    "default": {},
    "family": {"exclude_alcohol": True, "max_walk_leg_min": 18},
    "student": {"max_budget": 100, "prefer_free": True},
    "accessibility": {"require_wheelchair": True, "exclude_categories": {"beach"}},
    "solo_night": {"prefer_zones": ["Maarif", "Gauthier", "Racine"]},
}

# In-memory sliding-window rate limits & cached itineraries
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
_FEEDBACK_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
_ITINERARY_STORE: dict[str, ItineraryResponse] = {}


def _check_rate_limit(buckets: dict, key: str, max_hits: int, window_s: int) -> bool:
    now = time.time()
    q = buckets[key]
    while q and now - q[0] > window_s:
        q.popleft()
    if len(q) >= max_hits:
        return False
    q.append(now)
    return True


def _load_app_data(app: FastAPI) -> None:
    places_path = os.path.join(DATA_DIR, "casablanca_places.json")
    with open(places_path, "r", encoding="utf-8") as f:
        pois = json.load(f)
    app.state.pois = pois
    app.state.poi_by_id = {p["id"]: p for p in pois}
    app.state.kdtree = cKDTree([(p["lat"], p["lon"]) for p in pois])

    # Accessibility mode only hard-filters when the dataset actually carries wheelchair
    # data (currently every row is "unknown", so filtering would empty the results).
    app.state.wheelchair_known = any(
        p.get("wheelchair") in ("yes", "limited") for p in pois
    )

    vec_path = os.path.join(DATA_DIR, "poi_vectors.npy")
    app.state.vectors = np.load(vec_path) if os.path.exists(vec_path) else None
    # NOTE: the embedding model is intentionally NOT loaded here. Loading it eagerly made
    # server startup block on a HuggingFace download; it is warmed in the background below.

    events_path = os.path.join(DATA_DIR, "events.json")
    app.state.events = json.load(open(events_path, encoding="utf-8")) if os.path.exists(events_path) else []

    tips_path = os.path.join(DATA_DIR, "local_tips.json")
    app.state.local_tips = json.load(open(tips_path, encoding="utf-8")) if os.path.exists(tips_path) else {}

    trails_path = os.path.join(DATA_DIR, "trails.json")
    app.state.trails = json.load(open(trails_path, encoding="utf-8")) if os.path.exists(trails_path) else []

    stories_path = os.path.join(DATA_DIR, "heritage_stories.json")
    app.state.heritage_stories = json.load(open(stories_path, encoding="utf-8")) if os.path.exists(stories_path) else {}
    app.state.started_at = time.time()


def _warm_assistant_index() -> None:
    """Preload the assistant embedding model + dense index in the background."""
    try:
        from src.model.knowledge import catalog_index, embedding_model, release_path

        catalog_index(release_path()).dense_index()
        embedding_model()
    except Exception as exc:
        log.warning("assistant_warmup_skipped error=%s", str(exc)[:120])


def _warm_models(has_vectors: bool) -> None:
    """Single background worker: warm models sequentially to avoid competing for CPU at boot."""
    if has_vectors:
        warm_encoder()
    _warm_assistant_index()


@asynccontextmanager
async def lifespan(app: FastAPI):
    _load_app_data(app)
    warm_tasks: list[asyncio.Task] = []
    if os.getenv("PRELOAD_MODELS", "1") != "0":
        # Background warmup: /api/health responds immediately while models load.
        warm_tasks.append(
            asyncio.create_task(asyncio.to_thread(_warm_models, app.state.vectors is not None))
        )
    yield
    for task in warm_tasks:
        task.cancel()


app = FastAPI(title="Casa Fjib API", version="1.0.0", lifespan=lifespan)

_raw_origins = os.getenv("ALLOWED_ORIGINS", "*").strip()
_origins = ["*"] if _raw_origins == "*" else [o.strip() for o in _raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.middleware("http")
async def _timeout_and_cors_guard(request: Request, call_next):
    # Enforce explicit origin rejection when strict ALLOWED_ORIGINS is configured
    origin = request.headers.get("origin")
    if origin and _origins != ["*"] and origin not in _origins:
        return JSONResponse({"code": "VALIDATION", "message": "Origin not allowed"}, status_code=403)
    try:
        timeout = 90.0 if request.url.path == '/api/assistant' else 12.0
        return await asyncio.wait_for(call_next(request), timeout=timeout)
    except TimeoutError:
        return JSONResponse(
            ErrorResponse(code="TIMEOUT", message=f"Request timed out (>{timeout:g}s)", suggestion="Please retry.").model_dump(),
            status_code=504,
        )


@app.exception_handler(Exception)
async def _global_exception_handler(request: Request, exc: Exception):
    log.error(json.dumps({"event": "unhandled_error", "path": request.url.path, "error": str(exc)}))
    return JSONResponse(
        ErrorResponse(code="INTERNAL", message="Service temporarily unavailable").model_dump(),
        status_code=500,
    )


@app.get("/api/health")
@app.get("/health")
def health():
    return {
        "status": "ok",
        "pois_loaded": len(app.state.pois),
        "vectors_loaded": app.state.vectors is not None,
        "uptime_s": int(time.time() - app.state.started_at),
    }


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    # Browsers/health probes request /favicon.ico directly; answer quietly instead of 404.
    return Response(status_code=204)


@app.get("/v1/models", include_in_schema=False)
def openai_models_probe():
    """Some local OpenAI-compatible clients probe /v1/models on this port (vLLM convention).

    Casa Fjib is not an LLM server, so answer with an empty model list instead of a 404
    and keep the access log free of repeating "Not Found" lines.
    """
    return {"object": "list", "data": []}


@app.get("/api/pois", response_model=list[POISummary])
def list_pois(
    zone: str | None = None,
    section: str | None = None,
    category: str | None = None,
    meal_time: str | None = None,
    q: str | None = None,
    limit: int = Query(500, ge=1, le=5000),
):
    results = []
    q_low = q.lower().strip() if q else None
    for p in app.state.pois:
        if zone and p["zone"] != zone:
            continue
        if section and p.get("section") != section:
            continue
        if category and p["category"] != category:
            continue
        if meal_time and meal_time not in p.get("meal_tags", []):
            continue
        if q_low and q_low not in p["name"].lower() and q_low not in p["zone"].lower():
            continue
        results.append(POISummary(**p))
        if len(results) >= limit:
            break
    return results


_ASSISTANT_BUCKETS = defaultdict(deque)


@app.post("/api/qa")
def catalog_qa(query: Question):
    from src.model.inference import infer
    return infer(query.message)


@app.post("/api/assistant")
async def ask_assistant(query: Question, request: Request):
    if not _check_rate_limit(_ASSISTANT_BUCKETS, request.client.host if request.client else "local", 20, 60):
        # Prefer the explicit UI language, then context, then English for compatibility.
        lang = query.language or (query.context.language if query.context else "en")
        return JSONResponse(
            {"message": {"fr": "Veuillez patienter une minute avant de poser à nouveau votre question.",
                          "en": "Please wait a minute before asking again.",
                          "ar": "من فضلك انتظر دقيقة قبل السؤال مرة أخرى.",
                          "darija": "عافاك تسنّى دقيقة قبل ما تعاود تسول."}[lang]},
            status_code=429,
        )
    try:
        return await recommend(query, app.state)
    except ValueError as exc:
        # Prefer the explicit UI language, then context, then English for compatibility.
        lang = query.language or (query.context.language if query.context else "en")
        return JSONResponse(
            {"message": {"fr": "Veuillez utiliser une date calendrier valide, telle que 2027-01-16.",
                          "en": "Please use a valid calendar date, such as 2027-01-16.",
                          "ar": "رجاءً استخدم تاريخ تقويم صحيح، مثل 2027-01-16.",
                          "darija": "عافاك استعمل تاريخ صحيح، بحال 2027-01-16."}[lang]},
            status_code=422,
        )


@app.get("/api/events")
async def list_events(lang: LanguageType = "fr"):
    events = await get_casablanca_events(app.state.events)
    if events:
        notes = {
            "fr": "Événements en cours et à venir à Casablanca.",
            "en": "Upcoming events in Casablanca.",
            "ar": "فعاليات حالية وقادمة في الدار البيضاء.",
            "darija": "فعاليات دابا واللي جاية فكازا.",
        }
    else:
        notes = {
            "fr": "Agenda externe indisponible (mode hors ligne ou source vide).",
            "en": "External agenda unavailable (offline mode or empty source).",
            "ar": "الجدول الخارجي غير متوفر (وضع عدم الاتصال أو المصدر فارغ).",
            "darija": "الجدول الخارجي ما متوفرش (الوضع بلا اتصال ولا المصدر خاوي).",
        }
    note = notes.get(lang, notes["fr"])
    return {"events": events, "note": note}


@app.get("/api/trails")
def list_trails():
    return {"trails": app.state.trails}


@app.get("/api/itinerary/{itinerary_id}", response_model=ItineraryResponse)
def get_itinerary(itinerary_id: str):
    item = _ITINERARY_STORE.get(itinerary_id)
    if not item:
        return JSONResponse(ErrorResponse(code="NO_RESULTS", message="Itinerary not found or expired").model_dump(), 404)
    return item


@app.post("/api/feedback", status_code=202)
def submit_feedback(payload: FeedbackRequest, request: Request):
    client_ip = request.client.host if request.client else "local"
    msgs = {
        "rate": {
            "fr": "Quota quotidien de signalements atteint (3/jour).",
            "en": "Daily feedback quota reached (3/day).",
            "ar": "تم بلوغ الحصة اليومية للإبلاغات (3 في اليوم).",
            "darija": "توصلتي للحد اليومي ديال البلاغات (3 فالنهار).",
        },
        "unknown": {
            "fr": "Lieu inconnu.",
            "en": "Unknown place.",
            "ar": "مكان غير معروف.",
            "darija": "بلاصة ما معروفةش.",
        },
    }
    lang = payload.language
    if not _check_rate_limit(_FEEDBACK_BUCKETS, client_ip, max_hits=3, window_s=86400):
        return JSONResponse(
            ErrorResponse(code="RATE_LIMIT", message=msgs["rate"][lang]).model_dump(),
            status_code=429,
        )
    if payload.poi_id not in app.state.poi_by_id:
        return JSONResponse(ErrorResponse(code="VALIDATION", message=msgs["unknown"][lang]).model_dump(), 404)

    ip_hash = hashlib.sha256(client_ip.encode("utf-8")).hexdigest()[:12]
    entry = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "poi_id": payload.poi_id,
        "field": payload.field,
        "correction": payload.correction,
        "user_ip_hash": ip_hash,
    }
    corr_path = os.path.join(DATA_DIR, "corrections.jsonl")
    with open(corr_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return {"status": "accepted", "poi_id": payload.poi_id}


@app.post("/api/itinerary", response_model=ItineraryResponse)
async def create_itinerary(req: ItineraryRequest, request: Request):
    t0 = time.perf_counter()
    req_id = str(uuid.uuid4())[:8]
    client_ip = request.client.host if request.client else "local"

    if not _check_rate_limit(_RATE_BUCKETS, client_ip, max_hits=20, window_s=60):
        rate_msgs = {
            "fr": "Limite de requêtes dépassée (20 requêtes/min).",
            "en": "Rate limit exceeded (20 requests/min).",
            "ar": "تم تجاوز حد الطلبات (20 طلباً في الدقيقة).",
            "darija": "تعدّيتي الحد ديال الطلبات (20 طلب فالدقيقة).",
        }
        return JSONResponse(
            ErrorResponse(code="RATE_LIMIT", message=rate_msgs[req.language]).model_dump(),
            status_code=429,
        )

    # 1. Intent extraction (LLM -> deterministic fallback) + weather check
    combined_text = f"{req.free_text} {req.refinement_text}".strip()
    (intent, provider, cache_hit), weather = await asyncio.gather(
        extract_intent(combined_text, req.language),
        get_casablanca_weather(),
    )
    if intent.out_of_scope:
        # Localize out-of-scope message by detected/selected language
        lang = req.language or intent.language_detected or "fr"
        msgs = {
            "fr": "Cette requête sort du périmètre touristique du Grand Casablanca.",
            "en": "This request is outside the Greater Casablanca tourism scope.",
            "ar": "هذا الطلب خارج نطاق السياحة في جهة الدار البيضاء الكبرى.",
            "darija": "هاد الطلب خارج نطاق السياحة فكازا الكبرى.",
        }
        suggestion_msgs = {
            "fr": "Essayez une demande sur Casablanca (ex: Habous, Corniche, Art Déco, Musées).",
            "en": "Try asking about Casablanca (e.g. Habous, Corniche, Art Déco, Musées).",
            "ar": "جرّب طلباً حول الدار البيضاء (مثل الحبوس، الكورنيش، الآرت ديكو، المتاحف).",
            "darija": "جرّب تسول على كازا (مثلاً الحبوس، الكورنيش، الآرت ديكو، المتاحف).",
        }
        msg = msgs.get(lang, msgs["fr"])
        suggestion = suggestion_msgs.get(lang, suggestion_msgs["fr"])
        _log_req(req_id, t0, provider, cache_hit, 0, False, "OUT_OF_SCOPE")
        return JSONResponse(
            ErrorResponse(
                code="OUT_OF_SCOPE",
                message=msg,
                suggestion=suggestion,
            ).model_dump(),
            status_code=400,
        )

    # 2. Merge UI constraints + extracted intent + traveller mode overrides
    mode_cfg = MODE_OVERRIDES.get(req.traveller_mode, {})
    explicit = req.model_fields_set
    # Intent fills budget/duration only when the caller did not explicitly send them.
    eff_budget = (
        intent.budget_mad
        if "budget_mad" not in explicit and intent.budget_mad is not None
        else req.budget_mad
    )
    if "max_budget" in mode_cfg:
        eff_budget = min(eff_budget, mode_cfg["max_budget"])

    eff_duration = (
        intent.duration_min
        if "duration_min" not in explicit and intent.duration_min is not None
        else req.duration_min
    )
    exclude_alcohol = req.halal_mode or intent.exclude_alcohol or mode_cfg.get("exclude_alcohol", False)
    eff_meal_time = req.meal_time or intent.meal_time
    require_wheelchair = bool(mode_cfg.get("require_wheelchair")) and app.state.wheelchair_known

    start_lat, start_lon = req.lat, req.lon
    eff_zones = [req.zone] if req.zone else intent.preferred_zones
    if not eff_zones and mode_cfg.get("prefer_zones"):
        eff_zones = list(mode_cfg["prefer_zones"])
    if not req.zone and eff_zones and eff_zones[0] in ZONE_CENTROIDS and req.lat == 33.5883 and req.lon == -7.6114:
        start_lat, start_lon = ZONE_CENTROIDS[eff_zones[0]]
    elif req.zone and req.zone in ZONE_CENTROIDS and req.lat == 33.5883 and req.lon == -7.6114:
        start_lat, start_lon = ZONE_CENTROIDS[req.zone]

    # 3. Search spatial + semantic candidates
    exclude_set = set(req.exclude_poi_ids)
    candidates = search_pois(
        pois=app.state.pois,
        kdtree=app.state.kdtree,
        lat=start_lat,
        lon=start_lon,
        radius_km=4.5 if req.transport == "foot" else 10.0,
        categories=intent.categories or None,
        sections=req.sections or None,
        zones=eff_zones or None,
        exclude_alcohol=exclude_alcohol,
        meal_time=eff_meal_time,
        require_wheelchair=require_wheelchair,
        free_text=combined_text,
        vectors=app.state.vectors,
        top_k=100,
    )

    # Relax zone/category filter gracefully if too narrow
    if len(candidates) < 4 * req.days:
        candidates = search_pois(
            pois=app.state.pois,
            kdtree=app.state.kdtree,
            lat=start_lat,
            lon=start_lon,
            radius_km=8.0,
            categories=None,
            sections=req.sections or None,
            exclude_alcohol=exclude_alcohol,
            require_wheelchair=require_wheelchair,
            free_text=combined_text,
            vectors=app.state.vectors,
            top_k=100,
        )

    if mode_cfg.get("exclude_categories"):
        candidates = [c for c in candidates if c["category"] not in mode_cfg["exclude_categories"]]
    if exclude_set:
        candidates = [c for c in candidates if c["id"] not in exclude_set]

    locked_pois = [
        app.state.poi_by_id[pid]
        for pid in req.locked_poi_ids
        if pid in app.state.poi_by_id and pid not in exclude_set
    ]

    # 4 & 5. Multi-day orienteering solver + per-day route optimization
    used_ids: set[str] = set()
    all_warnings: list[str] = []
    stops_out: list[POIStop] = []
    poly_coords: list[list[float]] = []
    total_cost = 0
    all_days_satisfied = True

    wider_pool = None
    for day_num in range(1, req.days + 1):
        day_cands = [c for c in candidates if c["id"] not in used_ids]
        day_locked = locked_pois if day_num == 1 else []
        ordered, day_warnings = select_stops(
            candidates=day_cands,
            start_lat=start_lat,
            start_lon=start_lon,
            duration_min=eff_duration,
            budget_mad=eff_budget,
            transport=req.transport,
            locked_pois=day_locked,
            prefer_free=mode_cfg.get("prefer_free", False),
            max_walk_leg_min=mode_cfg.get("max_walk_leg_min"),
            weather=weather,
            free_text=combined_text,
        )

        # Relax zone/category restriction if quotas left < 2 stops on >=90min trip
        if len(ordered) < 2 and eff_duration >= 90 and not req.sections:
            if wider_pool is None:
                wider_pool = search_pois(
                    pois=app.state.pois,
                    kdtree=app.state.kdtree,
                    lat=start_lat,
                    lon=start_lon,
                    radius_km=4.5 if req.transport == "foot" else 10.0,
                    categories=None,
                    exclude_alcohol=exclude_alcohol,
                    require_wheelchair=require_wheelchair,
                    free_text=combined_text,
                    vectors=app.state.vectors,
                    top_k=100,
                )
                if mode_cfg.get("exclude_categories"):
                    wider_pool = [c for c in wider_pool if c["category"] not in mode_cfg["exclude_categories"]]
            day_wider = [c for c in wider_pool if c["id"] not in used_ids and c["id"] not in exclude_set]
            alt_ordered, alt_warnings = select_stops(
                candidates=day_wider,
                start_lat=start_lat,
                start_lon=start_lon,
                duration_min=eff_duration,
                budget_mad=eff_budget,
                transport=req.transport,
                locked_pois=day_locked,
                prefer_free=mode_cfg.get("prefer_free", False),
                max_walk_leg_min=mode_cfg.get("max_walk_leg_min"),
                weather=weather,
                free_text=combined_text,
            )
            if len(alt_ordered) > len(ordered):
                ordered, day_warnings = alt_ordered, alt_warnings

        if not ordered:
            continue

        origin = (start_lat, start_lon)
        day_poly, leg_dists, leg_mins, used_fallback = await build_route(
            ordered, req.transport, origin=origin
        )
        if used_fallback:
            day_warnings.append("Tracé routier estimé (fallback Haversine × 1.3).")

        # Final safety trim: solver already re-validated on the ordered route, but routed
        # (OSRM/ORS) leg times may differ. Drop the last non-locked stop, never a locked one.
        while len(ordered) > 1:
            tot_v = sum(int(p.get("visit_min", 45)) for p in ordered)
            tot_w = sum(leg_mins)
            tot_c = sum(int(p.get("price_min_mad_est", 0)) for p in ordered) + sum(
                estimate_leg_mobility(ordered[i - 1]["lat"], ordered[i - 1]["lon"], ordered[i]["lat"], ordered[i]["lon"], req.transport)[1]
                for i in range(1, len(ordered))
            )
            if tot_v + tot_w <= eff_duration and tot_c <= eff_budget:
                break
            removable = [i for i, p in enumerate(ordered) if p["id"] not in req.locked_poi_ids]
            if not removable:
                break
            ordered.pop(removable[-1])
            day_poly, leg_dists, leg_mins, _ = await build_route(
                ordered, req.transport, origin=origin
            )

        poly_coords.extend(day_poly)
        time_slots = assign_time_slots(ordered)
        day_cost = 0
        day_visit = 0
        day_walk = sum(leg_mins)
        for idx, p in enumerate(ordered):
            if p["id"] not in app.state.poi_by_id:
                raise RuntimeError(f"Hallucinated POI blocked: {p['id']}")
            used_ids.add(p["id"])
            leg_mode, leg_cost = (
                ("origin", 0)
                if idx == 0
                else estimate_leg_mobility(ordered[idx - 1]["lat"], ordered[idx - 1]["lon"], p["lat"], p["lon"], req.transport)[:2]
            )
            entry_fee = int(p.get("price_min_mad_est", 0))
            v_min = int(p.get("visit_min", 45))
            day_visit += v_min
            day_cost += entry_fee + leg_cost
            story_info = app.state.heritage_stories.get(p["id"], {})
            stops_out.append(
                POIStop(
                    poi_id=p["id"],
                    name=p["name"],
                    name_ar=p.get("name_ar"),
                    category=p["category"],
                    section=p.get("section"),
                    zone=p["zone"],
                    lat=p["lat"],
                    lon=p["lon"],
                    address=p.get("address"),
                    visit_min=v_min,
                    entry_fee_mad=entry_fee,
                    price_min_mad_est=int(p.get("price_min_mad_est", 0)),
                    price_max_mad_est=int(p.get("price_max_mad_est", 0)),
                    price_is_estimated=bool(p.get("price_is_estimated", True)),
                    walk_from_prev_min=leg_mins[idx],
                    walk_from_prev_m=leg_dists[idx],
                    leg_transport=leg_mode,
                    leg_cost_mad=leg_cost,
                    source_confidence=str(p.get("sources", "osm")),
                    hours_verified=bool(p.get("hours_verified", False)),
                    opening_hours=p.get("opening_hours") or story_info.get("hours_note"),
                    why_this_stop=build_why_stop(p, intent.language_detected),
                    local_tip=app.state.local_tips.get(p["zone"]),
                    weather_warning=weather_warning_for_poi(p, weather),
                    audio_story=story_info.get("story_fr"),
                    planned_time_slot=time_slots[idx],
                    day=day_num,
                )
            )
        total_cost += day_cost
        if (day_visit + day_walk > eff_duration) or (day_cost > eff_budget):
            all_days_satisfied = False
        for w in day_warnings:
            if w not in all_warnings:
                all_warnings.append(w)

    if not stops_out:
        lang = req.language or "fr"
        msgs = {
            "fr": "Aucun itinéraire trouvé respectant strictement vos contraintes.",
            "en": "No itinerary found that strictly matches your constraints.",
            "ar": "لم يتم العثور على مسار يطابق قيودك بدقة.",
            "darija": "ما لقيناش مسار كيحترم الشروط ديالك بالضبط.",
        }
        suggestions = {
            "fr": "Élargissez la zone, augmentez la durée ou ajustez le budget.",
            "en": "Widen the area, increase the duration or adjust the budget.",
            "ar": "وسّع المنطقة أو زد المدة أو عدّل الميزانية.",
            "darija": "وسّع المنطقة ولا زيد المدة ولا عدّل الميزانية.",
        }
        msg = msgs.get(lang, msgs["fr"])
        suggestion = suggestions.get(lang, suggestions["fr"])
        _log_req(req_id, t0, provider, cache_hit, 0, False, "NO_RESULTS")
        return JSONResponse(
            ErrorResponse(
                code="NO_RESULTS",
                message=msg,
                suggestion=suggestion,
            ).model_dump(),
            status_code=404,
        )

    if any(s.weather_warning for s in stops_out):
        first_w = next(s.weather_warning for s in stops_out if s.weather_warning)
        all_warnings.append(f"Météo Casablanca : {first_w}")

    if mode_cfg.get("require_wheelchair") and not app.state.wheelchair_known:
        all_warnings.append(
            "Mode accessibilité : information fauteuil roulant non vérifiée dans le jeu de données ; étapes à confirmer."
        )

    total_visit = sum(s.visit_min for s in stops_out)
    total_walk = sum(s.walk_from_prev_min for s in stops_out)
    satisfied = all_days_satisfied
    warnings = all_warnings
    latency_ms = int((time.perf_counter() - t0) * 1000)

    resp = ItineraryResponse(
        itinerary_id=req_id,
        stops=stops_out,
        total_visit_min=total_visit,
        total_walk_min=total_walk,
        total_cost_mad=total_cost,
        polyline=encode_polyline(poly_coords),
        polyline_coords=poly_coords,
        warnings=warnings,
        constraint_satisfied=satisfied,
        latency_ms=latency_ms,
        llm_provider=provider,
        cache_hit=cache_hit,
    )

    if len(_ITINERARY_STORE) >= 500:
        _ITINERARY_STORE.pop(next(iter(_ITINERARY_STORE)))
    _ITINERARY_STORE[req_id] = resp

    _log_req(req_id, t0, provider, cache_hit, len(stops_out), satisfied, None)
    return resp


@app.post("/api/route", response_model=ItineraryResponse)
async def create_direct_route(req: DirectRouteRequest):
    """Compute a direct point-to-destination route from the user's position."""
    t0 = time.perf_counter()
    req_id = f"route_{uuid.uuid4().hex[:8]}"
    poi = app.state.poi_by_id.get(req.dest_id) if req.dest_id else None
    target = poi or {
        "id": req.dest_id or f"dest_{uuid.uuid4().hex[:6]}",
        "name": req.dest_name,
        "category": req.dest_category,
        "zone": req.dest_zone,
        "lat": req.dest_lat,
        "lon": req.dest_lon,
        "visit_min": 45,
        "price_min_mad_est": 0,
        "price_max_mad_est": 0,
        "price_is_estimated": True,
        "hours_verified": False,
        "sources": "user",
    }

    origin = (req.start_lat, req.start_lon)
    poly_coords, leg_dists, leg_mins, used_fallback = await build_route(
        [target], req.transport, origin=origin
    )
    walk_min = leg_mins[0] if leg_mins else 0
    walk_m = leg_dists[0] if leg_dists else 0
    leg_mode, leg_cost = estimate_leg_mobility(
        req.start_lat, req.start_lon, target["lat"], target["lon"], req.transport
    )[:2]
    entry_fee = int(target.get("price_min_mad_est", 0))
    v_min = int(target.get("visit_min", 45))
    story_info = app.state.heritage_stories.get(target["id"], {})
    lang = req.language or "fr"
    fallback_warning = {
        "fr": "Tracé routier estimé (fallback Haversine × 1.3).",
        "en": "Estimated road route (Haversine × 1.3 fallback).",
        "ar": "مسار طرقي تقديري (احتياطي Haversine × 1.3).",
        "darija": "طريق طرقي تقديري (احتياطي Haversine × 1.3).",
    }
    warnings = [fallback_warning[lang]] if used_fallback else []

    why_stops = {
        "fr": f"Itinéraire direct depuis votre position vers {target['name']} ({walk_min} min, {walk_m} m).",
        "en": f"Direct route from your position to {target['name']} ({walk_min} min, {walk_m} m).",
        "ar": f"مسار مباشر من موقعك إلى {target['name']} ({walk_min} دقائق، {walk_m} متر).",
        "darija": f"مسار مباشر من موقعك لي {target['name']} ({walk_min} دقيقة، {walk_m} متر).",
    }
    why_this_stop = why_stops.get(lang, why_stops["fr"])
    stop = POIStop(
        poi_id=target["id"],
        name=target["name"],
        name_ar=target.get("name_ar"),
        category=target.get("category", "attraction"),
        section=target.get("section"),
        zone=target.get("zone", "Casablanca"),
        lat=target["lat"],
        lon=target["lon"],
        address=target.get("address"),
        visit_min=v_min,
        entry_fee_mad=entry_fee,
        price_min_mad_est=entry_fee,
        price_max_mad_est=int(target.get("price_max_mad_est", entry_fee)),
        price_is_estimated=bool(target.get("price_is_estimated", True)),
        walk_from_prev_min=walk_min,
        walk_from_prev_m=walk_m,
        leg_transport=leg_mode,
        leg_cost_mad=leg_cost,
        source_confidence=target.get("sources", "user"),
        hours_verified=bool(target.get("hours_verified", False)),
        opening_hours=target.get("opening_hours"),
        why_this_stop=why_this_stop,
        local_tip=app.state.local_tips.get(target.get("zone", "Casablanca")),
        audio_story=story_info.get("story_fr"),
        day=1,
    )

    resp = ItineraryResponse(
        itinerary_id=req_id,
        stops=[stop],
        total_visit_min=v_min,
        total_walk_min=walk_min,
        total_cost_mad=entry_fee + leg_cost,
        polyline=encode_polyline(poly_coords),
        polyline_coords=poly_coords,
        warnings=warnings,
        constraint_satisfied=True,
        latency_ms=int((time.perf_counter() - t0) * 1000),
        llm_provider="direct_route",
        cache_hit=False,
    )
    if len(_ITINERARY_STORE) >= 500:
        _ITINERARY_STORE.pop(next(iter(_ITINERARY_STORE)))
    _ITINERARY_STORE[req_id] = resp
    return resp


def _log_req(req_id: str, t0: float, provider: str, cache_hit: bool, stops: int, ok: bool, err: str | None):
    log.info(
        json.dumps(
            {
                "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "request_id": req_id,
                "endpoint": "/api/itinerary",
                "latency_ms": int((time.perf_counter() - t0) * 1000),
                "llm_provider": provider,
                "cache_hit": cache_hit,
                "stops_returned": stops,
                "constraint_satisfied": ok,
                "error": err,
            }
        )
    )

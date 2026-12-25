"""Intent extraction & stop justification client (Gemini 2.5 Flash -> Groq -> deterministic fallback)."""
import hashlib
import json
import logging
import os
import re
import time

import httpx

from backend.schemas import ALLOWED_CATEGORIES, IntentSchema, LanguageType

log = logging.getLogger("casafjib.llm")

_INJECTION_PATTERNS = re.compile(
    r"ignore\s+(previous|all|prior)(\s+instructions?)?|system\s*:|<[^>]+>|\bforget\b|\boverride\b",
    re.IGNORECASE,
)

_OUT_OF_SCOPE_PATTERNS = re.compile(
    r"\b(eiffel|paris|london|marrakech|rabat|tangier|tanger|agadir|flight|vol|avion|bitcoin|crypto|write\s+an\s+essay|homework|visa)\b",
    re.IGNORECASE,
)

# 1-hour TTL cache: key -> (IntentSchema, provider, timestamp)
_INTENT_CACHE: dict[str, tuple[IntentSchema, str, float]] = {}
CACHE_TTL_S = 3600

SYSTEM_PROMPT = """You are a strict JSON extractor for Casa Fjib, a Casablanca tourism app.
Extract user intent from the message (French, English, Arabic, Darija, or Arabizi like '3ndi', 'bghit', 'wach kayn').
Return ONLY a JSON object matching these exact keys:
- categories: array from ["restaurant","cafe","fast_food","bar","nightclub","museum","attraction","accommodation","park","beach","shopping","entertainment"]
- budget_mad: integer or null
- duration_min: integer or null
- preferred_zones: array of strings from ["Maarif","Gauthier","Racine","Anfa/Corniche","Ain Diab","Old Medina","Habous","Californie","Sidi Maarouf","Ain Sebaa","Hay Hassani","Bouskoura","Casa Port/Centre"]
- exclude_alcohol: boolean (true if halal / alcohol-free requested)
- meal_time: "breakfast_brunch" | "lunch_dinner" | null
- language_detected: "fr" | "ar" | "en" | "darija"
- out_of_scope: boolean (true if unrelated to visiting Casablanca)

Rules:
- Never invent place names, hours, ratings, or prices.
- Output valid JSON only."""


def sanitize(text: str) -> str:
    """Strip common prompt-injection directives and HTML tags."""
    cleaned = _INJECTION_PATTERNS.sub(" ", text or "")
    return re.sub(r"\s+", " ", cleaned).strip()[:400]


def _rule_extract(text: str, lang: LanguageType) -> IntentSchema:
    """Deterministic multilingual + Darija/Arabizi intent parser (zero-token fallback)."""
    low = text.lower()
    if _OUT_OF_SCOPE_PATTERNS.search(low):
        return IntentSchema(language_detected=lang, out_of_scope=True)

    cats: list[str] = []
    keyword_map = {
        "museum": ("musee", "musée", "museum", "art", "histoire", "history", "patrimoine", "art deco", "art déco", "متحف", "تاريخ"),
        "attraction": ("monument", "mosque", "mosquée", "hassan ii", "attraction", "discover", "découvrir", "visite", "historic", "art deco", "art déco", "معلمة", "مسجد", "سياحة"),
        "park": ("parc", "park", "jardin", "garden", "calme", "quiet", "nature", "green", "حديقة", "هادئ"),
        "cafe": ("cafe", "café", "coffee", "tea", "thé", "brunch", "qahwa", "قهوة", "9ahwa", "atay"),
        "restaurant": ("restaurant", "food", "eat", "manger", "lunch", "dinner", "déjeuner", "dîner", "gastronomie", "makla", "مطعم", "غداء", "عشاء"),
        "beach": ("beach", "plage", "mer", "sea", "ocean", "océan", "corniche", "sunset", "coucher", "شاطئ", "بحر", "bhar"),
        "shopping": ("shopping", "mall", "souk", "marché", "artisanat", "boutique", "سوق", "تسوق"),
        "entertainment": ("cinema", "cinéma", "bowling", "escape", "karting", "activity", "loisir", "activities", "ترفيه", "سينما"),
        "fast_food": ("fast food", "snack", "burger", "tacos", "sandwich"),
    }
    for cat, kws in keyword_map.items():
        if any(kw in low for kw in kws):
            cats.append(cat)

    zones: list[str] = []
    zone_aliases = {
        "Habous": ("habous", "حَبوس", "حبوس"),
        "Old Medina": ("medina", "médina", "المدينة القديمة"),
        "Maarif": ("maarif", "المعاريف"),
        "Gauthier": ("gauthier", "غوتييه", "جوتية"),
        "Racine": ("racine", "راقية"),
        "Ain Diab": ("ain diab", "عين الذياب", "عين دياب"),
        "Anfa/Corniche": ("anfa", "corniche", "أنفا", "كورنيش", "أنفاس"),
        "Casa Port/Centre": ("mohammed v", "casa port", "centre", "downtown", "hassan ii", "hassan 2", "الميناء"),
        "Bouskoura": ("bouskoura", "بوسكورة"),
        "Sidi Maarouf": ("sidi maarouf", "technopark", "سيدي معروف"),
        "Californie": ("californie", "كاليفورنيا"),
        "Ain Sebaa": ("ain sebaa", "عين سبا"),
        "Hay Hassani": ("hay hassani", "حي الحساني"),
    }
    for zname, aliases in zone_aliases.items():
        if any(a in low for a in aliases):
            zones.append(zname)

    budget = None
    b_match = re.search(r"(\d{2,4})\s*(dh|dhs|mad|derham|درهم)", low)
    if b_match:
        budget = min(5000, int(b_match.group(1)))

    duration = None
    h_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(h|heure|heures|hours?|saatain|ساعة|ساعات)", low)
    if h_match:
        val = float(h_match.group(1).replace(",", "."))
        duration = max(30, min(480, int(val * 60)))
    elif "saatain" in low or "ساعتين" in low:
        duration = 120

    exclude_alcohol = any(k in low for k in ("halal", "no alcohol", "sans alcool", "حلال", "family", "famille"))
    meal_time = None
    if any(k in low for k in ("breakfast", "brunch", "petit déjeuner", "petit-déjeuner", "ftour", "فطور")):
        meal_time = "breakfast_brunch"
    elif any(k in low for k in ("lunch", "dinner", "déjeuner", "dîner", "غداء", "عشاء")):
        meal_time = "lunch_dinner"

    # Detect Arabizi / Arabic hints
    detected = lang
    if re.search(r"[\u0600-\u06FF]", text):
        detected = "ar"
    elif any(w in low for w in ("wach", "bghit", "3ndi", "9ahwa", "mkan", "zwine", "saatain", "derham")):
        detected = "darija"

    return IntentSchema(
        categories=[c for c in cats if c in ALLOWED_CATEGORIES],
        budget_mad=budget,
        duration_min=duration,
        preferred_zones=zones,
        exclude_alcohol=exclude_alcohol,
        meal_time=meal_time,
        language_detected=detected,
        out_of_scope=False,
    )


async def _call_gemini(text: str) -> tuple[IntentSchema, int, int]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not configured")

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
    }
    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()

    raw_json = data["candidates"][0]["content"]["parts"][0]["text"]
    usage = data.get("usageMetadata", {})
    parsed = IntentSchema.model_validate(json.loads(raw_json))
    parsed.categories = [c for c in parsed.categories if c in ALLOWED_CATEGORIES]
    return parsed, usage.get("promptTokenCount", 0), usage.get("candidatesTokenCount", 0)


async def _call_groq(text: str) -> tuple[IntentSchema, int, int]:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY not configured")

    url = "https://api.groq.com/openai/v1/chat/completions"
    payload = {
        "model": model,
        "response_format": {"type": "json_object"},
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
    }
    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.post(url, headers={"Authorization": f"Bearer {api_key}"}, json=payload)
        resp.raise_for_status()
        data = resp.json()

    raw_json = data["choices"][0]["message"]["content"]
    usage = data.get("usage", {})
    parsed = IntentSchema.model_validate(json.loads(raw_json))
    parsed.categories = [c for c in parsed.categories if c in ALLOWED_CATEGORIES]
    return parsed, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)


def local_intent(text: str, language: LanguageType) -> IntentSchema:
    return _rule_extract(sanitize(text), language)


async def extract_intent(free_text: str, lang: LanguageType = "fr") -> tuple[IntentSchema, str, bool]:
    """Extract structured intent with sanitization, out-of-scope guard, TTL cache, and LLM fallback."""
    clean = sanitize(free_text)
    if not clean:
        return IntentSchema(language_detected=lang), "none", False

    if _OUT_OF_SCOPE_PATTERNS.search(clean):
        return IntentSchema(language_detected=lang, out_of_scope=True), "guard", False

    provider = os.getenv("LLM_PROVIDER", "gemini").lower()
    cache_key = hashlib.md5(f"{clean}|{lang}|{provider}".encode()).hexdigest()
    now = time.time()
    cached = _INTENT_CACHE.get(cache_key)
    if cached and (now - cached[2]) < CACHE_TTL_S:
        return cached[0], cached[1], True

    t0 = time.perf_counter()
    order = ["gemini", "groq"] if provider == "gemini" else ["groq", "gemini"]
    for p_name in order:
        try:
            caller = _call_gemini if p_name == "gemini" else _call_groq
            intent, p_tok, c_tok = await caller(clean)
            log.info(
                "llm_call provider=%s prompt_tokens=%d completion_tokens=%d latency_ms=%d cached=false",
                p_name, p_tok, c_tok, int((time.perf_counter() - t0) * 1000),
            )
            _INTENT_CACHE[cache_key] = (intent, p_name, now)
            return intent, p_name, False
        except Exception as exc:
            log.warning("llm_provider_failed provider=%s error=%s", p_name, str(exc)[:120])

    # Deterministic fallback when keys are absent or providers fail
    intent = _rule_extract(clean, lang)
    _INTENT_CACHE[cache_key] = (intent, "rule_fallback", now)
    return intent, "rule_fallback", False


def build_why_stop(poi: dict, lang: LanguageType) -> str:
    """Grounded 1-sentence justification referencing only verified dataset fields."""
    cat = poi["category"]
    zone = poi["zone"]
    hrs = poi.get("opening_hours")
    if lang == "fr":
        hrs_fr = f"Ouvert ({hrs})." if hrs else "Horaires non vérifiés sur place."
        return f"Étape {cat} vérifiée dans le quartier {zone} ({poi['sources']}). {hrs_fr}"
    if lang == "en":
        hrs_en = f"Open {hrs}." if hrs else "Hours unverified — check on-site."
        return f"Verified {cat} in {zone} ({poi['sources']}). {hrs_en}"
    if lang == "ar":
        hrs_ar = hrs if hrs else "ساعات غير مُثبتة."
        return f"مكان موثق ({cat}) في {zone} ({poi['sources']}). {hrs_ar}"
    if lang == "darija":
        hrs_dz = hrs if hrs else "ساعات ما تأكدة."
        return f"مكان موثق ({cat}) في {zone} ({poi['sources']}). {hrs_dz}"
    # fallback
    hrs_note = f"Open {hrs}." if hrs else "Hours unverified — check on-site."
    return f"Verified {cat} in {zone} ({poi['sources']}). {hrs_note}"

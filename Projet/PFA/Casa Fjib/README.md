# Casa Fjib — Casablanca Smart Tourism & Itinerary Navigator

**PFA n°32** · **Binôme :** Boujrada Younes (Front-end, Carte & Data) · Maldani Mostafa (Back-end & Agent IA)

## Quick Start (Local)

```bash
# 1. Configure environment (optional API keys; deterministic fallbacks work without keys)
cp .env.example .env

# 2. Backend API (port 8000)
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload --port 8000

# 3. Frontend React + Leaflet PWA (port 5173)
cd frontend && npm install && npm run dev
```

Or with Docker Compose:
```bash
docker-compose up --build
```

## Architecture & Key Decisions
- **Dataset (`data/casablanca_places.json`)**: 4,946 verified POIs in Greater Casablanca (`[33.45, -7.75, 33.68, -7.45]`) merged from OpenStreetMap (ODbL) and Overture Maps (CDLA-Permissive v2.0), deduplicated at `<= 150m` & `similarity >= 0.82`.
- **Spatial & Semantic Retrieval (`backend/tools.py`)**: `scipy.spatial.cKDTree` spatial index + `paraphrase-multilingual-MiniLM-L12-v2` embeddings (`data/poi_vectors.npy`, shape `4946 x 384`) supporting French, English, Arabic, and Darija/Arabizi queries.
- **Intent vs Solver Split (`backend/llm_client.py` + `backend/solver.py`)**: Gemini 2.5 Flash (Groq Llama-3.3-70B fallback + deterministic rule fallback) extracts structured `IntentSchema` JSON only. A deterministic greedy orienteering solver guarantees time, budget, and diversity constraints (`max 1 restaurant`, `max 1 cafe`) followed by nearest-neighbour ordering.
- **Routing**: OpenRouteService (`foot-walking` / `driving-car`) -> public OSRM -> Haversine `x 1.3` fallback, with RATC Tram (7 MAD) and Petit Taxi leg cost estimates.
- **Guardrails**: Strict Pydantic `poi_id` validation ("zero invented POIs"), prompt-injection sanitizer, out-of-scope refusal, sliding-window IP rate limit (`20 req/min`), and zero server-side personal user storage (Law 09-08 safe by design).

## Evaluation (`eval/run_eval.py` — 30 Scenarios)
- **System A (Distance baseline)**: `16.7%` constraint satisfaction | `0.62` diversity | `17.6 ms` p95
- **System C (Greedy orienteering, no embeddings)**: `96.7%` constraint satisfaction | `0.60` diversity | `10.9 ms` p95
- **System D (Full semantic + greedy solver)**: `93.3%` constraint satisfaction | `0.61` diversity | `39.7 ms` p95 | **0 invented POIs**

## Known Data Limits
- Opening hours are missing for `97.8%` of POIs (`hours_verified=false` -> UI shows "Horaires à vérifier").
- Prices are category-level estimates (`price_is_estimated=true`) unless explicitly verified.
- Breakfast/Brunch & Lunch/Dinner sub-filters rely on conservative `meal_tags` inference. Events are limited to the dated, source-linked records in `data/events.json`.

## Grounded assistant and data QA

The `/api/assistant` endpoint accepts a keyword or natural-language place/event request. Hybrid BM25 plus local embedding retrieval reads the hashed release under `data/processed/`, while backend rules enforce dates, budgets, and known facts. Unsupported or low-confidence facts abstain with `Information not available in the dataset`. See [reports/audit.md](reports/audit.md), [reports/data_quality.md](reports/data_quality.md), and [reports/eval_summary.md](reports/eval_summary.md) for the audit, release diagnostics, and held-out measurements.

# Casa Fjib — Casablanca Smart Tourism & Itinerary Navigator

**PFA n°32** · **Binôme :** Boujrada Younes (Front-end, Carte & Data) · Maldani Mostafa (Back-end & Agent IA)

> **New here?** See **[`README_INSTALL.md`](README_INSTALL.md)** for a complete step-by-step installation and run guide (Windows, macOS/Linux, Docker, tests, troubleshooting).

## Quick Start (Local)

### One-click launcher (recommended, incl. laptop geolocation)

- **Windows:** double-click **`start.bat`**. On a laptop, if Windows location is off, double-click **`fix-location.bat`** once first (UAC) — `start.bat` warns you when it detects this.
- **macOS / Linux:** `chmod +x start.sh scripts/launch.sh && ./start.sh`

The launcher checks Python 3.11+ and Node.js 18+, creates `.venv` and installs dependencies on first run, copies `.env.example` → `.env`, starts the backend (port 8000) and frontend (port 5173, or the next free port), waits for both to answer, and opens **<http://localhost:5173/#planner>**. Logs go to `logs/`; **Ctrl+C** stops both servers. For precise geolocation on a laptop (Wi-Fi positioning, OS permission, expected accuracy, troubleshooting), see **[`docs/LAPTOP_QUICKSTART.md`](docs/LAPTOP_QUICKSTART.md)**.

### Manual start

```bash
# 1. Configure environment (optional API keys; deterministic fallbacks work without keys)
cp .env.example .env

# 2. Backend API (port 8000)
pip install -r backend/requirements.txt
python -m uvicorn backend.main:app --reload --port 8000
#   health check: http://127.0.0.1:8000/health (alias of /api/health)
#   embedding models warm up in the background after startup; set PRELOAD_MODELS=0 to skip

# 3. Frontend React + Leaflet PWA (port 5173)
cd frontend && npm install && npm run dev
```

Or with Docker Compose:
```bash
docker compose up --build
```

**Product demo video:** [`docs/demo/casa-fjib-demo.mp4`](docs/demo/casa-fjib-demo.mp4) (1 min 24 s, 1080p, French captions; storyboard and re-recording steps in [`docs/demo/README.md`](docs/demo/README.md)).

## Run on Another PC (from a fresh copy)

Full guide with Windows/macOS/Linux commands, phone/LAN access, offline notes and troubleshooting:
**[`docs/INSTALL.md`](docs/INSTALL.md)**. Laptop + geolocation setup: **[`docs/LAPTOP_QUICKSTART.md`](docs/LAPTOP_QUICKSTART.md)**. Short version: (or just run `start.bat` / `./start.sh` on the target PC, which does steps 2–3 automatically)

1. **Copy the project folder as-is** – keep `data/` (29 MB: catalog, vectors, events, processed assistant index). `frontend/node_modules/` (86 MB) can be skipped and reinstalled.
2. **Backend** – Python 3.11+ (3.12 in Docker, 3.14.7 on Windows tested), no GPU needed:
   ```powershell
   cd C:\path\to\PFA\PFA
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
   pip install -r backend\requirements.txt    # pulls PyTorch (~2–3 GB download)
   copy .env.example .env                     # optional: add GEMINI_API_KEY / GROQ_API_KEY / ORS_API_KEY
   python -m uvicorn backend.main:app --port 8000   # check http://127.0.0.1:8000/health
   ```
3. **Frontend** – Node.js 18+ (tested on 24.20), in a second terminal:
   ```powershell
   cd C:\path\to\PFA\PFA\frontend
   npm install
   npm run dev                            # open http://localhost:5173
   ```
4. **First start needs internet once** (Hugging Face downloads two embedding models: ~470 MB + ~90 MB; they warm up in the background – `/health` answers immediately). Afterwards it runs offline with lexical/rule fallbacks. No API keys are required: without `GEMINI_API_KEY`/`GROQ_API_KEY` intent extraction uses the deterministic rule fallback and the assistant degrades to BM25 + extractive answers.
5. **On a phone / another device on the same Wi-Fi:** `npm run dev -- --host 0.0.0.0`, then open `http://<PC-IP>:5173`. Browsers only allow geolocation on `localhost`/HTTPS, so over plain LAN HTTP "Créer un itinéraire" falls back to the zone centre with a notice; the itinerary is still generated.
6. **Precise location on a laptop/desktop ("📍 Utiliser ma position actuelle"):** needs the OS location service enabled (Windows: Settings → Privacy & security → Location → *Location services* + *Let desktop apps access your location*, or `fix-location.bat`) in addition to the browser's site permission, **and** a device that can locate itself via Wi-Fi or GPS. On a laptop with Wi-Fi on, expect `Position trouvée (±20–150 m)` after allowing the browser (+ Windows/macOS if asked). Without OS permission or on a wired desktop with neither Wi-Fi nor GPS, Chrome returns a coarse network fix (±5–50 km) or times out; the app shows the accuracy, draws the uncertainty circle and retries a coarse request. Laptop steps: [`docs/LAPTOP_QUICKSTART.md`](docs/LAPTOP_QUICKSTART.md); diagnosis and evidence: [`docs/GEOLOCATION_DIAGNOSTIC.md`](docs/GEOLOCATION_DIAGNOSTIC.md).
7. **Docker alternative:** `cp .env.example .env && docker compose up --build` → `http://localhost:5173`.
8. **Verify:** `python -m pytest -q` (64 tests), `cd frontend && npm test` (15 tests) and `python eval/run_eval.py`.

## Models Used

| Role | Model | Where | Notes |
|------|-------|-------|-------|
| Intent extraction (free text → structured constraints) and "why this stop" wording | **Google Gemini 2.5 Flash** (`GEMINI_MODEL`, default), fallback **Groq Llama 3.3 70B Versatile** (`GROQ_MODEL`), fallback **deterministic rules** | `backend/llm_client.py` | API keys optional; no key ⇒ rule fallback returns the same `IntentSchema` |
| Assistant natural-language wording (optional) | local Ollama **qwen2.5:0.5b** (`ASSISTANT_CHAT_MODEL`) | `backend/assistant.py` | used only if Ollama is running locally; otherwise grounded extractive catalog answers |
| POI semantic search embeddings | **`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`** (384-d, FR/EN/AR/Darija) | `backend/tools.py`, precomputed in `data/poi_vectors.npy` | downloaded on first start (~470 MB); can be disabled with `DISABLE_SEMANTIC_SEARCH=1` |
| Grounded assistant retrieval | **`sentence-transformers/all-MiniLM-L6-v2`** + BM25 | `src/model/knowledge.py`, index in `data/processed/` | hybrid dense + BM25; degrades to BM25 offline |
| Optional evidence-field selector | **`HuggingFaceTB/SmolLM2-135M-Instruct`** + LoRA adapter `artifacts/field-selector` | `src/model/train.py`, `src/model/runtime.py` | off unless `CASA_SELECTOR_ADAPTER` is set; not needed to run the app |
| Routing / weather / events (external data, not LLMs) | OpenRouteService or public OSRM, Open-Meteo, local cultural RSS | `backend/tools.py` | all have offline/Haversine fallbacks |

## Architecture & Key Decisions
- **Dataset (`data/casablanca_places.json`)**: 4,946 verified POIs in Greater Casablanca (`[33.45, -7.75, 33.68, -7.45]`) merged from OpenStreetMap (ODbL) and Overture Maps (CDLA-Permissive v2.0), deduplicated at `<= 150m` & `similarity >= 0.82`.
- **Spatial & Semantic Retrieval (`backend/tools.py`)**: `scipy.spatial.cKDTree` spatial index + `paraphrase-multilingual-MiniLM-L12-v2` embeddings (`data/poi_vectors.npy`, shape `4946 x 384`) supporting French, English, Arabic, and Darija/Arabizi queries.
- **Intent vs Solver Split (`backend/llm_client.py` + `backend/solver.py`)**: Gemini 2.5 Flash (Groq Llama-3.3-70B fallback + deterministic rule fallback) extracts structured `IntentSchema` JSON only. A deterministic greedy orienteering solver guarantees time, budget, and diversity constraints (`max 1 restaurant`, `max 1 cafe`) followed by nearest-neighbour ordering.
- **Routing**: OpenRouteService (`foot-walking` / `driving-car`) -> public OSRM -> Haversine `x 1.3` fallback, with RATC Tram (7 MAD) and Petit Taxi leg cost estimates.
- **Guardrails**: Strict Pydantic `poi_id` validation ("zero invented POIs"), prompt-injection sanitizer, out-of-scope refusal, sliding-window IP rate limit (`20 req/min`), and zero server-side personal user storage (Law 09-08 safe by design).

## Evaluation (`eval/run_eval.py` — 30 Scenarios)
- **System A (Distance baseline)**: `16.7%` constraint satisfaction | `0.62` diversity | `4.8 ms` p95
- **System C (Greedy orienteering, no embeddings)**: `100.0%` constraint satisfaction | `0.62` diversity | `21.9 ms` p95
- **System D (Full semantic + greedy solver)**: `100.0%` constraint satisfaction | `0.64` diversity | `57.7 ms` p95 | **0 invented POIs**

## Known Data Limits
- Opening hours are missing for `97.8%` of POIs (`hours_verified=false` -> UI shows "Horaires à vérifier").
- Prices are category-level estimates (`price_is_estimated=true`) unless explicitly verified.
- Breakfast/Brunch & Lunch/Dinner sub-filters rely on conservative `meal_tags` inference. Events are limited to the dated, source-linked records in `data/events.json`.

## Grounded assistant and data QA

The `/api/assistant` endpoint accepts a keyword or natural-language place/event request. Hybrid BM25 plus local embedding retrieval reads the hashed release under `data/processed/`, while backend rules enforce dates, budgets, and known facts. Unsupported or low-confidence facts abstain with `Information not available in the dataset`. See [reports/audit.md](reports/audit.md), [reports/data_quality.md](reports/data_quality.md), and [reports/eval_summary.md](reports/eval_summary.md) for the audit, release diagnostics, and held-out measurements.

# Running Casa Fjib on another PC

Casa Fjib is a two-part app:

| Part | Tech | Dev URL | Needs |
|------|------|---------|-------|
| **Backend** (`backend/`) | FastAPI + uvicorn, Python | `http://127.0.0.1:8000` | Python 3.11–3.14, `data/` folder |
| **Frontend** (`frontend/`) | React 18 + Vite 5 + Leaflet | `http://localhost:5173` | Node.js 18+ (tested on 24.x) |

No GPU and no paid API keys are required: intent extraction falls back to deterministic rules, and
answers/embeddings use local models (downloaded automatically on first start – see §7).

> **Shortcut (Windows / macOS / Linux):** `start.bat` or `./start.sh` performs the checks, `.venv` creation, dependency installation, `.env` copy, starts both servers and opens <http://localhost:5173/#planner>. On a laptop, run `fix-location.bat` once if Windows location is off. Full laptop + geolocation guide: [`LAPTOP_QUICKSTART.md`](LAPTOP_QUICKSTART.md).

---

## 1. What to copy to the other PC

Copy the **whole project folder** (≈ 161 MB with `frontend/node_modules`, ≈ 75 MB without), then on the
new machine delete nothing except what is listed below. You can skip:

- `frontend/node_modules/` (86 MB – recreated by `npm install`)
- `frontend/dist/` (recreated by `npm run build`)
- `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `.venv/`

You **must** keep (these are the app's data and are not downloaded from anywhere):

- `data/` – 29 MB: `casablanca_places.json`, `poi_vectors.npy`, `events.json`, `transit_stops.json`,
  `trails.json`, `heritage_stories.json`, `local_tips.json`, and `data/processed/` (grounded assistant index,
  pointer in `data/processed/CURRENT`)
- `backend/`, `src/` – API and model code
- `frontend/` – UI (including `public/` PWA files)
- `.env.example` (optional `.env` – it only holds optional API keys, no secrets are required)

If the folder was shared as a zip/git export, make sure `data/` and `frontend/public/` survived – some
`.gitignore`/`.dockerignore` templates drop `*.json`.

## 2. Install Python dependencies (backend)

Requires **Python 3.11 or newer** (3.11–3.13 recommended; tested on 3.12 in Docker and 3.14.7 on Windows).

**Windows (PowerShell):**

```powershell
cd C:\path\to\PFA\PFA
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r backend\requirements.txt
```

**macOS / Linux:**

```bash
cd /path/to/PFA/PFA
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r backend/requirements.txt
```

Notes:
- `sentence-transformers` pulls PyTorch (≈ 2–3 GB download). If you want the CPU-only wheel:
  `pip install torch --index-url https://download.pytorch.org/whl/cpu` **before** the requirements line.
- `src/model/requirements.txt` (`peft`, `accelerate`, `transformers`, `openpyxl`, `ruff`) is only needed
  to retrain/evaluate the optional LoRA field selector – not to run the app.

## 3. Configure (optional)

```powershell
copy .env.example .env      # macOS/Linux: cp .env.example .env
```

Everything works with empty keys. Filling `.env` enables the nicer LLM wording:

| Variable | Default | Effect |
|----------|---------|--------|
| `GEMINI_API_KEY`, `GEMINI_MODEL` | *(empty)*, `gemini-2.5-flash` | Primary intent extraction LLM (free tier key from Google AI Studio) |
| `GROQ_API_KEY`, `GROQ_MODEL` | *(empty)*, `llama-3.3-70b-versatile` | Secondary LLM fallback (free tier key from Groq) |
| `LLM_PROVIDER` | `gemini` | Which provider is tried first |
| `ORS_API_KEY` | *(empty)* | OpenRouteService for real walking/driving routes (otherwise public OSRM, then straight-line estimate) |
| `ALLOWED_ORIGINS` | `*` | CORS allow-list, comma separated |
| `DISABLE_SEMANTIC_SEARCH` | `0` | `1` = skip embeddings, lexical ranking only |
| `DISABLE_PUBLIC_OSRM` | `0` | `1` = never call the public OSRM demo server |
| `PRELOAD_MODELS` | `1` | `0` = don't warm up models in the background at startup |
| `ASSISTANT_CHAT_MODEL` / `OLLAMA_BASE_URL` | `qwen2.5:0.5b` / `http://127.0.0.1:11434` | Optional local Ollama model for assistant wording; ignored if Ollama is not running |

## 4. Start the backend

Run from the **repo root** (`PFA/PFA`), so `backend` and `data/` resolve:

```powershell
python -m uvicorn backend.main:app --port 8000
```

Wait for `Uvicorn running on http://127.0.0.1:8000` and check:

```powershell
curl.exe http://127.0.0.1:8000/health
# {"status":"ok","pois_loaded":4946,"vectors_loaded":true,"uptime_s":...}
```

(`--reload` is handy while editing code; not needed for a demo.)

## 5. Start the frontend

Open a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Then open **http://localhost:5173**. Vite proxies `/api` to `http://127.0.0.1:8000`
(`frontend/vite.config.js`). For a production build instead of the dev server:

```powershell
npm run build
npm run preview     # http://localhost:4173
```

If the backend runs on another port, change the proxy target in `frontend/vite.config.js`, or set
`VITE_API_URL=http://127.0.0.1:<port>` before `npm run build` (then add the frontend origin to
`ALLOWED_ORIGINS`).

## 6. Run with Docker instead (one command)

```bash
cp .env.example .env
docker compose up --build
```

- Frontend: `http://localhost:5173` (nginx on port 80 inside the container, proxies `/api/` to `backend:8000`)
- Requires Docker Desktop / Docker Engine + Compose. The `./data` folder is mounted into the backend container.

## 7. First start: what gets downloaded

On the very first run the backend downloads two small embedding models from Hugging Face into the user
cache (`~/.cache/huggingface`, `%USERPROFILE%\.cache\huggingface`):

| Model | Size | Used for |
|-------|------|----------|
| `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | ≈ 470 MB | Semantic search over the 4,946 POIs (queries vs `data/poi_vectors.npy`) |
| `sentence-transformers/all-MiniLM-L6-v2` | ≈ 90 MB | Grounded assistant retrieval (catalog index) |

The download happens in a **background thread** – `/health` answers immediately and the app still works
while models are loading (lexical/BM25 fallback). If the target PC has no internet, the app keeps working
with lexical search + rule-based intent; the logs show `assistant_warmup_skipped` / `dense_retrieval_unavailable`.

To copy the cache from a machine that already has it, copy `~/.cache/huggingface/hub/` to the same path
on the new PC (optional, saves the download).

## 8. Access from another device on the same Wi-Fi (e.g. phone)

```powershell
cd frontend
npm run dev -- --host 0.0.0.0
```

Then open `http://<PC-IP>:5173` (allow Node.js through the Windows firewall; find the IP with `ipconfig`).
The backend stays on `127.0.0.1:8000` because the Vite proxy runs on the PC itself.

**Geolocation caveat:** browsers only allow `navigator.geolocation` on `https://` or `localhost`. Over plain
`http://<PC-IP>:5173` the browser refuses without asking, the app shows `Localisation indisponible sur cette adresse…`, and **"Créer un itinéraire"** falls back to the zone centroid / Casablanca city centre – the itinerary is still generated. For real phone geolocation either demo on the laptop (`http://localhost:5173`) or put the built frontend behind HTTPS (e.g. any reverse proxy / tunnel). For USB port forwarding or a laptop checklist, see [`LAPTOP_QUICKSTART.md`](LAPTOP_QUICKSTART.md).

## 9. Verify the installation

```powershell
python -m pytest -q          # 63 tests, ~10 s
python eval/run_eval.py      # writes eval/results.csv (120 rows), prints A/B/C/D metrics
cd frontend; npm test        # 15 frontend unit tests (geolocation helper)
```

## 10. Troubleshooting

| Symptom | Fix |
|---------|-----|
| `ModuleNotFoundError: No module named 'backend'` | Start uvicorn from the repo root (`PFA/PFA`), not from `backend/`; for pytest the root is set in `pyproject.toml`. |
| `[Errno 10048] address already in use` on 8000 | Another server is using the port: run `start.bat -BackendPort 8010` / `BACKEND_PORT=8010 ./start.sh` (the launcher passes the proxy target to Vite), or run uvicorn on another port and set `PFA_API_URL=http://127.0.0.1:<port>` before `npm run dev`. |
| `pip install` fails building a wheel on Python 3.14 | Use Python 3.12/3.13 in the venv (`py -3.12 -m venv .venv`); everything is tested there. |
| First request slow / `Batches: 100%` progress bars | Hugging Face model is still downloading/warming; wait for the background warmup or set `PRELOAD_MODELS=0` to skip warming. |
| `docker compose` complains about `.env` | `cp .env.example .env` first. |
| Frontend shows "Serveur API indisponible" | Backend not running on port 8000, or it is on another port – adjust `frontend/vite.config.js` proxy. |
| Geolocation never prompts | Page opened via LAN IP over HTTP (see §8) or permission denied earlier in the browser site settings; on `localhost` it prompts normally. The app now shows an explicit notice for insecure addresses (`http://<LAN-IP>`) and for denied/unsupported browsers. |
| “Utiliser ma position actuelle” seems to do nothing, or position is approximate (±5 km) | Windows/macOS location services are off (or desktop-app access is denied), or Wi-Fi is disabled / the device has no Wi-Fi/GPS radio, so Chrome falls back to a coarse network fix. The app shows “Position approximative (±X km)” and an uncertainty circle; on Windows run `fix-location.bat` (UAC) or enable Settings → Privacy & security → Location → *Location services* + *Let desktop apps access your location*, keep Wi-Fi on, then allow location for the site. If those are already on (e.g. a wired desktop with no Wi-Fi/GPS), the OS only has an IP-based ±5 km fix — pick a quartier or click the map for an exact start point. Laptop guide: [`LAPTOP_QUICKSTART.md`](LAPTOP_QUICKSTART.md); full diagnosis: [`GEOLOCATION_DIAGNOSTIC.md`](GEOLOCATION_DIAGNOSTIC.md). |
| Empty/slow assistant answers offline | Expected: BM25 + rules only. Provide `GEMINI_API_KEY` (or start Ollama) for natural-language wording. |

## 11. Optional developer tasks

- Rebuild POI vectors after changing the dataset: `python scripts/build_vectors.py` (needs the multilingual embedding model).
- Re-record the demo video: `scripts/demo-recorder.mjs` (see `docs/demo/README.md`).
- Retrain/evaluate the field selector: `python -m src.model.train --help`, `python -m src.model.evaluate` (needs `src/model/requirements.txt`).

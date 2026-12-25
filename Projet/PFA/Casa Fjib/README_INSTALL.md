# Casa Fjib — Installation & Run Guide

Casa Fjib has two parts:

| Part | Technology | Default URL |
|------|------------|-------------|
| Backend API | Python 3.11+ · FastAPI · Uvicorn | `http://127.0.0.1:8000` |
| Frontend (PWA) | Node.js 18+ · React 18 · Vite 5 · Leaflet | `http://localhost:5173` |

No GPU, database, or paid API keys are required. Without API keys the backend uses its local rule-based intent parser, local embedding/BM25 retrieval, and grounded catalog answers.

---

## 1. Requirements

- **Python 3.11 or newer** (Python 3.12 or 3.13 recommended; tested here with Python 3.12.0)
- **Node.js 18 or newer** with npm (tested here with Node.js 24.11.0 / npm 11.19.0)
- **Internet access on first backend start** to download two Hugging Face embedding models (~560 MB total). After that the app can run offline with lexical/rule fallbacks.
- Allow roughly 3–4 GB of disk space for Python dependencies (PyTorch) and model downloads.
- Optional: **Docker Desktop / Docker Engine + Compose** for the Docker setup.

Keep the `data/` folder intact — it contains the POI catalog, precomputed vectors, events, trails, and the processed assistant index. Do not run `scripts/enrich_dataset.py` just to start the app.

---

## 2. Option A — One-click launcher (recommended)

The launcher checks Python 3.11+ and Node.js 18+, creates `.venv`, installs backend and frontend dependencies, copies `.env.example` to `.env` if needed, starts both servers, waits for them to answer, and opens `http://localhost:5173/#planner`.

### Windows

Double-click **`start.bat`** in the project root.

Optionally from PowerShell:

```powershell
.\start.bat
# Custom ports:
.\start.bat -BackendPort 8010 -FrontendPort 5174
# Do not open a browser:
.\start.bat -NoBrowser
```

On a laptop, if Windows location services are disabled and you want precise geolocation, run **`fix-location.bat`** once (requires UAC / administrator approval).

### macOS / Linux

```bash
chmod +x start.sh scripts/launch.sh
./start.sh
# Optional flags:
./start.sh --no-browser --backend-port=8010 --frontend-port=5174
```

Logs are written to `logs/backend.log` and `logs/frontend.log`. Press **Ctrl+C** in the launcher window to stop both servers. If port 5173 is busy, the launcher automatically picks the next free frontend port (the printed URL shows the actual port).

---

## 3. Option B — Manual installation and run (step by step)

Run all commands from the **project root** (the folder containing `backend/`, `frontend/`, and `data/`).

### Step 1 — Configure environment (optional keys)

**Windows (PowerShell / cmd):**

```powershell
copy .env.example .env
```

**macOS / Linux:**

```bash
cp .env.example .env
```

You can leave all keys empty. To enable hosted LLM wording, optionally fill `GEMINI_API_KEY` (primary) and/or `GROQ_API_KEY` (fallback) later in `.env`. See the environment variables table below.

### Step 2 — Backend (Terminal 1)

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r backend\requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

If PowerShell blocks script activation, skip activation and call the virtualenv Python directly:

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

CPU-only PyTorch (optional, smaller download) — install this **before** the requirements line:

```powershell
pip install torch --index-url https://download.pytorch.org/whl/cpu
```

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r backend/requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Verify the backend is up:

```powershell
curl.exe http://127.0.0.1:8000/health
# Expected shape:
# {"status":"ok","pois_loaded":4946,"vectors_loaded":true,"uptime_s":...}
```

`/api/health` is an alias of `/health`.

Notes:
- The first startup downloads embedding models in a background thread. The API answers immediately; until warmup completes, semantic search uses lexical/BM25 fallbacks. To skip warmup, set `PRELOAD_MODELS=0` in `.env`.
- To run without downloading embedding models at all, set `DISABLE_SEMANTIC_SEARCH=1` in `.env`.
- Use `--reload` on Uvicorn only while developing backend code.

### Step 3 — Frontend (Terminal 2)

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173**.

The Vite dev server proxies `/api` to `http://127.0.0.1:8000` by default. If the backend runs on another port, set `PFA_API_URL` before starting Vite:

```powershell
# Windows PowerShell
$env:PFA_API_URL = 'http://127.0.0.1:8010'
npm run dev
```

```bash
# macOS / Linux
PFA_API_URL=http://127.0.0.1:8010 npm run dev
```

### Step 4 — Production build / local preview (optional)

```bash
cd frontend
npm run build
npm run preview
```

Open **http://localhost:4173**. The preview server proxies `/api` to the backend configured in `frontend/vite.config.js` (default `http://127.0.0.1:8000`).

- The PWA service worker (`frontend/public/sw.js`) is registered **only in production** (built app). In dev mode, any old service worker is unregistered and `casafjib` caches are cleared automatically on page load.
- For a real deployment, serve `frontend/dist/` with a reverse proxy that forwards `/api/` to the backend (see `frontend/nginx.conf` for an example) and set `VITE_API_URL` at build time only if the API is on a different origin.

---

## 4. Option C — Docker Compose

From the project root:

```bash
cp .env.example .env    # PowerShell: copy .env.example .env
docker compose up --build
```

- Frontend: **http://localhost:5173** (nginx serves the built frontend and proxies `/api/` to the backend container)
- Backend API: **http://localhost:8000**
- `./data` is mounted into the backend container.
- Stop with **Ctrl+C**, or run `docker compose down`.
- Ports 8000 and 5173 must be free on the host.

---

## 5. Environment variables (`.env`)

Start from `.env.example`. Everything works with empty keys.

| Variable | Default | Purpose |
|----------|---------|---------|
| `LLM_PROVIDER` | `gemini` | Which hosted LLM is tried first (`gemini` then Groq fallback, or reverse) |
| `GEMINI_API_KEY` | *(empty)* | Google Gemini API key; enables primary intent extraction / stop justification |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model name |
| `GROQ_API_KEY` | *(empty)* | Groq API key; enables fallback LLM |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | Groq model name |
| `ORS_API_KEY` | *(empty)* | OpenRouteService key for real walking/driving routes; otherwise public OSRM then straight-line estimate |
| `ALLOWED_ORIGINS` | `*` | CORS allow-list, comma separated |
| `EMBEDDING_MODEL` | `paraphrase-multilingual-MiniLM-L12-v2` | Semantic POI embedding model |
| `DISABLE_SEMANTIC_SEARCH` | `0` | `1` = disable embeddings, use lexical ranking only |
| `DISABLE_PUBLIC_OSRM` | `0` | `1` = never call the public OSRM demo server |
| `PRELOAD_MODELS` | `1` | `0` = skip background model warmup at startup |
| `ASSISTANT_CHAT_MODEL` | `qwen2.5:0.5b` | Optional local Ollama model for assistant wording |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Optional Ollama server URL; ignored if Ollama is not running |

With no `GEMINI_API_KEY` / `GROQ_API_KEY`, intent extraction uses the deterministic rule fallback and the assistant returns grounded extractive catalog answers — the app remains fully functional.

---

## 6. Verify the installation

1. **Backend health**

   ```powershell
   curl.exe http://127.0.0.1:8000/health
   ```

   Expect `"status":"ok"`, `"pois_loaded":4946`, `"vectors_loaded":true`.

2. **Frontend**

   Open `http://localhost:5173` and confirm the Home page renders (in French by default, with the language selector for FR / EN / AR / Darija). Opening http://localhost:5173/#planner should show the planner and map.

3. **Automated tests**

   ```powershell
   # From the project root (Windows)
   .\.venv\Scripts\python.exe -m pytest backend\tests tests -q
   # Expected: 64 passed
   ```

   ```bash
   # macOS / Linux (with .venv active)
   python -m pytest backend/tests tests -q
   ```

   ```bash
   cd frontend
   npm test
   # Expected: 15 passed
   ```

   Optional evaluation run:

   ```bash
   python eval/run_eval.py
   ```

---

## 7. Access from a phone / another device on the same Wi-Fi

```bash
cd frontend
npm run dev -- --host 0.0.0.0
```

Then open `http://<PC-IP>:5173` from the phone (allow Node.js through the firewall; find the IP with `ipconfig` / `ifconfig`). Keep the backend on `127.0.0.1:8000`; Vite proxies `/api` on the PC.

**Geolocation note:** browsers only allow precise geolocation on `https://` or `http://localhost`. Over `http://<PC-IP>:5173` the browser blocks geolocation and the planner falls back to the selected zone centre — the itinerary still works. Use `http://localhost:5173` on the laptop for real geolocation. See `docs/LAPTOP_QUICKSTART.md` and `docs/GEOLOCATION_DIAGNOSTIC.md`.

---

## 8. Troubleshooting

| Problem | Fix |
|---------|-----|
| `ModuleNotFoundError: No module named 'backend'` | Start Uvicorn from the project root (the folder containing `backend/`), not from inside `backend/`. |
| Port 8000 already in use | Use `start.bat -BackendPort 8010` (or `BACKEND_PORT=8010 ./start.sh`), or run `python -m uvicorn backend.main:app --port 8010` and start the frontend with `PFA_API_URL=http://127.0.0.1:8010`. |
| Port 5173 already in use | The launcher picks the next free port automatically. Manually: `npm run dev -- --port 5174`. |
| Frontend shows "Serveur API indisponible" / "API server unavailable" | The backend is not running on port 8000 or the Vite proxy target is wrong. Check `http://127.0.0.1:8000/health` and `frontend/vite.config.js` / `PFA_API_URL`. |
| Blank page or stale UI | Use the dev server (`http://localhost:5173`), then reload once: in dev mode the app unregisters old service workers and clears `casafjib` caches. For a production preview, rebuild (`npm run build`) and reload. |
| First request slow / long download | Embedding models are downloading/warming in the background. Wait, or set `PRELOAD_MODELS=0` and `DISABLE_SEMANTIC_SEARCH=1` in `.env` to run fully offline with lexical/rule fallbacks. |
| `pip install` fails building a wheel | Use Python 3.12 or 3.13 in the virtualenv (e.g. `py -3.12 -m venv .venv`). |
| PowerShell refuses to run `Activate.ps1` | Skip activation and use `.\.venv\Scripts\python.exe -m ...` directly, or run `Set-ExecutionPolicy -Scope Process Bypass` for the current window. |
| Geolocation does not prompt or is very approximate | Ensure the site is opened at `http://localhost:5173` (not a LAN IP) and Windows/macOS location services are enabled. On Windows, `fix-location.bat` enables location services. A wired desktop without Wi-Fi/GPS may only get a coarse network fix — pick a zone or click the map to set the start point. |
| Assistant replies are basic / no natural-language wording | Expected without API keys. Add `GEMINI_API_KEY` and/or `GROQ_API_KEY` in `.env`, or run a local Ollama server with `qwen2.5:0.5b`. |
| `docker compose` complains about `.env` | Run `cp .env.example .env` (PowerShell: `copy .env.example .env`) first. |

---

## 9. Project layout

```text
.
├── backend/              FastAPI app, assistant, solver, LLM client, tests
├── frontend/             React + Vite PWA (src/, public/sw.js, tests/)
│   ├── vite.config.js    Dev/preview proxy to backend (PFA_API_URL)
│   └── dist/             Production build output (created by npm run build)
├── src/model/            Retrieval, QA, optional field-selector code
├── data/                 POI catalog, vectors, events, trails, processed index
├── scripts/              Launchers and data utilities
├── docs/                 Detailed docs (INSTALL, LAPTOP_QUICKSTART, ...)
├── start.bat / start.sh  One-click launchers
├── fix-location.bat      Enables Windows location services (laptop geolocation)
├── .env.example          Environment template
└── README.md             Project overview
```

---

## 10. More documentation

- `README.md` — project overview, architecture, models, evaluation
- `docs/INSTALL.md` — longer installation notes, model downloads, LAN access
- `docs/LAPTOP_QUICKSTART.md` — laptop geolocation setup
- `docs/GEOLOCATION_DIAGNOSTIC.md` — detailed geolocation troubleshooting
- `README_DATASET.md` — dataset notes

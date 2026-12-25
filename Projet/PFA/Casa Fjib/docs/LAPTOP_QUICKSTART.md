# Laptop quick start — run Casa Fjib with precise location

This guide is for running the project **on a laptop** and getting **“📍 Utiliser ma position actuelle”** to work with the laptop's real position (Wi-Fi or GPS) instead of a city-level IP approximation.

> **Why a laptop works where the wired desktop didn't:** a laptop has a Wi-Fi radio. Windows/macOS can scan nearby Wi-Fi networks (and GPS if present) to locate the PC within roughly **20–150 m** (Wi-Fi) or **5–20 m** (GPS). The wired desktop used for debugging had only Ethernet — no Wi-Fi or GPS — so Windows could only return an IP fix of **±5 km**. See [`GEOLOCATION_DIAGNOSTIC.md`](GEOLOCATION_DIAGNOSTIC.md).

---

## 1. What you need once

| Tool | Version | Download |
|------|---------|----------|
| Python | 3.11+ (3.12/3.13 recommended) | <https://www.python.org/downloads/> — on Windows tick **Add python.exe to PATH** |
| Node.js | 18+ LTS | <https://nodejs.org/> |
| Internet | first start only | `pip`/`npm` installs + two Hugging Face embedding models (~560 MB, downloaded automatically) |
| Wi-Fi | enabled on the laptop | not airplane mode; even when plugged into Ethernet, keep Wi-Fi on |

No API keys are required — copy `.env.example` → `.env` (the launcher does it) or leave the keys empty; deterministic fallbacks run the app.

---

## 2. Start the app (one click)

### Windows

1. **(One-time, if Windows location is off)** double-click **`fix-location.bat`** and accept the **UAC** prompt. It enables *Location services* + *Let desktop apps access your location* and restarts the Geolocation Service (`lfsvc`).
   - `start.bat` also checks this each launch and prints `[!] Localisation Windows desactivee...` with the same advice if needed.
   - Manual alternative: **Settings → Privacy & security → Location** → turn on **Location services**, **Let apps access your location**, and **Let desktop apps access your location**.
2. Double-click **`start.bat`**.
   - First run creates `.venv`, installs Python + Node dependencies (PyTorch is a 2–3 GB download — be patient), copies `.env.example` → `.env`, starts the backend and frontend, and opens **<http://localhost:5173/#planner>**.
   - Later runs reuse the environment and start in a few seconds.
   - Keep the console window open while using the app; **Ctrl+C** stops both servers.

### macOS / Linux

```bash
chmod +x start.sh scripts/launch.sh     # once
./start.sh
```

- **macOS:** keep Wi-Fi on. The first location request triggers a system prompt; allow your browser under **System Settings → Privacy & Security → Location Services**.
- **Linux:** make sure the system location service (GeoClue) is enabled, and keep Wi-Fi on.

### What the launcher does

- Checks Python 3.11+ and Node.js 18+; installs dependencies only when `backend/requirements.txt` or `frontend/package-lock.json` changed.
- Reuses an already running Casa Fjib backend/frontend if present; picks the next free port if another program uses `5173`.
- Moves the backend if needed: `start.bat -BackendPort 8010` or `BACKEND_PORT=8010 ./start.sh` (the Vite proxy target follows via `PFA_API_URL`).
- Writes server logs to `logs/backend.log` and `logs/frontend.log`.
- Opens the planner at **`http://localhost:5173/#planner`** — a **secure context**, required by browsers for geolocation.

Dry run without opening a browser: `start.bat -NoBrowser` / `./start.sh --no-browser`.

---

## 3. Allow location and test

1. In the planner, click **“📍 Utiliser ma position actuelle”**.
2. A notice appears: `📍 Localisation en cours… autorisez l’accès à votre position dans le navigateur (et Windows/macOS si demandé).`
3. Allow the browser prompt. **Chrome 144+ on Windows asks twice:** once in Chrome for the site, and once via the Windows system dialog — choose **Allow** both times.
4. Expected result on a Wi-Fi laptop:

   - Notice directly under the button: **`📍 Position trouvée (±X m). Point de départ mis à jour.`**
   - A small dashed accuracy circle around your position; the map centres on it.
   - The start point (`origin`) is now your position — generate an itinerary and it starts from there.

| Source available to the OS | Typical accuracy | Notice |
|---|---|---|
| GPS (some laptops/tablets) | ±5–20 m | `Position trouvée (±15 m)` |
| Wi-Fi positioning (typical laptop, Wi-Fi on) | ±20–150 m | `Position trouvée (±60 m)` |
| IP fallback only (no Wi-Fi/GPS, or Wi-Fi off) | ±5–50 km | `Position approximative (±5 km) …` |

The first Wi-Fi fix can take a few seconds while Windows/macOS scans nearby networks; the app waits up to 15 s for a precise fix before trying a coarse fallback.

---

## 4. Troubleshooting on a laptop

| Symptom | Fix |
|---------|-----|
| `Position approximative (±5 km)` | The browser got an IP fix, not Wi-Fi/GPS. Check, in order: (1) Windows location on — run `fix-location.bat` or Settings → Location; (2) **Wi-Fi enabled** (not airplane mode); on macOS/Linux allow the browser in Location Services; (3) site permission allowed (padlock icon → Location → Allow, reload); (4) if the laptop has no Wi-Fi adapter (desktop/USB Ethernet only), ±5 km is the hardware limit. A VPN can also move an IP fix. |
| `Localisation indisponible sur cette adresse…` | The page is not a secure context. Browsers allow geolocation only on `https://` or `http://localhost`. Open the app **on the laptop** with the launcher (`http://localhost:5173/#planner`) or serve it over HTTPS — `http://<LAN-IP>:5173` is blocked. |
| `Localisation refusée par le navigateur…` | Site permission was denied. Click the padlock/settings icon in the address bar → Location → Allow, reload, click again. |
| `Position indisponible…` after ~25 s | OS location is off or no source answered. Run `fix-location.bat` (Windows), check Location Services (macOS), keep Wi-Fi on. Meanwhile pick a quartier or click the map. |
| Nothing seems to happen | The notice under the button always explains the current state (progress, precise, approximate, denied, insecure, unavailable). If you still see nothing, check the browser console and `logs/frontend.log`. |
| Windows launcher shows `Aucun adaptateur Wi-Fi detecte` | The PC has no Wi-Fi radio (like the wired desktop used for diagnosis): only IP positioning (±5 km) is possible regardless of settings. Use quartier/map click or a Wi-Fi laptop/phone. |
| Windows location toggle greyed out | A policy blocks it: check `HKLM\SOFTWARE\Policies\Microsoft\Windows\LocationAndSensors\DisableLocation`; an administrator must clear it. |

**Fallback that always works:** choose a **quartier** in the dropdown or **click on the map** to set an exact start point. The approximate notice and circle clear immediately.

---

## 5. Using a phone on the same Wi-Fi

`http://<PC-IP>:5173` is **not** a secure context, so phone geolocation is blocked there. To test phone GPS:

- **USB port forwarding:** connect the phone, open `chrome://inspect` on the laptop → **Port forwarding** → map `5173` → `localhost:5173`, then open `http://localhost:5173` on the phone; or
- serve the app behind **HTTPS** (reverse proxy/tunnel).

For a demo on the laptop itself, `http://localhost:5173` is already a secure context.

---

## 6. Verify the project

```powershell
# from the project root, with the venv active or using .venv\Scripts\python.exe
python -m pytest -q                 # 63 backend tests
cd frontend
npm test                            # 15 frontend tests (geolocation helper)
npm run build                       # production build check
```

If tests and the planner notice both work, the project is ready. For the full evidence behind the original "button does nothing" report and the Windows registry checks, see [`GEOLOCATION_DIAGNOSTIC.md`](GEOLOCATION_DIAGNOSTIC.md).

### What was verified on the development desktop

- `start.bat` (and the PowerShell launcher underneath) starts the backend and frontend, waits for both, logs to `logs/`, reuses already-running servers, moves to free ports when asked (`-BackendPort 8011 -FrontendPort 5181`, with the Vite `/api` proxy following), and frees both ports when stopped.
- `python -m pytest -q` → 63 passed; `npm test` → 15/15; `npm run build` → OK.
- Precise laptop fix simulated with Chrome DevTools geolocation override (`33.5731, -7.5898`, `accuracy: 35 m`): the notice becomes **`📍 Position trouvée (±35 m). Point de départ mis à jour.`**, with a small dashed accuracy circle and the origin marker (no coarse warning).
- **Not verified on a real Wi-Fi laptop here:** this desktop has no Wi-Fi/GPS radio. On the target laptop, the final check is simply that the notice says `Position trouvée` (and a radius of tens–hundreds of metres) rather than `Position approximative (±5 km)`.

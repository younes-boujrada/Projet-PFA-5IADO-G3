# Diagnostic — “Utiliser ma position actuelle” seems to do nothing

**Symptom:** in the planner (`http://localhost:5173/#planner`), clicking **“📍 Utiliser ma position actuelle”** flashes “📍 Localisation…” briefly and returns to its normal label. No message appears, the map barely moves, and the click looks like a no-op.

**Verdict:** the click was **not** broken. On this PC, Chrome was succeeding with a **coarse network location** (5 km accuracy at the time of the test), and the app silently updated the start point near central Casablanca without telling the user. **Precise** geolocation was blocked by Windows itself (`ConsentStore\location` = `Deny`), not by the app.

Fixed on the app side. The Windows location switch was enabled on 2026-12-24 with the owner's consent; this turned out to be a **wired desktop without Wi-Fi/GPS**, where Windows' own location provider reports an **IP-based ±5 km fix**, so street-level accuracy is a hardware limit here (see §4). Use a device with Wi-Fi/GPS, or pick a quartier / click the map, for an exact start point.

---

## 1. What the browser was actually doing

Diagnosed on 2026-12-21 → 2026-12-24 on Windows 11 Pro (10.0.26300, AMD64) with Chrome 159.0.8154.108 on `http://localhost:5173`.

| Check | Result |
|-------|--------|
| `navigator.permissions.query({name:'geolocation'})` | `granted` |
| Chrome site setting for `http://localhost:5173` | Allow (`setting: 1` in `Default\Preferences`) |
| Windows master location switch (`HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\location` → `Value`) | **`Deny`** |
| Same key under `HKCU` (per-user) | `Allow` |
| `HKLM\...\ConsentStore\location\NonPackaged` (desktop apps) | not set |
| `HKCU\...\ConsentStore\location\NonPackaged` (desktop apps) | `Allow` |
| `HKLM\...\location\NonPackaged\C:#Program Files#Google#Chrome#Application#chrome.exe` | key present, no explicit value |
| `lfsvc` (“Geolocation Service”) | **Stopped / Disabled** at first; later `Running / Manual` after it was started — but the HKLM switch stayed `Deny` |
| Chrome with site permission granted, real call | resolved in ~88 ms with `lat 33.59, lon -7.6, accuracy 50000` (IP/network fix near city centre) |
| Same probe, later run | `lat 33.5922, lon -7.6184, accuracy 5000` in 2.5 s (coarse network fix); second coarse call returned instantly from cache |
| Automated fresh Chrome profile (CDP grant, no OS location) | `getCurrentPosition` failed with `code 3` (TIMEOUT) after 8 s, 20 s and 30 s for both high and low accuracy — Chrome never got an OS fix |

Observed click, before the fix: the button text went `📍 Localisation…` → `📍 Utiliser ma position actuelle` within ~0.1–2.5 s, an origin circle marker appeared, the map panned/zoomed slightly (~28 px), and **zero `.notice-card` messages were rendered**.

**After enabling Windows location (2026-12-24):** `HKLM\...\location` and `HKLM\...\location\NonPackaged` are now `Allow`, `lfsvc` is Running, HKCU `location` and `NonPackaged` were already `Allow`. This desktop has no Wi-Fi radio (`Get-NetAdapter`: Realtek Ethernet + Hyper-V only; `wlansvc` stopped), and Windows' own `Windows.Devices.Geolocation.Geolocator` then returned `lat=33.5922, lon=-7.6184, Accuracy=5000 m, PositionSource=IPAddress` in ~50 ms — the OS itself only has an IP fix here. Chrome returns the same `accuracy=5000` fix in the existing profile, while a fresh Chrome profile still times out on both attempts. See §4.

### Why Chrome behaves this way

- Geolocation is a **two-layer permission** since Chrome 144 on Windows: the website must be allowed in Chrome **and** Chrome must be allowed by Windows. Chrome forwards the request to the **Windows Location Service**; without the system-level location setting, it cannot get a precise fix ([Chrome blog, 18 Nov 2025](https://developer.chrome.com/blog/changes-location-permissions-windows), [Microsoft Learn](https://learn.microsoft.com/en-us/windows/win32/nativewifi/wi-fi-access-location-changes)).
- When Windows refuses precise location, Chrome may still answer with a **network/IP-based approximation**: accuracy in the **kilometres** (5 km or 50 km here), which lands somewhere near the city centre. In a fresh browser profile without that network path, the request simply times out (`GeolocationPositionError.code = 3`).
- A single high-accuracy request with a short timeout is therefore fragile on desktops without GPS: the OS often needs longer than a few seconds to scan Wi-Fi, and errors can also surface as `POSITION_UNAVAILABLE` (`code 2`) or time out. `denied` (`code 1`) is the only error where retrying makes no sense.
- `accuracy` is the browser’s own uncertainty radius in metres; the app was throwing it away.

## 2. Why it looked like “nothing happened”

Two independent problems lined up:

1. **Environment** — Windows’ system-wide location switch is `Deny`, so precise location is unavailable on this machine. The real answer is a network fix with ~5 km accuracy near the default start point (`lat 33.5883, lon -7.6114`).
2. **App UX** — the success path was silent:
   - `requestLocation()` (`frontend/src/App.jsx`) requested only one **high-accuracy** position (`timeout: 8000`), discarded `pos.coords.accuracy`, set `origin`, and set `geoStatus = 'granted'`.
   - `planNotice` was only rendered for failures (`denied`, `unavailable`, `outside`); `granted` rendered nothing. The progress notice vanished as soon as the callback resolved.
   - `MapView` recentred with `setView([origin], max(zoom, 14))`. Since the coarse fix is ~1 km from the default centre, the visible movement was negligible and a single dot looked like an exact position.
   - So a successful coarse fix looked identical to a dead button. A failure only produced the message seen earlier (`Position indisponible. Choisissez un quartier…`) when the call actually timed out.

## 3. What the app now does about it

### `frontend/src/geolocation.js` (new, unit-tested)

- Tries **precise first** (`enableHighAccuracy: true`, 15 s — enough for the first Wi-Fi scan on a laptop), then **coarse** (`enableHighAccuracy: false`, 10 s) on timeout, position-unavailable, invalid coordinates or a missing callback (watchdog). It does **not** retry on `denied` (`code 1`). Any explicit failure or missing callback resolves cleanly to `{ point: null, status, accuracy: null }` — never an unhandled rejection.
- `locationSupportIssue({ isSecureContext, hasGeolocation })` detects pages where geolocation cannot work at all: `insecure` (opened over plain `http://<LAN-IP>` instead of HTTPS/`localhost`) or `unsupported` (browser without the API), so the UI can explain those cases instead of blaming device settings.
- Keeps the reported **accuracy in metres** and rounds coordinates to 6 decimals.
- `locationSuccessMessage(accuracy)`:
  - precise (≤ 2 km): `📍 Position trouvée (±30 m). Point de départ mis à jour.`
  - coarse (> 2 km): `📍 Position approximative (±5 km) : le navigateur utilise une localisation réseau (IP), pas votre position exacte. Pour une position précise sur ordinateur portable : activez la localisation de l’appareil (Windows/macOS), gardez le Wi-Fi activé et autorisez le site ; ou choisissez un quartier / cliquez sur la carte.`

### `frontend/src/App.jsx`

- The **progress notice and the result notice now sit directly under the locate button**, so feedback is where the user is looking (previously the notice was at the top of the form, away from the button).
- The progress notice stays visible while locating: `📍 Localisation en cours… autorisez l’accès à votre position dans le navigateur (et Windows/macOS si demandé).`
- `insecure` / `unsupported` geolocation requests show dedicated messages (`http://localhost` or HTTPS required; use Chrome/Edge/Firefox/Safari).
- **Persistent success feedback** (precise or coarse) via `planNotice`, also when the assistant builds an itinerary immediately after locating (`planFromQuestion`).
- Failure messages now name the likely causes: browser permission denied (site settings) or device location services disabled.
- `originAccuracy` state follows the origin: set on geolocation, cleared when the user picks a quartier, clicks the map, or when the app falls back to a zone centroid / city centre, and the notice is cleared on those manual origin changes.

### `frontend/src/MapView.jsx`

- Draws an **accuracy circle** (dashed blue, non-interactive) around the origin when accuracy is known.
- For a **coarse** fix (> 2 km), fits the whole uncertainty circle in view (`fitBounds`, max zoom 14) instead of zooming into a point; the marker popup says “Point de départ approximatif…”.
- Precise fixes keep the previous recenter behaviour (`setView`, at least zoom 14).
- The circle and marker are removed while search results are displayed and re-added when returning to the planner.
- Radius is capped at 100 km on screen so a nonsensical fix cannot zoom the map out to the whole world.

### Tests and CI

- `frontend/tests/geolocation.test.mjs` — 15 Node tests (`npm test` in `frontend/`): formatting/accuracy messages, `insecure`/`unsupported` detection, precise→coarse fallback, timeout/unavailable/invalid coordinate/synchronous-throw/never-callback handling, no retry on denied.
- Both CI workflows run `npm test` before `npm run build` (repo-root workflow runs from the repo root; the workflow inside the app folder is the standalone copy).
- Backend suite unchanged: `python -m pytest -q` → 63 passed.

### Verified live in Chrome

On the same machine where the bug was reported (coarse 5 km fix):

- click → `📍 Localisation…` (button disabled) + progress notice → after ~200 ms–2.5 s the button is re-enabled, the persistent coarse warning appears under it, and the 5 km accuracy circle is drawn and framed on the map;
- selecting a quartier clears the notice and the circle and moves the origin to the quartier centroid;
- clicking the map clears the notice and the circle and moves the origin dot;
- `npm test` → 15/15, `npm run build` → OK.

### Simulated laptop Wi-Fi fix (precise path)

This desktop has no Wi-Fi/GPS radio, so the precise path was verified with a Chrome DevTools Protocol geolocation override (`33.5731, -7.5898`, accuracy `35 m`) on `http://localhost:5173/#planner`:

- `window.isSecureContext` = `true`, `navigator.permissions.query({ name: 'geolocation' })` = `granted`;
- click → progress notice `📍 Localisation en cours… autorisez l’accès à votre position dans le navigateur (et Windows/macOS si demandé).` → after ~82 ms `📍 Position trouvée (±35 m). Point de départ mis à jour.`, button re-enabled;
- a small dashed accuracy circle and the origin marker are drawn, with no coarse warning.

A real Wi-Fi fix still has to be checked on the target laptop (keep Wi-Fi on, run `fix-location.bat` once if Windows location is off); `docs/LAPTOP_QUICKSTART.md` covers the one-click launchers and troubleshooting.

## 4. Windows location settings (enabled on this PC on 2026-12-24)

Precise positioning cannot be unlocked from JavaScript; the browser inherits it from Windows. At diagnosis the HKLM master switch was `Deny`. With the owner's consent it was set to `Allow` on 2026-12-24 (plus `HKLM\...\location\NonPackaged = Allow`) and `lfsvc` was restarted. **The app needs no further permission changes.**

### Result on this PC: OS permission fixed, hardware still limits accuracy

- The PC is a wired desktop: `Get-NetAdapter` lists only the Realtek Ethernet controller and Hyper-V virtual adapters (`vEthernet`); `wlansvc` (Wireless AutoConfig) is not running. There is no Wi-Fi or GPS radio.
- Windows' own provider (`Windows.Devices.Geolocation.Geolocator` from PowerShell) returned in 49–57 ms:
  `lat=33.5922, lon=-7.6184, Accuracy=5000 m, PositionSource=IPAddress`.
- Chrome in the existing profile returns the same `33.5922, -7.6184` at `accuracy=5000`; a fresh Chrome profile with site permission granted still times out (`code 3`) after 12 s on both high and low accuracy.
- So the Windows setting is now correct, but the only source available to Windows on this PC is **IP geolocation**, which is inherently city-level (~5 km). No further registry setting can make a wired desktop without a radio report a street address; street-level accuracy requires a device that can see Wi-Fi networks or GPS satellites.

### Steps (used here / to repeat on another Windows PC)

1. **Settings → Privacy & security → Location**
   - Turn on **Location services**.
   - Turn on **Let apps access your location**.
   - Turn on **Let desktop apps access your location** (Windows 11); make sure Chrome/Edge is not blocked.
2. If the toggle is greyed out or policed by an organisation, an administrator must clear the policy behind `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\location` (and check `HKLM\SOFTWARE\Policies\Microsoft\Windows\LocationAndSensors\DisableLocation`).
3. Check in an **elevated** PowerShell (expected: `Allow`, `Allow`, service running):

   ```powershell
   Get-Service lfsvc
   (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\location').Value
   (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\location\NonPackaged' -ErrorAction SilentlyContinue).Value
   ```

   Commands run on this PC (elevated; previous value `Deny` was recorded):

   ```powershell
   $loc = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\location'
   Set-ItemProperty -Path $loc -Name Value -Value Allow
   Set-ItemProperty -Path "$loc\NonPackaged" -Name Value -Value Allow
   Restart-Service lfsvc
   ```

4. In Chrome, reload `http://localhost:5173/#planner` and allow location for the site when prompted (padlock icon in the address bar → Location → Allow). Since Chrome 144, Windows may also show its own system dialog the first time — choose **Allow**.
5. Sanity check: on a device with Wi-Fi/GPS the app shows `📍 Position trouvée (±X m)` with a small circle (tens–hundreds of metres). On this wired PC it still shows `Position approximative (±5 km)` and frames the 5 km circle. To see what Windows can do on a machine, query `Geolocator`: `PositionSource=IPAddress` means no precise source is available.

## 5. Workarounds when precise location is not available

- Choose a **quartier** in the dropdown or **click on the map** to place the start point — both clear the approximate status and are exact for itinerary purposes.
- The coarse network fix is still usable for testing (the app explicitly warns that it is approximate and frames the uncertainty circle). Do not read a coarse fix as the user’s street address; the accuracy number tells you the confidence radius.
- On a phone over LAN HTTP (`http://<PC-IP>:5173`), browsers block geolocation entirely (not a secure context) — the app now reports `Localisation indisponible sur cette adresse…`; see `docs/INSTALL.md` §8 and `docs/LAPTOP_QUICKSTART.md`. Use `localhost`/HTTPS or pick a quartier.

## 6. Files touched by the fix and laptop-readiness work

| File | Change |
|------|--------|
| `frontend/src/geolocation.js` | Two-step geolocation request, accuracy formatting, user messages, `locationSupportIssue`; 15 s precise timeout for laptop Wi-Fi scans, laptop wording |
| `frontend/src/App.jsx` | Uses helper; persistent success/coarse notice under the locate button; `originAccuracy`; explicit `insecure`/`unsupported`/denied/unavailable messages; notice in assistant-driven plan |
| `frontend/src/MapView.jsx` | Accuracy circle, coarse-fit framing, approximate popup |
| `frontend/tests/geolocation.test.mjs` | 15 Node unit tests (fallback, timed-out/unavailable fixes, context detection) |
| `frontend/package.json` | `npm test` script |
| `frontend/vite.config.js` | Proxy target follows `PFA_API_URL` (launcher can move the backend port) |
| `start.bat`, `scripts/launch.ps1` | Windows one-click launcher: checks Python/Node, installs dependencies with hash markers, starts both servers, waits for `/health` + page, opens `http://localhost:5173/#planner`, warns about Windows location/Wi-Fi, stops both on exit |
| `start.sh`, `scripts/launch.sh` | macOS/Linux one-click launcher (same flow; prints Location Services/GeoClue hints) |
| `fix-location.bat`, `scripts/enable-windows-location.ps1` | Self-elevating helper enabling Windows location services + desktop-app access and restarting `lfsvc` |
| `docs/LAPTOP_QUICKSTART.md` | Laptop setup, expected accuracy, troubleshooting, phone/LAN note, verification |
| `.github/workflows/ci.yml` (repo root, and standalone copy) | Runs `npm test` before build |

## 7. References

- MDN — [`Geolocation.getCurrentPosition()`](https://developer.mozilla.org/en-US/docs/Web/API/Geolocation/getCurrentPosition): options (`enableHighAccuracy`, `timeout`, `maximumAge`) and accuracy semantics.
- MDN — [`GeolocationPositionError`](https://developer.mozilla.org/en-US/docs/Web/API/GeolocationPositionError): `code 1` permission denied, `code 2` position unavailable, `code 3` timeout.
- Chrome for Developers — [Changes to location permissions in Chrome on Windows](https://developer.chrome.com/blog/changes-location-permissions-windows) (18 Nov 2025): Chrome 144+ two-layer permission, Windows system location setting.
- Microsoft Learn — [Wi-Fi access and location changes](https://learn.microsoft.com/en-us/windows/win32/nativewifi/wi-fi-access-location-changes).
- Microsoft Support — [Windows location service and privacy](https://support.microsoft.com/en-us/windows/privacy/windows-location-service-and-privacy).
- Google Chrome Help community — [navigator.geolocation.getCurrentPosition timeout](https://support.google.com/chrome/thread/393508241): Chrome’s network location provider moved toward the Windows Location Service; short timeouts can expire before a Wi-Fi scan completes.

// Geolocation helpers for the planner "Utiliser ma position actuelle" flow.

// On a laptop the first precise fix can take several seconds (the OS has to scan
// nearby Wi-Fi networks), so give the precise attempt enough time to succeed before
// accepting a coarse network fix. Desktops without GPS / OS location still fall back
// instead of failing outright (see docs/GEOLOCATION_DIAGNOSTIC.md).
export const LOCATION_ATTEMPTS = [
  { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 },
  { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 },
];

// Above ~2 km the fix is network/IP-based, not the user's real position.
export const COARSE_ACCURACY_M = 2000;

const WATCHDOG_GRACE_MS = 1000;

export function formatAccuracy(meters) {
  if (!Number.isFinite(meters) || meters <= 0) return null;
  if (meters >= 1000) {
    const km = meters / 1000;
    const rounded = km >= 10 ? Math.round(km) : Math.round(km * 10) / 10;
    return `±${String(rounded).replace('.', ',')} km`;
  }
  return `±${Math.round(meters)} m`;
}

export function locationSuccessMessage(accuracy) {
  const label = formatAccuracy(accuracy);
  if (Number.isFinite(accuracy) && accuracy > COARSE_ACCURACY_M) {
    return `📍 Position approximative (${label}) : le navigateur utilise une localisation réseau (IP), pas votre position exacte. Pour une position précise sur ordinateur portable : activez la localisation de l’appareil (Windows/macOS), gardez le Wi-Fi activé et autorisez le site ; ou choisissez un quartier / cliquez sur la carte.`;
  }
  return `📍 Position trouvée${label ? ` (${label})` : ''}. Point de départ mis à jour.`;
}

/**
 * Why geolocation cannot be used on this page, or null when it can.
 * Browsers only expose geolocation on HTTPS or http://localhost.
 */
export function locationSupportIssue({ isSecureContext = true, hasGeolocation = true } = {}) {
  if (!isSecureContext) return 'insecure';
  if (!hasGeolocation) return 'unsupported';
  return null;
}

/**
 * Ask the browser for a position, falling back from precise to coarse.
 * Never rejects. Resolves { point: {lat, lon} | null, status, accuracy } where status is
 * 'granted' | 'denied' | 'unavailable'.
 */
export function requestPosition(geolocation, { attempts = LOCATION_ATTEMPTS, watchdogGraceMs = WATCHDOG_GRACE_MS } = {}) {
  return new Promise((resolve) => {
    if (!geolocation) {
      resolve({ point: null, status: 'unavailable', accuracy: null });
      return;
    }
    let done = false;
    const finish = (result) => {
      if (done) return;
      done = true;
      resolve(result);
    };

    const attempt = (index) => {
      if (done) return;
      const opts = attempts[index];
      let answered = false;
      const failOrRetry = (status) => {
        if (index + 1 < attempts.length) attempt(index + 1);
        else finish({ point: null, status, accuracy: null });
      };
      // Some browsers never fire a callback if the permission prompt is ignored.
      const watchdog = setTimeout(() => {
        if (answered || done) return;
        answered = true;
        failOrRetry('unavailable');
      }, opts.timeout + watchdogGraceMs);

      try {
        geolocation.getCurrentPosition(
          (pos) => {
            if (answered || done) return;
            clearTimeout(watchdog);
            const lat = Number(pos?.coords?.latitude);
            const lon = Number(pos?.coords?.longitude);
            if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
              answered = true;
              failOrRetry('unavailable');
              return;
            }
            answered = true;
            const point = { lat: Number(lat.toFixed(6)), lon: Number(lon.toFixed(6)) };
            const accuracy = Number.isFinite(pos.coords.accuracy) ? Math.round(pos.coords.accuracy) : null;
            finish({ point, status: 'granted', accuracy });
          },
          (err) => {
            if (answered || done) return;
            answered = true;
            clearTimeout(watchdog);
            if (err?.code === 1) {
              finish({ point: null, status: 'denied', accuracy: null });
              return;
            }
            failOrRetry('unavailable');
          },
          opts,
        );
      } catch {
        answered = true;
        clearTimeout(watchdog);
        failOrRetry('unavailable');
      }
    };

    attempt(0);
  });
}

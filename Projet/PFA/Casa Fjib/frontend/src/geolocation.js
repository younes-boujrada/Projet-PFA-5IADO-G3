// Geolocation helpers for the planner "Utiliser ma position actuelle" flow.

// On a laptop, Windows Geolocation Service (lfsvc) with DesiredAccuracy=High can take
// up to ~60s on a Wi-Fi scan before returning a street-level fix, so give the precise
// attempt enough time to succeed and set maximumAge: 0 so a stale cached IP fix is
// never returned instead. Desktops without GPS / OS location still fall back to coarse
// instead of failing outright (see docs/GEOLOCATION_DIAGNOSTIC.md).
export const LOCATION_ATTEMPTS = [
  { enableHighAccuracy: true, timeout: 70000, maximumAge: 0 },
  { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 },
];

// Above ~2 km the fix is network/IP-based, not the user's real position.
export const COARSE_ACCURACY_M = 2000;

const WATCHDOG_GRACE_MS = 1000;

export function formatAccuracy(meters, language = 'fr') {
  if (!Number.isFinite(meters) || meters <= 0) return null;
  if (meters >= 1000) {
    const km = meters / 1000;
    const rounded = km >= 10 ? Math.round(km) : Math.round(km * 10) / 10;
    const text = String(rounded);
    return `±${language === 'fr' ? text.replace('.', ',') : text} km`;
  }
  return `±${Math.round(meters)} m`;
}

const LOCATION_MESSAGES = {
  fr: {
    coarse: (label) =>
      `📍 Position approximative (${label}) : le navigateur utilise une localisation réseau (IP), pas votre position exacte. Pour une position précise sur ordinateur portable : activez la localisation de l’appareil (Windows/macOS), gardez le Wi-Fi activé et autorisez le site ; ou choisissez un quartier / cliquez sur la carte.`,
    found: (label) =>
      `📍 Position trouvée${label ? ` (${label})` : ''}. Point de départ mis à jour.`,
  },
  en: {
    coarse: (label) =>
      `📍 Approximate position (${label}): the browser is using a network (IP) location, not your exact position. For an accurate position on a laptop: turn on device location (Windows/macOS), keep Wi-Fi enabled and allow this site; or choose a neighborhood / click the map.`,
    found: (label) =>
      `📍 Position found${label ? ` (${label})` : ''}. Starting point updated.`,
  },
  ar: {
    coarse: (label) =>
      `📍 موقع تقريبي (${label}): المتصفح يستخدم تحديد موقع عبر الشبكة (IP) وليس موقعك الدقيق. للحصول على موقع دقيق على الحاسوب المحمول: فعّل خدمة الموقع في الجهاز (Windows/macOS)، وأبقِ الواي فاي مفعلاً واسمح لهذا الموقع؛ أو اختر حياً / اضغط على الخريطة.`,
    found: (label) =>
      `📍 تم تحديد الموقع${label ? ` (${label})` : ''}. تم تحديث نقطة الانطلاق.`,
  },
  darija: {
    coarse: (label) =>
      `📍 موضع تقريبي (${label}): المتصفح كيستعمل تحديد الموضع عبر الشبكة (IP) ماشي الموضع الدقيق ديالك. باش تحصل على موضع دقيق فالحاسوب المحمول: شعل خدمة الموضع ف الجهاز (Windows/macOS)، وخلي الويفي شاعل وسمح لهاد الموقع؛ ولا اختار حي / كليكي على الخريطة.`,
    found: (label) =>
      `📍 تلقى الموضع${label ? ` (${label})` : ''}. نقطة الانطلاق تبدلت.`,
  },
};

export function locationSuccessMessage(accuracy, language = 'fr') {
  const label = formatAccuracy(accuracy, language);
  const pack = LOCATION_MESSAGES[language] || LOCATION_MESSAGES.fr;
  if (Number.isFinite(accuracy) && accuracy > COARSE_ACCURACY_M) {
    return pack.coarse(label);
  }
  return pack.found(label);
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

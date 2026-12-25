const CACHE = 'casafjib-v4';
const TILE_CACHE = 'casafjib-tiles-v1';
const PRECACHE = ['/', '/index.html', '/manifest.json', '/favicon.svg'];

self.addEventListener('install', (e) => {
  e.waitUntil(
    caches.open(CACHE).then((cache) =>
      Promise.all(
        PRECACHE.map((url) =>
          cache.add(url).catch(() => {
            // Ignore individual precache failures so the worker still installs.
          })
        )
      )
    )
  );
  self.skipWaiting();
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys.map((key) => {
            if (key !== CACHE && key.startsWith('casafjib')) {
              return caches.delete(key);
            }
          })
        )
      )
      .then(() => self.clients.claim())
  );
});

function putIfOk(request, response) {
  if (response && response.ok) {
    const copy = response.clone();
    caches.open(CACHE).then((cache) => cache.put(request, copy));
  }
}

self.addEventListener('fetch', (e) => {
  if (e.request.method !== 'GET') return;

  const url = new URL(e.request.url);
  if (url.protocol !== 'http:' && url.protocol !== 'https:') return;

  // Tile requests: cache-first with tile cache
  if (url.hostname.endsWith('tile.openstreetmap.org')) {
    e.respondWith(
      caches.open(TILE_CACHE).then((cache) =>
        cache.match(e.request).then(
          (cached) =>
            cached ||
            fetch(e.request).then((res) => {
              if (res.ok) cache.put(e.request, res.clone());
              return res;
            })
        )
      )
    );
    return;
  }

  const sameOrigin = url.origin === self.location.origin;

  // Cross-origin API/data: network-first with cache fallback for offline use.
  if (!sameOrigin) {
    e.respondWith(
      fetch(e.request)
        .then((res) => {
          putIfOk(e.request, res);
          return res;
        })
        .catch(() => caches.match(e.request))
    );
    return;
  }

  // Never intercept Vite dev server modules/HMR; only production assets are cached.
  if (
    url.pathname.startsWith('/@') ||
    url.pathname.startsWith('/src/') ||
    url.pathname.startsWith('/node_modules/') ||
    url.pathname.startsWith('/__vite')
  ) {
    return;
  }

  // Navigations: network-first so new builds are picked up, cache fallback offline.
  if (e.request.mode === 'navigate' || (e.request.headers.get('Accept') || '').includes('text/html')) {
    e.respondWith(
      fetch(e.request)
        .then((res) => {
          putIfOk(e.request, res);
          return res;
        })
        .catch(() =>
          caches.match(e.request).then((cached) => cached || caches.match('/index.html'))
        )
    );
    return;
  }

  // Same-origin static assets: network-first, fall back to cache when offline.
  e.respondWith(
    fetch(e.request)
      .then((res) => {
        putIfOk(e.request, res);
        return res;
      })
      .catch(() => caches.match(e.request))
  );
});

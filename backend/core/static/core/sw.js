/* Smart Dzimbabwe service worker
 * - Static assets: cache-first (they are fingerprinted in production by WhiteNoise)
 * - Pages: network-first, falling back to the last cached copy, then /offline
 * - Never caches API calls, payments, the portal or the admin dashboard.
 */
const VERSION = "sdz-2026-12-v3";
const STATIC_CACHE = `static-${VERSION}`;
const PAGE_CACHE = `pages-${VERSION}`;

const PRECACHE = [
  "/",
  "/explore/",
  "/about/",
  "/static/core/css/app.css",
  "/static/core/js/app.js",
  "/static/core/vendor/fonts/fonts.css",
  "/static/core/vendor/bootstrap-icons/bootstrap-icons.min.css",
  "/static/core/img/icons/icon-192.png",
  "/static/core/img/falls-poster-800.webp",
];

const NEVER_CACHE = [/^\/api\//, /^\/admin\//, /^\/operator\//, /^\/dashboard\//, /^\/booking\//, /^\/payment\//, /^\/checkout\//, /^\/onboard\//];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(STATIC_CACHE).then((cache) => Promise.allSettled(PRECACHE.map((u) => cache.add(u)))).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => !k.endsWith(VERSION)).map((k) => caches.delete(k)))).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (NEVER_CACHE.some((re) => re.test(url.pathname))) return;

  // Large media streams with range requests — let the browser handle them.
  if (url.pathname.endsWith(".mp4")) return;

  if (url.pathname.startsWith("/static/") || url.pathname.startsWith("/media/")) {
    event.respondWith(
      caches.match(req).then((hit) => hit || fetch(req).then((res) => {
        if (res.ok) { const copy = res.clone(); caches.open(STATIC_CACHE).then((c) => c.put(req, copy)); }
        return res;
      }))
    );
    return;
  }

  if (req.mode === "navigate") {
    event.respondWith(
      fetch(req).then((res) => {
        if (res.ok) { const copy = res.clone(); caches.open(PAGE_CACHE).then((c) => c.put(req, copy)); }
        return res;
      }).catch(() => caches.match(req).then((hit) => hit || caches.match("/")))
    );
  }
});

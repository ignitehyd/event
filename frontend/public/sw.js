const CACHE_NAME = "ignite-staff-pwa-v2";
const PRECACHE_ASSETS = [
  "/offline",
  "/auth/login",
  "/manifest.json",
  "/icon-192.png",
  "/icon-512.png",
  "/apple-icon.png",
  "/maskable-icon-512.png",
  "/images/ignite-hyd-logo.jpg",
];
const STAFF_APP_ROUTES = ["/auth/login", "/admin", "/offline/sales", "/scanner/gate", "/scanner/food"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) =>
        Promise.allSettled(PRECACHE_ASSETS.map((url) => cache.add(url)))
      )
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
        )
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "SKIP_WAITING") {
    self.skipWaiting();
  }
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // Never intercept Next.js chunks/HMR or backend API endpoints.
  if (url.pathname.startsWith("/_next/") || url.pathname.startsWith("/api/")) {
    return;
  }

  // Navigation requests: NetworkFirst, caching staff portal shells for spotty connections, falling back to /offline.
  if (request.mode === "navigate") {
    const isStaffRoute = STAFF_APP_ROUTES.some(
      (route) => url.pathname === route || url.pathname.startsWith(`${route}/`)
    );

    event.respondWith(
      fetch(request)
        .then((response) => {
          if (isStaffRoute && response && response.ok) {
            const copy = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
          }
          return response;
        })
        .catch(async () => {
          const cachedRoute = await caches.match(request);
          if (cachedRoute) return cachedRoute;
          const cachedOffline = await caches.match("/offline");
          return (
            cachedOffline ||
            new Response(
              "<!doctype html><html><body style='font-family:sans-serif;padding:24px'><h2>IGNITE.HYD Staff Portal is offline</h2><p>Reconnect to internet and reload.</p></body></html>",
              { status: 503, headers: { "Content-Type": "text/html; charset=utf-8" } }
            )
          );
        })
    );
    return;
  }

  // Static PWA icons and brand media: cache-first with background refresh.
  const isStaticMedia =
    url.pathname === "/manifest.json" ||
    url.pathname === "/apple-icon.png" ||
    url.pathname.startsWith("/icon-") ||
    url.pathname.startsWith("/maskable-icon") ||
    url.pathname.startsWith("/images/");

  if (isStaticMedia) {
    event.respondWith(
      caches.match(request).then((cached) => {
        const networkFetch = fetch(request)
          .then((response) => {
            if (response && response.ok) {
              const copy = response.clone();
              caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
            }
            return response;
          })
          .catch(() => cached);
        return cached || networkFetch;
      })
    );
  }
});

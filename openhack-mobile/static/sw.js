/* OpenHack Mobile — service worker: هيكل التطبيق يعمل دون اتصال */
const CACHE = "openhack-mobile-v2";
const SHELL = [
  "./",
  "./style.css",
  "./app.js",
  "./icons/icon-192.png",
  "./icons/icon-512.png",
  "./manifest.webmanifest",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET") return;

  // البيانات (API) دائمًا من الشبكة — لا نخزّن نتائج قديمة
  if (url.pathname.startsWith("/api/")) {
    event.respondWith(fetch(event.request));
    return;
  }

  // ملف البيانات الثابت: دائمًا من الشبكة (حتى لا تتقادم الصورة)
  if (url.pathname.endsWith("/data.json")) {
    event.respondWith(fetch(event.request));
    return;
  }

  // هيكل التطبيق: من الذاكرة أولًا، ثم الشبكة (مع التخزين)
  if (!url.pathname.startsWith("/api/")) {
    event.respondWith(
      caches.match(event.request).then(
        (cached) =>
          cached ||
          fetch(event.request).then((res) => {
            if (res.ok && res.type === "basic") {
              const clone = res.clone();
              caches.open(CACHE).then((cache) => cache.put(event.request, clone));
            }
            return res;
          })
      )
    );
  }
});

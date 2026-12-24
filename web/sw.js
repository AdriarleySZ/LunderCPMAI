const CACHE = 'lundercode-one-shell-v4';
const SHELL = ['/manifest.webmanifest', '/mobile.css', '/app.css', '/app.bundle.css'];
self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET' || new URL(request.url).origin !== self.location.origin) return;
  // Nunca armazena a página principal: o token de sessão deve vir do servidor atual.
  if (new URL(request.url).pathname === '/') return;
  event.respondWith(fetch(request).then((response) => {
    if (response.ok && SHELL.includes(new URL(request.url).pathname)) {
      const copy = response.clone();
      caches.open(CACHE).then((cache) => cache.put(request, copy));
    }
    return response;
  }).catch(() => caches.match(request)));
});

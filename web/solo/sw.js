// Morgana indipendente: tiene da parte i file dell'app, così si apre anche se il PC da cui è stata installata è
// spento o con Morgana chiusa (le chiavi e la chat sono nel dispositivo; il cervello sono i servizi su internet).
const CACHE = 'morgana-solo-3';
const FILE = ['/solo/', '/solo/solo.js', '/solo/manifest.webmanifest', '/solo/icona.png', '/solo/icona-192.png',
              '/solo/icona-512.png', '/solo/icona-maskable.png'];
self.addEventListener('install', (e) => { e.waitUntil(caches.open(CACHE).then((c) => c.addAll(FILE)).then(() => self.skipWaiting())); });
self.addEventListener('activate', (e) => e.waitUntil(caches.keys()
  .then((k) => Promise.all(k.filter((n) => n !== CACHE).map((n) => caches.delete(n)))).then(() => self.clients.claim())));
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin) return;  // i servizi di intelligenza artificiale: sempre diretti
  // prima la versione nuova (se il PC risponde), se no quella tenuta da parte: anche quando il PC risponde con un
  // errore (502 = il PC acceso ma il link senza nessuno dietro), non solo quando non risponde affatto
  const tenuta = () => caches.match(e.request).then((r) => r || caches.match('/solo/'));
  e.respondWith(fetch(e.request, { cache: 'no-cache' }).then((r) => {
    if (!r.ok) return tenuta().then((c) => c || r);
    const copia = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, copia));
    return r;
  }).catch(tenuta));
});

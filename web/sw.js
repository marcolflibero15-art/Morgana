// L'app di Morgana sul telefono, ad app chiusa: quando Morgana chiama arriva una notifica di chiamata che «squilla»
// davvero, cioè suona e vibra di nuovo ogni 4-5 secondi per circa 35 secondi (come una telefonata), finché non la tocchi
// o la scarti; poi diventa «chiamata persa». Toccandola si apre l'app sulla schermata della chiamata. Se l'app è già
// aperta e visibile, squilla l'app stessa (con la sua suoneria) e la notifica non serve.
// Funziona solo con l'indirizzo HTTPS: con quello normale il telefono non permette queste notifiche.
// In più tiene una copia dell'app (pagina, programma, ologramma): con il PC acceso prende sempre i file nuovi dal PC
// (e aggiorna la copia), con il PC spento apre la copia, così Morgana sul telefono funziona anche da sola.
// Il modello 3D (web/volto/*.vrm, quasi 7 MB) e le librerie 3D (web/lib) non si riscaricano a ogni apertura: il modello
// ha la versione nell'indirizzo (?v=…), quindi resta nella copia finché il PC non ne ha uno nuovo (quello vecchio si
// toglie); le librerie si usano dalla copia e si aggiornano in sottofondo.
const COPIA = 'morgana-telefono-4';
const GUSCIO = ['/telefono', '/static/telefono.js', '/static/plancia.js', '/static/ponte.js', '/static/temi.js', '/static/avatar2d.js', '/static/avatar_vrm.js',
                '/static/icona.png', '/static/squillo.wav', '/manifest.webmanifest'];
self.addEventListener('install', (e) => e.waitUntil(caches.open(COPIA)
  .then((c) => Promise.all(GUSCIO.map((u) => c.add(u).catch(() => {})))).then(() => self.skipWaiting())));
self.addEventListener('activate', (e) => e.waitUntil(caches.keys()
  .then((k) => Promise.all(k.filter((n) => n.startsWith('morgana-telefono') && n !== COPIA).map((n) => caches.delete(n))))
  .then(() => self.clients.claim())));

async function primaIlPc(richiesta, chiave) {  // il PC se risponde (e si aggiorna la copia), se no la copia
  const copia = await caches.open(COPIA);
  try {
    const ferma = new AbortController(), timer = setTimeout(() => ferma.abort(), 6000);
    const r = await fetch(richiesta, { signal: ferma.signal });
    clearTimeout(timer);
    if (r.ok) { copia.put(chiave, r.clone()); return r; }
    return (await copia.match(chiave)) || r;
  } catch {
    return (await copia.match(chiave)) || new Response('Morgana: il PC è spento e la copia dell\'app non c\'è ancora.', { status: 503 });
  }
}
async function primaLaCopia(richiesta) {  // librerie dalla rete (three.js, caratteri): non cambiano, basta scaricarle una volta
  const copia = await caches.open(COPIA);
  const c = await copia.match(richiesta);
  if (c) return c;
  const r = await fetch(richiesta);
  if (r.ok || r.type === 'opaque') copia.put(richiesta, r.clone());
  return r;
}
// le librerie del PC (web/lib): subito dalla copia, e intanto si chiede al PC se sono cambiate (per la volta dopo)
async function copiaPoiAggiorna(evento, chiave) {
  const copia = await caches.open(COPIA);
  const c = await copia.match(chiave);
  const nuova = fetch(evento.request).then((r) => { if (r.ok) copia.put(chiave, r.clone()); return r; });
  if (c) { evento.waitUntil(nuova.catch(() => {})); return c; }
  return nuova.catch(() => new Response('', { status: 503 }));
}
// il modello 3D: una volta per versione (l'indirizzo completo, con ?v=…, è la chiave); arrivato quello nuovo, via i vecchi
async function modello(richiesta, url) {
  const copia = await caches.open(COPIA);
  const c = await copia.match(url.href);
  if (c) return c;
  const r = await fetch(richiesta);
  if (r.ok && r.status === 200) {
    await copia.put(url.href, r.clone());
    for (const vecchia of await copia.keys()) {
      const v = new URL(vecchia.url);
      if (v.pathname === url.pathname && v.href !== url.href) await copia.delete(vecchia);
    }
  }
  return r;
}
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET') return;
  if (url.origin === location.origin) {
    const p = url.pathname;
    if (p.startsWith('/api/') || p === '/ws') return;  // i dati veri: sempre dal PC
    if (p === '/telefono') { e.respondWith(primaIlPc(e.request, '/telefono')); return; }
    if (p.startsWith('/static/volto/') && p.endsWith('.vrm')) { e.respondWith(modello(e.request, url)); return; }
    if (p.startsWith('/static/lib/')) { e.respondWith(copiaPoiAggiorna(e, p)); return; }
    if (GUSCIO.includes(p) || p.startsWith('/static/volto/')) {
      e.respondWith(primaIlPc(e.request, url.pathname + url.search));  // (i disegni del volto, anche loro con ?v=…)
    }
  } else if (/(^|\.)cdn\.jsdelivr\.net$|^fonts\.(googleapis|gstatic)\.com$/.test(url.hostname)) {
    e.respondWith(primaLaCopia(e.request));
  }
});

const SQUILLI = 8, OGNI_MS = 4500;
const aspetta = (ms) => new Promise((r) => setTimeout(r, ms));

self.addEventListener('push', (evento) => {
  let d = {};
  try { d = evento.data ? evento.data.json() : {}; } catch { d = { testo: evento.data ? evento.data.text() : '' }; }
  const chiamata = d.tipo === 'chiamata';
  const mostra = () => self.registration.showNotification(chiamata ? '📞 Morgana ti sta chiamando' : (d.titolo || 'Morgana'), {
    body: d.testo || '',
    icon: '/static/icona.png',
    badge: '/static/icona.png',
    tag: chiamata ? 'chiamata' : 'avviso',
    renotify: true,
    silent: false,
    requireInteraction: chiamata,
    vibrate: chiamata ? [700, 300, 700, 300, 700, 300, 700] : [200, 100, 200],
    data: { url: d.url || '/telefono' },
    actions: chiamata ? [{ action: 'rispondi', title: '✅ Rispondi' }, { action: 'rifiuta', title: '❌ Rifiuta' }] : [],
  });
  evento.waitUntil((async () => {
    if (chiamata) {
      const finestre = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
      const visibili = finestre.filter((f) => f.visibilityState === 'visible');
      if (visibili.length) { visibili.forEach((f) => f.postMessage({ tipo: 'chiamata', id: d.id, testo: d.testo })); return; }
    }
    await mostra();
    if (!chiamata) return;
    for (let i = 1; i < SQUILLI; i++) {
      await aspetta(OGNI_MS);
      const ancora = await self.registration.getNotifications({ tag: 'chiamata' });
      if (!ancora.length) return;  // ha risposto, rifiutato o scartato la notifica
      await mostra();  // stesso «tag» con renotify: suona e vibra di nuovo
    }
    await aspetta(OGNI_MS);
    const rimaste = await self.registration.getNotifications({ tag: 'chiamata' });
    if (!rimaste.length) return;
    rimaste.forEach((n) => n.close());
    await self.registration.showNotification('📞 Chiamata persa di Morgana', {
      body: d.testo || '', icon: '/static/icona.png', badge: '/static/icona.png', tag: 'persa',
      data: { url: '/telefono' },
    });
  })());
});

self.addEventListener('notificationclick', (evento) => {
  evento.notification.close();
  if (evento.action === 'rifiuta') return;
  const url = evento.notification.data?.url || '/telefono';
  evento.waitUntil((async () => {
    const finestre = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    for (const f of finestre) {
      if (new URL(f.url).pathname === '/telefono') { await f.focus(); f.postMessage({ tipo: 'apri', url }); return; }
    }
    await self.clients.openWindow(url);
  })());
});

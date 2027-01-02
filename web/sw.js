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
const COPIA = 'morgana-telefono-27';
const GUSCIO = ['/telefono', '/static/telefono.js', '/static/chat_passate.js', '/static/leggera.js', '/static/plancia.js', '/static/app_su_misura.js', '/static/loghi.js', '/static/lato_tel.js', '/static/casa.js', '/static/casa.css', '/static/su_misura.json', '/static/su_misura_testa.html', '/static/ponte.js', '/static/parlato.js', '/static/capire.js', '/static/sapere.js', '/static/sapere.json', '/static/temi.js', '/static/avatar2d.js', '/static/avatar_vrm.js',
                '/static/icona.png', '/static/squillo.wav', '/manifest.webmanifest'];
// l'ologramma con tutti i suoi pezzi, e le librerie 3D: senza, a PC spento non si apriva
const OLOGRAMMA = ['/static/ologramma.html', '/static/ologramma.js', '/static/mani_lisce.js', '/static/occhio_mani.js', '/static/maglia.js',
  '/static/gesti_mani.js', '/static/leggenda_mani.js', '/static/voce_mani.js', '/static/voce_mani.json',
  '/static/orecchio_mani.js', '/static/intenzioni_mani.js', '/static/smontaggio.js', '/static/componenti.js',
  '/static/parti.js', '/static/peso.js', '/static/righello.js', '/static/tremf.js', '/static/visore.js',
  '/static/movimenti.js', '/static/filmato.js'];
// la figura viva della chiamata, con i suoi strati
const VIVA = ['/static/avatar_vivo.js', '/static/avatar_seduta.js', '/static/viva_facce.js', '/static/viva_scintille.js', '/static/viva_segni.js', '/static/umori.js',
  '/static/viva/viva.json', '/static/viva/umori.json', '/static/viva/figura.webp', '/static/viva/intera.webp', '/static/viva/pose.webp', '/static/viva/visi.webp'];
const LIBRERIE = ['/static/lib/three/build/three.module.js', '/static/lib/three/addons/loaders/STLLoader.js',
  '/static/lib/three/addons/loaders/GLTFLoader.js', '/static/lib/three/addons/loaders/OBJLoader.js',
  '/static/lib/three/addons/utils/BufferGeometryUtils.js'];
self.addEventListener('install', (e) => e.waitUntil(caches.open(COPIA)
  .then((c) => Promise.all([...GUSCIO, ...VIVA, ...OLOGRAMMA, ...LIBRERIE].map((u) => c.add(u).catch(() => {})))).then(() => self.skipWaiting())));
self.addEventListener('activate', (e) => e.waitUntil(caches.keys()
  .then((k) => Promise.all(k.filter((n) => n.startsWith('morgana-telefono') && n !== COPIA).map((n) => caches.delete(n))))
  .then(() => self.clients.claim())));

// il PC se risponde (e si aggiorna la copia), se no la copia. Un PC spento non dice di no: non risponde e basta. Si aspetta
// una volta sola, poi per un po' si usa subito la copia (e intanto si guarda se è tornato), se no ogni file aspetterebbe
let zitto = 0, tornato = false;
async function primaIlPc(evento, chiave) {
  const pagina = evento.request.mode === 'navigate';
  if (pagina && tornato) { zitto = 0; tornato = false; }  // il PC è tornato: si riparte da lui a pagina nuova, mai a metà (file vecchi e nuovi insieme)
  const copia = await caches.open(COPIA), salvata = await copia.match(chiave);
  const dalPc = (ms) => {
    const ferma = new AbortController(), timer = setTimeout(() => ferma.abort(), ms);
    return fetch(evento.request, { signal: ferma.signal }).then((r) => { if (r.ok) copia.put(chiave, r.clone()); return r; }).finally(() => clearTimeout(timer));
  };
  if (salvata && Date.now() < zitto) { evento.waitUntil(dalPc(8000).then(() => { tornato = true; }).catch(() => {})); return salvata; }
  try {
    const r = await dalPc(salvata ? (pagina ? 2500 : 3500) : 30000);  // senza una copia non c'è altro da mostrare: una rete lenta si aspetta
    return r.ok ? r : salvata || r;
  } catch {
    zitto = Date.now() + 25000; tornato = false;
    return salvata || new Response('Morgana: il PC è spento e la copia dell\'app non c\'è ancora.', { status: 503, headers: { 'Content-Type': 'text/plain; charset=utf-8' } });
  }
}
// le pagine che lavorano solo con il PC (montaggio, scrivania, webcam…): se non c'è lo si dice, invece di una pagina d'errore
async function soloDalPc(richiesta) {
  const ferma = new AbortController(), timer = setTimeout(() => ferma.abort(), 9000);
  try { return await fetch(richiesta, { signal: ferma.signal }); } catch {
    return new Response(`<!doctype html><html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Morgana</title>
<body style="margin:0;min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;padding:28px;box-sizing:border-box;background:#0b0614;color:#e9e3ff;font:17px/1.5 system-ui,sans-serif;text-align:center">
<h1 style="margin:0;font-size:22px">Questa parte ha bisogno del PC</h1><p style="margin:0;color:#a99fc6">Adesso non lo raggiungo: accendilo e riprova. Il resto di Morgana funziona lo stesso.</p>
<a href="" style="padding:13px 24px;border-radius:14px;background:#6d28d9;color:#fff;text-decoration:none">Riprova</a><a href="/telefono" style="padding:10px;color:#c4b5fd">Torna alla chat</a>`,
    { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8' } });
  } finally { clearTimeout(timer); }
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
    if (p === '/telefono') { e.respondWith(primaIlPc(e, '/telefono')); return; }
    if (OLOGRAMMA.includes(p)) { e.respondWith(primaIlPc(e, p)); return; }  // (l'indirizzo porta il modello da aprire: la pagina è la stessa)
    if (e.request.mode === 'navigate' && /^\/static\/\w+\.html$/.test(p)) { e.respondWith(soloDalPc(e.request)); return; }
    if (p.startsWith('/static/volto/') && p.endsWith('.vrm')) { e.respondWith(modello(e.request, url)); return; }
    if (p.startsWith('/static/lib/')) { e.respondWith(copiaPoiAggiorna(e, p)); return; }
    if (GUSCIO.includes(p) || VIVA.includes(p) || p.startsWith('/static/volto/')) {
      e.respondWith(primaIlPc(e, url.pathname + url.search));  // (i disegni del volto, anche loro con ?v=…)
    }
  } else if (/(^|\.)cdn\.jsdelivr\.net$|^fonts\.(googleapis|gstatic)\.com$/.test(url.hostname) || url.href.startsWith('https://storage.googleapis.com/mediapipe-models/')) {
    e.respondWith(primaLaCopia(e.request));
  }
});

const SQUILLI = 8, OGNI_MS = 4500;
const aspetta = (ms) => new Promise((r) => setTimeout(r, ms));
const DOMANDA = /^(approva|rifiuta) ([0-9a-f]{8})$/;  // il «sì» o il «no» a una domanda di Morgana, direttamente dalla notifica

self.addEventListener('push', (evento) => {
  let d = {};
  try { d = evento.data ? evento.data.json() : {}; } catch { d = { testo: evento.data ? evento.data.text() : '' }; }
  const chiamata = d.tipo === 'chiamata';
  const risposte = chiamata ? [] : (d.azioni || []).filter((a) => DOMANDA.test(a.comando || '')).slice(0, 2);
  const mostra = () => self.registration.showNotification(chiamata ? '📞 Morgana ti sta chiamando' : (d.titolo || 'Morgana'), {
    body: d.testo || '',
    icon: '/static/icona.png',
    badge: '/static/icona.png',
    tag: chiamata ? 'chiamata' : risposte.length ? `domanda-${DOMANDA.exec(risposte[0].comando)[2]}` : 'avviso',
    renotify: true,
    silent: false,
    requireInteraction: chiamata || risposte.length > 0,
    vibrate: chiamata ? [700, 300, 700, 300, 700, 300, 700] : [200, 100, 200],
    data: { url: d.url || '/telefono' },
    actions: chiamata ? [{ action: 'rispondi', title: '✅ Rispondi' }, { action: 'rifiuta', title: '❌ Rifiuta' }]
      : risposte.map((a) => ({ action: a.comando, title: a.etichetta })),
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
  const risposta = DOMANDA.exec(evento.action || '');
  if (risposta) {  // si risponde senza aprire l'app: arriva al PC, e la notifica dice com'è andata
    evento.waitUntil((async () => {
      let testo = 'Non riesco a raggiungere il PC: apri Morgana e riprova.';
      try {
        const r = await fetch('/api/approvazioni', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ codice: risposta[2], si: risposta[1] === 'approva' }) });
        testo = (await r.json()).testo || testo;
      } catch { /* PC spento */ }
      await self.registration.showNotification('Morgana', { body: testo, icon: '/static/icona.png', badge: '/static/icona.png', tag: `domanda-${risposta[2]}`, data: { url: `/telefono?domanda=${risposta[2]}` } });
    })());
    return;
  }
  const url = evento.notification.data?.url || '/telefono';
  evento.waitUntil((async () => {
    const finestre = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    for (const f of finestre) {
      if (new URL(f.url).pathname === '/telefono') { await f.focus(); f.postMessage({ tipo: 'apri', url }); return; }
    }
    await self.clients.openWindow(url);
  })());
});

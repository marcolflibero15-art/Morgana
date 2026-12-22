// Le mani: Morgana vede le mani dalla telecamera con MediaPipe (Google, gratuito, Apache 2.0) e capisce i gesti.
// Tutto succede qui, nella pagina sul PC: le immagini della telecamera non vanno da nessuna parte.
// Due modi: «finestre» (il puntatore segue l'indice, la pinza sposta le finestre, i gesti tenuti un attimo le
// riducono, riaprono, ingrandiscono o chiudono) e «3d» (il modello sta tra le mani: lo tieni, lo giri, lo modelli).

import { lisciatoreMani, ritmo, VIDEO_MANI } from './mani_lisce.js';

const MP = 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14';
const MODELLO = 'https://storage.googleapis.com/mediapipe-models/gesture_recognizer/gesture_recognizer/float16/1/gesture_recognizer.task';
const OSSA = [[0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [5, 9], [9, 10], [10, 11], [11, 12],
  [9, 13], [13, 14], [14, 15], [15, 16], [13, 17], [0, 17], [17, 18], [18, 19], [19, 20]];
const tra = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);

let riconoscitore = null;
async function prepara() {
  if (riconoscitore) return riconoscitore;
  const { FilesetResolver, GestureRecognizer } = await import(MP + '/vision_bundle.mjs');
  const file = await FilesetResolver.forVisionTasks(MP + '/wasm');
  let errore;
  for (const delegate of ['GPU', 'CPU']) {  // la scheda video se si può, se no il processore
    try {
      riconoscitore = await GestureRecognizer.createFromOptions(file, {
        baseOptions: { modelAssetPath: MODELLO, delegate }, runningMode: 'VIDEO', numHands: 2,
        minHandDetectionConfidence: 0.5, minHandPresenceConfidence: 0.5, minTrackingConfidence: 0.5,
      });
      return riconoscitore;
    } catch (e) { errore = e; }
  }
  throw errore;
}

export async function telecamere() {
  if (window.__fotocameraProva) return [{ kind: 'videoinput', label: 'prova' }];
  const tutte = await navigator.mediaDevices?.enumerateDevices?.().catch(() => []) ?? [];
  return tutte.filter((d) => d.kind === 'videoinput');
}

// La webcam si vede come in uno specchio. Il telefono che fa da webcam può usare anche la fotocamera di dietro (quella
// che guarda il tavolo o le mani da sopra): lì lo specchio confonderebbe, destra e sinistra restano al loro posto
let specchiata = true;
export function impostaSpecchio(si) { specchiata = !!si; }

// dove cade un punto della telecamera (0..1, già specchiato) sull'elemento che mostra il video «a tutto riquadro». Un
// video in piedi in un riquadro largo (il telefono tenuto dritto) si mostra intero, non una striscia
export function mappatura(video, elemento) {
  const W = elemento.clientWidth, H = elemento.clientHeight;
  const vw = video.videoWidth || 640, vh = video.videoHeight || 480, intero = vh > vw && W > H;
  if (video.classList.contains('intero') !== intero) video.classList.toggle('intero', intero);
  const s = intero ? Math.min(W / vw, H / vh) : Math.max(W / vw, H / vh), dw = vw * s, dh = vh * s;
  return (p) => ({ x: (W - dw) / 2 + p.x * dw, y: (H - dh) / 2 + p.y * dh });
}

function leggiMano(lm, gesti, lato) {
  const specchio = specchiata ? (p) => ({ x: 1 - p.x, y: p.y }) : (p) => ({ x: p.x, y: p.y });
  const misura = dist(lm[0], lm[9]) || 0.1;
  const palmo = [0, 5, 9, 13, 17].reduce((s, i) => { const p = specchio(lm[i]); return { x: s.x + p.x / 5, y: s.y + p.y / 5 }; }, { x: 0, y: 0 });
  const gesto = gesti?.[0];
  return {
    lm: lm.map(specchio), lato, palmo, indice: specchio(lm[8]), misura,
    pinzaValore: dist(lm[4], lm[8]) / misura,
    indiceSu: dist(lm[8], lm[0]) > dist(lm[6], lm[0]) * 1.12,
    gesto: gesto && gesto.score > 0.55 ? gesto.categoryName : 'None',
  };
}

function disegna(tela, video, mani, colore) {
  const W = tela.clientWidth, H = tela.clientHeight;
  if (tela.width !== W * devicePixelRatio) { tela.width = W * devicePixelRatio; tela.height = H * devicePixelRatio; }
  const c = tela.getContext('2d');
  if (!c) return;  // non è una tela 2D: niente scheletro, ma il riconoscimento va avanti
  c.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
  c.clearRect(0, 0, W, H);
  const a = mappatura(video, tela);
  for (const m of mani) {
    const p = m.lm.map(a);
    c.strokeStyle = colore || 'rgba(103, 232, 249, .85)'; c.lineWidth = 3; c.lineCap = 'round';
    c.beginPath();
    for (const [i, j] of OSSA) { c.moveTo(p[i].x, p[i].y); c.lineTo(p[j].x, p[j].y); }
    c.stroke();
    c.fillStyle = m.pinza ? '#f0abfc' : '#a855f7';
    for (const i of [4, 8]) { c.beginPath(); c.arc(p[i].x, p[i].y, m.pinza ? 9 : 6, 0, Math.PI * 2); c.fill(); }
  }
}

// Avvia telecamera e riconoscimento. `suMani(mani)` riceve ogni fotogramma le mani viste (0, 1 o 2).
// Il ciclo usa un timer e non requestAnimationFrame: così continua anche con la finestra dietro ad altre. Guarda ogni
// immagine nuova appena arriva (fino a 60 al secondo), con i punti della mano lisciati (vedi mani_lisce.js); qui il
// filtro è leggero, perché il puntatore ha già il suo
// `altro`: un video che arriva da fuori (la fotocamera del telefono) al posto della webcam
export async function avvia({ video, tela, suMani, altro = null }) {
  const flusso = altro || window.__fotocameraProva || await navigator.mediaDevices.getUserMedia({
    video: { ...VIDEO_MANI, facingMode: 'user' }, audio: false,
  });
  video.srcObject = flusso; video.muted = true; video.playsInline = true;
  await video.play().catch(() => {});
  const r = await prepara();
  const pinze = {};
  const liscia = lisciatoreMani({ minimo: 2.5, beta: 8 }), passo = ritmo();
  let vivo = true, ultimo = -1, vuoti = 0, viste = [];
  const ciclo = () => {
    if (!vivo) return;
    try {
      const adesso = performance.now();
      if (video.readyState >= 2 && video.currentTime !== ultimo && passo.pronto(adesso)) {
        ultimo = video.currentTime;
        const ris = liscia.liscia(r.recognizeForVideo(video, adesso), adesso);
        passo.misura(adesso, performance.now());
        const mani = (ris.landmarks || []).map((lm, i) => leggiMano(lm, ris.gestures?.[i],
          ris.handedness?.[i]?.[0]?.categoryName || String(i)));
        for (const m of mani) {
          // la pinza con un po' di margine, se no "sfarfalla" tra chiusa e aperta. Nel pugno pollice e indice sono
          // vicini anche loro (provato su foto: pugno 0,20, pinza 0,06): il pugno non è mai una pinza
          const pugno = m.gesto === 'Closed_Fist';
          pinze[m.lato] = !pugno && (pinze[m.lato] ? m.pinzaValore < 0.4 : m.pinzaValore < 0.16);
          m.pinza = pinze[m.lato];
        }
        vuoti = mani.length ? 0 : vuoti + 1;
        if (vuoti > 15) for (const k of Object.keys(pinze)) delete pinze[k];
        if (mani.length || vuoti > 15) viste = mani;  // le ultime mani viste (per «cos'è questo che indico?»)
        suMani(mani);
        disegna(tela, video, mani);
      }
    } catch (e) { console.warn('mani', e); }
    setTimeout(ciclo, 12);
  };
  ciclo();
  return {
    mani: () => viste,
    ferma() {
      vivo = false;
      if (flusso !== window.__fotocameraProva && flusso !== altro) flusso.getTracks().forEach((t) => t.stop());
      video.srcObject = null;
    },
  };
}

// --- «Cos'è questo?»: la foto di quello che indichi ------------------------------------------------------------
// Come «mira e ritaglia»: attorno alla punta del dito (un po' oltre, dove sta la cosa indicata) si ritaglia un
// quadrato e lo si ingrandisce. Un'unica immagine: a sinistra la scena intera con un cerchio sul dito, a destra
// l'ingrandimento. Senza mano: il centro dell'immagine (la cosa tenuta davanti alla webcam).
export function ritaglioIndicato(W, H, mani = []) {
  const m = mani.find((x) => x.indiceSu) || mani[0];
  let cx = W / 2, cy = H / 2, lato = Math.min(W, H) * 0.6, punta = null;
  if (m) {
    const vero = (p) => ({ x: (specchiata ? 1 - p.x : p.x) * W, y: p.y * H });  // m.lm è come sullo schermo: si torna indietro
    const n = vero(m.lm[5]), p = vero(m.lm[8]), polso = vero(m.lm[0]);
    const misura = Math.hypot(n.x - polso.x, n.y - polso.y) || 60;
    if (m.indiceSu) {
      const dx = p.x - n.x, dy = p.y - n.y, lung = Math.hypot(dx, dy) || 40;
      cx = p.x + dx / lung * misura * 0.55; cy = p.y + dy / lung * misura * 0.55;
      lato = misura * 2.2;
      punta = p;
    } else {  // la mano tiene qualcosa: il centro della mano, un po' più largo
      cx = (n.x + polso.x) / 2; cy = (n.y + polso.y) / 2;
      lato = misura * 3;
    }
    lato = Math.min(Math.max(lato, 160), Math.min(W, H));
  }
  cx = tra(cx, lato / 2, W - lato / 2); cy = tra(cy, lato / 2, H - lato / 2);
  return { x: cx - lato / 2, y: cy - lato / 2, lato, punta };
}

export function fotoIndicata(video, mani = []) {
  const W = video.videoWidth, H = video.videoHeight;
  if (!W || !H) return Promise.resolve(null);
  const r = ritaglioIndicato(W, H, mani), A = 640;
  const tela = document.createElement('canvas');
  tela.width = A * 2; tela.height = A;
  const c = tela.getContext('2d');
  c.fillStyle = '#05010d'; c.fillRect(0, 0, A * 2, A);
  const s = Math.min(A / W, A / H), ox = (A - W * s) / 2, oy = (A - H * s) / 2;
  c.drawImage(video, ox, oy, W * s, H * s);
  c.lineWidth = 4; c.strokeStyle = '#67e8f9';
  c.strokeRect(ox + r.x * s, oy + r.y * s, r.lato * s, r.lato * s);
  if (r.punta) {
    c.strokeStyle = '#f0abfc';
    c.beginPath(); c.arc(ox + r.punta.x * s, oy + r.punta.y * s, 14, 0, Math.PI * 2); c.stroke();
  }
  c.drawImage(video, r.x, r.y, r.lato, r.lato, A, 0, A, A);
  return new Promise((ok) => tela.toBlob(ok, 'image/jpeg', 0.9));
}

// Senza il riquadro delle mani aperto: accende la webcam un attimo, cerca la mano, scatta e spegne
export async function fotografaMano() {
  const video = document.createElement('video');
  video.muted = true; video.playsInline = true;
  const flusso = window.__fotocameraProva || await navigator.mediaDevices.getUserMedia({
    video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: 'user' }, audio: false,
  });
  try {
    video.srcObject = flusso;
    await video.play().catch(() => {});
    const r = await prepara();
    await new Promise((ok) => setTimeout(ok, 500));  // la webcam si regola sulla luce
    let mani = [];
    const fine = performance.now() + 1800;
    while (performance.now() < fine) {
      if (video.readyState >= 2) {
        const ris = r.recognizeForVideo(video, performance.now());
        mani = (ris.landmarks || []).map((lm, i) => leggiMano(lm, ris.gestures?.[i], ris.handedness?.[i]?.[0]?.categoryName || String(i)));
        if (mani.some((m) => m.indiceSu)) break;
      }
      await new Promise((ok) => setTimeout(ok, 70));
    }
    return await fotoIndicata(video, mani);
  } finally {
    if (flusso !== window.__fotocameraProva) flusso.getTracks().forEach((t) => t.stop());
    video.srcObject = null;
  }
}

// --- Modo «finestre» ---------------------------------------------------------------------------------------
// I gesti vanno tenuti un attimo (cerchio che si riempie), e dopo ogni azione c'è una pausa: niente incidenti.
const GESTI = {
  Closed_Fist: ['riduci', 900, '✊ Riduco a icona'], Open_Palm: ['riapri', 1000, '🖐️ Riapro'],
  Victory: ['ingrandisci', 1000, '✌️ Ingrandisco'], Thumb_Down: ['chiudi', 1600, '👎 Chiudo'],
  Thumb_Up: ['fissa', 1000, '👍 Sempre davanti'], ILoveYou: ['angolino', 1000, '🤟 Nell\'angolino'],
};
const RISULTATO = {  // quando lo stesso gesto «torna indietro»
  fissa: (r) => (r.fissata ? null : '👍 Non più sempre davanti'),
  angolino: (r) => (r.angolino ? null : '🤟 Tornata com\'era'),
};
// la zona comoda della telecamera che diventa tutto lo schermo (non serve arrivare ai bordi); «🎯 Calibra» la cambia
const ZONA = { x0: 0.15, y0: 0.18, x1: 0.85, y1: 0.76 };
const CHIAVE_ZONA = 'mani_zona';
const PERDONO = 10;          // immagini senza mano prima di lasciare la finestra (un attimo di mano mossa o al buio)
const CLIC_MS = 380;         // una pinza più breve di così, senza muoversi, è un clic
const LANCIO = 2.4;          // velocità (schermi al secondo) oltre la quale lasciare la presa «lancia» la finestra
const PASSO_SCORRI = 0.035;  // quanto salire o scendere con due dita per uno scatto di rotella
const PASSATA = 0.22;        // quanto spostare di lato la mano aperta, in fretta, per mettere la finestra a metà schermo
const DUE_PALMI_MS = 1100;   // due mani aperte tenute ferme così a lungo: il desktop

export function zonaSalvata() {
  try {
    const z = JSON.parse(localStorage.getItem(CHIAVE_ZONA) || 'null');
    if (z && z.x1 - z.x0 >= 0.15 && z.y1 - z.y0 >= 0.15) return z;
  } catch { /* niente zona salvata */ }
  return { ...ZONA };
}

// Il filtro «un euro»: a mano quasi ferma il puntatore sta fermo (niente tremolio), a mano veloce segue subito
function filtroEuro(minimo = 1.0, beta = 6, taglioD = 1) {
  let x = null, dx = 0, t0 = 0;
  const alfa = (taglio, dt) => 1 / (1 + 1 / (2 * Math.PI * taglio * dt));
  return (v, t) => {
    if (x === null || t - t0 > 500) { x = v; dx = 0; t0 = t; return v; }
    const dt = Math.max((t - t0) / 1000, 1e-3);
    t0 = t;
    dx += alfa(taglioD, dt) * ((v - x) / dt - dx);
    x += alfa(minimo + beta * Math.abs(dx), dt) * (v - x);
    return x;
  };
}

// la velocità più alta, in orizzontale, negli ultimi istanti (schermi al secondo): chi «lancia» apre la pinza mentre
// la mano corre o appena dopo, e il puntatore al bordo dello schermo non si muove più: si guarda la mano, non lui
function velocitaLancio(scia, adesso) {
  let meglio = 0;
  for (let i = 3; i < scia.length; i++) {
    if (adesso - scia[i].t > 260) continue;
    const a = scia[i - 3], b = scia[i], dt = (b.t - a.t) / 1000;
    if (dt <= 0) continue;
    const v = (b.x - a.x) / dt;
    if (Math.abs(v) > Math.abs(meglio)) meglio = v;
  }
  return meglio;
}

// `opzioni.ora`: l'orologio (per le prove); `opzioni.zona`: la zona comoda (se no quella calibrata)
export function comandaFinestre(manda, stato, opzioni = {}) {
  const ora = opzioni.ora || (() => performance.now());
  let zona = opzioni.zona || zonaSalvata();
  const fx = filtroEuro(), fy = filtroEuro();
  let puntatore = null, presa = false, inPresa = false, tieni = null, pausaFino = 0, inVolo = false, ultimoPalmo = null;
  let perse = 0, pinza = null, scia = [], misura = null, scorri = null, passata = [], calibra = null;
  const leggero = async (azione, p) => {  // il cursore: se il comando prima non è finito, si salta
    if (inVolo) return null;
    inVolo = true;
    try { return await manda(azione, p); } finally { inVolo = false; }
  };
  // il punto della mano che fa da puntatore: la nocca dell'indice, che resta ferma quando si stringe la pinza
  // (la punta del dito scende verso il pollice e il clic cadrebbe più in basso)
  const nocca = (m) => m.lm?.[5] || m.indice;
  const sulloSchermo = (p, libero = false) => {
    const x = (p.x - zona.x0) / (zona.x1 - zona.x0), y = (p.y - zona.y0) / (zona.y1 - zona.y0);
    return libero ? { x, y } : { x: tra(x), y: tra(y) };
  };
  const fineMisura = () => { if (misura) { misura = null; if (presa) manda('fine_misura', puntatore); } };
  const lasciaTutto = () => {
    if (presa) { presa = false; manda('lascia'); }
    misura = null; pinza = null; scia = []; tieni = null; scorri = null; passata = [];
  };

  function calibrazione(m) {
    const stretta = m.pinza && !calibra.stretta;
    calibra.stretta = m.pinza;
    const passi = ['🎯 Mano dove vuoi l\'angolo in alto a sinistra, poi 🤏 pinza',
      '🎯 Ora l\'angolo in basso a destra, poi 🤏 pinza'];
    stato({ testo: passi[calibra.punti.length], progresso: calibra.punti.length / 2 });
    if (!stretta) return;
    calibra.punti.push({ ...nocca(m) });
    if (calibra.punti.length < 2) return;
    const [a, b] = calibra.punti;
    const nuova = { x0: Math.min(a.x, b.x), y0: Math.min(a.y, b.y), x1: Math.max(a.x, b.x), y1: Math.max(a.y, b.y) };
    calibra = null;
    if (nuova.x1 - nuova.x0 < 0.15 || nuova.y1 - nuova.y0 < 0.15) {
      stato({ testo: '⚠️ Angoli troppo vicini: allarga di più le mani e ripremi «🎯 Calibra»', fatto: true });
      return;
    }
    zona = nuova;
    try { localStorage.setItem(CHIAVE_ZONA, JSON.stringify(zona)); } catch { /* resta solo per adesso */ }
    pausaFino = ora() + 1000;
    stato({ testo: '🎯 Calibrato ✓', fatto: true });
  }

  const suMani = (mani) => {
    const adesso = ora();
    // la mano principale è quella più vicina a dove stava (MediaPipe a volte scambia l'ordine delle due mani)
    let m = mani[0] || null, altra = mani[1] || null;
    if (m && altra && ultimoPalmo && dist(altra.palmo, ultimoPalmo) < dist(m.palmo, ultimoPalmo)) [m, altra] = [altra, m];
    if (!m) {
      // qualche immagine senza mano (mossa, al buio) non lascia cadere la finestra a metà strada
      if (++perse === PERDONO) { lasciaTutto(); ultimoPalmo = null; stato(null); }
      return;
    }
    perse = 0;
    const mosso = ultimoPalmo ? dist(m.palmo, ultimoPalmo) : 0;  // quanto si è mossa dall'ultima immagine
    ultimoPalmo = m.palmo;
    if (calibra) { calibrazione(m); return; }
    const qui = sulloSchermo(nocca(m));
    // con due dita alzate il puntatore resta fermo: le due dita servono a scorrere la finestra sotto di lui
    if (m.pinza || (m.indiceSu && m.gesto !== 'Victory')) puntatore = { x: fx(qui.x, adesso), y: fy(qui.y, adesso) };
    if (!puntatore) { stato({ testo: '☝️ Alza l\'indice per muovere il puntatore' }); return; }

    // due mani a pinza mentre una tiene la finestra: allargandole o stringendole la finestra cresce o rimpicciolisce
    if (presa && !inPresa && m.pinza && altra?.pinza) {
      const d = dist(nocca(m), nocca(altra)) || 0.01;
      const centro = sulloSchermo({ x: (nocca(m).x + nocca(altra).x) / 2, y: (nocca(m).y + nocca(altra).y) / 2 });
      if (!misura) misura = { d0: d, f: 1 };
      const f = d / misura.d0;
      if (Math.abs(f - misura.f) > 0.01) {
        misura.f = f;
        leggero('misura', { ...centro, valore: f });
      }
      stato({ testo: `🤲 ${f >= 1 ? 'Ingrandisco' : 'Rimpicciolisco'} ${Math.round(f * 100)}%`, progresso: tra(f / 2) });
      pinza && (pinza.mosso = true);  // non è un clic
      return;
    }
    if (misura) fineMisura();

    if (m.pinza) {
      tieni = null; scorri = null; passata = [];
      if (!pinza) pinza = { inizio: adesso, p: puntatore, mosso: false, tentato: false };
      const libero = sulloSchermo(nocca(m), true);
      scia.push({ t: adesso, x: libero.x });
      while (scia.length && adesso - scia[0].t > 400) scia.shift();
      // ferma, la pinza potrebbe essere un clic: la finestra si muove solo quando la mano si muove davvero
      if (!pinza.mosso && dist(puntatore, pinza.p) > 0.012) pinza.mosso = true;
      if (!pinza.tentato) {  // una sola presa per pinza: sul desktop non si riprova a ogni immagine
        pinza.tentato = true; presa = true; inPresa = true;
        const questa = pinza;
        manda('afferra', puntatore).then((r) => {
          inPresa = false;
          if (pinza !== questa) return;  // la pinza è già stata lasciata (era un clic) o ne è iniziata un'altra
          if (r?.ok) { stato({ testo: '🤏 Prendo «' + r.titolo + '»' }); return; }
          presa = false;
          if (questa.mosso) stato({ testo: '🤏 ' + (r?.messaggio || 'Niente da prendere') });
        });
      } else if (presa && !inPresa && pinza.mosso) leggero('sposta', puntatore);
      return;
    }
    if (pinza) {
      const breve = !pinza.mosso && adesso - pinza.inizio < CLIC_MS, v = velocitaLancio(scia, adesso), punto = pinza.p;
      pinza = null; scia = [];
      if (presa) {
        presa = false;
        if (!breve && Math.abs(v) > LANCIO) {
          manda('lancia', { ...puntatore, valore: Math.sign(v) }).then((r) => stato({ testo: r?.ok ? `💨 «${r.titolo}» ${r.dove} ✓` : '⚠️ ' + (r?.messaggio || 'Non riuscito'), fatto: true }));
          pausaFino = adesso + 800;
        } else manda('lascia').then(() => { if (!breve) stato(null); });
      }
      if (breve) { manda('clic', punto); stato({ testo: '👆 Clic', fatto: true }); }
      return;
    }

    // due mani aperte e ferme: il desktop (tutte le finestre giù); ancora una volta e tornano su com'erano
    if (m.gesto === 'Open_Palm' && altra?.gesto === 'Open_Palm') {
      passata = [];
      if (adesso <= pausaFino) return;
      if (!tieni || tieni.nome !== 'due_palmi' || mosso > 0.015 || dist(m.palmo, tieni.palmo) > 0.06) {
        tieni = { nome: 'due_palmi', inizio: adesso, palmo: m.palmo };
        return;
      }
      const fatto = (adesso - tieni.inizio) / DUE_PALMI_MS;
      stato({ testo: '🙌 Desktop', progresso: tra(fatto) });
      if (fatto >= 1) {
        tieni = null; pausaFino = adesso + 1800;
        manda('desktop', puntatore).then((r) => stato({
          testo: !r?.ok ? '⚠️ ' + (r?.messaggio || 'Non riuscito')
            : r.desktop ? `🙌 Giù ${r.quante === 1 ? 'una finestra' : r.quante + ' finestre'} ✓` : `🙌 Rimesse su ${r.quante === 1 ? 'una finestra' : r.quante + ' finestre'} ✓`,
          fatto: true,
        }));
      }
      return;
    }

    // due dita alzate che salgono o scendono: la rotella del mouse
    if (m.gesto === 'Victory') {
      const y = nocca(m).y;
      if (!scorri) scorri = { y };
      const passi = Math.trunc((scorri.y - y) / PASSO_SCORRI);
      if (passi) {
        scorri.y -= passi * PASSO_SCORRI;
        scorri.fatto = true;
        tieni = null;  // chi scorre non sta chiedendo di ingrandire
        manda('scorri', { ...puntatore, valore: passi });
        stato({ testo: passi > 0 ? '✌️ Scorro in su' : '✌️ Scorro in giù' });
        return;
      }
      if (scorri.fatto) return;  // finché le due dita restano alzate, niente «ingrandisci» dopo aver scorso
    } else scorri = null;

    // mano aperta passata di lato, in fretta: la finestra sotto il puntatore a metà schermo da quella parte
    if (m.gesto === 'Open_Palm' && adesso > pausaFino) {
      passata.push({ t: adesso, x: m.palmo.x, y: m.palmo.y, p: puntatore });
      while (passata.length && adesso - passata[0].t > 320) passata.shift();
      const a = passata[0], dx = m.palmo.x - a.x, dy = m.palmo.y - a.y;
      if (Math.abs(dx) > PASSATA && Math.abs(dy) < Math.abs(dx) * 0.5) {
        passata = []; tieni = null; pausaFino = adesso + 1200;
        manda('affianca', { ...a.p, valore: Math.sign(dx) }).then((r) => stato({ testo: r?.ok ? `🖐️ «${r.titolo}» ${r.dove} ✓` : '⚠️ ' + (r?.messaggio || 'Non riuscito'), fatto: true }));
        return;
      }
    } else passata = [];

    const g = GESTI[m.gesto];
    if (g && adesso > pausaFino) {
      // un gesto vale solo con la mano ferma: chi muove il puntatore a mano aperta non riapre niente per sbaglio
      if (!tieni || tieni.nome !== m.gesto || mosso > 0.012 || dist(m.palmo, tieni.palmo) > 0.05) {
        tieni = { nome: m.gesto, inizio: adesso, palmo: m.palmo };
        if (m.indiceSu && m.gesto !== 'Victory') leggero('cursore', puntatore);
        return;
      }
      const fatto = (adesso - tieni.inizio) / g[1];
      stato({ testo: g[2], progresso: tra(fatto) });
      if (fatto >= 1) {
        tieni = null; pausaFino = adesso + 1500;
        manda(g[0], puntatore).then((r) => {
          const testo = (r?.ok && RISULTATO[g[0]]?.(r)) || g[2];
          stato({ testo: r?.ok ? `${testo}${r.titolo ? ' «' + r.titolo + '»' : ''} ✓` : '⚠️ ' + (r?.messaggio || 'Non riuscito'), fatto: true });
        });
      }
      return;
    }
    tieni = null;
    if (m.indiceSu) { leggero('cursore', puntatore); stato({ testo: '☝️ Puntatore' }); }
  };
  suMani.calibra = () => { lasciaTutto(); calibra = { punti: [], stretta: true }; stato({ testo: '🎯 Apri la mano…' }); };
  suMani.zona = () => ({ ...zona });
  return suMani;
}

// --- Modo «3d»: il modello tra le mani ------------------------------------------------------------------------
export async function modella3D({ contenitore, video, url, avvisa }) {
  const THREE = await import('three');
  const { STLLoader } = await import('three/addons/loaders/STLLoader.js');
  const { STLExporter } = await import('three/addons/exporters/STLExporter.js');
  const { mergeVertices } = await import('three/addons/utils/BufferGeometryUtils.js');

  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(devicePixelRatio); renderer.setClearColor(0x000000, 0);
  contenitore.appendChild(renderer.domElement);
  const scena = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 100); camera.position.set(0, 0, 6);
  scena.add(new THREE.HemisphereLight(0xf3e8ff, 0x2e1065, 1.4));
  const luce = new THREE.DirectionalLight(0xffffff, 1.8); luce.position.set(2, 3, 4); scena.add(luce);
  const gruppo = new THREE.Group(); scena.add(gruppo);  // lo tengono le mani: posizione, grandezza, inclinazione
  const materiale = new THREE.MeshStandardMaterial({ color: 0xc084fc, roughness: 0.55, metalness: 0.08 });
  let mesh = null;

  const sistema = (g) => {  // vertici in comune (per modellare), centrato, raggio 1
    g.deleteAttribute('normal'); if (g.attributes.uv) g.deleteAttribute('uv');
    const u = mergeVertices(g, 1e-4); u.center(); u.computeBoundingSphere();
    const s = 1 / (u.boundingSphere.radius || 1); u.scale(s, s, s);
    u.computeVertexNormals(); u.computeBoundingSphere();
    return u;
  };
  // dettaglio 40: circa 17.000 punti, abbastanza fini per modellare (in three.js 0.160 il dettaglio è per lato)
  const argilla = () => sistema(new THREE.IcosahedronGeometry(1, 40));
  const metti = (g) => {
    if (mesh) { gruppo.remove(mesh); mesh.geometry.dispose(); }
    mesh = new THREE.Mesh(g, materiale); gruppo.add(mesh);
  };
  if (url) {
    try { const g = await new STLLoader().loadAsync(url); g.rotateX(-Math.PI / 2); metti(sistema(g)); } catch { metti(argilla()); }
  } else metti(argilla());

  const segni = ['#67e8f9', '#f0abfc'].map((c) => {  // dove toccano le dita quando si modella
    const s = new THREE.Mesh(new THREE.SphereGeometry(0.05, 16, 12), new THREE.MeshBasicMaterial({ color: c }));
    s.visible = false; scena.add(s); return s;
  });
  const adatta = () => {
    const w = contenitore.clientWidth, h = contenitore.clientHeight;
    renderer.setSize(w, h); camera.aspect = w / (h || 1); camera.updateProjectionMatrix();
  };
  const osserva = new ResizeObserver(adatta); osserva.observe(contenitore); adatta();

  const raggio = new THREE.Raycaster(), piano = new THREE.Plane(new THREE.Vector3(0, 0, 1), 0);
  const ndc = (p) => new THREE.Vector2((p.x / contenitore.clientWidth) * 2 - 1, -(p.y / contenitore.clientHeight) * 2 + 1);
  const sulPiano = (p) => { raggio.setFromCamera(ndc(p), camera); return raggio.ray.intersectPlane(piano, new THREE.Vector3()); };
  const meta = { pos: new THREE.Vector3(), scala: 1, rollio: 0 };
  let modo = 'tieni', girando = null, sporco = 0, vivo = true;

  const scolpisci = (colpo, verso) => {  // spinge dentro (indice) o tira fuori (pinza) l'argilla vicino al dito
    // ogni punto si sposta lungo la sua direzione (mescolata a quella del tocco): bozzi e fossette morbidi
    const pos = mesh.geometry.attributes.position, nor = mesh.geometry.attributes.normal, n = colpo.face.normal;
    const c = mesh.worldToLocal(colpo.point.clone());
    const r = 0.24, r2 = r * r, forza = 0.012 * verso;
    for (let i = 0; i < pos.count; i++) {
      const dx = pos.getX(i) - c.x, dy = pos.getY(i) - c.y, dz = pos.getZ(i) - c.z, d2 = dx * dx + dy * dy + dz * dz;
      if (d2 < r2) {
        const f = (1 - d2 / r2) ** 2 * forza;
        const nx = (nor.getX(i) + n.x) / 2, ny = (nor.getY(i) + n.y) / 2, nz = (nor.getZ(i) + n.z) / 2;
        pos.setXYZ(i, pos.getX(i) + nx * f, pos.getY(i) + ny * f, pos.getZ(i) + nz * f);
      }
    }
    pos.needsUpdate = true; sporco++;
  };

  const suMani = (mani) => {
    const a = mappatura(video, contenitore);
    const punti = mani.map((m) => ({ ...m, P: a(m.palmo), I: a(m.indice) }));
    segni.forEach((s) => { s.visible = false; });
    if (modo === 'tieni') {
      if (punti.length >= 2) {  // il modello sta tra le due mani: in mezzo, grande quanto la distanza, inclinato
        const [s, d] = punti.slice(0, 2).sort((x, y) => x.P.x - y.P.x).map((p) => sulPiano(p.P));
        if (s && d) {
          meta.pos.copy(s).add(d).multiplyScalar(0.5);
          meta.scala = tra(s.distanceTo(d) * 0.42, 0.25, 4);
          meta.rollio = Math.atan2(d.y - s.y, d.x - s.x);
        }
        girando = null;
      } else if (punti.length === 1 && punti[0].pinza) {  // una mano a pinza: lo giri come tra le dita
        const p = punti[0].I;
        if (girando) { mesh.rotation.y += (p.x - girando.x) * 0.012; mesh.rotation.x += (p.y - girando.y) * 0.012; }
        girando = p;
      } else girando = null;
    } else {
      punti.forEach((m, i) => {
        if (!m.pinza && !m.indiceSu) return;
        raggio.setFromCamera(ndc(m.I), camera);
        const colpo = raggio.intersectObject(mesh, false)[0];
        const s = segni[m.pinza ? 1 : 0];
        if (colpo) { scolpisci(colpo, m.pinza ? 1 : -1); s.position.copy(colpo.point); s.visible = true; } else {
          const p = sulPiano(m.I); if (p) { s.position.copy(p); s.visible = true; }
        }
        if (i > 1) s.visible = false;
      });
    }
  };

  let prima = performance.now();
  (function disegna() {
    if (!vivo) return;
    // lo stesso inseguimento morbido a qualsiasi frequenza dello schermo (60, 144 Hz…): conta il tempo passato
    const adesso = performance.now(), k = 1 - Math.exp(-Math.min(adesso - prima, 100) / 55);
    prima = adesso;
    gruppo.position.lerp(meta.pos, k);
    const sc = gruppo.scale.x + (meta.scala - gruppo.scale.x) * k; gruppo.scale.setScalar(sc);
    gruppo.rotation.z += (meta.rollio - gruppo.rotation.z) * k;
    if (sporco && sporco % 3 === 0) { mesh.geometry.computeVertexNormals(); mesh.geometry.computeBoundingSphere(); }
    renderer.render(scena, camera);
    requestAnimationFrame(disegna);
  })();

  return {
    suMani,
    get modo() { return modo; },
    cambiaModo() { modo = modo === 'tieni' ? 'modella' : 'tieni'; girando = null; return modo; },
    nuovaArgilla() { metti(argilla()); mesh.rotation.set(0, 0, 0); },
    async salva() {  // in millimetri (circa 10 cm), dritto per la stampa
      mesh.geometry.computeVertexNormals();
      const g = mesh.geometry.clone().rotateX(Math.PI / 2); g.scale(50, 50, 50);
      const dati = new STLExporter().parse(new THREE.Mesh(g), { binary: true });
      g.dispose();
      const r = await fetch('/api/mani/salva', { method: 'POST', body: dati.buffer || dati });
      return r.json();
    },
    ferma() { vivo = false; osserva.disconnect(); renderer.dispose(); mesh?.geometry.dispose(); renderer.domElement.remove(); avvisa?.(null); },
    _mesh: () => mesh, _gruppo: gruppo,  // per le prove
  };
}

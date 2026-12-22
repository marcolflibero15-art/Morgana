// Mani più ferme e più pronte. Ogni punto della mano passa da un filtro «un euro»: quando la mano è quasi ferma il
// punto non trema, quando si muove lo segue subito. Il filtro tiene anche la velocità di ogni punto: tra un'immagine
// della telecamera e l'altra la mano si può disegnare dove sta andando (fino a pochi centesimi di secondo avanti), così
// sullo schermo si muove a ogni fotogramma e non a scatti.
// Lo usano le mani sul PC (mani.js) e l'ologramma (ologramma.js), anche dentro l'app del telefono.

const DUE_PI = Math.PI * 2;
const alfa = (taglio, dt) => { const r = 1 / (DUE_PI * taglio); return 1 / (1 + r / dt); };

// minimo: quanto è morbido a mano ferma (più basso = più fermo); beta: quanto si sveglia quando la mano corre
export function filtroEuro(minimo = 1.4, beta = 5, taglioD = 1.2) {
  let x = null, dx = 0, t0 = 0;
  const f = (v, t) => {
    if (x === null || t - t0 > 300) { x = v; dx = 0; t0 = t; return v; }
    const dt = Math.max((t - t0) / 1000, 1 / 240);
    t0 = t;
    const d = (v - x) / dt;
    dx += alfa(taglioD, dt) * (d - dx);
    const taglio = minimo + beta * Math.abs(dx);
    x += alfa(taglio, dt) * (v - x);
    return x;
  };
  f.velocita = () => dx;  // unità al secondo
  f.azzera = () => { x = null; dx = 0; };
  return f;
}

// Il lisciatore: riceve il risultato del riconoscimento (landmarks, worldLandmarks, handedness, gestures) e ne
// restituisce uno uguale, con i punti lisciati. Le mani si riconoscono dal lato (destra o sinistra); una mano che non
// si vede da un po' riparte da zero, così ricomparendo altrove non «scivola» dal posto vecchio.
export function lisciatoreMani({ minimo = 1.4, beta = 5 } = {}) {
  const tracce = new Map();
  const traccia = (chiave) => {
    let tr = tracce.get(chiave);
    if (!tr) {
      tr = { visto: 0, lm: Array.from({ length: 21 }, () => [filtroEuro(minimo, beta), filtroEuro(minimo, beta), filtroEuro(minimo, beta)]),
             mondo: Array.from({ length: 21 }, () => [filtroEuro(minimo, beta), filtroEuro(minimo, beta), filtroEuro(minimo, beta)]) };
      tracce.set(chiave, tr);
    }
    return tr;
  };
  const passa = (punti, filtri, t) => punti.map((p, i) => {
    const [fx, fy, fz] = filtri[i];
    return { ...p, x: fx(p.x, t), y: fy(p.y, t), z: fz(p.z || 0, t) };
  });
  return {
    liscia(ris, t = performance.now()) {
      if (!ris?.landmarks?.length) return ris;
      const usate = new Set();
      const lm = [], mondo = [];
      ris.landmarks.forEach((punti, i) => {
        let chiave = ris.handedness?.[i]?.[0]?.categoryName || String(i);
        if (usate.has(chiave)) chiave += '+' + i;  // due mani con lo stesso lato (capita): restano separate
        usate.add(chiave);
        const tr = traccia(chiave);
        if (t - tr.visto > 250) { for (const f of [...tr.lm, ...tr.mondo]) f.forEach((x) => x.azzera()); }
        tr.visto = t;
        lm.push(passa(punti, tr.lm, t));
        const w = ris.worldLandmarks?.[i];
        mondo.push(w ? passa(w, tr.mondo, t) : w);
      });
      return { ...ris, landmarks: lm, worldLandmarks: ris.worldLandmarks ? mondo : ris.worldLandmarks };
    },
  };
}

// Dove saranno i punti tra `avanti` millisecondi, dalla velocità misurata tra le ultime due immagini (punti sullo
// schermo, in pixel). La spinta si spegne da sola dopo pochi centesimi di secondo: una mano che si ferma di colpo non
// «sorpassa». Quando arriva una misura nuova la mano disegnata non salta al suo posto: ci scivola in un attimo, così
// resta fluida anche dove il riconoscimento è lento (un telefono economico: dieci o quindici misure al secondo).
// t: quando è stata presa l'immagine; ora: quando arriva il risultato (se il riconoscimento lavora a parte)
export function previsore() {
  let prima = null, adesso = null, vel = null, scarto = null, arrivo = 0, passo = 30;
  const dove = (t) => {
    if (!vel) return adesso.punti;
    const spinta = Math.min(Math.max(passo * 1.2, 40), 80), avanti = Math.min(Math.max(t - adesso.t, 0), 200);
    const k = spinta * (1 - Math.exp(-avanti / spinta));
    return k ? adesso.punti.map((p, i) => ({ ...p, x: p.x + vel[i].x * k, y: p.y + vel[i].y * k })) : adesso.punti;
  };
  const punti = (t = performance.now()) => {
    if (!adesso) return null;
    const p = dove(t);
    if (!scarto) return p;
    const q = Math.exp(-(t - arrivo) / Math.min(Math.max(passo * 0.45, 8), 40));
    if (q < 0.02) { scarto = null; return p; }
    return p.map((v, i) => ({ ...v, x: v.x + scarto[i].x * q, y: v.y + scarto[i].y * q }));
  };
  return {
    aggiorna(nuovi, t, ora = t) {
      if (!nuovi) { prima = adesso = vel = scarto = null; return; }
      const visti = adesso && adesso.punti.length === nuovi.length && t - adesso.t < 320 ? punti(ora) : null;
      prima = adesso; adesso = { punti: nuovi, t };
      if (!visti || t <= prima.t) { vel = null; scarto = null; return; }
      const dt = t - prima.t;
      passo = passo * 0.6 + Math.min(dt, 200) * 0.4;
      const n = nuovi.map((p, i) => ({ x: (p.x - prima.punti[i].x) / dt, y: (p.y - prima.punti[i].y) / dt }));
      vel = vel && vel.length === n.length
        ? vel.map((v, i) => ({ x: v.x * 0.45 + n[i].x * 0.55, y: v.y * 0.45 + n[i].y * 0.55 })) : n;
      arrivo = ora;
      const la = dove(ora);
      scarto = visti.map((v, i) => ({ x: v.x - la[i].x, y: v.y - la[i].y }));
    },
    punti,
  };
}

// Il ritmo del riconoscimento: si guarda ogni immagine nuova della telecamera, ma se il riconoscimento costa troppo
// (computer lento, scheda video occupata dalla voce) si salta qualche immagine invece di rallentare tutto il resto
export function ritmo() {
  let costo = 6, prossima = 0;
  return {
    pronto(t) { return t >= prossima; },
    misura(inizio, fine) {
      costo = costo * 0.85 + (fine - inizio) * 0.15;
      prossima = fine + Math.max(0, costo * 1.8 - 10);
    },
    get costo() { return costo; },
  };
}

// La telecamera a 60 immagini al secondo se ce la fa (meno ritardo tra la mano e lo schermo), altrimenti quello che dà
export const VIDEO_MANI = { width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 60, max: 60 } };
// sul telefono 30 bastano: a 60 la fotocamera e lo schermo si mangiano la scheda video che serve all'ologramma
export const VIDEO_TELEFONO = { width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 30, max: 30 } };

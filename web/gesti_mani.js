// Una lingua sola per le mani, uguale per modellare e per l'ologramma. Una mano può essere soltanto:
//   libera  → non succede niente: si può riposare, parlare, grattarsi il naso
//   pinza   → pollice e indice uniti
//   pugno   → chiusa
// Contano le forme della mano misurate sui punti in pixel (con l'immagine schiacciata di una webcam larga la stessa pinza
// verrebbe diversa a mano dritta o inclinata), e uno stato cambia solo se dura un attimo: niente sfarfallii.

const d = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
const mezzo = (a, b) => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });

// p: i 21 punti della mano in pixel; gesto: quello riconosciuto dal modello («Closed_Fist», «Pointing_Up»…)
export function formaMano(p, gesto = 'None') {
  // la grandezza della mano: la lunghezza del palmo o la sua larghezza, quella che si vede meglio (di scorcio una si accorcia)
  const misura = Math.max(d(p[0], p[9]), d(p[5], p[17]) * 1.3, 1);
  const palmo = [0, 5, 9, 13, 17].reduce((s, i) => ({ x: s.x + p[i].x / 5, y: s.y + p[i].y / 5 }), { x: 0, y: 0 });
  const piega = (punta) => d(p[punta], p[0]) / Math.max(d(p[punta - 2], p[0]), 1);  // sotto 1: la punta è tornata verso il polso
  const chiuse = [12, 16, 20].filter((f) => piega(f) < 0.98).length, indice = piega(8);
  return {
    misura, palmo, apertura: d(p[4], p[8]) / misura, chiuse, piegaIndice: indice, puntoPinza: mezzo(p[4], p[8]),
    // nel pugno l'indice torna in fondo al palmo; nella pinza, anche con le altre dita chiuse, resta fuori
    pugno: indice < 0.97 && (gesto === 'Closed_Fist' || (indice < 0.84 && chiuse === 3)),
    puntato: gesto === 'Pointing_Up' || (indice > 1.12 && chiuse === 3),
    gesto,
  };
}

function statoDi(f, prima) {
  if (prima === 'pugno') { if (f.pugno || (f.piegaIndice < 1.02 && f.chiuse >= 2)) return 'pugno'; } else if (f.pugno) return 'pugno';
  return f.apertura < (prima === 'pinza' ? 0.44 : 0.25) ? 'pinza' : 'libera';
}

// Segue le mani da un'immagine all'altra (le riconosce da dove stavano, non solo da «destra» e «sinistra», che ogni tanto si
// scambiano) e dice per ognuna lo stato, se è appena cominciato e se la presa è appena stata lasciata.
// Una mano che sparisce un attimo (mossa, al buio) tiene la presa per `perdono` millisecondi.
export function lettoreGesti({ conferma = 40, lascia = 90, perdono = 260, nascita = 110 } = {}) {
  let tracce = [], numero = 0;
  return {
    // mani: [{ p: 21 punti in pixel, gesto, lato, … }]; torna una traccia per ogni mano
    leggi(mani, t = performance.now()) {
      const libere = new Set(tracce), nuove = [];
      const coppie = [];
      mani.forEach((m, i) => {
        m.forma = formaMano(m.p, m.gesto);
        for (const h of tracce) {
          const lontano = d(m.forma.palmo, h.palmo) + (m.lato === h.lato ? 0 : m.forma.misura * 0.7);
          if (lontano < Math.max(m.forma.misura, h.forma.misura) * 3) coppie.push([lontano, i, h]);
        }
      });
      const presa = new Set();
      for (const [, i, h] of coppie.sort((a, b) => a[0] - b[0])) {
        if (presa.has(i) || !libere.has(h)) continue;
        presa.add(i); libere.delete(h); nuove.push([mani[i], h]);
      }
      mani.forEach((m, i) => {
        if (presa.has(i) || tracce.length >= 2 + libere.size) return;
        const h = { id: ++numero, stato: 'libera', da: t, nata: t, candidato: 'libera', candidatoDa: t };
        tracce.push(h); nuove.push([m, h]);
      });
      for (const h of tracce) { h.appena = false; h.lasciata = ''; h.vista = false; }
      for (const [m, h] of nuove) {
        const f = m.forma;
        Object.assign(h, { m, forma: f, lato: m.lato, palmo: f.palmo, visto: t, vista: true });
        const s = statoDi(f, h.stato);
        if (s !== h.candidato) { h.candidato = s; h.candidatoDa = t; }
        const attesa = h.stato !== 'libera' ? lascia : conferma;
        if (s !== h.stato && t - h.candidatoDa >= attesa && t - h.nata >= nascita) {
          h.lasciata = h.stato === 'libera' ? '' : h.stato;
          h.stato = s; h.da = t; h.appena = s !== 'libera';
        }
        // il punto che conta: tra le dita nella pinza (e da libera, così stringendo non salta), il palmo nel pugno
        h.punto = h.stato === 'pugno' ? f.palmo : f.puntoPinza;
        m.stato = h.stato; m.traccia = h;
      }
      for (const h of libere) {
        if (t - h.visto > perdono) { h.lasciata = h.stato === 'libera' ? '' : h.stato; h.stato = 'libera'; h.finita = true; }
      }
      const tutte = tracce;
      tracce = tracce.filter((h) => !h.finita);
      return tutte;
    },
    azzera() { tracce = []; },
  };
}

// ☝ I tasti si premono in aria: l'indice puntato su un tasto e tenuto lì un attimo (il cerchio si riempie), oppure subito
// con la pinza. `trova(x, y)` dice quale tasto c'è in quel punto. Dopo ogni pressione una pausa: niente doppi
export function tastiInAria({ trova, attesa = 700, pausa = 900, premuto = () => {} }) {
  const s = { el: null, da: 0, progresso: 0, fatto: false, fino: 0, x: 0, y: 0 };
  s.lascia = () => { s.el?.classList.remove('mirato'); s.el = null; s.progresso = 0; s.fatto = false; };
  s.premi = (el, t) => { s.fatto = true; s.progresso = 0; s.fino = t + pausa; premuto(el); el.click(); };
  // punto: dove punta l'indice (null = niente dito puntato). Torna il tasto puntato, se c'è
  s.punta = (punto, t) => {
    const el = punto ? trova(punto.x, punto.y) : null;
    if (el !== s.el) { s.lascia(); if (el) { s.el = el; s.da = t; el.classList.add('mirato'); } }
    if (!el) return null;
    s.x = punto.x; s.y = punto.y;
    s.progresso = s.fatto ? 0 : Math.min(1, (t - s.da) / attesa);
    if (s.progresso >= 1 && t > s.fino) s.premi(el, t);
    return el;
  };
  s.pinza = (punto, t) => {  // una pinza appena chiusa: se è su un tasto lo preme
    const el = trova(punto.x, punto.y);
    if (!el) return null;
    if (t > s.fino) s.premi(el, t);
    return el;
  };
  return s;
}

// Due mani che tengono la stessa cosa: di quanto si sono allontanate, spostate e inclinate da quando l'hanno presa. Si parte
// sempre da com'era in quel momento, così la figura non salta. Le inclinazioni piccole non contano (nessuno tiene le mani in bolla)
export function presaDoppia(a, b) {
  const [s, z] = a.x <= b.x ? [a, b] : [b, a];
  const inizio = { centro: mezzo(s, z), lontane: Math.max(d(s, z), 20), angolo: Math.atan2(z.y - s.y, z.x - s.x), scambio: s !== a };
  return (p, q) => {
    const [u, v] = inizio.scambio ? [q, p] : [p, q];
    let giro = Math.atan2(v.y - u.y, v.x - u.x) - inizio.angolo;
    giro = Math.atan2(Math.sin(giro), Math.cos(giro));
    const soglia = 0.16, c = mezzo(u, v);
    return { scala: Math.max(d(u, v), 20) / inizio.lontane, centro: c, dx: c.x - inizio.centro.x, dy: c.y - inizio.centro.y,
      giro: Math.abs(giro) < soglia ? 0 : giro - Math.sign(giro) * soglia };
  };
}

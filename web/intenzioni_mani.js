// Che cosa stanno facendo le mani, capito da solo: da dove sono e da come si muovono attorno all'oggetto, come con una cosa
// vera. Non c'è niente da scegliere prima:
//   la mano aperta gli passa sopra      → lo fa girare, e di slancio continua un po'
//   la mano si chiude                   → ce l'ha in mano: lo sposta, girando il polso lo inclina, avvicinandola lo avvicina
//   due mani ai suoi lati               → più grande, più piccolo, spostato, inclinato
//   due dita pizzicano                  → lo dice chi usa il modulo (l'argilla, un pezzo); se lì non c'è niente, lo tiene
//   un dito ci si ferma sopra           → preme
//   la mano aperta strofina veloce      → liscia (e il giro fatto per sbaglio strofinando torna indietro)
//   due mani chiuse lo tirano ai lati   → si apre nei suoi pezzi (se ne ha), e avvicinandole si richiude
// Di ogni presa conta il movimento che comincia per primo: chi lo sposta non lo inclina per sbaglio, e viceversa. Tutto parte
// da com'è adesso, quindi niente salti; e quando le mani si abbassano per andarsene l'oggetto resta dov'era.
// Le parole danno senso al movimento (vuole): «giralo» detto mentre la mano lo sposta fa girare anche il pezzo di strada fatto
// parlando. «No» disfa l'ultimo movimento, e dalle correzioni si impara come si muove questa persona.
import { presaDoppia } from './gesti_mani.js';

const lontano = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);

// --- il verso della mano nello spazio, come quaternione [x, y, z, w] (x a destra, y in su, z verso chi guarda) ---------------
const per = (a, b) => [a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1], a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0],
  a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3], a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2]];
const contrario = (q) => [-q[0], -q[1], -q[2], q[3]];
const angolo = (q) => 2 * Math.acos(Math.min(1, Math.abs(q[3])));
function verso(a, b, k) {  // un pezzo di strada da a verso b
  const s = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3] < 0 ? -1 : 1, q = a.map((v, i) => v + (b[i] * s - v) * k), l = Math.hypot(...q) || 1;
  return q.map((v) => v / l);
}
function moltiplicato(q, k) {  // lo stesso giro, k volte più ampio
  const s = q[3] < 0 ? -1 : 1, m = angolo(q) / 2, f = m < 1e-5 ? k : Math.sin(m * k) / Math.sin(m);
  return [q[0] * s * f, q[1] * s * f, q[2] * s * f, Math.cos(m * k)];
}
export function assettoMano(m) {
  const w = m.mondo;
  if (!w) {  // senza la profondità: quanto è inclinata sullo schermo
    const a = Math.atan2(m.p[9].x - m.p[0].x, m.p[0].y - m.p[9].y);
    return [0, 0, Math.sin(-a / 2), Math.cos(a / 2)];
  }
  const k = ['x', 'y', 'z'], unita = (v) => { const l = Math.hypot(...v) || 1; return v.map((x) => x / l); };
  const y = unita(k.map((c) => (w[5][c] + w[17][c]) / 2 - w[0][c])), u = k.map((c) => w[17][c] - w[5][c]), su = u[0] * y[0] + u[1] * y[1] + u[2] * y[2];
  const x = unita(u.map((v, i) => v - y[i] * su)), z = [x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]];
  const t = x[0] + y[1] + z[2];
  let q;
  if (t > 0) { const s = Math.sqrt(t + 1) * 2; q = [(y[2] - z[1]) / s, (z[0] - x[2]) / s, (x[1] - y[0]) / s, s / 4]; }
  else if (x[0] > y[1] && x[0] > z[2]) { const s = Math.sqrt(1 + x[0] - y[1] - z[2]) * 2; q = [s / 4, (y[0] + x[1]) / s, (z[0] + x[2]) / s, (y[2] - z[1]) / s]; }
  else if (y[1] > z[2]) { const s = Math.sqrt(1 + y[1] - x[0] - z[2]) * 2; q = [(y[0] + x[1]) / s, s / 4, (z[1] + y[2]) / s, (z[0] - x[2]) / s]; }
  else { const s = Math.sqrt(1 + z[2] - x[0] - y[1]) * 2; q = [(z[0] + x[2]) / s, (z[1] + y[2]) / s, s / 4, (x[1] - y[0]) / s]; }
  return unita(q);
}

// Il polso di una mano che tiene qualcosa. o: { q, fermo, strani, inclina }, la mano com'era quando l'ha presa. Torna falso se il
// verso letto è impossibile (per un istante succede): quella lettura non conta
function leggiPolso(o, h) {
  const q = assettoMano(h.m);
  o.q ||= q; o.fermo ||= o.q; o.strani ||= 0;
  if (angolo(per(q, contrario(o.q))) > 0.9 && ++o.strani < 6) return false;
  if (o.strani >= 6) o.q = o.fermo = q; else o.q = verso(o.q, q, 1 - Math.exp(-(h.dt || 16) / 70));
  o.strani = 0;
  return true;
}
// di quanto si è girato il polso dall'ultima volta, come quaternione dello schermo (null: non si è ancora girato davvero)
export function giroDelPolso(o, h, soglia = 0.3) {
  if (!leggiPolso(o, h)) return null;
  const giro = per(o.q, contrario(o.fermo));
  if (!o.inclina) { if (angolo(giro) > soglia) { o.inclina = true; o.fermo = o.q; } return null; }
  o.fermo = o.q;
  return moltiplicato(giro, 1.35);
}

// cerchio(): dove sta l'oggetto sullo schermo, { x, y, r } in pixel.   gira(): se la mano aperta adesso lo può girare
// mirino(P): se il dito in P è sull'oggetto (senza, il dito non preme).   strofina: se strofinando si liscia
// fai: cosa succede. pizzica, afferra (la mano chiusa), premi e liscia tornano la loro opera ({ tipo, … }) o null: allora tiene
// tutto l'oggetto; le opere restano in `opere`
const ABITUDINI = 'mani_abitudini';
export function capisciMani({ cerchio, gira = () => true, mirino = null, strofina = false, fai }) {
  const opere = new Map();  // cosa sta facendo ogni mano: { tipo, … }
  let coppia = null, pronte = 0, voglia = null, viste = [], ultima = null;  // voglia: quello che ha detto di volere; ultima: l'ultimo movimento finito
  // come si muove questa persona: quanto deve muoversi per spostare, inclinare, avvicinare (1 = come tutti), e se tenendolo preferisce girarlo
  const abitudini = { sposta: 1, inclina: 1, avvicina: 1, gusto: 0 };
  try { const x = JSON.parse(localStorage.getItem(ABITUDINI) || '{}'); for (const k of Object.keys(abitudini)) if (Number.isFinite(x[k])) abitudini[k] = x[k]; } catch { /* si comincia da capo */ }
  function impara(faceva, voleva) {
    const k = { sposta: 'sposta', gira: 'inclina', scala: 'avvicina' }, stringi = (v) => Math.min(1.8, Math.max(0.6, v)), prima = abitudini.gusto;
    if (k[faceva]) abitudini[k[faceva]] = stringi(abitudini[k[faceva]] * 1.18);
    if (k[voleva]) abitudini[k[voleva]] = stringi(abitudini[k[voleva]] * 0.9);
    if (faceva === 'sposta' && voleva === 'gira') abitudini.gusto = Math.min(4, prima + 1); else if (faceva === 'gira' && voleva === 'sposta') abitudini.gusto = Math.max(-1, prima - 1);
    if (prima < 3 !== abitudini.gusto < 3) fai.imparato?.(abitudini.gusto >= 3 ? 'gira' : 'sposta');
    try { localStorage.setItem(ABITUDINI, JSON.stringify(abitudini)); } catch { /* vale per questa volta */ }
  }
  const vuoleOra = (t) => (voglia && t < voglia.fino ? voglia.cosa : '');
  // il film di un movimento: com'era l'oggetto e dov'era la mano, un'istantanea ogni tanto (gli ultimi secondi e l'inizio)
  function filma(o, P, t, d = 0) {  // d: quanto sono lontane le due mani
    const f = o.film ||= [];
    if (f.length && t - f[f.length - 1].t < 70) return;
    f.push({ t, segno: fai.segno(), P: { ...P }, c: cerchio(), d }); if (f.length > 60) f.splice(1, 1);
  }
  const cosa = (h) => opere.get(h.id)?.tipo || '';
  const riposa = (h, t) => opere.set(h.id, { tipo: 'riposo', da: t });
  const centroMano = (h) => { const p = h.m.p; return { x: (h.palmo.x + p[12].x) / 2, y: (h.palmo.y + p[12].y) / 2 }; };
  const dentro = (h, quanto = 1) => { const c = cerchio(), r = c.r * quanto; return Math.min(lontano(h.palmo, c), lontano(centroMano(h), c)) < r; };

  function misura(h, t) {  // di quanto si è mossa, e quanto corre (in «mani» al secondo: vale a ogni distanza)
    const P = h.palmo, dt = t - (h.kt ?? t);
    h.dt = dt;
    if (!dt || dt > 160) { h.dx = h.dy = 0; h.vx = h.vy = 0; h.corre = h.corre || 0; }
    else {
      const k = 1 - Math.exp(-dt / 55);
      h.dx = P.x - h.kx; h.dy = P.y - h.ky;
      h.vx = (h.vx || 0) + (h.dx / dt - (h.vx || 0)) * k; h.vy = (h.vy || 0) + (h.dy / dt - (h.vy || 0)) * k;
      h.corre = Math.hypot(h.vx, h.vy) * 1000 / h.forma.misura;
    }
    h.kx = P.x; h.ky = P.y; h.kt = t;
  }
  const scende = (h) => h.corre > 1.6 && h.vy > Math.hypot(h.vx, h.vy) * 0.75;  // la mano si abbassa: se ne sta andando

  // --- la mano chiusa: ce l'ha in mano ----------------------------------------------------------------------------------
  const nuovaPresa = (h, t) => ({ tipo: 'tieni', da: t, P: { ...h.m.p[0] }, m: h.forma.misura, q: assettoMano(h.m), fermo: null, strani: 0, sposta: false, inclina: false, avvicina: false });
  function tiene(h, o, t) {
    if (h.candidato !== h.stato) return;  // si sta aprendo: quello che si muove adesso sono le dita
    if (!leggiPolso(o, h)) return;
    filma(o, h.palmo, t);
    const v = vuoleOra(t) || (abitudini.gusto >= 3 ? 'gira' : '');
    if (v) { comeHaDetto(h, o, v, t); return; }
    if (o.voluta) { Object.assign(o, nuovaPresa(h, t), { film: o.film, voluta: '', vP: null }); return; }  // da qui si torna a capirlo dal movimento
    const M = h.forma.misura, P = h.m.p[0];
    const giro = per(o.q, contrario(o.fermo)), quanto = angolo(giro), via = lontano(P, o.P) / M, vicino = M / o.m;
    const k = o.sposta || o.inclina || o.avvicina ? 2 : 1;  // gli altri movimenti devono volerlo davvero
    if (!o.sposta && via > 0.2 * k * abitudini.sposta) { o.sposta = true; o.P = { ...P }; }
    if (!o.inclina && quanto > 0.24 * k * abitudini.inclina) { o.inclina = true; o.fermo = o.q; return; }
    if (!o.avvicina && !o.inclina && Math.abs(Math.log(vicino)) > 0.2 * k * abitudini.avvicina) { o.avvicina = true; o.m = M; return; }
    if (o.sposta) { fai.sposta(P.x - o.P.x, P.y - o.P.y); o.P = { ...P }; }
    if (o.inclina) { fai.ruota(moltiplicato(giro, 1.35)); o.fermo = o.q; }
    else if (o.avvicina) { fai.avvicina(vicino ** 1.3, h.palmo); o.m = M; }
  }

  // --- l'ha detto a parole: quel movimento vuol dire quella cosa -----------------------------------------------------------
  // in fuori o in su cresce, verso il centro o in giù rimpicciolisce
  function crescita(da, a, c = cerchio()) {
    const r = Math.max(c.r, 90), ux = a.x - c.x, uy = a.y - c.y - r * 0.6, l = Math.hypot(ux, uy) || 1;
    return Math.exp(((a.x - da.x) * ux + (a.y - da.y) * uy) / l / (r * 0.9));
  }
  function muovi(cosa, da, a, h, c = cerchio()) {
    if (cosa === 'gira') fai.gira(a.x - da.x, a.y - da.y, h);
    else if (cosa === 'sposta') fai.sposta(a.x - da.x, a.y - da.y);
    else if (cosa === 'scala') fai.avvicina(crescita(da, a, c), { x: c.x, y: c.y });
    else if (cosa === 'apri') fai.apriDi?.(Math.log2(crescita(da, a, c)));
  }
  function comeHaDetto(h, o, cosa, t) {
    if (o.voluta !== cosa || !o.vP) { o.voluta = cosa; o.vP = { ...h.palmo }; o.fermo = o.q; o.gira = false; } else { muovi(cosa, o.vP, h.palmo, h); o.vP = { ...h.palmo }; }
    if (cosa === 'gira' && o.tipo === 'tieni') {  // e anche il polso lo gira
      const g = per(o.q, contrario(o.fermo));
      if (!o.gira) { if (angolo(g) > 0.3) { o.gira = true; o.fermo = o.q; } } else { fai.ruota(moltiplicato(g, 1.2)); o.fermo = o.q; }
    }
    if (voglia) voglia.fino = Math.max(voglia.fino, t + 2500);  // finché lo fa, e un attimo dopo che l'ha lasciato
  }
  const faceva = (o) => (o.voluta || (o.tipo === 'gira' ? 'gira' : o.sposta ? 'sposta' : o.inclina ? 'gira' : o.avvicina ? 'scala' : ''));
  const daRifare = (film, t) => film?.find((x) => x.t >= t - 2600) || film?.[0];  // le parole arrivano dopo: il movimento era cominciato mentre le diceva

  // --- due mani ai lati ----------------------------------------------------------------------------------------------------
  const puo = (h, t) => {
    const o = opere.get(h.id), tipo = o?.tipo || '';
    if (!(tipo === '' || tipo === 'tocca' || tipo === 'gira' || tipo === 'tieni' || (tipo === 'riposo' && t - o.da > 450))) return false;
    return h.stato === 'pugno' || (h.stato === 'libera' && h.forma.morbida);
  };
  function aiLati(a, b) {  // l'oggetto sta in mezzo
    const c = cerchio(), dx = b.x - a.x, dy = b.y - a.y, l = Math.hypot(dx, dy) || 1, k = ((c.x - a.x) * dx + (c.y - a.y) * dy) / (l * l);
    return k > 0.12 && k < 0.88 && Math.abs((c.x - a.x) * dy - (c.y - a.y) * dx) / l < c.r * 0.85 && l > c.r * 0.7;
  }
  function cercaCoppia(vive, t) {
    const [a, b] = vive;
    if (coppia || !a?.vista || !b?.vista || !puo(a, t) || !puo(b, t)) { pronte = 0; return; }
    if (!(a.stato === 'pugno' && b.stato === 'pugno')) {
      if (!aiLati(a.palmo, b.palmo) || a.corre > 3.2 || b.corre > 3.2) { pronte = 0; return; }
      pronte ||= t;
      if (t - pronte < 150) return;
    }
    pronte = 0;
    coppia = { a: a.id, b: b.id, presa: presaDoppia(a.palmo, b.palmo), scala: 0, da: null, storia: [], cosa: '', apre: false, per: '' };
    opere.set(a.id, { tipo: 'doppia' }); opere.set(b.id, { tipo: 'doppia' });
    fai.ferma?.(); fai.doppia({ x: (a.palmo.x + b.palmo.x) / 2, y: (a.palmo.y + b.palmo.y) / 2 });
  }
  function daCapoInDue(a, b, cosa) {  // le stesse mani, ma da adesso fanno un'altra cosa
    Object.assign(coppia, { presa: presaDoppia(a.palmo, b.palmo), scala: 0, da: null, cosa: '', apre: false, per: cosa, prima: null });
    fai.doppia({ x: (a.palmo.x + b.palmo.x) / 2, y: (a.palmo.y + b.palmo.y) / 2 });
  }
  function lavoraInDue(vive, t) {
    const a = vive.find((h) => h.id === coppia.a), b = vive.find((h) => h.id === coppia.b);
    if (!a || !b) { sciogli(vive, t); return; }
    if (!a.vista || !b.vista || a.candidato !== a.stato || b.candidato !== b.stato) return;
    const persa = [a, b].some((h) => h.stato === 'libera' && !h.forma.morbida);
    coppia.strana = persa ? coppia.strana || t : 0;
    if (persa) { if (t - coppia.strana > 200) sciogli(vive, t); return; }
    const v = vuoleOra(t);
    if (v !== coppia.per) daCapoInDue(a, b, v);
    if (v) voglia.fino = Math.max(voglia.fino, t + 2500);
    const M = (a.forma.misura + b.forma.misura) / 2, r = coppia.presa(a.palmo, b.palmo), mezzo = { x: (a.palmo.x + b.palmo.x) / 2, y: (a.palmo.y + b.palmo.y) / 2 };
    coppia.storia.push({ t, via: scende(a) && scende(b), segno: fai.segno() });
    while (t - coppia.storia[0].t > 700) coppia.storia.shift();
    filma(coppia, mezzo, t, lontano(a.palmo, b.palmo));
    if (v === 'gira') { if (coppia.prima) muovi('gira', coppia.prima, mezzo, a); coppia.prima = mezzo; coppia.cosa = 'gira'; fai.doppiaMuovi({ scala: 1, dx: 0, dy: 0, giro: r.giro }); finisceDaSola(vive, t); return; }
    if (v !== 'sposta' && !coppia.scala && Math.abs(Math.log(r.scala)) > (coppia.da ? 0.13 : 0.06)) {
      coppia.scala = r.scala;
      // tirato ai lati con le mani chiuse, come per romperlo in due: si apre. Già aperto, le stesse mani lo richiudono
      coppia.apre = (v === 'apri' || (!v && a.stato === 'pugno' && b.stato === 'pugno')) && !!fai.siApre?.(r.scala > 1);
    }
    if (v !== 'scala' && v !== 'apri' && !coppia.da && Math.hypot(r.dx, r.dy) > M * (v ? 0.08 : coppia.scala ? 0.5 : 0.22)) coppia.da = { x: r.dx, y: r.dy };
    const scala = coppia.scala ? r.scala / coppia.scala : 1, giro = v || coppia.apre || Math.abs(r.giro) < 0.1 ? 0 : r.giro - Math.sign(r.giro) * 0.1, cresce = r.scala >= (coppia.ultima ?? r.scala) - 1e-4;
    coppia.cosa = coppia.apre ? (cresce ? 'apre' : 'chiude') : coppia.scala ? (cresce ? 'grande' : 'piccolo') : coppia.da ? 'sposta' : '';
    coppia.ultima = (coppia.ultima ?? r.scala) + (r.scala - (coppia.ultima ?? r.scala)) * 0.3;
    if (coppia.apre) fai.apri(scala);
    fai.doppiaMuovi({ scala: coppia.apre ? 1 : scala, dx: coppia.da ? r.dx - coppia.da.x : 0, dy: coppia.da ? r.dy - coppia.da.y : 0, giro });
    finisceDaSola(vive, t);
  }
  function finisceDaSola(vive, t) {
    const ultime = coppia.storia.filter((s) => t - s.t < 130);
    if (ultime.length > 2 && t - coppia.storia[0].t > 130 && ultime.every((s) => s.via)) sciogli(vive, t);
  }
  function sciogli(vive, t) {
    const s = coppia.storia;
    ultima = { film: coppia.film, cosa: coppia.per || (coppia.apre ? 'apri' : coppia.scala ? 'scala' : 'sposta'), fine: t };
    let i = s.length;
    while (i > 0 && s[i - 1].via) i--;
    if (s.length - i > 1) fai.torna(s[i].segno);  // le mani si abbassavano per andarsene: resta com'era prima
    for (const id of [coppia.a, coppia.b]) { opere.delete(id); const h = vive.find((x) => x.id === id); if (h) riposa(h, t); }
    coppia = null; fai.doppiaFinita?.();
  }

  // --- la mano aperta: lo gira, o lo strofina ---------------------------------------------------------------------------------
  const gamba = (o, P, t) => Object.assign(o, { inizio: { ...P }, cima: { ...P }, daQui: t, cimaT: t });
  function avantiEIndietro(h, o, t) {  // conta i cambi di direzione, corti e veloci
    const P = h.palmo, M = h.forma.misura;
    if (lontano(P, o.inizio) >= lontano(o.cima, o.inizio)) { o.cima = { ...P }; o.cimaT = t; return; }
    if (lontano(P, o.cima) < M * 0.14) return;
    const lunga = lontano(o.cima, o.inizio) / M;
    if (lunga > 0.16 && lunga < 2.8 && o.cimaT - o.daQui < 460) o.gambe++; else { o.gambe = 0; o.segno = fai.segno(); }
    o.inizio = o.cima; o.daQui = o.cimaT; o.cima = { ...P }; o.cimaT = t;
  }
  function continua(h, t) {
    const f = h.forma, o = opere.get(h.id), tipo = o?.tipo || '';
    if (tipo === 'tieni') { tiene(h, o, t); return; }
    if (tipo === 'lavora' || tipo === 'segue') { fai.lavora?.(h, o, t); return; }
    if (h.stato !== 'libera') return;
    if (tipo === 'premi') {
      if (f.puntato) { o.manca = 0; fai.lavora?.(h, o, t); } else if ((o.manca ||= t) && t - o.manca > 140) lascia(h, t);
      return;
    }
    if (tipo === 'riposo') {  // appena lasciato: la mano che si allontana non lo fa girare
      if (!dentro(h, 1.1) || (t - o.da > 700 && h.corre < 0.6)) opere.delete(h.id);
      return;
    }
    if (tipo === 'mira') {
      const P = h.m.p[8];
      if (!f.puntato) { opere.delete(h.id); return; }
      if (!mirino(P) || lontano(P, o.P) > f.misura * 0.3) { o.da = t; o.P = { ...P }; }
      o.progresso = Math.min(1, Math.max(0, (t - o.da - 120) / 380));
      if (o.progresso >= 1) { const nuova = fai.premi(h, P, t); if (nuova) { fai.ferma?.(); opere.set(h.id, nuova); } else o.da = t; }
      return;
    }
    if (tipo === '' && mirino && f.puntato) { if (mirino(h.m.p[8])) opere.set(h.id, { tipo: 'mira', da: t, P: { ...h.m.p[8] }, progresso: 0 }); return; }
    if (tipo === '') {
      if (f.aperta && gira() && dentro(h)) opere.set(h.id, { tipo: 'tocca', da: t, x: h.palmo.x, y: h.palmo.y });
      return;
    }
    const via = !f.distesa || !dentro(h, 1.25);
    o.via = via ? o.via || t : 0;
    if (tipo === 'tocca') {
      if (via) { opere.delete(h.id); return; }
      if (t - o.da > 60) { fai.ferma?.(); if (lontano(h.palmo, o) > f.misura * 0.1) opere.set(h.id, gamba({ tipo: 'gira', gambe: 0, segno: fai.segno() }, h.palmo, t)); }
    } else if (tipo === 'gira') {
      if (via && t - o.via > 110) { lascia(h, t); return; }
      if (via) return;
      filma(o, h.palmo, t);
      const v = vuoleOra(t);
      if (v && v !== 'gira') { comeHaDetto(h, o, v, t); return; }
      o.voluta = v; fai.gira(h.dx, h.dy, h); if (v) voglia.fino = Math.max(voglia.fino, t + 2500);
      avantiEIndietro(h, o, t);
      if (strofina && o.gambe >= 3) { const nuova = fai.liscia(h, centroMano(h), t); if (nuova) { fai.torna(o.segno); opere.set(h.id, nuova); } else o.gambe = 0; }
    } else if (tipo === 'strofina') {
      if (via ? t - o.via > 160 : h.corre < 0.5 && (o.ferma ||= t) && t - o.ferma > 450) { lascia(h, t); riposa(h, t); return; }
      if (h.corre >= 0.5) o.ferma = 0;
      fai.lavora?.(h, o, t, centroMano(h));
    }
  }

  function lascia(h, t, chiusa = false) {
    const o = opere.get(h.id); if (!o) return;
    if (o.tipo === 'doppia') return;  // la scioglie lavoraInDue, che vede tutte e due
    opere.delete(h.id);
    if (o.film?.length > 1) ultima = { film: o.film, cosa: faceva(o), fine: t };
    if (o.tipo === 'gira') { if (o.voluta && o.voluta !== 'gira') return; if (!scende(h) && h.corre > 1.4 && !chiusa) fai.slancio?.(h.vx, h.vy); }
    else if (o.tipo === 'lavora' || o.tipo === 'segue' || o.tipo === 'premi' || o.tipo === 'strofina') fai.molla?.(h, o, t);
    else if (o.tipo === 'tieni') fai.lasciato?.(o);
    if ((o.tipo === 'tieni' || o.tipo === 'lavora') && !h.finita) riposa(h, t);
  }
  function comincia(h, t, vive) {
    const suo = opere.get(h.id);
    if (suo?.tipo === 'segue') { suo.tipo = 'lavora'; fai.riprendi?.(h, suo); return; }  // la mano si chiude su quello che la seguiva: adesso lo tiene
    if (cosa(h) === 'doppia') { if (h.stato === 'pugno') return; sciogli(vive, t); }  // chiudendo le mani ai lati si continua
    else lascia(h, t, true);
    opere.delete(h.id);
    fai.ferma?.();
    const sua = h.stato === 'pinza' ? fai.pizzica(h, t) : fai.afferra?.(h, t);
    if (sua) { opere.set(h.id, sua); return; }
    opere.set(h.id, nuovaPresa(h, t)); fai.preso?.();
  }

  return {
    opere,
    get coppia() { return coppia; },
    leggi(tracce, t = performance.now()) {
      for (const h of tracce) if (h.vista) misura(h, t);
      const vive = viste = tracce.filter((h) => !h.finita);
      for (const h of tracce) {
        if (h.finita) { lascia(h, t); if (cosa(h) === 'doppia') sciogli(vive, t); opere.delete(h.id); } else if (h.lasciata && cosa(h) !== 'segue' && !(coppia && cosa(h) === 'doppia')) lascia(h, t, h.stato === 'pugno');
        if (h.appena && !h.finita) comincia(h, t, vive);
      }
      for (const id of [...opere.keys()]) if (!vive.some((h) => h.id === id)) opere.delete(id);
      if (coppia) lavoraInDue(vive, t); else cercaCoppia(vive, t);
      for (const h of vive) if (h.vista && cosa(h) !== 'doppia') continua(h, t);
      return vive;
    },
    // le mani stanno facendo qualcosa? (il riposo e la mano che sfiora non contano)
    fanno() { return [...new Set([...opere.values()].map((o) => ({ mira: 'premi', segue: 'lavora', doppia: coppia?.apre ? 'apri' : 'doppia' }[o.tipo] || o.tipo)).filter((x) => x && x !== 'riposo' && x !== 'tocca' && x !== 'ferma'))]; },
    // due parole accanto alla mano: quello che Morgana ha capito
    parole(h) {
      const o = opere.get(h.id), detto = { gira: '🎙️ lo giri', sposta: '🎙️ lo sposti', scala: '🎙️ lo ingrandisci', apri: '🎙️ lo apri' };
      if (o?.voluta && voglia && (o.tipo === 'tieni' || o.tipo === 'gira')) return detto[o.voluta];
      if (o?.voluta === 'gira' && o.tipo === 'tieni') return '✊ lo giri';
      switch (o?.tipo) {
        case 'gira': return '🖐️ lo giri';
        case 'tieni': return o.inclina ? '✊ lo inclini' : o.sposta ? '✊ lo sposti' : o.avvicina ? '✊ lo avvicini' : '✊ preso';
        case 'doppia': return h.id === coppia?.a ? ({ grande: '👐 più grande', piccolo: '👐 più piccolo', sposta: '👐 lo sposti', apre: '👐 lo apri', chiude: '👐 lo richiudi', gira: '👐 lo giri' }[coppia.cosa] || '👐 preso') : '';
        case 'mira': return o.progresso ? '☝️ tieni fermo…' : '';
        default: return o?.parole || '';
      }
    },
    // L'ha detto a parole: gira, sposta, scala, apri ('' = decidi tu). Se la mano stava già facendo altro, anche quel pezzo di
    // movimento diventa quello che ha detto. Torna 2 se così è già successo qualcosa, 1 se le mani lo tengono ma sono ferme, 0 se
    // non lo stanno toccando. Per «più grande» (verso 1) e «più piccolo» (-1) conta solo se la mano andava proprio da quella parte
    vuole(cosa, { t = performance.now(), no = false, verso = 0 } = {}) {
      const torna = (f) => { fai.ferma?.(); fai.torna(f.segno); }, concorda = (k) => !verso || k * verso > 0.18;
      const accetta = () => { voglia = { cosa, fino: t + 8000 }; };
      if (!cosa) { voglia = null; return 0; }
      if (coppia) {
        const [a, b] = [coppia.a, coppia.b].map((id) => viste.find((h) => h.id === id)), prima = coppia.per || (coppia.apre ? 'apri' : coppia.scala ? 'scala' : coppia.da ? 'sposta' : ''), f = daRifare(coppia.film, t);
        if (!a || !b) return 0;
        const k = f?.d ? lontano(a.palmo, b.palmo) / f.d : 1, mezzo = { x: (a.palmo.x + b.palmo.x) / 2, y: (a.palmo.y + b.palmo.y) / 2 }, cambia = prima && prima !== cosa && f;
        if (verso && !(cambia && concorda(Math.log(k)))) return 0;
        accetta();
        if (cambia) {
          torna(f); if (no) impara(prima, cosa);
          if (cosa === 'scala') fai.avvicina(k, mezzo); else if (cosa === 'apri') fai.apriDi?.(Math.log2(k)); else muovi(cosa, f.P, mezzo, a);
        }
        daCapoInDue(a, b, cosa); return cambia ? 2 : 1;
      }
      let fatto = 0;
      for (const h of viste) {
        const o = opere.get(h.id); if (o?.tipo !== 'tieni' && o?.tipo !== 'gira') continue;
        const prima = faceva(o), f = daRifare(o.film, t), cambia = prima && prima !== cosa && f;
        if (verso && !(cambia && concorda(Math.log(crescita(f.P, h.palmo, f.c))))) continue;
        accetta(); fatto = Math.max(fatto, cambia ? 2 : 1);
        if (cambia) { torna(f); muovi(cosa, f.P, h.palmo, h, f.c); impara(prima, cosa); }
        o.voluta = cosa; o.vP = { ...h.palmo }; o.fermo = o.q; o.gira = false;
      }
      if (!fatto && !verso && ultima && t - ultima.fine < 3000 && ultima.cosa && ultima.cosa !== cosa && ultima.film?.length > 1) {  // l'aveva appena fatto, e voleva l'altra cosa
        const da = daRifare(ultima.film, t), a = ultima.film[ultima.film.length - 1];
        torna(da); muovi(cosa, da.P, a.P, viste[0], da.c); impara(ultima.cosa, cosa); ultima = null; fatto = 2;
      }
      if (!verso) accetta();
      return fatto;
    },
    // un comando a voce ha cambiato la vista: si riparte da qui, senza più disfare quello che c'era prima
    scorda() {
      ultima = null; for (const o of opere.values()) if (o.film) o.film = [];
      if (coppia) { const [a, b] = [coppia.a, coppia.b].map((id) => viste.find((h) => h.id === id)); coppia.film = []; if (a && b) daCapoInDue(a, b, coppia.per); }
    },
    get voglia() { return vuoleOra(performance.now()); },
    abitudini,
    // «No»: disfa quello che le mani stanno facendo, o hanno appena fatto. Falso se non c'è niente da disfare
    correggi(t = performance.now()) {
      let fatto = false; voglia = null;
      if (coppia?.film?.length) { const [a, b] = [coppia.a, coppia.b].map((id) => viste.find((h) => h.id === id)); fai.ferma?.(); fai.torna(coppia.film[0].segno); coppia.film = []; if (a && b) daCapoInDue(a, b, ''); return true; }
      for (const h of viste) {
        const o = opere.get(h.id); if ((o?.tipo !== 'tieni' && o?.tipo !== 'gira') || !(o.film?.length > 1)) continue;
        fai.ferma?.(); fai.torna(o.film[0].segno); fatto = true;
        if (o.tipo === 'tieni') Object.assign(o, nuovaPresa(h, t), { film: [], voluta: '', vP: null }); else { opere.delete(h.id); riposa(h, t); }
      }
      if (!fatto && ultima?.film?.length > 1 && t - ultima.fine < 5000) { fai.ferma?.(); fai.torna(ultima.film[0].segno); fatto = true; }
      ultima = null; return fatto;
    },
    // una mano che comincia a fare quello che dice chi usa il modulo («prendi questo»)
    affida(h, opera) { if (coppia) return false; lascia(h, performance.now(), true); opere.set(h.id, opera); return true; },
    smetti(t = performance.now(), vive = []) {  // un comando a voce, un tasto: le mani lasciano
      for (const h of vive) if (cosa(h) !== 'doppia') lascia(h, t, true);
      opere.clear(); coppia = null;
      for (const h of vive) if (h.stato === 'libera') riposa(h, t); else opere.set(h.id, { tipo: 'ferma' });
    },
    azzera() { opere.clear(); coppia = null; voglia = null; ultima = null; },
  };
}

// Le parole accanto alla mano, disegnate su una tela 2D (in pixel)
export function scriviParole(c, h, testo, W) {
  if (!testo || !h.m?.p) return;
  const alto = Math.min(...h.m.p.map((p) => p.y)), x0 = h.palmo.x;
  c.save(); c.font = '600 15px system-ui, sans-serif'; c.textBaseline = 'middle'; c.textAlign = 'center';
  const l = c.measureText(testo).width + 24, x = Math.min(Math.max(x0, l / 2 + 6), W - l / 2 - 6), y = Math.max(alto - 26, 20);
  c.fillStyle = 'rgba(16, 5, 34, .82)'; c.strokeStyle = 'rgba(103, 232, 249, .75)'; c.lineWidth = 1.5;
  c.beginPath(); if (c.roundRect) c.roundRect(x - l / 2, y - 15, l, 30, 15); else c.rect(x - l / 2, y - 15, l, 30); c.fill(); c.stroke();
  c.fillStyle = '#f3e8ff'; c.fillText(testo, x, y + 1); c.restore();
}

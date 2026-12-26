// I pezzi con il loro peso: cadono sul banco, rotolano, si appoggiano uno sull'altro, si spingono e si possono lanciare.
// Ogni pezzo è il suo guscio (i punti che sporgono di più, in tante direzioni): per il piano del banco e per gli altri pezzi
// basta quello, costa poco e regge le pile. Qui c'è solo il calcolo, senza niente da disegnare: lo usano l'ologramma sullo
// schermo e quello nel visore. Le misure sono quelle della scena; il banco è il piano y = 0, l'alto è y

const PASSO = 1 / 120, MARGINE = 0.004, GIRI = 10;

// Le direzioni in cui si guarda un pezzo: gli assi, gli spigoli e gli angoli di una scatola (così una scatola ha proprio i
// suoi otto angoli) e altre sparse in modo uguale
const DIREZIONI = (() => {
  const d = [];
  for (let x = -1; x < 2; x++) for (let y = -1; y < 2; y++) for (let z = -1; z < 2; z++) if (x || y || z) { const l = Math.hypot(x, y, z); d.push([x / l, y / l, z / l]); }
  for (let i = 0; i < 44; i++) { const y = 1 - 2 * (i + 0.5) / 44, r = Math.sqrt(1 - y * y), a = i * 2.399963; d.push([Math.cos(a) * r, y, Math.sin(a) * r]); }
  return d;
})();
export function guscio(pos) {
  const n = pos.length, scelti = new Set();
  for (const [x, y, z] of DIREZIONI) {
    let m = -Infinity, k = 0;
    for (let i = 0; i < n; i += 3) { const v = pos[i] * x + pos[i + 1] * y + pos[i + 2] * z; if (v > m) { m = v; k = i; } }
    scelti.add(k);
  }
  let r = 0; for (const k of scelti) r = Math.max(r, Math.hypot(pos[k], pos[k + 1], pos[k + 2]));
  const fuori = [], vicino = (r * 0.004) ** 2;
  for (const k of scelti) {
    let c = false;
    for (let j = 0; j < fuori.length && !c; j += 3) c = (fuori[j] - pos[k]) ** 2 + (fuori[j + 1] - pos[k + 1]) ** 2 + (fuori[j + 2] - pos[k + 2]) ** 2 < vicino;
    if (!c) fuori.push(pos[k], pos[k + 1], pos[k + 2]);
  }
  return Float64Array.from(fuori);
}

const punto = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const croce = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const meno = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const norma = (a) => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
function gira(q, x, y, z) {
  const [a, b, c, w] = q, tx = 2 * (b * z - c * y), ty = 2 * (c * x - a * z), tz = 2 * (a * y - b * x);
  return [x + w * tx + b * tz - c * ty, y + w * ty + c * tx - a * tz, z + w * tz + a * ty - b * tx];
}

// --- Due pezzi si toccano? E da che parte si separano prima? --------------------------------------------------------------
function sporge(A, B, d) {  // il punto di «A meno B» più lontano in quella direzione
  const a = A.mondo, b = B.mondo; let ma = -Infinity, mb = Infinity, ka = 0, kb = 0;
  for (let i = 0; i < a.length; i += 3) { const v = a[i] * d[0] + a[i + 1] * d[1] + a[i + 2] * d[2]; if (v > ma) { ma = v; ka = i; } }
  for (let i = 0; i < b.length; i += 3) { const v = b[i] * d[0] + b[i + 1] * d[1] + b[i + 2] * d[2]; if (v < mb) { mb = v; kb = i; } }
  return [a[ka] - b[kb], a[ka + 1] - b[kb + 1], a[ka + 2] - b[kb + 2]];
}
const opposto = (a) => [-a[0], -a[1], -a[2]];
function siToccano(A, B) {  // il tetraedro che contiene l'origine, o null
  let d = norma(meno(B.p, A.p)); if (!punto(d, d)) d = [0, 1, 0];
  let s = [sporge(A, B, d)]; d = opposto(s[0]);
  for (let giro = 0; giro < 40; giro++) {
    if (punto(d, d) < 1e-18) d = [0.3, 1, 0.2];
    const p = sporge(A, B, d); if (punto(p, d) < 0) return null;
    s.unshift(p);
    if (s.length === 2) {
      const ab = meno(s[1], s[0]), ao = opposto(s[0]);
      if (punto(ab, ao) > 0) { d = croce(croce(ab, ao), ab); if (punto(d, d) < 1e-18) d = croce(ab, [ab[1] + 1, ab[2], ab[0]]); } else { s = [s[0]]; d = ao; }
    } else if (s.length === 3) [s, d] = triangolo(s);
    else {
      const [a, b, c, e] = s, ao = opposto(a), abc = croce(meno(b, a), meno(c, a)), ace = croce(meno(c, a), meno(e, a)), aeb = croce(meno(e, a), meno(b, a));
      if (punto(abc, ao) > 0) [s, d] = triangolo([a, b, c]);
      else if (punto(ace, ao) > 0) [s, d] = triangolo([a, c, e]);
      else if (punto(aeb, ao) > 0) [s, d] = triangolo([a, e, b]);
      else return s;
    }
  }
  return null;
}
function triangolo([a, b, c]) {
  const ab = meno(b, a), ac = meno(c, a), ao = opposto(a), n = croce(ab, ac);
  if (punto(croce(n, ac), ao) > 0) {
    if (punto(ac, ao) > 0) return [[a, c], croce(croce(ac, ao), ac)];
  } else if (punto(croce(ab, n), ao) <= 0) return punto(n, ao) > 0 ? [[a, b, c], n] : [[a, c, b], opposto(n)];
  return punto(ab, ao) > 0 ? [[a, b], croce(croce(ab, ao), ab)] : [[a], ao];
}
function comeSiSeparano(A, B, s) {  // la faccia di «A meno B» più vicina all'origine: { n (da A verso B), quanto }
  const v = [...s], facce = [];
  const faccia = (i, j, k) => {
    let n = croce(meno(v[j], v[i]), meno(v[k], v[i])); const l = Math.hypot(...n); if (l < 1e-14) return null;
    n = [n[0] / l, n[1] / l, n[2] / l]; let d = punto(n, v[i]);
    if (d < 0) { n = opposto(n); d = -d; return { i, j: k, k: j, n, d }; }
    return { i, j, k, n, d };
  };
  for (const [i, j, k] of [[0, 1, 2], [0, 2, 3], [0, 3, 1], [1, 3, 2]]) { const f = faccia(i, j, k); if (!f) return null; facce.push(f); }
  for (let giro = 0; giro < 34; giro++) {
    let m = null; for (const f of facce) if (!m || f.d < m.d) m = f;
    if (!m) return null;
    const p = sporge(A, B, m.n), oltre = punto(p, m.n) - m.d;
    if (oltre < 2e-4 || giro === 33) return { n: m.n, quanto: m.d };
    const k = v.push(p) - 1, bordi = new Map();
    for (let i = facce.length - 1; i >= 0; i--) {
      const f = facce[i]; if (punto(f.n, meno(p, v[f.i])) <= 1e-10) continue;
      for (const [x, y] of [[f.i, f.j], [f.j, f.k], [f.k, f.i]]) if (!bordi.delete(`${y},${x}`)) bordi.set(`${x},${y}`, [x, y]);
      facce.splice(i, 1);
    }
    if (!bordi.size) return { n: m.n, quanto: m.d };
    for (const [x, y] of bordi.values()) {
      const f = faccia(x, y, k); if (f) facce.push(f);
    }
    if (facce.length > 240) return { n: m.n, quanto: m.d };
  }
  return null;
}

// Dove si toccano: le due facce appoggiate si ritagliano una con l'altra, e restano gli angoli del pezzo in comune
function contorno(l) {  // l'inviluppo dei punti sul piano, in giro
  if (l.length < 3) return l;
  const p = [...l].sort((a, b) => a[0] - b[0] || a[1] - b[1]), lato = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const meta = (q) => { const r = []; for (const x of q) { while (r.length > 1 && lato(r[r.length - 2], r[r.length - 1], x) <= 1e-12) r.pop(); r.push(x); } r.pop(); return r; };
  return [...meta(p), ...meta(p.reverse())];
}
function ritaglia(chi, con) {
  let r = chi;
  for (let i = 0; i < con.length && r.length; i++) {
    const a = con[i], b = con[(i + 1) % con.length], dentro = (p) => (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]), q = [];
    for (let j = 0; j < r.length; j++) {
      const p = r[j], s = r[(j + 1) % r.length], dp = dentro(p), ds = dentro(s);
      if (dp >= 0) q.push(p);
      if (dp * ds < 0 && !(r.length === 2 && j)) { const t = dp / (dp - ds); q.push([p[0] + (s[0] - p[0]) * t, p[1] + (s[1] - p[1]) * t]); }
    }
    r = q;
  }
  return r;
}
function doveSiToccano(A, B, n) {
  const u = norma(Math.abs(n[1]) < 0.8 ? croce(n, [0, 1, 0]) : croce(n, [1, 0, 0])), v = croce(n, u);
  const faccia = (m, segno) => {
    let max = -Infinity; const h = [];
    for (let i = 0; i < m.length; i += 3) { const x = segno * (m[i] * n[0] + m[i + 1] * n[1] + m[i + 2] * n[2]); h.push(x); max = Math.max(max, x); }
    const f = [];
    for (let i = 0; i < h.length; i++) if (h[i] > max - 0.012) f.push([m[i * 3] * u[0] + m[i * 3 + 1] * u[1] + m[i * 3 + 2] * u[2], m[i * 3] * v[0] + m[i * 3 + 1] * v[1] + m[i * 3 + 2] * v[2]]);
    return { f: contorno(f), h: segno * max };
  };
  const a = faccia(A.mondo, 1), b = faccia(B.mondo, -1), alto = (a.h + b.h) / 2; let c;
  if (a.f.length > 2 && b.f.length > 2) c = ritaglia(a.f, b.f);
  else if (a.f.length > 2 || b.f.length > 2) c = ritaglia(a.f.length > 2 ? b.f : a.f, a.f.length > 2 ? a.f : b.f);
  else if (a.f.length === 2 && b.f.length === 2) {  // due spigoli che si incrociano
    const [p, q] = a.f, [r, s] = b.f, d = [q[0] - p[0], q[1] - p[1]], e = [s[0] - r[0], s[1] - r[1]], x = d[0] * e[1] - d[1] * e[0];
    const t = Math.abs(x) < 1e-9 ? 0.5 : Math.min(1, Math.max(0, ((r[0] - p[0]) * e[1] - (r[1] - p[1]) * e[0]) / x)); c = [[p[0] + d[0] * t, p[1] + d[1] * t]];
  } else c = [a.f.length === 1 ? a.f[0] : b.f[0]];
  if (!c.length) { const m = (l) => l.reduce((s, p) => [s[0] + p[0] / l.length, s[1] + p[1] / l.length], [0, 0]), x = m(a.f), y = m(b.f); c = [[(x[0] + y[0]) / 2, (x[1] + y[1]) / 2]]; }
  if (c.length > 4) { const passo = c.length / 4; c = [0, 1, 2, 3].map((i) => c[Math.floor(i * passo)]); }
  return c.map(([x, y]) => [u[0] * x + v[0] * y + n[0] * alto, u[1] * x + v[1] * y + n[1] * alto, u[2] * x + v[2] * y + n[2] * alto]);
}

// --- Il banco ---------------------------------------------------------------------------------------------------------------
export function bancoPesi({ g = 5, largo = 1.6, fondo = 1.0, attrito = 0.55, rimbalzo = 0.18 } = {}) {
  const corpi = [], colpi = [];
  let resto = 0, pareti = [largo, fondo], lento = 0;
  const pesi = (c) => {  // quanto è duro da muovere e da girare, dalla sua scatola
    let a = [Infinity, Infinity, Infinity], b = [-Infinity, -Infinity, -Infinity];
    for (let i = 0; i < c.punti.length; i += 3) for (let k = 0; k < 3; k++) { a[k] = Math.min(a[k], c.punti[i + k]); b[k] = Math.max(b[k], c.punti[i + k]); }
    const s = [0, 1, 2].map((k) => Math.max(b[k] - a[k], 0.02)); c.r = 0;
    for (let i = 0; i < c.punti.length; i += 3) c.r = Math.max(c.r, Math.hypot(c.punti[i], c.punti[i + 1], c.punti[i + 2]));
    c.lati = s; c.m = Math.max(s[0] * s[1] * s[2], 1e-4) * c.densita; c.im = 1 / c.m;
    // un po' più «pesante da girare» del vero: i pezzi sottili non tremano
    c.ii = [12 / (c.m * (s[1] ** 2 + s[2] ** 2) * 1.4), 12 / (c.m * (s[0] ** 2 + s[2] ** 2) * 1.4), 12 / (c.m * (s[0] ** 2 + s[1] ** 2) * 1.4)];
  };
  const metti = (c) => {  // i suoi punti dove sono adesso
    const { punti: l, mondo: m, p, q } = c, [x, y, z, w] = q;
    const a = 1 - 2 * (y * y + z * z), b = 2 * (x * y - z * w), d = 2 * (x * z + y * w), e = 2 * (x * y + z * w), f = 1 - 2 * (x * x + z * z), h = 2 * (y * z - x * w), i = 2 * (x * z - y * w), j = 2 * (y * z + x * w), k = 1 - 2 * (x * x + y * y);
    let giu = Infinity;
    for (let n = 0; n < l.length; n += 3) {
      const X = l[n], Y = l[n + 1], Z = l[n + 2];
      m[n] = a * X + b * Y + d * Z + p[0]; m[n + 1] = e * X + f * Y + h * Z + p[1]; m[n + 2] = i * X + j * Y + k * Z + p[2];
      if (m[n + 1] < giu) giu = m[n + 1];
    }
    c.giu = giu;
  };
  const inerzia = (c, t) => { const [x, y, z, w] = c.q, l = gira([-x, -y, -z, w], ...t); return gira(c.q, l[0] * c.ii[0], l[1] * c.ii[1], l[2] * c.ii[2]); };
  const mosso = (c) => !c.tenuto && !c.dorme;
  const sveglia = (c) => { c.dorme = false; c.quieto = 0; };

  function contatti() {
    const l = [];
    for (const c of corpi) {
      if (c.dorme) continue;
      metti(c); const m = c.mondo;
      if (c.tenuto) continue;
      // il piano del banco e i bordi: niente rotola via
      const piani = [[1, -1, 0]];
      for (const [k, max] of [[0, pareti[0]], [2, pareti[1]]]) { if (c.p[k] + c.r > max) piani.push([k, 1, max]); if (c.p[k] - c.r < -max) piani.push([k, -1, max]); }
      for (const [k, verso, max] of piani) {
        if (k === 1 && c.giu > MARGINE) continue;
        let fondoMax = 0; const n = [0, 0, 0]; n[k] = verso; const suoi = [];
        for (let i = 0; i < m.length; i += 3) {
          const quanto = verso * m[i + k] - max; if (quanto < -MARGINE) continue;
          suoi.push({ A: c, B: null, n, p: [m[i], m[i + 1], m[i + 2]], quanto }); fondoMax = Math.max(fondoMax, quanto);
        }
        if (suoi.length) { suoi[0].corregge = fondoMax; l.push(...(suoi.length > 12 ? suoi.sort((a, b) => b.quanto - a.quanto).slice(0, 12) : suoi)); if (suoi.length > 12) { for (const s of suoi) s.corregge = 0; suoi[0].corregge = fondoMax; } }
      }
    }
    for (let i = 0; i < corpi.length; i++) for (let j = i + 1; j < corpi.length; j++) {
      const A = corpi[i], B = corpi[j];
      if (!mosso(A) && !mosso(B) && !(A.tenuto && B.dorme) && !(B.tenuto && A.dorme)) continue;
      const dx = A.p[0] - B.p[0], dy = A.p[1] - B.p[1], dz = A.p[2] - B.p[2], r = A.r + B.r;
      if (dx * dx + dy * dy + dz * dz > r * r) continue;
      const s = siToccano(A, B); if (!s) continue;
      const e = comeSiSeparano(A, B, s); if (!e) continue;
      // uno dei due dormiva: si sveglia se l'altro lo spinge davvero
      const forte = (c) => c.tenuto || Math.hypot(...c.v) > 0.12 || Math.hypot(...c.w) > 0.5;
      if (A.dorme && forte(B)) sveglia(A); if (B.dorme && forte(A)) sveglia(B);
      const punti = doveSiToccano(A, B, e.n).map((p) => ({ A, B, n: e.n, p, quanto: e.quanto }));
      if (punti.length) { punti[0].corregge = e.quanto; l.push(...punti); }
    }
    return l;
  }
  const velocita = (c, r) => (c ? [c.v[0] + c.w[1] * r[2] - c.w[2] * r[1], c.v[1] + c.w[2] * r[0] - c.w[0] * r[2], c.v[2] + c.w[0] * r[1] - c.w[1] * r[0]] : [0, 0, 0]);
  const spingi = (c, r, j, segno) => {
    if (!c || !mosso(c)) return;
    const f = [j[0] * segno, j[1] * segno, j[2] * segno]; for (let k = 0; k < 3; k++) c.v[k] += f[k] * c.im;
    const t = inerzia(c, croce(r, f)); for (let k = 0; k < 3; k++) c.w[k] += t[k];
  };
  const inversa = (c, r, d) => (c && mosso(c) ? c.im + punto(croce(inerzia(c, croce(r, d)), r), d) : 0);

  function passo(giu) {
    for (const c of corpi) if (mosso(c)) for (let k = 0; k < 3; k++) c.v[k] += giu[k] * g * PASSO;
    const l = contatti();
    for (const x of l) {
      x.rA = meno(x.p, x.A.p); x.rB = x.B ? meno(x.p, x.B.p) : null; x.jn = 0; x.j1 = 0; x.j2 = 0;
      x.t1 = norma(Math.abs(x.n[1]) < 0.8 ? croce(x.n, [0, 1, 0]) : croce(x.n, [1, 0, 0])); x.t2 = croce(x.n, x.t1);
      const m = (d) => 1 / Math.max(inversa(x.A, x.rA, d) + inversa(x.B, x.rB, d), 1e-9);
      x.mn = m(x.n); x.m1 = m(x.t1); x.m2 = m(x.t2);
      const vn = punto(meno(velocita(x.B, x.rB), velocita(x.A, x.rA)), x.n);
      x.salta = vn < -0.7 ? -vn * rimbalzo : 0;
      if (vn < -0.5 && !x.A.tenuto && !(x.B && x.B.tenuto)) colpi.push({ forza: -vn, c: x.A });
      x.lascia = Math.min(0, x.quanto) / PASSO;  // quasi a contatto: può ancora scendere di quel pelo
      for (const c of [x.A, x.B]) if (c) c.tocca = true;
    }
    for (let giro = 0; giro < (lento ? 6 : GIRI); giro++) for (const x of l) {
      const dv = meno(velocita(x.B, x.rB), velocita(x.A, x.rA));
      const j = Math.max(0, x.jn - (punto(dv, x.n) - x.salta - x.lascia) * x.mn), d = j - x.jn; x.jn = j;
      if (d) { const f = [x.n[0] * d, x.n[1] * d, x.n[2] * d]; spingi(x.B, x.rB, f, 1); spingi(x.A, x.rA, f, -1); }
      const dv2 = meno(velocita(x.B, x.rB), velocita(x.A, x.rA)), max = attrito * x.jn;
      for (const [t, m, k] of [[x.t1, x.m1, 'j1'], [x.t2, x.m2, 'j2']]) {
        const n = Math.min(max, Math.max(-max, x[k] - punto(dv2, t) * m)), e = n - x[k]; x[k] = n;
        if (e) { const f = [t[0] * e, t[1] * e, t[2] * e]; spingi(x.B, x.rB, f, 1); spingi(x.A, x.rA, f, -1); }
      }
    }
    for (const c of corpi) {
      if (!mosso(c)) continue;
      const max = 7, l1 = Math.hypot(...c.v), l2 = Math.hypot(...c.w), frena = c.tocca ? Math.exp(-PASSO * 1.6) : 1, a = l1 > max ? max / l1 : 1, b = (l2 > 14 ? 14 / l2 : 1) * Math.exp(-PASSO * (c.tocca ? 2.6 : 0.3));
      for (let k = 0; k < 3; k++) { c.v[k] *= a * frena; c.w[k] *= b; c.p[k] += c.v[k] * PASSO; }
      const [x, y, z, w] = c.q, [i, j, k] = c.w, h = PASSO / 2, q = [x + h * (i * w + j * z - k * y), y + h * (j * w + k * x - i * z), z + h * (k * w + i * y - j * x), w - h * (i * x + j * y + k * z)], n = Math.hypot(...q);
      c.q = q.map((e) => e / n);
      c.quieto = Math.hypot(...c.v) < 0.035 && Math.hypot(...c.w) < 0.12 && c.tocca ? c.quieto + PASSO : 0;
      if (c.quieto > 0.45) { c.dorme = true; c.v = [0, 0, 0]; c.w = [0, 0, 0]; metti(c); }
      c.tocca = false;
    }
    for (const x of l) {  // chi è finito un po' dentro esce piano, senza schizzare
      if (!(x.corregge > MARGINE * 0.5)) continue;
      const d = Math.min((x.corregge - MARGINE * 0.5) * 0.25, 0.008), a = mosso(x.A) ? x.A.im : 0, b = x.B && mosso(x.B) ? x.B.im : 0, s = a + b; if (!s) continue;
      for (let k = 0; k < 3; k++) { if (a) x.A.p[k] -= x.n[k] * d * a / s; if (b) x.B.p[k] += x.n[k] * d * b / s; }
    }
  }
  return {
    corpi, colpi,
    aggiungi({ pos, p, q = [0, 0, 0, 1], scala = 1, densita = 1, v = [0, 0, 0], w = [0, 0, 0] }) {
      const forma = guscio(pos), c = { forma, punti: forma.map((x) => x * scala), mondo: new Float64Array(forma.length), scala, densita, p: [...p], q: [...q], v: [...v], w: [...w], tenuto: false, dorme: false, quieto: 0, tocca: false };
      pesi(c); metti(c); corpi.push(c); return c;
    },
    togli(c) { const i = corpi.indexOf(c); if (i >= 0) corpi.splice(i, 1); this.sveglia(); },
    misura(c, scala) { if (Math.abs(scala - c.scala) < 1e-4) return; c.scala = scala; c.punti = c.forma.map((x) => x * scala); pesi(c); this.sveglia(); },
    // portato da una mano: va dove va lei e spinge gli altri; lasciato, tiene lo slancio (si può lanciare)
    tieni(c, p, q, dt) {
      if (!c.tenuto) { c.tenuto = true; c.dorme = false; this.sveglia(); c.v = [0, 0, 0]; c.w = [0, 0, 0]; }
      const t = Math.max(dt, 1 / 240), k = Math.min(1, t * 14), s = c.q[0] * q[0] + c.q[1] * q[1] + c.q[2] * q[2] + c.q[3] * q[3] < 0 ? -1 : 1;
      const [x, y, z, w] = c.q, [a, b, d, e] = q.map((n) => n * s), giro = [2 * (a * w - e * x - b * z + d * y), 2 * (b * w - e * y - d * x + a * z), 2 * (d * w - e * z - a * y + b * x)];
      for (let i = 0; i < 3; i++) { c.v[i] += ((p[i] - c.p[i]) / t - c.v[i]) * k; c.w[i] += (giro[i] / t - c.w[i]) * k; }
      c.p = [...p]; c.q = [...q]; metti(c);
    },
    lascia(c, tetto = 4.5) {
      c.tenuto = false; const l = Math.hypot(...c.v), g2 = Math.hypot(...c.w); if (l > tetto) c.v = c.v.map((x) => x * tetto / l); if (g2 > 9) c.w = c.w.map((x) => x * 9 / g2);
      this.sveglia();
    },
    sveglia() { for (const c of corpi) sveglia(c); },
    bordi(x, z) { pareti = [x, z]; this.sveglia(); },
    peso(nuovo) { g = nuovo; this.sveglia(); },
    get fermi() { return corpi.every((c) => c.dorme || c.tenuto); },
    // giu: da che parte tira il peso (il banco inclinato fa scivolare i pezzi). Torna vero se qualcosa si è mosso
    avanti(dt, giu = [0, -1, 0]) {
      colpi.length = 0; if (!corpi.length || corpi.every((c) => c.dorme)) { resto = 0; return false; }
      resto = Math.min(resto + dt, PASSO * 5); const inizio = performance.now(); let fatti = 0;
      while (resto >= PASSO) { passo(giu); resto -= PASSO; fatti++; if (performance.now() - inizio > 9) { resto = 0; break; } }  // un apparecchio lento: rallenta la caduta, non lo schermo
      if (fatti) lento = (performance.now() - inizio) / fatti > 3 ? 1 : 0;
      return true;
    },
  };
}

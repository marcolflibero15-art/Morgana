// Le parti di un modello d'un pezzo solo, riconosciute dalla forma: le ruote, la testa, il manico, il paralume. Il modello si
// riempie di cubetti e si copre di sfere, grandi dove è grosso e piccole dove è sottile; poi le zone vicine si uniscono
// finché da dentro «si vedono»: due punti dello stesso braccio si guardano attraverso il pieno, tra il braccio e il busto c'è di
// mezzo l'aria. Alla fine la pelle si divide lungo i confini e ogni parte si richiude, così è un pezzo vero.
import { saldaVertici } from './maglia.js';

const VICINI = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]];

// i cubetti pieni. Ogni triangolo segna dove si entra e dove si esce lungo i tre assi; decide la maggioranza
export function riempi(pos, celle = 64) {
  const min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < pos.length; i += 3) for (let k = 0; k < 3; k++) { const v = pos[i + k]; if (v < min[k]) min[k] = v; if (v > max[k]) max[k] = v; }
  const h = Math.max(max[0] - min[0], max[1] - min[1], max[2] - min[2], 1e-9) / celle;
  const n = [0, 1, 2].map((k) => Math.max(1, Math.ceil((max[k] - min[k]) / h)) + 4), o = [0, 1, 2].map((k) => min[k] - 2 * h);
  const passo = [1, n[0], n[0] * n[1]], tot = n[0] * n[1] * n[2], voti = new Uint8Array(tot), giro = new Int16Array(tot);
  for (let a = 0; a < 3; a++) {
    const u = (a + 1) % 3, v = (a + 2) % 3; giro.fill(0);
    for (let i = 0; i + 8 < pos.length; i += 9) {
      const x0 = (pos[i + u] - o[u]) / h - 0.50013, y0 = (pos[i + v] - o[v]) / h - 0.50029, z0 = (pos[i + a] - o[a]) / h - 0.5;
      const x1 = (pos[i + 3 + u] - o[u]) / h - 0.50013, y1 = (pos[i + 3 + v] - o[v]) / h - 0.50029, z1 = (pos[i + 3 + a] - o[a]) / h - 0.5;
      const x2 = (pos[i + 6 + u] - o[u]) / h - 0.50013, y2 = (pos[i + 6 + v] - o[v]) / h - 0.50029, z2 = (pos[i + 6 + a] - o[a]) / h - 0.5;
      const area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0);
      if (!area) continue;
      const da = Math.ceil(Math.min(x0, x1, x2)), aa = Math.floor(Math.max(x0, x1, x2)), db = Math.ceil(Math.min(y0, y1, y2)), ab = Math.floor(Math.max(y0, y1, y2));
      for (let y = db; y <= ab; y++) for (let x = da; x <= aa; x++) {
        const e2 = ((x1 - x0) * (y - y0) - (x - x0) * (y1 - y0)) / area, e1 = ((x - x0) * (y2 - y0) - (x2 - x0) * (y - y0)) / area, e0 = 1 - e1 - e2;
        if (e0 < 0 || e1 < 0 || e2 < 0) continue;
        const k = Math.max(0, Math.ceil(z0 * e0 + z1 * e1 + z2 * e2));
        if (k < n[a]) giro[x * passo[u] + y * passo[v] + k * passo[a]] += area > 0 ? -1 : 1;
      }
    }
    for (let y = 0; y < n[v]; y++) for (let x = 0; x < n[u]; x++) {
      let s = 0;
      for (let k = 0, i = x * passo[u] + y * passo[v]; k < n[a]; k++, i += passo[a]) { s += giro[i]; if (s !== 0) voti[i]++; }
    }
  }
  const pieno = new Uint8Array(tot);
  for (let i = 0; i < tot; i++) if (voti[i] > 1) pieno[i] = 1;
  return { n, o, h, pieno };
}

function distanze({ n, pieno }) {  // quanto è lontano il vuoto, da ogni cubetto pieno (al quadrato, esatta)
  const d = new Float32Array(pieno.length), LONTANO = 1e6;
  for (let i = 0; i < d.length; i++) d[i] = pieno[i] ? LONTANO : 0;
  const lungo = Math.max(...n), f = new Float32Array(lungo), v = new Int32Array(lungo), z = new Float32Array(lungo + 1), passo = [1, n[0], n[0] * n[1]];
  for (let a = 0; a < 3; a++) {
    const u = (a + 1) % 3, w = (a + 2) % 3, m = n[a], s = passo[a];
    for (let y = 0; y < n[w]; y++) for (let x = 0; x < n[u]; x++) {
      const base = x * passo[u] + y * passo[w];
      for (let q = 0; q < m; q++) f[q] = d[base + q * s];
      let k = 0; v[0] = 0; z[0] = -Infinity; z[1] = Infinity;
      for (let q = 1; q < m; q++) {
        let t = ((f[q] + q * q) - (f[v[k]] + v[k] * v[k])) / (2 * q - 2 * v[k]);
        while (t <= z[k]) { k--; t = ((f[q] + q * q) - (f[v[k]] + v[k] * v[k])) / (2 * q - 2 * v[k]); }
        k++; v[k] = q; z[k] = t; z[k + 1] = Infinity;
      }
      k = 0;
      for (let q = 0; q < m; q++) { while (z[k + 1] < q) k++; d[base + q * s] = (q - v[k]) * (q - v[k]) + f[v[k]]; }
    }
  }
  return d;
}

// Le parti: { n, o, h, parti (di ogni cubetto, da 1; anche fuori, per vicinanza), quante, volumi } oppure null se è tutto d'un pezzo
export function trovaParti(pos, { celle = 64, massimo = 10, minimo = 0.012, soglia = 0.68, tubo: curva = 0.55, strozza = 0.4, salto = 0.25 } = {}) {
  const g = riempi(pos, celle), { n, pieno } = g, sx = 1, sy = n[0], sz = n[0] * n[1], d2 = distanze(g);
  const pieni = []; for (let i = 0; i < pieno.length; i++) if (pieno[i]) pieni.push(i);
  if (pieni.length < 200) return null;
  pieni.sort((a, b) => d2[b] - d2[a] || a - b);
  const di = new Int32Array(pieno.length).fill(-1), coperto = new Uint8Array(pieno.length), zone = [], spesse = [];  // spesse: quanto è grossa ogni zona
  const palla = (i, r, fai) => {
    const x = i % sy, y = Math.floor(i / sy) % n[1], z = Math.floor(i / sz), R = Math.floor(r), rr = r * r;
    for (let c = Math.max(0, z - R); c <= Math.min(n[2] - 1, z + R); c++) for (let b = Math.max(0, y - R); b <= Math.min(n[1] - 1, y + R); b++) {
      const q = rr - (c - z) ** 2 - (b - y) ** 2;
      if (q < 0) continue;
      const w = Math.floor(Math.sqrt(q));
      for (let a = Math.max(0, x - w), j = c * sz + b * sy + a; a <= Math.min(n[0] - 1, x + w); a++, j++) fai(j);
    }
  };
  for (const i of pieni) {
    if (coperto[i]) continue;
    const r = Math.sqrt(d2[i]), k = zone.length;
    zone.push([]);
    palla(i, Math.max(r + 0.8, 2.2), (j) => { coperto[j] = 1; });
    spesse.push(r);
    di[i] = k;
    palla(i, r, (j) => { if (pieno[j] && di[j] < 0) di[j] = k; });
  }
  // i cubetti rimasti vanno con la zona più vicina, passando dal pieno
  let onda = pieni.filter((i) => di[i] >= 0);
  const spostamenti = [sx, -sx, sy, -sy, sz, -sz];
  while (onda.length) { const dopo = []; for (const i of onda) for (const s of spostamenti) { const j = i + s; if (pieno[j] && di[j] < 0) { di[j] = di[i]; dopo.push(j); } } onda = dopo; }
  for (const i of pieni) if (di[i] >= 0) zone[di[i]].push(i);

  // un sorteggio sempre uguale: riaperto, il modello si divide allo stesso modo
  let seme = 12345; const sorte = (m) => { seme = (Math.imul(seme, 1103515245) + 12345) & 0x7fffffff; return seme % m; };
  const campione = (z) => { const c = []; for (let k = 0; k < 28; k++) c.push(z[sorte(z.length)]); return c; };
  const punti = zone.map((z) => (z.length ? campione(z) : null)), lati = zone.map(() => new Map());  // con chi confina: [quanto, quanto è grosso lì]
  const unisciLato = (a, b, q, r) => { const l = lati[a].get(b); if (l) { l[0] += q; if (r > l[1]) l[1] = r; } else { const x = [q, r]; lati[a].set(b, x); lati[b].set(a, x); } };
  for (const i of pieni) for (const s of [sx, sy, sz]) { const j = i + s; if (pieno[j] && di[j] !== di[i] && di[j] >= 0 && di[i] >= 0) unisciLato(di[i], di[j], 1, Math.sqrt(Math.max(d2[i], d2[j]))); }
  const siVedono = (a, b) => {  // quante coppie di punti si guardano senza uscire dal pieno
    const p = punti[a], q = punti[b]; let si = 0; const PROVE = 84;
    for (let k = 0; k < PROVE; k++) {
      const i = p[k % 28], j = q[(k * 11 + (k / 28 | 0) * 5) % 28], x = i % sy, y = Math.floor(i / sy) % n[1], z = Math.floor(i / sz);
      const dx = j % sy - x, dy = Math.floor(j / sy) % n[1] - y, dz = Math.floor(j / sz) - z, L = Math.hypot(dx, dy, dz), passi = Math.max(1, Math.ceil(L / 0.8));
      let fuori = 0; const tollera = Math.max(1, passi * 0.07);
      for (let t = 1; t < passi && fuori <= tollera; t++) { const f = t / passi; if (!pieno[Math.round(x + dx * f) + Math.round(y + dy * f) * sy + Math.round(z + dz * f) * sz]) fuori++; }
      if (fuori <= tollera) si++;
    }
    return si / PROVE;
  };
  const chiave = (a, b) => (a < b ? a * 65536 + b : b * 65536 + a);
  // una briciola è piccola e corta: lo stelo di una lampada pesa niente, ma è una parte
  const scatole = zone.map((z) => { const s = [1e9, 1e9, 1e9, -1, -1, -1]; for (const i of z) { const p = [i % sy, Math.floor(i / sy) % n[1], Math.floor(i / sz)]; for (let k = 0; k < 3; k++) { if (p[k] < s[k]) s[k] = p[k]; if (p[k] > s[k + 3]) s[k + 3] = p[k]; } } return s; });
  const briciola = (k) => { const s = scatole[k], v = zone[k].length / totale; 
    if (v >= minimo) return false;
    if (v < minimo * 0.12 || Math.max(s[3] - s[0], s[4] - s[1], s[5] - s[2]) < celle * 0.17) return true;
    const pelle = zone[k].length ** (2 / 3); for (const [q] of lati[k].values()) if (q > pelle) return true;  // un velo steso su un corpo più grosso
    return false;
  };
  let fine = false;
  const totale = pieni.length, visti = new Map(), voto = (a, b) => {
    const [q, r] = lati[a].get(b), A = zone[a].length, B = zone[b].length, piccola = Math.min(A, B), contatto = Math.min(1, q / (1.1 * piccola ** (2 / 3)));
    let v = visti.get(chiave(a, b));  // guardarsi costa: si riprova solo se una delle due è cresciuta davvero
    if (!v || A + B > v[1] * 1.12) visti.set(chiave(a, b), v = [siVedono(a, b), A + B]);
    // grosso uguale di qua, di là e sul confine: è lo stesso tubo che continua (o che curva), non due parti
    const continua = Math.min(r / spesse[a], r / spesse[b], 1), tubo = Math.max(0, continua - 0.72) / 0.28;
    // una strozzatura (il collo) e un salto di grossezza (la gamba sotto il busto) dicono che lì finisce una parte
    const sottile = Math.min(spesse[a], spesse[b]), stacco = strozza * (1 - Math.min(1, r / sottile)) + salto * (1 - sottile / Math.max(spesse[a], spesse[b]));
    return v[0] * 0.8 + contatto * 0.2 + tubo * curva - stacco + (fine && (briciola(a) || briciola(b)) ? 2 : 0);  // alla fine le briciole si attaccano a qualcuno
  };
  const vive = new Set(zone.map((_, k) => k).filter((k) => zone[k].length)), voti = new Map();
  for (const a of vive) for (const b of lati[a].keys()) if (a < b) voti.set(chiave(a, b), voto(a, b));
  while (vive.size > 1) {
    let meglio = -1, k = 0;
    for (const [c, v] of voti) if (v > meglio) { meglio = v; k = c; }
    if (meglio < soglia && !fine) { fine = true; for (const [c] of voti) voti.set(c, voto(Math.floor(c / 65536), c % 65536)); continue; }
    if (meglio < 0 || (meglio < soglia && vive.size <= massimo)) break;
    let a = Math.floor(k / 65536), b = k % 65536;
    if (zone[a].length < zone[b].length) [a, b] = [b, a];
    const pa = punti[a], pb = punti[b], quota = zone[a].length / (zone[a].length + zone[b].length);
    spesse[a] = spesse[a] * quota + spesse[b] * (1 - quota);
    scatole[a] = scatole[a].map((x, k) => (k < 3 ? Math.min(x, scatole[b][k]) : Math.max(x, scatole[b][k])));
    for (const i of zone[b]) zone[a].push(i);
    punti[a] = pa.map((x, t) => (sorte(1000) < quota * 1000 ? x : pb[t])); zone[b] = []; vive.delete(b);
    for (const c of lati[a].keys()) voti.delete(chiave(a, c));
    for (const [c, [q, r]] of lati[b]) { voti.delete(chiave(b, c)); lati[c].delete(b); if (c !== a) unisciLato(a, c, q, r); }
    lati[b].clear();
    for (const c of lati[a].keys()) voti.set(chiave(a, c), voto(a, c));
  }
  // le parti che non si toccano affatto restano divise; le briciole staccate no
  const parti = [...vive].filter((k) => !briciola(k)).sort((a, b) => zone[b].length - zone[a].length).slice(0, 24);
  if (parti.length < 2) return null;
  const etichette = new Uint8Array(pieno.length);
  parti.forEach((k, i) => { for (const c of zone[k]) etichette[c] = i + 1; });
  const grosso = (a, b) => lati[parti[a - 1]]?.get(parti[b - 1])?.[1] || 2;
  raddrizza(etichette, pieno, n, grosso);
  const volumi = new Array(parti.length).fill(0); for (const i of pieni) if (etichette[i]) volumi[etichette[i] - 1] += 1 / totale;
  return { n, o: g.o, h: g.h, parti: spandi(etichette, n), quante: parti.length, volumi };
}
// i confini tirati come una pellicola: ogni cubetto sul confine va con la parte che ha più attorno, un po' di volte. Così un
// confine storto si raddrizza e scivola dove la forma è più stretta. Poi ogni parte resta un pezzo solo: gli avanzi passano a chi li tocca
function raddrizza(e, pieno, n, grosso) {
  const sy = n[0], sz = n[0] * n[1], passi = [1, -1, sy, -sy, sz, -sz], palle = new Map(), conti = new Int32Array(27);
  const palla = (r) => {
    if (!palle.has(r)) { const l = [], R = Math.ceil(r); for (let c = -R; c <= R; c++) for (let b = -R; b <= R; b++) for (let a = -R; a <= R; a++) if (a * a + b * b + c * c <= r * r + 0.01) l.push(a, b, c); palle.set(r, l); }
    return palle.get(r);
  };
  let fronte = []; for (let i = 0; i < e.length; i++) if (e[i] && passi.some((s) => e[i + s] && e[i + s] !== e[i])) fronte.push(i);
  for (let giro = 0; giro < 14 && fronte.length; giro++) {
    const cambi = [], prossimo = new Set();
    for (const i of fronte) {
      const mio = e[i]; let altro = 0; for (const s of passi) if (e[i + s] && e[i + s] !== mio) { altro = e[i + s]; break; }
      if (!altro) continue;
      prossimo.add(i);
      const x = i % sy, y = Math.floor(i / sy) % n[1], z = Math.floor(i / sz), l = palla(Math.min(5, Math.max(2, Math.round(grosso(mio, altro) * 0.8) + 1)));
      conti.fill(0);
      for (let k = 0; k < l.length; k += 3) { const a = x + l[k], b = y + l[k + 1], c = z + l[k + 2]; if (a >= 0 && b >= 0 && c >= 0 && a < n[0] && b < n[1] && c < n[2]) conti[e[a + b * sy + c * sz]]++; }
      let meglio = mio; for (const s of passi) { const q = e[i + s]; if (q && conti[q] > conti[meglio]) meglio = q; }
      if (meglio !== mio) cambi.push(i, meglio);
    }
    if (!cambi.length) break;
    for (let k = 0; k < cambi.length; k += 2) { e[cambi[k]] = cambi[k + 1]; for (const s of passi) if (e[cambi[k] + s]) prossimo.add(cambi[k] + s); }
    fronte = [...prossimo];
  }
  const visto = new Uint8Array(e.length), pezzi = new Map();
  for (let i = 0; i < e.length; i++) {
    if (!e[i] || visto[i]) continue;
    const p = [i]; visto[i] = 1; for (let k = 0; k < p.length; k++) for (const s of passi) { const j = p[k] + s; if (e[j] === e[i] && !visto[j]) { visto[j] = 1; p.push(j); } }
    if (!pezzi.has(e[i])) pezzi.set(e[i], []); pezzi.get(e[i]).push(p);
  }
  for (const [k, l] of pezzi) for (const p of l.sort((a, b) => b.length - a.length).slice(1)) {
    const v = new Map(); for (const i of p) for (const s of passi) { const q = e[i + s]; if (q && q !== k) v.set(q, (v.get(q) || 0) + 1); }
    const chi = [...v].sort((a, b) => b[1] - a[1])[0]?.[0]; if (chi) for (const i of p) e[i] = chi;
  }
}
function spandi(e, n) {  // ogni cubetto senza parte prende quella più vicina
  const sy = n[0], sz = n[0] * n[1]; let onda = [];
  for (let i = 0; i < e.length; i++) if (e[i]) onda.push(i);
  while (onda.length) {
    const dopo = [];
    for (const i of onda) {
      const x = i % sy, y = Math.floor(i / sy) % n[1], z = Math.floor(i / sz);
      for (const [a, b, c] of VICINI) {
        if (x + a < 0 || x + a >= n[0] || y + b < 0 || y + b >= n[1] || z + c < 0 || z + c >= n[2]) continue;
        const j = i + a + b * sy + c * sz; if (!e[j]) { e[j] = e[i]; dopo.push(j); }
      }
    }
    onda = dopo;
  }
  return e;
}

// per ricordarla: una riga di testo (la parte con una lettera maiuscola, poi per quanti cubetti di fila)
export function scriviParti({ n, o, h, parti, quante }) {
  let s = '';
  for (let i = 0; i < parti.length;) { let j = i + 1; while (j < parti.length && parti[j] === parti[i]) j++; s += String.fromCharCode(64 + parti[i]) + (j - i).toString(36); i = j; }
  return { n, o: o.map((x) => +x.toFixed(6)), h: +h.toFixed(8), k: quante, s };
}
export function leggiParti({ n, o, h, k, s }) {
  const parti = new Uint8Array(n[0] * n[1] * n[2]); let i = 0;
  for (const [, l, q] of s.matchAll(/([A-Z])([0-9a-z]+)/g)) { const f = i + parseInt(q, 36); parti.fill(l.charCodeAt(0) - 64, i, f); i = f; }
  return i === parti.length ? { n, o, h, parti, quante: k } : null;
}

// La pelle divisa lungo i confini: [posizioni di ogni parte], ognuna richiusa. `tappa(segmenti, normale)` riempie un bordo
export function separaParti(pos, campo, tappa) {
  const { n, o, h, parti, quante } = campo, sy = n[0], sz = n[0] * n[1], tot = parti.length;
  // quanto ogni parte «pesa» attorno a un punto: sfumato, così i confini vengono lisci e non a gradini
  const pesi = [];
  for (let k = 1; k <= quante; k++) {
    let f = new Float32Array(tot); for (let i = 0; i < tot; i++) f[i] = parti[i] === k ? 1 : 0;
    for (let giro = 0; giro < 2; giro++) for (const s of [1, sy, sz]) { const g = new Float32Array(tot); for (let i = 0; i < tot; i++) g[i] = (f[i] * 2 + (i >= s ? f[i - s] : f[i]) + (i + s < tot ? f[i + s] : f[i])) / 4; f = g; }
    pesi.push(f);
  }
  const { numero, quanti } = saldaVertici(pos), P = new Float32Array(quanti * 3);
  for (let i = 0; i < numero.length; i++) { const v = numero[i] * 3; P[v] = pos[i * 3]; P[v + 1] = pos[i * 3 + 1]; P[v + 2] = pos[i * 3 + 2]; }
  const peso = (k, x, y, z) => {
    const gx = Math.min(n[0] - 1.001, Math.max(0, (x - o[0]) / h - 0.5)), gy = Math.min(n[1] - 1.001, Math.max(0, (y - o[1]) / h - 0.5)), gz = Math.min(n[2] - 1.001, Math.max(0, (z - o[2]) / h - 0.5));
    const a = Math.floor(gx), b = Math.floor(gy), c = Math.floor(gz), fx = gx - a, fy = gy - b, fz = gz - c, i = a + b * sy + c * sz, f = pesi[k];
    const s = (j) => f[j] * (1 - fx) + f[j + 1] * fx;
    return (s(i) * (1 - fy) + s(i + sy) * fy) * (1 - fz) + (s(i + sz) * (1 - fy) + s(i + sz + sy) * fy) * fz;
  };
  const chi = new Uint8Array(quanti);
  for (let v = 0; v < quanti; v++) {
    let m = -1; const x = P[v * 3], y = P[v * 3 + 1], z = P[v * 3 + 2];
    for (let k = 0; k < quante; k++) { const w = peso(k, x, y, z); if (w > m) { m = w; chi[v] = k; } }
  }
  const punti = Array.from(P), tri = Array.from({ length: quante }, () => []), spigoli = new Map();
  const nuovo = (x, y, z) => { punti.push(x, y, z); return punti.length / 3 - 1; };
  const confine = (a, b) => {  // il punto dello spigolo dove si passa da una parte all'altra (lo stesso per i due triangoli)
    if (a > b) [a, b] = [b, a];
    const k = a * quanti + b; let i = spigoli.get(k);
    if (i === undefined) {
      const A = a * 3, B = b * 3, ka = chi[a], kb = chi[b];
      const fa = peso(ka, P[A], P[A + 1], P[A + 2]) - peso(kb, P[A], P[A + 1], P[A + 2]), fb = peso(kb, P[B], P[B + 1], P[B + 2]) - peso(ka, P[B], P[B + 1], P[B + 2]);
      const t = Math.min(0.96, Math.max(0.04, fa / Math.max(fa + fb, 1e-9)));
      spigoli.set(k, i = nuovo(P[A] + (P[B] - P[A]) * t, P[A + 1] + (P[B + 1] - P[A + 1]) * t, P[A + 2] + (P[B + 2] - P[A + 2]) * t));
    }
    return i;
  };
  for (let i = 0; i < numero.length; i += 3) {
    const a = numero[i], b = numero[i + 1], c = numero[i + 2];
    if (a === b || b === c || a === c) continue;
    const ka = chi[a], kb = chi[b], kc = chi[c];
    if (ka === kb && kb === kc) { tri[ka].push(a, b, c); continue; }
    if (ka !== kb && kb !== kc && ka !== kc) {
      const ab = confine(a, b), bc = confine(b, c), ca = confine(c, a), m = nuovo((P[a * 3] + P[b * 3] + P[c * 3]) / 3, (P[a * 3 + 1] + P[b * 3 + 1] + P[c * 3 + 1]) / 3, (P[a * 3 + 2] + P[b * 3 + 2] + P[c * 3 + 2]) / 3);
      tri[ka].push(a, ab, m, a, m, ca); tri[kb].push(b, bc, m, b, m, ab); tri[kc].push(c, ca, m, c, m, bc); continue;
    }
    const [s, p, q] = ka === kb ? [c, a, b] : ka === kc ? [b, c, a] : [a, b, c];  // s da solo dalla sua parte
    const sp = confine(s, p), qs = confine(q, s);
    tri[chi[s]].push(s, sp, qs); tri[chi[p]].push(sp, p, q, sp, q, qs);
  }
  return tri.map((t) => chiudi(t, punti, tappa));
}

function chiudi(t, punti, tappa) {  // i bordi aperti di una parte, in anelli, riempiti
  const largo = punti.length / 3, versi = new Map();
  for (let i = 0; i < t.length; i += 3) for (let k = 0; k < 3; k++) { const a = t[i + k], b = t[i + (k + 1) % 3]; versi.set(a * largo + b, (versi.get(a * largo + b) || 0) + 1); }
  const dopo = new Map();
  for (const [k, q] of versi) { const a = Math.floor(k / largo), b = k % largo; if (q > (versi.get(b * largo + a) || 0)) { if (!dopo.has(a)) dopo.set(a, []); dopo.get(a).push(b); } }
  const anelli = [];
  for (const inizio of dopo.keys()) while (dopo.get(inizio)?.length) {
    const giro = [inizio]; let x = dopo.get(inizio).pop();
    while (x !== inizio && giro.length < 60000) { giro.push(x); const v = dopo.get(x); if (!v?.length) break; x = v.pop(); }
    if (x === inizio && giro.length > 2) anelli.push(giro);
  }
  const p3 = (i) => [punti[i * 3], punti[i * 3 + 1], punti[i * 3 + 2]], info = anelli.map((g) => {
    const s = [0, 0, 0], c = [0, 0, 0]; let lungo = 0;
    for (let i = 0; i < g.length; i++) { const a = p3(g[i]), b = p3(g[(i + 1) % g.length]); s[0] -= a[1] * b[2] - a[2] * b[1]; s[1] -= a[2] * b[0] - a[0] * b[2]; s[2] -= a[0] * b[1] - a[1] * b[0]; for (let k = 0; k < 3; k++) c[k] += a[k] / g.length; lungo += Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]); }
    const area = Math.hypot(...s) / 2; return { g, area, c, lungo, n: s.map((x) => x / Math.max(area * 2, 1e-12)), con: [] };
  }).sort((a, b) => b.area - a.area);
  const fuori = [];
  for (const x of info) {  // un anello dentro un altro, nello stesso piano e al contrario: è un buco (una tazza, un tubo)
    const padre = fuori.find((y) => x.n[0] * y.n[0] + x.n[1] * y.n[1] + x.n[2] * y.n[2] < -0.6 && Math.abs((x.c[0] - y.c[0]) * y.n[0] + (x.c[1] - y.c[1]) * y.n[1] + (x.c[2] - y.c[2]) * y.n[2]) < 0.12 * y.lungo && Math.hypot(x.c[0] - y.c[0], x.c[1] - y.c[1], x.c[2] - y.c[2]) < 0.2 * y.lungo);
    if (padre) padre.con.push(x); else fuori.push(x);
  }
  const extra = [];
  for (const x of fuori) {
    const seg = []; for (const { g } of [x, ...x.con]) for (let i = 0; i < g.length; i++) seg.push(...p3(g[i]), ...p3(g[(i + 1) % g.length]));
    extra.push(tappa(seg, x.n));
  }
  const r = new Float32Array(t.length * 3 + extra.reduce((s, e) => s + e.length, 0));
  for (let i = 0; i < t.length; i++) { const v = t[i] * 3; r[i * 3] = punti[v]; r[i * 3 + 1] = punti[v + 1]; r[i * 3 + 2] = punti[v + 2]; }
  let da = t.length * 3; for (const e of extra) { r.set(e, da); da += e.length; }
  return r;
}

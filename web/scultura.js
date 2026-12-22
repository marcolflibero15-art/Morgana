// Il motore dell'argilla: tira, gonfia, scava, liscia, appiattisci, con annulla e simmetria. Lavora solo sui numeri della
// superficie (posizioni, normali, triangoli), senza sapere niente dello schermo: così si prova anche da solo.

// Una superficie con triangoli grandi (un cubo ne ha 12) non si può modellare: i lati più lunghi di `lato` si dividono a metà,
// finché bastano o finché i triangoli non sono troppi per il computer. Il lato in comune si divide uguale da tutte e due le parti
export function infittisci(pos, idx, lato = 0.055, massimo = 240000) {
  let P = Array.from(pos), T = Array.from(idx);
  for (let giro = 0; giro < 9; giro++) {
    const meta = new Map(), nuovi = [], lungo2 = lato * lato;
    let divisi = 0;
    const lunghezza = (a, b) => (P[a * 3] - P[b * 3]) ** 2 + (P[a * 3 + 1] - P[b * 3 + 1]) ** 2 + (P[a * 3 + 2] - P[b * 3 + 2]) ** 2;
    const taglio = (a, b) => {
      if (lunghezza(a, b) <= lungo2) return -1;
      const chiave = a < b ? a * 4194304 + b : b * 4194304 + a;
      let m = meta.get(chiave);
      if (m === undefined) {
        m = P.length / 3; divisi++;
        P.push((P[a * 3] + P[b * 3]) / 2, (P[a * 3 + 1] + P[b * 3 + 1]) / 2, (P[a * 3 + 2] + P[b * 3 + 2]) / 2);
        meta.set(chiave, m);
      }
      return m;
    };
    for (let i = 0; i < T.length; i += 3) {
      let a = T[i], b = T[i + 1], c = T[i + 2];
      let ab = taglio(a, b), bc = taglio(b, c), ca = taglio(c, a);
      const quanti = (ab >= 0) + (bc >= 0) + (ca >= 0);
      if (!quanti) { nuovi.push(a, b, c); continue; }
      if (quanti === 3) { nuovi.push(a, ab, ca, ab, b, bc, ca, bc, c, ab, bc, ca); continue; }
      // si gira il triangolo finché i lati divisi stanno per primi: un caso solo da scrivere
      while (!(ab >= 0 && (quanti === 1 || bc >= 0))) { [a, b, c] = [b, c, a]; [ab, bc, ca] = [bc, ca, ab]; }
      if (quanti === 1) nuovi.push(a, ab, c, ab, b, c);
      else nuovi.push(ab, b, bc, a, ab, bc, a, bc, c);
    }
    T = nuovi;
    if (!divisi || T.length / 3 > massimo) break;
  }
  return { pos: new Float32Array(P), idx: new Uint32Array(T) };
}

// Un modello 3D arriva come triangoli sciolti: qui i punti uguali diventano uno solo (se no, tirando, la superficie si
// aprirebbe in tanti pezzetti)
export function salda(sciolti, passo = 1e-4) {
  const dove = new Map(), P = [], T = [], n = sciolti.length / 3, f = 1 / passo, gradini = 100003;
  const numeri = new Uint32Array(n);
  let x0 = Infinity, y0 = Infinity, z0 = Infinity;
  for (let i = 0; i < sciolti.length; i += 3) { x0 = Math.min(x0, sciolti[i]); y0 = Math.min(y0, sciolti[i + 1]); z0 = Math.min(z0, sciolti[i + 2]); }
  for (let i = 0; i < n; i++) {
    const x = sciolti[i * 3], y = sciolti[i * 3 + 1], z = sciolti[i * 3 + 2];
    const chiave = (Math.round((x - x0) * f) * gradini + Math.round((y - y0) * f)) * gradini + Math.round((z - z0) * f);
    let k = dove.get(chiave);
    if (k === undefined) { k = P.length / 3; dove.set(chiave, k); P.push(x, y, z); }
    numeri[i] = k;
  }
  for (let i = 0; i + 2 < n; i += 3) {
    const a = numeri[i], b = numeri[i + 1], c = numeri[i + 2];
    if (a !== b && b !== c && c !== a) T.push(a, b, c);
  }
  return { pos: new Float32Array(P), idx: new Uint32Array(T) };
}

const MEMORIA = 160 * 1048576;  // quanta ne può usare «annulla»

export class Scultura {
  constructor(pos, nor, idx) {
    this.pos = pos; this.nor = nor; this.idx = idx; this.n = pos.length / 3;
    // per ogni punto i triangoli che lo toccano: servono a lisciare e a rifare la luce solo dove si è lavorato
    const inizio = this.inizio = new Uint32Array(this.n + 1);
    for (let i = 0; i < idx.length; i++) inizio[idx[i] + 1]++;
    for (let i = 0; i < this.n; i++) inizio[i + 1] += inizio[i];
    const dove = inizio.slice(), facce = this.facce = new Uint32Array(idx.length);
    for (let i = 0; i < idx.length; i++) facce[dove[idx[i]]++] = (i / 3) | 0;
    let somma = 0, n = 0;
    for (let i = 0; i < idx.length; i += Math.max(3, Math.floor(idx.length / 9000) * 3)) { somma += this._lato(idx[i], idx[i + 1]) + this._lato(idx[i + 1], idx[i + 2]); n += 2; }
    this.lato = somma / Math.max(n, 1);
    this.presi = new Uint32Array(this.n); this.pesi = new Float32Array(this.n); this.quanti = 0;
    this.indietro = []; this.avanti = []; this.primo = null; this.simmetria = false; this.toccato = false;
  }

  _lato(a, b) { const p = this.pos; return Math.hypot(p[a * 3] - p[b * 3], p[a * 3 + 1] - p[b * 3 + 1], p[a * 3 + 2] - p[b * 3 + 2]); }

  // Dove il raggio (da o, verso v lungo 1) tocca la superficie: si guardano i punti di fronte al raggio e si cerca il primo
  // triangolo attraversato (con i soli punti, dove l'argilla è tirata, il raggio passerebbe in mezzo e toccherebbe il retro).
  // `margine`: quanto fuori dal bordo vale ancora, prendendo il punto più vicino: per tirare il bordo non serve centrarlo
  tocca(o, v, margine = 0) {
    const { pos, nor, idx, n } = this, U = this._u ||= new Float32Array(n), V = this._v ||= new Float32Array(n), T = this._t ||= new Float32Array(n);
    const a = Math.abs(v[0]) < 0.8 ? [1, 0, 0] : [0, 1, 0];  // due direzioni di traverso al raggio
    let ex = v[1] * a[2] - v[2] * a[1], ey = v[2] * a[0] - v[0] * a[2], ez = v[0] * a[1] - v[1] * a[0];
    const l = Math.hypot(ex, ey, ez); ex /= l; ey /= l; ez /= l;
    const fx = v[1] * ez - v[2] * ey, fy = v[2] * ex - v[0] * ez, fz = v[0] * ey - v[1] * ex, m2 = margine * margine;
    let fuori = m2 || -1, bordo = -1;
    for (let i = 0, k = 0; i < n; i++, k += 3) {
      const x = pos[k] - o[0], y = pos[k + 1] - o[1], z = pos[k + 2] - o[2];
      const p = U[i] = x * ex + y * ey + z * ez, q = V[i] = x * fx + y * fy + z * fz; T[i] = x * v[0] + y * v[1] + z * v[2];
      const d2 = p * p + q * q;
      if (d2 < fuori && T[i] > 0) { fuori = d2; bordo = i; }
    }
    let vicino = Infinity, scelto = -1, pa = 0, pb = 0, pc = 0;
    for (let k = 0; k < idx.length; k += 3) {
      const A = idx[k], B = idx[k + 1], C = idx[k + 2], ab = U[A] * V[B] - U[B] * V[A], bc = U[B] * V[C] - U[C] * V[B], ca = U[C] * V[A] - U[A] * V[C];
      if (!((ab >= 0 && bc >= 0 && ca >= 0) || (ab <= 0 && bc <= 0 && ca <= 0))) continue;
      const s = ab + bc + ca; if (!s) continue;
      const t = (bc * T[A] + ca * T[B] + ab * T[C]) / s;
      if (t > 0 && t < vicino) { vicino = t; scelto = k; pa = bc / s; pb = ca / s; pc = ab / s; }
    }
    if (scelto < 0) return bordo < 0 ? null : { p: [...pos.subarray(bordo * 3, bordo * 3 + 3)], n: [...nor.subarray(bordo * 3, bordo * 3 + 3)], bordo: true };
    const A = idx[scelto] * 3, B = idx[scelto + 1] * 3, C = idx[scelto + 2] * 3, N = [0, 1, 2].map((j) => nor[A + j] * pa + nor[B + j] * pb + nor[C + j] * pc), g = Math.hypot(...N) || 1;
    return { p: [o[0] + v[0] * vicino, o[1] + v[1] * vicino, o[2] + v[2] * vicino], n: N.map((x) => x / g), bordo: false };
  }
  // i punti entro r da c, con il loro peso (1 al centro, 0 al bordo, morbido); verso: solo quelli girati da quella parte
  _raccogli(c, r, verso) {
    const { pos, nor, n, presi, pesi } = this, r2 = r * r;
    let q = 0;
    for (let i = 0, k = 0; i < n; i++, k += 3) {
      const x = pos[k] - c[0], y = pos[k + 1] - c[1], z = pos[k + 2] - c[2], d2 = x * x + y * y + z * z;
      if (d2 >= r2) continue;
      if (verso && nor[k] * verso[0] + nor[k + 1] * verso[1] + nor[k + 2] * verso[2] < 0) continue;
      const f = 1 - d2 / r2;
      presi[q] = i; pesi[q++] = f * f;
    }
    this.quanti = q;
    return q;
  }

  segna() {  // com'era prima di questa mossa: serve ad «annulla»
    const copia = this.pos.slice();
    if (!this.primo) this.primo = copia;
    this.indietro.push(copia); this.avanti = [];
    const quante = Math.max(4, Math.min(60, Math.floor(MEMORIA / copia.byteLength)));
    while (this.indietro.length > quante) this.indietro.shift();
    this.toccato = true;
  }
  _torna(da, a) {
    const prima = da.pop();
    if (!prima) return false;
    a.push(this.pos.slice()); this.pos.set(prima); this.tutteLeNormali();
    return true;
  }
  annulla() { return this._torna(this.indietro, this.avanti); }
  rifai() { return this._torna(this.avanti, this.indietro); }
  daCapo() {  // com'era all'inizio; anche questo si può annullare
    if (!this.primo || !this.indietro.length) return false;
    const inizio = this.primo;
    this.segna(); this.pos.set(inizio); this.tutteLeNormali();
    return true;
  }

  // 🤏 Tira: la zona presa segue le dita. Si prende una volta, poi `trascina` la porta dove va la mano
  afferra(c, r) {
    const una = (centro, specchio) => {
      const q = this._raccogli(centro, r, null), ids = this.presi.slice(0, q), pesi = this.pesi.slice(0, q), da = new Float32Array(q * 3);
      for (let j = 0; j < q; j++) for (let a = 0; a < 3; a++) da[j * 3 + a] = this.pos[ids[j] * 3 + a];
      return { ids, pesi, da, specchio };
    };
    const zone = [una(c, 1)];
    if (this.simmetria && Math.abs(c[0]) > this.lato) zone.push(una([-c[0], c[1], c[2]], -1));
    return zone;
  }
  trascina(prese) {  // [{ zone, v: di quanto }]: anche due mani insieme
    const { pos } = this, tutte = prese.flatMap((p) => p.zone.map((z) => [z, p.v]));
    // zone che si toccano (le due mani, o le due metà specchiate): i punti in comune prendono la somma degli spostamenti
    for (const [z] of tutte) for (let j = 0; j < z.ids.length; j++) { const k = z.ids[j] * 3; pos[k] = z.da[j * 3]; pos[k + 1] = z.da[j * 3 + 1]; pos[k + 2] = z.da[j * 3 + 2]; }
    for (const [z, v] of tutte) for (let j = 0; j < z.ids.length; j++) {
      const k = z.ids[j] * 3, w = z.pesi[j];
      pos[k] += v[0] * z.specchio * w; pos[k + 1] += v[1] * w; pos[k + 2] += v[2] * w;
    }
    for (const [z] of tutte) this._normali(z.ids, z.ids.length);
  }
  riparti(prese) {  // una mano si aggiunge o lascia: per le altre si continua da com'è adesso
    for (const p of prese) for (const z of p.zone) for (let j = 0; j < z.ids.length; j++) for (let a = 0; a < 3; a++) z.da[j * 3 + a] = this.pos[z.ids[j] * 3 + a];
  }

  // gli altri attrezzi lavorano finché la pinza resta chiusa: quanto, lo dice il tempo passato (non la velocità del computer)
  passa(attrezzo, c, verso, r, secondi, forza = 1) {
    this._passa(attrezzo, c, verso, r, secondi, forza);
    if (this.simmetria && Math.abs(c[0]) > this.lato) this._passa(attrezzo, [-c[0], c[1], c[2]], [-verso[0], verso[1], verso[2]], r, secondi, forza);
  }
  _passa(attrezzo, c, verso, r, secondi, forza) {
    const { pos, nor, presi, pesi } = this, q = this._raccogli(c, r, attrezzo === 'liscia' ? null : verso);
    if (!q) return;
    if (attrezzo === 'gonfia' || attrezzo === 'scava') {
      // a metà tra la direzione del tocco e quella di ogni punto: bozzi e fossette morbidi. Il pennello grande spinge di più
      const s = (attrezzo === 'gonfia' ? 1 : -1) * r * 1.1 * secondi * forza;
      for (let j = 0; j < q; j++) {
        const k = presi[j] * 3, w = pesi[j] * s;
        pos[k] += (nor[k] + verso[0]) / 2 * w; pos[k + 1] += (nor[k + 1] + verso[1]) / 2 * w; pos[k + 2] += (nor[k + 2] + verso[2]) / 2 * w;
      }
    } else if (attrezzo === 'liscia') {
      const k = 1 - Math.exp(-secondi * 14 * forza);
      this._liscia(presi, q, (j) => pesi[j] * k);
      if (r > this.lato * 6) this._liscia(presi, q, (j) => pesi[j] * k);
    } else if (attrezzo === 'appiattisci') {
      let mx = 0, my = 0, mz = 0, nx = 0, ny = 0, nz = 0, tot = 0;
      for (let j = 0; j < q; j++) {
        const k = presi[j] * 3, w = pesi[j]; tot += w;
        mx += pos[k] * w; my += pos[k + 1] * w; mz += pos[k + 2] * w; nx += nor[k] * w; ny += nor[k + 1] * w; nz += nor[k + 2] * w;
      }
      const l = Math.hypot(nx, ny, nz) || 1, f = 1 - Math.exp(-secondi * 9 * forza);
      nx /= l; ny /= l; nz /= l; mx /= tot; my /= tot; mz /= tot;
      for (let j = 0; j < q; j++) {
        const k = presi[j] * 3, alto = (pos[k] - mx) * nx + (pos[k + 1] - my) * ny + (pos[k + 2] - mz) * nz, w = pesi[j] * f * alto;
        pos[k] -= nx * w; pos[k + 1] -= ny * w; pos[k + 2] -= nz * w;
      }
    }
    this._normali(presi, q);
  }
  _liscia(ids, q, peso) {  // ogni punto va verso la media dei suoi vicini
    const { pos, idx, inizio, facce } = this, nuovi = this._appoggio?.length >= q * 3 ? this._appoggio : (this._appoggio = new Float32Array(this.n * 3));
    for (let j = 0; j < q; j++) {
      const i = ids[j]; let x = 0, y = 0, z = 0, n = 0;
      for (let f = inizio[i]; f < inizio[i + 1]; f++) for (let a = 0; a < 3; a++) {
        const v = idx[facce[f] * 3 + a];
        if (v === i) continue;
        x += pos[v * 3]; y += pos[v * 3 + 1]; z += pos[v * 3 + 2]; n++;
      }
      const w = n ? peso(j) : 0, k = i * 3;
      nuovi[j * 3] = pos[k] + (n ? x / n - pos[k] : 0) * w; nuovi[j * 3 + 1] = pos[k + 1] + (n ? y / n - pos[k + 1] : 0) * w;
      nuovi[j * 3 + 2] = pos[k + 2] + (n ? z / n - pos[k + 2] : 0) * w;
    }
    for (let j = 0; j < q; j++) { const k = ids[j] * 3; pos[k] = nuovi[j * 3]; pos[k + 1] = nuovi[j * 3 + 1]; pos[k + 2] = nuovi[j * 3 + 2]; }
  }
  lisciaTutto(volte = 3) {  // avanti e indietro (Taubin): via le asperità senza che la forma si restringa
    const tutti = this._tutti ||= Uint32Array.from({ length: this.n }, (_, i) => i);
    for (let v = 0; v < volte; v++) { this._liscia(tutti, this.n, () => 0.5); this._liscia(tutti, this.n, () => -0.53); }
    this.tutteLeNormali();
  }

  _normali(ids, q) {
    const { pos, nor, idx, inizio, facce } = this;
    for (let j = 0; j < q; j++) {
      const i = ids[j]; let nx = 0, ny = 0, nz = 0;
      for (let f = inizio[i]; f < inizio[i + 1]; f++) {
        const t = facce[f] * 3, a = idx[t] * 3, b = idx[t + 1] * 3, c = idx[t + 2] * 3;
        const ux = pos[b] - pos[a], uy = pos[b + 1] - pos[a + 1], uz = pos[b + 2] - pos[a + 2];
        const vx = pos[c] - pos[a], vy = pos[c + 1] - pos[a + 1], vz = pos[c + 2] - pos[a + 2];
        nx += uy * vz - uz * vy; ny += uz * vx - ux * vz; nz += ux * vy - uy * vx;
      }
      const l = Math.hypot(nx, ny, nz) || 1, k = i * 3;
      nor[k] = nx / l; nor[k + 1] = ny / l; nor[k + 2] = nz / l;
    }
  }
  tutteLeNormali() { this._normali(this._tutti ||= Uint32Array.from({ length: this.n }, (_, i) => i), this.n); }
}

// Le forme da cui partire: la stessa sfera di punti fitti, spostati fino a diventare un'altra cosa (la ciambella no: ha il buco)
export const FORME = {
  sfera: (x, y, z) => [x, y, z],
  uovo: (x, y, z) => { const s = 1 - 0.18 * y; return [x * 0.78 * s, y * 1.05, z * 0.78 * s]; },
  cubo: (x, y, z) => { const m = Math.max(Math.abs(x), Math.abs(y), Math.abs(z)) || 1; return [x / m, y / m, z / m]; },
  cilindro: (x, y, z) => { const r = Math.hypot(x, z), m = Math.max(r, Math.abs(y)) || 1; return [x / m * 0.7, y / m, z / m * 0.7]; },
  cono: (x, y, z) => { const r = Math.hypot(x, z), m = Math.max(r, Math.abs(y)) || 1, h = y / m, s = 0.04 + 0.96 * (1 - h) / 2; return [x / m * 0.85 * s, h, z / m * 0.85 * s]; },
};

// I conti sulle forme 3D fatti in fretta, per aprire gli ologrammi senza far aspettare: unire i vertici nello stesso posto,
// trovare gli spigoli vivi, leggere la versione leggera di un modello preparata dal PC (modello_leggero.py).
// Danno gli stessi risultati di quelli di three.js, che però per ogni punto costruisce una scritta: su un modello da
// duecentomila triangoli erano secondi con la pagina ferma, qui sono centesimi.

// per ogni vertice (tre numeri) quale «posto» occupa: due vertici nello stesso posto hanno lo stesso numero
function posti(pos, arrotonda) {
  const n = pos.length / 3;
  let grande = 16;
  while (grande < n * 2) grande *= 2;
  const tavola = new Int32Array(grande).fill(-1), maschera = grande - 1;
  const X = new Int32Array(n), Y = new Int32Array(n), Z = new Int32Array(n), numero = new Int32Array(n);
  let quanti = 0;
  for (let i = 0; i < n; i++) {
    const x = arrotonda(pos[i * 3] * 1e4), y = arrotonda(pos[i * 3 + 1] * 1e4), z = arrotonda(pos[i * 3 + 2] * 1e4);
    let h = Math.imul(x, 73856093) ^ Math.imul(y, 19349663) ^ Math.imul(z, 83492791);
    h = (h ^ (h >>> 15)) & maschera;
    for (;;) {
      const k = tavola[h];
      if (k < 0) { tavola[h] = quanti; X[quanti] = x; Y[quanti] = y; Z[quanti] = z; numero[i] = quanti++; break; }
      if (X[k] === x && Y[k] === y && Z[k] === z) { numero[i] = k; break; }
      h = (h + 1) & maschera;
    }
  }
  return { numero, quanti };
}

// come mergeVertices(): i vertici più vicini di un decimillesimo sono lo stesso
export const saldaVertici = (pos) => posti(pos, (v) => Math.trunc(v + 0.5) | 0);

// come EdgesGeometry(geometria, gradi): i lati dove due facce fanno un angolo, e quelli con una faccia sola
export function spigoliVivi(pos, gradi = 20) {
  const { numero, quanti } = posti(pos, (v) => Math.round(v) | 0), tri = pos.length / 9 | 0, limite = Math.cos(gradi * Math.PI / 180);
  const normali = new Float32Array(tri * 3);
  let grande = 16;
  while (grande < tri * 6) grande *= 2;
  // i lati visti: da quale vertice a quale, e di che triangolo (-1: già trovato il suo gemello)
  const tavola = new Int32Array(grande).fill(-1), maschera = grande - 1;
  const da = new Int32Array(tri * 3), a = new Int32Array(tri * 3), diChi = new Int32Array(tri * 3), lato = new Int8Array(tri * 3);
  let lati = 0, usciti = 0, fuori = new Float32Array(6 * 4096);
  const cerca = (p, q) => {  // dove sta (o dove andrebbe) il lato p → q
    let h = Math.imul(p, 73856093) ^ Math.imul(q, 19349663);
    h = (h ^ (h >>> 15)) & maschera;
    while (tavola[h] >= 0 && (da[tavola[h]] !== p || a[tavola[h]] !== q)) h = (h + 1) & maschera;
    return h;
  };
  const metti = (t, k) => {
    if (usciti + 6 > fuori.length) { const g = new Float32Array(fuori.length * 2); g.set(fuori); fuori = g; }
    const i = t * 9 + k * 3, j = t * 9 + ((k + 1) % 3) * 3;
    for (let s = 0; s < 3; s++) { fuori[usciti + s] = pos[i + s]; fuori[usciti + 3 + s] = pos[j + s]; }
    usciti += 6;
  };
  for (let t = 0; t < tri; t++) {
    const o = t * 9, v0 = numero[t * 3], v1 = numero[t * 3 + 1], v2 = numero[t * 3 + 2];
    const ux = pos[o + 6] - pos[o + 3], uy = pos[o + 7] - pos[o + 4], uz = pos[o + 8] - pos[o + 5];
    const wx = pos[o] - pos[o + 3], wy = pos[o + 1] - pos[o + 4], wz = pos[o + 2] - pos[o + 5];
    let nx = uy * wz - uz * wy, ny = uz * wx - ux * wz, nz = ux * wy - uy * wx;
    const l = Math.sqrt(nx * nx + ny * ny + nz * nz);
    if (l > 0) { nx /= l; ny /= l; nz /= l; }
    normali[t * 3] = nx; normali[t * 3 + 1] = ny; normali[t * 3 + 2] = nz;
    if (v0 === v1 || v1 === v2 || v2 === v0) continue;
    for (let k = 0; k < 3; k++) {
      const p = k === 0 ? v0 : k === 1 ? v1 : v2, q = k === 0 ? v1 : k === 1 ? v2 : v0;
      const g = tavola[cerca(q, p)];
      if (g >= 0 && diChi[g] >= 0) {
        const m = diChi[g] * 3;
        if (nx * normali[m] + ny * normali[m + 1] + nz * normali[m + 2] <= limite) metti(t, k);
        diChi[g] = -1;
      } else {
        const h = cerca(p, q);
        if (tavola[h] < 0) { tavola[h] = lati; da[lati] = p; a[lati] = q; diChi[lati] = t; lato[lati] = k; lati++; }
      }
    }
  }
  for (let g = 0; g < lati; g++) if (diChi[g] >= 0) metti(diChi[g], lato[g]);
  return { segmenti: fuori.slice(0, usciti), quanti };
}

// La versione leggera di un modello: { facce (quante erano nel file vero), min, max (la scatola vera), pezzi: [{ nome, lati, pos }] }
export function leggiLeggero(dati) {
  const v = new DataView(dati);
  if (dati.byteLength < 8 || v.getUint32(0, false) !== 0x4d4c4547) throw new Error('non è un modello leggero');
  const n = v.getUint32(4, true), testa = JSON.parse(new TextDecoder().decode(new Uint8Array(dati, 8, n)));
  const q = new Uint16Array(dati, 8 + n), passo = testa.max.map((x, i) => (x - testa.min[i]) / 65535);
  let o = 0;
  for (const p of testa.pezzi) {
    const pos = p.pos = new Float32Array(p.n * 9);
    for (let i = 0; i < pos.length; i += 3, o += 3) {
      pos[i] = testa.min[0] + q[o] * passo[0]; pos[i + 1] = testa.min[1] + q[o + 1] * passo[1]; pos[i + 2] = testa.min[2] + q[o + 2] * passo[2];
    }
  }
  return testa;
}

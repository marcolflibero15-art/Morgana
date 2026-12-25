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

// Le normali per una superficie che si vede liscia: in ogni punto la media delle facce attorno, ma solo di quelle che
// piegano poco (`gradi`): le curve diventano morbide, gli spigoli veri restano vivi. Senza, ogni triangolo rifletteva la
// luce per conto suo e la figura sembrava tagliata con l'accetta. Prima ogni faccia guarda un paio di volte le sue
// vicine e si mette d'accordo con quelle quasi parallele: i gradini minuscoli dei modelli nati da un volume spariscono
export function normaliMorbide(pos, gradi = 42, giri = 2) {
  const { numero, quanti } = saldaVertici(pos), angoli = pos.length / 3, tri = angoli / 3 | 0, limite = Math.cos(gradi * Math.PI / 180);
  let facce = new Float32Array(tri * 3);
  const peso = new Float32Array(tri), fuori = new Float32Array(pos.length);
  const inizio = new Int32Array(quanti + 1);
  for (let i = 0; i < angoli; i++) inizio[numero[i] + 1]++;
  for (let i = 0; i < quanti; i++) inizio[i + 1] += inizio[i];
  const posto = inizio.slice(0, quanti), attorno = new Int32Array(angoli);  // quali facce toccano ogni punto
  for (let t = 0; t < tri; t++) {
    const o = t * 9;
    const ux = pos[o + 3] - pos[o], uy = pos[o + 4] - pos[o + 1], uz = pos[o + 5] - pos[o + 2];
    const wx = pos[o + 6] - pos[o], wy = pos[o + 7] - pos[o + 1], wz = pos[o + 8] - pos[o + 2];
    const x = uy * wz - uz * wy, y = uz * wx - ux * wz, z = ux * wy - uy * wx, l = Math.sqrt(x * x + y * y + z * z);
    peso[t] = l;  // le facce più grandi contano di più
    if (l > 0) { facce[t * 3] = x / l; facce[t * 3 + 1] = y / l; facce[t * 3 + 2] = z / l; }
    for (let k = 0; k < 3; k++) attorno[posto[numero[t * 3 + k]]++] = t;
  }
  for (let giro = 0; giro < giri; giro++) {
    const nuove = new Float32Array(tri * 3);
    for (let t = 0; t < tri; t++) {
      const f = t * 3, nx = facce[f], ny = facce[f + 1], nz = facce[f + 2];
      let x = nx * peso[t], y = ny * peso[t], z = nz * peso[t];
      for (let k = 0; k < 3; k++) {
        const v = numero[f + k];
        for (let j = inizio[v]; j < inizio[v + 1]; j++) {
          const q = attorno[j], g = q * 3, d = facce[g] * nx + facce[g + 1] * ny + facce[g + 2] * nz;
          if (d < limite) continue;
          const p = peso[q] * (d - limite);
          x += facce[g] * p; y += facce[g + 1] * p; z += facce[g + 2] * p;
        }
      }
      const l = Math.sqrt(x * x + y * y + z * z) || 1;
      nuove[f] = x / l; nuove[f + 1] = y / l; nuove[f + 2] = z / l;
    }
    facce = nuove;
  }
  for (let i = 0; i < angoli; i++) {
    const f = (i / 3 | 0) * 3, nx = facce[f], ny = facce[f + 1], nz = facce[f + 2], v = numero[i];
    let x = 0, y = 0, z = 0;
    for (let k = inizio[v]; k < inizio[v + 1]; k++) {
      const t = attorno[k], g = t * 3;
      if (facce[g] * nx + facce[g + 1] * ny + facce[g + 2] * nz < limite) continue;
      x += facce[g] * peso[t]; y += facce[g + 1] * peso[t]; z += facce[g + 2] * peso[t];
    }
    const l = Math.sqrt(x * x + y * y + z * z);
    if (l > 0) { fuori[i * 3] = x / l; fuori[i * 3 + 1] = y / l; fuori[i * 3 + 2] = z / l; } else { fuori[i * 3] = nx; fuori[i * 3 + 1] = ny; fuori[i * 3 + 2] = nz; }
  }
  return fuori;
}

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
  let o = 0, c = 0;
  const totale = testa.pezzi.reduce((s, p) => s + p.n, 0);
  const tinte = testa.tinte ? new Uint8Array(dati, 8 + n + totale * 18, totale * 9) : null;  // i colori veri, un punto alla volta
  for (const p of testa.pezzi) {
    if (tinte) { p.tinta = tinte.slice(c, c + p.n * 9); c += p.n * 9; }
    const pos = p.pos = new Float32Array(p.n * 9);
    for (let i = 0; i < pos.length; i += 3, o += 3) {
      pos[i] = testa.min[0] + q[o] * passo[0]; pos[i + 1] = testa.min[1] + q[o + 1] * passo[1]; pos[i + 2] = testa.min[2] + q[o + 2] * passo[2];
    }
  }
  return testa;
}

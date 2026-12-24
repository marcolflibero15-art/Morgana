// Come si smonta davvero un modello, capito dalla sua forma: quali pezzi si toccano, da che parte esce ognuno senza passare
// attraverso gli altri, che cosa va tolto prima, dove metterli nella vista esplosa. (Un modello d'un pezzo solo prima si divide: parti.js.)
// Solo numeri, niente grafica: le misure sono quelle della scena (il modello è alto circa `alto`), l'alto è +y.

export const VERSI = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]];
const NOMI_VERSI = ['verso destra', 'verso sinistra', 'verso l\'alto', 'verso il basso', 'in avanti', 'all\'indietro'];
export const versoAParole = (k) => NOMI_VERSI[k] || '';

// un pezzo: quanto è grande la sua pelle, quanto spazio occupa, dove sta (posizioni dei triangoli, nove numeri per triangolo)
export function misuraPezzo(p) {
  let area = 0, volume = 0;
  const min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i + 8 < p.length; i += 9) {
    const ax = p[i], ay = p[i + 1], az = p[i + 2], bx = p[i + 3], by = p[i + 4], bz = p[i + 5], cx = p[i + 6], cy = p[i + 7], cz = p[i + 8];
    const ux = bx - ax, uy = by - ay, uz = bz - az, vx = cx - ax, vy = cy - ay, vz = cz - az;
    area += Math.hypot(uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx) / 2;
    volume += (ax * (by * cz - bz * cy) + ay * (bz * cx - bx * cz) + az * (bx * cy - by * cx)) / 6;
    for (let k = 0; k < 9; k += 3) for (let a = 0; a < 3; a++) { const v = p[i + k + a]; if (v < min[a]) min[a] = v; if (v > max[a]) max[a] = v; }
  }
  return { area, volume: Math.abs(volume), min, max };
}

// l'ombra di un pezzo lungo un asse: per ogni casella coperta, da dove a dove arriva il pezzo in profondità (da, a), dove
// finisce la sua prima parte (cima) e dove comincia l'ultima (fondo): un barattolo chiuso ha il fondo, il vuoto e il coperchio
function ombra(p, m, asse, passo) {
  const u = (asse + 1) % 3, v = (asse + 2) % 3;
  const u0 = Math.floor(m.min[u] / passo), v0 = Math.floor(m.min[v] / passo), nu = Math.floor(m.max[u] / passo) - u0 + 1, nv = Math.floor(m.max[v] / passo) - v0 + 1;
  const da = new Float32Array(nu * nv).fill(Infinity), a = new Float32Array(nu * nv).fill(-Infinity), cima = da.slice(), fondo = a.slice(), uguale = passo * 0.01;
  for (let i = 0; i + 8 < p.length; i += 9) {
    const au = p[i + u] / passo - u0, av = p[i + v] / passo - v0, bu = p[i + 3 + u] / passo - u0, bv = p[i + 3 + v] / passo - v0, cu = p[i + 6 + u] / passo - u0, cv = p[i + 6 + v] / passo - v0;
    const det = (bu - au) * (cv - av) - (cu - au) * (bv - av);
    if (Math.abs(det) < 1e-9) continue;
    const x0 = Math.max(0, Math.ceil(Math.min(au, bu, cu) - 0.5)), x1 = Math.min(nu - 1, Math.floor(Math.max(au, bu, cu) - 0.5));
    const y0 = Math.max(0, Math.ceil(Math.min(av, bv, cv) - 0.5)), y1 = Math.min(nv - 1, Math.floor(Math.max(av, bv, cv) - 0.5));
    for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
      const px = x + 0.5 - au, py = y + 0.5 - av, s = (px * (cv - av) - (cu - au) * py) / det, t = ((bu - au) * py - px * (bv - av)) / det;
      if (s < -1e-6 || t < -1e-6 || s + t > 1.000002) continue;
      const w = p[i + asse] + (p[i + 3 + asse] - p[i + asse]) * s + (p[i + 6 + asse] - p[i + asse]) * t, k = y * nu + x;
      if (w < da[k] - uguale) { cima[k] = da[k]; da[k] = w; } else if (w > da[k] + uguale && w < cima[k]) cima[k] = w;
      if (w > a[k] + uguale) { fondo[k] = a[k]; a[k] = w; } else if (w < a[k] - uguale && w > fondo[k]) fondo[k] = w;
    }
  }
  let caselle = 0;
  for (let k = 0; k < da.length; k++) if (da[k] <= a[k]) { caselle++; if (cima[k] === Infinity) cima[k] = a[k]; if (fondo[k] === -Infinity) fondo[k] = da[k]; }
  return { u0, v0, nu, nv, da, a, cima, fondo, caselle };
}
// quante caselle di A hanno B davanti, B dietro, e quante lo toccano. Una vite disegnata dentro il pieno di un altro pezzo non
// è bloccata: conta solo quello che sta oltre di lei, non il foro che manca nel disegno
function confronta(A, B, gioco, vicino) {
  let avanti = 0, dietro = 0, tocca = 0, sotto = 0, sopra = 0;  // sotto: B è l'appoggio su cui sta A; sopra: B gli sta addosso dall'altra parte
  const x0 = Math.max(A.u0, B.u0), x1 = Math.min(A.u0 + A.nu, B.u0 + B.nu), y0 = Math.max(A.v0, B.v0), y1 = Math.min(A.v0 + A.nv, B.v0 + B.nv);
  for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) {
    const i = (y - A.v0) * A.nu + x - A.u0, j = (y - B.v0) * B.nu + x - B.u0;
    if (A.da[i] > A.a[i] || B.da[j] > B.a[j]) continue;
    if (B.a[j] > A.cima[i] + gioco) avanti++;
    if (B.da[j] < A.fondo[i] - gioco) dietro++;
    if (B.da[j] < A.a[i] + vicino && B.a[j] > A.da[i] - vicino) tocca++;
    if (Math.min(Math.abs(B.a[j] - A.da[i]), Math.abs(B.cima[j] - A.da[i])) < vicino) sotto++;
    if (Math.min(Math.abs(B.da[j] - A.a[i]), Math.abs(B.fondo[j] - A.a[i])) < vicino) sopra++;
  }
  return { avanti, dietro, tocca, sotto, sopra };
}
const simili = (a, b, quanto) => Math.abs(a - b) <= quanto * Math.max(Math.abs(a), Math.abs(b), 1e-9);

// pezzi: le posizioni di ognuno. Torna { pezzi: [{ verso (0-5, -1 = quello che resta fermo), fuori: [x, y, z], passo, tocca: [indici],
// prima: [cosa va tolto prima], uguali: [indici], area, volume }], passi: [[indici], …], base }. Chi sa già com'è fatto l'oggetto può
// dirlo: esce, il verso di ogni pezzo (0-5, -1 = non si sa), e dopo, gli indici di quelli da togliere prima di lui
export function studiaSmontaggio(posizioni, { alto = 1.6, aria = 0.09, esce = [], dopo = [] } = {}) {
  const n = posizioni.length, m = posizioni.map(misuraPezzo), passo = alto / 100, gioco = alto * 0.014, vicino = alto * 0.016;
  const centri = m.map((x) => [0, 1, 2].map((a) => (x.min[a] + x.max[a]) / 2));
  const esito = m.map((x) => ({ verso: -1, fuori: [0, 0, 0], passo: -1, tocca: [], prima: [], uguali: [], area: x.area, volume: x.volume }));
  if (n < 2) return { pezzi: esito, passi: [], base: 0 };
  const ombre = posizioni.map((p, i) => [0, 1, 2].map((a) => ombra(p, m[i], a, passo)));
  // chiuso[i][j][verso]: quanta parte di i ha j davanti, andando in quel verso; contatto[i][j]: quanto si toccano
  const chiuso = m.map(() => m.map(() => new Float32Array(6))), contatto = m.map(() => new Float32Array(n)), appoggio = m.map(() => m.map(() => new Float32Array(6)));
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
    if (i === j) continue;
    for (let a = 0; a < 3; a++) {
      const A = ombre[i][a], c = confronta(A, ombre[j][a], gioco, vicino), tutte = Math.max(A.caselle, 1), meno = Math.max(Math.min(A.caselle, ombre[j][a].caselle), 1);
      // conta anche la testa di una vite piccola su un coperchio grande: copre poco, ma lo tiene fermo
      const quota = (v) => Math.max(v / tutte, v > 3 ? v / meno - 0.2 : 0);
      chiuso[i][j][a * 2] = quota(c.avanti); chiuso[i][j][a * 2 + 1] = quota(c.dietro);
      appoggio[i][j][a * 2] = c.sotto; appoggio[i][j][a * 2 + 1] = c.sopra;  // andando in quel verso se ne allontana
      if (c.tocca >= Math.max(2, Math.min(A.caselle, ombre[j][a].caselle) * 0.012)) contatto[i][j] = Math.max(contatto[i][j], c.tocca);
    }
  }
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) if (i !== j && contatto[i][j] && contatto[j][i]) esito[i].tocca.push(j);
  esito.forEach((e, i) => e.tocca.sort((a, b) => contatto[i][b] - contatto[i][a]));
  // i pezzi uguali tra loro (quattro viti, due ruote): stessa pelle, stesso volume, stesse misure
  const lati = m.map((x) => [0, 1, 2].map((a) => x.max[a] - x.min[a]).sort((a, b) => a - b)), gruppo = m.map((_, i) => i);
  for (let i = 0; i < n; i++) for (let j = 0; j < i; j++) {
    if (gruppo[j] === j && simili(m[i].area, m[j].area, 0.03) && simili(m[i].volume, m[j].volume, 0.05) && lati[i].every((v, k) => simili(v, lati[j][k], 0.05))) { gruppo[i] = j; break; }
  }
  for (let i = 0; i < n; i++) esito[i].uguali = gruppo.map((g, j) => (g === gruppo[i] && j !== i ? j : -1)).filter((j) => j >= 0);

  // si toglie un pezzo alla volta, sempre quello più fuori che ha la strada libera; quello più grande e più attaccato resta
  const areaMax = Math.max(...m.map((x) => x.area));
  let base = 0;
  for (let i = 1; i < n; i++) if (m[i].area * (1 + esito[i].tocca.length * 0.2) > m[base].area * (1 + esito[base].tocca.length * 0.2)) base = i;
  const restano = new Set(m.keys()), LIBERO = 0.05, passi = [], ordine = [];
  const attaccati = (senza) => {  // quanti pezzi restano attaccati alla base, uno all'altro
    const visti = new Set([base]), coda = [base];
    while (coda.length) for (const j of esito[coda.pop()].tocca) if (j !== senza && restano.has(j) && !visti.has(j)) { visti.add(j); coda.push(j); }
    return visti;
  };
  let ultimo = null;
  while (restano.size > 1) {
    let tot = 0; const centro = [0, 0, 0];
    for (const i of restano) { tot += m[i].area; for (let a = 0; a < 3; a++) centro[a] += centri[i][a] * m[i].area; }
    let scelto = null;
    const insieme = attaccati(-1);
    for (const i of restano) {
      if (i === base) continue;
      const regge = insieme.has(i) && attaccati(i).size < insieme.size - 1;  // chi ne tiene su altri aspetta: prima quelli
      const fuori = centri[i].map((v, a) => v - centro[a] / tot), l = Math.hypot(...fuori), stacca = [0, 0, 0, 0, 0, 0];
      for (const j of restano) if (j !== i) for (let k = 0; k < 6; k++) stacca[k] += appoggio[i][j][k];
      const appoggi = Math.max(...stacca, 4), aspetta = (dopo[i] || []).some((j) => j !== i && restano.has(j));
      for (let k = 0; k < 6; k++) {
        const d = VERSI[k], a = k >> 1;
        let ferma = 0, strada = 0;
        for (const j of restano) {
          if (j === i) continue;
          ferma = Math.max(ferma, chiuso[i][j][k]);
          if (contatto[i][j]) strada = Math.max(strada, k % 2 ? m[i].max[a] - m[j].min[a] : m[j].max[a] - m[i].min[a]);  // quanto deve scorrere per uscire
        }
        const voto = (ferma < LIBERO ? 10 : -ferma * 6) + (d[0] * fuori[0] + d[1] * fuori[1] + d[2] * fuori[2]) / (l + alto * 0.08) - strada / alto * 0.45
          + 0.6 * (stacca[k] - stacca[k ^ 1]) / appoggi + (esce[i] === k ? 1.8 : 0) - (aspetta ? 7 : 0) - (regge ? 2.5 : 0) + (k === 2 ? 0.14 : k === 3 ? -0.12 : k === 4 ? 0.05 : 0) + 0.5 * (1 - m[i].area / areaMax) + (ultimo && gruppo[i] === gruppo[ultimo.i] ? (k === ultimo.k ? 2 : 0.6) : 0);
        if (!scelto || voto > scelto.voto) scelto = { i, k, voto, ferma };
      }
    }
    const { i, k } = scelto, e = esito[i];
    e.verso = k; e.forzato = scelto.ferma >= LIBERO;
    e.prima = ordine.filter((j) => chiuso[i][j][k] >= LIBERO || (dopo[i] || []).includes(j));  // chi gli sbarrava la strada
    if (ultimo && gruppo[ultimo.i] === gruppo[i] && !e.prima.includes(ultimo.i) && passi.length) passi[passi.length - 1].push(i); else passi.push([i]);
    e.passo = passi.length - 1;
    ordine.push(i); restano.delete(i); ultimo = { i, k };
  }
  base = [...restano][0];

  // la vista esplosa: a ritroso, ogni pezzo va nel suo verso oltre quelli già messi che ha davanti (e segue quello a cui è attaccato)
  const messi = [base], spazio = alto * aria;
  for (const i of ordine.slice().reverse()) {
    const k = esito[i].verso, a = k >> 1, segno = k % 2 ? -1 : 1, su = esito[i].tocca.filter((j) => messi.includes(j) && j !== base)[0];
    // una vite segue il coperchio che tiene; un pezzo grande come quello a cui è attaccato va dritto dalla sua parte
    const s = su !== undefined && (esito[su].verso >> 1 === a || m[i].area < m[su].area * 0.3) ? esito[su].fuori.slice() : [0, 0, 0];
    let t = spazio;
    for (const j of messi) {
      const f = esito[j].fuori;
      let sotto = true;
      for (let b = 0; b < 3; b++) if (b !== a && (m[i].max[b] + s[b] <= m[j].min[b] + f[b] + gioco || m[i].min[b] + s[b] >= m[j].max[b] + f[b] - gioco)) sotto = false;
      if (sotto) t = Math.max(t, spazio + (segno > 0 ? m[j].max[a] + f[a] - m[i].min[a] - s[a] : m[i].max[a] + s[a] - m[j].min[a] - f[a]));
    }
    s[a] += segno * t; esito[i].fuori = s; messi.push(i);
  }
  const lungo = Math.max(...esito.map((e) => Math.hypot(...e.fuori)));
  if (lungo > alto * 1.1) for (const e of esito) e.fuori = e.fuori.map((v) => v * alto * 1.1 / lungo);  // troppo larga: tutto più stretto
  return { pezzi: esito, passi, base };
}

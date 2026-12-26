// I file .3mf: quelli che escono dai programmi CAD e dai programmi delle stampanti 3D (Onshape, Fusion, FreeCAD, Bambu Studio,
// PrusaSlicer…). Dentro ci sono i pezzi con il loro nome, il colore, il posto e le misure vere. Qui si leggono senza altri
// programmi: un .3mf è uno zip con dentro un testo, e lo zip lo apre il browser stesso
const TESTO = new TextDecoder(), MASSIMO = 700e6;

async function apriZip(dati) {  // { nome → leggi() }
  const b = new Uint8Array(dati), v = new DataView(b.buffer, b.byteOffset, b.byteLength); let f = b.length - 22;
  while (f >= 0 && v.getUint32(f, true) !== 0x06054b50) f--;
  if (f < 0) throw new Error('non è un file 3MF');
  const file = new Map(); let p = v.getUint32(f + 16, true);
  for (let i = v.getUint16(f + 10, true); i > 0 && p + 46 <= b.length && v.getUint32(p, true) === 0x02014b50; i--) {
    const come = v.getUint16(p + 10, true), stretto = v.getUint32(p + 20, true), largo = v.getUint32(p + 24, true), n = v.getUint16(p + 28, true), inizio = v.getUint32(p + 42, true);
    const nome = TESTO.decode(b.subarray(p + 46, p + 46 + n)).replace(/^\/+/, '');
    p += 46 + n + v.getUint16(p + 30, true) + v.getUint16(p + 32, true);
    file.set(nome.toLowerCase(), async () => {
      if (largo > MASSIMO) throw new Error('il file è troppo grande');
      const da = inizio + 30 + v.getUint16(inizio + 26, true) + v.getUint16(inizio + 28, true), pezzo = b.subarray(da, da + stretto);
      if (!come) return TESTO.decode(pezzo);
      if (come !== 8) throw new Error('compressione sconosciuta');
      return new Response(new Blob([pezzo]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).text();
    });
  }
  return file;
}

const attributi = (t) => { const o = {}; for (const m of t.matchAll(/([\w:]+)\s*=\s*"([^"]*)"/g)) o[m[1].replace(/^\w+:/, '')] = m[2]; return o; };
const pulito = (s) => String(s || '').replace(/&#x([0-9a-f]+);/gi, (_, n) => String.fromCodePoint(parseInt(n, 16))).replace(/&#(\d+);/g, (_, n) => String.fromCodePoint(+n))
  .replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&amp;/g, '&').trim();
const UNITA = { micron: 0.001, millimeter: 1, centimeter: 10, meter: 1000, inch: 25.4, foot: 304.8 };
const FERMO = [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0];
const matrice = (t) => { const m = String(t || '').trim().split(/\s+/).map(Number); return m.length === 12 && m.every(Number.isFinite) ? m : FERMO; };
function insieme(a, b) {  // prima a, poi b (righe per colonne, come nel formato)
  const r = [];
  for (let i = 0; i < 4; i++) for (let j = 0; j < 3; j++) r.push(a[i * 3] * b[j] + a[i * 3 + 1] * b[3 + j] + a[i * 3 + 2] * b[6 + j] + (i === 3 ? b[9 + j] : 0));
  return r;
}

function leggiModelloXml(t) {  // gli oggetti di un file .model (sono grandi: si scorrono, senza costruire l'albero)
  const testa = t.slice(0, 4000), unita = UNITA[testa.match(/<model\b[^>]*\bunit\s*=\s*"(\w+)"/)?.[1]] || 1, colori = new Map(), oggetti = new Map(), piazzati = [];
  const tinta = (c) => (/^#[0-9a-f]{6}/i.test(c || '') ? c.slice(0, 7).toLowerCase() : '');
  for (const m of t.matchAll(/<(?:\w+:)?(basematerials|colorgroup)\b([^>]*)>([\s\S]*?)<\/(?:\w+:)?\1>/g))
    colori.set(attributi(m[2]).id, [...m[3].matchAll(/<(?:\w+:)?(?:base|color)\b([^>]*)>/g)].map((x) => { const a = attributi(x[1]); return tinta(a.displaycolor || a.color); }));
  const re = /<(?:\w+:)?object\b([^>]*)>/g; let m;
  while ((m = re.exec(t))) {
    if (m[1].endsWith('/')) continue;
    const a = attributi(m[1]), fine = t.indexOf('object>', re.lastIndex), corpo = t.slice(re.lastIndex, fine < 0 ? undefined : fine); re.lastIndex = fine < 0 ? t.length : fine;
    const o = { nome: pulito(a.name) || pulito(a.partnumber), tipo: a.type || 'model', colore: colori.get(a.pid)?.[Number(a.pindex) || 0] || '', punti: null, dentro: [] };
    if (/<(?:\w+:)?mesh\b/.test(corpo)) {
      const v = [];
      for (const x of corpo.matchAll(/<(?:\w+:)?vertex\s([^>]*)>/g)) { const q = attributi(x[1]); v.push(+q.x, +q.y, +q.z); }
      const f = [], conta = new Map();
      for (const x of corpo.matchAll(/<(?:\w+:)?triangle\s([^>]*)>/g)) {
        const q = attributi(x[1]), i = +q.v1 * 3, j = +q.v2 * 3, k = +q.v3 * 3; if (!(i >= 0 && j >= 0 && k >= 0 && i < v.length && j < v.length && k < v.length)) continue;
        f.push(v[i], v[i + 1], v[i + 2], v[j], v[j + 1], v[j + 2], v[k], v[k + 1], v[k + 2]);
        if (q.pid || q.p1) { const c = colori.get(q.pid || a.pid)?.[Number(q.p1) || 0]; if (c) conta.set(c, (conta.get(c) || 0) + 1); }
      }
      o.punti = Float32Array.from(f); if (conta.size) o.colore = [...conta].sort((x, y) => y[1] - x[1])[0][0];
    }
    for (const x of corpo.matchAll(/<(?:\w+:)?component\s([^>]*)>/g)) { const q = attributi(x[1]); o.dentro.push({ id: q.objectid, file: (q.path || '').replace(/^\/+/, '').toLowerCase(), m: matrice(q.transform) }); }
    oggetti.set(a.id, o);
  }
  for (const x of t.matchAll(/<(?:\w+:)?item\s([^>]*)>/g)) { const q = attributi(x[1]); if (q.printable !== '0') piazzati.push({ id: q.objectid, file: (q.path || '').replace(/^\/+/, '').toLowerCase(), m: matrice(q.transform) }); }
  return { unita, oggetti, piazzati };
}

// [{ nome, colore, punti }] in millimetri, con l'alto lungo z (come nei CAD)
export async function leggi3mf(dati) {
  const zip = await apriZip(dati), modelli = new Map();
  const apri = async (n) => { if (!modelli.has(n)) { const f = zip.get(n); if (!f) throw new Error('manca una parte del file'); modelli.set(n, leggiModelloXml(await f())); } return modelli.get(n); };
  const primo = zip.has('3d/3dmodel.model') ? '3d/3dmodel.model' : [...zip.keys()].find((n) => n.endsWith('.model'));
  if (!primo) throw new Error('nel file 3MF non ci sono forme');
  const nomi = new Map();  // i programmi delle stampanti scrivono i nomi dei pezzi qui
  if (zip.has('metadata/model_settings.config')) {
    const t = await zip.get('metadata/model_settings.config')();
    for (const x of t.matchAll(/<(object|part)\s([^>]*)>\s*(?:<metadata\s[^>]*>\s*)*?<metadata\s+key="name"\s+value="([^"]*)"/g)) nomi.set(`${x[1]}:${attributi(x[2]).id}`, pulito(x[3]));
  }
  const pezzi = [], principale = await apri(primo);
  const scendi = async (n, id, m, nome, colore, livello) => {
    const f = await apri(n), o = f.oggetti.get(id); if (!o || livello > 12 || o.tipo === 'support' || o.tipo === 'other') return;
    const suo = nomi.get(livello ? `part:${id}` : `object:${id}`) || o.nome || nome, tinta = o.colore || colore;
    if (o.punti?.length) {
      const p = new Float32Array(o.punti.length), k = f.unita, verso = m[0] * (m[4] * m[8] - m[5] * m[7]) - m[1] * (m[3] * m[8] - m[5] * m[6]) + m[2] * (m[3] * m[7] - m[4] * m[6]) < 0;
      for (let i = 0; i < p.length; i += 3) {
        const j = verso ? i - (i % 9) + [0, 6, 3][(i % 9) / 3] : i, x = o.punti[j], y = o.punti[j + 1], z = o.punti[j + 2];
        p[i] = (x * m[0] + y * m[3] + z * m[6] + m[9]) * k; p[i + 1] = (x * m[1] + y * m[4] + z * m[7] + m[10]) * k; p[i + 2] = (x * m[2] + y * m[5] + z * m[8] + m[11]) * k;
      }
      pezzi.push({ nome: suo.replace(/\.(?:stl|step|stp|obj|3mf)$/i, '').replace(/[_]+/g, ' ').trim().slice(0, 40), colore: tinta, punti: p });
    }
    for (const c of o.dentro) await scendi(c.file || n, c.id, insieme(c.m, m), suo, tinta, livello + 1);
  };
  const piazzati = principale.piazzati.length ? principale.piazzati : [...principale.oggetti.keys()].map((id) => ({ id, file: '', m: FERMO }));
  for (const x of piazzati) await scendi(x.file || primo, x.id, x.m, '', '', 0);
  if (!pezzi.length) throw new Error('nel file 3MF non ci sono forme');
  return pezzi;
}

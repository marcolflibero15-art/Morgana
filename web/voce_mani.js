// Le frasi per comandare mentre le mani lavorano (le stesse di voce_mani.py: l'elenco è uno solo, voce_mani.json).
// Qui servono per le frasi toccate nella leggenda e per quando la voce la sente la pagina e non il programma sul PC.

let regole = null;
export async function prepara() {
  if (regole) return regole;
  const r = await (await fetch('/static/voce_mani.json')).json();
  const tutta = (x) => new RegExp(`^(?:${x})$`), testa = (x) => new RegExp(`^(?:${x})`), coda = (x) => new RegExp(`(?:${x})$`);
  regole = { prima: testa(r.prima), dopo: coda(r.dopo), poco: testa(r.poco), pocoDopo: coda(r.poco_dopo), molto: testa(r.molto), moltoDopo: coda(r.molto_dopo),
    questo: new RegExp(r.pezzo.questo), pezzo: new RegExp(`^${r.pezzo.articoli}(.+?)${r.pezzo.coda}$`), verbi: r.pezzo.verbi.map((v) => ({ id: v.id, re: new RegExp(`^(?:${v.re}) (.+)$`) })),
    attese: r.attese, pocoDentro: new RegExp(r.poco_dentro), moltoDentro: new RegExp(r.molto_dentro),
    comandi: r.comandi.map((c) => ({ ...c, tutta: tutta(c.re) })) };
  return regole;
}

export function normale(testo) {
  return String(testo || '').toLowerCase().replace(/['’`]/g, ' ').replace(/[^\p{L}\p{N}\s]/gu, ' ').split(/\s+/).filter((p) => p && p !== 'morgana' && p !== 'morgan')
    .join(' ').replace(/\bpiu\b/g, 'più').replace(/(^| )pò(?= |$)/g, '$1po').replace(/(^| )giu(?= |$)/g, '$1giù');
}

// quanto si somigliano due parole, da 0 a 1 (come difflib nel programma: i pezzi uguali più lunghi, in ordine)
export function somiglia(a, b) {
  const uguali = (a0, a1, b0, b1) => {
    let ia = a0, ib = b0, n = 0;
    for (let i = a0; i < a1; i++) for (let j = b0; j < b1; j++) { let k = 0; while (i + k < a1 && j + k < b1 && a[i + k] === b[j + k]) k++; if (k > n) { n = k; ia = i; ib = j; } }
    return n ? n + uguali(a0, ia, b0, ib) + uguali(ia + n, a1, ib + n, b1) : 0;
  };
  return a.length + b.length ? 2 * uguali(0, a.length, 0, b.length) / (a.length + b.length) : 1;
}
// il pezzo del modello che si chiama così (o quasi): i nomi sono quelli veri, «Vite 3» vale anche come «vite»
function pezzoDi(detto, pezzi) {
  let meglio = null, voto = 0.76;
  for (const nome of [...pezzi, ...new Set(pezzi.map((n) => n.replace(/\s+\d+(-\d+)?$/, '')))]) {
    const n = normale(nome); if (!n) continue;
    const parole = n.split(' '), v = n === detto ? 1 : detto.length < 4 ? 0 : detto.slice(0, -1) === n.slice(0, -1) ? 0.95 : detto.split(' ').every((p) => parole.includes(p)) ? 0.9 : somiglia(detto, n);  // «viti» e «vite»
    if (v > voto) { voto = v; meglio = nome; }
  }
  return meglio;
}

// { id, quanto } o null. dove: 'a' (argilla) o 'o' (ologramma); quanto: 0.5 = «un po'», 2 = «molto»; con i nomi dei pezzi anche
// { pezzo }, quello chiamato per nome; questo: true se ha detto «questo»
export function capisci(testo, dove = 'a', pezzi = []) {
  const c = senzaPezzo(testo, dove); if (c || !regole) return c;
  const r = regole, t = normale(testo); if (dove !== 'o' || !t || t.split(' ').length > 9) return null;
  for (const x of [t, t.replace(r.prima, '').replace(r.dopo, '')]) {
    const lui = x.replace(r.questo, '$1lo'), c2 = lui !== x && senzaPezzo(lui, dove); if (c2) return { ...c2, questo: true };
    if (pezzi.length) for (const v of r.verbi) { const m = v.re.exec(x), n = m && r.pezzo.exec(m[1]), pezzo = n && pezzoDi(n[1], pezzi); if (pezzo) return { id: v.id, quanto: 1, pezzo }; }
  }
  return null;
}
function senzaPezzo(testo, dove) {
  const r = regole; if (!r) return null;
  const t = normale(testo);
  if (!t || t.split(' ').length > 8) return null;
  const cerca = (x) => r.comandi.find((c) => c.dove.includes(dove) && c.tutta.test(x))?.id;
  const nudo = (x) => x.replace(r.prima, '').replace(r.dopo, '');
  for (const x of [t, nudo(t)]) {
    const id = cerca(x); if (id) return { id, quanto: 1 };
    for (const [re, quanto, posto = ''] of [[r.poco, 0.5], [r.pocoDopo, 0.5], [r.pocoDentro, 0.5, ' '], [r.molto, 2], [r.moltoDopo, 2], [r.moltoDentro, 2, ' ']]) {
      if (!re.test(x)) continue;
      const y = nudo(x.replace(re, posto)), trovato = cerca(y);
      if (trovato) return { id: trovato, quanto };
    }
    const ancora = x.replace(/^ancora |^di nuovo /, '').replace(/ ancora$| di nuovo$/, '');  // «ancora più grande», «gira ancora»
    if (ancora !== x) { const id2 = cerca(nudo(ancora)); if (id2) return { id: id2, quanto: 1 }; }
  }
  return null;
}

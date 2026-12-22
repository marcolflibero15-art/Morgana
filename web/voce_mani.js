// Le frasi per comandare mentre le mani lavorano (le stesse di voce_mani.py: l'elenco è uno solo, voce_mani.json).
// Qui servono per le frasi toccate nella leggenda e per quando la voce la sente la pagina e non il programma sul PC.

let regole = null;
export async function prepara() {
  if (regole) return regole;
  const r = await (await fetch('/static/voce_mani.json')).json();
  const tutta = (x) => new RegExp(`^(?:${x})$`), testa = (x) => new RegExp(`^(?:${x})`), coda = (x) => new RegExp(`(?:${x})$`);
  regole = { prima: testa(r.prima), dopo: coda(r.dopo), poco: testa(r.poco), pocoDopo: coda(r.poco_dopo), molto: testa(r.molto), moltoDopo: coda(r.molto_dopo),
    pocoDentro: new RegExp(r.poco_dentro), moltoDentro: new RegExp(r.molto_dentro),
    comandi: r.comandi.map((c) => ({ ...c, tutta: tutta(c.re) })) };
  return regole;
}

export function normale(testo) {
  return String(testo || '').toLowerCase().replace(/['’`]/g, ' ').replace(/[^\p{L}\p{N}\s]/gu, ' ').split(/\s+/).filter((p) => p && p !== 'morgana' && p !== 'morgan')
    .join(' ').replace(/\bpiu\b/g, 'più').replace(/(^| )pò(?= |$)/g, '$1po').replace(/(^| )giu(?= |$)/g, '$1giù');
}

// { id, quanto } o null. dove: 'a' (argilla) o 'o' (ologramma); quanto: 0.5 = «un po'», 2 = «molto»
export function capisci(testo, dove = 'a') {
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

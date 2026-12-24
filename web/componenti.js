// Quello che l'ologramma sa dire dei componenti di un modello: misure, volume e peso, quanti sono uguali, chi toccano, come
// si tolgono; le etichette con il filo che va al pezzo, come nei disegni tecnici; e le parole per raccontarlo a voce.
import { misuraPezzo, versoAParole } from './smontaggio.js';

export const sicuro = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
export const nomeBase = (n) => String(n || '').replace(/\s+\d+$/, '').trim();
// un nome che non dice niente («Pezzo 3»): di lui si danno solo le misure, il resto sarebbe inventato
export const nomeVago = (n) => /^(pezzo( \d+| unico)?|parte\b.*|minuterie|altri pezzi|modello)$/i.test(String(n || '').replace(/\s*\([^()]*\)$/, '').trim());

const cifre = (v) => v.toLocaleString('it-IT', { maximumFractionDigits: v >= 100 ? 0 : v >= 10 ? 1 : 2 });
export const inPeso = (g) => (g < 1 ? 'meno di 1 g' : g < 1000 ? `${cifre(g)} g` : `${cifre(g / 1000)} kg`);
export const inVolume = (cm3) => (cm3 < 0.01 ? '' : cm3 < 1000 ? `${cifre(cm3)} cm³` : `${cifre(cm3 / 1000)} litri`);
const PLASTICA = 1.24;  // g/cm³, la plastica della stampante (PLA), pieno

// quanto spazio occupa davvero un pezzo (in cm³), se il modello è in millimetri e la sua pelle è chiusa
export function volumeVero(posizioni, fattore) {
  if (!posizioni?.length || !(fattore > 0)) return 0;
  const m = misuraPezzo(posizioni), scatola = [0, 1, 2].reduce((v, a) => v * Math.max(m.max[a] - m.min[a], 1e-9), 1);
  return m.volume > scatola * 1e-4 && m.volume <= scatola * 1.02 ? m.volume / fattore ** 3 / 1000 : 0;
}
export function pesi(cm3, scheda) {  // [{ g, di }]: del suo materiale (se si sa) e stampato in plastica
  if (!(cm3 > 0)) return [];
  const fuori = [];
  if (scheda?.densita > 0 && scheda.materiale) fuori.push({ g: cm3 * scheda.densita, di: scheda.materiale.toLowerCase() });
  if (!fuori.length || Math.abs(scheda.densita - PLASTICA) > 0.3) fuori.push({ g: cm3 * PLASTICA, di: 'plastica (stampato pieno)' });
  return fuori;
}

// i nomi di tanti pezzi in poche parole: «Vite» ×4, «Coperchio»
export function elencoPezzi(indici, nomi, { voce = false, massimo = 4 } = {}) {
  const gruppi = new Map();
  for (const i of indici || []) { const n = nomeVago(nomi[i]) ? nomi[i] : nomeBase(nomi[i]); if (n) gruppi.set(n, (gruppi.get(n) || 0) + 1); }
  const voci = [...gruppi].map(([n, k]) => (voce ? (k > 1 ? `${n}, ${k} pezzi` : n) : `«${n}»${k > 1 ? ` ×${k}` : ''}`));
  const primi = voci.slice(0, massimo), altri = voci.length - primi.length;
  if (altri > 0) return `${primi.join(', ')} e altri ${altri}`;
  return primi.length > 1 ? `${primi.slice(0, -1).join(', ')} e ${primi.at(-1)}` : primi[0] || '';
}
export function comeEsce(nota, nomi, voce = false) {
  if (!nota || nota.passo === undefined) return '';
  if (nota.verso < 0) return 'È la base: resta per ultimo e gli altri pezzi si staccano da lui.';
  const prima = elencoPezzi(nota.prima, nomi, { voce });
  if (nota.forzato) return `Nel disegno non ha una via libera (è incastrato, o fuso con gli altri): si stacca meglio ${versoAParole(nota.verso)}${prima ? `, dopo ${prima}` : ''}.`;
  return `Si sfila ${versoAParole(nota.verso)}${prima ? `, dopo aver tolto ${prima}` : ', senza togliere altro prima'}.`;
}

// le righe della scheda: [icona, titolo, testo]. d: { mm, cm3, nota, nomi, scheda, suoi }
// le parti dell'oggetto vero, quando nel modello sono fuse in un blocco solo: «Scatola, Carta ×52»
const partiVere = (parti, voce = false) => (parti || []).map((p) => (voce ? (p.quanti > 1 ? `${p.quanti} ${p.nome}` : p.nome) : `${p.nome}${p.quanti > 1 ? ` ×${p.quanti}` : ''}${p.serve ? ` (${p.serve.replace(/[.]$/, '')})` : ''}`));
export function righePezzo({ cm3 = 0, nota = null, nomi = [], scheda = null, suoi = false, parti = [], attrezzi = '' }) {
  const r = [], esce = suoi ? '' : comeEsce(nota, nomi), tocca = suoi ? '' : elencoPezzi(nota?.tocca, nomi, { massimo: 5 });
  const metti = (icona, titolo, testo) => { if (testo) r.push([icona, titolo, testo]); };
  metti('🧱', 'Materiale', scheda?.materiale);
  metti('⚖️', 'Peso', pesi(cm3, scheda).map((p) => `≈ ${inPeso(p.g)} in ${p.di}`).join(' · '));
  metti('⚙️', 'Come funziona', scheda?.funzionamento);
  metti('🧩', 'Quello vero è fatto di', partiVere(parti).join(' · '));
  metti('🛠️', parti.length ? 'Come si smonta' : 'Come si toglie', [esce, scheda?.smontaggio, attrezzi && `Servono: ${attrezzi.replace(/[.]$/, '').toLowerCase()}`].filter(Boolean).map((x) => x.trim().replace(/([^.!?…])$/, '$1.')).join(' '));
  metti('🔩', 'Fissaggio', scheda?.fissaggio);
  metti('🤝', 'Tocca', tocca);
  metti('⚠️', 'Attenzione', scheda?.attenzione);
  metti('💡', 'Lo sapevi?', scheda?.curiosita);
  return r;
}

// a voce: frasi brevi, senza simboli. cosa: '' tutto · 'materiale' · 'misure' · 'smontaggio' · 'serve'
export function discorsoPezzo({ nome, funzione = '', mm = null, cm3 = 0, nota = null, nomi = [], scheda = null, suoi = false, parti = [] }, cosa = '') {
  const punto = (t) => (t ? `${String(t).trim().replace(/[.;,\s]+$/, '')}.` : ''), numero = (v) => (v >= 100 ? cifre(v / 10) : cifre(v)), unita = mm?.some((v) => v >= 100) ? 'centimetri' : 'millimetri';
  const lati = mm ? mm.map((v) => (unita === 'centimetri' ? cifre(v / 10) : numero(v))) : null;
  const misure = lati ? `Misura ${lati[0]} per ${lati[1]} per ${lati[2]} ${unita}` : '';
  const p = pesi(cm3, scheda)[0], pesa = p ? `pesa circa ${inPeso(p.g).replace(/ kg$/, ' chili').replace(/ g$/, ' grammi')}, in ${p.di}` : '';
  const quanti = nota?.uguali?.length ? `Ce ne sono ${nota.uguali.length + 1} uguali` : '', serve = funzione || scheda?.funzionamento || '';
  const fatto = parti.length ? `Quello vero è fatto di ${partiVere(parti, true).join(', ').toLowerCase()}` : '';
  const frasi = {
    serve: [serve || 'Non so ancora a cosa serve', funzione ? scheda?.funzionamento : ''],
    materiale: [scheda?.materiale ? `Probabilmente è in ${scheda.materiale.toLowerCase()}` : 'Il materiale non lo so dire dalla sola forma', scheda?.fissaggio],
    misure: [misure || 'Le misure vere di questo modello non le so: il file non le dice', pesa && pesa[0].toUpperCase() + pesa.slice(1), quanti],
    smontaggio: [suoi ? '' : comeEsce(nota, nomi, true), scheda?.smontaggio, fatto, scheda?.attenzione],
  }[cosa] || [serve, scheda?.materiale ? `Probabilmente è in ${scheda.materiale.toLowerCase()}` : '', [misure, pesa].filter(Boolean).join(' e '), quanti,
    fatto, suoi ? '' : comeEsce(nota, nomi, true), scheda?.attenzione];
  return [punto(nomeVago(nome) ? nome : nomeBase(nome)), ...frasi.map(punto)].filter(Boolean).join(' ');
}

// --- Le etichette ---------------------------------------------------------------------------------------------------------
// voci: [{ id, testo, quanti, x, y, scelto, spento }], x e y il punto del pezzo sullo schermo; area: { x0, x1, y0, y1 } dove
// possono stare. Due colonne ai lati del modello, ognuna in ordine di altezza così i fili non si incrociano
export function etichettePezzi({ contenitore, suTocco }) {
  const strato = document.createElement('div');
  strato.className = 'etichette'; strato.hidden = true;
  strato.innerHTML = '<svg></svg>';
  contenitore.prepend(strato);
  const svg = strato.firstChild, tutte = new Map(), NS = 'http://www.w3.org/2000/svg', colonna = { s: null, d: null };
  function nuova(v) {
    const el = document.createElement('button'); el.type = 'button';
    el.onclick = () => suTocco(tutte.get(v.id)?.voce.id);
    const filo = document.createElementNS(NS, 'polyline'), punto = document.createElementNS(NS, 'circle');
    punto.setAttribute('r', '3'); svg.append(filo, punto); strato.append(el);
    const e = { el, filo, punto, lato: 0, y: null, voce: v, scritto: '' };
    tutte.set(v.id, e); return e;
  }
  function via(e) { e.el.remove(); e.filo.remove(); e.punto.remove(); }
  function aggiorna(voci, area) {
    strato.hidden = !voci.length;
    if (!voci.length) { for (const e of tutte.values()) via(e); tutte.clear(); colonna.s = colonna.d = null; return; }
    const viste = new Set(voci.map((v) => v.id));
    for (const [id, e] of tutte) if (!viste.has(id)) { via(e); tutte.delete(id); }
    const centro = voci.reduce((s, v) => s + v.x, 0) / voci.length, largo = area.x1 - area.x0, stretto = largo < 560, massima = area.unLato ? Math.min(150, largo * 0.34) : stretto ? Math.min(118, largo * 0.29) : 190;
    const lati = { '-1': [], 1: [] };
    for (const v of voci) {
      const e = tutte.get(v.id) || nuova(v); e.voce = v;
      if (area.unLato) e.lato = 1;  // dall'altra parte c'è la scheda
      else if (!e.lato || (v.x - centro) * e.lato < -36) e.lato = v.x < centro ? -1 : 1;  // cambia lato solo quando è passato davvero di là
      lati[e.lato].push(e);
      const coda = v.quanti > 1 ? `×${v.quanti}` : /\s(\d+(?:-\d+)?)$/.exec(v.testo)?.[1] || '', scritta = `${v.testo}|${coda}`;
      if (e.scritto !== scritta) {  // se il nome è lungo si accorcia quello, non il numero in fondo
        e.scritto = scritta; e.largo = 0; e.el.title = v.testo;
        const s = document.createElement('span'); s.textContent = v.quanti > 1 || !coda ? v.testo : v.testo.slice(0, -coda.length).trim(); e.el.replaceChildren(s);
        if (coda) { const n = document.createElement('b'); n.textContent = coda; e.el.append(n); }
      }
      e.el.classList.toggle('scelto', !!v.scelto); e.el.classList.toggle('spento', !!v.spento); e.filo.classList.toggle('scelto', !!v.scelto);
      e.el.style.maxWidth = `${massima}px`;
      e.largo ||= e.el.offsetWidth;
    }
    // una colonna troppo piena passa le sue etichette più centrali dall'altra parte
    const alto = Math.max(area.y1 - area.y0, 60), minimo = stretto ? 24 : 29, posti = Math.max(1, Math.floor(alto / minimo));
    for (const l of [-1, 1]) while (lati[l].length > posti && lati[-l].length < lati[l].length - 1) {
      const c = lati[l].reduce((a, b) => (Math.abs(b.voce.x - centro) < Math.abs(a.voce.x - centro) ? b : a));
      lati[l].splice(lati[l].indexOf(c), 1); c.lato = -l; lati[-l].push(c);
    }
    const x = voci.map((v) => v.x), aria = stretto ? 14 : 62;
    const versoX = { s: Math.max(area.x0 + massima, Math.min(...x) - aria), d: Math.min(area.x1 - massima, Math.max(...x) + aria) };
    for (const k of ['s', 'd']) colonna[k] = colonna[k] === null ? versoX[k] : colonna[k] + (versoX[k] - colonna[k]) * 0.18;
    for (const l of [-1, 1]) {
      const g = lati[l].sort((a, b) => a.voce.y - b.voce.y), passo = Math.min(minimo, alto / Math.max(g.length, 1));
      let y = area.y0; for (const e of g) { e.meta = Math.max(y, Math.min(area.y1, e.voce.y)); y = e.meta + passo; }
      y = area.y1; for (const e of [...g].reverse()) { e.meta = Math.min(y, e.meta); y = e.meta - passo; }
      for (const e of g) {
        e.y = e.y === null ? e.meta : e.y + (e.meta - e.y) * 0.22;
        const cx = l < 0 ? colonna.s : colonna.d, gomito = cx + (l < 0 ? 12 : -12), v = e.voce;
        e.el.style.transform = `translate(${(l < 0 ? cx - e.largo : cx).toFixed(1)}px, ${(e.y - 12).toFixed(1)}px)`;
        e.filo.setAttribute('points', `${cx.toFixed(1)},${e.y.toFixed(1)} ${gomito.toFixed(1)},${e.y.toFixed(1)} ${v.x.toFixed(1)},${v.y.toFixed(1)}`);
        e.punto.setAttribute('cx', v.x.toFixed(1)); e.punto.setAttribute('cy', v.y.toFixed(1));
      }
    }
  }
  return { aggiorna, el: strato, get quante() { return tutte.size; }, togli: () => aggiorna([], {}) };
}

// «Le mie funzioni»: quelle sveglie, quelle a riposo e il cassetto di quelle messe via (vedi morgana/funzioni.py e ricordi.py).
// A riposo non vuol dire persa: una leva la risveglia, e chiederla a voce fa lo stesso. Quelle che non servono a tutti stanno nel
// magazzino (morgana/pacchetti.py): non ci sono finché non si aggiungono, con «Aggiungi» o chiedendole.
import { crea, esc } from '/static/migliorie.js';

const MESI = ['gen', 'feb', 'mar', 'apr', 'mag', 'giu', 'lug', 'ago', 'set', 'ott', 'nov', 'dic'];
const giorno = (ts) => {
  const d = new Date(ts * 1000), quanti = Math.floor((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 864e5);
  return quanti <= 0 ? 'oggi' : quanti === 1 ? 'ieri' : `il ${d.getDate()} ${MESI[d.getMonth()]}`;
};

export function funzioni({ apriPannello, pannelloAperto, get, post, schede, avvisa, cambiata }) {
  let stato = null, corpo = null, scelte = null, detto = '', baseAperta = false;
  const segnate = new Map();

  async function azione(cosa, dati = {}) {
    const arriva = cosa === 'riprendi' && !!stato?.riposo.some((x) => x.id === dati.id && x.fuori);
    const r = await post('/api/funzioni', { azione: cosa, ...dati }).catch(() => ({ errore: 'Non riesco a parlare con il PC.' }));
    if (r.sveglie) nuovo(r);
    detto = r.errore || r.detto || '';
    if (arriva && !r.errore) {  // ha portato i suoi file: la finestra si rilegge, e poi torna qui
      try { sessionStorage.setItem('morgana_dopo', JSON.stringify({ u: { tipo: 'funzioni', detto }, quando: Date.now() })); } catch { /* resta com'è */ }
    }
    disegna();
    return r;
  }

  const attributi = (x, tipo) => `data-tipo="${esc(tipo)}" data-id="${esc(x.id)}"`;
  function sveglia(x) {
    const uso = x.viva ? `Lavora per te: ${x.viva}` : x.ultimo ? `Usata ${giorno(x.ultimo)}` : 'Mai usata';
    return `<li ${attributi(x, 'funzione')}><span class="mg-ico">${esc(x.icona)}</span><div><b>${esc(x.nome)}</b><small>${esc(x.cosa)}</small><small class="fn-uso">${esc(uso)}</small></div>
      <button class="fn-fissa" data-fai="fissa" aria-pressed="${!!x.fissa}" title="${x.fissa ? 'Resta sempre sveglia. Tocca per lasciar decidere a me' : 'Tienila sempre sveglia, anche se non la usi'}" aria-label="Tieni sempre sveglia ${esc(x.nome)}">📌</button>
      <button class="mg-leva" role="switch" aria-checked="true" data-fai="metti_via" aria-label="${esc(x.nome)}"></button></li>`;
  }
  const riposa = (x) => `<li ${attributi(x, 'funzione')}><span class="mg-ico">${esc(x.icona)}</span><div><b>${esc(x.nome)}</b><small>${esc(x.cosa)}</small><small class="fn-uso">${x.nuova ? 'Pronta, se ti serve' : esc(`A riposo da ${giorno(x.da).replace(/^il /, 'il ')}${x.perche ? `: ${x.perche}` : ''}`)}</small></div>
      <button class="mg-leva" role="switch" aria-checked="false" data-fai="riprendi" aria-label="${esc(x.nome)}"></button></li>`;
  const daAggiungere = (x) => `<li ${attributi(x, 'funzione')}><span class="mg-ico">${esc(x.icona)}</span><div><b>${esc(x.nome)}</b><small>${esc(x.cosa)}</small>${x.peso ? `<small class="fn-uso">Da scaricare: ${esc(x.peso)}</small>` : ''}</div>
      <button data-fai="riprendi" aria-label="Aggiungi ${esc(x.nome)}">Aggiungi</button></li>`;
  const nelCassetto = (x) => `<li ${attributi(x, x.tipo)}><span class="mg-ico">${esc(x.icona)}</span><div><b>${esc(x.nome)}</b><small>${esc(x.cosa)}</small>${x.perche ? `<small class="fn-uso">${esc(x.perche)}</small>` : ''}</div>
      <button data-fai="riprendi">Riprendi</button><button data-fai="dimentica" title="Eliminala per sempre, con i suoi dati" aria-label="Elimina per sempre ${esc(x.nome)}">🗑</button></li>`;

  function proposta() {
    if (!scelte) return '';
    if (!scelte.length) return '<article class="mg-carta"><p>Ho guardato: quello che c\'è lo usi, non c\'è niente da mettere via.</p><div class="mg-tasti"><button data-fai="lascia">Va bene</button></div></article>';
    return `<article class="mg-carta fn-proposta"><h3>Queste non le usi</h3><p>Le metto via? Togli la spunta a quelle che vuoi tenere. Non cancello niente.</p>
      <ul>${scelte.map((x, i) => `<li><label><input type="checkbox" data-n="${i}" checked> <span>${esc(x.icona)}</span> <b>${esc(x.nome)}</b> <small>${esc(x.perche)}</small></label></li>`).join('')}</ul>
      <div class="mg-tasti"><button class="primario" data-fai="riordina">Mettile via</button><button data-fai="lascia">Lascia stare</button></div></article>`;
  }

  function disegna() {
    if (!corpo?.isConnected || !stato) return;
    const { sveglie, via, base } = stato, riposo = stato.riposo.filter((x) => !x.fuori), fuori = stato.riposo.filter((x) => x.fuori);
    corpo.innerHTML = `<p class="mg-nota">Tengo sveglie solo le funzioni che usi. Le altre riposano: non pesano sul computer e, se me ne chiedi una, torna subito com'era.</p>
      ${detto ? `<p class="fn-detto" role="status">${esc(detto)}</p>` : ''}
      ${scelte ? proposta() : '<button class="primario fn-pulizia" data-fai="guarda">🧹 Metti via quello che non uso</button>'}
      <h3 class="fn-titolo">Sveglie <small>${sveglie.length}</small></h3>${sveglie.length ? `<ul class="mg-elenco">${sveglie.map(sveglia).join('')}</ul>` : '<p class="cp-vuoto">Per adesso solo quelle di tutti i giorni.</p>'}
      ${riposo.length ? `<h3 class="fn-titolo">A riposo <small>${riposo.length}</small></h3><ul class="mg-elenco fn-riposo">${riposo.map(riposa).join('')}</ul>` : ''}
      ${fuori.length ? `<h3 class="fn-titolo">Nel magazzino <small>da aggiungere quando ti servono</small></h3><ul class="mg-elenco fn-riposo">${fuori.map(daAggiungere).join('')}</ul>` : ''}
      ${via.length ? `<h3 class="fn-titolo">Nel cassetto <small>imparate o costruite, poi messe via</small></h3><ul class="mg-elenco fn-riposo">${via.map(nelCassetto).join('')}</ul>` : ''}
      <details class="cp-parte" ${baseAperta ? 'open' : ''}><summary>Sempre con te <small>${base.length} gruppi</small></summary><ul class="fn-base">${base.map((b) => `<li><span class="mg-ico">${esc(b.icona)}</span><div><b>${esc(b.nome)}</b><small>${esc(b.cosa)}</small></div></li>`).join('')}</ul></details>`;
    corpo.querySelector('details').ontoggle = (e) => { baseAperta = e.target.open; };
  }

  function apri(messaggio = '') {
    corpo = crea('div', 'migliorie fn');
    detto = messaggio; scelte = null;
    corpo.addEventListener('click', async (e) => {
      const b = e.target.closest('button[data-fai]');
      if (!b) return;
      const riga = b.closest('[data-id]'), fai = b.dataset.fai, dati = riga ? { tipo: riga.dataset.tipo, id: riga.dataset.id } : {};
      if (fai === 'lascia') { scelte = null; detto = ''; disegna(); return; }
      if (fai === 'dimentica' && !b.dataset.sicuro) {  // questa sì che è per sempre: due tocchi
        b.dataset.sicuro = '1'; b.textContent = 'Per sempre?'; setTimeout(() => { if (b.isConnected) { delete b.dataset.sicuro; b.textContent = '🗑'; } }, 3500); return;
      }
      b.disabled = true;
      if (fai === 'riprendi' && b.textContent === 'Aggiungi') b.textContent = 'Un attimo…';
      if (fai === 'guarda') { const r = await azione('guarda'); scelte = r.scelte || null; disegna(); return; }
      if (fai === 'riordina') {
        const tenute = [...corpo.querySelectorAll('.fn-proposta input:checked')].map((c) => scelte[+c.dataset.n]);
        scelte = null;
        if (tenute.length) await azione('riordina', { scelte: tenute }); else disegna();
        return;
      }
      if (fai === 'fissa') dati.si = b.getAttribute('aria-pressed') !== 'true';
      azione(fai, dati);
    });
    const tutto = crea('div'); tutto.append(schede('funzioni'), corpo);
    apriPannello('🗂 Le mie funzioni', tutto);
    disegna(); aggiorna();
  }

  function nuovo(s) { stato = s; cambiata?.(); if (pannelloAperto()) disegna(); }
  async function aggiorna() { try { nuovo(await get('/api/funzioni')); } catch { /* una versione di prima, o il PC si sta riavviando */ } }

  // ha aperto la pagina di una funzione: conta come usarla, e se dormiva si risveglia (una volta ogni dieci minuti basta)
  function usata(id) {
    if (!stato || Date.now() - (segnate.get(id) || 0) < 600000) return;
    segnate.set(id, Date.now());
    post('/api/funzioni', { azione: 'usata', id }).then((r) => { if (r.detto) avvisa(r.detto); }).catch(() => {});
  }

  aggiorna();
  return { apri, nuovo, aggiorna, usata, ciSono: () => !!stato, dorme: (id) => !!stato?.riposo.some((x) => x.id === id), manca: (id) => !!stato?.riposo.some((x) => x.id === id && x.fuori) };
}

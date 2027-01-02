// «Da sola»: gli automatismi, quello che le si è mostrato una volta e quello che ha notato che si ripete (vedi morgana/da_sola.py).
import { crea, esc } from '/static/migliorie.js';

const MESI = ['gen', 'feb', 'mar', 'apr', 'mag', 'giu', 'lug', 'ago', 'set', 'ott', 'nov', 'dic'];
const quando = (ts) => {
  const d = new Date(ts * 1000), g = Math.floor((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 864e5), ora = d.toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit' });
  return g <= 0 ? `oggi alle ${ora}` : g === 1 ? `ieri alle ${ora}` : `il ${d.getDate()} ${MESI[d.getMonth()]}`;
};
const ICONE = { ora: '⏰', file: '📥', email: '📧', programma: '🪟', accensione: '🌅' };
const QUANDO = [['file', 'Arriva un file'], ['ora', 'È una certa ora'], ['email', 'Arriva un\'email'], ['programma', 'Apro un programma'], ['accensione', 'Accendo il computer']];
const GIORNI = [['tutti', 'ogni giorno'], ['feriali', 'dal lunedì al venerdì'], ['weekend', 'nel fine settimana'], ...['lunedì', 'martedì', 'mercoledì', 'giovedì', 'venerdì', 'sabato', 'domenica'].map((g) => [g.slice(0, 3), `ogni ${g}`])];
const TIPI = [['', 'di qualsiasi tipo'], ['pdf', 'PDF'], ['word', 'Word'], ['excel', 'Excel'], ['foto', 'foto'], ['documenti', 'documenti'], ['zip', 'compresso (zip)'], ['musica', 'musica'], ['video', 'video']];
const scelte = (elenco, scelta) => elenco.map(([v, t]) => `<option value="${esc(v)}" ${v === scelta ? 'selected' : ''}>${esc(t)}</option>`).join('');

export function daSola({ apriPannello, pannelloAperto, get, post, schede }) {
  let stato = null, corpo = null, detto = '', errore = '', aperto = '', nuovo = null, giro = 0;
  const parti = new Set();
  const cartello = crea('aside', 'ds-cartello'); cartello.hidden = true; cartello.setAttribute('role', 'status');
  document.body.append(cartello);

  async function azione(cosa, fai, dati = {}) {
    detto = errore = '';
    const r = await post('/api/da_sola', { cosa, azione: fai, ...dati }).catch(() => ({ errore: 'Non riesco a parlare con il PC.' }));
    if (r.automatismi) nuovoStato(r);
    detto = r.detto || ''; errore = r.errore || '';
    disegna();
    return r;
  }

  // --- Il cartello rosso: finché guarda o usa il computer si vede sempre, da qualunque pagina ---------------------------------
  function mostraCartello() {
    const { guardo, lavoro, sospesa } = stato?.mostrati || {};
    cartello.hidden = !(guardo || lavoro || sospesa);
    if (cartello.hidden) return;
    cartello.className = `ds-cartello${guardo ? ' guarda' : ''}`;
    cartello.innerHTML = guardo ? `<i aria-hidden="true"></i><p><b>Ti sto guardando${guardo.nome ? `: ${esc(guardo.nome)}` : ''}</b><small>${guardo.passi ? `${guardo.passi} ${guardo.passi === 1 ? 'passo visto' : 'passi visti'}. ` : ''}Le password non le leggo.</small></p>
        <button class="primario" data-cartello="finito">Ho finito</button><button data-cartello="lascia">Lascia stare</button>`
      : lavoro ? `<p><b>Rifaccio «${esc(lavoro.nome)}»</b><small>Passo ${Math.max(1, lavoro.passo)} di ${lavoro.passi}. Per fermarmi premi Esc.</small></p><button data-cartello="ferma">Fermati</button>`
        : `<p><b>«${esc(sospesa.nome)}» aspetta te</b><small>Fai il pezzo che spetta a te, poi continuo io.</small></p><button class="primario" data-cartello="continua">Continua</button>`;
  }
  cartello.addEventListener('click', (e) => { const b = e.target.closest('[data-cartello]'); if (b) { b.disabled = true; azione('mostrato', b.dataset.cartello); } });

  // --- La pagina --------------------------------------------------------------------------------------------------------------------
  const nota = (x) => `<section class="cp-domanda" data-firma="${esc(x.firma)}"><p>${esc(x.icona)} ${esc(x.notato)}. Se vuoi ${esc(x.offerta)}.</p>
    <div class="mg-tasti"><button class="primario" data-abitudine="si">Sì, fallo tu</button><button data-abitudine="no">No, continuo io</button></div></section>`;

  function automatismo(a) {
    const su = aperto === `a:${a.id}`;
    return `<li class="ds-riga${a.attivo ? '' : ' ferma'}" data-cosa="automatismo" data-id="${esc(a.id)}"><div class="ds-testa"><span class="mg-ico">${ICONE[a.tipo] || '⚡'}</span>
      <div><b>${esc(a.nome)}</b><small>${esc(a.quando[0].toUpperCase() + a.quando.slice(1))}</small></div>
      <button class="cp-piu" data-apri="a:${esc(a.id)}" aria-expanded="${su}">${su ? 'Chiudi' : 'Dettagli'}</button>
      <button class="mg-leva" role="switch" aria-checked="${a.attivo}" data-fai="${a.attivo ? 'spegni' : 'accendi'}" aria-label="${esc(a.nome)}"></button></div>
      ${su ? `<div class="ds-dentro"><ol class="ds-passi">${a.passi.map((p) => `<li>${esc(p[0].toUpperCase() + p.slice(1))}</li>`).join('')}</ol>
        <p class="mg-nota">${a.ultima ? `Partito ${quando(a.ultima)}${a.volte > 1 ? `, ${a.volte} volte in tutto` : ''}. ${a.esito ? `Risultato: ${esc(a.esito)}` : ''}` : 'Non è ancora partito.'}</p>
        <div class="mg-tasti"><button data-fai="prova">Provalo adesso</button>${a.annulla ? '<button data-fai="annulla">↶ Rimetti i file dov\'erano</button>' : ''}<button data-fai="togli">Togli</button></div></div>` : ''}</li>`;
  }

  function mostrato(s) {
    const su = aperto === `m:${s.id}`, campi = s.passi.map((p, n) => [p, n]).filter(([p]) => p.chiedi);
    return `<li class="ds-riga" data-cosa="mostrato" data-id="${esc(s.id)}"><div class="ds-testa"><span class="mg-ico">${esc(s.icona)}</span>
      <div><b>${esc(s.nome)}</b><small>${s.passi.length} ${s.passi.length === 1 ? 'passo' : 'passi'}${s.ultimo ? `, rifatta ${quando(s.ultimo)}` : ''}</small></div>
      <button class="cp-piu" data-apri="m:${esc(s.id)}" aria-expanded="${su}">${su ? 'Chiudi' : 'Passi'}</button>
      ${campi.length ? '' : `<button data-rifai ${stato.mostrati.lavoro ? 'disabled' : ''}>Rifai</button>`}</div>
      ${campi.map(([p, n]) => `<label class="ds-campo"><span>${esc(p.testo.replace(/^Scrivo/, 'Cosa scrivo').replace(' quello che mi dici', ''))}</span><input data-testo="${n}" maxlength="4000"></label>`).join('')}
      ${campi.length ? '<div class="mg-tasti"><button data-rifai>Rifai con questo testo</button></div>' : ''}
      ${s.esito ? `<p class="mg-nota">L'ultima volta: ${esc(s.esito)}.</p>` : ''}
      ${su ? `<div class="ds-dentro"><ol class="ds-passi">${s.passi.map((p, n) => `<li>${esc(p.testo)}${p.scrivi ? `<button data-chiedi="${n}" data-si="${p.chiedi ? '' : '1'}">${p.chiedi ? 'Scrivi sempre lo stesso' : 'Cambia ogni volta'}</button>` : ''}
          ${s.passi.length > 1 ? `<button class="ds-via" data-via="${n}" title="Togli questo passo" aria-label="Togli il passo ${n + 1}">✕</button>` : ''}</li>`).join('')}</ol>
        ${s.delicati ? '<p class="mg-nota">Invia o elimina qualcosa: prima di rifarla te lo chiedo sempre.</p>' : `<label class="ds-spunta"><input type="checkbox" data-sempre ${s.sempre ? 'checked' : ''}> Rifalla anche senza chiedermelo</label>`}
        <div class="mg-tasti"><button data-fai="togli">Togli</button></div></div>` : ''}</li>`;
  }

  // --- Farne uno nuovo ---------------------------------------------------------------------------------------------------------------
  const daFare = () => {
    const suFile = nuovo.tipo === 'file', cose = [];
    if (suFile) cose.push(['sposta', 'Spostalo in una cartella'], ['copia', 'Copialo in una cartella']);
    cose.push(['richiesta', suFile || nuovo.tipo === 'email' ? 'Leggi e…' : 'Fai questa richiesta']);
    if (stato.funzioni.length) cose.push(['funzione', 'Usa una funzione imparata']);
    if (stato.mostrati.elenco.length) cose.push(['mostrato', 'Rifai una cosa mostrata']);
    return [...cose, ['avvisa', 'Avvisami']];
  };
  function campoPasso(p, n) {
    const nome = `aria-label="Dettaglio del passo ${n + 1}" data-valore="${n}"`;
    if (p.tipo === 'avvisa') return `<input ${nome} maxlength="200" placeholder="Cosa ti dico? (facoltativo)" value="${esc(p.v)}">`;
    if (p.tipo === 'funzione') return `<select ${nome}>${scelte(stato.funzioni.map((f) => [f.id, `${f.icona} ${f.nome}`]), p.v)}</select>`;
    if (p.tipo === 'mostrato') return `<select ${nome}>${scelte(stato.mostrati.elenco.map((f) => [f.id, f.nome]), p.v)}</select>`;
    if (p.tipo === 'richiesta') return `<input ${nome} maxlength="400" placeholder="${nuovo.tipo === 'file' || nuovo.tipo === 'email' ? 'Es. riassumilo in tre righe' : 'Es. dimmi che impegni ho domani'}" value="${esc(p.v)}">`;
    return `<input ${nome} maxlength="120" placeholder="Es. Documenti/Fatture" value="${esc(p.v)}">`;
  }
  function moduloNuovo() {
    if (!nuovo) return '<div class="mg-tasti"><button class="primario" data-nuovo="si">+ Nuovo automatismo</button></div>';
    const q = nuovo;
    const campi = {
      file: `<label>In<input data-q="cartella" maxlength="120" value="${esc(q.cartella)}" placeholder="Download"></label><label>Tipo di file<select data-q="tipi">${scelte(TIPI, q.tipi)}</select></label><label>Con questa parola nel nome<input data-q="contiene" maxlength="60" value="${esc(q.contiene)}" placeholder="facoltativa"></label>`,
      ora: `<label>Alle<input type="time" data-q="ora" value="${esc(q.ora)}"></label><label>Nei giorni<select data-q="giorni">${scelte(GIORNI, q.giorni)}</select></label>`,
      email: `<label>Da<input data-q="da" maxlength="80" value="${esc(q.da)}" placeholder="nome o indirizzo"></label><label>Con questa parola nell'oggetto<input data-q="contiene" maxlength="60" value="${esc(q.contiene)}" placeholder="facoltativa"></label>`,
      programma: `<label>Quale<input data-q="programma" maxlength="60" value="${esc(q.programma)}" placeholder="Es. Excel"></label>`, accensione: '',
    }[q.tipo];
    return `<form class="mg-carta ds-nuovo"><h3>Quando</h3><div class="ds-campi"><label class="largo"><span class="ds-nascosto">Quando parte</span><select data-q="tipo">${scelte(QUANDO, q.tipo)}</select></label>${campi}</div>
      <h3>Cosa faccio</h3>${q.passi.map((p, n) => `<div class="ds-passo"><b>${n + 1}</b><select data-tipo="${n}" aria-label="Cosa fare nel passo ${n + 1}">${scelte(daFare(), p.tipo)}</select>${campoPasso(p, n)}
        ${q.passi.length > 1 ? `<button type="button" class="ds-via" data-meno="${n}" title="Togli il passo" aria-label="Togli il passo ${n + 1}">✕</button>` : ''}</div>`).join('')}
      ${q.passi.length < 6 ? '<button type="button" class="cp-piu" data-nuovo="passo">+ Poi fai anche…</button>' : ''}
      <div class="mg-tasti"><button class="primario">Accendilo</button><button type="button" data-nuovo="no">Lascia stare</button></div></form>`;
  }

  function disegna() {
    if (!corpo?.isConnected || !stato) return;
    const { automatismi: a, abitudini: b, mostrati: m } = stato, fuoco = document.activeElement?.closest?.('.ds') && attributo(document.activeElement);
    const scritti = [...corpo.querySelectorAll('[data-testo]')].map((i) => [i.closest('[data-id]').dataset.id, i.dataset.testo, i.value]);
    const comeSiChiama = corpo.querySelector('[name="cosa"]')?.value || '';
    corpo.innerHTML = `<p class="mg-nota">Qui ci sono le cose che faccio senza che tu me lo chieda ogni volta. Non cancello niente, e mentre giochi aspetto.</p>
      ${detto ? `<p class="fn-detto" role="status">${esc(detto)}</p>` : ''}${errore ? `<p class="mg-errore" role="alert">${esc(errore)}</p>` : ''}
      ${b.elenco.length ? `<h3 class="fn-titolo">Ho notato che ripeti</h3>${b.elenco.map(nota).join('')}` : ''}
      <h3 class="fn-titolo">Automatismi${a.elenco.length ? ` <small>${a.elenco.length}</small>` : ''}</h3>
      ${a.elenco.length ? `<ul class="mg-elenco">${a.elenco.map(automatismo).join('')}</ul>` : '<p class="mg-nota">Per adesso nessuno. Puoi anche dirmelo a parole: «quando scarico un PDF con fattura nel nome mettilo in Documenti/Fatture».</p>'}
      ${moduloNuovo()}
      <h3 class="fn-titolo">Imparate guardando te${m.elenco.length ? ` <small>${m.elenco.length}</small>` : ''}</h3>
      ${m.elenco.length ? `<ul class="mg-elenco">${m.elenco.map(mostrato).join('')}</ul>` : ''}
      ${m.perche_no ? `<p class="mg-nota">${esc(m.perche_no[0].toUpperCase() + m.perche_no.slice(1))}.</p>` : m.guardo ? '' : `<p class="mg-nota">Fai una cosa una volta sul computer, io guardo i passi e poi la rifaccio, con il tuo sì. Le password non le leggo, pagare lo fai sempre tu, e resta tutto su questo computer.</p>
        <form class="ds-guarda"><input name="cosa" maxlength="50" value="${esc(comeSiChiama)}" placeholder="Come la chiamiamo? Es. «il foglio delle ore»" aria-label="Come si chiama quello che mi mostri"><button class="primario">Guarda come faccio</button></form>`}
      ${a.tolti.length || m.tolte?.length ? `<details class="cp-parte" data-parte="tolti" ${parti.has('tolti') ? 'open' : ''}><summary>Tolti <small>li ricordo, se li rivuoi</small></summary><ul class="mg-elenco fn-riposo ds-tolti">
        ${[...a.tolti.map((x) => ({ ...x, cosa: 'automatismo' })), ...(m.tolte || []).map((x) => ({ ...x, cosa: 'mostrato' }))].map((x) => `<li data-cosa="${x.cosa}" data-id="${esc(x.id)}"><div><b>${esc(x.nome)}</b><small>${esc(x.quando || 'imparata guardando te')}</small></div><button data-fai="rimetti">Rimetti</button></li>`).join('')}</ul></details>` : ''}
      <label class="ds-spunta"><input type="checkbox" data-abitudini ${b.attive ? 'checked' : ''}> Nota cosa ripeto e proponimi di farlo tu <small>Il conto lo faccio su questo computer.</small></label>`;
    for (const [id, n, v] of scritti) { const i = corpo.querySelector(`[data-id="${CSS.escape(id)}"] [data-testo="${n}"]`); if (i) i.value = v; }
    if (fuoco) corpo.querySelector(fuoco)?.focus();
  }
  // per rimettere il cursore dov'era quando la pagina si aggiorna da sola
  const attributo = (e) => { if (e.matches('.mg-leva')) return `[data-id="${CSS.escape(e.closest('[data-id]').dataset.id)}"] .mg-leva`; for (const k of ['q', 'valore', 'tipo', 'apri']) if (k in e.dataset) return `[data-${k}="${CSS.escape(e.dataset[k])}"]`; return e.name ? `[name="${e.name}"]` : ''; };

  function raccogli(e) {
    if (!nuovo) return;
    const { q, valore, tipo } = e.target.dataset;
    if (q) { nuovo[q] = e.target.value; if (q === 'tipo') { const ammessi = daFare().map((x) => x[0]); nuovo.passi.forEach((p) => { if (!ammessi.includes(p.tipo)) { p.tipo = ammessi[0]; p.v = ''; } }); disegna(); } }
    if (valore !== undefined) nuovo.passi[valore].v = e.target.value;
    if (tipo !== undefined && e.target.tagName === 'SELECT') { nuovo.passi[tipo] = { tipo: e.target.value, v: { funzione: stato.funzioni[0]?.id, mostrato: stato.mostrati.elenco[0]?.id }[e.target.value] || '' }; disegna(); }
  }

  async function clic(e) {
    const b = e.target.closest('button');
    if (!b || b.type === 'submit' && b.form) return;
    const riga = b.closest('[data-id]'), id = riga?.dataset.id, d = b.dataset;
    if (d.apri) { aperto = aperto === d.apri ? '' : d.apri; disegna(); return; }
    if (d.nuovo) {
      if (d.nuovo === 'si') { nuovo = { tipo: 'file', cartella: '', tipi: 'pdf', contiene: '', ora: '18:00', giorni: 'tutti', da: '', programma: '', passi: [{ tipo: 'sposta', v: '' }] }; detto = errore = ''; }
      else if (d.nuovo === 'no') { nuovo = null; errore = ''; } else nuovo.passi.push({ tipo: 'avvisa', v: '' });
      disegna(); if (d.nuovo === 'si') corpo.querySelector('.ds-nuovo select').focus(); return;
    }
    if (d.meno) { nuovo.passi.splice(+d.meno, 1); disegna(); return; }
    b.disabled = true;
    if (d.abitudine) { await azione('abitudine', d.abitudine, { firma: b.closest('[data-firma]').dataset.firma }); return; }
    if ('rifai' in d) { await azione('mostrato', 'rifai', { id, testi: [...riga.querySelectorAll('[data-testo]')].map((i) => i.value) }); return; }
    if (d.via) { await azione('mostrato', 'cambia', { id, passo: +d.via, via: true }); return; }
    if (d.chiedi) { await azione('mostrato', 'cambia', { id, passo: +d.chiedi, chiedi: !!d.si }); return; }
    if (d.fai) await azione(riga.dataset.cosa, d.fai, { id });
  }

  async function invio(e) {
    e.preventDefault();
    if (e.target.classList.contains('ds-guarda')) { await azione('mostrato', 'guarda', { nome: e.target.elements.cosa.value.trim() }); return; }
    const { passi, tipo, ...q } = nuovo;
    const pronti = passi.map((p) => ({ tipo: p.tipo, [{ sposta: 'dove', copia: 'dove', funzione: 'id', mostrato: 'id' }[p.tipo] || 'testo']: p.v.trim() }));
    const r = await azione('automatismo', 'crea', { quando: { tipo, ...q }, passi: pronti });
    if (!r.errore) { nuovo = null; disegna(); }
    corpo.querySelector('.fn-detto, .mg-errore')?.scrollIntoView({ block: 'nearest' });
  }

  function apri() {
    corpo = crea('div', 'migliorie fn ds'); detto = errore = '';
    corpo.addEventListener('click', clic); corpo.addEventListener('submit', invio);
    corpo.addEventListener('input', (e) => { if (e.target.tagName === 'INPUT') raccogli(e); });
    corpo.addEventListener('change', (e) => {
      if ('abitudini' in e.target.dataset) { azione('abitudine', e.target.checked ? 'guarda' : 'smetti'); return; }
      if ('sempre' in e.target.dataset) { azione('mostrato', 'cambia', { id: e.target.closest('[data-id]').dataset.id, sempre: e.target.checked }); return; }
      if (e.target.tagName === 'SELECT') raccogli(e);
    });
    corpo.addEventListener('toggle', (e) => { const p = e.target.dataset?.parte; if (p) { if (e.target.open) parti.add(p); else parti.delete(p); } }, true);
    const tutto = crea('div'); tutto.append(schede('da_sola'), corpo);
    apriPannello('⚡ Da sola', tutto);
    disegna(); aggiorna();
  }

  function nuovoStato(s) {
    if (!s?.automatismi) return;
    stato = s; mostraCartello();
    if (pannelloAperto()) disegna();
    clearTimeout(giro);  // mentre guarda o lavora, il conto dei passi va avanti
    if (s.mostrati.guardo || s.mostrati.lavoro) giro = setTimeout(aggiorna, 2500);
  }
  async function aggiorna() { try { nuovoStato(await get('/api/da_sola')); } catch { /* una versione di prima, o il PC si sta riavviando */ } }

  aggiorna();
  return { apri, nuovo: nuovoStato, ciSono: () => !!stato };
}

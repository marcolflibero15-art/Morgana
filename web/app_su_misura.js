// L'app su misura: il tasto «Aggiorna Morgana» e quello che Morgana aggiunge all'app per chi la usa, senza reinstallarla.
// - i tasti: un tocco che le manda una frase; le schede: piccole funzioni che si usano con le dita, anche senza internet.
// Le schede girano in un recinto (iframe sandbox senza rete): non vedono la pagina, le chiavi, la memoria né il telefono.
// L'elenco vero sta sul PC (morgana/app_su_misura.py), qui ce n'è una copia che funziona anche a PC spento: quello che
// cambia qui si mette in coda e parte appena il PC risponde. Senza un PC (o con il PC spento) le costruisce il telefono,
// con le stesse regole (su_misura.json) e lo stesso recinto (su_misura_testa.html).
(() => {
  const MASSIME = 24, MASSIMO_HTML = 60000, MASSIMO_DATI = 60000, ORA = 3600000, GIORNO = 24 * ORA;
  const PASSI = ['Guardo se c\'è già', 'La progetto', 'Scrivo il codice', 'La provo'];
  const leggi = () => ({ elenco: [], coda: [], usi: {}, sporchi: {}, rifiutate: [], modo: 'chiedi', ...leggiL('su_misura', {}) });
  let casa = leggi();
  let regole = null, testa = '', vecchioPc = false;
  let lavoro = null, inCoda = [], passi = PASSI, idea = null, detto = { testo: '', gira: false }, aggiornando = false, fermato = false, chiedendo = false;
  const cambia = (f) => { casa = leggi(); f(casa); salvaL('su_misura', casa); };  // (l'altra pagina dell'app può averla cambiata)
  const sua = (id) => casa.elenco.find((s) => s.id === id);
  const accese = () => casa.elenco.filter((s) => s.stato === 'installata');
  const frase = (e) => String(e?.message || e || '').slice(0, 200);
  const ordina = (cosa) => { if (SOLO) return; cambia((c) => { c.coda = [...c.coda, { ...cosa, n: Math.random().toString(36).slice(2, 10) }].slice(-120); }); presto(); };

  async function materiale() {
    if (regole && testa) return;
    const [r, t] = await Promise.all([conTempo('/static/su_misura.json'), conTempo('/static/su_misura_testa.html')]);
    if (!r.ok || !t.ok) throw new Error('mi mancano dei pezzi: aggiorna l\'app');
    regole = await r.json(); testa = await t.text();
  }
  const consegna = (quale, valori = {}) => Object.entries({ legge: regole.legge, nell_app: regole.nell_app, ...valori })
    .reduce((t, [k, v]) => t.split(`[[${k}]]`).join(String(v)), regole[quale].join('\n'));
  // le stesse regole di limiti.py (la legge vale anche quando il PC è spento)
  const semplice = (t) => String(t || '').toLowerCase().replace(/['’`´]/g, ' ').normalize('NFKD').replace(/[^\x00-\x7f]/g, '').replace(/[^\w .,;:?!-]+/g, ' ').replace(/\s+/g, ' ');
  function vietato(...testi) {
    const t = semplice(testi.filter(Boolean).join(' . ')).slice(0, 4000);
    for (const [, regola, perche, salvo] of regole.vietato) {
      const m = new RegExp(regola).exec(t);
      if (m && !(salvo && new RegExp(salvo).test(t.slice(Math.max(0, m.index - 60), m.index + m[0].length + 60)))) return perche;
    }
    return '';
  }

  // --- Il recinto -----------------------------------------------------------------------------------------------------
  const inPagina = (v) => JSON.stringify(v ?? {}).replace(/</g, '\\u003c').replace(/[\u2028\u2029]/g, '');
  const componi = (html, dati) => testa.replace('__RECINTO__', () => regole.recinto).replace('__DATI__', () => inPagina(dati)).replace('__OPZIONI__', '{}') + html + '\n</body></html>';
  function quadro(html, dati, alta, chi) {
    const f = document.createElement('iframe');
    f.setAttribute('sandbox', 'allow-scripts'); f.className = 'quadro'; f.style.height = `${alta}px`;
    f.dataset.suMisura = chi; f.title = sua(chi)?.nome || 'Prova'; f.srcdoc = componi(html, dati);
    return f;
  }
  const ascoltatori = new Map();  // le prove in corso: finestra → chi ascolta quello che racconta
  window.addEventListener('message', (e) => {
    const d = e.data;
    if (!d || d.morgana !== 1 || e.origin !== 'null') return;
    const f = [...document.querySelectorAll('iframe[data-su-misura]')].find((x) => x.contentWindow === e.source);
    if (!f) return;
    if (d.fai === 'pronta') coloraQuadro(f);
    const prova = ascoltatori.get(f);
    if (prova) { prova(d); return; }
    const s = sua(f.dataset.suMisura);
    if (!s) return;
    if (d.fai === 'salva' && d.dati && typeof d.dati === 'object' && s.stato === 'installata') {
      if (JSON.stringify(d.dati).length > MASSIMO_DATI) return;
      cambia((c) => { const x = c.elenco.find((y) => y.id === s.id); if (x) { x.dati = d.dati; x.dati_quando = Date.now() / 1000; c.sporchi[s.id] = 1; } });
      presto();
    }
    if (d.fai === 'errore' && s.stato === 'installata') guasta(f, s, String(d.testo || ''));
    // queste solo se la persona ha appena toccato lo schermo: una scheda non fa niente di sua iniziativa
    if (navigator.userActivation && !navigator.userActivation.isActive) return;
    if (d.fai === 'chiedi' && d.testo) { chiudiFoglio(); const t = $('#testo'); t.value = String(d.testo).slice(0, 300); segnaScritto(); t.focus(); }
    if (d.fai === 'copia' && d.testo) { const t = String(d.testo).slice(0, 4000); (navigator.clipboard?.writeText(t) || Promise.reject()).catch(() => telefonoFa('copia', { testo: t })); }
    if (d.fai === 'vibra') navigator.vibrate?.(Math.min(400, Number(d.ms) || 40));
  });
  function coloraQuadro(f) {
    const c = getComputedStyle(document.documentElement), v = (n) => c.getPropertyValue(n).trim();
    f.contentWindow?.postMessage({ tema: { accento: v('--lilla'), accento2: v('--accento'), riga: v('--linea') } }, '*');
  }
  function guasta(f, s, testo) {  // si è rotta mentre la usavi: la può sistemare lei
    if (f.nextElementSibling?.classList.contains('guasto')) return;
    const p = document.createElement('div'); p.className = 'guasto';
    p.innerHTML = '<span>⚠️ Qui dentro c\'è un errore.</span><button type="button">Sistemala</button>';
    p.querySelector('button').onclick = () => { p.remove(); costruisci(`correggi questo errore, senza cambiare il resto: ${testo.slice(0, 260)}`, s); };
    f.after(p);
  }

  // --- La Home: i suoi tasti e le schede fissate ------------------------------------------------------------------------
  function home() {
    const fila = $('#su-misura'), fisse = $('#schede-fisse');
    if (!fila || modo === 'piccola') return;
    const mie = accese().sort((a, b) => (b.usi || 0) - (a.usi || 0) || (b.creata || 0) - (a.creata || 0));
    fila.hidden = !mie.length; $('#su-misura-titolo').hidden = !mie.length;
    fila.innerHTML = mie.map((s) => `<button type="button" data-mia="${escT(s.id)}"><i>${escT(s.icona || '⚡')}</i><span>${escT(s.nome)}</span></button>`).join('');
    const volute = mie.filter((s) => s.fissa && s.tipo === 'scheda' && s.html), chiavi = volute.map((s) => `${s.id}:${s.versione}`);
    for (const el of [...fisse.children]) if (!chiavi.includes(el.dataset.chiave)) el.remove();
    if (volute.length) materiale().then(() => {
      for (const s of volute) {
        const chiave = `${s.id}:${s.versione}`;
        if ([...fisse.children].some((el) => el.dataset.chiave === chiave)) continue;
        const el = document.createElement('section'); el.className = 'fissa'; el.dataset.chiave = chiave;
        el.innerHTML = `<header><b>${escT(s.icona)} ${escT(s.nome)}</b></header>`;
        el.appendChild(quadro(s.html, s.dati, s.alta || 320, s.id)); fisse.appendChild(el);
      }
    }).catch(() => {});
    disegnaIdea();
  }
  function disegnaIdea() {  // un'idea nata qui (senza PC): una scheda con il sì e il no
    const box = $('#idea-app');
    if (!box) return;
    box.hidden = !idea?.casa;
    if (idea?.casa) box.innerHTML = `<p>💡 ${escT(idea.domanda)}</p><div class="fila-tasti"><button type="button" class="si" data-idea="si">✅ Sì</button><button type="button" data-idea="no">No, grazie</button></div>`;
  }
  function apri(id) {
    const s = sua(id);
    if (!s) return;
    if (s.stato === 'installata') { cambia((c) => { const x = c.elenco.find((y) => y.id === id), u = c.usi[id] || [0, 0]; x.usi = (x.usi || 0) + 1; x.ultimo = Date.now() / 1000; c.usi[id] = [u[0] + 1, x.ultimo]; }); presto(); }
    if (s.tipo === 'tasto') { chiudiFoglio(); aggiungi('tu', s.frase); invia(s.frase); return; }
    apriFoglio(`${s.icona} ${s.nome}`, `mia:${id}`);
    const c = $('#foglio-contenuto'); c.innerHTML = '';
    if (!s.html) { c.innerHTML = '<p>Il codice di questa funzione è ancora sul PC: riaprila quando siamo collegate.</p>'; return; }
    materiale().then(() => {
      c.appendChild(quadro(s.html, s.dati, s.alta || 320, id));
      const p = document.createElement('div'); p.className = 'fila-tasti';
      p.innerHTML = s.stato === 'pronta' ? '<button type="button" class="si" data-mia-fai="metti">✅ Mettila nell\'app</button><button type="button" data-mia-fai="butta">Non adesso</button>'
        : `<button type="button" data-mia-fai="fissa">${s.fissa ? '📌 Togli dalla Home' : '📌 Tienila aperta nella Home'}</button><button type="button" data-mia-fai="cambia">✏️ Cambiala</button>`;
      p.dataset.id = id; c.appendChild(p);
    }).catch((e) => { c.innerHTML = `<p>Non riesco ad aprirla: ${escT(frase(e))}.</p>`; });
  }

  // --- Il foglio «Aggiorna Morgana» ---------------------------------------------------------------------------------------
  const versione = () => { try { return window.MorganaApp?.versione?.() || ''; } catch { return ''; } };
  function foglio() {
    if (modo === 'piccola') return;
    apriFoglio('🔄 Aggiorna Morgana', 'su-misura');
    $('#foglio-contenuto').innerHTML = `<section class="carta-agg"><div><b>${versione() ? `Morgana ${escT(versione())}` : 'Morgana'}</b><p id="agg-detto" role="status"></p></div>
      <button type="button" class="grande-tasto" id="agg-ora">🔄 Aggiorna adesso</button></section>
      <div id="agg-lavoro"></div><div id="agg-idea"></div><div id="agg-elenco"></div>
      <h4>Aggiungi qualcosa all'app</h4>
      <form id="agg-nuova"><textarea rows="2" maxlength="400" placeholder="Es. un conto per dividere la cena tra amici" aria-label="Cosa aggiungo all'app?"></textarea>
        <div class="fila-tasti"><button type="submit" class="si">🧩 Costruiscila</button><button type="button" id="agg-consiglio">💡 Cosa mi consigli?</button></div></form>
      <h4>Quando ho un'idea per l'app</h4>
      <div class="scelta" id="agg-modo" role="radiogroup" aria-label="Quando ho un'idea per l'app">${[['chiedi', 'Chiedimelo prima'], ['si', 'Fai da sola'], ['no', 'Niente idee']].map(([v, t]) =>
    `<button type="button" role="radio" data-modo-app="${v}">${t}</button>`).join('')}</div>`;
    disegna();
    if (collegata) { sincronizzaApp(); nuovaVersione(); }
  }
  function disegna() {
    home();
    if (foglioAperto !== 'su-misura' || !$('#agg-detto')) return;
    $('#agg-detto').textContent = detto.testo || 'Tocca per cercare una versione nuova e le funzioni nuove.';
    $('#agg-ora').disabled = aggiornando; $('#agg-ora').classList.toggle('gira', aggiornando);
    const l = $('#agg-lavoro');
    l.innerHTML = lavoro ? `<section class="cantiere"><b>${escT(lavoro.icona || '🧩')} Preparo «${escT(lavoro.nome)}»</b>
      <ol>${passi.map((p, i) => `<li class="${i < lavoro.passo ? 'fatto' : i === lavoro.passo ? 'adesso' : ''}">${escT(p)}${i === lavoro.passo && lavoro.sotto ? `<small>${escT(lavoro.sotto)}</small>` : ''}</li>`).join('')}</ol>
      <button type="button" id="agg-ferma">Ferma</button></section>` : '';
    if (inCoda.length) l.insertAdjacentHTML('beforeend', `<p>Dopo preparo: ${escT(inCoda.join(', '))}.</p>`);
    $('#agg-idea').innerHTML = chiedendo ? '<section class="cantiere"><b>💡 Ci penso…</b></section>' : idea && !idea.casa ? `<section class="cantiere"><p>${idea.no ? '' : '💡 '}${escT(idea.domanda)}</p>
      ${idea.no ? '' : '<div class="fila-tasti"><button type="button" class="si" data-idea="si">✅ Sì</button><button type="button" data-idea="no">No, grazie</button></div>'}</section>` : '';
    const ordine = { pronta: 0, installata: 1, spenta: 2 }, righe = [...casa.elenco].sort((a, b) => ordine[a.stato] - ordine[b.stato] || b.creata - a.creata);
    $('#agg-elenco').innerHTML = righe.length ? `<h4>Fatte per te</h4>${righe.map(riga).join('')}` : '<h4>Fatte per te</h4><p>Ancora niente. Quando noto una cosa che ti serve spesso te la propongo, oppure chiedimela tu qui sotto.</p>';
    if (casa.via?.length) $('#agg-elenco').insertAdjacentHTML('beforeend', `<h4>Messe via</h4>${casa.via.map((s) => `<article class="mia spenta" data-id="${escT(s.id)}"><div class="nome"><i>${escT(s.icona || '⚡')}</i><span><b>${escT(s.nome)}</b><small>${escT(s.descrizione || '')}</small></span></div><div class="fila-tasti"><button type="button" data-mia-fai="riprendi" aria-label="Riprendi: ${escT(s.nome)}">Riprendi</button></div></article>`).join('')}`);
    document.querySelectorAll('#agg-modo button').forEach((b) => { const si = b.dataset.modoApp === casa.modo; b.setAttribute('aria-checked', si); b.classList.toggle('scelto', si); });
    $('#agg-nuova [type=submit]').disabled = !!lavoro; $('#agg-consiglio').disabled = chiedendo;
  }
  function riga(s) {
    const t = (fai, testo, titolo, classe = '') => `<button type="button" class="${classe}" data-mia-fai="${fai}" aria-label="${escT(titolo)}: ${escT(s.nome)}">${testo}</button>`;
    const tasti = s.stato === 'pronta' ? t('prova', 'Provala', 'Provala') + t('metti', '✅ Metti', 'Mettila nell\'app', 'si') + t('butta', '📦', 'Non adesso, mettila via')
      : s.stato === 'installata' ? (s.tipo === 'scheda' ? t('fissa', '📌', s.fissa ? 'Togli dalla Home' : 'Tieni aperta nella Home', s.fissa ? 'si' : '') : '') + t('cambia', '✏️', 'Cambia') + t('togli', 'Togli', 'Togli')
        : t('rimetti', 'Rimetti', 'Rimetti') + t('butta', '📦', 'Mettila via');
    return `<article class="mia ${s.stato}" data-id="${escT(s.id)}"><button type="button" class="nome" data-mia-fai="apri"><i>${escT(s.icona || '⚡')}</i><span><b>${escT(s.nome)}</b><small>${
      s.stato === 'pronta' ? '✨ È pronta e provata. ' : s.stato === 'spenta' ? 'Spenta. ' : ''}${escT(s.descrizione || '')}</small></span></button><div class="fila-tasti">${tasti}</div></article>`;
  }
  async function fai(id, cosa, tasto) {
    if (cosa === 'riprendi') {
      if (accese().length >= MASSIME) { detto.testo = 'Ne hai già tante: togline qualcuna prima.'; disegna(); return; }
      cambia((c) => { const x = (c.via || []).find((y) => y.id === id); if (x) { c.via = c.via.filter((y) => y.id !== id); c.elenco.push({ ...x, stato: 'installata' }); detto.testo = `«${x.nome}» è di nuovo nell'app, con i suoi dati.`; } });
      disegna(); return;
    }
    const s = sua(id);
    if (!s) return;
    if (cosa === 'apri' || cosa === 'prova') { if (s.stato !== 'spenta') apri(id); return; }
    if (cosa === 'cambia') {
      if (s.tipo === 'tasto') { foglio(); const x = $('#agg-nuova textarea'); x.value = s.frase; x.dataset.tasto = id; x.focus(); detto.testo = 'Scrivi la frase nuova del tasto e tocca «Costruiscila».'; disegna(); return; }
      foglio(); const x = $('#agg-nuova textarea'); x.value = ''; x.dataset.cambia = id; x.placeholder = `Cosa cambio in «${s.nome}»?`; x.focus(); x.scrollIntoView({ block: 'center' }); return;
    }
    if (cosa === 'butta' && tasto && !tasto.dataset.sicuro) {  // sparisce dall'app: serve un secondo tocco (il PC la ricorda, con i suoi dati)
      tasto.dataset.sicuro = 1; tasto.textContent = 'La metto via?'; setTimeout(() => { if (tasto.isConnected) { delete tasto.dataset.sicuro; tasto.textContent = '📦'; } }, 4000); return;
    }
    if (cosa === 'metti' && accese().length >= MASSIME) { detto.testo = 'Ne hai già tante: togline qualcuna prima.'; disegna(); return; }
    cambia((c) => {
      const x = c.elenco.find((y) => y.id === id);
      if (cosa === 'metti' || cosa === 'rimetti') {
        const prima = c.elenco.find((y) => y.id === x.sostituisce);
        if (prima && x.stato === 'pronta') { Object.assign(x, { dati: prima.dati, dati_quando: prima.dati_quando, fissa: prima.fissa, usi: prima.usi, nome: prima.nome }); c.elenco = c.elenco.filter((y) => y.id !== prima.id); }
        x.stato = 'installata'; x.sostituisce = '';
      }
      if (cosa === 'togli') x.stato = 'spenta';
      if (cosa === 'fissa') x.fissa = !x.fissa;
      if (cosa === 'butta') { if (SOLO || s.nuova) c.via = [{ ...x, stato: 'spenta', fissa: false }, ...(c.via || [])].slice(0, 20); c.elenco = c.elenco.filter((y) => y.id !== id); delete c.sporchi[id]; delete c.usi[id]; }
    });
    if (!s.nuova) ordina({ id, azione: { metti: 'installa', rimetti: 'installa', togli: 'togli', butta: 'metti_via', fissa: 'fissa' }[cosa], si: cosa === 'fissa' ? !s.fissa : undefined });
    if (String(foglioAperto).startsWith('mia:')) { if (cosa === 'fissa') { chiudiFoglio(); home(); } else foglio(); }
    detto.testo = { metti: `«${s.nome}» è nell'app.`, rimetti: `«${s.nome}» è di nuovo nell'app.`, togli: `Tolta «${s.nome}»: resta qui sotto, se la rivuoi.`, butta: SOLO || s.nuova ? `Messa via «${s.nome}»: la ritrovi qui in fondo.` : `Messa via «${s.nome}»: se la rivuoi, chiedimela.` }[cosa] || detto.testo;
    disegna();
  }
  document.addEventListener('click', (e) => {
    const mia = e.target.closest('[data-mia]');
    if (mia) { apri(mia.dataset.mia); return; }
    const f = e.target.closest('[data-mia-fai]');
    if (f) { fai(f.closest('[data-id]')?.dataset.id, f.dataset.miaFai, f); return; }
    const m = e.target.closest('[data-modo-app]');
    if (m) { cambia((c) => { c.modo = m.dataset.modoApp; }); ordina({ azione: 'modo', valore: casa.modo }); disegna(); return; }
    const i = e.target.closest('[data-idea]');
    if (i) { rispondiIdea(i.dataset.idea === 'si'); return; }
    if (e.target.closest('#menu-aggiorna')) { chiudiCassetto(); foglio(); return; }
    if (e.target.closest('#btn-app-nuova')) { foglio(); aggiornaOra(); return; }
    if (e.target.closest('#agg-ora')) aggiornaOra();
    if (e.target.closest('#agg-ferma')) ferma();
    if (e.target.closest('#agg-consiglio')) consiglia();
  });
  document.addEventListener('submit', (e) => {
    if (e.target.id !== 'agg-nuova') return;
    e.preventDefault();
    const x = e.target.querySelector('textarea'), t = x.value.trim(), da = sua(x.dataset.cambia), tasto = sua(x.dataset.tasto);
    if (t.length < 3) { x.focus(); return; }
    x.value = ''; delete x.dataset.cambia; delete x.dataset.tasto; x.blur(); x.placeholder = 'Un\'altra cosa da aggiungere?';
    if (tasto) metti({ tipo: 'tasto', titolo: tasto.nome, icona: tasto.icona, frase: t }, tasto.id); else costruisci(t, da);
  });

  // --- Aggiornare --------------------------------------------------------------------------------------------------------
  const dico = (testo) => { detto.testo = testo; disegna(); };
  async function nuovaVersione() {  // c'è un'app più nuova sul PC? (di solito si installa da sola: la striscia è per quando non riesce)
    if (!appNativa() || !collegata || SOLO) return 0;
    try {
      const { versione: v } = await (await conTempo('/app/versione')).json(), mia = window.MorganaApp.versioneNumero?.() || 9999;
      const s = $('#app-nuova');
      if (s) { s.hidden = !(v > mia); s.querySelector('span').textContent = `⬆️ C'è la versione 1.${v} di Morgana.`; }
      return v > mia ? v : 0;
    } catch { return 0; }
  }
  async function programma() {  // → cosa dire
    if (!appNativa()) {
      try { await (await navigator.serviceWorker?.getRegistration())?.update(); } catch { /* niente copia da aggiornare */ }
      return collegata ? 'La pagina è quella più nuova.' : 'Per la pagina nuova serve il PC acceso.';
    }
    const ponte = window.MorganaApp, k = window.__morganaChiave;
    if (SOLO) {
      if (!ponte.aggiornamentiDisponibili?.()) return 'La versione nuova dell\'app te la passa chi ti ha dato Morgana.';
      if (ponte.aggiornaOra) { ponte.aggiornaOra(k); return 'Cerco la versione nuova…'; }
      ponte.aggiornamenti?.(k); return 'Ti ho aperto la finestra degli aggiornamenti.';
    }
    if (!collegata) return 'Per una versione nuova dell\'app serve il PC acceso.';
    const v = await nuovaVersione();
    if (!v) return `L'app è l'ultima (${versione()}).`;
    if (REMOTO) {
      if (Ponte.stato() !== 'diretto') return `C'è la 1.${v}: la prendo appena il collegamento con il PC è diretto.`;
      aggiornamentoGuardato = false; aggiornaDalPonte();
      return `Scarico la 1.${v}: tra poco Android ti chiede di aggiornare, oppure si installa da sola.`;
    }
    if (ponte.aggiornaOra) { ponte.aggiornaOra(k); return `Scarico la 1.${v}…`; }
    const r = await postJ('/api/telefono/app/aggiorna', {}).catch(() => null);
    if (r?.avvisate) return `Scarico la 1.${v}: tra poco Android ti chiede di aggiornare, oppure si installa da sola.`;
    return `C'è la 1.${v}, ma il collegamento con il PC dorme: chiudi e riapri Morgana, e si aggiorna.`;
  }
  async function aggiornaOra() {
    if (aggiornando) return;
    aggiornando = true; dico('Controllo…');
    let testo = '';
    try {
      if (!SOLO && !collegata) await preparaPc();
      testo = await programma();
      const prima = JSON.stringify(casa.elenco.map((s) => [s.id, s.versione])), ok = await sincronizzaApp();
      if (ok) testo += prima === JSON.stringify(casa.elenco.map((s) => [s.id, s.versione])) ? ' Le tue funzioni sono a posto.' : ' Ho preso le funzioni nuove.';
      controllaVersione();
    } catch (e) { testo = testo || `Non ci sono riuscita (${frase(e)}).`; }
    aggiornando = false; dico(testo);
    // e intanto si guarda se all'app manca qualcosa che servirebbe davvero (al massimo una volta all'ora)
    if (casa.modo !== 'no' && !lavoro && !idea && Date.now() - leggiL('idea_guardata', 0) > ORA && (collegata || puoPensareDaSola())) consiglia(true);
  }
  function dallApp(d) {  // quello che racconta l'app Android mentre si aggiorna
    const v = d.versione ? `1.${d.versione}` : 'nuova';
    dico({ ultima: `L'app è l'ultima (${versione()}).`, scarico: `Scarico la versione ${v}…`, installo: 'La installo: tra poco Morgana si riapre da sola. Se Android chiede, tocca «Aggiorna».',
      permesso: 'Permetti «Installa app sconosciute» a Morgana (una volta sola), poi torna qui e tocca di nuovo «Aggiorna adesso».', niente_pc: 'Non riesco a scaricarla: il PC è acceso?',
      errore: `Non ci sono riuscita: ${d.testo || 'riprova tra poco'}.` }[d.fase] || d.testo || detto.testo);
  }

  // --- Con il PC: lo stesso elenco dalle due parti ---------------------------------------------------------------------------
  let sincronizzandoApp = null, tra = null;
  const presto = () => { clearTimeout(tra); tra = setTimeout(sincronizzaApp, 2500); };
  function sincronizzaApp() { return (sincronizzandoApp ||= porta().finally(() => { sincronizzandoApp = null; })); }
  async function porta() {
    if (SOLO || !collegata) return false;
    const c = leggi(), nuove = c.elenco.filter((s) => s.nuova), sporchi = Object.keys(c.sporchi);
    const corpo = { coda: c.coda, nuove, usi: c.usi, versioni: Object.fromEntries(c.elenco.filter((s) => s.html).map((s) => [s.id, s.versione])),
      dati: Object.fromEntries(c.elenco.filter((s) => sporchi.includes(s.id)).map((s) => [s.id, { dati: s.dati || {}, quando: s.dati_quando || 0 }])),
      dati_quando: Object.fromEntries(c.elenco.map((s) => [s.id, s.dati_quando || 0])) };
    let d;
    try {
      const r = await conTempo('/api/telefono/app/sincronizza', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corpo) }, 15000);
      vecchioPc = r.status === 404 || r.status === 405;  // sul PC c'è una Morgana di prima: qui si tiene tutto e si riprova
      if (!r.ok) return false;
      d = await r.json();
    } catch { return false; }
    const mandate = new Set(c.coda.map((o) => o.n)), fatte = new Set(nuove.map((s) => s.id));
    cambia((x) => {
      x.coda = x.coda.filter((o) => !mandate.has(o.n));
      for (const [id, [n, u]] of Object.entries(c.usi)) { const ora = x.usi[id]; if (ora) { if (ora[0] <= n) delete x.usi[id]; else x.usi[id] = [ora[0] - n, Math.max(u, ora[1])]; } }
      for (const id of sporchi) if (x.elenco.find((s) => s.id === id)?.dati_quando === c.elenco.find((s) => s.id === id)?.dati_quando) delete x.sporchi[id];
      accogli(x, d, fatte);
    });
    prendi(d); disegna();
    return true;
  }
  function accogli(x, d, fatte = new Set()) {
    if (!Array.isArray(d?.elenco)) return;
    const attese = new Set(x.coda.map((o) => o.id));
    const nuovo = d.elenco.map((s) => {
      const qui = x.elenco.find((y) => y.id === s.id) || {};
      const dati = s.dati && !x.sporchi[s.id] ? s.dati : qui.dati;
      const mio = attese.has(s.id) ? { stato: qui.stato ?? s.stato, fissa: qui.fissa } : {};  // toccata mentre si parlava con il PC
      return { ...s, html: s.html ?? qui.html, dati, dati_quando: Math.max(qui.dati_quando || 0, s.dati_quando || 0), ...mio };
    });
    x.elenco = [...nuovo, ...x.elenco.filter((s) => s.nuova && !fatte.has(s.id) && !nuovo.some((y) => y.id === s.id))];
    if (d.modo && !x.coda.some((o) => o.azione === 'modo')) x.modo = d.modo;
  }
  function prendi(d) {
    if (!lavoro?.qui) lavoro = d.lavoro || null;
    inCoda = d.in_coda || [];
    if (d.passi && !lavoro?.qui) passi = d.passi;
  }
  async function alPc(dati, attesa = 90000) {
    const r = await conTempo('/api/telefono/app', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...dati,
      versioni: Object.fromEntries(casa.elenco.filter((s) => s.html).map((s) => [s.id, s.versione])), dati_quando: Object.fromEntries(casa.elenco.map((s) => [s.id, s.dati_quando || 0])) }) }, attesa);
    if (r.status === 404 || r.status === 405) { vecchioPc = true; throw new Error('la Morgana del PC va riavviata per avere questa novità'); }
    const d = await r.json();
    if (d.errore) throw new Error(d.errore);
    cambia((x) => accogli(x, d)); prendi(d);
    return d;
  }
  const conIlPc = () => collegata && !SOLO && !vecchioPc;

  // --- Costruirne una ------------------------------------------------------------------------------------------------------
  async function costruisci(richiesta, da) {
    if (String(foglioAperto) !== 'su-misura') foglio();
    if (lavoro) { dico(`Sto già preparando «${lavoro.nome}»: finisco quella e poi faccio questa.`); return; }
    dico('');
    try {
      if (conIlPc() && !da?.nuova) { await alPc(da ? { azione: 'cambia', id: da.id, richiesta } : { azione: 'crea', richiesta }, 15000); disegna(); return; }
      if (!da && !SOLO && DA_PC.test(richiesta)) { const t = perIlPc(richiesta); dico(`${t[0].toUpperCase()}${t.slice(1)}.`); return; }
      if (!puoPensareDaSola()) { dico(SOLO ? 'Per costruirla mi servono le chiavi gratuite: ☰ → Impostazioni → Nome e chiavi.' : 'Per costruirla mi serve il PC acceso con Morgana.'); return; }
      await costruisciQui(richiesta, da);
    } catch (e) { if (!lavoro?.qui) lavoro = null; dico(`${frase(e).replace(/^./, (x) => x.toUpperCase()).replace(/\.$/, '')}.`); }
  }
  async function ferma() {
    fermato = true;
    if (lavoro?.qui) { lavoro = null; dico('Mi sono fermata: non ho cambiato niente.'); return; }
    try { await alPc({ azione: 'ferma' }, 12000); lavoro = null; dico('Mi sono fermata: non ho cambiato niente.'); } catch (e) { dico(`${frase(e)}.`); }
  }
  const oggetto = (t) => { try { return JSON.parse((String(t).match(/\{[\s\S]*\}/) || ['{}'])[0]); } catch { return {}; } };
  const soloHtml = (t) => ((String(t).match(/```(?:html)?\s*\n([\s\S]*?)```/) || [])[1] || String(t))
    .replace(/<!doctype[^>]*>|<\/?(html|head|body)\b[^>]*>|<meta\b[^>]*>|<title>[\s\S]*?<\/title>/gi, '').trim();
  const chiediLungo = async (messaggi, massimo) => (await chiediCervello(messaggi, { massimo, ragiona: true })).messaggio.content;
  // un account, le pagine di internet, un avviso ad app chiusa: non sono cose da scheda dell'app. Le impara la Morgana del PC, appena c'è
  const DA_PC = /\b(account|steam|epic games|wish ?list|lista dei desideri|social|instagram|facebook|tik ?tok|twitter)\b|gioch?i? (gratis|gratuit)|\b(avvis|avvert)(ami|armi|ermi|imi)\b.{0,60}\b(se|quando|appena)\b/i;
  function perIlPc(richiesta) {
    registra({ tipo: 'impara', richiesta: String(richiesta).slice(0, 600) });
    return 'questa la può fare Morgana sul computer, non l\'app da sola. Me la sono segnata: appena il PC è acceso la imparo lì e ti scrivo';
  }
  async function costruisciQui(richiesta, da) {
    await materiale();
    const no = vietato(richiesta);
    if (no) throw new Error(`questa non la faccio: ${no}`);
    fermato = false; passi = PASSI;
    lavoro = { nome: da?.nome || 'Una novità', icona: da?.icona || '🧩', passo: 1, sotto: '', qui: true };
    const mio = lavoro, passo = (n, sotto = '') => { if (fermato || lavoro !== mio) throw new Error('mi sono fermata'); mio.passo = n; mio.sotto = sotto; disegna(); };
    try {
      passo(1);
      let p = da && { ...da }, chiesto;
      if (da) chiesto = `Questa è la funzione «${da.nome}» che c'è già:\n\`\`\`html\n${da.html}\n\`\`\`\nCambiala così: «${richiesta}». Il resto lascialo com'è e continua a leggere i dati già salvati. Riscrivila intera.`;
      else {
        p = oggetto(await chiediLungo([{ role: 'user', content: consegna('progetto', { richiesta }) }], 1500));
        if (p.si_puo === false && p.per_il_pc === true && !SOLO) throw new Error(perIlPc(richiesta));
        if (p.si_puo === false) throw new Error(String(p.perche || 'questa cosa non la posso costruire da sola').slice(0, 200));
        if (!p.nome) throw new Error('non sono riuscita a progettarla: riprova spiegandomi meglio cosa vuoi vedere');
        chiesto = `L'utente ha chiesto: «${richiesta}»\nNome: ${p.nome}.\nProgetto:\n${p.progetto || ''}`;
      }
      const alta = Math.min(560, Math.max(160, Number(p.alta) || 320));
      mio.nome = String(p.nome).slice(0, 32); mio.icona = String(p.icona || '🧩').slice(0, 4);
      const sistema = { role: 'system', content: consegna('regole', { alta }) };
      let messaggi = [sistema, { role: 'user', content: `${chiesto}\nRispondi solo con il frammento, in un blocco \`\`\`html.` }], html = '', prove = [];
      for (let giro = 0; giro < 3; giro++) {
        passo(2, giro ? 'sistemo quello che non andava' : String(p.descrizione || ''));
        html = soloHtml(await chiediLungo(messaggi, 7000));
        if (html.length < 60) throw new Error('il cervello online non mi ha dato niente di buono: riprova tra poco');
        passo(3, 'la apro e la tocco tutta');
        prove = await provaQui(html, alta);
        const rotte = prove.filter((x) => !x.ok);
        if (!rotte.length) break;
        if (giro === 2) throw new Error(`l'ho scritta ma non supera le prove («${rotte[0].cosa}»): non te la metto. Se me la spieghi in un altro modo ci riprovo`);
        messaggi = [sistema, messaggi[1], { role: 'assistant', content: `\`\`\`html\n${html}\n\`\`\`` },
          { role: 'user', content: `Provata: queste cose non vanno.\n${rotte.map((x) => `- ${x.cosa}: ${x.perche}`).join('\n')}\nRiscrivi il frammento intero corretto.` }];
      }
      passo(3, 'la rileggo per trovare errori');
      try {  // uno sguardo fresco: la versione corretta vale solo se passa le stesse prove
        const r = oggetto(await chiediLungo([{ role: 'user', content: consegna('rilettura', { richiesta, codice: html }) }], 2000));
        if (r.a_posto === false && r.difetti?.length) {
          const nuovo = soloHtml(await chiediLungo([sistema, { role: 'user', content: `L'utente ha chiesto: «${richiesta}»\n\`\`\`html\n${html}\n\`\`\`\nRileggendola ho trovato questi difetti:\n${r.difetti.slice(0, 6).map((x) => `- ${String(x).slice(0, 240)}`).join('\n')}\nCorreggili e riscrivi il frammento intero, in un blocco \`\`\`html.` }], 7000));
          const p2 = nuovo.length > 60 ? await provaQui(nuovo, alta) : [{ ok: false }];
          if (p2.every((x) => x.ok)) { html = nuovo; prove = p2; }
        }
      } catch (e) { if (!(e instanceof SenzaCervello)) throw e; }
      passo(3);
      const id = `t_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
      cambia((c) => {
        c.elenco = [{ id, nome: mio.nome, icona: mio.icona, tipo: 'scheda', descrizione: String(p.descrizione || '').slice(0, 200), richiesta: richiesta.slice(0, 300), alta, html, prove, stato: 'pronta',
          creata: Date.now() / 1000, versione: Math.floor(Date.now() / 1000), sostituisce: da?.id || '', dati: {}, nuova: true },
        ...c.elenco.filter((s) => s.stato !== 'pronta' || !s.nuova)];
      });
      lavoro = null; dico(`«${mio.nome}» è pronta: provala qui sotto e dimmi se la metto.`);
    } finally { if (lavoro === mio) lavoro = null; disegna(); }
  }
  // Le prove che può fare il telefono: si apre, sta nello spazio, si tocca tutta senza rompersi, ritrova i suoi dati
  async function provaQui(html, alta) {
    const esiti = [], segna = (cosa, ok, perche = '') => { esiti.push({ cosa, ok: !!ok, perche: ok ? '' : String(perche).slice(0, 300) }); return ok; };
    segna('È leggera', new Blob([html]).size <= MASSIMO_HTML, 'il file è troppo grande');
    const m = new RegExp(regole.fuori, 'i').exec(html);
    if (!segna('Non prova a uscire dal suo recinto', !m, m && `usa «${m[0].trim().slice(0, 60)}», che qui è vietato: niente rete, niente altri file, per salvare c'è solo morgana.salva()`)) return esiti;
    const posto = document.createElement('div'); posto.className = 'banco'; posto.setAttribute('aria-hidden', 'true');
    ($('#agg-lavoro .cantiere') || document.body).appendChild(posto);
    const aperta = async (dati) => {
      const x = { errori: [], vietati: [] }, f = quadro(html, dati, alta, '_prova');
      posto.replaceChildren(f);
      ascoltatori.set(f, (d) => { if (d.fai === 'errore') x.errori.push(d.testo); else if (d.fai === 'vietato') x.vietati.push(d.testo); else if (d.fai === 'salva') x.salvati = d.dati; else x[d.fai] = d; });
      const aspetta = async (cosa, ms) => { const fine = Date.now() + ms; while (!x[cosa] && Date.now() < fine && f.isConnected) await dormi(80); return x[cosa]; };
      await aspetta('pronta', 6000); await dormi(500);
      return { x, f, aspetta, manda: (d) => f.contentWindow?.postMessage(d, '*') };
    };
    try {
      const a = await aperta({});
      if (!segna('Si apre senza errori', a.x.pronta && !a.x.errori.length, a.x.errori.slice(0, 3).join('; ') || 'la pagina non finisce di caricarsi')) return esiti;
      a.manda({ esame: 1, tocco: 38 });
      const e = await a.aspetta('esame', 5000) || {};
      segna('Si vede davvero', (e.testo || '').length > 2 && e.pezzi > 2, 'sullo schermo non compare quasi niente');
      segna('Il contenuto sta tutto nel riquadro', (e.largo ?? 9) <= 2 && (e.alto ?? 9) <= 4, `esce di ${Math.max(0, e.largo || 0)} px di lato e ${Math.max(0, e.alto || 0)} px sotto (è alta ${alta})`);
      segna('I tasti si leggono e si toccano', !e.muti && !e.piccoli, `${e.muti || 0} senza nome (serve aria-label), ${e.piccoli || 0} più piccoli di 38 px`);
      a.manda({ tocca: 1 }); await a.aspetta('toccata', 4000); await dormi(400);
      segna('Si usa senza errori', !a.x.errori.length, a.x.errori.slice(0, 3).join('; '));
      segna('Non chiede niente a internet', !a.x.vietati.length, a.x.vietati.slice(0, 3).join('; '));
      const b = await aperta(a.x.salvati || {});
      segna('Riaperta, ritrova i suoi dati', b.x.pronta && !b.x.errori.length, b.x.errori.slice(0, 3).join('; '));
    } finally { posto.querySelectorAll('iframe').forEach((f) => ascoltatori.delete(f)); posto.remove(); }
    return esiti;
  }

  // --- Le idee -------------------------------------------------------------------------------------------------------------
  const VUOTE = new Set('che chi cosa cose come quando dove quale quali per con una uno gli del della dei delle dal dalla nel nella sul sulla mio mia miei mie sono hai mi ti ci dimmi dirmi dici dice fammi puoi potresti vorrei voglio morgana favore adesso ora poi anche'.split(' '));
  const NIENTE_TASTO = /^(?:s[iì]|no|ok(?:ay)?|va bene|grazie|ciao|basta|stop|annulla|riprova|procedi|aspetta|perfetto|bene|buon\w+|approva|rifiuta)\b.{0,16}$|\b(?:cancell|elimin|scrivi a|scrivigli|manda|invia|rispondi a|paga|compra|ordina|bonific|password|codice|pin)\w*/i;
  const GIA = /\b(?:meteo|che tempo fa|notizie|torcia|parchegg\w*|che ore sono|che giorno e|cosa sai di me|chi mi ha scritto|ricordami|promemoria|timer|sveglia|buongiorno|(?:cosa|cos) ho (?:in programma|da fare|domani|oggi)|(?:i miei )?impegni|aggiorna\w*)\b/i;
  const parole = (t) => (semplice(t).match(/[a-z0-9]+/g) || []).filter((p) => p.length > 2 && !VUOTE.has(p));
  const etichetta = (t) => { let e = ''; for (const p of (String(t).match(/[\p{L}\p{N}]+/gu) || []).filter((x) => x.length > 2 && !VUOTE.has(semplice(x)))) { if (`${e} ${p}`.length > 18) break; e = `${e} ${p}`.trim(); } e ||= String(t).slice(0, 18).trim(); return e[0].toUpperCase() + e.slice(1); };
  function chieste() {
    const gruppi = new Map(), da = Date.now() - 30 * GIORNO;
    for (const s of leggiL('archivio_chat', [])) {
      const t = String(s.d || '').replace(/\s+/g, ' ').trim(), quando = Number(s.t) > 1e11 ? Number(s.t) : Number(s.t) * 1000, chiave = [...new Set(parole(t))].sort().join(' ');
      if (!chiave || quando < da || t.length < 6 || t.length > 120 || t.split(' ').length > 14) continue;
      const g = gruppi.get(chiave) || { frase: t, volte: 0, giorni: new Set(), ultima: 0 };
      g.volte++; g.giorni.add(new Date(quando).toDateString()); g.ultima = Math.max(g.ultima, quando); gruppi.set(chiave, g);
    }
    return [...gruppi.values()].sort((a, b) => b.volte - a.volte);
  }
  const gia_no = (t) => { const p = new Set(parole(t)); return casa.rifiutate.some((r) => { const q = parole(r), n = q.filter((x) => p.has(x)).length; return q.length && n >= Math.max(1, Math.min(p.size, q.length) * 0.7); }); };
  async function ideaQui(chiesta) {  // le stesse idee del PC (app_su_misura.py: trova_idea), da sole sul telefono
    await materiale();
    const messi = new Set(casa.elenco.map((s) => semplice(s.frase || ''))), elenco = chieste();
    const g = elenco.find((x) => x.volte >= 4 && x.giorni.size >= 3 && Date.now() - x.ultima < 12 * GIORNO && !messi.has(semplice(x.frase)) && !NIENTE_TASTO.test(x.frase) && !GIA.test(semplice(x.frase)) && !vietato(x.frase) && !gia_no(x.frase));
    if (g) return { tipo: 'tasto', titolo: etichetta(g.frase), icona: '⚡', frase: g.frase[0].toUpperCase() + g.frase.slice(1), perche: `perché in un mese me l'hai chiesto ${g.volte} volte` };
    const fatti = (memoria.fatti || []).map((f) => (typeof f === 'string' ? f : f.testo)).filter(Boolean).slice(-25);
    if (!puoPensareDaSola() || (!fatti.length && elenco.length < 6)) return null;
    const p = oggetto(await chiediLungo([{ role: 'user', content: consegna('pensa', { chi_e: [memoria.profilo, ...fatti].filter(Boolean).join('; ').slice(0, 2500) || 'non lo so ancora', progetti: '-', gusti: '-',
      chieste: elenco.slice(0, 25).map((x) => `«${x.frase}» (${x.volte})`).join('; ') || 'ancora niente', aggiunte: casa.elenco.map((s) => s.nome).join('; ') || 'nessuna', capacita: 'nessuna', rifiutate: casa.rifiutate.slice(-14).join('; ') || 'nessuna' }) }], 2000));
    if (p.idea === false || !['tasto', 'scheda'].includes(p.tipo) || !(p.tipo === 'tasto' ? p.frase : p.richiesta) || (Number(p.forza) || 0) < (chiesta ? 6 : 7)) return null;
    if (vietato(p.titolo, p.frase, p.richiesta) || (p.tipo === 'tasto' && NIENTE_TASTO.test(p.frase)) || gia_no(`${p.titolo} ${p.frase || p.richiesta}`)) return null;
    return { tipo: p.tipo, titolo: String(p.titolo || 'Una funzione nuova').slice(0, 40), icona: String(p.icona || '⚡').slice(0, 4), frase: String(p.frase || '').slice(0, 200), richiesta: String(p.richiesta || '').slice(0, 900), perche: String(p.perche || '').replace(/\.$/, '').slice(0, 240) };
  }
  const domandaPer = (i) => (i.tipo === 'tasto' ? `Ti metto un tasto per «${i.frase.replace(/[?.! ]+$/, '')}», ${i.perche}? Così basta un tocco.` : `Potrei aggiungere all'app «${i.titolo}», ${i.perche}. La preparo?`);
  async function consiglia(piano = false) {  // piano: se non c'è niente di utile non lo dice
    if (chiedendo || lavoro) return;
    chiedendo = true; idea = null; salvaL('idea_guardata', Date.now()); disegna();
    try {
      const d = conIlPc() ? await alPc({ azione: 'consiglia' }, 120000) : null;
      const i = d ? d.idea : await ideaQui(!piano);
      idea = i ? { ...i, domanda: (i.domanda || domandaPer(i)).replace(/^📱 /, ''), pc: !!d } : piano ? null : { no: true, domanda: d?.testo || 'Per adesso l\'app ti va bene così: quando noto qualcosa di utile te lo propongo.' };
    } catch (e) {
      idea = piano ? null : { no: true, domanda: e instanceof SenzaCervello ? 'Per pensarci mi serve un cervello online e adesso sono tutti occupati: riprova tra qualche minuto.' : `Non ci sono riuscita: ${frase(e)}.` };
    }
    chiedendo = false; disegna();
  }
  async function rispondiIdea(si) {
    const i = idea; idea = null; disegna();
    if (!i || i.no) return;
    const { domanda, pc, casa: daCasa, no, ...pulita } = i;
    if (pc && conIlPc()) {
      try { const d = await alPc({ azione: 'idea', si, idea: pulita }); dico(d.testo || ''); } catch (e) { idea = i; dico(`${frase(e)}.`); }
      return;
    }
    if (!si) { cambia((c) => { c.rifiutate = [...c.rifiutate, `${i.titolo}: ${i.frase || i.richiesta}`.slice(0, 200)].slice(-40); }); if (!SOLO) ordina({ azione: 'rifiutata', idea: pulita }); dico('Va bene, non te la ripropongo.'); return; }
    if (i.tipo === 'tasto') metti(pulita); else costruisci(i.richiesta);
  }
  async function metti(i, id = '') {  // un tasto: è pronto subito
    await materiale();
    const f = String(i.frase || '').replace(/\s+/g, ' ').trim().slice(0, 200), no = f.length < 2 ? 'non so cosa mi deve chiedere' : vietato(f);
    if (no) { dico(`Questo non lo metto: ${no}.`); return ''; }
    const gia = sua(id) || casa.elenco.find((s) => s.tipo === 'tasto' && semplice(s.frase) === semplice(f));
    if (!gia && accese().length >= MASSIME) { dico('Ne hai già tante: togline qualcuna prima.'); return ''; }
    const nome = String(i.titolo || gia?.nome || etichetta(f)).slice(0, 24);
    if (conIlPc()) {
      if (gia && semplice(gia.frase) !== semplice(f)) ordina({ id: gia.id, azione: 'butta' });
      try { await sincronizzaApp(); await alPc({ azione: 'tasto', frase: f, nome }); dico(`Fatto: c'è il tasto «${nome}».`); return nome; } catch (e) { dico(`${frase(e)}.`); if (!vecchioPc) return ''; }
    }
    cambia((c) => {
      const x = c.elenco.find((s) => s.id === gia?.id), t = { nome, icona: i.icona || gia?.icona || '⚡', tipo: 'tasto', frase: f, descrizione: `Mi chiede: «${f}»`, stato: 'installata', motivo: i.perche || '' };
      if (x && x.nuova) Object.assign(x, t);
      else {
        if (x) { c.elenco = c.elenco.filter((s) => s !== x); c.coda.push({ id: x.id, azione: 'butta', n: Math.random().toString(36).slice(2, 10) }); }
        c.elenco = [{ id: `t_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`, ...t, creata: Date.now() / 1000, versione: Math.floor(Date.now() / 1000), nuova: true }, ...c.elenco];
      }
    });
    presto(); dico(`Fatto: c'è il tasto «${nome}».`);
    return nome;
  }
  // senza PC: ogni due giorni guarda da sola se all'app manca qualcosa, e lo propone nella Home
  async function iniziativaQui() {
    const ora = new Date().getHours();
    if (conIlPc() || !(SOLO || !collegata) || modo === 'piccola' || casa.modo === 'no' || lavoro || idea || ora < 9 || ora >= 22 || !puoPensareDaSola()) return;
    if (Date.now() - leggiL('idea_guardata', 0) < 2 * GIORNO || document.body.classList.contains('ha-messaggi')) return;
    salvaL('idea_guardata', Date.now());
    try {
      const i = await ideaQui(false);
      if (!i) return;
      if (casa.modo === 'si') { if (i.tipo === 'tasto') { if (await metti(i)) avvisoDiServizio(`📱 Ti ho messo il tasto «${i.titolo}» ${i.perche}. Se non ti serve, si toglie da ☰ → Aggiorna Morgana.`); return; } }
      idea = { ...i, domanda: domandaPer(i), casa: true }; disegna();
    } catch { /* cervelli occupati: ci ripensa un'altra volta */ }
  }

  // --- A voce o scrivendo, senza PC --------------------------------------------------------------------------------------------
  const AGGIORNA = /^\s*(?:(?:ehi|hey|ok)\s+)?(?:morgana[\s,]+)?(?:aggiornati|aggiorna (?:l['’ ]?\s*app\w*|morgana|te stessa|il programma)(?: (?:del|sul) telefono)?|(?:controlla|cerca|guarda)(?: se (?:ci sono|c['’è ]+))?(?: gli| degli| un)? aggiornament[oi]|(?:c['’]\s?[eè]|ci sono)(?: un| degli)? aggiornament[oi](?: (?:dell['’ ]\s*app|di morgana))?)\s*(?:adesso|ora|subito|per favore)?\s*[?.!]*\s*$/i;
  async function strumento(a) {  // lo strumento «app» del telefono da solo
    const cosa = a.azione, r = String(a.richiesta || '').trim();
    if (cosa === 'aggiorna') { foglio(); aggiornaOra(); return 'Sto controllando gli aggiornamenti: il risultato è nel foglio che ho aperto.'; }
    if (cosa === 'elenca') { foglio(); return accese().length ? `Nell'app ho aggiunto: ${accese().map((s) => s.nome).join(', ')}.` : 'Nell\'app non ho ancora aggiunto niente di suo.'; }
    if (cosa === 'togli') {
      const q = parole(a.nome || r), s = accese().find((x) => q.some((p) => semplice(`${x.nome} ${x.frase || ''}`).includes(p)));
      if (!s) return 'Non trovo quella funzione nell\'app: chiedi quale.';
      fai(s.id, 'togli'); return `Tolta «${s.nome}» dall'app.`;
    }
    if (cosa === 'tasto') { const n = await metti({ frase: r, titolo: a.nome }); return n ? `Fatto: nell'app c'è il tasto «${n}».` : detto.testo; }
    if (cosa === 'consiglia') { foglio(); consiglia(); return 'Ci sto pensando: la proposta compare nel foglio che ho aperto. NON inventare tu un\'idea.'; }
    if (r && !SOLO && !conIlPc() && DA_PC.test(r)) { const t = perIlPc(r); return `${t[0].toUpperCase()}${t.slice(1)}. Dillo così, senza promettere altro.`; }
    if (r) { costruisci(r); return 'Ho cominciato a prepararla (un paio di minuti): la scrivo e la provo, poi chiedo se metterla. NON dire che è già pronta.'; }
    return 'Chiedi cosa vuole aggiungere all\'app.';
  }

  window.suMisura = {
    capisci(testo) { if (!AGGIORNA.test(testo) || modo === 'piccola') return ''; foglio(); aggiornaOra(); return 'Controllo subito se c\'è qualcosa di nuovo.'; },
    foglio, strumento, dallApp, sincronizza: sincronizzaApp, provaQui, costruisci,
    dalPc(d) { if (!lavoro?.qui) lavoro = d.lavoro || null; if (!d.lavoro) sincronizzaApp(); else disegna(); },
  };
  home();
  if (modo !== 'piccola' && versione()) {  // la prima volta dopo un aggiornamento: lo dice
    const prima = leggiL('versione_vista', '');
    if (prima && prima !== versione()) setTimeout(() => avvisoDiServizio(`✨ L'app è aggiornata: adesso è la ${versione()}.`), 2500);
    salvaL('versione_vista', versione());
  }
  setTimeout(() => { sincronizzaApp(); iniziativaQui(); }, 15000);
  setTimeout(nuovaVersione, 60000);
  setInterval(() => { if (!document.hidden) { nuovaVersione(); iniziativaQui(); } }, 30 * 60000);
})();

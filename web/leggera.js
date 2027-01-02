// L'app leggera: le parti del telefono che non si usano stanno a riposo. Non si caricano, non hanno tasti, e tornano con un tocco
// (☰ → 💤 A riposo) o a voce («rimetti la Plancia»). Quello che c'era dentro resta sul telefono, e chi una parte la usa già se la
// tiene: lo dicono i suoi dati, non una scelta fatta per tutti. Le scorciatoie della prima schermata sono le più usate qui.
(() => {
  const GIORNI = 30, QUANTE = 5;
  const q = (s) => document.querySelector(s), piccola = document.body.dataset.modo === 'piccola';
  const app = () => (window.MorganaApp && window.__morganaChiave ? window.MorganaApp : null);
  const chiave = () => window.__morganaChiave;
  let mio = { scelte: {}, no: {}, uso: {}, ...leggiL('leggera', {}) };
  const segna = (f) => { mio = { scelte: {}, no: {}, uso: {}, ...leggiL('leggera', {}) }; f(mio); salvaL('leggera', mio); };  // (l'altra pagina dell'app può averla cambiata)

  // --- Un pezzo della pagina che si carica solo quando serve -----------------------------------------------------------
  const presi = {};
  window.caricaPezzo = (...file) => Promise.all(file.map((f) => (presi[f] ||= new Promise((si, no) => {
    const e = f.endsWith('.css') ? Object.assign(document.createElement('link'), { rel: 'stylesheet', href: f }) : Object.assign(document.createElement('script'), { src: f, async: false });
    e.onload = si; e.onerror = () => { delete presi[f]; e.remove(); no(new Error(f)); };
    document.head.appendChild(e);
  }))));

  // --- La Plancia si usa? Lo dicono i suoi dati: qualcosa dell'ultimo mese, o una delle cose che lavorano da sole ---------
  function planciaUsata() {
    if (new URLSearchParams(location.search).get('casa') === '1') return true;
    let d = null;
    try { d = JSON.parse(app()?.planciaDati?.(chiave()) || localStorage.getItem('morgana_plancia') || 'null'); } catch { /* rovinati */ }
    try { if (JSON.parse(app()?.statoPlancia?.(chiave()) || '{}').casa) return true; } catch { /* app vecchia */ }
    if (!d || typeof d !== 'object') return false;
    if (d.sempre || d.guardiano?.attivo || d.regola?.attiva) return true;
    const da = Date.now() - GIORNI * 86400000, x = new Date(da), giorno = `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, '0')}-${String(x.getDate()).padStart(2, '0')}`;
    return (d.compiti || []).some((c) => c.creato > da || c.fattoIl > da || (!c.fatto && c.giorno >= giorno))
      || (d.soldi || []).some((s) => s.quando > da)
      || Object.entries(d.piano || {}).some(([g, p]) => g >= giorno && p?.length)
      || (d.abitudini || []).some((a) => Object.keys(a.valori || {}).some((g) => g >= giorno));
  }

  const FUNZIONI = {
    plancia: {
      e: '🛰️', nome: 'Plancia', cosa: 'compiti, abitudini, spese, piano della giornata e guardiano dei video brevi', detta: /\bplancia\b/i,
      serve: /\bho (?:speso|incassato|guadagnato) (?:circa )?\d|\bquanto ho speso\b|\bho (?:bevuto|fumato) (?:un[oa']?|due|tre|quattro|cinque|\d+)\b|\ble mie abitudini\b|\bregola del mattino\b|\bguardiano dei video\b/i,
      usata: planciaUsata, accendi: () => window.caricaPezzo('/static/plancia.js'), dopo: (t) => window.plancia?.capisci?.(t) || '',
      apri: () => window.plancia?.apri?.(),
      spegni: () => { window.plancia?.spegni?.(); delete presi['/static/plancia.js']; },
    },
    diario: {
      e: '📓', nome: 'Il diario delle due Morgane', cosa: 'quello che si sono dette la Morgana del telefono e quella del PC', detta: /\bdiario\b.{0,20}\bmorgan[ae]\b/i,
      soloPc: true, usata: () => false, apri: () => mostraDiario(),
    },
  };
  const ceQui = (id) => !(SOLO && FUNZIONI[id].soloPc);
  const sveglia = (id) => mio.scelte[id] ?? FUNZIONI[id].usata();

  async function rimetti(id, detto = '') {
    const f = FUNZIONI[id];
    segna((m) => { m.scelte[id] = true; delete m.no[id]; });
    try { await f.accendi?.(); } catch { segna((m) => { delete m.scelte[id]; }); aggiungi('avviso', `Non riesco a riaccendere «${f.nome}»: riprova quando c'è internet.`); mostra(); return; }
    mostra();
    const r = detto && f.dopo ? f.dopo(detto) : '';
    if (r) { mostraRisposta({ testo: r }); parlaSola(r); }
  }
  function mettiVia(id) { segna((m) => { m.scelte[id] = false; }); FUNZIONI[id].spegni?.(); mostra(); }

  // --- A voce o scritto ------------------------------------------------------------------------------------------------
  const RIMETTI = /\b(?:rimetti(?:mi)?|riattiva|riaccendi|risveglia|ridammi|rivoglio|voglio|attiva|accendi)\b/i, APRI = /\b(?:apri(?:mi)?|mostra(?:mi)?|fammi vedere|usa)\b/i;
  const VIA = /\b(?:metti(?:la|lo)? (?:via|a riposo)|togli|leva|nascondi|disattiva|spegni|rimuovi|elimina|non (?:mi serve|uso|voglio))\b/i;
  const SI = /^\s*(?:s[iì]|ok(?:ay)?|va bene|certo|dai|d['’]accordo|rimettil[ao]|riaccendil[ao])(?![\wàèéìòù])/i, NO = /^\s*(?:no(?![\wàèéìòù])|lascia|non serve)/i;
  let attesa = null;
  function capisci(testo) {  // → la risposta, o '' se non parla di queste parti
    const t = String(testo || ''), a = attesa;
    attesa = null;
    if (a && Date.now() - a.quando < 120000) {
      if (SI.test(t)) { rimetti(a.id, a.testo); return `Fatto: «${FUNZIONI[a.id].nome}» è tornata.`; }
      if (NO.test(t)) { segna((m) => { m.no[a.id] = Date.now(); }); return 'Va bene, resta a riposo.'; }
    }
    if (/\?\s*$/.test(t) && !APRI.test(t)) return '';
    for (const [id, f] of Object.entries(FUNZIONI)) {
      if (!ceQui(id)) continue;
      const su = sveglia(id);
      if (f.detta.test(t)) {
        if (VIA.test(t)) { if (!su) return `«${f.nome}» è già a riposo.`; mettiVia(id); return `Ho messo a riposo «${f.nome}». Quello che c'era dentro resta: se la rivuoi, dimmi «rimetti ${id === 'plancia' ? 'la Plancia' : 'il diario delle due Morgane'}».`; }
        if (!su && (RIMETTI.test(t) || (APRI.test(t) && f.accendi))) { rimetti(id).then(() => APRI.test(t) && f.apri()); return `Fatto: «${f.nome}» è tornata.`; }
        if (APRI.test(t)) { setTimeout(f.apri, 0); return f.accendi ? 'Eccola.' : 'Eccolo.'; }
      } else if (!su && f.serve?.test(t) && !(Date.now() - (mio.no[id] || 0) < GIORNI * 86400000)) {
        attesa = { id, testo: t, quando: Date.now() };
        return `Questo lo segnavo nella ${f.nome}, che è a riposo perché non la usavi. La rimetto?`;
      }
    }
    return '';
  }

  // --- Il menu: 💤 A riposo ------------------------------------------------------------------------------------------------
  function mostra() {
    const box = q('#riposo-elenco');
    if (!box) return;
    const righe = Object.keys(FUNZIONI).filter(ceQui).map((id) => [id, FUNZIONI[id], sveglia(id)]);
    q('#riposo-quante').textContent = String(righe.filter((r) => !r[2]).length || '');
    box.innerHTML = righe.map(([id, f, su]) => `<div class="riposo"><span class="e">${f.e}</span><span><b>${f.nome}</b><small>${f.cosa}</small></span><button type="button" data-riposo="${id}">${su ? 'Metti via' : 'Rimetti'}</button></div>`).join('');
    const diario = q('#cassetto [data-diario]');
    if (diario) diario.hidden = !sveglia('diario');
  }
  q('#menu-riposo')?.addEventListener('click', (e) => {
    const b = e.target.closest('[data-riposo]');
    if (!b) return;
    if (sveglia(b.dataset.riposo)) mettiVia(b.dataset.riposo); else rimetti(b.dataset.riposo);
  });
  q('#menu')?.addEventListener('click', () => { document.querySelectorAll('#cassetto details').forEach((d) => { d.open = false; }); mostra(); });

  // --- Le scorciatoie della prima schermata: le più usate su questo telefono -------------------------------------------------
  const TASTI = {
    ricordami: [3, /\bricordami|promemoria/i], sveglia: [2.6, /\bsvegli|\btimer\b/i], messaggi: [2.2, /mi ha scritto|messagg|whatsapp/i], pc: [1.8, /\bapriti\b|\bpc\b|\bcomputer\b/i],
    posta: [1.4, /\be-?mail\b|\bmail\b|\bposta\b/i], casa: [1.2, /\bluc[ei]\b|termostat|tapparell|\blampad/i], torcia: [1, /\btorcia\b/i],
    parcheggio: [0.6, /\bparchegg/i], macchina: [0.5, /dov.{0,12}\b(?:macchina|auto)\b|\balla (?:macchina|auto)\b/i],
  };
  const punti = (k) => mio.uso[k] ?? TASTI[k][0];
  function conta(testo, tasto = '') {
    const presi2 = Object.keys(TASTI).filter((k) => k === tasto || (testo && TASTI[k][1].test(testo)));
    if (presi2.length) segna((m) => { for (const k of Object.keys(TASTI)) m.uso[k] = +(((m.uso[k] ?? TASTI[k][0]) * 0.97) + (presi2.includes(k) ? 1 : 0)).toFixed(3); });
  }
  function scorciatoie() {
    const nav = q('#scorciatoie');
    if (!nav || document.body.classList.contains('ha-messaggi')) return;
    const nativa = document.body.classList.contains('app-nativa');
    const ci = (b) => !(SOLO && b.classList.contains('solo-no')) && !(b.classList.contains('solo-app') && !nativa) && !b.classList.contains('non-ce');
    const tasti = [...nav.querySelectorAll('[data-tasto]')].sort((a, b) => punti(b.dataset.tasto) - punti(a.dataset.tasto));
    let posto = 0;
    for (const b of tasti) { nav.appendChild(b); b.classList.toggle('non-ora', !ci(b) || ++posto > QUANTE); }
  }
  q('#scorciatoie')?.addEventListener('click', (e) => { const b = e.target.closest('[data-tasto]'); if (b && !b.dataset.chiedi && !b.dataset.scrivi) conta('', b.dataset.tasto); });

  // --- Avvio ---------------------------------------------------------------------------------------------------------------
  const accendi = () => { for (const [id, f] of Object.entries(FUNZIONI)) if (f.accendi && ceQui(id) && sveglia(id)) f.accendi().catch(() => {}); };
  accendi(); mostra(); scorciatoie();
  addEventListener('morgana-app', () => { accendi(); mostra(); setTimeout(scorciatoie, 0); });  // adesso si vedono anche i dati tenuti dall'app
  new MutationObserver(scorciatoie).observe(document.body, { attributes: true, attributeFilter: ['class'] });
  // a chi l'app l'aveva già: cos'è cambiato, una volta sola
  setTimeout(() => {
    if (piccola || mio.detto) return;
    const via = Object.keys(FUNZIONI).filter((id) => ceQui(id) && !sveglia(id)).map((id) => FUNZIONI[id].nome);
    if (via.length && (memoria.cronologia?.length || memoria.fatti?.length)) avvisoDiServizio(`🪶 L'app adesso è più leggera. A riposo: ${via.join(', ')}. Si riaccendono da ☰ → 💤 A riposo.`);
    segna((m) => { m.detto = 1; });
  }, 4000);

  window.leggera = { capisci, conta, rimetti, mettiVia, sveglia, scorciatoie, funzioni: () => Object.keys(FUNZIONI).filter(ceQui).map((id) => ({ id, nome: FUNZIONI[id].nome, sveglia: sveglia(id) })) };
})();

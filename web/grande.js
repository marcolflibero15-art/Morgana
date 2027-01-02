// La schermata grande (F11): Morgana a tutto schermo, da usare anche dal divano. Lei a figura intera da una parte, dall'altra le
// copertine dei giochi e le sue funzioni in grande; ci si muove con le frecce o con il controller. La finestra la cambia il
// programma (morgana/finestra_pc.py), in un browser normale ci pensa la pagina.
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const pausa = (ms) => new Promise((r) => setTimeout(r, ms));
const disegnato = () => Promise.race([new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))), pausa(300)]);   // (a finestra coperta non si disegna)
const crea = (nome, classe = '', html = '') => { const e = document.createElement(nome); e.className = classe; e.innerHTML = html; return e; };
const tinta = (n) => [...n].reduce((t, c) => (t * 31 + c.charCodeAt(0)) % 360, 7);
const SCRIVE = 'input:not([type=checkbox]):not([type=radio]):not([type=button]):not([type=range]), textarea, [contenteditable=true]';
const SCEGLIBILI = 'button, a[href], input, select, textarea, summary, [tabindex]:not([tabindex="-1"]), [data-analisi]';
const NON_TASTI = new Set(['btn-mic', 'btn-continuo', 'btn-voce', 'btn-giochi']);   // la voce sta in basso, i giochi hanno la loro fila
const QUANTI_GIOCHI = 7;
// i segni sui tasti del controller: quelli di PlayStation se è uno di quelli, se no le lettere
const SEGNI = { lettere: ['A', 'B', 'X', 'Y'], play: ['✕', '○', '□', '△'] };

function quando(ts) {
  if (!ts) return 'mai giocato';
  const giorni = Math.floor((new Date().setHours(24, 0, 0, 0) - ts * 1000) / 86400000);
  return giorni < 1 ? 'giocato oggi' : giorni === 1 ? 'giocato ieri' : giorni < 31 ? `giocato ${giorni} giorni fa` : giorni < 365 ? `giocato ${Math.floor(giorni / 30)} mes${giorni < 60 ? 'e' : 'i'} fa` : 'giocato più di un anno fa';
}
const ore = (m) => (m >= 120 ? `${Math.floor(m / 60)} ore` : m >= 60 ? '1 ora' : m ? `${m} minuti` : '');

// l'elenco dell'ultima volta: le copertine ci sono subito, e intanto si rilegge (ci vuole un secondo)
const subito = () => { try { const l = JSON.parse(localStorage.getItem('gr_giochi')); return Array.isArray(l) && l.length ? l : null; } catch { return null; } };

export function grande({ get, post, nellaFinestra, nome, apriGiochi, pannelloAperto, chiudiPannello, chat, dopo }) {
  const centro = document.querySelector('#centro'), corpo = document.body, casa = crea('section', '', `
    <div class="gr-sfondo" aria-hidden="true"></div>
    <div class="gr-corpo">
      <h1></h1>
      <div class="gr-giochi" hidden><div class="gr-fila" aria-label="I tuoi giochi"></div><p class="gr-detto"></p></div>
      <div class="gr-tasti"><div class="gr-griglia" aria-label="Le mie funzioni"></div><p class="gr-detto"></p></div>
    </div>
    <div class="gr-guida"></div>`);
  casa.id = 'grande'; casa.hidden = true; casa.setAttribute('aria-label', 'Schermata grande');
  const velo = crea('div', '', '<b>MORGANA</b>');
  velo.id = 'gr-velo'; velo.setAttribute('aria-hidden', 'true');
  const $ = (s) => casa.querySelector(s);
  let acceso = false, cambia = false, giochi = subito(), lettiAlle = 0, chatPrima = true, ultimo = null, conTasti = true, controller = '', fermo = 0, cambiata = 0;

  // --- cosa si vede --------------------------------------------------------------------------------------------------------------------
  function disegnaTasti() {
    const voci = [...document.querySelectorAll('#comandi > button')].filter((b) => !b.hidden && !NON_TASTI.has(b.id)).map((b) => {
      const icona = b.querySelector('span')?.textContent || '';
      return { id: b.id, icona, nome: b.textContent.replace(icona, '').trim(), detto: b.title };
    });
    const giochiSi = !document.querySelector('#btn-giochi')?.hidden;
    if (giochiSi && !giochi?.length) voci.push({ id: 'btn-giochi', icona: '🎮', nome: 'Giochi', detto: 'I tuoi giochi e l\'allenatore di partite' });
    voci.unshift({ id: 'chat', icona: '💬', nome: 'Chat', detto: 'La nostra conversazione, qui di lato' });
    const html = voci.map((v) => `<button type="button" data-tasto="${esc(v.id)}" data-detto="${esc(v.detto)}"><span aria-hidden="true">${esc(v.icona)}</span>${esc(v.nome)}</button>`).join('');
    const griglia = $('.gr-griglia');
    if (griglia.dataset.fatta === html) return;
    const qui = casa.contains(document.activeElement) && document.activeElement.dataset.tasto;
    griglia.dataset.fatta = html; griglia.innerHTML = html;
    griglia.style.setProperty('--colonne', voci.length > 10 ? 6 : voci.length > 8 ? 5 : 4);
    if (qui) griglia.querySelector(`[data-tasto="${CSS.escape(qui)}"]`)?.focus();
  }

  const immagine = (g, cosa) => `/api/giochi/immagine/${cosa}/${encodeURIComponent(g.ident)}`;
  function disegnaGiochi() {
    const zona = $('.gr-giochi'), si = !document.querySelector('#btn-giochi')?.hidden && (!giochi || giochi.length);
    zona.hidden = !si;
    if (!si) return;
    if (!giochi) { $('.gr-fila').innerHTML = '<span class="gr-vuoto"></span>'.repeat(6); return; }   // la prima volta in assoluto: il posto delle copertine
    const html = giochi.slice(0, QUANTI_GIOCHI).map((g) => {
      const fatti = [g.aperto ? 'ci stai giocando adesso' : quando(g.ultima), ore(g.minuti), g.note?.[0]].filter(Boolean).join(' · ');
      return `<button type="button" data-gioco="${esc(g.nome)}" data-detto="${esc(`${g.nome}: ${fatti}`)}" ${g.sfondo ? `data-sfondo="${esc(immagine(g, 'sfondo'))}"` : ''} style="--t:${tinta(g.nome)}" aria-label="${esc(g.nome)}">
        ${g.copertina ? `<img src="${esc(immagine(g, 'copertina'))}" alt="" draggable="false">` : `<img class="gr-icona" src="/api/giochi/icona?gioco=${encodeURIComponent(g.nome)}" alt="" draggable="false"><b>${esc(g.nome)}</b>`}${g.aperto ? '<i></i>' : ''}</button>`;
    }).join('') + '<button type="button" class="gr-tutti" data-tasto="btn-giochi" data-detto="Tutti i tuoi giochi, i quaderni e l\'allenatore di partite"><span aria-hidden="true">🎮</span>Tutti</button>';
    const fila = $('.gr-fila');
    if (fila.dataset.fatta === html) return;
    fila.dataset.fatta = html; fila.innerHTML = html;
    fila.querySelectorAll('.gr-icona').forEach((i) => { i.onerror = () => i.remove(); });
  }
  async function leggiGiochi() {
    if (document.querySelector('#btn-giochi')?.hidden || Date.now() - lettiAlle < 60000) return;
    lettiAlle = Date.now();
    try {
      giochi = (await get('/api/giochi')).libreria || [];
      localStorage.setItem('gr_giochi', JSON.stringify(giochi.slice(0, QUANTI_GIOCHI).map(({ nome: n, ident, minuti, ultima, copertina, sfondo }) => ({ nome: n, ident, minuti, ultima, copertina, sfondo }))));
    } catch { giochi = giochi || []; }
    const daSolo = acceso && document.activeElement?.dataset.tasto === 'chat' && !giaMosso;
    disegnaGiochi(); disegnaTasti();
    if (daSolo) { ultimo = null; primo(); }
  }

  function saluto() {
    const o = new Date().getHours(), chi = nome() ? `, ${nome()}` : '';
    $('h1').textContent = `${o < 6 ? 'Ancora in piedi' : o < 13 ? 'Buongiorno' : o < 18 ? 'Buon pomeriggio' : 'Buonasera'}${chi}`;
  }

  function guida() {
    const s = controller ? SEGNI[controller] : null, pannello = pannelloAperto();
    const voci = s ? [['scegli', s[0], 'Scegli'], ['indietro', s[1], 'Indietro'], ['parla', s[2], 'Parla'], ['scrivi', s[3], 'Scrivi'], ['esci', '☰', 'Torna alla finestra']]
      : [['', '← ↑ ↓ →', 'Muoviti'], ['scegli', 'Invio', 'Scegli'], ...(pannello ? [['indietro', 'Esc', 'Indietro']] : [['parla', 'V', 'Parla'], ['scrivi', 'T', 'Scrivi']]), ['esci', 'F11', 'Torna alla finestra']];
    const html = voci.map(([k, tasto, testo]) => `<${k && k !== 'scegli' ? `button type="button" tabindex="-1" data-fai="${k}"` : 'span'}><kbd class="${s ? 'tondo' : ''}">${tasto}</kbd>${testo}</${k && k !== 'scegli' ? 'button' : 'span'}>`).join('');
    const g = $('.gr-guida');
    if (g.dataset.fatta !== html) { g.dataset.fatta = html; g.innerHTML = html; }
  }

  // --- entrare e uscire -----------------------------------------------------------------------------------------------------------------
  const calma = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  let giaMosso = false;
  function vesti(si, subito = false) {
    acceso = si; giaMosso = false;
    if (si) { chatPrima = chat.visibile(); chat.mostra(false); saluto(); disegnaTasti(); disegnaGiochi(); guida(); leggiGiochi(); }
    casa.hidden = !si;
    corpo.classList.toggle('grande', si);
    corpo.classList.toggle('gr-entra', si && !subito && !calma());
    if (!si) { chat.mostra(chatPrima); corpo.classList.remove('gr-mouse', 'gr-fermo'); ultimo = null; } else primo();
    cercaController();
    dopo?.(si);
  }
  /** La finestra e la pagina cambiano insieme, dietro a un velo: non si vede il salto di misura. */
  async function metti(si, { programma = true } = {}) {
    if (cambia || si === acceso) return;
    cambia = true;
    velo.classList.add('su');
    await pausa(calma() ? 0 : 190);
    let ora = si;
    try {
      const misura = new Promise((r) => addEventListener('resize', r, { once: true }));
      const r = programma ? await post('/api/schermo_intero', { si }) : { finestra: false };
      if (r.finestra) ora = r.intero;
      else if (programma && si) await document.documentElement.requestFullscreen?.().catch(() => {});
      else if (programma && document.fullscreenElement === document.documentElement) await document.exitFullscreen().catch(() => {});
      await Promise.race([misura, pausa(450)]);
    } catch { /* il programma non risponde: cambia almeno la pagina */ }
    vesti(ora);
    await disegnato();
    velo.classList.remove('su');
    cambia = false; cambiata = Date.now();
  }
  document.addEventListener('fullscreenchange', () => {   // in un browser si esce anche con Esc
    if (!nellaFinestra && acceso && !document.fullscreenElement && !cambia) metti(false, { programma: false });
  });

  // --- muoversi ---------------------------------------------------------------------------------------------------------------------------
  const visibile = (e) => !e.disabled && !e.closest('[hidden], [inert]') && e.getClientRects().length && (!e.checkVisibility || e.checkVisibility({ visibilityProperty: true, opacityProperty: false }));
  const foglio = () => [...document.querySelectorAll('[role="dialog"], dialog[open]')].filter((e) => visibile(e) && !e.closest('#pannello')).at(-1);
  function dove() {   // dove ci si può muovere adesso: una finestrella, il pannello aperto, o la schermata con la riga per scrivere
    const f = foglio();
    if (f) return [f];
    if (pannelloAperto()) return [document.querySelector('#pannello'), ...(chat.visibile() ? [document.querySelector('#chat')] : [])];
    return [$('.gr-corpo'), document.querySelector('#modulo'), document.querySelector('#didascalia'), document.querySelector('#in-diretta'), ...(chat.visibile() ? [document.querySelector('#chat')] : [])];
  }
  const sceglibili = () => [...new Set(dove().filter(Boolean).flatMap((z) => [...z.querySelectorAll(SCEGLIBILI)]))].filter((e) => visibile(e) && e.tabIndex >= -1 && !(e.tabIndex === -1 && !e.dataset.analisi));
  function primo() {
    const tutti = sceglibili();
    const voluto = ultimo?.isConnected && tutti.includes(ultimo) ? ultimo : pannelloAperto() || foglio()
      ? tutti.find((e) => e.matches('.primario, [autofocus]')) || tutti.find((e) => e.closest('#pannello-corpo') && !e.matches(SCRIVE)) || tutti[0]
      : casa.querySelector('.gr-giochi:not([hidden]) button') || casa.querySelector('.gr-griglia button');
    metteA(voluto, false);
  }
  function metteA(e, dolce = true) {
    if (!e) return;
    if (e.tabIndex < 0) e.tabIndex = 0;
    e.focus({ preventScroll: true });
    e.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: dolce && !calma() ? 'smooth' : 'auto' });
  }
  function muovi(verso) {
    giaMosso = true; usaTasti(true);
    const da = document.activeElement, tutti = sceglibili();
    if (!da || da === corpo || !tutti.includes(da)) { primo(); return; }
    const a = da.getBoundingClientRect(), lungo = verso === 'su' || verso === 'giu', segno = verso === 'giu' || verso === 'destra' ? 1 : -1;
    const lati = (r) => (lungo ? { da: r.top, a: r.bottom, x: r.left, y: r.right } : { da: r.left, a: r.right, x: r.top, y: r.bottom });
    const A = lati(a);
    let scelto = null, meno = Infinity;
    for (const e of tutti) {
      if (e === da || da.contains(e) || e.contains(da)) continue;
      const B = lati(e.getBoundingClientRect());
      const avanti = segno > 0 ? B.da - A.a : A.da - B.a;                                        // quanto è più in là, in quella direzione
      if (avanti < -Math.min(A.a - A.da, B.a - B.da) * .45) continue;
      if (segno > 0 ? (B.da + B.a) <= (A.da + A.a) : (B.da + B.a) >= (A.da + A.a)) continue;
      const fuori = Math.max(0, Math.max(A.x, B.x) - Math.min(A.y, B.y));                        // quanto è di traverso
      if (!lungo && fuori > 0) continue;                                                           // di lato si resta sulla propria riga
      const punti = Math.max(0, avanti) + fuori * 2.2 + Math.abs((A.x + A.y) - (B.x + B.y)) * .12;
      if (punti < meno) { meno = punti; scelto = e; }
    }
    if (scelto) metteA(scelto);
    else if (pannelloAperto()) scorri(lungo ? segno * 160 : 0);
  }
  function scorri(quanto) {
    const z = document.querySelector('#pannello-corpo');
    const giusto = [z, ...z.querySelectorAll('*')].find((e) => e.scrollHeight > e.clientHeight + 4 && /auto|scroll/.test(getComputedStyle(e).overflowY));
    giusto?.scrollBy({ top: quanto, behavior: calma() || Math.abs(quanto) < 60 ? 'auto' : 'smooth' });
  }

  function indietro() {
    if (foglio()) { foglio().querySelector('[data-chiudi], [data-no], .chiudi')?.click(); return true; }
    if (pannelloAperto()) { chiudiPannello(); return true; }
    if (document.activeElement?.matches(SCRIVE)) { primo(); return true; }
    if (chat.visibile()) { chat.mostra(false); primo(); return true; }
    return false;
  }
  const FAI = {
    parla: () => document.querySelector('#btn-mic').click(),
    scrivi: () => { if (pannelloAperto()) chiudiPannello(); document.querySelector('#input').focus(); },
    indietro, esci: () => metti(false),
  };
  function premuto(e) {
    const t = e.dataset;
    if (t.gioco) apriGiochi(t.gioco);
    else if (t.tasto === 'chat') { chat.mostra(!chat.visibile()); if (chat.visibile()) document.querySelector('#input').focus(); }
    else if (t.tasto) document.getElementById(t.tasto)?.click();
    else if (t.fai) FAI[t.fai]?.();
  }
  casa.addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) { if (!b.dataset.fai) ultimo = b; premuto(b); } });
  casa.addEventListener('mouseover', (e) => { const b = e.target.closest('.gr-corpo button'); if (b && !conTasti) { giaMosso = true; b.focus({ preventScroll: true }); } });
  casa.addEventListener('focusin', (e) => {   // sotto ogni fila, due parole su quello scelto; dietro, il mondo del gioco
    const b = e.target.closest('button');
    if (!b?.dataset.detto) return;
    ultimo = b;
    for (const p of casa.querySelectorAll('.gr-detto')) p.textContent = '';
    b.closest('.gr-giochi, .gr-tasti').querySelector('.gr-detto').textContent = b.dataset.detto;
    const s = $('.gr-sfondo');
    s.style.setProperty('--t', b.style.getPropertyValue('--t') || 270);
    s.classList.toggle('su', !!b.dataset.sfondo);
    if (b.dataset.sfondo) s.style.backgroundImage = `url("${b.dataset.sfondo}")`;
  });

  // --- la tastiera ------------------------------------------------------------------------------------------------------------------------
  const VERSI = { ArrowUp: 'su', ArrowDown: 'giu', ArrowLeft: 'sinistra', ArrowRight: 'destra' };
  function f11(e) {
    if (e.key !== 'F11') return false;
    e.preventDefault(); e.stopPropagation();
    if (!e.repeat) altro();
    return true;
  }
  // tenuto premuto, o arrivato sia dalla finestra sia dalla pagina, vale una volta sola
  function altro() { if (Date.now() - cambiata > 700) metti(!acceso); }
  addEventListener('keydown', (e) => {
    if (f11(e) || !acceso || cambia || e.ctrlKey || e.altKey || e.metaKey) return;
    const t = e.target, scrive = t.matches?.(SCRIVE);
    if (VERSI[e.key]) {
      const verso = VERSI[e.key], lato = verso === 'sinistra' || verso === 'destra';
      if (t.matches?.('canvas, video, select, iframe')) return;
      if (scrive && (lato ? t.value : t.value?.includes('\n'))) return;            // dentro un testo le frecce sono del testo
      if (lato && t.matches?.('input[type=range]')) return;
      e.preventDefault(); e.stopPropagation();
      muovi(verso);
    } else if (e.key === 'Escape') {
      if (document.fullscreenElement && document.fullscreenElement !== document.documentElement) return;   // un video a tutto schermo esce da solo
      e.preventDefault(); e.stopPropagation();
      if (!indietro()) metti(false);
    } else if (!scrive && !pannelloAperto() && !foglio() && /^[vt]$/i.test(e.key)) {
      e.preventDefault();
      FAI[e.key.toLowerCase() === 'v' ? 'parla' : 'scrivi']();
    } else if (e.key === 'Enter' && t.dataset?.analisi) t.click();
  }, true);
  // F11 premuto dentro un riquadro (l'ologramma, la sala di montaggio): i suoi tasti non arrivano qui
  document.addEventListener('load', (e) => {
    if (e.target.tagName !== 'IFRAME') return;
    try { e.target.contentWindow.addEventListener('keydown', f11, true); } catch { /* un sito di fuori */ }
  }, true);

  // --- il mouse: la freccia sparisce se sta ferma, e l'anello di scelta torna appena si usano i tasti -----------------------------------------
  function usaTasti(si) { conTasti = si; corpo.classList.toggle('gr-mouse', acceso && !si); if (si) corpo.classList.add('gr-fermo'); }
  addEventListener('mousemove', (e) => {
    if (!acceso || !(e.movementX || e.movementY)) return;
    usaTasti(false); corpo.classList.remove('gr-fermo');
    clearTimeout(fermo); fermo = setTimeout(() => { if (acceso && !pannelloAperto()) corpo.classList.add('gr-fermo'); }, 3000);
  }, { passive: true });

  // --- il controller: letto solo qui dentro, e solo con Morgana davanti (se davanti c'è un gioco, è del gioco) ------------------------------------
  let giro = 0, tasti = {}, zero = {};
  const collegati = () => [...(navigator.getGamepads?.() || [])].filter((g) => g?.connected && g.buttons.length >= 10);
  function cercaController() {
    cancelAnimationFrame(giro);
    const g = collegati()[0];
    controller = g ? (/054c|dualsense|dualshock|playstation|wireless controller/i.test(g.id) ? 'play' : 'lettere') : '';
    if (acceso) guida();
    if (acceso && g) giro = requestAnimationFrame(leggiController);
  }
  function leggiController(ora) {
    if (!acceso) return;
    giro = requestAnimationFrame(leggiController);
    if (!document.hasFocus() || document.hidden || cambia) { tasti = {}; return; }
    for (const g of collegati()) {
      const asse = (i) => { const v = g.axes[i] || 0, k = `${g.index}.${i}`; if (Math.abs(v) < .3) zero[k] = true; return zero[k] && Math.abs(v) > .55 ? Math.sign(v) : 0; };
      const giu = (i) => !!g.buttons[i]?.pressed;
      const voci = { su: giu(12) || asse(1) < 0, giu: giu(13) || asse(1) > 0, sinistra: giu(14) || asse(0) < 0, destra: giu(15) || asse(0) > 0, scegli: giu(0), indietro: giu(1), parla: giu(2), scrivi: giu(3), esci: giu(9) };
      for (const [k, si] of Object.entries(voci)) {
        const chi = `${g.index}.${k}`, freccia = k in { su: 1, giu: 1, sinistra: 1, destra: 1 };
        if (!si) { delete tasti[chi]; continue; }
        if (tasti[chi] && !(freccia && ora > tasti[chi])) continue;
        tasti[chi] = ora + (tasti[chi] ? 120 : 380);                              // tenuta giù, la freccia si ripete
        usaTasti(true);
        if (freccia) muovi(k);
        else if (k === 'scegli') { const e = document.activeElement; if (!e || e === corpo) primo(); else if (!e.matches(SCRIVE)) e.click(); }
        else FAI[k]();
      }
      const v = g.axes[3] || 0;
      if (Math.abs(v) < .3) zero[`${g.index}.3`] = true;
      else if (zero[`${g.index}.3`] && pannelloAperto()) scorri(v * 22);
    }
  }
  addEventListener('gamepadconnected', cercaController);
  addEventListener('gamepaddisconnected', cercaController);

  // --- il resto della pagina ------------------------------------------------------------------------------------------------------------------
  centro.append(casa); corpo.append(velo);
  let aperto = pannelloAperto();
  new MutationObserver(async () => {   // un pannello si apre: ci si va dentro; si chiude: si torna sul tasto di prima
    if (aperto === pannelloAperto()) return;
    aperto = !aperto;
    if (!acceso) return;
    guida();
    if (!aperto) { saluto(); disegnaTasti(); leggiGiochi(); primo(); return; }
    if (!conTasti) return;
    let messo = null;
    for (let i = 0; i < 20 && acceso && pannelloAperto(); i++) {   // il contenuto può arrivare dopo: il tasto principale («Gioca») vince, se intanto non ci si è mossi
      const ora = document.activeElement, dentro = document.querySelector('#pannello-corpo').contains(ora);
      if (ora?.matches(SCRIVE) || (dentro && ora !== messo) || (messo?.matches('.primario') && dentro)) return;
      if (sceglibili().some((e) => e.closest('#pannello-corpo'))) { primo(); messo = document.activeElement; }
      await pausa(150);
    }
  }).observe(centro, { attributes: true, attributeFilter: ['class'] });
  setInterval(() => { if (acceso) { saluto(); } }, 60000);
  if (nellaFinestra) get('/api/schermo_intero').then((r) => { if (r.intero && !acceso) vesti(true, true); }).catch(() => {});

  return { metti, cambia: altro, acceso: () => acceso, tasti: () => { if (acceso) { disegnaTasti(); disegnaGiochi(); } } };
}

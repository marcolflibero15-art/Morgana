// Le migliorie: i pezzi che Morgana aggiunge alla sua finestra quando glieli chiedi (vedi morgana/migliorie.py).
// Ognuna gira in un riquadro isolato, che non può leggere niente di Morgana né andare su internet: da qui le arrivano
// solo i colori del tema, e da lei arriva solo quello che vuole ricordare. Le decorazioni stanno sopra la finestra senza
// prendere i clic; i riquadri si spostano dove vuoi. Mentre Morgana parla si fermano (la voce ha la precedenza).
const POSTI = 'morgana_migliorie_posti';
const crea = (tag, classe, testo) => { const e = document.createElement(tag); if (classe) e.className = classe; if (testo != null) e.textContent = testo; return e; };
const esc = (t) => String(t ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// queste servono anche al pannello delle capacità (web/capacita.js)
export { crea, esc };
export const prove = (lista) => `<ul class="mg-prove">${(lista || []).map((p) => `<li class="${p.ok ? 'ok' : 'no'}">${p.ok ? '✓' : '✗'} ${esc(p.cosa)}</li>`).join('')}</ul>`;
export const cartaLavoro = (l, passi) => `<article class="mg-carta mg-lavoro"><h3>${esc(l.icona)} ${esc(l.nome)}</h3><p class="mg-detta">«${esc(l.richiesta)}»</p>
  <ol>${passi.map((p, i) => `<li class="${i < l.passo ? 'fatto' : i === l.passo ? 'ora' : ''}"><b>${esc(p)}</b>${i === l.passo && l.sotto ? `<small>${esc(l.sotto)}</small>` : ''}</li>`).join('')}</ol>
  ${l.prove?.length ? prove(l.prove) : ''}<div class="mg-tasti"><button data-fai="ferma">■ Ferma</button></div></article>`;

export function migliorie({ centro, apriPannello, pannelloAperto, get, post, schede }) {
  let stato = { elenco: [], lavoro: null, passi: [], serie: [] }, corpo = null, guarda = null, bozza = '';
  const accese = new Map();  // id → { versione, el, cornice }
  let posti = {};
  try { posti = JSON.parse(localStorage.getItem(POSTI) || '{}') || {}; } catch { posti = {}; }

  // --- Sulla finestra ----------------------------------------------------------------------------------------------------
  function tema() {
    const s = getComputedStyle(document.documentElement), v = (n) => s.getPropertyValue(n).trim();
    return { accento: v('--lilla') || '#a855f7', accento2: v('--rosa') || '#e879f9', testo: v('--testo') || '#ece9f7',
             tenue: v('--testo-tenue') || '#a7a1c2', riga: v('--bordo') || 'rgba(168,85,247,.28)' };
  }
  const manda = (x, d) => x.cornice.contentWindow?.postMessage(d, '*');  // un riquadro isolato non ha un indirizzo suo
  const pausa = () => document.body.classList.contains('sta-parlando') || document.hidden;
  let ferma = false;
  const controllaPausa = () => { const p = pausa(); if (p !== ferma) { ferma = p; accese.forEach((x) => manda(x, { pausa: p })); } };
  new MutationObserver(controllaPausa).observe(document.body, { attributes: true, attributeFilter: ['class'] });
  document.addEventListener('visibilitychange', controllaPausa);

  addEventListener('message', (e) => {
    const d = e.data;
    if (!d || d.morgana !== 1) return;
    for (const [id, x] of accese) {
      if (e.source !== x.cornice.contentWindow) continue;
      if (d.fai === 'pronta') manda(x, { tema: tema(), pausa: pausa() });
      else if (d.fai === 'salva' && d.dati && typeof d.dati === 'object') post(`/api/migliorie/${id}/dati`, { dati: d.dati }).catch(() => {});
      else if (d.fai === 'errore') console.warn('miglioria', id, d.testo);
      return;
    }
  });

  function posto(id, el, m) {  // dove l'hai messo l'ultima volta; se no il primo posto libero, a destra e poi a sinistra
    const w = centro.clientWidth, h = centro.clientHeight, p = posti[id], alta = m.alta + 28;
    let x, y;
    if (p) { x = p.x * w; y = p.y * h; } else {
      const c = centro.getBoundingClientRect();
      const attorno = [...centro.querySelectorAll('.miglioria, #orologio, #meteo, #comandi')].filter((e) => e !== el && !e.hidden)
        .map((e) => [e.getBoundingClientRect(), e.id ? 6 : 2]).map(([r, peso]) => [r.left - c.left, r.top - c.top, r.right - c.left, r.bottom - c.top, peso]);
      // al centro c'è lei; l'ora e il meteo compaiono dopo: il loro posto resta libero comunque
      attorno.push([w * 0.36, h * 0.2, w * 0.64, h * 0.7], [0, 0, 230, 80], [w - 350, 0, w, 200, 6]);
      let meno = Infinity;
      const colonne = [w - m.larga - 18, 18];
      for (let cx = 42; cx < w - m.larga - 18; cx += 24) colonne.push(cx);
      for (const cx of colonne) {
        for (let cy = 16; cy <= Math.max(16, h - alta - 16) && meno > 0; cy += 12) {
          const copre = attorno.reduce((s, r) => s + Math.max(0, Math.min(cx + m.larga, r[2]) - Math.max(cx, r[0]) + 8)
                                                     * Math.max(0, Math.min(cy + alta, r[3]) - Math.max(cy, r[1]) + 8) * (r[4] || 1), 0);
          if (copre < meno) { meno = copre; x = cx; y = cy; }
        }
      }
    }
    el.style.left = `${Math.max(4, Math.min(w - m.larga - 4, x))}px`;
    el.style.top = `${Math.max(4, Math.min(h - alta - 4, y))}px`;
  }
  function trascina(el, maniglia, id) {
    maniglia.addEventListener('pointerdown', (e) => {
      if (e.target.closest('button')) return;
      const x0 = e.clientX - el.offsetLeft, y0 = e.clientY - el.offsetTop;
      maniglia.setPointerCapture(e.pointerId); el.classList.add('presa');
      const muovi = (v) => {
        el.style.left = `${Math.max(4, Math.min(centro.clientWidth - el.offsetWidth - 4, v.clientX - x0))}px`;
        el.style.top = `${Math.max(4, Math.min(centro.clientHeight - el.offsetHeight - 4, v.clientY - y0))}px`;
      };
      const lascia = () => {
        maniglia.removeEventListener('pointermove', muovi); el.classList.remove('presa');
        posti[id] = { x: el.offsetLeft / centro.clientWidth, y: el.offsetTop / centro.clientHeight };
        try { localStorage.setItem(POSTI, JSON.stringify(posti)); } catch { /* memoria piena */ }
      };
      maniglia.addEventListener('pointermove', muovi);
      maniglia.addEventListener('pointerup', lascia, { once: true });
      maniglia.addEventListener('pointercancel', lascia, { once: true });
    });
  }
  function accendi(m) {
    const cornice = crea('iframe');
    cornice.setAttribute('sandbox', 'allow-scripts'); cornice.title = m.nome;
    cornice.src = `/api/migliorie/${m.id}/pagina?v=${m.versione}`;
    let el = cornice;
    if (m.tipo === 'decorazione') { cornice.className = 'decorazione'; cornice.tabIndex = -1; cornice.setAttribute('aria-hidden', 'true'); document.body.append(cornice); }
    else {
      el = crea('section', 'miglioria'); el.setAttribute('aria-label', m.nome);
      el.style.width = `${m.larga}px`;
      const testa = crea('header', '', ''), via = crea('button', '', '✕');
      testa.append(crea('span', '', `${m.icona} ${m.nome}`), via);
      via.title = 'Togli dalla finestra (resta tra le migliorie)'; via.setAttribute('aria-label', `Togli ${m.nome}`);
      via.onclick = () => azione('togli', m.id);
      cornice.style.height = `${m.alta}px`;
      el.append(testa, cornice); centro.append(el);
      trascina(el, testa, m.id);
    }
    accese.set(m.id, { versione: m.versione, el, cornice });
    if (el !== cornice) posto(m.id, el, m);
  }
  function allinea() {  // la finestra mostra quelle installate: né una di più né una di meno
    const vuole = new Map(stato.elenco.filter((m) => m.stato === 'installata').map((m) => [m.id, m]));
    for (const [id, x] of accese) if (vuole.get(id)?.versione !== x.versione) { x.el.remove(); accese.delete(id); }
    for (const [id, m] of vuole) if (!accese.has(id)) accendi(m);
  }
  addEventListener('resize', () => accese.forEach((x, id) => {
    const m = stato.elenco.find((e) => e.id === id);
    if (m && x.el.classList.contains('miglioria')) posto(id, x.el, m);
  }));

  // --- Il pannello ----------------------------------------------------------------------------------------------------------
  async function azione(cosa, id, richiesta) {
    const r = await post('/api/migliorie', { azione: cosa, id, richiesta }).catch(() => ({ errore: 'Non riesco a parlare con il PC.' }));
    if (r.elenco) nuovo(r);
    if (r.errore && corpo?.isConnected) { const p = corpo.querySelector('.mg-errore'); p.textContent = r.errore; p.hidden = false; }
    return r;
  }
  function mostraPronta(m) {
    const n = (m.prove || []).length;
    return `<article class="mg-carta mg-pronta" data-id="${m.id}"><h3>${esc(m.icona)} ${esc(m.nome)}</h3>
      <p><b>Costruita e provata. Non è ancora installata.</b> ${esc(m.descrizione)}</p>
      ${m.foto ? `<img src="/api/migliorie/${m.id}/foto?v=${m.versione}" alt="Come si vede «${esc(m.nome)}»">` : ''}
      ${n ? `<details><summary>${m.prove.filter((p) => p.ok).length} prove superate su ${n}</summary>${prove(m.prove)}</details>` : ''}
      <div class="mg-tasti"><button class="primario" data-fai="installa">Installa</button><button data-fai="cambia">✏️ Cambia</button><button data-fai="butta">🗑 Butta</button></div></article>`;
  }
  function riga(m) {
    const data = m.fino ? ` · fino al ${new Date(`${m.fino}T12:00`).toLocaleDateString('it-IT', { day: 'numeric', month: 'long' })}` : '';
    return `<li data-id="${m.id}"><span class="mg-ico">${esc(m.icona)}</span><div><b>${esc(m.nome)}</b><small>${esc(m.descrizione)}${esc(data)}</small></div>
      <button class="mg-leva" role="switch" aria-checked="${m.stato === 'installata'}" aria-label="${esc(m.nome)}" data-fai="${m.stato === 'installata' ? 'togli' : 'installa'}"></button>
      <button data-fai="cambia" title="Falla diversa" aria-label="Cambia ${esc(m.nome)}">✏️</button><button data-fai="butta" title="Elimina per sempre, con i suoi dati" aria-label="Elimina ${esc(m.nome)}">🗑</button></li>`;
  }
  function disegna() {
    if (!corpo?.isConnected) return;
    const campo = corpo.querySelector('input');
    if (campo) bozza = campo.value;
    const scrive = document.activeElement === campo;
    const pronte = stato.elenco.filter((m) => m.stato === 'pronta'), altre = stato.elenco.filter((m) => m.stato !== 'pronta');
    const suoi = new Set(altre.map((m) => m.nome));
    corpo.innerHTML = `<form><input maxlength="300" placeholder="${guarda ? 'Come la vuoi cambiare?' : 'Cosa aggiungo alla mia finestra? Es. «un timer per il tè», «le luci di Natale»'}" aria-label="Cosa costruire">
        <button class="primario" ${stato.lavoro ? 'disabled' : ''}>${guarda ? 'Cambia' : 'Costruisci'}</button></form>
      <p class="mg-errore" role="alert" hidden></p>
      ${guarda ? `<p class="mg-nota">Cambio «${esc(guarda.nome)}»: quella di adesso resta finché non installi la nuova. <button data-fai="lascia">Lascia stare</button></p>` : ''}
      ${stato.lavoro ? cartaLavoro(stato.lavoro, stato.passi) : ''}${pronte.map(mostraPronta).join('')}
      ${altre.length ? `<ul class="mg-elenco">${altre.map(riga).join('')}</ul>` : ''}
      <div class="mg-serie"><h3>Già pronte</h3>${stato.serie.filter((s) => !suoi.has(s.nome)).map((s) => `<button data-serie="${s.id}" title="${esc(s.descrizione)}">${esc(s.icona)} ${esc(s.nome)}</button>`).join('') || '<small>Le hai già tutte.</small>'}</div>
      <p class="mg-nota">Le cose nuove le scrivo io, le provo in una finestra nascosta e le installo solo se dici di sì. Girano in un recinto chiuso: non vedono i tuoi dati e non vanno su internet.</p>`;
    const nuovoCampo = corpo.querySelector('input');
    nuovoCampo.value = bozza;
    if (scrive) nuovoCampo.focus();
  }
  function apri() {
    corpo = crea('div', 'migliorie');
    corpo.addEventListener('submit', async (e) => {
      e.preventDefault();
      const testo = corpo.querySelector('input').value.trim();
      if (!testo) return;
      const r = await azione(guarda ? 'cambia' : 'crea', guarda?.id, testo);
      if (!r.errore) { bozza = ''; guarda = null; const c = corpo.querySelector('input'); if (c) c.value = ''; disegna(); }
    });
    corpo.addEventListener('click', async (e) => {
      const b = e.target.closest('button[data-fai],button[data-serie]');
      if (!b) return;
      e.preventDefault();
      if (b.dataset.serie) { azione('serie', b.dataset.serie); return; }
      const id = b.closest('[data-id]')?.dataset.id, fai = b.dataset.fai;
      if (fai === 'lascia') { guarda = null; bozza = ''; corpo.querySelector('input').value = ''; disegna(); return; }
      if (fai === 'cambia') { guarda = stato.elenco.find((m) => m.id === id); disegna(); corpo.querySelector('input').focus(); return; }
      if (fai === 'butta' && !b.dataset.sicuro) {  // si perde anche quello che ci hai scritto: due tocchi
        b.dataset.sicuro = '1'; b.textContent = 'Sicuro?'; setTimeout(() => { if (b.isConnected) { delete b.dataset.sicuro; b.textContent = '🗑'; } }, 3000); return;
      }
      b.disabled = true; azione(fai, id);
    });
    const tutto = crea('div'); tutto.append(schede('finestra'), corpo);
    apriPannello('🧩 Migliorie', tutto);
    disegna(); aggiorna();
  }

  function nuovo(s) { stato = { ...stato, ...s }; allinea(); if (pannelloAperto()) disegna(); }
  async function aggiorna() { try { nuovo(await get('/api/migliorie')); } catch { /* il PC si sta riavviando */ } }
  const colori = () => { const t = tema(); accese.forEach((x) => manda(x, { tema: t })); };
  aggiorna();
  setInterval(aggiorna, 30 * 60 * 1000);  // quelle con una scadenza si spengono anche a finestra sempre aperta
  return { apri, nuovo, aggiorna, colori };
}

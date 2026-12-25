// La libreria dei giochi: quello che stai giocando in grande, gli altri con la copertina, il quaderno di ognuno (la tua
// build, a che punto sei) e come Morgana ti aiuta mentre giochi (il tasto, la voce, i consigli da sola).
// Le immagini sono quelle che Steam ha già sul PC (morgana/libreria_giochi.py); senza copertina la disegna la pagina.
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const ore = (m) => (m >= 60 ? `${Math.floor(m / 60)} or${m < 120 ? 'a' : 'e'}` : m ? `${m} minuti` : '');
function quando(ts) {
  if (!ts) return 'mai giocato';
  const giorni = Math.floor((new Date().setHours(24, 0, 0, 0) - ts * 1000) / 86400000);
  if (giorni < 1) return 'oggi';
  if (giorni === 1) return 'ieri';
  if (giorni < 31) return `${giorni} giorni fa`;
  const mesi = Math.floor(giorni / 30);
  return mesi < 12 ? `${mesi} mes${mesi === 1 ? 'e' : 'i'} fa` : 'più di un anno fa';
}
// una tinta sua per chi non ha la copertina, sempre la stessa per lo stesso nome
const tinta = (n) => [...n].reduce((t, c) => (t * 31 + c.charCodeAt(0)) % 360, 7);
const immagine = (g, cosa) => `/api/giochi/immagine/${cosa}/${encodeURIComponent(g.ident)}`;

export function monta(box, { get, post, azione, scelto = '' }) {
  box.className = 'lib';
  let giochi = [], aiuto = null, nome = scelto, quaderno = null, cerca = '', ultimo = '';
  const attuale = () => giochi.find((g) => g.nome === nome) || giochi[0];

  function copertina(g) {
    return g.copertina ? `<img src="${immagine(g, 'copertina')}" alt="" loading="lazy">`
      : `<span class="lib-finta" style="--t:${tinta(g.nome)}"><img src="/api/giochi/icona?gioco=${encodeURIComponent(g.nome)}" alt="" loading="lazy"><b>${esc(g.nome)}</b></span>`;
  }

  function grande(g) {
    const stato = g.aperto ? `<span class="lib-vivo">Stai giocando${g.da_minuti ? ` da ${g.da_minuti} min` : ''}</span>`
      : `<span>${g.ultima ? `Ultima volta: ${quando(g.ultima)}` : 'Non ci hai ancora giocato'}</span>`;
    const fatti = [stato, ore(g.minuti) && `<span>${ore(g.minuti)} di gioco</span>`, g.volte > 1 && `<span>${g.volte} volte insieme</span>`].filter(Boolean).join('');
    const so = g.note.length ? `<p class="lib-so">${esc(g.note.slice(0, 2).join(' · '))}</p>` : '';
    return `<section class="lib-grande${g.aperto ? ' aperto' : ''}" style="--t:${tinta(g.nome)}">
      ${g.sfondo ? `<img class="lib-sfondo" src="${immagine(g, 'sfondo')}" alt="">` : ''}
      <div class="lib-testo">
        ${g.scritta ? `<img class="lib-scritta" src="${immagine(g, 'scritta')}" alt="${esc(g.nome)}">` : `<h2>${esc(g.nome)}</h2>`}
        <div class="lib-fatti">${fatti}</div>${so}
        <div class="lib-tasti">${g.aperto ? '' : `<button class="primario" data-fai="gioca">▶ Gioca</button><button data-fai="gioca_allenatore">🎯 Con l'allenatore</button>`}
          <button data-fai="quaderno" aria-expanded="${!!quaderno}">📓 Quaderno${g.note.length ? ` · ${g.note.length}` : ''}</button></div>
      </div></section>`;
  }

  function pagina(q) {
    if (!q) return '';
    const note = q.note.length ? `<ul>${q.note.slice().reverse().map((n) => `<li><span>${esc(n.testo)}</span><button data-togli="${esc(n.testo)}" aria-label="Togli «${esc(n.testo)}»">✕</button></li>`).join('')}</ul>`
      : '<p class="vuota">Ancora niente. Mentre giochi lo capisco dalle tue domande, oppure dimmi «segna che sono al livello 12».</p>';
    const risposte = q.risposte.length ? `<details><summary>Cosa mi hai chiesto (${q.risposte.length})</summary><ul>${q.risposte.slice(-12).reverse().map((r) => `<li><span><b>${esc(r.domanda)}</b><small>${esc(r.risposta.replaceAll('**', ''))}</small></span></li>`).join('')}</ul></details>` : '';
    return `<section class="lib-quaderno"><h3>Quaderno di ${esc(q.gioco)}</h3>${note}
      <form data-nota><input maxlength="140" placeholder="Es. build arciere, capitolo 4" aria-label="Aggiungi al quaderno"><button>＋ Segna</button></form>${risposte}
      <label class="lib-si"><input type="checkbox" data-storia ${q.anticipazioni ? 'checked' : ''}> In questo gioco puoi dirmi anche la storia (anticipazioni)</label></section>`;
  }

  function mentreGiochi(a) {
    if (!a) return '';
    const tasti = a.tasti.map((t) => `<button data-tasto="${esc(t.id)}" class="${t.id === a.tasto ? 'scelto' : ''}">${esc(t.nome)}</button>`).join('');
    const come = a.microfono ? 'ti ascolto, e se non dici niente guardo lo schermo e ti dico cosa conviene fare' : 'guardo lo schermo e ti dico cosa conviene fare (non sento nessun microfono)';
    return `<section class="lib-aiuto"><h3>Mentre giochi</h3>
      <p>Premi <kbd>${esc(a.tasto_nome)}</kbd> sopra il gioco: ${come}. Premuto due volte, mi scrivi. La risposta compare sopra il gioco, senza uscire.
        ${a.tasto_occupato ? '<b class="lib-avviso">Questo tasto lo sta usando un altro programma: scegline uno diverso.</b>' : ''}</p>
      <div class="lib-riga"><span>Tasto</span><div class="lib-scelte">${tasti}</div></div>
      <div class="lib-riga"><span>Riquadro</span><div class="lib-scelte"><button data-lato="sinistra" class="${a.lato === 'sinistra' ? 'scelto' : ''}">A sinistra</button><button data-lato="destra" class="${a.lato === 'destra' ? 'scelto' : ''}">A destra</button></div></div>
      <label class="lib-si"><input type="checkbox" data-pref="attivo" ${a.attivo ? 'checked' : ''}> Aiutami nei giochi</label>
      <label class="lib-si"><input type="checkbox" data-pref="voce" ${a.voce ? 'checked' : ''}> Rispondi anche a voce</label>
      <label class="lib-si"><input type="checkbox" data-pref="attenta" ${a.attenta ? 'checked' : ''}> Sempre attenta: ogni tanto guardo da sola e, solo se serve, ti scrivo un consiglio in alto${a.attenta ? ` (oggi ${a.occhiate} occhiate su ${a.occhiate_massimo})` : ''}</label>
      <button data-fai="prova">Fammi vedere com'è</button>
      <p class="nota">Guardo solo la finestra del gioco e solo quando me lo chiedi (o se lasci accesa «Sempre attenta»). Non tocco mai il gioco. Se la foto viene nera, scegli «finestra senza bordi» nelle sue impostazioni video.</p></section>`;
  }

  function disegna(forza = false) {
    if (!box.isConnected && ultimo) return;
    if (!forza && box.contains(document.activeElement) && document.activeElement.matches('input:not([type=checkbox])')) return;  // sta scrivendo
    const g = attuale();
    const visti = giochi.filter((x) => !cerca || x.nome.toLowerCase().includes(cerca.toLowerCase()));
    const html = !g ? '<p class="vuota">Non trovo giochi di Steam, Epic o League of Legends installati.</p>' : `${grande(g)}${pagina(quaderno)}
      <div class="lib-testata"><h3>I tuoi giochi <small>${giochi.length}</small></h3>${giochi.length > 8 ? `<input type="search" data-cerca placeholder="Cerca" value="${esc(cerca)}" aria-label="Cerca un gioco">` : ''}
        <button data-fai="proponi">🎲 Scegli tu</button></div>
      <div class="lib-griglia">${visti.map((x) => `<button class="lib-gioco${x.nome === g.nome ? ' scelto' : ''}" data-gioco="${esc(x.nome)}" title="${esc(x.nome)}">${copertina(x)}${x.aperto ? '<i class="lib-punto"></i>' : ''}<small>${esc(x.nome)}</small></button>`).join('')}</div>${mentreGiochi(aiuto)}`;
    if (html === ultimo && !forza) return;
    const aperte = box.querySelector('details')?.open;
    ultimo = html; box.innerHTML = html;
    if (aperte && box.querySelector('details')) box.querySelector('details').open = true;
    box.querySelectorAll('.lib-finta img').forEach((i) => { i.onerror = () => i.remove(); });
  }

  const cambiaAiuto = async (dati) => { aiuto = await post('/api/giochi/aiuto', dati).catch(() => aiuto); disegna(true); };
  const cambiaQuaderno = async (dati) => {
    quaderno = await post('/api/giochi/quaderno', { gioco: quaderno.gioco, ...dati }).catch(() => quaderno);
    const g = attuale(); if (g && quaderno.note) g.note = quaderno.note.map((n) => n.testo).reverse();
    disegna(true);
  };
  box.addEventListener('click', async (e) => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.gioco) { nome = b.dataset.gioco; quaderno = null; disegna(true); box.scrollIntoView({ block: 'start', behavior: 'smooth' }); return; }
    if (b.dataset.togli) return cambiaQuaderno({ togli: b.dataset.togli });
    if (b.dataset.tasto) return cambiaAiuto({ tasto: b.dataset.tasto });
    if (b.dataset.lato) return cambiaAiuto({ lato: b.dataset.lato });
    const g = attuale();
    if (b.dataset.fai === 'prova') return cambiaAiuto({ prova: true });
    if (b.dataset.fai === 'proponi') {
      const altri = giochi.filter((x) => !x.aperto && x.nome !== nome), lasciati = altri.filter((x) => x.minuti > 60).sort((x, y) => x.ultima - y.ultima).slice(0, 6);
      const scelta = (lasciati.length ? lasciati : altri); if (!scelta.length) return;
      nome = scelta[Math.floor(Math.random() * scelta.length)].nome; quaderno = null; disegna(true); return;
    }
    if (b.dataset.fai === 'quaderno') {
      quaderno = quaderno ? null : await get(`/api/giochi/quaderno?gioco=${encodeURIComponent(g.nome)}`).catch(() => null);
      disegna(true); return;
    }
    if (b.dataset.fai) { b.disabled = true; azione({ azione: b.dataset.fai, gioco: g.nome }); }
  });
  box.addEventListener('change', (e) => {
    const c = e.target;
    if (c.dataset.pref) cambiaAiuto({ [c.dataset.pref]: c.checked });
    else if ('storia' in c.dataset) cambiaQuaderno({ anticipazioni: c.checked });
  });
  box.addEventListener('input', (e) => {
    if (!('cerca' in e.target.dataset)) return;
    cerca = e.target.value; disegna(true);
    const i = box.querySelector('[data-cerca]'); i?.focus(); i?.setSelectionRange(cerca.length, cerca.length);
  });
  box.addEventListener('submit', (e) => {
    e.preventDefault(); const i = e.target.querySelector('input');
    if (i.value.trim()) cambiaQuaderno({ aggiungi: i.value.trim() });
  });
  return {
    aggiorna(dati) { if (!dati.libreria) return false; giochi = dati.libreria; aiuto = dati.aiuto; disegna(); return true; },
    mostra(n) { nome = n; quaderno = null; disegna(true); },
  };
}

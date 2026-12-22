// 🏠 La casa: lo stesso pannello sul PC e sull'app del telefono. Stanza per stanza: luci (accese, luminosità, colore),
// tapparelle, prese, clima, porte e cancelli, sensori; le scene, le automazioni, la ricerca dei dispositivi nella rete.
// `casaMorgana.monta(contenitore, { dillo })` lo disegna e restituisce { ridisegna }: chi lo apre lo chiama quando arriva
// l'evento «casa» (qualcosa è cambiato a voce, dall'altro schermo o da un'automazione).
(() => {
  const esc = (t) => String(t ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
  const grande = (t) => String(t || '').replace(/^./, (c) => c.toUpperCase());
  const COLORI = [['caldo', '#ffd9a0'], ['neutro', '#fff3e0'], ['freddo', '#e3f1ff'], ['rosso', '#ff3b30'], ['arancione', '#ff8a1f'], ['giallo', '#ffd60a'],
    ['verde', '#34d058'], ['turchese', '#00dcb4'], ['azzurro', '#38bdf8'], ['blu', '#3b5bff'], ['viola', '#a03bff'], ['rosa', '#ff5aa0']];
  const TIPI = { luce: '💡 Luce', serranda: '🪟 Tapparella', presa: '🔌 Presa', clima: '🌡️ Termostato', varco: '🚪 Cancello o porta', sensore: '📟 Sensore' };
  const NUMERI = { temperatura: [5, 35, .5], umidita: [0, 100, 1], potenza: [0, 3000, 10], luce_ambiente: [0, 1000, 10], co2: [400, 2000, 50] };
  const virgola = (n) => String(Math.round(n * 10) / 10).replace('.', ',');

  async function chiedi(url, dati, attesa = 15000) {
    const stop = new AbortController(), t = setTimeout(() => stop.abort(), attesa);
    try {
      const r = await fetch(url, dati === undefined ? { signal: stop.signal } : {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(dati), signal: stop.signal });
      const j = await r.json().catch(() => ({}));
      return r.ok || j.errore ? j : { errore: r.status === 404 ? 'Questa parte arriva al prossimo riavvio di Morgana sul PC.' : 'Non riesco adesso.' };
    } catch { return { errore: 'Il PC non risponde: Morgana è aperta?' }; } finally { clearTimeout(t); }
  }

  function monta(contenitore, { dillo = () => {} } = {}) {
    contenitore.innerHTML = `<div class="casa-m">
      <div class="cm-barra"><button type="button" data-fai="cerca">🔎 Cerca in casa</button><button type="button" data-fai="mano">➕ A mano</button>
        <button type="button" data-fai="prova" hidden>🧪 Di prova</button></div>
      <p class="cm-nota" role="status" hidden></p><div class="cm-nuovi" hidden></div><div class="cm-elenco"><p class="cm-tenue">Guardo com'è la casa…</p></div></div>`;
    const el = contenitore.firstElementChild, $ = (s) => el.querySelector(s);
    const elenco = $('.cm-elenco'), nuovi = $('.cm-nuovi'), nota = $('.cm-nota');
    let dati = null, occupato = 0, inArrivo = false, spegniNota = 0;
    const avvisa = (t, resta = false) => {
      nota.textContent = t || ''; nota.hidden = !t; clearTimeout(spegniNota);
      if (t && !resta) spegniNota = setTimeout(() => { nota.hidden = true; }, 7000);
    };
    // mentre scrive, sceglie o trascina non si ridisegna sotto le dita
    const impegnato = () => occupato || el.querySelector('.cm-modifica, .cm-elenco .certo') || (document.activeElement && elenco.contains(document.activeElement) && document.activeElement.matches('input[type=text],input:not([type]),select'));

    async function ridisegna(forza = false) {
      if (!el.isConnected) return;
      if (!forza && impegnato()) { inArrivo = true; return; }
      inArrivo = false;
      const d = await chiedi('/api/casa');
      if (!d.dispositivi) { elenco.innerHTML = `<p class="cm-tenue">${esc(d.errore || 'Non riesco a leggere i dispositivi.')}</p>`; return; }
      if (!forza && impegnato()) { inArrivo = true; return; }
      dati = d;
      const prova = $('[data-fai=prova]'), finti = d.dispositivi.some((x) => x.driver === 'prova');
      prova.hidden = false; prova.textContent = finti ? '🧪 Togli quelli di prova' : '🧪 Di prova'; prova.dataset.togli = finti ? '1' : '';
      if (!d.dispositivi.length) { elenco.innerHTML = vuota(); return; }
      const stanze = {};
      for (const x of d.dispositivi) (stanze[x.stanza || ''] ||= []).push(x);
      const nomi = Object.keys(stanze).sort((a, b) => (!a) - (!b) || a.localeCompare(b));
      elenco.innerHTML = scene(d) + nomi.map((s) => `<section><h3>${esc(grande(s) || 'Senza stanza')}</h3><div class="cm-griglia">${stanze[s].map(scheda).join('')}</div></section>`).join('')
        + automazioni(d) + ponti(d);
    }

    const vuota = () => `<div class="cm-vuota"><h3>Ancora nessun dispositivo</h3>
      <p>Hai già qualcosa di smart in casa? Premi <b>🔎 Cerca in casa</b>: riconosco da sola <b>Shelly, Tasmota, WLED, Yeelight, Philips Hue</b> e <b>Home Assistant</b> (che porta con sé quasi tutte le altre marche: Tapo, Tuya, IKEA, Matter, Zigbee…).</p>
      <p>Vuoi solo provare? Con <b>🧪 Di prova</b> hai una casa finta da comandare anche a voce: «luci del soggiorno al 30%», «metti il riscaldamento a 21».</p>
      <h3>Se devi comprare</h3>
      <ul><li><b>Luci</b>: un modulo Shelly 1 Mini Gen3 o Dimmer dietro l'interruttore che c'è già.</li><li><b>Tapparelle</b>: Shelly 2PM Gen3 dietro il pulsante su/giù.</li>
      <li><b>Prese</b>: Shelly Plug S Gen3, si infila nella presa e misura i consumi.</li><li><b>Termosifoni</b>: una termovalvola Shelly.</li></ul>
      <p class="cm-tenue">Si comandano da casa, dal Wi-Fi: niente account, niente abbonamenti, e vanno anche senza internet. Quelli dietro gli interruttori li monta un elettricista.</p></div>`;

    const scene = (d) => (d.scene || []).length
      ? `<section><h3>🎬 Scene</h3><div class="cm-scene">${d.scene.map((s) => `<div class="cm-scena" data-scena="${esc(s.chiave)}"><button type="button" data-scena-via>▶ ${esc(grande(s.nome))}</button>
          <button type="button" class="cm-pic" data-due="Togli?" data-scena-togli aria-label="Togli la scena ${esc(s.nome)}">🗑️</button><small>${esc(s.passi.join(' · '))}</small></div>`).join('')}</div></section>`
      : '<p class="cm-tenue">🎬 <b>Scene</b>: più comandi con un nome. Dimmi «quando dico modalità cinema abbassa le tapparelle e luci al 20%».</p>';

    function dettoDi(x) {  // con Morgana non ancora riavviata lo stato arriva senza le parole
      if (x.detto) return x.detto;
      if (!x.raggiungibile) return 'non risponde';
      return x.tipo === 'serranda' ? (x.posizione === 0 ? 'chiusa' : x.posizione === 100 ? 'aperta' : `aperta al ${x.posizione}%`) : x.acceso ? 'accesa' : 'spenta';
    }

    function scheda(x) {
      const sa = x.sa || [], muto = !x.raggiungibile, nome = esc(`${x.nome} ${x.stanza}`.trim());
      const acceso = !muto && (x.acceso || x.aperto || x.attivo);
      const tinta = x.tipo === 'luce' && x.acceso ? (x.rgb ? `rgb(${x.rgb.map(Number).join(',')})` : 'rgb(250,204,21)') : '';
      let comandi = '';
      if (x.tipo === 'luce' || x.tipo === 'presa' || x.tipo === 'clima') {
        comandi = `<button type="button" class="cm-levetta" role="switch" aria-checked="${!!x.acceso}" aria-label="${nome}" data-cmd="${x.acceso ? 'spegni' : 'accendi'}"${muto ? ' disabled' : ''}><i></i></button>`;
      }
      let sotto = '';
      if (x.tipo === 'luce' && sa.includes('luminosita')) sotto += `<input type="range" min="1" max="100" value="${Number(x.luminosita ?? 100)}" data-range="luminosita" aria-label="Luminosità ${nome}"${muto ? ' disabled' : ''}>`;
      if (x.tipo === 'luce' && (sa.includes('colore') || sa.includes('bianco'))) {
        sotto += `<div class="cm-colori">${COLORI.filter(([n], i) => (i < 3 ? true : sa.includes('colore'))).map(([n, c]) => `<button type="button" style="--c:${c}" data-colore="${n}" aria-label="${n}" title="${n}"${muto ? ' disabled' : ''}></button>`).join('')}</div>`;
      }
      if (x.tipo === 'serranda') {
        sotto = `<div class="cm-tasti"><button type="button" data-cmd="apri" aria-label="Apri ${nome}">▲</button><button type="button" data-cmd="ferma" aria-label="Ferma ${nome}">■</button><button type="button" data-cmd="chiudi" aria-label="Chiudi ${nome}">▼</button></div>
          ${x.posizione == null ? '' : `<input type="range" min="0" max="100" step="5" value="${Number(x.posizione)}" data-range="posizione" aria-label="Posizione ${nome}">`}`;
      }
      if (x.tipo === 'clima') {
        sotto = `<div class="cm-tasti cm-gradi"><button type="button" data-cmd="meno" data-valore="0.5" aria-label="Mezzo grado in meno">−</button><b>${x.obiettivo != null ? virgola(x.obiettivo) + '°' : '–'}</b><button type="button" data-cmd="piu" data-valore="0.5" aria-label="Mezzo grado in più">+</button></div>`
          + ((x.modi || []).length > 1 ? `<div class="cm-modi">${x.modi.map((m) => `<button type="button" data-cmd="modo" data-valore="${esc(m)}" aria-pressed="${m === x.modo}">${esc(m)}</button>`).join('')}</div>` : '');
      }
      if (x.tipo === 'varco') sotto = '<div class="cm-tasti"><button type="button" data-cmd="apri">Apri</button><button type="button" data-cmd="chiudi">Chiudi</button></div>';
      if (x.tipo === 'sensore' && x.driver === 'prova') {
        const n = NUMERI[x.misura];
        sotto = n ? `<input type="range" min="${n[0]}" max="${n[1]}" step="${n[2]}" value="${Number(x.valore ?? n[0])}" data-range="simula" aria-label="Simula ${nome}">` : '<div class="cm-tasti"><button type="button" data-cmd="simula">🧪 Fai scattare</button></div>';
      }
      return `<article class="cm-disp${acceso ? ' acceso' : ''}${muto ? ' muto' : ''}" data-id="${esc(x.id)}"${tinta ? ` style="--tinta:${tinta}"` : ''}>
        <div class="cm-testa"><span class="cm-ico">${esc(x.icona)}</span><span class="cm-nome"><b>${esc(x.nome)}</b><small>${esc(dettoDi(x))}</small></span>${comandi}
        <button type="button" class="cm-pic" data-modifica aria-label="Modifica ${nome}">⋯</button></div>${sotto}</article>`;
    }

    const automazioni = (d) => !d.regole ? '' : `<section><h3>✨ Automazioni</h3>
      <p class="cm-tenue">Succedono da sole, quando Morgana è aperta sul PC. Per fumo, gas e acqua non serve niente: se un sensore scatta ti chiamo io.</p>
      ${d.regole.map((r) => `<div class="cm-regola${r.attiva ? '' : ' spenta'}" data-regola="${esc(r.id)}"><button type="button" class="cm-levetta" role="switch" aria-checked="${r.attiva}" aria-label="Attiva" data-regola-si><i></i></button>
        <span class="cm-nome">${esc(r.testo)}<small>${r.orfana ? '⚠️ il suo dispositivo non c\'è più' : r.ultima ? 'Ultima volta ' + new Date(r.ultima * 1000).toLocaleString('it-IT', { weekday: 'short', hour: '2-digit', minute: '2-digit' }) : 'Non è ancora scattata'}</small></span>
        <button type="button" class="cm-pic" data-regola-prova aria-label="Prova adesso">▶</button><button type="button" class="cm-pic" data-due="Togli?" data-regola-togli aria-label="Togli">🗑️</button></div>`).join('')}
      ${(d.idee || []).map((i) => `<button type="button" class="cm-idea" data-idea="${esc(i)}">💡 ${esc(i)}<b>Crea</b></button>`).join('')}
      <form class="cm-scrivi"><input name="testo" maxlength="300" autocomplete="off" aria-label="Nuova automazione" placeholder="Quando si apre la porta accendi la luce…"><button>Crea</button></form></section>`;

    const ponti = (d) => Object.entries(d.ponti || {}).map(([t, p]) => `<div class="cm-ponte" data-ponte="${esc(t)}"><span>🔗 ${esc(p.nome)} <small>${esc(p.indirizzo)}</small></span>
      <button type="button" data-ponte-altri>Aggiungi altri</button><button type="button" class="cm-pic" data-due="Scollego?" data-ponte-togli aria-label="Scollega">🗑️</button></div>`).join('');

    // il secondo tocco è la conferma: niente finestre del browser, che nell'app non ci sono
    function dueTocchi(b) {
      if (b.dataset.certo) return true;
      const prima = b.innerHTML; b.dataset.certo = '1'; b.classList.add('certo'); b.textContent = b.dataset.due;
      setTimeout(() => { if (b.isConnected) { delete b.dataset.certo; b.classList.remove('certo'); b.innerHTML = prima; if (inArrivo) ridisegna(); } }, 3500);
      return false;
    }

    async function comanda(id, azione, altro = {}) {
      const r = await chiedi('/api/casa/comando', { id, azione, ...altro });
      if (r.conferma) return r;
      avvisa(r.errore || '');
      await ridisegna(true);
      return r;
    }

    function modifica(card, x) {
      if (card.querySelector('.cm-modifica')) { card.querySelector('.cm-modifica').remove(); return; }
      const f = document.createElement('form'); f.className = 'cm-modifica';
      const tipi = ['luce', 'presa', 'varco'].includes(x.tipo) ? `<select name="tipo" aria-label="Che cos'è">${['luce', 'presa', 'varco'].map((t) => `<option value="${t}"${t === x.tipo ? ' selected' : ''}>${TIPI[t]}</option>`).join('')}</select>` : '';
      f.innerHTML = `<input name="nome" maxlength="40" value="${esc(x.nome)}" aria-label="Nome"><input name="stanza" maxlength="30" value="${esc(x.stanza)}" placeholder="Stanza" aria-label="Stanza" list="cm-stanze">${tipi}
        <small>${esc(x.marca || x.driver)}${x.indirizzo ? ' · ' + esc(x.indirizzo) : ''}</small><div class="cm-tasti"><button>Salva</button><button type="button" data-due="Sicuro? Togli" data-togli>🗑️ Togli</button></div>`;
      f.onsubmit = async (e) => { e.preventDefault(); await chiedi('/api/casa/modifica', { id: x.id, ...Object.fromEntries(new FormData(f)) }); f.remove(); ridisegna(true); };
      card.append(f); f.querySelector('input').focus();
    }

    elenco.addEventListener('click', async (e) => {
      const b = e.target.closest('button'); if (!b || b.disabled) return;
      if (b.dataset.due && !dueTocchi(b)) return;
      const card = b.closest('[data-id]'), scena = b.closest('[data-scena]'), regola = b.closest('[data-regola]'), ponte = b.closest('[data-ponte]');
      if (scena) {
        b.disabled = true;
        const r = await chiedi('/api/casa/scena', { nome: scena.dataset.scena, togli: b.hasAttribute('data-scena-togli') }, 30000);
        if (r.testo || r.errore) { avvisa(r.testo || r.errore); if (r.testo) dillo('🎬 ' + r.testo); }
        return ridisegna(true);
      }
      if (regola) {
        b.disabled = true;
        const id = regola.dataset.regola;
        const r = await chiedi('/api/casa/regola', b.hasAttribute('data-regola-togli') ? { id, togli: true } : b.hasAttribute('data-regola-prova') ? { id, prova: true }
          : { id, attiva: b.getAttribute('aria-checked') !== 'true' }, 30000);
        avvisa(r.errore || r.testo || ''); return ridisegna(true);
      }
      if (b.dataset.idea) return creaRegola(b.dataset.idea, b);
      if (ponte) {
        if (b.hasAttribute('data-ponte-togli')) { await chiedi('/api/casa/ponte', { tipo: ponte.dataset.ponte, togli: true }); return ridisegna(true); }
        b.disabled = true; mostraTrovati((await chiedi('/api/casa/ponte', { tipo: ponte.dataset.ponte }, 20000)), 'Non c\'è altro da aggiungere.'); b.disabled = false; return;
      }
      if (!card) return;
      const x = dati.dispositivi.find((y) => y.id === card.dataset.id); if (!x) return;
      if (b.hasAttribute('data-modifica')) return modifica(card, x);
      if (b.hasAttribute('data-togli')) { await chiedi('/api/casa/togli', { id: x.id }); card.querySelector('.cm-modifica')?.remove(); return ridisegna(true); }
      if (b.dataset.colore) return comanda(x.id, ['caldo', 'neutro', 'freddo'].includes(b.dataset.colore) ? 'bianco' : 'colore', { colore: b.dataset.colore });
      if (!b.dataset.cmd) return;
      b.disabled = true;
      const altro = b.dataset.valore ? { valore: b.dataset.cmd === 'modo' ? b.dataset.valore : Number(b.dataset.valore) } : {};
      const r = await comanda(x.id, b.dataset.cmd, { ...altro, confermato: b.dataset.confermato === '1' });
      if (r.conferma && b.isConnected) {  // apre una porta o accende una cosa che scalda: chiede un secondo tocco
        const prima = b.innerHTML, larga = b.classList.contains('cm-levetta');
        b.disabled = false; b.dataset.confermato = '1'; b.classList.add('certo'); avvisa(`${r.conferma} Tocca ancora per confermare.`);
        if (!larga) b.textContent = 'Confermi?';
        setTimeout(() => { if (b.isConnected) { delete b.dataset.confermato; b.classList.remove('certo'); b.innerHTML = prima; if (inArrivo) ridisegna(); } }, 5000);
      }
    });
    elenco.addEventListener('pointerdown', (e) => { if (e.target.matches('input[type=range]')) occupato = 1; });
    const libera = () => { if (occupato) { occupato = 0; if (inArrivo) setTimeout(() => ridisegna(), 300); } };
    el.addEventListener('pointerup', libera); el.addEventListener('pointercancel', libera);
    elenco.addEventListener('change', (e) => {
      const r = e.target.dataset?.range; if (!r) return;
      occupato = 0; comanda(e.target.closest('[data-id]').dataset.id, r, { valore: Number(e.target.value) });
    });
    elenco.addEventListener('submit', (e) => {
      if (!e.target.matches('.cm-scrivi')) return;
      e.preventDefault(); const t = e.target.testo.value.trim(); if (t) creaRegola(t, e.target.querySelector('button'));
    });
    async function creaRegola(testo, b) {
      b.disabled = true;
      const r = await chiedi('/api/casa/regola', { testo });
      b.disabled = false;
      avvisa(r.errore || `Creata: ${r.testo}`);
      if (!r.errore) { document.activeElement?.blur?.(); ridisegna(true); }
    }

    // --- aggiungere: la ricerca, i ponti, a mano ---------------------------------------------------------------------
    const chiudi = () => { nuovi.hidden = true; nuovi.innerHTML = ''; };
    const apri = (titolo, html) => {
      nuovi.hidden = false;
      nuovi.innerHTML = `<div class="cm-testa"><b class="cm-nome">${titolo}</b><button type="button" class="cm-pic" data-chiudi aria-label="Chiudi">✕</button></div>${html}`;
      nuovi.querySelector('[data-chiudi]').onclick = chiudi;
      nuovi.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' });
    };
    const stanze = () => `<datalist id="cm-stanze">${[...new Set([...(dati?.dispositivi || []).map((x) => x.stanza), ...(dati?.stanze || [])])].filter(Boolean).map((s) => `<option value="${esc(s)}">`).join('')}</datalist>`;

    function mostraTrovati(r, seNiente) {
      if (r.errore) { avvisa(r.errore); return; }
      const tutti = r.trovati || [], veri = tutti.filter((t) => !t.ponte && !t.protetto), ponti = tutti.filter((t) => t.ponte), chiusi = tutti.filter((t) => t.protetto);
      if (!tutti.length) { apri('Niente di nuovo', `<p class="cm-tenue">${seNiente}</p>`); return; }
      apri(`Trovati: ${veri.length + ponti.length}`, ponti.map((p) => cartaPonte(p)).join('') + chiusi.map((p) => `<p class="cm-tenue">🔒 ${esc(p.indirizzo)} è protetto da una password: toglila dalla sua app oppure collegalo con Home Assistant.</p>`).join('')
        + (veri.length > 10 ? '<input class="cm-filtro" type="search" placeholder="Filtra…" aria-label="Filtra">' : '')
        + (veri.length ? `<div class="cm-trovati">${veri.map((t, i) => `<div class="cm-trovato" data-i="${i}"><label class="cm-testa"><input type="checkbox"${t.muto ? '' : ' checked'}><span class="cm-ico">${esc(t.icona || '🏠')}</span><small>${esc(t.modello || '')}${t.driver === 'homeassistant' ? '' : ' · ' + esc(t.indirizzo)}${t.muto ? ' · spento' : ''}</small></label>
          <div class="cm-campi"><input data-k="nome" maxlength="40" value="${esc(t.nome)}" aria-label="Nome"><input data-k="stanza" maxlength="30" value="${esc(t.stanza)}" placeholder="Stanza" aria-label="Stanza" list="cm-stanze">
          ${['luce', 'presa'].includes(t.tipo) && !(t.sa || []).length ? `<select data-k="tipo" aria-label="Che cos'è">${['luce', 'presa', 'varco'].map((k) => `<option value="${k}"${k === t.tipo ? ' selected' : ''}>${TIPI[k]}</option>`).join('')}</select>` : `<small>${TIPI[t.tipo]}</small>`}</div></div>`).join('')}</div>
          <button type="button" class="cm-primo" data-aggiungi>Aggiungi quelli scelti</button>` : '') + stanze());
      const filtro = nuovi.querySelector('.cm-filtro');
      if (filtro) filtro.oninput = () => nuovi.querySelectorAll('.cm-trovato').forEach((c) => { c.hidden = !(c.querySelector('[data-k=nome]').value + c.textContent).toLowerCase().includes(filtro.value.toLowerCase()); });
      nuovi.querySelectorAll('.cm-carta-ponte').forEach(collegaPonte);
      const b = nuovi.querySelector('[data-aggiungi]');
      if (b) b.onclick = async () => {
        b.disabled = true; let quanti = 0; const errori = [];
        for (const c of nuovi.querySelectorAll('.cm-trovato')) {
          if (!c.querySelector('[type=checkbox]').checked) continue;
          const t = { ...veri[Number(c.dataset.i)] };
          c.querySelectorAll('[data-k]').forEach((k) => { t[k.dataset.k] = k.value; });
          const e = await chiedi('/api/casa/aggiungi', t);
          if (e.errore) errori.push(`${t.nome}: ${e.errore}`); else quanti += 1;
        }
        chiudi(); avvisa(errori[0] || (quanti ? `Aggiunti: ${quanti}. Prova a chiedermelo a voce.` : 'Non ne hai scelto nessuno.')); ridisegna(true);
      };
    }

    const cartaPonte = (p) => p.ponte === 'hue'
      ? `<form class="cm-carta-ponte" data-tipo="hue" data-ip="${esc(p.indirizzo || '')}"><b>💡 Ponte Philips Hue</b><p>Premi il <b>bottone tondo sul ponte</b>, poi entro mezzo minuto tocca Collega.</p>
          ${p.indirizzo ? '' : '<input name="ip" placeholder="Indirizzo del ponte (es. 192.168.1.20)" inputmode="decimal" aria-label="Indirizzo">'}<button class="cm-primo">Collega</button></form>`
      : `<form class="cm-carta-ponte" data-tipo="homeassistant" data-ip="${esc(p.indirizzo || '')}"><b>🏡 Home Assistant</b><p>Apri Home Assistant, tocca il tuo nome in basso a sinistra → <b>Sicurezza</b> → <b>Token di accesso a lunga durata</b> → Crea token, chiamalo «Morgana», copialo e incollalo qui. Resta su questo PC.</p>
          ${p.indirizzo ? '' : '<input name="ip" placeholder="Indirizzo (es. 192.168.1.30)" aria-label="Indirizzo">'}<input name="token" type="password" autocomplete="off" placeholder="Token" aria-label="Token"><button class="cm-primo">Collega</button></form>`;
    function collegaPonte(f) {
      f.onsubmit = async (e) => {
        e.preventDefault(); const b = f.querySelector('button'); b.disabled = true; b.textContent = 'Collego…';
        const r = await chiedi('/api/casa/ponte', { tipo: f.dataset.tipo, indirizzo: f.dataset.ip || f.ip?.value || '', token: f.token?.value || '' }, 25000);
        b.disabled = false; b.textContent = 'Collega';
        if (r.premi) return avvisa('Il ponte aspetta: premi il suo bottone tondo e poi ritocca Collega.', true);
        if (r.errore) return avvisa(r.errore, true);
        avvisa(''); ridisegna(true); mostraTrovati(r, 'Collegato, ma non c\'è niente da comandare.');
      };
    }

    function aMano() {
      const marche = { shelly: 'Shelly', tasmota: 'Tasmota', wled: 'WLED (strisce LED)', yeelight: 'Yeelight', hue: 'Philips Hue', homeassistant: 'Home Assistant e tutte le altre' };
      apri('Aggiungi a mano', `<form class="cm-mano"><select name="driver" aria-label="Marca">${Object.entries(marche).map(([k, n]) => `<option value="${k}">${n}</option>`).join('')}</select>
        <input name="indirizzo" placeholder="Indirizzo (es. 192.168.1.50)" inputmode="decimal" aria-label="Indirizzo"><button class="cm-primo">Guarda chi c'è</button>
        <p class="cm-tenue">L'indirizzo lo trovi nell'app del dispositivo o nella pagina del router. Yeelight: accendi prima «Controllo LAN» nella sua app.</p></form><div class="cm-ponte-qui"></div>`);
      const f = nuovi.querySelector('form'), qui = nuovi.querySelector('.cm-ponte-qui');
      f.driver.onchange = () => {
        const p = ['hue', 'homeassistant'].includes(f.driver.value);
        qui.innerHTML = p ? cartaPonte({ ponte: f.driver.value }) : ''; f.indirizzo.hidden = p; f.querySelector('button').hidden = p;
        if (p) collegaPonte(qui.firstElementChild);
      };
      f.onsubmit = async (e) => {
        e.preventDefault(); const ip = f.indirizzo.value.trim(); if (!ip) return;
        if (f.driver.value === 'yeelight') return mostraTrovati({ trovati: [{ driver: 'yeelight', indirizzo: ip, tipo: 'luce', nome: 'Lampada', stanza: '', modello: 'Yeelight', icona: '💡', sa: ['luminosita', 'colore', 'bianco'] }] });
        const b = f.querySelector('button'); b.disabled = true; b.textContent = 'Guardo…';
        const r = await chiedi('/api/casa/cerca', { indirizzo: ip }, 20000);
        if (b.isConnected) { b.disabled = false; b.textContent = 'Guarda chi c\'è'; }
        if (r.errore || !(r.trovati || []).length) return avvisa(r.errore || 'A questo indirizzo non risponde nessun dispositivo che conosco (o c\'è già).', true);
        mostraTrovati(r);
      };
    }

    $('.cm-barra').addEventListener('click', async (e) => {
      const b = e.target.closest('button'); if (!b) return;
      avvisa('');
      if (b.dataset.fai === 'mano') return aMano();
      b.disabled = true;
      if (b.dataset.fai === 'prova') { const r = await chiedi('/api/casa/prova', { togli: !!b.dataset.togli }); avvisa(r.errore || ''); await ridisegna(true); }
      if (b.dataset.fai === 'cerca') {
        apri('🔎 Cerco nella rete di casa…', '<div class="cm-attesa"><i></i></div><p class="cm-tenue">Guardo tutti gli indirizzi del tuo Wi-Fi: ci vuole una decina di secondi.</p>');
        mostraTrovati(await chiedi('/api/casa/cerca', {}, 60000), 'Controlla che i dispositivi siano accesi e sullo stesso Wi-Fi del PC. Per Yeelight serve «Controllo LAN» acceso nella sua app. Le altre marche passano da Home Assistant.');
        if (nuovi.querySelector('.cm-attesa')) chiudi();
      }
      b.disabled = false;
    });
    ridisegna(true);
    return { ridisegna: () => ridisegna(), el };
  }
  window.casaMorgana = { monta };
})();

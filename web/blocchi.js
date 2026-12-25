// 🧩 Le scene a blocchi: cosa le fa partire e i passi in fila, uno dopo l'altro, come un disegno. Si montano toccando i
// blocchi, si spostano trascinandoli, si provano con ▶. Le regole (cosa può stare in una scena) sono in morgana/scene.py.
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
// i blocchi da aggiungere: icona, nome, cosa chiede, come diventa un passo
const TAVOLOZZA = [
  ['🚀', 'Apri un\'app', { chiede: 'Quale app?', esempio: 'Spotify', fai: (v) => `apri ${v}` }],
  ['🎵', 'Metti musica', { chiede: 'Cosa metto?', esempio: 'la playlist chill', fai: (v) => (/^(la |il |l'|musica|della|del|un po)/i.test(v) ? `metti ${v}` : `metti la playlist ${v}`) }],
  ['🔊', 'Volume del PC', { chiede: 'Da 0 a 100', esempio: '40', tipo: 'number', fai: (v) => `volume al ${v}` }],
  ['🔇', 'Zittisci un\'app', { chiede: 'Quale app?', esempio: 'Discord', fai: (v) => `silenzia ${v}` }],
  ['🔈', 'Ridai l\'audio', { chiede: 'A quale app?', esempio: 'Discord', fai: (v) => `riattiva l'audio di ${v}` }],
  ['💬', 'Dico una frase', { chiede: 'Cosa dico?', esempio: 'Buona partita!', fai: (v) => `di' «${v.replace(/[«»"“”]/g, '')}»` }],
  ['⏳', 'Aspetta', { chiede: 'Quanti secondi?', esempio: '5', tipo: 'number', fai: (v) => `aspetta ${v} secondi` }],
  ['🔴', 'Registra con OBS', { passo: 'registra con obs' }],
  ['📡', 'Vai in diretta', { passo: 'vai in diretta con obs' }],
  ['💡', 'Luci e casa', { chiede: 'Cosa faccio in casa?', esempio: 'luci al 20%', fai: (v) => v }],
  ['🌐', 'Apri un sito', { chiede: 'Quale sito?', esempio: 'YouTube', fai: (v) => `apri ${v}` }],
  ['⏱️', 'Timer', { chiede: 'Quanti minuti?', esempio: '25', tipo: 'number', fai: (v) => `timer di ${v} minuti` }],
  ['🎨', 'Cambia colori', { chiede: 'Quale tema?', esempio: 'neon', fai: (v) => `metti il tema ${v}` }],
  ['✍️', 'Altro', { chiede: 'Scrivilo come me lo diresti', esempio: 'pausa la musica', fai: (v) => v }],
];
const PARTENZE = { voce: ['🗣️', 'Quando lo dici'], gioco_aperto: ['🎮', 'Si apre un gioco'], gioco_chiuso: ['🏁', 'Si chiude un gioco'], ora: ['🕘', 'A un\'ora'] };

export function monta(box, { get, post, dillo = () => {} }) {
  box.className = 'blocchi';
  let d = null, bozza = null, chiesto = null, errore = '';
  const icona = (q) => (PARTENZE[q?.tipo || 'voce'])[0];

  function fila(blocchi, quando, testo, modifica = false) {
    const uno = (b, i) => `<li class="bl${b.va ? '' : ' no'}" ${modifica ? `draggable="true" data-i="${i}" tabindex="0"` : ''} title="${b.va ? '' : 'Questo non lo posso fare da sola'}"><span>${b.icona}</span><b>${esc(b.passo.replace(/^di' /, ''))}</b>
      ${modifica ? `<button type="button" data-via="${i}" aria-label="Togli ${esc(b.passo)}">✕</button>` : ''}</li>`;
    return `<ol class="bl-fila"><li class="bl parte"><span>${icona(quando)}</span><b>${esc(testo)}</b></li>${blocchi.map(uno).join('')}${modifica && !blocchi.length ? '<li class="bl vuoto">Tocca un blocco qui sotto</li>' : ''}</ol>`;
  }

  function carta(s) {
    return `<article class="bl-scena${s.attiva ? '' : ' spenta'}" data-scena="${esc(s.chiave)}"><header><h3>${esc(s.nome.replace(/^./, (c) => c.toUpperCase()))}</h3>
      ${s.quando ? `<label><input type="checkbox" data-accendi ${s.attiva ? 'checked' : ''}> parte da sola</label>` : ''}
      <button type="button" data-fai="prova">▶ Prova</button><button type="button" data-fai="modifica">✏️ Cambia</button><button type="button" data-fai="togli" aria-label="Togli ${esc(s.nome)}">🗑️</button></header>
      ${fila(s.blocchi, s.quando, s.quando_testo)}</article>`;
  }

  function banco() {
    const q = bozza.quando, tipo = q?.tipo || 'voce';
    const dettaglio = tipo === 'voce' ? `<small>Di' «modalità ${esc((bozza.nome || 'nome').toLowerCase())}» oppure premi ▶.</small>`
      : tipo === 'ora' ? `<input type="time" data-ora value="${esc(q.ora || '21:00')}" aria-label="A che ora"><select data-giorni aria-label="In quali giorni">${Object.entries(d.giorni).map(([k, v]) => `<option value="${k}" ${q.giorni === k ? 'selected' : ''}>${esc(v)}</option>`).join('')}</select>`
        : `<select data-quale aria-label="Quale gioco"><option value="">Qualsiasi gioco</option>${d.giochi.map((g) => `<option ${q.gioco === g ? 'selected' : ''}>${esc(g)}</option>`).join('')}</select>`;
    const testo = { voce: `Dici «modalità ${(bozza.nome || '…').toLowerCase()}»`, ora: `Alle ${q?.ora || '21:00'}`, gioco_aperto: `Apri ${q?.gioco || 'un gioco'}`, gioco_chiuso: `Chiudi ${q?.gioco || 'un gioco'}` }[tipo];
    const c = chiesto === null ? null : TAVOLOZZA[chiesto][2];
    return `<section class="bl-banco"><div class="bl-nome"><input data-nome maxlength="40" value="${esc(bozza.nome)}" placeholder="Come la chiamiamo?" aria-label="Nome della scena"></div>
      <div class="bl-quando" role="group" aria-label="Quando parte">${Object.entries(PARTENZE).map(([k, [i, n]]) => `<button type="button" data-tipo="${k}" class="${k === tipo ? 'scelto' : ''}">${i} ${esc(n)}</button>`).join('')}</div><div class="bl-dettaglio">${dettaglio}</div>
      ${fila(bozza.blocchi, q, testo, true)}
      ${c ? `<form class="bl-chiede"><label>${TAVOLOZZA[chiesto][0]} ${esc(c.chiede)}<input type="${c.tipo || 'text'}" ${c.tipo ? 'min="0" max="600"' : 'maxlength="160"'} placeholder="${esc(c.esempio)}" required></label><button class="primario">＋ Aggiungi</button><button type="button" data-fai="annulla-blocco">Annulla</button></form>`
        : `<div class="bl-tavolozza">${TAVOLOZZA.map(([i, n], k) => `<button type="button" data-blocco="${k}">${i} ${esc(n)}</button>`).join('')}</div>`}
      ${errore ? `<p class="bl-errore" role="alert">${esc(errore)}</p>` : ''}
      <footer><button type="button" class="primario" data-fai="salva" ${bozza.blocchi.length ? '' : 'disabled'}>Salva</button><button type="button" data-fai="chiudi">Lascia stare</button></footer></section>`;
  }

  function disegna() {
    if (!d) return;
    const pronte = d.modelli.filter((m) => !d.scene.some((s) => s.nome.toLowerCase() === m.nome.toLowerCase()));
    box.innerHTML = bozza ? banco() : `<p class="bl-intro">Più cose con una parola sola, oppure da sole quando apri un gioco. Puoi anche dirmelo: «quando apro Dead by Daylight metti la playlist e silenzia Discord».</p>
      <button type="button" class="primario bl-nuova" data-fai="nuova">＋ Nuova scena</button>
      ${errore ? `<p class="bl-errore" role="alert">${esc(errore)}</p>` : ''}
      ${d.scene.map(carta).join('') || '<p class="vuota">Nessuna scena ancora: comincia da una pronta.</p>'}
      ${pronte.length ? `<h3 class="bl-titolo">Pronte da provare</h3><div class="bl-pronte">${pronte.map((m) => `<button type="button" data-modello="${esc(m.nome)}"><span>${m.icona}</span><b>${esc(m.nome)}</b><small>${esc(m.quando_testo ? `Parte ${m.quando_testo}` : 'Quando la chiami')} · ${m.blocchi.length} blocchi</small></button>`).join('')}</div>` : ''}`;
  }
  const manda = async (dati) => {
    const r = await post('/api/scene', dati).catch(() => ({ errore: 'Il PC non risponde.' }));
    errore = r.errore || '';
    if (r.scene) d = r;
    return r;
  };
  const leggiBanco = () => {  // quello che ha scritto nei campi resta anche se il disegno si rifà
    const v = (s) => box.querySelector(s)?.value;
    if (v('[data-nome]') !== undefined) bozza.nome = v('[data-nome]').trim();
    if (bozza.quando?.tipo === 'ora') { bozza.quando.ora = v('[data-ora]') || '21:00'; bozza.quando.giorni = v('[data-giorni]') || 'tutti'; }
    else if (bozza.quando) bozza.quando.gioco = v('[data-quale]') ?? bozza.quando.gioco;
  };
  const aggiungi = async (passo) => {
    const r = await manda({ azione: 'capisci', testo: passo });
    const buoni = (r.blocchi || []).filter((b) => b.va);
    if (!buoni.length) { errore = errore || `«${passo}» in una scena non lo posso fare da sola.`; disegna(); return; }
    if (bozza.blocchi.length + buoni.length > d.massimo) { errore = `Al massimo ${d.massimo} blocchi.`; disegna(); return; }
    bozza.blocchi.push(...buoni); chiesto = null; errore = ''; disegna();
  };

  box.addEventListener('click', async (e) => {
    const b = e.target.closest('button'); if (!b) return;
    const s = d.scene.find((x) => x.chiave === b.closest('[data-scena]')?.dataset.scena);
    if (bozza) leggiBanco();
    if (b.dataset.modello) {
      const m = d.modelli.find((x) => x.nome === b.dataset.modello);
      bozza = { nome: m.nome, quando: m.quando ? { ...m.quando } : null, blocchi: m.blocchi.slice(), chiave: '' }; errore = ''; disegna(); return;
    }
    if (b.dataset.tipo) {
      const t = b.dataset.tipo; bozza.quando = t === 'voce' ? null : t === 'ora' ? { tipo: 'ora', ora: '21:00', giorni: 'tutti' } : { tipo: t, gioco: bozza.quando?.gioco || '' };
      disegna(); return;
    }
    if (b.dataset.blocco) {
      const k = +b.dataset.blocco, x = TAVOLOZZA[k][2]; errore = '';
      if (x.passo) { aggiungi(x.passo); return; }
      chiesto = k; disegna(); box.querySelector('.bl-chiede input')?.focus(); return;
    }
    if (b.dataset.via) { bozza.blocchi.splice(+b.dataset.via, 1); disegna(); return; }
    switch (b.dataset.fai) {
      case 'nuova': bozza = { nome: '', quando: null, blocchi: [], chiave: '' }; errore = ''; disegna(); box.querySelector('[data-nome]').focus(); break;
      case 'modifica': bozza = { nome: s.nome, quando: s.quando ? { ...s.quando } : null, blocchi: s.blocchi.slice(), chiave: s.chiave }; errore = ''; disegna(); break;
      case 'annulla-blocco': chiesto = null; errore = ''; disegna(); break;
      case 'chiudi': bozza = null; chiesto = null; errore = ''; disegna(); break;
      case 'prova': { b.disabled = true; const r = await manda({ azione: 'prova', nome: s.chiave }); b.disabled = false; if (r.testo) dillo(r.testo); break; }
      case 'togli':
        if (b.dataset.sicuro) { await manda({ azione: 'togli', nome: s.chiave }); disegna(); } else { b.dataset.sicuro = '1'; b.textContent = 'Tolgo?'; setTimeout(() => { if (b.isConnected) { delete b.dataset.sicuro; b.textContent = '🗑️'; } }, 3000); }
        break;
      case 'salva': {
        if (!bozza.nome) { errore = 'Dalle un nome, così puoi chiamarla.'; disegna(); box.querySelector('[data-nome]').focus(); return; }
        const r = await manda({ azione: 'salva', nome: bozza.nome, quando: bozza.quando, passi: bozza.blocchi.map((x) => x.passo), chiave: bozza.chiave });
        if (!r.errore) bozza = null;
        disegna(); break;
      }
      default: break;
    }
  });
  box.addEventListener('submit', (e) => {
    e.preventDefault(); leggiBanco(); const v = e.target.querySelector('input').value.trim();
    if (v) aggiungi(TAVOLOZZA[chiesto][2].fai(v));
  });
  box.addEventListener('change', async (e) => {
    if ('accendi' in e.target.dataset) { await manda({ azione: 'accendi', nome: e.target.closest('[data-scena]').dataset.scena, si: e.target.checked }); disegna(); }
    else if (bozza && !e.target.closest('.bl-chiede')) { leggiBanco(); disegna(); }
  });
  // spostare un blocco: trascinandolo, o con le frecce quando è scelto
  let preso = -1;
  const sposta = (da, a) => { if (da < 0 || a < 0 || a >= bozza.blocchi.length || da === a) return; leggiBanco(); bozza.blocchi.splice(a, 0, ...bozza.blocchi.splice(da, 1)); disegna(); box.querySelector(`[data-i="${a}"]`)?.focus(); };
  box.addEventListener('dragstart', (e) => { preso = +(e.target.closest('[data-i]')?.dataset.i ?? -1); e.dataTransfer.effectAllowed = 'move'; });
  box.addEventListener('dragover', (e) => { if (preso >= 0 && e.target.closest('[data-i]')) { e.preventDefault(); box.querySelectorAll('.sopra').forEach((x) => x.classList.remove('sopra')); e.target.closest('[data-i]').classList.add('sopra'); } });
  box.addEventListener('drop', (e) => { const a = e.target.closest('[data-i]'); if (a) { e.preventDefault(); sposta(preso, +a.dataset.i); } preso = -1; });
  box.addEventListener('keydown', (e) => {
    const i = e.target.matches?.('[data-i]') ? +e.target.dataset.i : -1; if (i < 0) return;
    if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') { e.preventDefault(); sposta(i, i - 1); }
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') { e.preventDefault(); sposta(i, i + 1); }
    if (e.key === 'Delete') { leggiBanco(); bozza.blocchi.splice(i, 1); disegna(); }
  });
  const ridisegna = async () => { if (bozza) return; const r = await get('/api/scene').catch(() => null); if (r) { d = r; disegna(); } else if (!d) box.innerHTML = '<p class="vuota">Questa parte arriva al prossimo riavvio di Morgana.</p>'; };
  ridisegna();
  return { ridisegna };
}

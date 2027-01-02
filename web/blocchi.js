// 🧩 Le scene a blocchi: a sinistra quelle salvate, a destra il disegno di quella scelta: cosa la fa partire e i blocchi collegati, uno sotto
// l'altro; quelli affiancati partono insieme. Si montano toccando i ＋, si spostano trascinandoli (o con le frecce), si provano con ▶ e si vedono
// accendersi. Le regole (cosa può stare in una scena) sono in morgana/scene.py.
import { unoAllaVolta } from '/static/passi.js';

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const grande = (t) => String(t || '').replace(/^./, (c) => c.toUpperCase());
// i blocchi da aggiungere: icona, nome, cosa chiede, come diventa un passo
const TAVOLOZZA = [
  ['🚀', 'Apri un\'app o un gioco', { chiede: 'Quale?', esempio: 'Spotify', fai: (v) => `apri ${v}` }],
  ['⏳', 'Aspetta che si apra', { passo: 'aspetta che si apra il gioco' }],
  ['🎵', 'Metti musica', { chiede: 'Cosa metto?', esempio: 'la playlist chill', fai: (v) => (/^(la |il |l'|musica|della|del|un po)/i.test(v) ? `metti ${v}` : `metti la playlist ${v}`) }],
  ['🔕', 'Silenzia le notifiche', { passo: 'silenzia le notifiche' }],
  ['🔊', 'Volume del PC', { chiede: 'Da 0 a 100', esempio: '40', tipo: 'number', fai: (v) => `volume al ${v}` }],
  ['🔉', 'Volume di un\'app', { chiede: 'Quale app, e quanto?', esempio: 'Spotify al 20', fai: (v) => `volume di ${/\d/.test(v) ? v.replace(/\s+(?:al? )?(\d+)\D*$/, ' al $1') : `${v} al 30`}` }],
  ['🔇', 'Zittisci un\'app', { chiede: 'Quale app?', esempio: 'Discord', fai: (v) => `silenzia ${v}` }],
  ['🔈', 'Ridai l\'audio', { chiede: 'A quale app?', esempio: 'Discord', fai: (v) => `riattiva l'audio di ${v}` }],
  ['💬', 'Dico una frase', { chiede: 'Cosa dico?', esempio: 'Buona partita!', fai: (v) => `di' «${v.replace(/[«»"“”]/g, '')}»` }],
  ['⏳', 'Aspetta un po\'', { chiede: 'Quanti secondi?', esempio: '5', tipo: 'number', fai: (v) => `aspetta ${v} secondi` }],
  ['🔴', 'Registra con OBS', { passo: 'registra con obs' }],
  ['📡', 'Vai in diretta', { passo: 'vai in diretta con obs' }],
  ['💡', 'Luci e casa', { chiede: 'Cosa faccio in casa?', esempio: 'luci al 20%', fai: (v) => v }],
  ['🌐', 'Apri un sito', { chiede: 'Quale sito?', esempio: 'YouTube', fai: (v) => `apri ${v}` }],
  ['⏱️', 'Timer', { chiede: 'Quanti minuti?', esempio: '25', tipo: 'number', fai: (v) => `timer di ${v} minuti` }],
  ['🎨', 'Cambia colori', { chiede: 'Quale tema?', esempio: 'neon', fai: (v) => `metti il tema ${v}` }],
  ['✍️', 'Altro', { chiede: 'Scrivilo come me lo diresti', esempio: 'pausa la musica', fai: (v) => v }],
];
const PARTENZE = { voce: ['🗣️', 'Quando lo dici'], tasto: ['⌨️', 'Con i tasti'], gioco_aperto: ['🎮', 'Si apre un gioco'], gioco_chiuso: ['🏁', 'Si chiude un gioco'], ora: ['🕘', 'A un\'ora'] };
const FINE = { '': 'Resta così', gioco: 'Fino alla fine del gioco', diretta: 'Fino alla fine della diretta' };
const inTesto = (b, i) => (i && b.insieme ? 'insieme: ' : '') + b.base + (b.fino ? ` fino alla fine ${b.fino === 'diretta' ? 'della diretta' : 'del gioco'}` : '');
// il PC non ancora riavviato manda i blocchi senza il disegno: valgono le parole del passo
const completo = (b) => ({ base: b.passo, fa: '', titolo: grande(String(b.passo).replace(/^di' /, '')), dettaglio: '', ...b });
const completa = (r) => { for (const s of [...(r.scene || []), ...(r.modelli || [])]) s.blocchi = s.blocchi.map(completo); return r; };
const tastiBelli = (t) => String(t || '').split('+').map(grande).join(' + ');

export function monta(box, { get, post, dillo = () => {} }) {
  box.className = 'blocchi';
  let d = null, bozza = null, scelta = '', chiesto = null, dove = null, toccato = -1, errore = '', ascolto = null, giro = null;
  const icona = (q) => (PARTENZE[q?.tipo || 'voce'])[0];
  const scenaScelta = () => d.scene.find((s) => s.chiave === scelta) || d.scene[0] || null;

  // --- il disegno: una riga per ogni momento; nella stessa riga, quello che parte insieme ---
  const righe = (blocchi) => blocchi.reduce((r, b, i) => { if (i && b.insieme) r.at(-1).push(i); else r.push([i]); return r; }, []);
  const nodo = (b, i, modifica) => `<div class="bl${b.va ? '' : ' no'}${modifica && i === toccato ? ' toccato' : ''}" data-i="${i}" ${modifica ? `draggable="true" tabindex="0" role="button" aria-label="${esc(`${b.fa} ${b.titolo}. Tocca per cambiarlo`)}"` : ''}>
    <span>${b.icona}</span><div><small>${esc(b.fa)}</small><b>${esc(b.titolo)}</b>${b.dettaglio ? `<em>${esc(b.dettaglio)}</em>` : ''}</div><i aria-hidden="true"></i></div>`;
  const varco = (i) => `<li class="bl-varco"><button type="button" data-dove="${i}" class="${dove && !dove.accanto && dove.i === i ? 'scelto' : ''}" aria-label="Aggiungi un blocco qui">＋</button></li>`;

  function flusso(blocchi, quando, testo, modifica = false) {
    const r = righe(blocchi);
    const riga = (g) => `${modifica ? varco(g[0]) : ''}<li class="bl-riga">${g.map((i) => nodo(blocchi[i], i, modifica)).join('')}
      ${modifica ? `<button type="button" class="bl-accanto${dove?.accanto && dove.i === g.at(-1) + 1 ? ' scelto' : ''}" data-accanto="${g.at(-1) + 1}" title="Un blocco qui accanto parte insieme" aria-label="Aggiungi un blocco che parte insieme a questo">＋</button>` : ''}</li>`;
    return `<div class="bl-flusso"><svg aria-hidden="true"></svg><ol><li class="bl-riga"><div class="bl parte"><span>${icona(quando)}</span><div><small>${esc(PARTENZE[quando?.tipo || 'voce'][1])}</small><b>${esc(testo)}</b></div></div></li>
      ${r.map(riga).join('')}${modifica ? varco(blocchi.length) : ''}</ol></div>`;
  }

  // le linee: dal fondo di ogni blocco alla cima di quelli dopo; se sono più d'uno da una parte e dall'altra, passano da un punto solo
  function linee() {
    const f = box.querySelector('.bl-flusso'), svg = f?.querySelector('svg'); if (!svg) return;
    const o = f.getBoundingClientRect(); if (!o.width) return;
    const posti = [...f.querySelectorAll('.bl-riga')].map((r) => [...r.querySelectorAll('.bl')].map((n) => { const x = n.getBoundingClientRect(); return { x: x.left - o.left + x.width / 2, su: x.top - o.top, giu: x.bottom - o.top, i: n.dataset.i ?? 'p' }; }));
    const curva = (x1, y1, x2, y2) => { const m = (y1 + y2) / 2; return `M${x1} ${y1}C${x1} ${m} ${x2} ${m} ${x2} ${y2}`; };
    let fuori = '';
    posti.slice(1).forEach((sotto, n) => {
      const sopra = posti[n], fondo = Math.max(...sopra.map((p) => p.giu)), cima = Math.min(...sotto.map((p) => p.su));
      if (sopra.length > 1 && sotto.length > 1) {
        const cx = o.width / 2, cy = (fondo + cima) / 2;
        sopra.forEach((a) => { fuori += `<path d="${curva(a.x, a.giu, cx, cy)}" data-verso="${sotto.map((b) => b.i).join(' ')}"/>`; });
        sotto.forEach((b) => { fuori += `<path d="${curva(cx, cy, b.x, b.su)}" data-verso="${b.i}"/><circle cx="${b.x}" cy="${b.su}" r="3.5"/>`; });
      } else {
        sopra.forEach((a) => sotto.forEach((b) => { fuori += `<path d="${curva(a.x, a.giu, b.x, b.su)}" data-verso="${b.i}"/>`; }));
        sotto.forEach((b) => { fuori += `<circle cx="${b.x}" cy="${b.su}" r="3.5"/>`; });
      }
    });
    svg.setAttribute('viewBox', `0 0 ${o.width} ${o.height}`); svg.innerHTML = fuori;
    if (giro) box.querySelectorAll('.bl[data-i]').forEach((n) => accendi(+n.dataset.i, giro.stati[+n.dataset.i]));
  }

  // --- la prova: i blocchi si accendono man mano ---
  function accendi(i, stato) {
    const n = box.querySelector(`.bl-flusso .bl[data-i="${i}"]`); if (!n || !stato) return;
    n.classList.remove('aspetta', 'fa', 'fatto', 'chiede', 'nonva'); n.classList.add(stato === 'no' ? 'nonva' : stato);
    n.querySelector('i').textContent = { fatto: '✓', no: '✕', chiede: '?' }[stato] || '';
    box.querySelectorAll('.bl-flusso path').forEach((p) => { if (p.dataset.verso.split(' ').includes(String(i))) p.classList.toggle('acceso', stato !== 'aspetta'); });
  }
  function viva(m) {  // una scena che sta andando avanti (scena_viva): se è quella davanti si vede qui, e restituisce true
    if (!d || bozza || !box.isConnected || scenaScelta()?.chiave !== m.chiave) return false;
    if (giro?.codice !== m.codice) {
      const stati = m.passi.map(() => 'aspetta');
      giro = { codice: m.codice, stati }; stati.forEach((s, i) => accendi(i, s));
      giro.va = unoAllaVolta(stati.length, (i, s) => { stati[i] = s; accendi(i, s); }, () => { const mio = giro; setTimeout(() => { if (giro === mio) { giro = null; disegna(); } }, 3500); });
    }
    giro.va.vai(m.passi.map((p) => p.stato), m.finita);
    return true;
  }

  // --- a sinistra ---
  function lista() {
    const s0 = bozza ? null : scenaScelta();
    const pronte = d.modelli.filter((m) => !d.scene.some((s) => s.nome.toLowerCase() === m.nome.toLowerCase()));
    return `<aside class="bl-lista"><button type="button" class="primario" data-fai="nuova">＋ Nuova scena</button>
      ${d.scene.length ? `<ul>${d.scene.map((s) => `<li class="${s === s0 ? 'scelta' : ''}${s.attiva ? '' : ' spenta'}"><button type="button" data-scegli="${esc(s.chiave)}" ${s === s0 ? 'aria-current="true"' : ''}><span>${icona(s.quando)}</span><b>${esc(grande(s.nome))}</b><small>${esc(grande(s.quando_testo))}</small></button>
        ${s.quando ? `<label title="Parte da sola"><input type="checkbox" role="switch" data-accendi="${esc(s.chiave)}" ${s.attiva ? 'checked' : ''} aria-label="${esc(s.nome)} parte da sola"></label>` : ''}</li>`).join('')}</ul>` : ''}
      ${pronte.length ? `<h3>Pronte da provare</h3><div class="bl-pronte">${pronte.map((m) => `<button type="button" data-modello="${esc(m.nome)}"><span>${m.icona}</span><b>${esc(m.nome)}</b><small>${esc(m.quando_testo ? `Parte ${m.quando_testo}` : 'Quando la chiami')}</small></button>`).join('')}</div>` : ''}</aside>`;
  }

  // --- a destra: la scena scelta, o il banco dove si monta ---
  function vista() {
    const s = scenaScelta();
    if (!s) return `<section class="bl-tavolo vuoto"><h2>Più cose con una parola sola</h2><p>Oppure da sole: quando apri un gioco, a un'ora, o premendo dei tasti. Scegli una scena pronta e cambiala come vuoi, o dimmela: «quando premo Ctrl+Alt+S apri OBS e intanto metti musica lofi».</p></section>`;
    return `<section class="bl-tavolo" data-scena="${esc(s.chiave)}"><header><h2>${esc(grande(s.nome))}</h2><button type="button" class="primario" data-fai="prova">▶ Prova</button><button type="button" data-fai="modifica">✏️ Cambia</button><button type="button" data-fai="togli" aria-label="Togli ${esc(s.nome)}">🗑️</button></header>
      ${errore ? `<p class="bl-errore" role="alert">${esc(errore)}</p>` : ''}${flusso(s.blocchi, s.quando, grande(s.quando_testo))}</section>`;
  }

  function cassetto() {  // il blocco toccato: quando parte, quanto dura, e come cambiarlo
    const b = bozza.blocchi[toccato]; if (!b) return '';
    const scelte = (nome, voci, ora) => `<div class="bl-scelte" role="group" aria-label="${nome}">${voci.map(([v, t]) => `<button type="button" data-${nome === 'Quando parte' ? 'insieme' : 'fino'}="${v}" class="${v === ora ? 'scelto' : ''}">${t}</button>`).join('')}</div>`;
    return `<div class="bl-cassetto"><header><b>${b.icona} ${esc(b.fa)} ${esc(b.titolo)}</b><button type="button" data-via="${toccato}">🗑️ Togli</button><button type="button" data-fai="chiudi-cassetto" aria-label="Chiudi">✕</button></header>
      ${toccato ? scelte('Quando parte', [['', 'Dopo quello sopra'], ['1', 'Insieme a quello prima']], b.insieme ? '1' : '') : ''}
      ${b.con_fine ? scelte('Quanto dura', Object.entries(FINE), b.fino || '') : ''}
      <form class="bl-riscrivi"><label>Come me lo diresti<input value="${esc(b.base)}" maxlength="180" required></label><button>Cambia</button></form></div>`;
  }

  function banco() {
    const q = bozza.quando, tipo = q?.tipo || 'voce';
    const dettaglio = tipo === 'voce' ? `<small>Di' «modalità ${esc((bozza.nome || 'nome').toLowerCase())}» oppure premi ▶.</small>`
      : tipo === 'tasto' ? `<button type="button" class="bl-tasti${ascolto ? ' ascolta' : ''}" data-fai="tasti">${ascolto ? 'Premi adesso i tasti…' : q.tasto ? esc(tastiBelli(q.tasto)) : 'Scegli i tasti'}</button><small>Due tra Ctrl, Alt e Shift più una lettera: per esempio Ctrl + Alt + S. Vale da qualunque programma.</small>`
        : tipo === 'ora' ? `<input type="time" data-ora value="${esc(q.ora || '21:00')}" aria-label="A che ora"><select data-giorni aria-label="In quali giorni">${Object.entries(d.giorni).map(([k, v]) => `<option value="${k}" ${q.giorni === k ? 'selected' : ''}>${esc(v)}</option>`).join('')}</select>`
          : `<select data-quale aria-label="Quale gioco"><option value="">Qualsiasi gioco</option>${d.giochi.map((g) => `<option ${q.gioco === g ? 'selected' : ''}>${esc(g)}</option>`).join('')}</select>`;
    const testo = { voce: `«Modalità ${(bozza.nome || '…').toLowerCase()}»`, tasto: q?.tasto ? tastiBelli(q.tasto) : 'Scegli i tasti', ora: `Alle ${q?.ora || '21:00'}`, gioco_aperto: grande(q?.gioco || 'un gioco qualsiasi'), gioco_chiuso: grande(q?.gioco || 'un gioco qualsiasi') }[tipo];
    return `<section class="bl-tavolo bl-banco"><header><input data-nome maxlength="40" value="${esc(bozza.nome)}" placeholder="Come la chiamiamo?" aria-label="Nome della scena">
        <button type="button" class="primario" data-fai="salva" ${bozza.blocchi.length ? '' : 'disabled'}>Salva</button><button type="button" data-fai="chiudi">Lascia stare</button></header>
      ${errore ? `<p class="bl-errore" role="alert">${esc(errore)}</p>` : ''}
      <div class="bl-scelte" role="group" aria-label="Quando parte la scena">${Object.entries(PARTENZE).filter(([k]) => k !== 'tasto' || d.tasti).map(([k, [i, n]]) => `<button type="button" data-tipo="${k}" class="${k === tipo ? 'scelto' : ''}">${i} ${esc(n)}</button>`).join('')}</div><div class="bl-dettaglio">${dettaglio}</div>
      ${flusso(bozza.blocchi, q, testo, true)}
</section>`;
  }

  function strumenti() {  // a sinistra mentre si monta: il blocco toccato, quello che si sta aggiungendo, o tutti quelli da aggiungere
    const c = chiesto === null ? null : TAVOLOZZA[chiesto][2];
    const posto = !dove ? '' : dove.accanto ? 'Il blocco parte insieme a quelli della riga scelta.' : dove.i >= bozza.blocchi.length ? '' : `Il blocco va prima di «${bozza.blocchi[dove.i].titolo}».`;
    return `<aside class="bl-lista">${toccato >= 0 ? cassetto() : c ? `<form class="bl-chiede"><label>${TAVOLOZZA[chiesto][0]} ${esc(c.chiede)}<input type="${c.tipo || 'text'}" ${c.tipo ? 'min="0" max="600"' : 'maxlength="160"'} placeholder="${esc(c.esempio)}" required></label><button class="primario">＋ Aggiungi</button><button type="button" data-fai="annulla-blocco">Annulla</button></form>`
      : `<h3>Aggiungi un blocco</h3><div class="bl-tavolozza">${posto ? `<p>${esc(posto)} <button type="button" data-fai="in-fondo">Mettilo in fondo</button></p>` : ''}${TAVOLOZZA.map(([i, n], k) => `<button type="button" data-blocco="${k}">${i} ${esc(n)}</button>`).join('')}</div>`}</aside>`;
  }

  function disegna() {
    if (!d) return;
    const su = box.querySelector('.bl-lista')?.scrollTop || 0;
    box.innerHTML = `<div class="bl-due${bozza ? ' monta' : ''}">${bozza ? strumenti() + banco() : lista() + vista()}</div>`;
    box.querySelector('.bl-lista').scrollTop = su; linee();
  }
  const manda = async (dati) => {
    const r = await post('/api/scene', dati).catch(() => ({ errore: 'Il PC non risponde.' }));
    errore = r.errore || '';
    if (r.scene) d = completa(r);
    return r;
  };
  const leggiBanco = () => {  // quello che ha scritto nei campi resta anche se il disegno si rifà
    const v = (s) => box.querySelector(s)?.value;
    if (v('[data-nome]') !== undefined) bozza.nome = v('[data-nome]').trim();
    if (bozza.quando?.tipo === 'ora') { bozza.quando.ora = v('[data-ora]') || '21:00'; bozza.quando.giorni = v('[data-giorni]') || 'tutti'; }
    else if (bozza.quando?.tipo.startsWith('gioco')) bozza.quando.gioco = v('[data-quale]') ?? bozza.quando.gioco;
  };
  // togliere e mettere un blocco senza lasciare «insieme» a niente chi gli stava accanto
  const stacca = (i) => { const [b] = bozza.blocchi.splice(i, 1); if (!b.insieme && bozza.blocchi[i]?.insieme) bozza.blocchi[i].insieme = false; return b; };
  const innesta = (i, blocchi, accanto) => { blocchi.forEach((b, n) => { if (!n) b.insieme = accanto && i > 0; }); bozza.blocchi.splice(i, 0, ...blocchi); if (bozza.blocchi[0]) bozza.blocchi[0].insieme = false; };
  const capisci = async (passo) => {
    const r = await manda({ azione: 'capisci', testo: passo });
    const buoni = (r.blocchi || []).filter((b) => b.va).map(completo);
    if (!buoni.length) errore = errore || `«${passo}» in una scena non lo posso fare da sola.`;
    return buoni;
  };
  const aggiungi = async (passo) => {
    const buoni = await capisci(passo);
    if (buoni.length && bozza.blocchi.length + buoni.length > d.massimo) errore = `Al massimo ${d.massimo} blocchi.`;
    else if (buoni.length) {
      const i = Math.min(dove?.i ?? bozza.blocchi.length, bozza.blocchi.length);
      innesta(i, buoni, !!dove?.accanto || (!dove && buoni[0].insieme)); chiesto = null; errore = '';
      dove = dove && !dove.accanto && i < bozza.blocchi.length - buoni.length ? { i: i + buoni.length } : null;
    }
    disegna();
  };
  const cambia = (b) => { bozza = b; chiesto = dove = ascolto = giro = null; toccato = -1; errore = ''; disegna(); };

  box.addEventListener('click', async (e) => {
    const n = e.target.closest('.bl[data-i]'), b = e.target.closest('button');
    if (bozza) leggiBanco();
    if (!b) { if (n && bozza) { toccato = toccato === +n.dataset.i ? -1 : +n.dataset.i; chiesto = null; disegna(); box.querySelector('.bl-cassetto')?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); } return; }
    const t = b.dataset, s = bozza ? null : scenaScelta();
    if (t.scegli !== undefined) { scelta = t.scegli; cambia(null); return; }
    if (t.modello) { const m = d.modelli.find((x) => x.nome === t.modello); cambia({ nome: m.nome, quando: m.quando ? { ...m.quando } : null, blocchi: m.blocchi.map((x) => ({ ...x })), chiave: '' }); return; }
    if (t.tipo) {
      bozza.quando = t.tipo === 'voce' ? null : t.tipo === 'ora' ? { tipo: 'ora', ora: '21:00', giorni: 'tutti' } : t.tipo === 'tasto' ? { tipo: 'tasto', tasto: bozza.quando?.tasto || '' } : { tipo: t.tipo, gioco: bozza.quando?.gioco || '' };
      ascolto = null; disegna(); return;
    }
    if (t.dove !== undefined || t.accanto !== undefined) {
      const nuovo = t.dove !== undefined ? { i: +t.dove, accanto: false } : { i: +t.accanto, accanto: true };
      dove = dove && dove.i === nuovo.i && dove.accanto === nuovo.accanto ? null : nuovo; toccato = -1; chiesto = null; disegna();
      box.querySelector('.bl-tavolozza')?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); return;
    }
    if (t.blocco) {
      const k = +t.blocco, x = TAVOLOZZA[k][2]; errore = '';
      if (x.passo) { aggiungi(x.passo); return; }
      chiesto = k; disegna(); box.querySelector('.bl-chiede input')?.focus(); return;
    }
    if (t.via) { stacca(+t.via); if (bozza.blocchi[0]) bozza.blocchi[0].insieme = false; toccato = -1; dove = null; disegna(); return; }
    if (t.insieme !== undefined) { bozza.blocchi[toccato].insieme = !!t.insieme; disegna(); return; }
    if (t.fino !== undefined) { const x = bozza.blocchi[toccato]; x.fino = t.fino; [x.dettaglio] = t.fino ? [FINE[t.fino].toLowerCase()] : [x.senza_fine ?? '']; disegna(); return; }
    switch (t.fai) {
      case 'nuova': cambia({ nome: '', quando: null, blocchi: [], chiave: '' }); box.querySelector('[data-nome]').focus(); break;
      case 'modifica': cambia({ nome: s.nome, quando: s.quando ? { ...s.quando } : null, blocchi: s.blocchi.map((x) => ({ ...x })), chiave: s.chiave }); break;
      case 'annulla-blocco': chiesto = null; errore = ''; disegna(); break;
      case 'chiudi-cassetto': toccato = -1; disegna(); break;
      case 'in-fondo': dove = null; disegna(); break;
      case 'tasti': ascolto = !ascolto; disegna(); box.querySelector('.bl-tasti').focus(); break;
      case 'chiudi': cambia(null); break;
      case 'prova': { b.disabled = true; const r = await manda({ azione: 'prova', nome: s.chiave }); if (b.isConnected) b.disabled = false; if (r.testo) dillo(r.testo); if (errore) disegna(); break; }
      case 'togli':
        if (t.sicuro) { await manda({ azione: 'togli', nome: s.chiave }); scelta = ''; disegna(); } else { t.sicuro = '1'; b.textContent = 'Tolgo?'; setTimeout(() => { if (b.isConnected) { delete t.sicuro; b.textContent = '🗑️'; } }, 3000); }
        break;
      case 'salva': {
        if (!bozza.nome) { errore = 'Dalle un nome, così puoi chiamarla.'; disegna(); box.querySelector('[data-nome]').focus(); return; }
        const r = await manda({ azione: 'salva', nome: bozza.nome, quando: bozza.quando, passi: bozza.blocchi.map(inTesto), chiave: bozza.chiave });
        if (r.errore) { disegna(); break; }
        scelta = r.chiave || ''; cambia(null); if (r.avviso) { errore = r.avviso; disegna(); }
        break;
      }
      default: break;
    }
  });
  box.addEventListener('submit', async (e) => {
    e.preventDefault(); leggiBanco(); const v = e.target.querySelector('input').value.trim(); if (!v) return;
    if (!e.target.matches('.bl-riscrivi')) { aggiungi(TAVOLOZZA[chiesto][2].fai(v)); return; }
    const vecchio = bozza.blocchi[toccato], [nuovo] = await capisci(v);  // riscritto: resta al suo posto, con la sua durata se può averla
    if (nuovo) { bozza.blocchi[toccato] = { ...nuovo, insieme: vecchio.insieme, ...(nuovo.con_fine && !nuovo.fino && vecchio.fino ? { fino: vecchio.fino, dettaglio: vecchio.dettaglio } : {}) }; toccato = -1; }
    disegna();
  });
  box.addEventListener('change', async (e) => {
    if ('accendi' in e.target.dataset) { await manda({ azione: 'accendi', nome: e.target.dataset.accendi, si: e.target.checked }); if (!bozza) disegna(); }
    else if (bozza && !e.target.closest('form')) { leggiBanco(); disegna(); }
  });

  // spostare un blocco: trascinandolo su un ＋ (o su un altro blocco, per farlo partire insieme), o con le frecce quando è scelto
  let preso = -1;
  const sposta = (da, a, accanto) => {
    leggiBanco(); const b = stacca(da); innesta(a > da ? a - 1 : a, [b], accanto); toccato = -1; dove = null; disegna();
    box.querySelector(`.bl[data-i="${bozza.blocchi.indexOf(b)}"]`)?.focus();
  };
  const posa = (e) => { const v = e.target.closest('[data-dove]'), a = e.target.closest('[data-accanto]'), n = e.target.closest('.bl[data-i]'); return v ? [v, +v.dataset.dove, false] : a ? [a, +a.dataset.accanto, true] : n && +n.dataset.i !== preso ? [n, +n.dataset.i + 1, true] : null; };
  const pulisci = () => box.querySelectorAll('.sopra').forEach((x) => x.classList.remove('sopra'));
  box.addEventListener('dragstart', (e) => { preso = +(e.target.closest?.('.bl[data-i]')?.dataset.i ?? -1); e.dataTransfer.effectAllowed = 'move'; if (preso >= 0) setTimeout(() => box.querySelector('.bl-flusso')?.classList.add('trascina')); });
  box.addEventListener('dragover', (e) => { const p = preso >= 0 && posa(e); pulisci(); if (p) { e.preventDefault(); p[0].classList.add('sopra'); } });
  box.addEventListener('drop', (e) => { const p = preso >= 0 && posa(e); if (p) { e.preventDefault(); sposta(preso, p[1], p[2]); } preso = -1; });
  box.addEventListener('dragend', () => { preso = -1; pulisci(); box.querySelector('.bl-flusso')?.classList.remove('trascina'); });
  box.addEventListener('keydown', (e) => {
    if (ascolto) {  // la combinazione di tasti che la fa partire
      if (e.key === 'Tab') return;
      e.preventDefault(); e.stopPropagation();
      if (e.key === 'Escape') { ascolto = null; disegna(); return; }
      const tasto = /^Key(.)$/.exec(e.code)?.[1] || /^Digit(\d)$/.exec(e.code)?.[1] || /^F\d{1,2}$/.exec(e.code)?.[0]; if (!tasto) return;
      leggiBanco(); bozza.quando.tasto = [e.ctrlKey && 'ctrl', e.altKey && 'alt', e.shiftKey && 'shift', tasto.toLowerCase()].filter(Boolean).join('+'); ascolto = null; errore = ''; disegna(); return;
    }
    const i = bozza && e.target.matches?.('.bl[data-i]') ? +e.target.dataset.i : -1; if (i < 0) return;
    const r = righe(bozza.blocchi), n = r.findIndex((g) => g.includes(i));
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); leggiBanco(); toccato = i; disegna(); box.querySelector('.bl-cassetto button')?.focus(); }
    else if (e.key === 'ArrowUp' && (n > 0 || r[n].length > 1)) { e.preventDefault(); sposta(i, r[n].length > 1 ? r[n][0] : r[n - 1][0], false); }
    else if (e.key === 'ArrowDown' && (n < r.length - 1 || r[n].length > 1)) { e.preventDefault(); sposta(i, r[n].length > 1 ? r[n].at(-1) + 1 : r[n + 1].at(-1) + 1, false); }
    else if (e.key === 'Delete') { leggiBanco(); stacca(i); if (bozza.blocchi[0]) bozza.blocchi[0].insieme = false; toccato = -1; disegna(); }
  });

  const ridisegna = async () => { if (bozza) return; const r = await get('/api/scene').catch(() => null); if (r) { d = completa(r); disegna(); } else if (!d) box.innerHTML = '<p class="vuota">Questa parte arriva al prossimo riavvio di Morgana.</p>'; };
  new ResizeObserver(() => linee()).observe(box);
  ridisegna();
  return { ridisegna, viva };
}

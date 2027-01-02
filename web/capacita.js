// Le capacità su misura: le funzioni che Morgana impara da sola per chi la usa (vedi morgana/capacita.py). Qui ci sono il
// pannello (cosa sa fare, cosa potrebbe imparare, se impara di sua iniziativa) e il risultato di una capacità: la foto con i
// punti segnati, che si accendono insieme alla loro spiegazione, l'ologramma a pezzi, i file da aprire.
import { crea, esc, prove, cartaLavoro } from '/static/migliorie.js';

const LIVELLI = { alto: 'da cambiare', medio: 'da controllare', basso: 'consiglio', ok: 'va bene' };
const MODI = [['si', 'Le imparo e te lo dico'], ['chiedi', 'Prima te lo chiedo'], ['no', 'Solo se me lo chiedi']];

export function capacita({ apriPannello, pannelloAperto, get, post, schede, invia, prepara, scegliFile, inHtml, urlSicuro, avvisa, rispondi, regala }) {
  let stato = { elenco: [], lavoro: null, passi: [], idee: null, da_sola: 'si' }, corpo = null, guarda = null, bozza = '', aperta = '', cerca = false;
  let diario = { novita: [], domande: [], telefono: true, computer: null }, tutteLeNovita = false;
  const aperti = new Set();  // le parti che si aprono e si chiudono («Novità», «Cosa vedo su questo computer»)

  async function azione(cosa, dati = {}) {
    const r = await post('/api/capacita', { azione: cosa, ...dati }).catch(() => ({ errore: 'Non riesco a parlare con il PC.' }));
    if (r.elenco) nuovo(r);
    if (r.errore && corpo?.isConnected) { const p = corpo.querySelector('.mg-errore'); p.textContent = r.errore; p.hidden = false; }
    return r;
  }

  // --- Il pannello ----------------------------------------------------------------------------------------------------------
  const vuole = (c) => (c.entrata?.foto ? '📎 una foto, un disegno o un PDF' : c.entrata?.file?.length ? `📎 un file ${c.entrata.file.slice(0, 4).join(' ')}` : '');
  const quando = (t) => new Date(t * 1000).toLocaleDateString('it-IT', { day: 'numeric', month: 'long' });
  function carta(c) {
    const accesa = c.stato === 'attiva', su = aperta === c.id;
    return `<article class="mg-carta cp-carta${accesa ? '' : ' spenta'}" data-id="${esc(c.id)}">
      <div class="cp-testa"><span class="mg-ico">${esc(c.icona)}</span><div><h3>${esc(c.nome)}</h3><p>${esc(c.descrizione)}</p></div>
        <button class="mg-leva" role="switch" aria-checked="${accesa}" aria-label="${esc(c.nome)}" data-fai="${accesa ? 'spegni' : 'accendi'}"></button></div>
      ${accesa ? `<div class="cp-frasi">${vuole(c) ? `<small>${c.serve_file ? 'Vuole' : 'Se vuoi, anche con'} ${esc(vuole(c))}</small>` : ''}${(c.quando || []).slice(0, su ? 5 : 2).map((f) => `<button data-frase="${esc(f)}" title="Scrivila nella chat">«${esc(f)}»</button>`).join('')}</div>` : ''}
      ${su ? `<div class="cp-dentro">${c.foto ? `<img src="/api/capacita/${esc(c.id)}/foto?v=${c.versione}" alt="Il risultato della prova di «${esc(c.nome)}»" loading="lazy">` : ''}
        <p class="mg-nota">${c.nata === 'da sola' ? `L'ho imparata da sola il ${quando(c.creata)}${c.motivo ? `, ${esc(c.motivo)}` : ''}.` : c.nata === 'regalo' ? `Me l'hanno regalata il ${quando(c.creata)}: qui ha superato le sue prove.` : `L'ho imparata il ${quando(c.creata)}, perché me l'hai chiesto.`}
          Versione ${c.versione}${c.versione > 1 ? ` (${esc(c.perche)})` : ''}, usata ${c.usi === 1 ? 'una volta' : `${c.usi} volte`}${c.secondi >= 1 ? `, ci metto circa ${Math.round(c.secondi) === 1 ? 'un secondo' : `${Math.round(c.secondi)} secondi`}` : ''}.${c.limiti ? ` ${esc(c.limiti)}` : ''}</p>
        ${c.corretto?.length ? `<p class="mg-nota">📝 Quello che mi hai corretto: ${c.corretto.map((x) => `«${esc(x)}»`).join(', ')}</p>` : ''}
        <h4>Le prove che ha superato</h4>${prove(c.prove)}${c.dubbi ? `<p class="mg-nota">🔎 Si può fare ancora meglio: ${esc(c.dubbi)}</p>` : ''}
        <div class="mg-tasti"><button data-fai="migliora">✏️ Migliora</button>${c.indietro ? '<button data-fai="annulla">↶ Versione di prima</button>' : ''}<button data-fai="regala" title="Un file per un amico, senza niente di tuo dentro">🎁 Regala</button><button data-fai="metti_via" title="Non la uso: la ricordo, e se la richiedi torna subito">📦 Metti via</button></div></div>` : ''}
      <button class="cp-piu" data-fai="apri" aria-expanded="${su}">${su ? 'Chiudi' : 'Com\'è fatta'}</button></article>`;
  }
  const giorno = (t) => { const g = Math.floor((new Date().setHours(0, 0, 0, 0) - new Date(t * 1000).setHours(0, 0, 0, 0)) / 864e5); return g <= 0 ? 'oggi' : g === 1 ? 'ieri' : quando(t); };
  function mostraDomande() {
    return diario.domande.map((x) => `<section class="cp-domanda"><p>${esc(x.domanda)}</p><div class="mg-tasti">
      <button class="primario" data-risposta="si" data-codice="${esc(x.codice)}">${esc(x.si)}</button><button data-risposta="no" data-codice="${esc(x.codice)}">${esc(x.no)}</button></div></section>`).join('');
  }
  function mostraNovita() {
    if (!diario.novita.length) return '';
    const quali = tutteLeNovita ? diario.novita : diario.novita.slice(0, 6), altre = diario.novita.length - quali.length;
    return `<details class="cp-parte" data-parte="novita" ${aperti.has('novita') ? 'open' : ''}><summary>✨ Novità <small>${esc(giorno(diario.novita[0].ts))}</small></summary>
      <ul class="cp-novita">${quali.map((x) => `<li><span>${esc(x.icona)}</span><p>${esc(x.riga)}</p><small>${esc(giorno(x.ts))}</small></li>`).join('')}</ul>
      ${altre > 0 ? `<button data-fai="tutte">Mostra ${altre === 1 ? 'un\'altra' : `altre ${altre}`}</button>` : ''}</details>`;
  }
  function mostraComputer() {
    const pc = diario.computer;
    return pc ? `<details class="cp-parte" data-parte="computer" ${aperti.has('computer') ? 'open' : ''}><summary>🖥 Cosa vedo su questo computer <small>${esc(pc.frase)}</small></summary>
      <dl class="cp-pc">${pc.righe.map(([i, n, v]) => `<div><dt>${esc(i)} ${esc(n)}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>
      <p class="mg-nota">Ogni funzione la faccio al meglio per questi componenti e questi programmi. Se cambi qualcosa me ne accorgo da sola, e riprovo quelle che ho già.</p></details>` : '';
  }
  function mostraIdee() {
    const i = stato.idee, nomi = new Set(stato.elenco.map((c) => c.nome.toLowerCase()));
    const elenco = (i?.elenco || []).map((x, n) => [x, n]).filter(([x]) => !nomi.has(x.titolo.toLowerCase()));
    return `<section class="cp-idee"><h3>Di cosa ti occupi?</h3>
      <form data-idee><input name="mestiere" maxlength="200" value="${esc(i?.mestiere || '')}" placeholder="Es. «sono un architetto», «studio chimica», «programmo in Python»" aria-label="Il tuo lavoro o il tuo studio">
        <button ${cerca ? 'disabled' : ''}>${cerca ? 'Ci penso…' : 'Dammi idee'}</button></form>
      ${elenco.length ? `<div class="cp-griglia">${elenco.map(([x, n]) => `<article class="cp-idea"><b>${esc(x.icona)} ${esc(x.titolo)}</b><p>${esc(x.perche)}</p>
        <button data-idea="${n}">Imparala</button></article>`).join('')}</div>` : ''}</section>`;
  }
  function disegna() {
    if (!corpo?.isConnected) return;
    const campo = corpo.querySelector('form[data-impara] input'), mestiere = corpo.querySelector('[name="mestiere"]'), fuoco = document.activeElement;
    if (campo) bozza = campo.value;
    const scritto = mestiere?.value, dove = fuoco === campo ? 'form[data-impara] input' : fuoco === mestiere ? '[name="mestiere"]' : '';
    corpo.innerHTML = `<form data-impara><input maxlength="900" placeholder="${guarda ? 'Cosa devo cambiare, o cosa ho sbagliato?' : 'Cosa imparo a fare? Es. «controlla le mie piante e segna cosa cambiare»'}" aria-label="Cosa imparare">
        <button class="primario">${guarda ? 'Migliora' : 'Imparala'}</button></form>
      <p class="mg-errore" role="alert" hidden></p>
      ${guarda ? `<p class="mg-nota">Miglioro «${esc(guarda.nome)}»: la versione di adesso resta finché quella nuova non supera le prove, e poi si può tornare indietro. <button data-fai="lascia">Lascia stare</button></p>` : ''}
      ${mostraDomande()}
      ${stato.lavoro ? cartaLavoro(stato.lavoro, stato.passi) : ''}
      ${stato.coda?.length ? `<p class="cp-poi">Poi imparo: ${stato.coda.map((x) => `«${esc(x)}»`).join(', ')}</p>` : ''}
      ${stato.elenco.map(carta).join('') || (stato.lavoro ? '' : '<p class="cp-vuoto">Non ho ancora imparato niente di tuo. Dimmi di cosa ti occupi, o cosa ti farebbe comodo.</p>')}
      ${mostraNovita()}
      ${mostraIdee()}
      <fieldset class="cp-modo"><legend>Quando noto che ti serve una funzione nuova, o che una si può fare meglio</legend>${MODI.map(([v, t]) => `<label><input type="radio" name="da_sola" value="${v}" ${stato.da_sola === v ? 'checked' : ''}>${t}</label>`).join('')}
        <label class="cp-tel"><input type="checkbox" name="telefono" ${diario.telefono ? 'checked' : ''}>📱 Le domande mandamele anche sul telefono</label></fieldset>
      ${mostraComputer()}
      <p class="mg-nota">Le scrivo e le provo io, e tengo solo quelle che superano le prove e restano dentro la legge. Stanno su questo PC: ogni Morgana impara cose diverse. Girano in un recinto chiuso: vedono solo quello che dai loro e non possono toccare il PC.</p>`;
    corpo.querySelector('form[data-impara] input').value = bozza;
    if (scritto != null) corpo.querySelector('[name="mestiere"]').value = scritto;
    if (dove) corpo.querySelector(dove).focus();
  }
  function apri(id, novita) {
    if (id) aperta = id;
    if (novita) aperti.add('novita');
    corpo = crea('div', 'migliorie cp');
    corpo.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (e.target.matches('[data-idee]')) {
        const richiesta = e.target.mestiere.value.trim();
        if (!richiesta || cerca) return;
        cerca = true; disegna();
        const r = await azione('idee', { richiesta });
        cerca = false; if (!r.errore) disegna(); else { const b = corpo.querySelector('[data-idee] button'); if (b) { b.disabled = false; b.textContent = 'Dammi idee'; } }
        return;
      }
      const campo = corpo.querySelector('form[data-impara] input'), richiesta = campo.value.trim();
      if (!richiesta) return;
      const r = await azione(guarda ? 'migliora' : 'impara', { id: guarda?.id, richiesta });
      if (!r.errore) { bozza = ''; guarda = null; const c = corpo.querySelector('form[data-impara] input'); if (c) c.value = ''; disegna(); }
    });
    corpo.addEventListener('change', (e) => {
      if (e.target.name === 'da_sola') azione('da_sola', { stato: e.target.value });
      if (e.target.name === 'telefono') { diario.telefono = e.target.checked; post('/api/approvazioni', { telefono: e.target.checked }).catch(() => {}); }
    });
    corpo.addEventListener('toggle', (e) => { const p = e.target.dataset?.parte; if (p) { if (e.target.open) aperti.add(p); else aperti.delete(p); } }, true);
    corpo.addEventListener('click', async (e) => {
      const b = e.target.closest('button[data-fai],button[data-frase],button[data-idea],button[data-risposta]');
      if (!b) return;
      e.preventDefault();
      const uno = b.closest('[data-id]')?.dataset.id, c = stato.elenco.find((x) => x.id === uno), fai = b.dataset.fai;
      if (b.dataset.frase) { prepara(b.dataset.frase); if (c?.serve_file) scegliFile(); return; }
      if (b.dataset.idea) { b.disabled = true; const i = stato.idee.elenco[Number(b.dataset.idea)]; azione('impara', { richiesta: `${i.titolo}: ${i.richiesta}` }); return; }
      if (b.dataset.risposta) { b.parentElement.querySelectorAll('button').forEach((x) => { x.disabled = true; }); await rispondi(b.dataset.codice, b.dataset.risposta === 'si'); aggiorna(); return; }
      if (fai === 'tutte') { tutteLeNovita = true; disegna(); return; }
      if (fai === 'lascia') { guarda = null; bozza = ''; corpo.querySelector('form[data-impara] input').value = ''; disegna(); return; }
      if (fai === 'apri') { aperta = aperta === uno ? '' : uno; disegna(); return; }
      if (fai === 'regala') { regala(uno); return; }
      if (fai === 'migliora') { guarda = c; disegna(); corpo.querySelector('form[data-impara] input').focus(); corpo.scrollIntoView({ block: 'start' }); return; }
      b.disabled = true; azione(fai, { id: uno });
    });
    const tutto = crea('div'); tutto.append(schede('capacita'), corpo);
    apriPannello('🧩 Migliorie', tutto);
    disegna(); aggiorna();
  }

  // --- Il risultato di una capacità --------------------------------------------------------------------------------------------
  function testoInHtml(t) {  // come le schede, più i blocchi di codice (con le differenze colorate)
    return String(t || '').split(/```(\w*)\n([\s\S]*?)\n?```/g).map((p, i, tutti) => {
      if (i % 3 === 0) return inHtml(p);
      if (i % 3 === 1) return '';
      return `<pre class="cp-codice">${p.split('\n').map((r) => `<span class="${tutti[i - 1] === 'diff' ? (r[0] === '+' ? 'piu' : r[0] === '-' ? 'meno' : r.startsWith('@@') ? 'salto' : '') : ''}">${esc(r) || ' '}</span>`).join('')}</pre>`;
    }).join('');
  }
  function fotoSegnata(f) {
    const figura = crea('figure', 'cp-foto'), quadro = crea('div', 'cp-quadro'), im = crea('img');
    im.src = urlSicuro(f.punti.length && f.pulita ? f.pulita : f.url); im.alt = f.descrizione || 'Il risultato';
    quadro.append(im); figura.append(quadro);
    for (const p of f.punti) {
      if (!p.riquadro) continue;
      const [y0, x0, y1, x1] = p.riquadro.map((v) => v / 10), b = crea('button', `cp-punto ${p.livello}`);
      b.style.cssText = `left:${x0}%;top:${y0}%;width:${x1 - x0}%;height:${y1 - y0}%`;
      b.dataset.n = p.n; b.title = p.titolo; b.setAttribute('aria-label', `Punto ${p.n}: ${p.titolo}`);
      b.append(crea('b', '', p.n)); quadro.append(b);
    }
    if (f.descrizione && !f.punti.length) figura.append(crea('figcaption', '', f.descrizione));
    return figura;
  }
  function mostra(u) {
    const box = crea('div', 'cp-risultato'), vista = crea('div', 'cp-vista'), testo = crea('div', 'cp-testo v-testo scheda');
    const punti = u.immagini.flatMap((f) => f.punti || []), ologramma = u.ologrammi[0];
    u.immagini.forEach((f) => vista.append(fotoSegnata({ ...f, punti: f.punti || [] })));
    const apriOlogramma = (o) => {  // la stessa pagina di sempre, già smontata: i comandi a voce («smonta», «avvicina») valgono anche qui
      const c = crea('div', 'ologramma'), f = crea('iframe');
      f.src = `/static/ologramma.html?${new URLSearchParams({ pc: '1', modello: o.url, vista: 'componi' })}`;
      f.allow = 'camera; xr-spatial-tracking; fullscreen'; f.title = `Ologramma: ${o.nome}`;
      c.append(f); vista.querySelector('.ologramma')?.remove(); vista.prepend(c); box.classList.add('con-vista');
    };
    if (ologramma && !u.immagini.length) apriOlogramma(ologramma);
    if (vista.childElementCount) { box.classList.add('con-vista'); }
    // i punti: la spiegazione e il segno sulla foto si accendono insieme
    const parole = punti.length ? String(u.testo).split('\n').filter((r) => !punti.some((p) => r.startsWith(`${p.n}. **${p.titolo}**`))).join('\n') : u.testo;
    testo.innerHTML = `${u.riparata ? '<p class="cp-riparata">🔧 Era andata in errore: l\'ho riparata da sola.</p>' : ''}${punti.length ? '' : testoInHtml(parole)}`;
    if (punti.length) {
      const ol = crea('ol', 'cp-punti');
      ol.innerHTML = punti.map((p) => `<li><button data-n="${p.n}" class="${esc(p.livello)}"><b>${p.n}</b><span><strong>${esc(p.titolo)}</strong><em>${LIVELLI[p.livello] || ''}</em>
        ${p.perche ? `<span>${esc(p.perche)}</span>` : ''}${p.cosa_fare ? `<span class="fai">→ ${esc(p.cosa_fare)}</span>` : ''}</span></button></li>`).join('');
      testo.append(ol); testo.insertAdjacentHTML('beforeend', testoInHtml(parole));
    }
    if (u.limiti) testo.append(crea('p', 'cp-limiti', `ⓘ ${u.limiti}`));
    const accendi = (n, porta) => {
      box.querySelectorAll('.cp-punto, .cp-punti button').forEach((b) => b.classList.toggle('acceso', b.dataset.n === n));
      box.classList.toggle('scelto', !!n);
      if (porta) box.querySelector(`.cp-punti button[data-n="${n}"]`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    };
    let fisso = '';
    box.addEventListener('pointerover', (e) => { if (!fisso) { const b = e.target.closest('[data-n]'); accendi(b?.dataset.n || '', false); } });
    box.addEventListener('focusin', (e) => { const b = e.target.closest('[data-n]'); if (b && !fisso) accendi(b.dataset.n, false); });
    box.addEventListener('click', (e) => {
      const b = e.target.closest('[data-n]'); if (!b) return;
      fisso = fisso === b.dataset.n ? '' : b.dataset.n; accendi(fisso, b.classList.contains('cp-punto'));
    });
    if (u.file.length) {
      const ul = crea('ul', 'cp-file');
      for (const f of u.file) {
        const li = crea('li'), via = (t, fn) => { const b = crea('button', '', t); b.onclick = fn; return b; };
        const apriFile = (cartella) => post('/api/apri_documento', { percorso: f.percorso, cartella }).then((r) => { if (r?.errore) avvisa(r.errore); }).catch(() => {});
        const scarica = crea('a', '', '⬇️'); scarica.href = urlSicuro(f.url); scarica.download = f.nome; scarica.title = 'Scarica';
        li.append(crea('span', '', `📄 ${f.nome}`), via('Apri', () => apriFile(false)), via('Cartella', () => apriFile(true)), scarica);
        ul.append(li);
      }
      testo.append(ul);
    }
    const no = crea('form', 'cp-no'), campo = crea('input'); campo.placeholder = 'Qualcosa non va? Dimmelo e la miglioro'; campo.maxLength = 600; campo.setAttribute('aria-label', 'Cosa non va');
    no.append(campo, crea('button', '', 'Migliorala'));
    no.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (!campo.value.trim()) return;
      const r = await post('/api/capacita', { azione: 'migliora', id: u.id, richiesta: campo.value.trim() }).catch(() => ({ errore: 'Non riesco a parlare con il PC.' }));
      if (r.errore) { avvisa(r.errore); return; }
      nuovo(r); apri(u.id);
    });
    testo.append(no);
    if (vista.childElementCount) box.append(vista);
    box.append(testo);
    const tasti = u.ologrammi.map((o) => { const b = crea('button', '', `🛸 ${u.ologrammi.length > 1 ? o.nome : 'Ologramma'}`); b.onclick = () => apriOlogramma(o); return b; });
    const leggi = crea('button', '', '🔊 Leggimela'); leggi.onclick = () => invia('Leggimi la scheda');
    const intero = crea('button', '', '⛶'); intero.title = 'A tutto schermo'; intero.onclick = () => (vista.querySelector('iframe') || vista).requestFullscreen?.().catch(() => {});
    apriPannello(`${u.icona} ${u.nome}`, box, [...(u.ologrammi.length > 1 || (ologramma && u.immagini.length) ? tasti : []), ...(vista.childElementCount ? [intero] : []), leggi]);
  }

  function nuovo(s) { stato = { ...stato, ...s }; if (pannelloAperto()) disegna(); }
  async function aggiorna() {
    if (!corpo?.isConnected) return;
    try { const [s, d] = await Promise.all([get('/api/capacita'), get('/api/crescita')]); diario = { ...diario, ...d }; nuovo(s); } catch { /* il PC si sta riavviando */ }
  }
  function domanda(codice) { diario.domande = diario.domande.filter((x) => x.codice !== codice); if (pannelloAperto()) disegna(); }  // ha già risposto altrove
  return { apri, mostra, nuovo, aggiorna, domanda };
}

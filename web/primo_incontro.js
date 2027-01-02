// Il primo incontro: quattro domande per partire solo con quello che serve (vedi morgana/conoscersi.py). E i regali: una funzione
// imparata da mandare a un amico, o ricevuta (morgana/regalo.py).
import { crea, esc } from '/static/migliorie.js';

const INIZIATIVA = [['si', 'Sì, imparale e poi dimmelo'], ['chiedi', 'Prima chiedimelo'], ['no', 'No, solo se te lo chiedo io']];

export function primoIncontro({ apriPannello, chiudiPannello, allaChiusura, get, post, avvisa }) {
  async function apri(poi = null) {
    let s;
    try { s = await get('/api/conoscersi'); } catch { poi?.(); return; }
    const scelti = new Set(s.scelti), toccati = new Set();
    let chi = s.occupazione, finito = false;
    const box = crea('form', 'migliorie pi');
    box.innerHTML = `<p class="pi-ciao">Ciao, sono Morgana. Quattro domande e parto solo con quello che ti serve: il resto lo so fare, ma dorme finché non me lo chiedi.</p>
      <label class="pi-domanda"><span>Come ti chiami?</span><input name="nome" maxlength="30" autocomplete="off" value="${esc(s.nome)}" placeholder="Il tuo nome"></label>
      <fieldset class="pi-domanda"><legend>Di cosa ti occupi?</legend><div class="pi-scelte">${s.occupazioni.map((o) => `<button type="button" data-chi="${esc(o.id)}" aria-pressed="${o.id === chi}">${esc(o.icona)} ${esc(o.nome)}</button>`).join('')}</div>
        <input name="altro" maxlength="120" autocomplete="off" value="${esc(s.altro)}" placeholder="O dillo con parole tue: «sono un architetto», «studio chimica»" aria-label="Di cosa ti occupi, con parole tue"></fieldset>
      <fieldset class="pi-domanda"><legend>Per cosa mi vuoi usare?</legend><div class="pi-scelte">${s.usi.map((o) => `<button type="button" data-uso="${esc(o.id)}" aria-pressed="${scelti.has(o.id)}">${esc(o.icona)} ${esc(o.nome)}</button>`).join('')}</div></fieldset>
      <fieldset class="pi-domanda"><legend>Se vedo che ti serve una funzione nuova, la imparo da sola?</legend><div class="pi-scelte">${INIZIATIVA.map(([v, t]) => `<label><input type="radio" name="da_sola" value="${v}" ${v === s.da_sola ? 'checked' : ''}> ${t}</label>`).join('')}</div></fieldset>
      <p class="mg-errore" role="alert" hidden></p>
      <div class="mg-tasti"><button class="primario">Cominciamo</button><button type="button" data-salta>${s.serve ? 'Salta' : 'Lascia stare'}</button></div>
      <p class="mg-nota">Le risposte restano su questo computer. Puoi rifare le presentazioni quando vuoi: dimmi «conosciamoci».</p>`;
    const usi = () => box.querySelectorAll('[data-uso]').forEach((b) => b.setAttribute('aria-pressed', scelti.has(b.dataset.uso)));
    box.addEventListener('click', async (e) => {
      const b = e.target.closest('button');
      if (!b) return;
      if (b.dataset.chi) {
        chi = chi === b.dataset.chi ? '' : b.dataset.chi;
        box.querySelectorAll('[data-chi]').forEach((x) => x.setAttribute('aria-pressed', x.dataset.chi === chi));
        // propone quello che di solito serve a chi fa quel lavoro, senza toccare le scelte fatte a mano
        if (s.serve) { for (const o of s.occupazioni) for (const u of o.usi) if (!toccati.has(u)) scelti.delete(u); for (const u of s.occupazioni.find((o) => o.id === chi)?.usi || []) if (!toccati.has(u)) scelti.add(u); usi(); }
      } else if (b.dataset.uso) {
        toccati.add(b.dataset.uso);
        if (scelti.has(b.dataset.uso)) scelti.delete(b.dataset.uso); else scelti.add(b.dataset.uso);
        usi();
      } else if ('salta' in b.dataset) {
        if (s.serve) await post('/api/conoscersi', { salta: true }).catch(() => {});
        chiudiPannello();
      }
    });
    box.addEventListener('submit', async (e) => {
      e.preventDefault();
      const tasto = box.querySelector('.primario'), err = box.querySelector('.mg-errore'), f = box.elements;
      tasto.disabled = true;
      const r = await post('/api/conoscersi', { nome: f.nome.value, occupazione: chi, altro: f.altro.value, usi: [...scelti], da_sola: f.da_sola.value }).catch(() => ({ errore: 'Non riesco a parlare con il PC.' }));
      tasto.disabled = false; err.hidden = !r.errore; err.textContent = r.errore || '';
      if (r.errore) return;
      finito = true; chiudiPannello(); avvisa(r.detto);
    });
    apriPannello('👋 Conosciamoci', box);
    allaChiusura(() => { if (poi) setTimeout(poi, finito ? 1800 : 300); });
    box.elements.nome.focus();
  }
  return { apri, serve: async () => { try { return !!(await get('/api/conoscersi')).serve; } catch { return false; } } };
}

export function regali({ apriPannello, chiudiPannello, post, avvisa }) {
  const chiedi = (dati) => post('/api/regalo', dati).catch(() => ({ errore: 'Non riesco a parlare con il PC.' }));
  const riga = (icona, t) => `<li><span aria-hidden="true">${icona}</span><p>${t}</p></li>`;

  function pagina(titolo, html) {
    const box = crea('div', 'migliorie rg'); box.innerHTML = `<article class="mg-carta">${html}<p class="mg-errore" role="alert" hidden></p></article>`;
    apriPannello(titolo, box);
    const errore = (t) => { const p = box.querySelector('.mg-errore'); p.textContent = t; p.hidden = !t; };
    return { box, errore };
  }

  async function prepara(id) {
    const r = await chiedi({ azione: 'prepara', id });
    if (r.errore) { avvisa(r.errore); return; }
    const { box, errore } = pagina('🎁 Regala una funzione', `<div class="cp-testa"><span class="mg-ico">${esc(r.icona)}</span><div><h3>${esc(r.nome)}</h3><p>${esc(r.descrizione)}</p></div></div>
      <ul class="rg-dentro">${riga('📦', `Nel file ci sono ${r.solo_ricetta ? 'la descrizione, le istruzioni e un esempio. Il programma no: la Morgana di chi lo riceve lo scrive da sé' : 'la descrizione, le istruzioni, il programma e un esempio'}.`)}
        ${riga('🔒', 'Non ci sono le tue richieste, i tuoi file, i risultati e le correzioni che hai fatto.')}
        ${r.tolti.length ? riga('🧽', `Ho tolto ${esc(r.tolti.join(', '))}.`) : ''}
        ${r.esempio ? riga('💬', `L'esempio che vedrà: «${esc(r.esempio)}»`) : ''}
        ${r.guarda.length ? riga('👀', `Controlla tu: dentro ${r.guarda.length === 1 ? 'compare' : 'compaiono'} ${esc(r.guarda.join(', '))}. Se è una cosa tua, prima falla cambiare con ✏️ Migliora.`) : ''}</ul>
      <div class="mg-tasti"><button class="primario">Prepara il file</button><button data-no>Lascia stare</button></div>`);
    box.querySelector('[data-no]').onclick = chiudiPannello;
    box.querySelector('.primario').onclick = async (e) => {
      e.target.disabled = true;
      const f = await chiedi({ azione: 'fai', id });
      if (f.errore) { e.target.disabled = false; errore(f.errore); return; }
      box.querySelector('.mg-carta').innerHTML = `<h3>Il file è pronto</h3><p>«${esc(f.nome)}» è nella cartella Regali. Mandalo tu a chi vuoi, con WhatsApp o per email: chi lo riceve lo dà alla sua Morgana con la graffetta 📎.</p>
        <div class="mg-tasti"><button class="primario" data-cartella>Apri la cartella</button><a class="rg-scarica" href="${esc(f.url)}" download="${esc(f.nome)}">Scarica una copia</a></div><p class="mg-errore" role="alert" hidden></p>`;
      box.querySelector('[data-cartella]').onclick = async () => {
        const a = await post('/api/apri_documento', { percorso: f.percorso, cartella: true }).catch(() => ({ errore: 'Non riesco ad aprire la cartella.' }));
        if (a.errore) errore(a.errore);
      };
    };
  }

  function ricevuto(r) {
    const { box, errore } = pagina('🎁 Un regalo per te', `<div class="cp-testa"><span class="mg-ico">${esc(r.icona)}</span><div><h3>${esc(r.nome)}</h3><p>${esc(r.descrizione)}</p></div></div>
      <ul class="rg-dentro">${riga('📎', `Lavora su ${esc(r.riceve)}${r.internet ? ' e legge alcune pagine su internet' : ''}.`)}
        ${r.quando.length ? riga('💬', `Si usa così: ${r.quando.slice(0, 3).map((q) => `«${esc(q)}»`).join(', ')}`) : ''}
        ${r.limiti ? riga('ℹ️', esc(r.limiti)) : ''}
        ${riga('🛡️', r.da_capo ? 'Il programma che c\'è dentro non lo uso: dalla descrizione me lo scrivo e me lo provo io. Ci metto qualche minuto.' : 'L\'ho controllata: fa solo calcoli e documenti. Prima di tenerla la provo in uno spazio chiuso, senza internet e senza i tuoi file.')}
        ${r.gia ? riga('👯', `Ne hai già una che si chiama «${esc(r.gia)}»: quella resta com'è, questa si aggiunge.`) : ''}
        ${riga('🤝', 'Prendila solo se conosci chi te l\'ha mandata.')}</ul>
      <div class="mg-tasti"><button class="primario">Prendila</button><button data-no>No, grazie</button></div>`);
    box.querySelector('[data-no]').onclick = () => { chiedi({ azione: 'lascia' }); chiudiPannello(); };
    box.querySelector('.primario').onclick = async (e) => {
      e.target.disabled = true;
      const f = await chiedi({ azione: 'accetta', codice: r.codice });
      if (f.errore) { e.target.disabled = false; errore(f.errore); return; }
      chiudiPannello(); avvisa(`🎁 ${f.detto}`);
    };
  }

  async function apri(nome) {
    const r = await chiedi({ azione: 'apri', file: nome });
    if (r.errore) avvisa(r.errore); else ricevuto(r.ricevuto);
  }
  return { prepara, ricevuto, apri };
}

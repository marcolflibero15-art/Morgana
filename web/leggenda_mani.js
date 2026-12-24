// La riga in alto sopra il modello: non c'è niente da imparare, le mani e le parole si capiscono da sole. Chi vuole qualche idea
// apre gli esempi: quello che si sta facendo si illumina, e quello già riuscito prende la spunta. Si chiude (e lo ricorda) con ✕
// o a voce, si riapre con «❔ Esempi».
// La usano «Modella con le mani» e l'ologramma.
const STILE = `
.lm { position: absolute; left: 10px; right: 10px; top: 10px; z-index: 6; display: grid; gap: 7px; padding: 9px 10px; border-radius: 16px; pointer-events: auto;
  background: rgba(16, 5, 34, .8); border: 1px solid rgba(168, 130, 255, .32); backdrop-filter: blur(9px); color: #f3e8ff; font: 13px/1.35 system-ui, sans-serif;
  box-shadow: 0 8px 26px rgba(0, 0, 0, .4); animation: lm-giu .28s cubic-bezier(.2, .8, .2, 1); container-type: inline-size; }
@keyframes lm-giu { from { transform: translateY(-14px); opacity: 0; } }
.lm[hidden], .lm-apri[hidden] { display: none !important; }
.lm button { font: inherit; color: inherit; cursor: pointer; }
.lm-riga { display: flex; align-items: center; gap: 4px 9px; margin-right: 38px; min-height: 30px; flex-wrap: wrap; } .lm-titolo { margin: 0 0 0 2px; font-weight: 600; font-size: 13.5px; flex: 1 1 240px; }
.lm-riga small { color: #cdbcf0; font-size: 12px; } .lm-riga.muta small { color: #fbbf24; }
.lm-riga button { min-height: 30px; padding: 3px 12px; border-radius: 999px; border: 1px solid rgba(168, 130, 255, .4); background: rgba(255, 255, 255, .06); font-size: 12.5px; }
.lm-piu { display: grid; gap: 7px; } .lm-piu[hidden] { display: none; }
.lm-gesti { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(max-content, 1fr); gap: 6px; overflow-x: auto; scrollbar-width: none; }
.lm-g { display: grid; grid-template-columns: auto 1fr; gap: 0 8px; align-items: center; min-width: 0; padding: 6px 9px; border-radius: 12px; background: rgba(255, 255, 255, .05);
  border: 1px solid transparent; transition: background .2s, border-color .2s, box-shadow .2s; }
.lm-g i { grid-row: 1 / 3; font-style: normal; font-size: 23px; line-height: 1; letter-spacing: -5px; padding-right: 5px; }
.lm-g b { font-weight: 600; font-size: 13px; } .lm-g b::after { content: ""; color: #86efac; } .lm-g.fatto b::after { content: " ✓"; }
.lm-g small { font-size: 11.5px; color: #cdbcf0; line-height: 1.3; }
.lm-g.ora { background: rgba(103, 232, 249, .17); border-color: #67e8f9; box-shadow: 0 0 16px rgba(103, 232, 249, .28); }
.lm-voci { display: flex; flex-wrap: wrap; gap: 5px; align-items: center; }
.lm-voci > span { color: #cdbcf0; font-size: 12px; margin-right: 2px; } .lm-voci.muta > span { color: #fbbf24; }
.lm-voci button { min-height: 28px; padding: 3px 10px; border-radius: 999px; border: 1px solid rgba(240, 171, 252, .3); background: rgba(240, 171, 252, .09); font-size: 12.5px; }
.lm-voci button.ora { background: rgba(240, 171, 252, .45); border-color: #f0abfc; }
.lm-voci .lm-tutte { border-color: transparent; background: none; text-decoration: underline; text-underline-offset: 3px; }
.lm-lista { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 6px 16px; max-height: 34vh; overflow: auto; padding-top: 7px; border-top: 1px solid rgba(168, 130, 255, .22); }
.lm-lista[hidden] { display: none; } .lm-lista b { color: #67e8f9; font-size: 12px; font-weight: 600; } .lm-lista p { margin: 0; font-size: 12.5px; color: #e9dcff; }
.lm > .lm-chiudi { position: absolute; top: 5px; right: 7px; width: 34px; height: 34px; border-radius: 50%; border: 0; background: rgba(255, 255, 255, .1); font-size: 14px; }
.lm-apri { position: absolute; right: 10px; top: 10px; z-index: 6; min-height: 38px; padding: 6px 14px; border-radius: 999px; pointer-events: auto; cursor: pointer; font: 600 13px system-ui, sans-serif;
  color: #f3e8ff; background: rgba(16, 5, 34, .8); border: 1px solid rgba(168, 130, 255, .4); backdrop-filter: blur(8px); }
.lm :focus-visible, .lm-apri:focus-visible { outline: 2px solid #67e8f9; outline-offset: 2px; }
.lm .mirato, .lm-apri.mirato { outline: 2px solid #fde68a; outline-offset: 2px; }
.lm.lm-compatta { gap: 5px; padding: 6px 8px; } .lm.lm-compatta .lm-g { padding: 3px 8px; } .lm.lm-compatta .lm-g i { font-size: 19px; } .lm.lm-compatta .lm-g b { font-size: 12.5px; } .lm.lm-compatta .lm-g small { font-size: 11px; } .lm.lm-compatta .lm-voci button { min-height: 25px; padding: 1px 9px; }
@container (max-width: 860px) { .lm-voci { flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; } .lm-voci > * { flex: none; white-space: nowrap; } .lm-voci > span { order: -2; max-width: 52%; white-space: normal; } .lm-voci .lm-tutte { order: -1; padding: 1px 6px; } }
@container (max-width: 640px) { .lm-g { padding: 4px 7px; } .lm-g i { font-size: 20px; } }
@media (prefers-reduced-motion: reduce) { .lm { animation: none; } }`;

const leggi = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
const scrivi = (k, v) => { try { localStorage.setItem(k, v); } catch { /* vale per questa volta */ } };
const testo = (s) => String(s).replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);

// gesti: [{ id, icona, nome, cosa }]; voci: le frasi in vista; tutte: [[titolo, 'frase · frase'], …]; suFrase(frase): il tocco su una frase
export function leggendaMani({ contenitore, gesti, voci, tutte = [], chiave, titolo = '', suFrase = () => {}, suCambio = () => {}, classe = '' }) {
  if (!document.getElementById('lm-stile')) {
    const s = document.createElement('style'); s.id = 'lm-stile'; s.textContent = STILE; document.head.append(s);
  }
  const K = `leggenda_${chiave}`, imparati = new Set((leggi(K + '_fatti') || '').split(',').filter(Boolean));
  const el = document.createElement('section'), apri = document.createElement('button');
  el.className = `lm ${classe}`; el.setAttribute('aria-label', 'Le mani e la voce');
  apri.className = `lm-apri ${classe}`; apri.type = 'button'; apri.textContent = '❔ Esempi'; apri.title = 'Qualche idea di cosa fare con le mani e con la voce';
  const carta = (g) => `<div class="lm-g${imparati.has(g.id) ? ' fatto' : ''}" data-g="${g.id}"><i aria-hidden="true">${g.icona}</i><b>${testo(g.nome)}</b><small>${testo(g.cosa)}</small></div>`;
  el.innerHTML = `<div class="lm-riga"><p class="lm-titolo">${testo(titolo)}</p><small></small><button type="button" class="lm-voce" hidden></button><button type="button" class="lm-esempi" aria-expanded="false">Esempi</button></div>
    <div class="lm-piu" hidden><div class="lm-gesti">${gesti.map(carta).join('')}</div>
    <div class="lm-voci"><span>🎙️ Dillo:</span>${voci.map((v) => `<button type="button" data-frase="${testo(v)}">«${testo(v)}»</button>`).join('')}
      ${tutte.length ? '<button type="button" class="lm-tutte" aria-expanded="false">tutte le frasi</button>' : ''}</div>
    <div class="lm-lista" hidden>${tutte.map(([t, f]) => `<div><b>${testo(t)}</b><p>${testo(f)}</p></div>`).join('')}</div></div>
    <button type="button" class="lm-chiudi" aria-label="Chiudi questa riga" title="Chiudi (si riapre con ❔ Esempi)">✕</button>`;
  contenitore.append(el, apri);
  const misura = new ResizeObserver(() => el.classList.toggle('lm-compatta', contenitore.clientHeight < 760));  // nel riquadro piccolo lascia più posto al modello
  misura.observe(contenitore);
  const $ = (s) => el.querySelector(s);
  let accese = new Set(), spegni = 0, quali = gesti.map((g) => g.id + g.cosa).join();
  const L = {
    el,
    get aperta() { return !el.hidden; },
    mostra(si, ricorda = true) {
      el.hidden = !si; apri.hidden = !!si;
      if (ricorda) scrivi(K, si ? 'aperta' : 'chiusa');
      suCambio(!!si);
    },
    esempi(si = $('.lm-piu').hidden) { $('.lm-piu').hidden = !si; $('.lm-esempi').textContent = si ? 'Meno' : 'Esempi'; $('.lm-esempi').setAttribute('aria-expanded', !!si); suCambio(!el.hidden); },
    elenco(si = $('.lm-lista').hidden) { if (si) L.esempi(true); $('.lm-lista').hidden = !si; $('.lm-tutte')?.setAttribute('aria-expanded', !!si); },
    gesti(nuovi) {  // si è passati a un'altra vista, dove le mani fanno altre cose
      const q = nuovi.map((g) => g.id + g.cosa).join();
      if (q === quali) return;
      quali = q; accese = new Set(); $('.lm-gesti').innerHTML = nuovi.map(carta).join('');
    },
    // i gesti che si stanno facendo adesso
    accendi(ids) {
      for (const id of ids) {
        if (!accese.has(id)) $(`[data-g="${id}"]`)?.classList.add('ora');
        if (!imparati.has(id)) { imparati.add(id); scrivi(K + '_fatti', [...imparati].join(',')); $(`[data-g="${id}"]`)?.classList.add('fatto'); }
      }
      for (const id of accese) if (!ids.includes(id)) $(`[data-g="${id}"]`)?.classList.remove('ora');
      accese = new Set(ids);
    },
    cambia(id, cosa, nome) {  // un gesto che adesso fa un'altra cosa (l'attrezzo è cambiato)
      const c = $(`[data-g="${id}"]`); if (!c) return;
      c.querySelector('small').textContent = cosa; if (nome) c.querySelector('b').textContent = nome;
    },
    detta(frase) {  // la frase appena capita, se è tra quelle in vista
      el.querySelectorAll('.lm-voci button.ora').forEach((b) => b.classList.remove('ora'));
      const b = [...el.querySelectorAll('[data-frase]')].find((x) => x.dataset.frase === frase);
      b?.classList.add('ora'); clearTimeout(spegni); spegni = setTimeout(() => b?.classList.remove('ora'), 1200);
    },
    microfono(si, perche = '', azione = null) {  // azione: { testo, fai }, un tasto accanto (accendere o spegnere la voce)
      const t = $('.lm-voce'); t.hidden = !azione; t.textContent = azione?.testo || ''; t.onclick = azione ? () => azione.fai() : null;
      $('.lm-voci').classList.toggle('muta', !si);
      $('.lm-voci > span').textContent = si ? '🎙️ Dillo:' : '🔇 Puoi toccare:';
      $('.lm-riga').classList.toggle('muta', !si); $('.lm-riga small').textContent = si ? `🎙️ ti sento${perche ? ` ${perche}` : ''}` : `🔇 ${perche || 'Non ti sento'}`;
    },
    togli() { misura.disconnect(); el.remove(); apri.remove(); },
  };
  $('.lm-chiudi').onclick = () => L.mostra(false);
  apri.onclick = () => { L.mostra(true); L.esempi(true); };
  $('.lm-esempi').onclick = () => L.esempi();
  el.addEventListener('click', (e) => {
    const f = e.target.closest('[data-frase]');
    if (f) { L.detta(f.dataset.frase); suFrase(f.dataset.frase); } else if (e.target.closest('.lm-tutte')) L.elenco();
  });
  L.mostra(leggi(K) !== 'chiusa', false);
  return L;
}

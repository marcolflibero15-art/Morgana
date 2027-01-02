// Quello che Morgana sta facendo, un passo alla volta, con la spunta quando è fatto: gli strumenti che usa per una richiesta
// («Cerco sul web…» ✓) e le scene («modalità streaming») disegnate come un percorso che si accende. Non prende i clic.
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const SEGNI = { fatto: '✓', no: '✕', chiede: '?', fa: '', aspetta: '' };

// gli stati di più passi possono arrivare tutti insieme: si vedono cambiare uno alla volta (`mostra(i, stato)`), e alla fine `finito()`
export function unoAllaVolta(quanti, mostra, finito = () => {}) {
  const visti = Array(quanti).fill('aspetta'); let voluti = visti.slice(), finita = false, giro = 0;
  const avanza = () => {
    clearTimeout(giro);
    const i = voluti.findIndex((s, n) => s !== visti[n]);
    if (i < 0) { if (finita) { finita = false; finito(); } return; }
    visti[i] = visti[i] === 'aspetta' && voluti[i] !== 'fa' ? 'fa' : voluti[i];
    mostra(i, visti[i]); giro = setTimeout(avanza, visti[i] === 'fa' ? 260 : 140);
  };
  return { vai(stati, fine) { voluti = stati; finita = fine; avanza(); } };
}

export function montaPassi(casa) {
  const box = document.createElement('div'); box.id = 'passi'; box.setAttribute('aria-live', 'polite'); casa.appendChild(box);
  let richiesta = null, scena = null, via = 0;
  const sparisci = (ms) => { clearTimeout(via); via = setTimeout(() => { box.classList.remove('su'); setTimeout(() => { if (!box.classList.contains('su')) { box.replaceChildren(); richiesta = scena = null; } }, 400); }, ms); };
  const appari = () => { clearTimeout(via); requestAnimationFrame(() => box.classList.add('su')); };

  function disegnaRichiesta() {
    scena = null;
    box.innerHTML = `<div class="ps-coda">${richiesta.frase ? `<p>${esc(richiesta.frase)}</p>` : ''}<ul>${richiesta.passi.map((p) => `<li class="${p.stato}"><i>${SEGNI[p.stato]}</i>${esc(p.testo)}</li>`).join('')}</ul></div>`;
  }
  // i nodi restano al loro posto, cambia solo il loro stato
  function segui(d) {
    const nodi = [...box.querySelectorAll('.ps-n')];
    scena = { codice: d.codice, finita: false, va: unoAllaVolta(nodi.length, (i, s) => { nodi[i].className = `ps-n ${s}`; nodi[i].querySelector('i').textContent = SEGNI[s]; }, () => sparisci(3200)) };
  }
  // una scena: un percorso; i passi che partono insieme stanno uno sopra l'altro
  function disegnaScena(d) {
    const gruppi = d.passi.reduce((g, p, i) => { if (i && p.insieme) g.at(-1).push(p); else g.push([p]); return g; }, []);
    box.innerHTML = `<div class="ps-scena"><p>${esc(d.nome)}</p><ol><li><div class="parte"><span>${esc(d.icona)}</span><b>${esc(d.parte)}</b></div></li>${gruppi.map((g) => `<li class="${g.length > 1 ? 'rami' : ''}">${g.map((p) => `<div class="ps-n aspetta"><span>${esc(p.icona)}</span><b>${p.titolo ? `<small>${esc(p.fa)}</small>` : ''}${esc(p.titolo || p.testo)}</b><i></i></div>`).join('')}</li>`).join('')}</ol></div>`;
    segui(d);
  }
  // più cose chieste in una frase sola: un elenco con le spunte
  function disegnaComandi(d) {
    box.innerHTML = `<div class="ps-coda"><p>${esc(d.frase)}</p><ul>${d.passi.map((p) => `<li class="ps-n aspetta"><i></i>${esc(p.testo)}</li>`).join('')}</ul></div>`;
    segui(d);
  }

  return {
    // una richiesta nuova: non si vede niente finché non serve uno strumento
    nuova(frase) { if (scena && !scena.finita) return; richiesta = { frase, passi: [] }; },
    fase(testo) {
      if (scena && !scena.finita) return;
      richiesta ||= { frase: '', passi: [] };   // chiesta a voce
      const pulito = testo.replace(/…$/, '');
      if (richiesta.passi.at(-1)?.testo === pulito) return;
      richiesta.passi.forEach((p) => { if (p.stato === 'fa') p.stato = 'fatto'; });
      richiesta.passi.push({ testo: pulito, stato: 'fa' }); richiesta.passi = richiesta.passi.slice(-5);
      disegnaRichiesta(); appari();
    },
    fine(bene = true) {
      if (scena || !richiesta) return;
      if (!richiesta.passi.length) { richiesta = null; return; }
      richiesta.passi.forEach((p) => { if (p.stato === 'fa') p.stato = bene ? 'fatto' : 'no'; });
      disegnaRichiesta(); sparisci(2600);
    },
    scena(d) {
      if (!Array.isArray(d.passi)) return;
      if (scena?.codice !== d.codice) (d.tipo === 'comandi_vivi' ? disegnaComandi : disegnaScena)(d);
      richiesta = null; scena.finita = d.finita; appari(); scena.va.vai(d.passi.map((p) => p.stato), d.finita);
      if (!d.finita && d.passi.every((p) => p.stato !== 'fa' && p.stato !== 'aspetta')) sparisci(60000);   // aspetta solo il suo sì
    },
  };
}

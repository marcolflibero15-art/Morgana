// I timer in corso come anelli che si consumano, accanto a Morgana. Si ridisegnano una volta al secondo: niente
// animazioni continue, la scheda video serve alla voce. Un clic sull'anello lo ferma (chiede prima).
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const GIRO = 2 * Math.PI * 42;
export const tempo = (s) => { const t = Math.max(0, Math.ceil(s)), h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), x = String(t % 60).padStart(2, '0'); return h ? `${h}:${String(m).padStart(2, '0')}:${x}` : `${m}:${x}`; };

export function anelli(genitore, { get }) {
  const box = document.createElement('div'); box.id = 'anelli'; box.hidden = true; box.setAttribute('aria-label', 'Timer in corso');
  genitore.append(box);
  let elenco = [], scarto = 0, battito = 0;
  const adesso = () => Date.now() / 1000 + scarto;

  function passo() {
    for (const a of box.children) {
      const t = elenco.find((x) => String(x.id) === a.dataset.id); if (!t) continue;
      const resta = t.fine - adesso(), quota = Math.max(0, Math.min(1, resta / t.totale));
      a.querySelector('.resta').style.strokeDashoffset = GIRO * (1 - quota);
      a.querySelector('b').textContent = tempo(resta);
      a.classList.toggle('ultimi', resta <= 10);
      if (resta < -2) a.remove();
    }
    if (!box.children.length) { box.hidden = true; clearInterval(battito); battito = 0; }
  }
  function metti(d) {
    scarto = d.adesso - Date.now() / 1000; elenco = d.timer.slice(0, 3);
    const chiave = elenco.map((t) => t.id).join();
    if (box.dataset.chiave !== chiave) {
      box.dataset.chiave = chiave;
      box.innerHTML = elenco.map((t) => `<button type="button" data-id="${t.id}" title="Timer di ${esc(t.testo)}: clic per fermarlo"><svg viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="42"/><circle class="resta" cx="50" cy="50" r="42" stroke-dasharray="${GIRO}"/></svg><b></b><small>${esc(t.testo)}</small></button>`).join('');
    }
    box.hidden = !elenco.length;
    if (elenco.length && !battito) battito = setInterval(passo, 1000);
    passo();
  }
  async function aggiorna() { const d = await get('/api/timer').catch(() => null); if (d) metti(d); }
  box.addEventListener('click', async (e) => {
    const b = e.target.closest('button'); if (!b) return;
    if (!b.classList.contains('certo')) { b.classList.add('certo'); b.querySelector('small').textContent = 'Lo fermo?'; setTimeout(() => { if (b.isConnected) { b.classList.remove('certo'); b.querySelector('small').textContent = elenco.find((t) => String(t.id) === b.dataset.id)?.testo || ''; } }, 3000); return; }
    const r = await fetch(`/api/timer/${b.dataset.id}`, { method: 'DELETE' }).then((x) => x.json()).catch(() => null);
    if (r?.timer) metti(r);
  });
  aggiorna();
  setInterval(() => { if (!document.hidden) aggiorna(); }, 15000);
  return { aggiorna };
}

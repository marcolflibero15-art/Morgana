// La mini chat sopra la figura piccola (morgana/mini_chat.py): si scrive, lei risponde qui, e la finestra intera, da dietro, lo dice a voce
// e lo tiene nella stessa conversazione.
import { applicaTema } from '/static/temi.js';

const $ = (s) => document.querySelector(s), fila = $('#fila'), campo = $('#testo'), modulo = $('#modulo');
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const leggi = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
const scrivi = (k, v) => { try { localStorage.setItem(k, v); } catch { /* si ricomincia ogni volta */ } };
const chiedi = (cosa, ...x) => { const f = window.pywebview?.api?.[cosa]; return f ? f(...x) : undefined; };   // al programma: misura, chiudi, finestra grande
const DOMANDA = /^(approva|rifiuta) ([0-9a-f]{8})$/, SCELTA = [{ etichetta: 'Sì, procedi', comando: 'Sì' }, { etichetta: 'No', comando: 'No', no: true }];
let voce = leggi('mini_voce') !== 'no', ultimo = '', codice = false, attese = [];

async function manda(dove, dati) {
  const r = await fetch(dove, dati === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(dati) });
  if (!r.ok) throw new Error(r.status);
  return r.json();
}
function formatta(testo) {
  const blocchi = [];
  const t = esc(String(testo || '').replace(/```(\w*)\n?([\s\S]*?)```/g, (_, _l, c) => { blocchi.push(c); return `\u0000${blocchi.length - 1}\u0000`; }))
    .replace(/`([^`\n]+)`/g, '<code>$1</code>').replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>')
    .replace(/(https?:\/\/[^\s<]+)/g, '<a href="$1" target="_blank" rel="noopener">$1</a>').replace(/\n/g, '<br>');
  return t.replace(/\u0000(\d+)\u0000/g, (_, i) => `<pre><code>${esc(blocchi[i])}</code></pre>`);
}

// --- quanto è alta: la finestra si allunga con quello che c'è scritto
const giu = () => { const m = $('#messaggi'); m.scrollTop = m.scrollHeight; };
function misura() {
  const alto = $('header').offsetHeight + (fila.children.length ? fila.offsetHeight + 6 : 0) + modulo.offsetHeight + 15;
  chiedi('misura', Math.ceil(alto));
}
new ResizeObserver(() => { misura(); giu(); }).observe(fila);
new ResizeObserver(misura).observe(modulo);
addEventListener('pywebviewready', misura);
addEventListener('resize', giu);

// --- i messaggi
function aggiungi(chi, testo, { scelte = [], dopo = false, prima = false } = {}) {
  const el = document.createElement('div'); el.className = `msg ${chi}${prima ? ' prima' : ''}`; el.innerHTML = formatta(testo);
  if (scelte.length) {
    const box = document.createElement('div'); box.className = `scelte${dopo ? ' dopo' : ''}`;
    for (const s of scelte) {
      const b = document.createElement('button'), d = DOMANDA.exec(s.comando || '');
      b.type = 'button'; b.textContent = s.etichetta; if (s.no) b.className = 'no'; if (d) b.dataset.domanda = d[2];
      b.onclick = () => {
        if (dopo) box.remove(); else box.querySelectorAll('button').forEach((x) => { x.disabled = true; });
        if (d) rispondi(d[2], d[1] === 'approva'); else invia(s.comando);
        campo.focus();
      };
      box.appendChild(b);
    }
    el.appendChild(box);
  }
  fila.insertBefore(el, chi === 'tu' ? null : fila.querySelector('.attesa'));
  while (fila.children.length > 40) fila.firstChild.remove();
  giu(); return el;
}
async function rispondi(quale, si) {   // una domanda che aspetta un sì: vale una volta sola, da qui o dal telefono
  const r = await manda('/api/approvazioni', { codice: quale, si }).catch(() => ({ testo: 'Non riesco a parlare con il mio programma: riprova tra un momento.' }));
  aggiungi('lei', r.testo || r.errore || 'Fatto.');
}
const statoAdesso = () => { $('#stato').textContent = attese.length ? 'sta pensando…' : ''; };

async function invia(testo) {
  testo = (testo || '').trim(); if (!testo) return;
  chiedi('usata'); fila.querySelectorAll('.scelte.dopo').forEach((x) => x.remove());
  const nascosto = codice && /^[\d\s.,-]{4,24}$/.test(testo); codice = false; campo.classList.remove('nascosto'); campo.placeholder = 'Scrivimi…';
  if (!nascosto) ultimo = testo;
  aggiungi('tu', nascosto ? '🔒 [codice del PC]' : testo);
  const attesa = document.createElement('div'); attesa.className = 'msg lei attesa'; attesa.innerHTML = '<span class="scrive"><i></i><i></i><i></i></span><span class="fase"></span>';
  fila.appendChild(attesa); attese.push(attesa); statoAdesso(); giu();
  let r;
  try { r = await manda('/api/mini_chat', { testo, voce: voce && leggi('voce') !== 'no' }); }
  catch { r = { testo: 'Non riesco a raggiungere il mio programma: riprova tra un momento, o riaprimi dall’icona sul Desktop.' }; }
  attesa.remove(); attese = attese.filter((x) => x !== attesa); statoAdesso();
  if (r.codice) { codice = true; campo.classList.add('nascosto'); campo.placeholder = 'Il codice del PC'; }
  if (r.solo_gesto || !r.testo) return;   // un gesto chiesto lo fa e lo dice, senza scriverlo
  const dopo = !r.conferma && !!r.suggerimenti?.length;
  aggiungi('lei', r.testo, { dopo, scelte: r.conferma ? SCELTA : dopo ? r.suggerimenti.slice(0, 3).map((s) => ({ etichetta: s, comando: s })) : [] });
}

// --- scrivere
const adatta = () => { campo.style.height = '30px'; campo.style.height = `${Math.min(96, campo.scrollHeight)}px`; $('#manda').disabled = !campo.value.trim(); };
campo.addEventListener('input', () => { adatta(); chiedi('usata'); });
campo.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); modulo.requestSubmit(); }
  else if (e.key === 'ArrowUp' && !campo.value && ultimo) { e.preventDefault(); campo.value = ultimo; adatta(); }
});
modulo.addEventListener('submit', (e) => { e.preventDefault(); const t = campo.value; campo.value = ''; adatta(); invia(t); campo.focus(); });
addEventListener('keydown', (e) => { if (e.key === 'Escape') chiedi('chiudi'); });
$('#chiudi').onclick = () => chiedi('chiudi');
$('#grande').onclick = () => chiedi('grande');
function mostraVoce() {
  const b = $('#voce'), dice = voce ? 'Risponde anche a voce: tocca per farla solo scrivere' : 'Risponde solo scrivendo: tocca per sentirla';
  b.setAttribute('aria-pressed', String(voce)); b.title = dice; b.setAttribute('aria-label', dice);
}
$('#voce').onclick = () => { voce = !voce; scrivi('mini_voce', voce ? 'si' : 'no'); mostraVoce(); campo.focus(); };

/** Il programma l'ha appena mostrata: la conversazione di prima (se è vuota), e il cursore dove si scrive. */
window.aperta = async () => {
  campo.focus(); misura();
  if (fila.children.length) return;
  const d = await manda('/api/mini_chat').catch(() => null);
  if (!fila.children.length) for (const m of d?.messaggi || []) aggiungi(m.ruolo === 'user' ? 'tu' : 'lei', m.testo, { prima: true });
};

// --- quello che succede intanto: cosa sta usando, le risposte a voce, gli avvisi
function collega() {
  const ws = new WebSocket(`ws://${location.host}/ws`); let vivo;
  ws.onopen = () => { vivo = setInterval(() => ws.readyState === 1 && ws.send('ping'), 25000); };
  ws.onmessage = (e) => {
    const d = JSON.parse(e.data);
    if (d.tipo === 'fase' && d.canale === 'pc') { const f = attese.at(-1)?.querySelector('.fase'); if (f) f.textContent = d.testo || ''; }
    else if (d.tipo === 'risposta_vocale' && !d.scritta) { if (d.trascrizione) aggiungi('tu', d.trascrizione); if (d.testo && !d.solo_gesto) aggiungi('lei', d.testo); }
    else if (d.tipo === 'notifica' && d.testo) aggiungi('avviso', d.testo, { scelte: d.conferma ? SCELTA : d.azioni || [] });
    else if (d.tipo === 'domanda_chiusa') document.querySelectorAll(`[data-domanda="${CSS.escape(String(d.codice))}"]`).forEach((b) => { b.disabled = true; });
    else if (d.tipo === 'interfaccia' && d.impostazioni?.tema) applicaTema(d.impostazioni.tema);
    else if (d.tipo === 'aggiornata' && !attese.length && !campo.value) location.reload();
  };
  ws.onclose = () => { clearInterval(vivo); setTimeout(collega, 3000); };
}
applicaTema(leggi('tema') || 'ametista'); mostraVoce(); adatta(); collega();
manda('/api/interfaccia').then((d) => { if (d.impostazioni?.tema) applicaTema(d.impostazioni.tema); }).catch(() => {});

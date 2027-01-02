// Morgana — logica dell'interfaccia
import { TEMI, applicaTema } from '/static/temi.js';
import { caricaUmori, umore, umoreSubito } from '/static/umori.js';
import { montaPassi } from '/static/passi.js';
import { migliorie } from '/static/migliorie.js';
import { capacita } from '/static/capacita.js';
import { funzioni } from '/static/funzioni.js';
import { daSola } from '/static/da_sola.js';
import { offerte } from '/static/offerte.js';
import { social } from '/static/social.js';
import { lato } from '/static/lato.js';
import { primoIncontro, regali } from '/static/primo_incontro.js';
import { monta as montaLibreria } from '/static/libreria.js';
import { monta as montaBlocchi } from '/static/blocchi.js';
import { anelli } from '/static/anelli.js';
import { grande } from '/static/grande.js';

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
// i link che arrivano da fuori (fonti delle ricerche, notizie, modelli trovati sul web): solo http/https e indirizzi
// di Morgana. Un link «javascript:…» in una fonte malevola, cliccato, eseguirebbe codice qui dentro
const urlSicuro = (u) => (/^(https?:\/\/|\/(?![\/\\]))/i.test(String(u ?? '').trim()) ? String(u).trim() : '#');
const salva = (k, v) => { try { localStorage.setItem(k, v); } catch { /* niente */ } };
const leggi = (k) => { try { return localStorage.getItem(k); } catch { return null; } };

async function get(url) { const r = await fetch(url); if (!r.ok) throw new Error(r.status); return r.json(); }
async function post(url, dati) {
  const r = await fetch(url, dati instanceof FormData ? { method: 'POST', body: dati }
    : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(dati) });
  if (!r.ok) throw new Error(r.status);
  return r.json();
}

// ---------------------------------------------------------------- stato
let config = {};
let stato = 'riposo';
// «?visore=1»: la pagina nel Visore, il riquadro laterale (mostra solo i contenuti, niente sfera, chat o voce)
const VISORE = new URLSearchParams(location.search).has('visore');
let voceAttiva = leggi('voce') !== 'no';
let continuo = false;      // ascolto sempre attivo: Morgana risponde quando sente il suo nome
let fineParlatoTs = 0;     // quando ha finito di rispondere: per qualche secondo si può parlare senza chiamarla
let allegato = null;
let pulisciPannello = null;
let ultimoScambio = 0;
const ETICHETTE = { riposo: 'Pronta', ascolto: 'Ti ascolto…', pensa: 'Sto pensando…', parla: 'Sto parlando' };
// il tema di colori: subito quello ricordato da questa finestra, poi quello salvato sul PC (⚙️ Impostazioni)
let colTema = applicaTema(leggi('tema') || 'ametista');
let avatarVisibile = false;  // al posto della sfera c'è il suo corpo olografico
const rgb = (c, a) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;

// Scrive nel registro dati/morgana.log (utile per capire i problemi)
function registra(messaggio) { post('/api/log', { messaggio: String(messaggio) }).catch(() => {}); }
addEventListener('error', (e) => registra(`errore: ${e.message} (${e.filename}:${e.lineno})`));
addEventListener('unhandledrejection', (e) => registra(`errore: ${e.reason}`));

function impostaStato(s) {
  stato = s;
  $('#morgana').dataset.stato = s;  // gli anelli olografici e il segnale sotto il nome cambiano colore e movimento
  document.body.classList.toggle('sta-parlando', s === 'parla');  // lo sfondo si ferma mentre parla (vedi style.css)
  $('#stato-testo').textContent = s === 'attesa' ? `Di' «${config.parola || 'Morgana'}» per chiamarmi` : (ETICHETTE[s] || s);
  $('#btn-mic').classList.toggle('ascolta', s === 'ascolto');
}
// mentre pensa: cosa sta usando in quel momento («🔎 Cerco sul web…»), lo manda il programma strumento per strumento
let iPassi = null;  // i passi con la spunta (passi.js)
function mostraFase(testo) {
  if (stato !== 'pensa' || !testo) return;
  (iPassi ||= montaPassi($('#centro'))).fase(testo);
  $('#stato-testo').textContent = testo + '…';
  const bolla = bollaAttesa?.isConnected && bollaAttesa.querySelector('.fase');
  if (bolla) bolla.textContent = testo + '…';
}

// ---------------------------------------------------------------- sottotitoli (sotto di lei)
// Sotto il nome: cosa le hai detto (piccolo, in alto)
// e cosa risponde, una frase alla volta al ritmo della voce, come i sottotitoli di un film. Con la chat nascosta sono
// il modo di leggere le risposte; senza voce scorrono al ritmo di lettura.
const sott = { timer: 0, pagine: [], i: 0 };
const RITMO_VOCE = 66;     // ms per carattere: la sua voce dice circa 15 caratteri al secondo
const RITMO_LETTURA = 58;  // senza voce: il tempo di leggerle con calma
function pagineDi(testo) {
  const pulito = testoPerVoce(testo).replace(/\s+/g, ' ').trim();
  if (!pulito) return [];
  const frasi = pulito.match(/[^.!?…]+(?:[.!?…]+["»”)]*|$)\s*/g) || [pulito];
  const pagine = [];
  let cur = '';
  for (const f of frasi) {
    if (cur && (cur + f).length > 150) { pagine.push(cur.trim()); cur = ''; }
    cur += f;
  }
  if (cur.trim()) pagine.push(cur.trim());
  // una frase lunghissima va a pezzi di circa 150 caratteri, tagliati tra una parola e l'altra
  return pagine.flatMap((p) => (p.length <= 190 ? [p] : (p.match(/.{1,150}(\s|$)/g) || [p]).map((x) => x.trim()).filter(Boolean)));
}
// fermo: la voce sta per partire (le frasi scorreranno con lei); se non parte entro 8 secondi scorrono da sole
function mostraDidascalia(testo, { fermo = false, ritmo = RITMO_VOCE } = {}) {
  clearTimeout(sott.timer);
  sott.pagine = pagineDi(testo); sott.i = 0;
  const el = $('#sottotitolo');
  const passo = () => {
    const p = sott.pagine[sott.i] || '';
    el.textContent = p;
    el.classList.remove('nuova'); void el.offsetWidth; el.classList.add('nuova');
    document.dispatchEvent(new CustomEvent('morgana:frase', { detail: p }));  // le schede del resoconto la seguono
    sott.i++;
    if (sott.i < sott.pagine.length) sott.timer = setTimeout(passo, Math.max(2200, p.length * ritmo));
  };
  if (!sott.pagine.length) { el.textContent = ''; return; }
  if (fermo) {
    el.textContent = sott.pagine[0];
    el.classList.remove('nuova'); void el.offsetWidth; el.classList.add('nuova');
    document.dispatchEvent(new CustomEvent('morgana:frase', { detail: sott.pagine[0] }));
    sott.timer = setTimeout(() => { sott.i = 0; passo(); }, 8000);
    return;
  }
  passo();
}
function mostraDetto(testo, chi = 'Tu') {
  const el = $('#detto');
  el.textContent = testo ? `${chi}: ${String(testo).replace(/\s+/g, ' ').slice(0, 140)}` : '';
}
const inConversazione = () => continuo && Date.now() - fineParlatoTs < (config.conversazione_secondi || 20) * 1000;
const statoDiRiposo = () => impostaStato(!continuo ? 'riposo' : inConversazione() ? 'ascolto' : 'attesa');
// finita la finestra di conversazione, si torna ad aspettare il nome
setInterval(() => { if (stato === 'ascolto' && continuo && !inConversazione() && !mic.registrando) impostaStato('attesa'); }, 1000);

// ---------------------------------------------------------------- stelle di sfondo
(function stelle() {
  if (VISORE) return;  // nel Visore non si vedono: niente lavoro inutile
  const c = $('#stelle'), ctx = c.getContext('2d');
  let punti = [];
  const prepara = () => {
    c.width = innerWidth; c.height = innerHeight;
    punti = Array.from({ length: 170 }, () => ({ x: Math.random() * c.width, y: Math.random() * c.height, r: Math.random() * 1.3 + 0.2, f: Math.random() * 6 }));
  };
  prepara(); addEventListener('resize', prepara);
  let t = 0;
  setInterval(() => {
    t += 0.03; ctx.clearRect(0, 0, c.width, c.height);
    for (const p of punti) {
      ctx.globalAlpha = 0.25 + 0.55 * Math.abs(Math.sin(t + p.f));
      ctx.fillStyle = colTema.stelle; ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, 6.283); ctx.fill();
    }
  }, 50);
})();

// ---------------------------------------------------------------- orologio (in alto a sinistra, come un HUD)
(function orologio() {
  const GIORNI = ['DOM', 'LUN', 'MAR', 'MER', 'GIO', 'VEN', 'SAB'];
  const MESI = ['GEN', 'FEB', 'MAR', 'APR', 'MAG', 'GIU', 'LUG', 'AGO', 'SET', 'OTT', 'NOV', 'DIC'];
  const aggiorna = () => {
    const d = new Date(), due = (n) => String(n).padStart(2, '0');
    $('#orologio .ora').innerHTML = `${due(d.getHours())}<i>:</i>${due(d.getMinutes())}<small>${due(d.getSeconds())}</small>`;
    $('#orologio .data').textContent = `${GIORNI[d.getDay()]} · ${d.getDate()} ${MESI[d.getMonth()]} ${d.getFullYear()}`;
  };
  aggiorna(); setInterval(aggiorna, 1000);
})();

// ---------------------------------------------------------------- accensione "cinematografica"
// Scintille che convergono al centro, anelli che si disegnano, il nucleo che si accende con un accordo, il nome,
// un lampo e poi l'interfaccia che entra pezzo per pezzo. Parte quando la finestra si apre; un clic la salta.
let fineAvvio = Promise.resolve();
const DURATA_AVVIO = 2500;  // ms: quando il lampo svela l'interfaccia
function scintille() {
  const c = $('#avvio-scintille'), ctx = c.getContext('2d'), dpr = devicePixelRatio || 1;
  c.width = innerWidth * dpr; c.height = innerHeight * dpr;
  const cx = c.width / 2, cy = c.height / 2, lontano = Math.hypot(cx, cy) * 1.05;
  const colori = ['103,232,249', '232,121,249', '192,132,252', '245,208,254'];
  const punti = Array.from({ length: 170 }, () => ({
    a: Math.random() * 6.283, r0: lontano * (0.55 + Math.random() * 0.5), giro: (Math.random() - 0.5) * 1.6,
    t: 0.75 + Math.random() * 0.5, ritardo: Math.random() * 0.25, s: (0.6 + Math.random() * 1.6) * dpr,
    c: colori[Math.floor(Math.random() * colori.length)],
  }));
  const inizio = performance.now();
  const passo = (ora) => {
    const t = (ora - inizio) / 1000;
    // la scia: ciò che c'era sbiadisce verso il trasparente (lo sfondo viola resta visibile)
    ctx.globalCompositeOperation = 'destination-out'; ctx.fillStyle = 'rgba(0,0,0,0.3)';
    ctx.fillRect(0, 0, c.width, c.height); ctx.globalCompositeOperation = 'source-over';
    if (t > 1.45) { ctx.clearRect(0, 0, c.width, c.height); return; }
    for (const p of punti) {
      const k = Math.min(1, Math.max(0, (t - p.ritardo) / p.t)), e = k * k * k;  // accelerano verso il centro
      if (k >= 1) continue;
      const r = p.r0 * (1 - e) + 40 * dpr * e, ang = p.a + p.giro * e;
      ctx.beginPath(); ctx.arc(cx + Math.cos(ang) * r, cy + Math.sin(ang) * r, p.s * (0.6 + e), 0, 6.283);
      ctx.fillStyle = `rgba(${p.c},${0.25 + 0.75 * e})`; ctx.fill();
    }
    requestAnimationFrame(passo);
  };
  requestAnimationFrame(passo);
}
function suonoAvvio() {
  // Solo un accordo leggero quando si accende il nucleo: niente ronzii, fruscii o suoni di respiro
  try {
    const ac = new AudioContext(), t0 = ac.currentTime + 1.05, uscita = ac.createGain();
    uscita.gain.value = 0.8; uscita.connect(ac.destination);
    [523.25, 659.25, 783.99, 1046.5].forEach((hz, i) => {
      const os = ac.createOscillator(), gs = ac.createGain(), t = t0 + i * 0.05;
      os.type = 'sine'; os.frequency.value = hz;
      gs.gain.setValueAtTime(0.0001, t); gs.gain.exponentialRampToValueAtTime(0.03, t + 0.04); gs.gain.exponentialRampToValueAtTime(0.0001, t + 1.4);
      os.connect(gs).connect(uscita); os.start(t); os.stop(t + 1.5);
    });
    setTimeout(() => ac.close(), 3500);
  } catch { /* senza audio l'animazione va bene lo stesso */ }
}
let timerAvvio = [];
let attesaVisibile = null;
function animazioneAvvio() {
  const el = $('#avvio');
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  timerAvvio.forEach(clearTimeout);
  if (attesaVisibile) document.removeEventListener('visibilitychange', attesaVisibile);
  el.classList.remove('gioca'); document.body.classList.remove('entra');
  el.classList.add('attesa');  // subito lo sfondo scuro dell'accensione, anche prima che la finestra si veda
  let finita;
  fineAvvio = new Promise((ok) => { finita = ok; });
  // Dopo tanto tempo nascosta, la finestra impiega circa un secondo a ridisegnarsi: l'animazione parte solo
  // quando è davvero visibile e disegna (due fotogrammi), altrimenti l'inizio andava perso nel nero
  const parti = () => requestAnimationFrame(() => requestAnimationFrame(() => {
    el.classList.remove('attesa');
    void el.offsetWidth;  // così l'animazione riparte da capo anche se era già in corso
    el.classList.add('gioca');
    scintille();
    if (voceAttiva && new URLSearchParams(location.search).has('app')) suonoAvvio();  // solo nell'app, non nel browser
    timerAvvio.push(setTimeout(finita, DURATA_AVVIO));
    timerAvvio.push(setTimeout(() => document.body.classList.add('entra'), DURATA_AVVIO - 150));
    timerAvvio.push(setTimeout(() => { el.classList.remove('gioca'); document.body.classList.remove('entra'); }, DURATA_AVVIO + 1400));
  }));
  if (document.visibilityState === 'visible') { parti(); return; }
  attesaVisibile = () => {
    if (document.visibilityState !== 'visible') return;
    document.removeEventListener('visibilitychange', attesaVisibile); attesaVisibile = null; parti();
  };
  document.addEventListener('visibilitychange', attesaVisibile);
}
$('#avvio').addEventListener('click', () => {  // clic: si salta all'interfaccia
  timerAvvio.forEach(clearTimeout); $('#avvio').classList.remove('gioca', 'attesa'); document.body.classList.remove('entra');
  fineAvvio = Promise.resolve();
});
window.animazioneAvvio = animazioneAvvio;
// quando la finestra si nasconde: l'ultima immagine è già lo sfondo scuro dell'accensione, così riaprendola non
// si vede per un attimo l'interfaccia vecchia prima dell'animazione
window.preparaAvvio = () => { if (!matchMedia('(prefers-reduced-motion: reduce)').matches) $('#avvio').classList.add('attesa'); };
let riletta = false;  // si è appena riletta da sola (una versione nuova, una funzione arrivata): si riparte da dov'era, senza l'accensione
try { riletta = Date.now() - Number(sessionStorage.getItem('morgana_riletta') || 0) < 15000; sessionStorage.removeItem('morgana_riletta'); } catch { /* si vede l'accensione */ }
if (VISORE || riletta) { /* niente accensione */ }
else if (new URLSearchParams(location.search).has('nascosta')) window.preparaAvvio();  // partita nascosta con Windows
else animazioneAvvio();

// ---------------------------------------------------------------- audio e analizzatore
const audio = $('#audio');
let ctxAudio = null, analizzatore = null, spettro = null;
let volumeVoce = null, timerRialza = 0;
const coda = [];

// L'analizzatore fa "ballare" la sfera con la voce. Si collega solo quando il browser permette l'audio,
// altrimenti la voce resterebbe muta: in quel caso l'audio suona normalmente, senza animazione.
async function preparaAnalizzatore() {
  try {
    ctxAudio = ctxAudio || new AudioContext();
    if (ctxAudio.state !== 'running') await Promise.race([ctxAudio.resume(), new Promise((r) => setTimeout(r, 300))]);
    if (analizzatore || ctxAudio.state !== 'running') return;
    const sorgente = ctxAudio.createMediaElementSource(audio);
    analizzatore = ctxAudio.createAnalyser();
    analizzatore.fftSize = 256;
    spettro = new Uint8Array(analizzatore.frequencyBinCount);
    volumeVoce = ctxAudio.createGain();  // per abbassarla quando qualcuno le parla sopra (vedi abbassaVoce)
    sorgente.connect(analizzatore); analizzatore.connect(volumeVoce); volumeVoce.connect(ctxAudio.destination);
  } catch (e) { console.warn('Analizzatore audio non disponibile', e); }
}
document.addEventListener('pointerdown', () => preparaAnalizzatore(), { once: true });

// Qualcuno le parla sopra mentre parla: la sua voce si abbassa subito, così si sente chi parla; se non era una
// richiesta per lei torna su (dal PC «rialza», o da sola dopo qualche secondo)
function abbassaVoce(giu) {
  clearTimeout(timerRialza);
  const valore = giu ? 0.25 : 1;
  if (volumeVoce && ctxAudio) volumeVoce.gain.setTargetAtTime(valore, ctxAudio.currentTime, giu ? 0.03 : 0.12);
  else audio.volume = valore;
  if (giu) timerRialza = setTimeout(() => abbassaVoce(false), 8000);
}

function testoPerVoce(t) { return String(t || '').replace(/```[\s\S]*?```/g, ' ').replace(/https?:\/\/\S+/g, '').replace(/[*_#`>]/g, '').trim(); }

// Morgana parla con una voce sola, sempre la stessa: se il suo audio non arriva resta in silenzio (la risposta è
// scritta nella chat) invece di passare alla voce di Windows, che ha un altro timbro
function accodaAudio(url, testo, pcm) {
  if (!voceAttiva || !(url || pcm)) return;
  coda.push({ url, testo, pcm });
  if (!inRiproduzione) prossimoAudio();
}
// le parti audio di un messaggio (risposte, avvisi, «Dimmi!»)
function accodaParti(d) {
  (d.audio_parti || (d.audio ? [{ url: d.audio, testo: d.testo }] : [])).forEach((p) => accodaAudio(p.url, p.testo, p.pcm));
}

// Le parti di una risposta si suonano una dopo l'altra; "turno" cambia quando l'utente la interrompe
let inRiproduzione = false;
let turno = 0;
let fontiGrezze = [];  // pezzi della voce già in programma nel contesto audio
let fermaDownload = null;  // per lasciar perdere l'audio in arrivo quando l'utente la interrompe
// all'accensione del PC (o dopo un'immagine) la voce si sta preparando: si aspetta lei, non un'altra
const LIMITE_PRIMA_VOCE = 55000;
let rispostaArrivata = 0;  // cronometro: dall'arrivo della risposta all'inizio della voce (finisce nel registro)
function segnaVocePartita() {
  if (rispostaArrivata) { registra(`voce partita dopo ${Math.round(performance.now() - rispostaArrivata)} ms`); rispostaArrivata = 0; }
}
let parteDaMostrare = '';  // il testo della parte che sta per cominciare: i sottotitoli partono con la voce
async function prossimoAudio() {
  const voce = coda.shift();
  if (!voce) {
    inRiproduzione = false;
    fineParlato();
    if (chiusura) eseguiChiusura();
    return;
  }
  inRiproduzione = true;
  parteDaMostrare = voce.testo || '';
  const mio = turno;
  try {
    await preparaAnalizzatore(); if (mio !== turno) return;
    // il contesto audio suona anche a finestra nascosta (il lettore <audio> lì resta fermo finché non la riapri)
    const contesto = ctxAudio && ctxAudio.state === 'running';
    if (contesto && voce.pcm) await suonaGrezzo(voce.pcm, mio);
    else if (contesto && voce.url && !voce.url.includes('/api/voce_diretta/')) await suonaFile(voce.url, mio);
    else await suonaLettore(voce.url, mio);
  } catch (e) {
    if (mio === turno) registra(`voce non riprodotta: ${e.message}`);
  }
  if (mio === turno) prossimoAudio();
}

// una frase già pronta (un file intero, es. «Dimmi!»): decodificata e suonata nel contesto audio
async function suonaFile(url, mio) {
  const stop = new AbortController(); fermaDownload = stop;
  const limite = setTimeout(() => stop.abort(), LIMITE_PRIMA_VOCE);
  const dati = await fetch(url, { signal: stop.signal })
    .then((r) => { if (!r.ok) throw new Error(`risposta ${r.status}`); return r.arrayBuffer(); })
    .finally(() => clearTimeout(limite));
  const suono = await ctxAudio.decodeAudioData(dati);
  if (mio !== turno) return;
  const fonte = ctxAudio.createBufferSource();
  fonte.buffer = suono; fonte.connect(analizzatore || ctxAudio.destination);
  const finita = new Promise((ok) => { fonte.onended = ok; });
  inizioParlato(); segnaVocePartita();
  fonte.start(); fontiGrezze = [fonte];
  await finita;
  fontiGrezze = [];
}

// il lettore <audio> (MP3 in diretta): per i telefoni, o se il contesto audio non c'è
function suonaLettore(url, mio) {
  return new Promise((fatto, errore) => {
    let partito = false;
    const fine = (e) => {
      clearTimeout(guardia); audio.onended = audio.onerror = audio.onpause = null;
      if (e) errore(e); else fatto();
    };
    const guardia = setTimeout(() => { if (!partito) { audio.pause(); fine(new Error('la voce non parte')); } }, LIMITE_PRIMA_VOCE);
    audio.onended = () => fine();
    audio.onerror = () => fine(new Error('audio non valido'));
    audio.onpause = () => { if (mio !== turno) fine(); };  // interrotta dall'utente
    audio.addEventListener('playing', () => { partito = true; }, { once: true });
    audio.src = url;
    audio.play().catch((e) => { if (!partito) fine(e); });
  });
}

// Voce della scheda video "grezza" (PCM 16 bit, 24 kHz), suonata mentre arriva: con l'MP3 il browser aspetterebbe di
// averne circa un secondo prima di iniziare. Di solito passa da un lettore continuo (voce_worklet.js): tanti pezzetti
// suonati uno dopo l'altro facevano un piccolo scatto a ogni giunta e uno più forte se un pezzo arrivava in ritardo.
let lettoreContinuo = null;
function preparaLettoreContinuo() {
  if (!lettoreContinuo) {
    lettoreContinuo = ctxAudio && ctxAudio.audioWorklet
      ? ctxAudio.audioWorklet.addModule('/static/voce_worklet.js').then(() => true, (e) => { console.warn('Lettore continuo non disponibile', e); return false; })
      : Promise.resolve(false);
  }
  return lettoreContinuo;
}
async function suonaGrezzo(url, mio) {
  if (await preparaLettoreContinuo()) return suonaContinuo(url, mio);
  return suonaGrezzoAPezzi(url, mio);
}

// da PCM 16 bit (byte) a numeri tra -1 e 1; un byte rimasto a metà passa al pezzo dopo
function pcmInNumeri(byte, avanzo) {
  if (avanzo) { const u = new Uint8Array(avanzo.length + byte.length); u.set(avanzo); u.set(byte, avanzo.length); byte = u; }
  const resto = byte.length % 2 ? byte.slice(-1) : null;
  const n = (byte.length - (resto ? 1 : 0)) / 2, vista = new DataView(byte.buffer, byte.byteOffset, n * 2);
  const numeri = new Float32Array(n);
  for (let i = 0; i < n; i++) numeri[i] = vista.getInt16(i * 2, true) / 32768;
  return [numeri, resto];
}

// Quanto suono tenere da parte prima di cominciare. Di solito il primo pezzo (un terzo di secondo): la voce parte
// subito. Dopo una risposta con pause si aspetta anche il secondo pezzo, per qualche risposta, poi si torna come prima.
const RISERVA_NORMALE = 0.25, RISERVA_PRUDENTE = 0.5;
let riservaVoce = RISERVA_NORMALE;
// il blocco più lungo della finestra mentre parla: se la voce fa pause, nel registro si vede se era colpa sua
let bloccoMassimo = 0;
try {
  new PerformanceObserver((elenco) => {
    if (inRiproduzione) for (const e of elenco.getEntries()) bloccoMassimo = Math.max(bloccoMassimo, e.duration);
  }).observe({ type: 'longtask' });
} catch { /* browser senza questa misura */ }

// La voce si legge dal server in un thread a parte (voce_lettore.js) che passa i pezzi direttamente al lettore
// continuo: se la finestra è occupata il suono arriva lo stesso. Risolve con i secondi arrivati, -1 se l'utente l'ha
// interrotta; se il thread a parte non si può usare, rifiuta con «nonDisponibile» e si legge dalla finestra.
let lettoreInDisparte = typeof Worker !== 'undefined' && typeof MessageChannel !== 'undefined';
function leggiInDisparte(url, nodo) {
  return new Promise((ok, no) => {
    let lettore;
    try { lettore = new Worker('/static/voce_lettore.js'); } catch (e) { no(Object.assign(e, { nonDisponibile: true })); return; }
    let arrivato = false, chiuso = false;
    const stop = new AbortController(); fermaDownload = stop;
    const finisci = (esito) => { if (chiuso) return; chiuso = true; lettore.terminate(); esito(); };
    stop.signal.addEventListener('abort', () => finisci(() => ok(-1)));
    lettore.onmessage = ({ data }) => {
      arrivato = true;
      if (data.tipo === 'fatto') finisci(() => ok(data.secondi));
      else if (data.tipo === 'errore') {
        if (data.secondi) { registra(`voce diretta interrotta: ${data.messaggio}`); finisci(() => ok(data.secondi)); }
        else finisci(() => no(new Error(data.messaggio)));
      }
    };
    // il file del lettore non si carica (o il thread non parte): niente è arrivato, si torna al modo di prima
    lettore.onerror = (e) => {
      if (e && e.preventDefault) e.preventDefault();
      finisci(() => no(Object.assign(new Error((e && e.message) || 'lettore della voce non disponibile'), { nonDisponibile: !arrivato })));
    };
    const canale = new MessageChannel();
    nodo.port.postMessage({ tipo: 'porta', porta: canale.port1 }, [canale.port1]);
    lettore.postMessage({ tipo: 'leggi', url: new URL(url, location.href).href, porta: canale.port2, primaVoce: LIMITE_PRIMA_VOCE },
      [canale.port2]);
  });
}

// il modo di prima: la finestra legge la voce e la passa al lettore continuo
async function leggiNellaFinestra(url, nodo, mio) {
  const stop = new AbortController(); fermaDownload = stop;
  const limite = setTimeout(() => stop.abort(), LIMITE_PRIMA_VOCE);
  const r = await fetch(url, { signal: stop.signal }).finally(() => clearTimeout(limite));
  if (!r.ok || !r.body) throw new Error(`risposta ${r.status}`);
  const lettore = r.body.getReader();
  let secondi = 0, avanzo = null;
  const leggi = () => {
    let timer;
    const scaduto = new Promise((_, no) => { timer = setTimeout(() => no(new Error('la voce non arriva')), secondi ? 10000 : LIMITE_PRIMA_VOCE); });
    return Promise.race([lettore.read(), scaduto]).finally(() => clearTimeout(timer));
  };
  try {
    for (;;) {
      const { done, value } = await leggi();
      if (mio !== turno) { lettore.cancel().catch(() => {}); return -1; }
      if (done) break;
      const [numeri, resto] = pcmInNumeri(value, avanzo); avanzo = resto;
      if (!numeri.length) continue;
      secondi += numeri.length / 24000;
      nodo.port.postMessage({ tipo: 'pezzo', dati: numeri }, [numeri.buffer]);
    }
  } catch (e) {
    lettore.cancel().catch(() => {});
    if (mio !== turno) return -1;  // l'ha interrotta l'utente
    if (!secondi) throw e;  // non è arrivato niente
    registra(`voce diretta interrotta: ${e.message}`);
  }
  if (secondi) nodo.port.postMessage({ tipo: 'fine' });
  return secondi;
}

async function suonaContinuo(url, mio) {
  const nodo = new AudioWorkletNode(ctxAudio, 'voce-diretta', {
    numberOfInputs: 0, outputChannelCount: [1], processorOptions: { frequenza: 24000, riserva: riservaVoce, ripresa: 0.2 },
  });
  nodo.connect(analizzatore || ctxAudio.destination);
  let partitoAlle = 0, pause = 0, mutoMs = 0, chiuso = false;
  let finito;
  const fine = new Promise((ok) => { finito = ok; });
  const chiudi = () => { if (!chiuso) { chiuso = true; try { nodo.disconnect(); } catch { /* già staccato */ } } finito(); };
  nodo.port.onmessage = ({ data }) => {
    if (data.tipo === 'partito') { partitoAlle = performance.now(); if (mio === turno) { inizioParlato(); segnaVocePartita(); } }
    else if (data.tipo === 'buco') { pause++; mutoMs += data.ms; }
    else if (data.tipo === 'finito') chiudi();
  };
  // per zittisci(): sfuma in pochi millesimi invece di troncare l'onda a metà
  const ferma = { stop: () => { nodo.port.postMessage({ tipo: 'ferma' }); setTimeout(chiudi, 300); } };
  fontiGrezze = [ferma];
  bloccoMassimo = 0;
  let secondi, inDisparte = lettoreInDisparte;
  try {
    try {
      secondi = inDisparte ? await leggiInDisparte(url, nodo) : await leggiNellaFinestra(url, nodo, mio);
    } catch (e) {
      if (!e || !e.nonDisponibile) throw e;
      lettoreInDisparte = inDisparte = false;
      registra(`lettore della voce a parte non disponibile (${e.message}): leggo dalla finestra`);
      secondi = await leggiNellaFinestra(url, nodo, mio);
    }
  } catch (e) {
    chiudi();
    throw e;
  }
  if (secondi < 0 || mio !== turno) return;  // l'ha interrotta l'utente
  if (!secondi) { chiudi(); throw new Error('nessun suono ricevuto'); }
  // di solito finisce col messaggio del lettore; questo è solo un paracadute se il contesto audio si blocca
  const resta = secondi * 1000 - (partitoAlle ? performance.now() - partitoAlle : 0) + mutoMs + 3000;
  await Promise.race([fine, new Promise((ok) => setTimeout(ok, Math.max(3000, resta)))]);
  chiudi();
  if (pause) {
    const occupata = bloccoMassimo >= 150 ? `, finestra occupata fino a ${Math.round(bloccoMassimo)} ms` : '';
    registra(`voce: ${pause} pause perché il suono arrivava in ritardo (${mutoMs} ms in tutto${occupata}`
      + `${inDisparte ? '' : ', letta dalla finestra'})`);
    riservaVoce = RISERVA_PRUDENTE;
  } else {
    riservaVoce = Math.max(RISERVA_NORMALE, riservaVoce - 0.05);
  }
  if (mio === turno && fontiGrezze[0] === ferma) fontiGrezze = [];
}

// il modo di prima (se il browser non ha il lettore continuo): un pezzo dopo l'altro nel contesto audio
async function suonaGrezzoAPezzi(url, mio) {
  // la voce deve iniziare entro il limite (e non fermarsi per più di 10 secondi a metà): altrimenti si passa oltre,
  // invece di restare in silenzio con la risposta in coda
  const stop = new AbortController(); fermaDownload = stop;
  const limite = setTimeout(() => stop.abort(), LIMITE_PRIMA_VOCE);
  const r = await fetch(url, { signal: stop.signal }).finally(() => clearTimeout(limite));
  if (!r.ok || !r.body) throw new Error(`risposta ${r.status}`);
  const lettore = r.body.getReader();
  let quando = 0, avanzo = null;
  const leggi = () => {
    let timer;
    const scaduto = new Promise((_, no) => { timer = setTimeout(() => no(new Error('la voce non arriva')), quando ? 10000 : LIMITE_PRIMA_VOCE); });
    return Promise.race([lettore.read(), scaduto]).finally(() => clearTimeout(timer));
  };
  try {
    for (;;) {
      const { done, value } = await leggi();
      if (mio !== turno) { lettore.cancel().catch(() => {}); return; }
      if (done) break;
      let byte = value;
      if (avanzo) { const u = new Uint8Array(avanzo.length + byte.length); u.set(avanzo); u.set(byte, avanzo.length); byte = u; avanzo = null; }
      if (byte.length % 2) { avanzo = byte.slice(-1); byte = byte.subarray(0, byte.length - 1); }
      if (!byte.length) continue;
      const vista = new DataView(byte.buffer, byte.byteOffset, byte.length), n = byte.length / 2;
      const pezzo = ctxAudio.createBuffer(1, n, 24000), canale = pezzo.getChannelData(0);
      for (let i = 0; i < n; i++) canale[i] = vista.getInt16(i * 2, true) / 32768;
      const fonte = ctxAudio.createBufferSource();
      fonte.buffer = pezzo; fonte.connect(analizzatore || ctxAudio.destination);
      if (!quando) {
        quando = ctxAudio.currentTime + 0.03;
        inizioParlato(); segnaVocePartita();
      }
      quando = Math.max(quando, ctxAudio.currentTime + 0.01);
      fonte.start(quando); quando += pezzo.duration;
      fontiGrezze.push(fonte);
    }
  } catch (e) {
    lettore.cancel().catch(() => {});
    if (!quando) throw e;  // non è partito niente
    if (mio !== turno) return;  // l'ha interrotta l'utente
    registra(`voce diretta interrotta: ${e.message}`);
  }
  if (!quando) throw new Error('nessun suono ricevuto');
  await new Promise((ok) => setTimeout(ok, Math.max(0, (quando - ctxAudio.currentTime) * 1000)));
  if (mio === turno) fontiGrezze = [];
}

// due note brevi e morbide: «ti ho sentito, ci sto lavorando» (utile anche a finestra chiusa)
async function suonoAscolto() {
  try {
    await preparaAnalizzatore();
    const ctx = ctxAudio; if (!ctx || ctx.state !== 'running') return;
    const t = ctx.currentTime + 0.01;
    [[880, 0], [1320, 0.09]].forEach(([freq, dopo]) => {
      const osc = ctx.createOscillator(), vol = ctx.createGain();
      osc.type = 'sine'; osc.frequency.value = freq;
      vol.gain.setValueAtTime(0.0001, t + dopo);
      vol.gain.exponentialRampToValueAtTime(0.06, t + dopo + 0.02);
      vol.gain.exponentialRampToValueAtTime(0.0001, t + dopo + 0.16);
      osc.connect(vol).connect(ctx.destination); osc.start(t + dopo); osc.stop(t + dopo + 0.18);
    });
  } catch { /* nessun suono: pazienza */ }
}

function fermaGrezzo() { fontiGrezze.forEach((f) => { try { f.stop(); } catch { /* già finito */ } }); fontiGrezze = []; }

// Nell'app il microfono lo ascolta il PC: la finestra gli dice quando Morgana parla, così non sente se stessa
const MODO_APP = new URLSearchParams(location.search).has('app');
let orecchioPc = false;
let wsCorrente = null;
function wsInvia(dati) { if (wsCorrente && wsCorrente.readyState === 1) wsCorrente.send(JSON.stringify(dati)); }

function inizioParlato() {
  impostaStato('parla'); mic.inPausa = true; if (orecchioPc) wsInvia({ tipo: 'parlo' });
  if (parteDaMostrare) { mostraDidascalia(parteDaMostrare); parteDaMostrare = ''; }
}
function fineParlato() {
  fineParlatoTs = Date.now();
  if (orecchioPc) wsInvia({ tipo: 'zitta' });
  statoDiRiposo();
  setTimeout(() => { mic.inPausa = false; }, 350);
}
audio.addEventListener('play', inizioParlato);
audio.addEventListener('playing', segnaVocePartita);

// "Morgana, chiuditi / riavviati": prima finisce di salutare, poi si spegne
let chiusura = null;
function eseguiChiusura() {
  if (!chiusura) return;
  const azione = chiusura; chiusura = null;
  registra(`${azione} richiesto dall'utente`);
  post(`/api/${azione}`, {}).catch(() => {});
}

function zittisci() {
  turno++; coda.length = 0; inRiproduzione = false; abbassaVoce(false);
  if (fermaDownload) { fermaDownload.abort(); fermaDownload = null; }  // la voce in arrivo non serve più
  audio.pause(); fermaGrezzo(); fineParlato();
}

// ---------------------------------------------------------------- Morgana (sfera animata)
const orb = { canvas: $('#orb'), t: 0, particelle: [], liscio: 0 };
for (let i = 0; i < 90; i++) {
  orb.particelle.push({ a: Math.random() * 6.283, r: 1.2 + Math.random() * 0.55, v: (0.15 + Math.random() * 0.35) * (Math.random() < 0.5 ? -1 : 1), s: Math.random() * 1.5 + 0.4, inc: 0.3 + Math.random() * 0.5 });
}

// Il nucleo di Morgana: punti distribuiti su una sfera (spirale di Fibonacci) che ruota in 3D. Con la voce la
// superficie si increspa (le frequenze della sua voce dall'alto in basso, la tua quando ascolta), quando pensa i punti
// girano a vortice. Colori: viola a riposo, azzurro mentre ascolta, rosa chiaro mentre parla.
const NUCLEO = (() => {
  const n = 1200, punti = [], aureo = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < n; i++) {
    const y = 1 - (i / (n - 1)) * 2, r = Math.sqrt(1 - y * y), th = aureo * i;
    punti.push({ x: Math.cos(th) * r, y, z: Math.sin(th) * r, f: Math.random() * 6.283, s: 0.6 + Math.random() * 0.9 });
  }
  return punti;
})();
function disegnaNucleo(ctx, rr, L, freq, vel, dpr) {
  const t = orb.t, ry = t * 0.32 * vel, rx = 0.38 + Math.sin(t * 0.21) * 0.18;
  const cy = Math.cos(ry), sy = Math.sin(ry), cx = Math.cos(rx), sx = Math.sin(rx);
  const [cr, cg, cb] = colTema.nucleo[stato] || colTema.nucleo.riposo;  // i colori del tema, stato per stato
  const vortice = stato === 'pensa' ? 1.6 : 0;
  ctx.save(); ctx.globalCompositeOperation = 'lighter';
  for (const p of NUCLEO) {
    // vortice: mentre pensa ogni «parallelo» gira a una velocità diversa
    let x = p.x, z = p.z;
    if (vortice) { const a = t * vortice * (0.4 + Math.abs(p.y)), ca = Math.cos(a), sa = Math.sin(a); [x, z] = [x * ca - z * sa, x * sa + z * ca]; }
    const x1 = x * cy - z * sy, z1 = x * sy + z * cy;
    const y2 = p.y * cx - z1 * sx, z2 = p.y * sx + z1 * cx;
    let onda;
    if (freq) onda = (freq[Math.floor(((p.y + 1) / 2) * freq.length * 0.5)] / 255) * 0.32;
    else onda = Math.sin(p.y * 7 + t * 2.2 + p.f) * (0.025 + L * 0.12) + L * 0.12 * Math.sin(t * 9 + p.f * 3);
    const raggio = rr * (0.98 + onda), profondita = (z2 + 1) / 2;  // 0 dietro, 1 davanti
    const lato = (0.7 + profondita * 1.5) * p.s * dpr * (1 + L * 0.6);
    const alfa = 0.12 + profondita * 0.75 * (0.75 + 0.25 * Math.sin(t * 3 + p.f));
    ctx.fillStyle = `rgba(${cr},${cg},${cb},${alfa.toFixed(3)})`;
    ctx.fillRect(x1 * raggio - lato / 2, y2 * raggio - lato / 2, lato, lato);
  }
  ctx.restore();
}

// Quante volte al secondo ridisegnare le animazioni. La voce di Morgana si genera sulla stessa scheda video: ridisegnata
// a ogni fotogramma dello schermo (anche 144 al secondo) la finestra le rubava tanto lavoro da farla restare indietro
// (pause e scatti). Mentre pensa e parla ne bastano 30, gli altri momenti 60.
function fotogrammiAlSecondo(s) { return s === 'pensa' || s === 'parla' ? 30 : 60; }
let orbPrima = 0;
function disegnaOrb(adesso = performance.now()) {
  if (adesso - orbPrima < 1000 / fotogrammiAlSecondo(stato) - 2) { requestAnimationFrame(disegnaOrb); return; }
  const dt = Math.min(0.05, (adesso - orbPrima) / 1000); orbPrima = adesso;
  const c = orb.canvas, ctx = c.getContext('2d'), dpr = devicePixelRatio || 1;
  const w = Math.round(c.clientWidth * dpr), h = Math.round(c.clientHeight * dpr);
  if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
  ctx.clearRect(0, 0, w, h);
  orb.t += dt;
  const cx = w / 2, cy = h / 2, R = Math.min(w, h) * 0.24;

  let livello = 0, freq = null;
  if (stato === 'parla' && analizzatore && (!audio.paused || fontiGrezze.length)) {
    analizzatore.getByteFrequencyData(spettro); freq = spettro;
    livello = Math.min(1, spettro.reduce((a, b) => a + b, 0) / spettro.length / 110);
  } else if (stato === 'parla') {
    livello = 0.35 + 0.25 * Math.sin(orb.t * 9);
  } else if (stato === 'ascolto') {
    livello = Math.min(1, mic.livello * 14);
  } else if (stato === 'attesa') {
    livello = Math.min(0.5, mic.livello * 5);
  }
  orb.liscio += (livello - orb.liscio) * Math.min(1, dt * 11);
  if (avatarVisibile) { requestAnimationFrame(disegnaOrb); return; }  // si vede l'ologramma: il livello della voce basta
  const L = orb.liscio, vel = stato === 'pensa' ? 3.2 : 1;
  const respiro = 1 + Math.sin(orb.t * 1.6) * 0.025 + L * 0.1;

  const [cA, cB, cC] = colTema.alone;
  const alone = ctx.createRadialGradient(cx, cy, R * 0.6, cx, cy, R * 2.3);
  alone.addColorStop(0, rgb(cA, 0.32 + L * 0.3));
  alone.addColorStop(0.45, rgb(cB, 0.16));
  alone.addColorStop(1, rgb(cC, 0));
  ctx.fillStyle = alone; ctx.fillRect(0, 0, w, h);

  ctx.save(); ctx.translate(cx, cy);
  const [a1, a2, a3] = colTema.anelli;
  const anelli = [
    { r: 1.55, sx: 1, sy: 0.32, v: 0.25, col: rgb(a1, 0.55), d: [2, 10] },
    { r: 1.78, sx: 1, sy: 0.22, v: -0.18, col: rgb(a2, 0.35), d: [30, 14] },
    { r: 1.4, sx: 0.36, sy: 1, v: 0.12, col: rgb(a3, 0.38), d: [] },
  ];
  anelli.forEach((a, i) => {
    ctx.save(); ctx.rotate(orb.t * a.v * vel + i);
    ctx.beginPath(); ctx.ellipse(0, 0, R * a.r * a.sx, R * a.r * a.sy, 0, 0, 6.283);
    ctx.setLineDash(a.d.map((x) => x * dpr)); ctx.lineWidth = 1.4 * dpr; ctx.strokeStyle = a.col; ctx.stroke();
    ctx.restore();
  });
  ctx.setLineDash([]);

  for (const p of orb.particelle) {
    p.a += p.v * dt * vel;
    const x = Math.cos(p.a) * R * p.r, y = Math.sin(p.a) * R * p.r * p.inc;
    ctx.beginPath(); ctx.arc(x, y, p.s * dpr * (1 + L * 0.8), 0, 6.283);
    ctx.fillStyle = rgb(colTema.particelle, 0.3 + 0.45 * Math.sin(p.a * 3 + orb.t) ** 2); ctx.fill();
  }

  const N = 128;
  ctx.beginPath();
  for (let i = 0; i <= N; i++) {
    const ang = (i / N) * 6.283;
    let amp;
    if (freq) {
      const k = Math.floor(((i <= N / 2 ? i : N - i) / (N / 2)) * freq.length * 0.55);
      amp = (freq[k] / 255) * 0.9;
    } else {
      amp = (Math.sin(ang * 6 + orb.t * 2) + Math.sin(ang * 3 - orb.t * 1.3)) * 0.035 + L * 0.35 * Math.abs(Math.sin(ang * 8 + orb.t * 8));
    }
    const r = R * 1.1 * respiro + amp * R * 0.4;
    const x = Math.cos(ang) * r, y = Math.sin(ang) * r;
    if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y);
  }
  ctx.closePath();
  const onde = colTema.onda;
  ctx.strokeStyle = stato === 'ascolto' ? onde.ascolto : onde.normale; ctx.globalAlpha = 0.85; ctx.lineWidth = 2 * dpr;
  ctx.shadowColor = stato === 'ascolto' ? onde.ombraAscolto : onde.ombra; ctx.shadowBlur = 18 * dpr; ctx.stroke();
  ctx.globalAlpha = 1; ctx.shadowBlur = 0;

  const rr = R * respiro;
  // un cuore luminoso piccolo dentro la sfera di particelle
  const g = ctx.createRadialGradient(0, 0, 0, 0, 0, rr * 0.75);
  g.addColorStop(0, `rgba(255,255,255,${0.55 + L * 0.35})`); g.addColorStop(0.35, rgb(colTema.particelle, 0.32));
  g.addColorStop(0.75, rgb(colTema.alone[1], 0.12)); g.addColorStop(1, rgb(colTema.alone[2], 0));
  ctx.beginPath(); ctx.arc(0, 0, rr * 0.75, 0, 6.283); ctx.fillStyle = g; ctx.fill();
  disegnaNucleo(ctx, rr, L, freq, vel, dpr);
  ctx.restore();
  requestAnimationFrame(disegnaOrb);
}
if (!VISORE) requestAnimationFrame(disegnaOrb);

// ---------------------------------------------------------------- chat
const messaggi = $('#messaggi');

function formatta(testo) {
  const blocchi = [];
  let t = String(testo || '').replace(/```(\w*)\n?([\s\S]*?)```/g, (_, _l, codice) => { blocchi.push(codice); return `\u0000${blocchi.length - 1}\u0000`; });
  t = esc(t)
    .replace(/`([^`\n]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>')
    .replace(/(https?:\/\/[^\s<]+)/g, '<a href="$1" target="_blank" rel="noopener">$1</a>')
    .replace(/\n/g, '<br>');
  return t.replace(/\u0000(\d+)\u0000/g, (_, i) => `<pre><button type="button" class="copia">Copia</button><code>${esc(blocchi[i])}</code></pre>`);
}

function scorriGiu() { messaggi.scrollTop = messaggi.scrollHeight; }

// Le domande che aspettano un sì (vedi morgana/approvazioni.py): arrivano anche sul telefono. Si risponde da dove si vuole, una
// volta sola: dall'altra parte i pulsanti si spengono da soli.
const DOMANDA = /^(approva|rifiuta) ([0-9a-f]{8})$/;
async function rispondiDomanda(codice, si) {
  const r = await post('/api/approvazioni', { codice, si }).catch(() => ({ testo: 'Non riesco a parlare con Morgana: riprova tra un momento.' }));
  const testo = r.testo || r.errore || 'Fatto.';
  aggiungiMessaggio('morgana', testo);
  mostraDidascalia(testo, { ritmo: RITMO_LETTURA });
  if (voceAttiva) post('/api/parla', { testo }).then(accodaParti).catch(() => {});
  return r;
}
function domandaChiusa({ codice, si }) {
  document.querySelectorAll(`button[data-domanda="${CSS.escape(String(codice))}"]`).forEach((b) => {
    b.disabled = true;
    if (si !== undefined && (b.dataset.si === '1') === si) b.classList.add('scelta');
  });
  if (!document.querySelector('#sotto-azioni button:not(:disabled)')) $('#sotto-azioni').replaceChildren();
  suMisura?.domanda?.(codice);
}

function aggiungiMessaggio(tipo, testo, op = {}) {
  const el = document.createElement('div');
  el.className = `msg ${tipo}` + (op.categoria ? ` ${op.categoria}` : '');
  const icone = { salute: '💜', sistema: '⚠️', email: '📧', suggerimento: '✨', promemoria: '⏰' };
  let chi = tipo === 'utente' ? (op.parlante || 'Tu') : 'Morgana';
  if (tipo === 'notifica') chi = `${icone[op.categoria] || '💬'} Morgana`;
  reagisci(tipo, testo, op.categoria);
  el.innerHTML = `<span class="chi">${esc(chi)}</span><div class="corpo">${formatta(testo)}</div>`;
  if (op.immagine) el.insertAdjacentHTML('beforeend', `<img class="anteprima" src="${esc(op.immagine)}" alt="allegato">`);

  // i pulsanti (Sì / No, o le scelte di un avviso): nella chat e, con la chat nascosta, anche sotto i sottotitoli.
  // Premuto uno, si spengono tutti e due i gruppi
  const scelte = op.conferma ? [{ etichetta: '✔ Sì, procedi', comando: 'Sì' }, { etichetta: '✖ No', comando: 'No', no: true }]
    : (op.azioni || []);
  if (scelte.length) {
    const gruppi = [el, ...(document.body.classList.contains('senza-chat') ? [$('#sotto-azioni')] : [])];
    if (gruppi.length > 1) $('#sotto-azioni').replaceChildren();
    const tutti = [];
    for (const dove of gruppi) {
      const box = document.createElement('div'); box.className = 'pulsanti-conferma';
      for (const a of scelte) {
        const b = document.createElement('button'); b.type = 'button'; b.textContent = a.etichetta;
        if (a.no) b.className = 'no';
        const domanda = DOMANDA.exec(a.comando || '');
        if (domanda) { b.dataset.domanda = domanda[2]; b.dataset.si = domanda[1] === 'approva' ? '1' : ''; }
        b.onclick = () => {
          tutti.forEach((x) => { x.disabled = true; });
          $('#sotto-azioni').replaceChildren();
          if (domanda) rispondiDomanda(domanda[2], domanda[1] === 'approva'); else invia(a.comando);
        };
        box.appendChild(b); tutti.push(b);
      }
      dove.appendChild(box);
    }
  }
  if (tipo === 'morgana') {
    const azioni = document.createElement('div'); azioni.className = 'msg-azioni';
    azioni.innerHTML = '<button title="Risposta utile">👍</button><button title="Risposta da migliorare">👎</button><button title="Riascolta">🔊</button><button title="Copia">📋</button>';
    const [su, giu, ascolta, copia] = azioni.querySelectorAll('button');
    const vota = (voto, b) => {
      if (azioni.dataset.votato) return;
      azioni.dataset.votato = 1; b.classList.add('scelto');
      post('/api/feedback', { voto, domanda: op.domanda || '', risposta: testo }).catch(() => {});
      if (voto < 0) aggiungiMessaggio('notifica', 'Grazie, ne terrò conto per migliorare. Se vuoi, dimmi cosa non andava.', { categoria: 'suggerimento' });
    };
    su.onclick = () => vota(1, su);
    giu.onclick = () => vota(-1, giu);
    ascolta.onclick = async () => {
      const r = await post('/api/parla', { testo }); voceAttiva = true; aggiornaBottoneVoce();
      accodaParti(r);
    };
    copia.onclick = () => navigator.clipboard.writeText(testo);
    el.appendChild(azioni);
  }
  messaggi.appendChild(el);
  scorriGiu();
  return el;
}

messaggi.addEventListener('click', (e) => {
  if (e.target.classList.contains('copia')) {
    navigator.clipboard.writeText(e.target.nextElementSibling.textContent);
    e.target.textContent = 'Copiato!'; setTimeout(() => { e.target.textContent = 'Copia'; }, 1500);
  }
  if (e.target.matches('img.anteprima')) apriImmagine(e.target.src, 'Immagine');
  if (e.target.matches('video.anteprima')) apriVideo(e.target.src);
});

let bollaAttesa = null;  // la bolla «sto scrivendo»: mentre lavora dice anche cosa sta usando
function mostraScrive() {
  const el = document.createElement('div');
  el.className = 'msg morgana';
  el.innerHTML = '<span class="scrive"><i></i><i></i><i></i></span><span class="fase"></span>';
  messaggi.appendChild(el); scorriGiu();
  bollaAttesa = el;
  return el;
}

// dopo una risposta, 2-3 pulsanti per continuare (li sceglie il programma da cosa ha appena fatto): sotto di lei
// e nel messaggio della chat; premuto uno, arriva a Morgana come se l'avessi scritto
function mostraSuggerimenti(lista, el) {
  const zona = $('#suggeriti');
  zona.replaceChildren();
  if (!lista?.length) return;
  const crea = () => {
    const box = document.createElement('div'); box.className = 'suggeriti';
    for (const s of lista.slice(0, 8)) {
      const b = document.createElement('button'); b.type = 'button'; b.textContent = s;
      b.onclick = () => invia(s);
      box.appendChild(b);
    }
    return box;
  };
  zona.appendChild(crea());
  if (el) el.querySelector('.corpo')?.after(crea());
}

function gestisciRisposta(r, domanda, parlante) {
  iPassi?.fine(!/^(NON FATTO|Non riesco|Non sono riuscita)/.test(r.testo || ''));
  ultimoScambio = Date.now();
  if (!(r.ui || []).some((u) => u.tipo === 'codice_pc')) {  // il codice è arrivato (anche a voce) o ha cambiato discorso
    codiceAtteso = 0;
    if ($('#codice-pc')?.dataset.richiesta) $('#codice-pc').remove();
  }
  // un gesto chiesto («saluta», «fai un inchino») si vede: lo fa e dice la sua battuta, senza scriverla. Se la sua figura
  // qui non c'è (la sfera, un computer senza grafica) resta scritta, se no sembrerebbe che non abbia fatto niente
  const zitta = r.solo_gesto && avatarVisibile, conVoce = voceAttiva && r.audio_parti?.length;
  if (zitta) {
    (r.ui || []).forEach((u) => gestisciUI(u, null));
    mostraDidascalia('');
    r.audio_parti = (r.audio_parti || []).map((p) => ({ ...p, testo: '' }));
  } else {
    const el = aggiungiMessaggio('morgana', r.testo, { domanda, conferma: r.conferma });
    (r.ui || []).forEach((u) => gestisciUI(u, el));
    mostraSuggerimenti(r.suggerimenti, el);
    mostraDidascalia(r.testo, conVoce ? { fermo: true } : { ritmo: RITMO_LETTURA });
  }
  rispostaArrivata = performance.now();
  if (conVoce) accodaParti(r);
  else statoDiRiposo();
  if (chiusura && !(voceAttiva && r.audio_parti?.length)) setTimeout(eseguiChiusura, 1200);  // senza voce: subito
}

// `mostra`: cosa scrivere nella chat al posto del testo intero (quando il testo porta con sé spiegazioni per lei)
async function invia(testo, mostra = null) {
  testo = (testo || '').trim();
  if (!testo && !allegato) return;
  zittisci();
  const visibile = mostra || (sembraCodice(testo) ? '🔒 [codice del PC]' : testo);  // il codice non resta scritto nella chat
  aggiungiMessaggio('utente', visibile || `📎 ${allegato.nome}`, { immagine: allegato?.immagine ? allegato.url : null });
  mostraDetto(visibile || `📎 ${allegato.nome}`);
  mostraDidascalia('');  // la frase di prima non resta sotto di lei mentre pensa alla nuova
  $('#sotto-azioni').replaceChildren();
  $('#suggeriti').replaceChildren();
  document.querySelectorAll('.msg .suggeriti').forEach((s) => s.remove());  // quelli vecchi non servono più
  const file = allegato; togliAllegato();
  impostaStato('pensa');
  (iPassi ||= montaPassi($('#centro'))).nuova(visibile);
  const attesa = mostraScrive();
  try {
    const r = await post('/api/chat', { testo, allegato: file?.nome, voce: voceAttiva });
    attesa.remove();
    gestisciRisposta(r, visibile);
  } catch (e) {
    attesa.remove();
    aggiungiMessaggio('morgana', "Ops, non riesco a raggiungere il mio programma. Prova a chiudermi e a riaprirmi dall'icona sul Desktop.");
    statoDiRiposo();
  }
}

// modulo di scrittura
const input = $('#input');
$('#modulo').addEventListener('submit', (e) => { e.preventDefault(); const t = input.value; input.value = ''; adattaInput(); invia(t); });
input.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('#modulo').requestSubmit(); } });
const adattaInput = () => { input.style.height = 'auto'; input.style.height = Math.min(input.scrollHeight, 140) + 'px'; };
input.addEventListener('input', adattaInput);

// allegati
$('#file').addEventListener('change', async (e) => {
  const f = e.target.files[0]; if (!f) return;
  const fd = new FormData(); fd.append('file', f);
  const chip = $('#allegato-chip'); chip.hidden = false; chip.textContent = `Carico ${f.name}…`;
  try {
    allegato = await post('/api/carica', fd);
    if (/\.morgana$/i.test(f.name)) { const nome = allegato.nome; togliAllegato(); e.target.value = ''; iRegali.apri(nome); return; }  // una funzione regalata
    chip.innerHTML = `<span>📎 ${esc(f.name)}</span><button type="button" title="Togli">✕</button>`;
    chip.querySelector('button').onclick = togliAllegato;
    if (!allegato.immagine && !input.value) input.value = 'Leggi il file che ti ho appena mandato e dimmi di cosa parla.';
    input.focus();
  } catch { chip.textContent = 'Caricamento non riuscito'; setTimeout(togliAllegato, 2000); }
  e.target.value = '';
});
function togliAllegato() { allegato = null; $('#allegato-chip').hidden = true; }

// ---------------------------------------------------------------- comandi dall'IA all'interfaccia
// Una funzione arrivata a finestra aperta: i suoi file qui sono ancora quelli vuoti (pacchetti.finta). Quello che voleva mostrare
// si mostra appena la finestra si è riletta
const FILE_DI = { casa: 'casa.js', social_apri: 'social.js', lato_apri: 'lato.js', offerte_apri: 'offerte.js', giochi: 'libreria.js', lol: 'libreria.js' };
function dopoLaRilettura(u) {
  if (!globalThis.NON_CE?.has(FILE_DI[u.tipo])) return false;
  try { sessionStorage.setItem('morgana_dopo', JSON.stringify({ u, quando: Date.now() })); } catch { /* si riapre a mano */ }
  controllaVersione();
  return true;
}
setTimeout(() => {
  let d = null;
  try { d = JSON.parse(sessionStorage.getItem('morgana_dopo')); sessionStorage.removeItem('morgana_dopo'); } catch { /* niente */ }
  if (d && Date.now() - d.quando < 60000) gestisciUI(d.u, null);
}, 1500);

function gestisciUI(u, el) {
  if (dopoLaRilettura(u)) return;
  if (scrivania() && sullaScrivania(u, el)) { scorriGiu(); return; }
  switch (u.tipo) {
    case 'scrivania': apriScrivania(u); break;
    case 'meteo': aggiornaMeteo(u.dati); break;
    case 'notizie': aggiornaNotizie(u.dati); break;
    case 'mappa': apriMappa(u.dati); break;
    case 'immagine':
      el?.insertAdjacentHTML('beforeend', `<img class="anteprima" src="${esc(u.url)}" alt="${esc(u.descrizione)}">`);
      apriImmagine(u.url, u.titolo || 'Immagine creata'); break;
    case 'video':
      el?.insertAdjacentHTML('beforeend', `<video class="anteprima" src="${esc(u.url)}" muted></video>`);
      apriVideo(u.url); break;
    case 'modello3d': {  // con l'ologramma aperto (magari con la fotocamera del telefono) il modello nuovo si apre lì
      const olo = document.querySelector('#pannello-corpo .ologramma iframe');
      if (olo?.contentWindow) olo.contentWindow.postMessage({ tipo: 'apri_modello', valore: u.url }, location.origin);
      else if (/\.glb($|\?)/i.test(u.url)) apriOlogramma(u.url, 'componi');  // fatto di componenti: subito sul banco, da smontare
      else apriModello3D(u.url, u.nome);
      break;
    }
    case 'edificio': apriEdificio(u); break;
    case 'prospetto': apriProspetto(u); break;
    case 'casa': apriCasa(); break;
    case 'modelli_online': apriModelliOnline(u); break;
    case 'sorveglianze': apriSorveglianze(); break;
    case 'ologramma': apriOlogramma(u.modello, u.opzione, u.pezzo); break;
    case 'telefono_push': apriTelefonoPush(); break;
    case 'codice': if (u.url) apriProgetto(u.url, u.nome || u.percorso, u.programma, u.percorso); break;
    case 'programmi': apriProgrammi(u.elenco || []); break;
    case 'documento': apriDocumento(u); break;
    case 'canzone':
      el?.insertAdjacentHTML('beforeend', `<audio class="anteprima" src="${esc(u.url)}" controls preload="none"></audio>`);
      apriCanzone(u); break;
    case 'mani': apriMani(u); break;
    case 'mani_indica': indicaEChiedi(u.domanda); break;
    case 'mani_stop': if (maniAttive) chiudiPannello(); break;
    case 'lista': case 'agenda': apriAgenda(u.lista); break;
      case 'posta': apriPosta(u); break;
    case 'trading': apriTrading(); break;
    case 'lol': case 'giochi': apriGiochi(u.scelto || ''); break;
    case 'scene': apriScene(); break;
    case 'gioco_avvio': el?.insertAdjacentHTML('beforeend', cartaGioco(u)); break;
    case 'spese': apriSpese(); break;
    case 'resoconto': apriResoconto(u); break;
    case 'concentrazione': apriConcentrazione(); break;
    case 'diario': apriDiario(); break;
    case 'lettura': apriLettura(u); break;
    case 'scheda': apriScheda(u); break;
    case 'partita': apriPartita(u); break;
    case 'cucina': apriCucina(); break;
    case 'sistema': apriSistema(); break;
    case 'tutorial': apriTutorial(); break;
    case 'codice_pc': chiediCodice(u); break;
    case 'impostazioni': apriImpostazioni(); break;
    case 'migliorie': pezziNuovi?.apri(); break;
    case 'capacita_apri': suMisura?.apri(u.id, u.novita); break;
    case 'funzioni': leFunzioni?.apri(u.detto); break;
    case 'da_sola': laDaSola.apri(); break;
    case 'offerte_apri': apriOfferte(); break;
    case 'social_apri': apriSocial(u); break;
    case 'regia_apri': apriRegia(u); break;
    case 'lato_apri': ilLato?.apri(u.id, u.pagina || 'home'); break;
    case 'lato_chiudi': ilLato?.chiudi(); break;
    case 'conoscersi': presentazioni.apri(); break;
    case 'regalo': if (u.ricevuto) iRegali.ricevuto(u.ricevuto); else iRegali.prepara(u.da_fare); break;
    case 'domande':  // «cosa devo approvare?»: ognuna con i suoi pulsanti
      for (const x of u.elenco || []) {
        aggiungiMessaggio('notifica', x.domanda, { categoria: 'suggerimento', azioni: [{ etichetta: x.si, comando: `approva ${x.codice}` }, { etichetta: x.no, comando: `rifiuta ${x.codice}`, no: true }] });
      }
      break;
    case 'capacita':  // il risultato di una funzione che ha imparato: foto segnata, ologramma a pezzi, file
      if (u.immagini?.[0]) el?.insertAdjacentHTML('beforeend', `<img class="anteprima" src="${esc(urlSicuro(u.immagini[0].url))}" alt="${esc(u.nome)}">`);
      suMisura?.mostra(u); break;
    // pannelli aperti a voce («apri la zona voci», «apri le chiavi»: comandi_rapidi.PANNELLI)
    case 'voci': apriVoci(); break;
    case 'chiavi': apriChiavi(); break;
    case 'app_necessarie': apriAppNecessarie(); break;
    case 'interfaccia': caricaInterfaccia(); break;
    case 'spegni': case 'riavvia': case 'nascondi':
      chiusura = u.tipo;
      setTimeout(eseguiChiusura, 15000);  // se l'audio non parte, si chiude comunque
      break;
    default: break;
  }
  scorriGiu();
}

// ---------------------------------------------------------------- pannello centrale
function apriPannello(titolo, contenuto, azioni = []) {
  if (pulisciPannello) { try { pulisciPannello(); } catch { /* niente */ } pulisciPannello = null; }
  $('#pannello-titolo').textContent = titolo;
  $('#pannello-corpo').replaceChildren(contenuto);
  $('#pannello-azioni').replaceChildren(...azioni);
  $('#pannello').hidden = false;
  $('#centro').classList.add('pannello-aperto');
  avatar?.presenta?.(true);   // il modello 3D esce con tutto il corpo, va di lato e ti mostra il pannello
}
function chiudiPannello() {
  if (pulisciPannello) { try { pulisciPannello(); } catch { /* niente */ } pulisciPannello = null; }
  $('#pannello').hidden = true;
  $('#pannello-corpo').replaceChildren();
  $('#centro').classList.remove('pannello-aperto');
  avatar?.presenta?.(false);   // torna al centro, solo il volto
}
$('#chiudi-pannello').onclick = chiudiPannello;
addEventListener('keydown', (e) => { if (e.key === 'Escape' && !$('#pannello').hidden) chiudiPannello(); });

function link(testo, href, scarica = false) {
  const a = document.createElement('a'); a.textContent = testo; a.href = urlSicuro(href); a.target = '_blank'; a.rel = 'noopener';
  if (scarica) a.download = '';
  return a;
}

function apriImmagine(url, titolo) {
  const box = document.createElement('div'); box.className = 'media';
  box.innerHTML = `<img src="${esc(url)}" alt="">`;
  apriPannello('🎨 ' + titolo, box, [link('⬇️ Scarica', url, true)]);
}

// Agenda: impegni in arrivo e liste (spesa, cose da fare...), con ✕ per togliere e un campo per aggiungere
// Le email divise per tipo (posta.py): private, lavoro, soldi…, le sospette con il perché, delle inutili solo quante
function apriPosta(u) {
  const box = document.createElement('div'); box.className = 'agenda posta';
  const gruppo = (g) => `<section><h3>${g.icona} ${esc(g.nome[0].toUpperCase() + g.nome.slice(1))} <small>${g.email.length}</small></h3><ul>${g.email.map((e) => `<li class="${e.importante ? 'imp' : ''}"><span><b>${e.da_leggere ? '● ' : ''}${esc(e.da)}</b><small>${esc(e.oggetto)}</small><small class="quando">${esc(e.quando)}${e.aspetta ? ' · aspetta una tua risposta' : ''}</small></span><button class="icona" data-leggi="${e.numero}" title="Leggimela">📖</button></li>`).join('')}</ul></section>`;
  const sospette = (u.sospette || []).length ? `<section class="attento"><h3>⚠️ Sospette <small>non cliccare</small></h3><ul>${u.sospette.map((e) => `<li><span><b>${esc(e.da)}</b><small>${esc(e.oggetto)}</small><small class="quando">${esc(e.perche)}</small></span></li>`).join('')}</ul></section>` : '';
  const inutili = Object.entries(u.inutili || {});
  box.innerHTML = sospette + (u.gruppi || []).map(gruppo).join('') + (inutili.length ? `<section><h3>🗑️ Inutili</h3><p class="nota">${inutili.map(([k, v]) => `${v} ${esc(k)}`).join(', ')}</p></section>` : '');
  if (!box.innerHTML) box.innerHTML = '<p class="nota">Nessuna email di questo tipo.</p>';
  box.addEventListener('click', (e) => { const b = e.target.closest('[data-leggi]'); if (b) invia(`Leggimi l'email numero ${b.dataset.leggi}`); });
  apriPannello('📧 Posta', box);
}

async function apriAgenda(listaInEvidenza) {
  const box = document.createElement('div'); box.className = 'agenda';
  apriPannello('📋 Agenda', box);
  const ridisegna = async () => {
    const a = await get('/api/agenda').catch(() => null);
    if (!a) { box.textContent = 'Non riesco a leggere l\'agenda.'; return; }
    const impegni = a.impegni.map((i) => `<li><span><b>${esc(i.quando_testo)}</b> · ${i.timer ? '⏱ ' + esc(i.testo.replace(/^il timer/, 'timer').replace(/ è finito$/, '')) : esc(i.testo)}</span><button class="icona" data-impegno="${i.id}" title="Cancella">✕</button></li>`).join('');
    const nomi = Object.keys(a.liste);
    if (listaInEvidenza && !nomi.includes(listaInEvidenza)) nomi.unshift(listaInEvidenza);
    if (!nomi.length) nomi.push('spesa');
    const liste = nomi.map((n) => `<section class="${n === listaInEvidenza ? 'evidenza' : ''}"><h3>${n === 'spesa' ? '🛒' : '📝'} ${esc(n)}</h3><ul>${(a.liste[n] || []).map((v) => `<li><span>${esc(v.voce)}</span><button class="icona" data-voce="${v.id}" title="Fatto / togli">✕</button></li>`).join('') || '<li class="vuota">Vuota</li>'}</ul><form data-lista="${esc(n)}"><input placeholder="Aggiungi…" aria-label="Aggiungi a ${esc(n)}"><button class="icona" title="Aggiungi">＋</button></form></section>`).join('');
    const scadenze = (a.scadenze || []).map((s) => `<li class="${s.vicina ? 'imp' : ''}"><span>${esc(s.testo)}${s.ripeti ? ` <small>${esc(s.ripeti)}</small>` : ''}${s.da_email ? ' <small>letta in un\'email</small>' : ''}</span><button class="icona" data-fatta="${esc(s.id)}" title="Fatta">✓</button><button class="icona" data-via="${esc(s.id)}" title="Togli">✕</button></li>`).join('');
    box.innerHTML = `<section><h3>⏳ Scadenze</h3><ul>${scadenze || '<li class="vuota">Nessuna: dimmi «il bollo scade il 31 gennaio».</li>'}</ul></section><section><h3>📅 Impegni</h3><ul>${impegni || '<li class="vuota">Nessun impegno: dimmi «domani alle 15 ho il dentista».</li>'}</ul></section>${liste}`;
  };
  box.addEventListener('click', async (e) => {
    const s = e.target.closest('button[data-fatta], button[data-via]');
    if (s) { await post(`/api/scadenze/${encodeURIComponent(s.dataset.fatta || s.dataset.via)}/${s.dataset.fatta ? 'fatta' : 'togli'}`, {}).catch(() => {}); ridisegna(); return; }
    const b = e.target.closest('button[data-impegno], button[data-voce]');
    if (!b) return;
    await fetch(b.dataset.impegno ? `/api/impegni/${b.dataset.impegno}` : `/api/liste/voce/${b.dataset.voce}`, { method: 'DELETE' });
    ridisegna();
  });
  box.addEventListener('submit', async (e) => {
    e.preventDefault();
    const input = e.target.querySelector('input');
    if (!input.value.trim()) return;
    await post(`/api/liste/${encodeURIComponent(e.target.dataset.lista)}`, { voce: input.value });
    ridisegna();
  });
  ridisegna();
}

// Trading simulato: valore del conto (con il grafico), posizioni, operazioni con il loro perché, mercati seguiti
const EURO = new Intl.NumberFormat('it-IT', { style: 'currency', currency: 'EUR' });
const PERC = (x) => `${x >= 0 ? '+' : ''}${x.toFixed(2).replace('.', ',')}%`;
const prezzoBello = (x) => (x >= 1000 ? EURO.format(Math.round(x)) : EURO.format(x));
async function apriTrading() {
  leFunzioni.usata('trading');
  const box = document.createElement('div'); box.className = 'trading';
  const pausa = document.createElement('button'), azzera = document.createElement('button'), aggiorna = document.createElement('button');
  aggiorna.textContent = '⟳ Aggiorna'; azzera.textContent = '↺ Ricomincia da 10.000 €';
  apriPannello('📈 Trading simulato', box, [pausa, aggiorna, azzera]);
  const disegnaGrafico = (canvas, punti, capitale) => {
    const ctx = canvas.getContext('2d'), dpr = devicePixelRatio || 1;
    const w = canvas.width = canvas.clientWidth * dpr, h = canvas.height = canvas.clientHeight * dpr;
    if (punti.length < 2) { ctx.fillStyle = 'rgba(196,181,253,.7)'; ctx.font = `${13 * dpr}px Inter`; ctx.fillText('Il grafico si riempie con il passare delle ore…', 12 * dpr, h / 2); return; }
    const valori = punti.map((p) => p[1]).concat(capitale), min = Math.min(...valori), max = Math.max(...valori), marg = (max - min) * 0.15 || 1;
    const t0 = punti[0][0], t1 = punti[punti.length - 1][0];
    const X = (t) => ((t - t0) / (t1 - t0 || 1)) * (w - 20 * dpr) + 10 * dpr, Y = (v) => h - ((v - min + marg) / (max - min + 2 * marg)) * h;
    ctx.setLineDash([4 * dpr, 6 * dpr]); ctx.strokeStyle = 'rgba(196,181,253,.35)'; ctx.lineWidth = dpr;
    ctx.beginPath(); ctx.moveTo(0, Y(capitale)); ctx.lineTo(w, Y(capitale)); ctx.stroke(); ctx.setLineDash([]);
    const sopra = punti[punti.length - 1][1] >= capitale, colore = sopra ? '103,232,249' : '248,113,113';
    const grad = ctx.createLinearGradient(0, 0, 0, h); grad.addColorStop(0, `rgba(${colore},.35)`); grad.addColorStop(1, `rgba(${colore},0)`);
    ctx.beginPath(); punti.forEach((p, i) => (i ? ctx.lineTo(X(p[0]), Y(p[1])) : ctx.moveTo(X(p[0]), Y(p[1]))));
    ctx.strokeStyle = `rgb(${colore})`; ctx.lineWidth = 2 * dpr; ctx.shadowColor = `rgb(${colore})`; ctx.shadowBlur = 10 * dpr; ctx.stroke();
    ctx.shadowBlur = 0; ctx.lineTo(X(t1), h); ctx.lineTo(X(t0), h); ctx.closePath(); ctx.fillStyle = grad; ctx.fill();
  };
  const ridisegna = async (dati) => {
    const s = dati || await get('/api/trading').catch(() => null);
    if (!s) { box.textContent = 'Non riesco a leggere il conto di trading.'; return; }
    pausa.textContent = s.attivo ? '⏸ Metti in pausa' : '▶ Riprendi';
    const ora = (ts) => new Date(ts * 1000).toLocaleString('it-IT', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
    const posizioni = s.posizioni.map((p) => `<tr><td><b>${esc(p.nome)}</b><small>${esc(p.simbolo)}</small></td><td>${String(+p.quantita.toFixed(6)).replace('.', ',')}</td><td>${prezzoBello(p.prezzo_medio)}</td><td>${prezzoBello(p.prezzo)}</td><td>${EURO.format(p.valore)}</td><td class="${p.guadagno >= 0 ? 'su' : 'giu'}">${PERC(p.guadagno)}</td><td><small>stop ${prezzoBello(p.stop)}</small></td></tr>`).join('');
    const operazioni = s.operazioni.map((o) => `<li><span class="op ${o.azione}">${o.azione === 'compra' ? 'COMPRA' : 'VENDE'}</span><div><b>${esc(o.nome)}</b> · ${String(+o.quantita.toFixed(6)).replace('.', ',')} a ${prezzoBello(o.prezzo)}${o.azione === 'vendi' ? ` · <span class="${o.guadagno >= 0 ? 'su' : 'giu'}">${o.guadagno >= 0 ? '+' : ''}${EURO.format(o.guadagno)}</span>` : ''}<small>${esc(ora(o.ts))} — ${esc(o.motivo)}</small></div></li>`).join('');
    const tendenze = { rialzo: '▲ rialzo', ribasso: '▼ ribasso', laterale: '▬ laterale' };
    const mercati = s.lista.map((m) => `<li><span><b>${esc(m.nome)}</b><small>${esc(m.simbolo)}${m.aperto === false ? ' · chiuso' : ''}</small></span><span>${m.prezzo ? prezzoBello(m.prezzo) : '…'}</span><span class="t-${m.tendenza || 'nd'}">${tendenze[m.tendenza] || '…'}${m.rsi != null ? ` · RSI ${m.rsi}` : ''}</span></li>`).join('');
    box.innerHTML = `
      <div class="t-cifre">
        <div><small>VALORE DEL CONTO</small><b>${EURO.format(s.valore)}</b></div>
        <div><small>RENDIMENTO</small><b class="${s.rendimento >= 0 ? 'su' : 'giu'}">${PERC(s.rendimento)}</b></div>
        <div><small>LIQUIDITÀ</small><b>${EURO.format(s.liquidita)}</b></div>
        <div><small>STATO</small><b class="${s.attivo ? 'su' : ''}">${s.attivo ? '● IN AUTONOMIA' : '❚❚ IN PAUSA'}</b></div>
      </div>
      <canvas class="t-grafico"></canvas>
      <div class="t-griglia">
        <section><h3>Posizioni aperte</h3>${posizioni ? `<table><tr><th>Titolo</th><th>Quantità</th><th>Prezzo medio</th><th>Adesso</th><th>Valore</th><th>Resa</th><th></th></tr>${posizioni}</table>` : '<p class="vuota">Nessuna: aspetto un segnale buono. Se vuoi, dimmi «compra 500 euro di Bitcoin».</p>'}</section>
        <section><h3>Mercati che seguo</h3><ul class="t-mercati">${mercati}</ul></section>
        <section class="t-largo"><h3>Ultime operazioni</h3>${operazioni ? `<ul class="t-operazioni">${operazioni}</ul>` : '<p class="vuota">Ancora nessuna operazione.</p>'}</section>
      </div>
      <p class="t-nota">Soldi <b>virtuali</b> e prezzi veri (Binance e Yahoo Finance, in euro). Strategia: segue la tendenza, rischia al massimo l'1% del conto per operazione, stop loss che sale con il prezzo, commissioni 0,1%. È una simulazione, non un consiglio di investimento.</p>`;
    disegnaGrafico(box.querySelector('.t-grafico'), s.storico, s.capitale);
  };
  const comando = async (azione) => ridisegna(await post('/api/trading', { azione }).catch(() => null));
  pausa.onclick = () => comando(pausa.textContent.includes('pausa') ? 'ferma' : 'avvia');
  aggiorna.onclick = () => { aggiorna.textContent = '⟳ …'; comando('aggiorna').finally(() => { aggiorna.textContent = '⟳ Aggiorna'; }); };
  azzera.onclick = () => { if (confirm('Ricominciare da 10.000 € virtuali? Posizioni e storico si cancellano.')) comando('azzera'); };
  ridisegna();
  const timer = setInterval(() => ridisegna(), 30000);
  pulisciPannello = () => clearInterval(timer);
}

// Un gioco chiesto per nome: la copertina, e se parte o perché no (morgana/avvia_gioco.py)
function cartaGioco(u) {
  const copertina = u.url ? `<img src="${esc(u.url)}" alt="" onerror="this.remove()">` : '';
  return `<div class="gioco-avvio ${esc(u.stato)}"><figure>${copertina}<b aria-hidden="true">${esc(u.nome)}</b>${u.stato === 'non_pc' ? `<i>${esc(u.scritta)}</i>` : ''}</figure>
    <div><strong>${esc(u.nome)}</strong>${u.stato === 'non_pc' ? '' : `<span>${esc(u.scritta)}</span>`}${(u.righe || []).map((r) => `<small>${esc(r)}</small>`).join('')}</div></div>`;
}

// 🧩 Le scene a blocchi (blocchi.js)
let leScene = null;
function apriScene() {
  leFunzioni.usata('scene');
  const box = document.createElement('div');
  apriPannello('🧩 Scene', box);
  leScene = montaBlocchi(box, { get, post, dillo: (t) => aggiungiMessaggio('notifica', t, { categoria: 'suggerimento' }) });
}

// Giochi: la libreria con le copertine, i quaderni e l'aiuto mentre giochi (libreria.js), l'allenatore di partite per ogni
// gioco (guarda, analizza, le ultime analisi) e League of Legends (la partita in corso con squadre, oggetti, timer di drago e Barone,
// e le ultime partite)
const schedeGiochi = (attiva) => {  // «I miei giochi» e «Gratis e sconti» (se quella funzione è sveglia)
  if (!leOfferte.ciSono() || leFunzioni.dorme('offerte')) return document.createDocumentFragment();
  const nav = document.createElement('nav'); nav.className = 'mg-schede';
  for (const [quale, testo, apri] of [['giochi', '🎮 I miei giochi', () => apriGiochi()], ['offerte', '🎁 Gratis e sconti', () => apriOfferte()]]) {
    const b = document.createElement('button'); b.type = 'button'; b.textContent = testo; b.onclick = apri;
    if (quale === attiva) b.setAttribute('aria-current', 'page');
    nav.append(b);
  }
  return nav;
};
function apriOfferte() { leFunzioni.usata('offerte'); leOfferte.apri(); }
function apriSocial(u = {}) { leFunzioni.usata('social'); iSocial.apri(u); }
async function apriGiochi(scelto = '') {
  leFunzioni.usata('giochi');
  const contenitore = document.createElement('div'); contenitore.className = 'trading lol giochi';
  const zonaLibreria = document.createElement('div'), box = document.createElement('div');
  contenitore.append(schedeGiochi('giochi'), zonaLibreria, box);
  box.innerHTML = '<p class="vuota">Guardo i giochi…</p>';
  const avvisi = document.createElement('button');
  apriPannello('🎮 Giochi', contenitore, [avvisi]);
  const tempo = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
  const azione = async (dati) => {
    const r = await post('/api/giochi', dati).catch(() => null);
    if (r?.messaggio) aggiungiMessaggio('notifica', r.messaggio, { categoria: 'suggerimento' });
    ridisegna(true);
  };
  const libreria = montaLibreria(zonaLibreria, { get, post, azione, scelto });
  box.addEventListener('click', async (e) => {
    const b = e.target.closest('button[data-azione], [data-analisi]');
    if (!b) return;
    if (b.dataset.analisi) {
      const r = await get('/api/giochi/analisi/' + encodeURIComponent(b.dataset.analisi)).catch(() => null);
      if (r && !r.errore) apriPartita(r);
      return;
    }
    b.disabled = true;
    azione({ azione: b.dataset.azione, gioco: b.dataset.gioco || '' });
  });
  const riga = (g) => `<tr class="${g.io ? 'io' : ''}${g.morto ? ' morto' : ''}"><td><b>${esc(g.campione)}</b><small>${esc(g.nome || '')}${g.ruolo ? ' · ' + esc(g.ruolo) : ''}</small></td>
    <td>${g.livello}</td><td>${esc(g.kda)}</td><td>${g.cs}</td><td><small>${esc(g.oggetti.filter(Boolean).join(' · ') || '—')}</small></td><td>${g.morto ? `<small>☠ ${g.rinascita}s</small>` : ''}</td></tr>`;
  const tabella = (titolo, lista) => `<section class="t-largo"><h3>${titolo}</h3><table><tr><th>Campione</th><th>Liv</th><th>KDA</th><th>CS</th><th>Oggetti</th><th></th></tr>${lista.map(riga).join('')}</table></section>`;
  const quando = (t) => new Date(t * 1000).toLocaleString('it-IT', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
  let ultimoHtml = '';
  const ridisegna = async () => {
    const g = await get('/api/giochi').catch(() => null);
    if (!g) { box.textContent = 'Non riesco a leggere i dati dei giochi.'; return; }
    const s = g.lol, a = g.allenatore;
    avvisi.textContent = s.avvisi ? '🔔 Avvisi LoL a voce: sì' : '🔕 Avvisi LoL a voce: no';
    avvisi.onclick = async () => { await post('/api/lol', { avvisi: !s.avvisi }).catch(() => {}); ridisegna(); };
    // l'allenatore: cosa sta facendo, e i pulsanti per guardare o analizzare la partita
    const allenatore = a.attiva
      ? `<p>${a.aspetta ? '👀 Aspetto che apri il gioco: appena è davanti comincio a guardare.'
        : `👀 Sto guardando <b>${esc(a.gioco)}</b> da ${a.minuti} minuti (${a.foto} foto, solo del gioco).`}</p>
        <div class="g-pulsanti"><button data-azione="analizza">🎯 Analizza la partita</button>
        <button data-azione="annulla" class="no">✕ Smetti senza analisi</button></div>`
      : `<p class="vuota">Prima di giocare premi qui (o dimmi «guarda la partita»): ogni 15 secondi faccio una foto del gioco, solo
        quando è davanti, e alla fine ti mostro i momenti migliori, gli errori e come poteva andare meglio.</p>
        <div class="g-pulsanti"><button data-azione="guarda">👀 Guarda la prossima partita</button></div>`;
    const analisi = g.analisi.length ? `<ul class="g-analisi">${g.analisi.map((x) => `<li data-analisi="${esc(x.ident)}" title="Apri l'analisi">
        <b>${esc(x.gioco || '')}</b> · ${esc(x.titolo || '')}<small>${esc(x.quando ? quando(x.quando) : '')} · ${esc(x.durata || '')} di gioco ·
        ✅ ${x.migliori} ❌ ${x.peggiori}</small><span>${esc((x.detto || '').slice(0, 160))}</span></li>`).join('')}</ul>`
      : '<p class="vuota">Nessuna partita analizzata: le trovi qui dopo la prima.</p>';
    const conCopertine = libreria.aggiorna(g);
    const giochi = conCopertine ? '' : g.giochi.length ? `<ul class="g-giochi">${g.giochi.map((n) => `<li><b>${esc(n)}</b>
        <button data-azione="gioca" data-gioco="${esc(n)}" title="Avvia il gioco">▶ Gioca</button>
        <button data-azione="gioca_allenatore" data-gioco="${esc(n)}" title="Avvia il gioco e guarda la partita">🎯 Con l'allenatore</button></li>`).join('')}</ul>`
      : '<p class="vuota">Non trovo giochi di Steam, Epic o League of Legends installati.</p>';
    // League of Legends: i dati ufficiali della partita in corso e le ultime partite
    const esiti = { Win: ['compra', 'VITTORIA'], Lose: ['vendi', 'SCONFITTA'] };
    const ultimeLol = s.ultime.length ? `<ul class="t-operazioni">${s.ultime.map((p) => `<li><span class="op ${(esiti[p.risultato] || ['', ''])[0]}">${(esiti[p.risultato] || ['', 'FINITA'])[1]}</span>
      <div><b>${esc(p.campione)}</b> · ${p.kills}/${p.deaths}/${p.assists} · ${p.cs} CS · ${Math.round(p.durata / 60)} min<small>${esc(quando(p.ts))}</small></div></li>`).join('')}</ul>` : '';
    const timer = (t) => (t == null ? '—' : t <= s.tempo ? 'ORA' : tempo(t));
    const lolDalVivo = s.in_partita ? `<section class="t-largo"><h3>League of Legends · partita in corso</h3><div class="t-cifre">
        <div><small>TEMPO</small><b>${tempo(s.tempo)}</b></div><div><small>ORO</small><b>${s.oro}</b></div>
        <div><small>DRAGHI</small><b>${s.draghi_noi} – ${s.draghi_loro}</b></div>
        <div><small>PROSSIMO DRAGO</small><b>${timer(s.prossimo_drago)}</b></div>
        ${s.prossimo_barone != null ? `<div><small>PROSSIMO BARONE</small><b>${timer(s.prossimo_barone)}</b></div>` : ''}</div></section>
        ${tabella('Alleati', s.alleati)}${tabella('Nemici', s.nemici)}` : '';
    const html = `<div class="t-griglia">${lolDalVivo}
      <section class="t-largo"><h3>🎯 Allenatore di partite</h3>${allenatore}</section>
      <section class="t-largo"><h3>Ultime analisi</h3>${analisi}</section>
      ${conCopertine ? '' : `<section class="t-largo"><h3>I tuoi giochi</h3>${giochi}</section>`}
      ${ultimeLol ? `<section class="t-largo"><h3>League of Legends · ultime partite</h3>${ultimeLol}</section>` : ''}</div>`;
    if (html !== ultimoHtml) { ultimoHtml = html; box.innerHTML = html; }  // senza sfarfallii ogni 3 secondi
  };
  ridisegna();
  const timer = setInterval(ridisegna, 3000);
  pulisciPannello = () => clearInterval(timer);
}

// Spese: il mese (‹ ›), totale e budget, categorie, grafico dei giorni, le voci con ✕ e i campi per aggiungere
let meseSpese = '';
function disegnaGiorni(canvas, valori) {
  const ctx = canvas.getContext('2d'), dpr = devicePixelRatio || 1;
  const w = canvas.width = canvas.clientWidth * dpr, h = canvas.height = canvas.clientHeight * dpr;
  const max = Math.max(...valori, 1), passo = w / valori.length;
  valori.forEach((v, i) => {
    const alto = Math.max(v / max * (h - 18 * dpr), 2 * dpr);
    ctx.fillStyle = v ? 'rgba(103,232,249,.75)' : 'rgba(196,181,253,.15)';
    ctx.fillRect(i * passo + passo * 0.18, h - 13 * dpr - alto, passo * 0.64, alto);
    if (i === 0 || (i + 1) % 5 === 0) {
      ctx.fillStyle = 'rgba(196,181,253,.6)'; ctx.font = `${9 * dpr}px Inter`;
      ctx.fillText(String(i + 1), i * passo + passo * 0.2, h - 2 * dpr);
    }
  });
}
window.__appProva = { gestisciUI: (u) => gestisciUI(u, null) };  // per le prove

// «Chiudi il mese»: il resoconto come una presentazione. Le schede si accendono una alla volta mentre Morgana ne parla
// (seguono i sottotitoli; se la voce non c'è vanno avanti da sole), i numeri salgono, i giorni del calendario si
// illuminano uno dopo l'altro. Un tocco su una scheda la riaccende.
function apriResoconto(u) {
  const schede = (u.schede || []).filter((s) => s && s.tipo);
  if (!schede.length) return;
  const euro = (v) => new Intl.NumberFormat('it-IT', { style: 'currency', currency: 'EUR',
    maximumFractionDigits: Math.abs(v) >= 100 ? 0 : 2 }).format(v || 0);
  const box = document.createElement('div'); box.className = 'resoconto';
  box.innerHTML = `<div class="rs-testa"><div class="rs-sfera" aria-hidden="true"><i></i><i></i><i></i></div>
    <div class="rs-pallini">${schede.map(() => '<span></span>').join('')}</div></div><div class="rs-palco"></div>`;
  const palco = box.querySelector('.rs-palco'), pallini = [...box.querySelectorAll('.rs-pallini span')];
  const giorniSett = ['L', 'M', 'M', 'G', 'V', 'S', 'D'];
  const corpo = (s) => {
    switch (s.tipo) {
      case 'apertura': return `<div class="rs-grande">${esc(s.titolo)}</div><div class="rs-sotto">${esc(s.sotto || '')}</div>`;
      case 'soldi': {
        const diff = s.precedente ? (s.totale - s.precedente) / s.precedente * 100 : null;
        const quota = s.budget ? Math.min(100, s.totale / s.budget * 100) : null;
        return `<div class="rs-numero" data-valore="${Number(s.totale) || 0}" data-euro="1">${euro(0)}</div>
          <div class="rs-sotto">${s.voci || 0} voci${diff === null ? '' : ` · <b class="${diff > 0 ? 'su' : 'giu'}">${diff > 0 ? '▲' : '▼'} ${Math.abs(diff).toFixed(0)}%</b> sul mese prima`}</div>
          ${quota === null ? '' : `<div class="rs-budget${s.totale > s.budget ? ' oltre' : ''}"><i style="--q:${quota.toFixed(1)}%"></i></div>
          <div class="rs-sotto piccolo">budget ${euro(s.budget)}</div>`}`;
      }
      case 'categorie': {
        const max = Math.max(...s.categorie.map((c) => c.totale || 0), 1);
        return `<div class="rs-barre">${s.categorie.map((c, i) => `<div class="rs-barra" style="--d:${i * 90}ms">
          <span>${esc(c.nome)}</span><i style="--q:${((c.totale || 0) / max * 100).toFixed(1)}%"></i><b>${euro(c.totale)}</b></div>`).join('')}</div>`;
      }
      case 'calendario': {
        const valori = s.valori || [], max = Math.max(...valori, 0.0001);
        const celle = Array.from({ length: s.primo || 0 }, () => '<span class="vuota"></span>').concat(valori.map((v, i) => {
          const q = v > 0 ? 0.18 + 0.82 * Math.min(1, v / max) : 0;
          const testo = s.unita === '€' ? euro(v) : `${v.toFixed(1).replace('.', ',')} h`;
          return `<span class="${i + 1 > (s.oggi || 99) ? 'futuro' : ''}" style="--q:${q.toFixed(2)};--d:${i * 28}ms" title="${i + 1}: ${esc(testo)}">${i + 1}</span>`;
        }));
        return `<div class="rs-calendario">${giorniSett.map((g) => `<em>${g}</em>`).join('')}${celle.join('')}</div>
          ${s.totale ? `<div class="rs-sotto">${String(s.totale).replace('.', ',')} ${esc(s.unita === 'h' ? 'ore in tutto' : s.unita)}</div>` : ''}`;
      }
      case 'numero': return `<div class="rs-numero" data-valore="${Number(s.valore) || 0}">0</div>
        <div class="rs-sotto">${esc(s.unita || '')} · ${esc(s.sotto || '')}</div>`;
      case 'elenco': return `<div class="rs-numero piccolo" data-valore="${Number(s.numero) || 0}">0</div>
        <ul class="rs-elenco">${(s.voci || []).map((v, i) => `<li style="--d:${i * 70}ms">${esc(v)}</li>`).join('')}</ul>`;
      default: return `<div class="rs-frase-grande">${esc(s.frase || '')}</div>`;
    }
  };
  palco.innerHTML = schede.map((s, i) => `<section class="rs-scheda rs-t-${esc(s.tipo)}" data-i="${i}">
    <h4>${esc(s.titolo || '')}</h4>${corpo(s)}<p class="rs-frase">${s.tipo === 'chiusura' ? '' : esc(s.frase || '')}</p></section>`).join('');
  const carte = [...palco.querySelectorAll('.rs-scheda')];
  apriPannello('📊 ' + (u.titolo || 'Il mese'), box);
  const sali = (el) => {  // i numeri salgono da zero, frenando
    const fine = Number(el.dataset.valore) || 0, eu = el.dataset.euro, t0 = performance.now();
    const scrivi = (v) => { el.textContent = eu ? euro(v) : (Number.isInteger(fine) ? Math.round(v) : v.toFixed(1).replace('.', ',')); };
    const passo = (t) => {
      const k = Math.min(1, (t - t0) / 1100);
      scrivi(fine * (1 - (1 - k) ** 3));
      if (k < 1 && box.isConnected) requestAnimationFrame(passo);
    };
    requestAnimationFrame(passo);
    setTimeout(() => scrivi(fine), 1250);  // con la finestra nascosta le animazioni non girano: il numero giusto arriva lo stesso
  };
  let attuale = -1, giro = null;
  const accendi = (i) => {
    if (i < 0 || i >= carte.length) return;
    attuale = i;
    carte.forEach((c, j) => { c.classList.toggle('vista', j <= i || c.classList.contains('vista')); c.classList.toggle('ora', j === i); });
    pallini.forEach((p, j) => p.classList.toggle('acceso', j <= i));
    const c = carte[i];
    if (!c.dataset.fatto) { c.dataset.fatto = '1'; c.querySelectorAll('[data-valore]').forEach(sali); }
    c.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  };
  // da sole, al ritmo della voce: se arrivano i sottotitoli comandano loro
  const avanti = () => {
    clearTimeout(giro);
    if (attuale >= carte.length - 1) return;
    const durata = Math.max(2600, (schede[attuale]?.frase || '').length * RITMO_VOCE + 400);
    giro = setTimeout(() => { accendi(attuale + 1); avanti(); }, attuale < 0 ? 300 : durata);
  };
  const parole = (t) => String(t || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').match(/[a-z0-9]+/g) || [];
  const attacchi = schede.map((s) => parole(s.frase).slice(0, 5).join(' '));
  const suFrase = (e) => {
    const p = parole(e.detail).join(' ');
    const trovate = attacchi.map((a, i) => (a && p.includes(a) ? i : -1)).filter((i) => i >= 0 && i >= attuale);
    if (!trovate.length) return;
    clearTimeout(giro);
    accendi(trovate[0]);
    // se nella stessa riga di sottotitoli ci sono più schede, le altre arrivano quando lei ci arriva
    let attesa = 0;
    trovate.slice(1).forEach((i, k) => {
      attesa += (schede[trovate[k]].frase || '').length * RITMO_VOCE;
      setTimeout(() => { if (attuale < i) accendi(i); }, attesa);
    });
    giro = setTimeout(avanti, attesa + 1500);
  };
  document.addEventListener('morgana:frase', suFrase);
  carte.forEach((c, i) => { c.onclick = () => { clearTimeout(giro); accendi(i); }; });
  accendi(0); avanti();
  pulisciPannello = () => { clearTimeout(giro); document.removeEventListener('morgana:frase', suFrase); };
}

async function apriSpese() {
  leFunzioni.usata('spese');
  const box = document.createElement('div'); box.className = 'trading spese';
  const prima = document.createElement('button'), dopo = document.createElement('button');
  prima.textContent = '‹ Mese prima'; dopo.textContent = 'Mese dopo ›';
  apriPannello('💶 Spese', box, [prima, dopo]);
  const ridisegna = async () => {
    const s = await get(`/api/spese?mese=${encodeURIComponent(meseSpese)}`).catch(() => null);
    if (!s) { box.textContent = 'Non riesco a leggere le spese.'; return; }
    meseSpese = s.mese;
    const nomeMese = new Date(`${s.mese}-01T12:00`).toLocaleDateString('it-IT', { month: 'long', year: 'numeric' });
    const max = Math.max(...s.categorie.map((c) => c.totale), 1);
    const quota = s.budget ? Math.min(100, (s.totale / s.budget) * 100) : 0;
    const voce = (v) => `<li><span class="op compra">${esc(v.categoria)}</span><div><b>${EURO.format(v.importo)}</b> · ${esc(v.descrizione)}
      <small>${esc(new Date(v.ts * 1000).toLocaleString('it-IT', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }))}</small></div>
      <button type="button" class="icona" data-togli="${v.id}" title="Togli">✕</button></li>`;
    box.innerHTML = `
      <div class="t-cifre">
        <div><small>${esc(nomeMese.toUpperCase())}</small><b>${EURO.format(s.totale)}</b></div>
        <div><small>BUDGET</small><b>${s.budget ? EURO.format(s.budget) : '—'}</b>${s.budget ? `<i class="s-barra ${quota >= 100 ? 'oltre' : quota >= 80 ? 'quasi' : ''}"><i style="width:${quota}%"></i></i>` : ''}</div>
        <div><small>MESE PRIMA</small><b>${EURO.format(s.precedente)}</b></div>
      </div>
      <canvas class="t-grafico s-giorni"></canvas>
      <div class="t-griglia">
        <section><h3>Per categoria</h3>${s.categorie.length ? s.categorie.map((c) => `<div class="s-cat"><span>${esc(c.nome)}</span><i><i style="width:${(c.totale / max) * 100}%"></i></i><b>${EURO.format(c.totale)}</b></div>`).join('')
          : '<p class="vuota">Nessuna spesa in questo mese. Dimmi «ho speso 12 euro di pizza».</p>'}</section>
        <section><h3>Aggiungi</h3>
          <form class="s-nuova"><input name="importo" inputmode="decimal" placeholder="€" required><input name="descrizione" placeholder="per cosa (es. pizza)"><button>＋</button></form>
          <form class="s-budget"><input name="importo" inputmode="decimal" placeholder="budget del mese €" value="${s.budget || ''}"><button>Budget</button></form></section>
        <section class="t-largo"><h3>Voci</h3>${s.voci.length ? `<ul class="t-operazioni">${s.voci.map(voce).join('')}</ul>` : '<p class="vuota">Nessuna voce.</p>'}</section>
      </div>`;
    disegnaGiorni(box.querySelector('.s-giorni'), s.giorni);
  };
  const sposta = (n) => {
    const [a, m] = (meseSpese || new Date().toISOString().slice(0, 7)).split('-').map(Number);
    const d = new Date(a, m - 1 + n, 1);
    meseSpese = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
    ridisegna();
  };
  prima.onclick = () => sposta(-1); dopo.onclick = () => sposta(1);
  box.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-togli]'); if (!b) return;
    await fetch(`/api/spese/${b.dataset.togli}`, { method: 'DELETE' }); ridisegna();
  });
  box.addEventListener('submit', async (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    if (e.target.classList.contains('s-budget')) await post('/api/spese/budget', { importo: f.get('importo') || 0 }).catch(() => {});
    else {
      const r = await post('/api/spese', { importo: f.get('importo'), descrizione: f.get('descrizione') }).catch(() => ({ messaggio: 'Non salvata.' }));
      aggiungiMessaggio('notifica', r.messaggio, { categoria: 'suggerimento' });
    }
    ridisegna();
  });
  ridisegna();
}

// Concentrazione: il conto alla rovescia (lavoro o pausa), i minuti fatti, +5, salta, fine
async function apriConcentrazione() {
  leFunzioni.usata('studio');
  const box = document.createElement('div'); box.className = 'trading focus';
  const piu = document.createElement('button'), salta = document.createElement('button'), fine = document.createElement('button');
  piu.textContent = '+5 min'; salta.textContent = '⏭ Salta'; fine.textContent = '■ Fine';
  apriPannello('🎯 Concentrazione', box, [piu, salta, fine]);
  let s = null, giri = 0;
  const disegna = () => {
    if (!s) return;
    [piu, salta, fine].forEach((b) => { b.hidden = !s.attiva; });
    if (!s.attiva) {
      if (box.dataset.vista === 'ferma') return;  // non si ridisegna mentre scrivi nel campo
      box.dataset.vista = 'ferma';
      box.innerHTML = `<p>Oggi: <b>${Math.round(s.oggi_minuti)} minuti</b> di concentrazione.</p>
        <form class="f-avvia"><input name="compito" placeholder="cosa studi? (facoltativo)">
          <select name="minuti"><option value="25">25 minuti</option><option value="50" selected>50 minuti</option><option value="90">1 ora e mezza</option><option value="120">2 ore</option><option value="">a blocchi, finché non dico basta</option></select>
          <button>▶ Inizia</button></form>
        <p class="vuota">Oppure dimmi «devo studiare matematica per un'ora».</p>`;
      return;
    }
    box.dataset.vista = 'attiva';
    const restante = Math.max(0, s.fine_fase - Date.now() / 1000);
    const pct = 100 - (restante / Math.max(1, s.fine_fase - s.inizio_fase)) * 100;
    const mm = Math.floor(restante / 60), ss = Math.floor(restante % 60);
    box.innerHTML = `<div class="f-anello ${s.fase}" style="--p:${pct.toFixed(1)}"><div><small>${s.fase === 'lavoro' ? 'CONCENTRAZIONE' : 'PAUSA'}</small>
        <b>${mm}:${String(ss).padStart(2, '0')}</b><span>${esc(s.compito || '')}</span></div></div>
      <div class="t-cifre"><div><small>FATTI</small><b>${Math.round(s.lavorati)} min</b></div><div><small>BLOCCO</small><b>${s.blocco}</b></div>
        <div><small>OBIETTIVO</small><b>${s.totale ? Math.round(s.totale) + ' min' : '∞'}</b></div></div>`;
  };
  const comando = async (azione, extra = {}) => {
    s = await post('/api/concentrazione', { azione, ...extra }).catch(() => s);
    box.dataset.vista = ''; disegna();
  };
  piu.onclick = () => comando('aggiungi', { minuti: 5 }); salta.onclick = () => comando('salta'); fine.onclick = () => comando('ferma');
  box.addEventListener('submit', (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    comando('avvia', { minuti: f.get('minuti') ? Number(f.get('minuti')) : null, compito: f.get('compito') });
  });
  const aggiorna = async () => { s = await get('/api/concentrazione').catch(() => s); disegna(); };
  await aggiorna();
  const timer = setInterval(() => { if (++giri % 5 === 0) aggiorna(); else disegna(); }, 1000);
  pulisciPannello = () => clearInterval(timer);
}

// Diario: le pagine degli ultimi giorni (riepiloghi di Morgana e note dettate), con un campo per scrivere
async function apriDiario() {
  leFunzioni.usata('diario');
  const box = document.createElement('div'); box.className = 'trading diario';
  const riepilogo = document.createElement('button'); riepilogo.textContent = '✨ Riepilogo di oggi';
  apriPannello('📔 Diario', box, [riepilogo]);
  const pagina = (p) => `<div class="d-pagina ${p.tipo}"><small>${p.tipo === 'riepilogo' ? '✨ Morgana' : '✍️ Tu'}</small><p>${esc(p.testo)}</p>
    <button type="button" class="icona" data-togli="${p.id}" title="Togli">✕</button></div>`;
  const ridisegna = async () => {
    const d = await get('/api/diario?giorni=60').catch(() => null);
    if (!d) { box.textContent = 'Non riesco a leggere il diario.'; return; }
    box.innerHTML = `<form class="d-nuova"><textarea name="testo" rows="2" placeholder="Scrivi qui… oppure dimmi «scrivi nel diario che…»"></textarea><button>Salva</button></form>
      ${d.giorni.length ? d.giorni.map((g) => `<section class="d-giorno"><h3>${esc(g.titolo)}</h3>${g.pagine.map(pagina).join('')}</section>`).join('')
        : '<p class="vuota">Il diario è vuoto. Ogni sera ti racconto la giornata e la scrivo qui.</p>'}`;
  };
  riepilogo.onclick = async () => {
    riepilogo.textContent = '✨ …';
    const r = await post('/api/diario/riepilogo', {}).catch(() => ({ testo: 'Non ci sono riuscita.' }));
    riepilogo.textContent = '✨ Riepilogo di oggi';
    aggiungiMessaggio('morgana', r.testo); ridisegna();
  };
  box.addEventListener('submit', async (e) => {
    e.preventDefault();
    const testo = String(new FormData(e.target).get('testo') || '').trim(); if (!testo) return;
    await post('/api/diario', { testo }).catch(() => {}); ridisegna();
  });
  box.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-togli]'); if (!b || !confirm('Togliere questa pagina dal diario?')) return;
    await fetch(`/api/diario/${b.dataset.togli}`, { method: 'DELETE' }); ridisegna();
  });
  ridisegna();
}

// Lettura ad alta voce: il testo, con i comandi (gli stessi si dicono a voce: «Morgana, pausa», «continua»...)
function apriLettura(u) {
  const box = document.createElement('div'); box.className = 'v-testo lettura';
  box.innerHTML = formatta(u.testo || '');
  const bottone = (testo, azione, titolo) => {
    const b = document.createElement('button'); b.textContent = testo; b.title = titolo;
    b.onclick = async () => {
      const r = await post('/api/lettura', { azione }).catch(() => null);
      if (r?.testo) aggiungiMessaggio('morgana', r.testo);
    };
    return b;
  };
  apriPannello('🔊 ' + (u.titolo || 'Lettura'), box, [bottone('⏮', 'indietro', 'Paragrafo prima'), bottone('⏸', 'pausa', 'Pausa'),
    bottone('▶', 'continua', 'Continua'), bottone('⏭', 'salta', 'Paragrafo dopo'), bottone('■', 'basta', 'Basta leggere')]);
}

// Scheda: una spiegazione, un procedimento o una ricerca, con titoletti, elenchi, passi numerati e le fonti
function schedaInHtml(testo) {
  const righe = String(testo || '').split('\n');
  let html = '', lista = '';
  const chiudi = () => { if (lista) { html += `</${lista}>`; lista = ''; } };
  const riga = (t) => esc(t).replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>').replace(/`([^`]+)`/g, '<code>$1</code>');
  for (let i = 0; i < righe.length; i++) {
    const r = righe[i].trim();
    let m;
    if (!r) { chiudi(); continue; }
    if (/^\|.*\|$/.test(r)) {  // una tabellina: righe che iniziano e finiscono con |
      chiudi();
      const celle = [];
      for (; i < righe.length && /^\|.*\|$/.test(righe[i].trim()); i++) {
        if (!/^\|[\s:|-]+\|$/.test(righe[i].trim())) celle.push(righe[i].trim().slice(1, -1).split('|').map((c) => riga(c.trim())));
      }
      i--;
      html += '<table>' + celle.map((c, n) => `<tr>${c.map((x) => n ? `<td>${x}</td>` : `<th>${x}</th>`).join('')}</tr>`).join('') + '</table>';
    } else if ((m = r.match(/^#{1,4}\s+(.*)/))) { chiudi(); html += `<h3>${riga(m[1])}</h3>`; }
    else if ((m = r.match(/^(\d+)[.)]\s+(.*)/))) { if (lista !== 'ol') { chiudi(); html += '<ol>'; lista = 'ol'; } html += `<li>${riga(m[2])}</li>`; }
    else if ((m = r.match(/^[-*•]\s+(.*)/))) { if (lista !== 'ul') { chiudi(); html += '<ul>'; lista = 'ul'; } html += `<li>${riga(m[1])}</li>`; }
    else { chiudi(); html += `<p>${riga(r)}</p>`; }
  }
  chiudi();
  return html;
}

function apriScheda(u) {
  const box = document.createElement('div'); box.className = 'v-testo scheda';
  box.innerHTML = schedaInHtml(u.testo);
  if (u.fonti?.length) {
    box.insertAdjacentHTML('beforeend', '<h4>Fonti</h4><ol class="fonti">' + u.fonti.map((f) =>
      `<li><a href="${esc(urlSicuro(f.url))}" target="_blank" rel="noopener">${esc(f.titolo)}</a> <span>${esc(f.sito)}</span></li>`).join('') + '</ol>');
  }
  const chiedi = (testo, titolo, domanda) => {
    const b = document.createElement('button'); b.textContent = testo; b.title = titolo;
    b.onclick = () => invia(domanda);
    return b;
  };
  apriPannello('📘 ' + (u.titolo || 'Spiegazione'), box, [chiedi('🔊 Leggimela', 'Leggila ad alta voce', 'Leggimi la scheda'),
    chiedi('🧒 Più semplice', 'Rispiegala con parole semplici', 'Spiegamelo in modo più semplice'),
    chiedi('💡 Un esempio', 'Un altro esempio pratico', 'Fammi un altro esempio pratico')]);
}

// Allenatore di partite: i momenti migliori e gli errori, ognuno con la sua foto, e come poteva andare meglio
function apriPartita(u) {
  const box = document.createElement('div'); box.className = 'v-testo partita';
  const momento = (m, errore) => `<figure class="${errore ? 'errore' : 'bravo'}">
      <img src="${esc(m.url)}" alt="Il momento al minuto ${esc(m.tempo)}" loading="lazy">
      <figcaption><b>${esc(m.tempo)}</b> ${esc(m.testo)}${errore && m.meglio ? `<span class="meglio">💡 Come poteva andare meglio: ${esc(m.meglio)}</span>` : ''}</figcaption>
    </figure>`;
  box.innerHTML = `<p class="succo">${esc(u.detto || '')}</p>
    ${u.migliori?.length ? `<h3>✅ I momenti migliori</h3>${u.migliori.map((m) => momento(m, false)).join('')}` : ''}
    ${u.peggiori?.length ? `<h3>❌ Da migliorare</h3>${u.peggiori.map((m) => momento(m, true)).join('')}` : ''}
    ${u.consigli?.length ? `<h3>🎯 Per la prossima partita</h3><ul>${u.consigli.map((c) => `<li>${esc(c)}</li>`).join('')}</ul>` : ''}
    <p class="nota-partita">${esc(u.gioco || '')} · ${esc(u.durata || '')} di gioco</p>`;
  box.addEventListener('click', (e) => { if (e.target.matches('figure img')) apriImmagine(e.target.src, 'Momento della partita'); });
  const leggi = document.createElement('button'); leggi.textContent = '🔊 Leggimela'; leggi.onclick = () => invia('Leggimi la scheda');
  apriPannello('🎮 ' + (u.titolo || 'La tua partita'), box, [leggi]);
}

// Cucina: la ricetta con gli ingredienti (da spuntare) e i passi, quello in corso evidenziato; si va avanti anche a voce
async function apriCucina() {
  leFunzioni.usata('cucina');
  const box = document.createElement('div'); box.className = 'trading cucina';
  const presi = new Set();
  let ultima = '';
  const disegna = (s) => {
    const firma = JSON.stringify([s.attiva, s.titolo, s.i]);
    if (firma === ultima) return;
    ultima = firma;
    if (!s.attiva) {
      box.innerHTML = '<p class="vuota">Nessuna ricetta in corso. Dimmi «cosa cucino con uova e zucchine?» oppure «facciamo la carbonara per due».</p>';
      return;
    }
    $('#pannello-titolo').textContent = '🍳 ' + s.titolo;
    box.innerHTML = `<div class="t-griglia">
      <section><h3>Ingredienti · ${esc(String(s.porzioni))} porzioni</h3><ul class="c-ingredienti">${s.ingredienti.map((x, i) => `<li><label><input type="checkbox" data-i="${i}" ${presi.has(i) ? 'checked' : ''}> ${esc(x)}</label></li>`).join('')}</ul></section>
      <section><h3>Passi</h3><ol class="c-passi">${s.passi.map((p, i) => `<li class="${i === s.i ? 'ora' : i < s.i ? 'fatto' : ''}">${esc(p.testo)}${p.minuti >= 1 ? ` <small>⏱ ${p.minuti} min</small>` : ''}</li>`).join('')}</ol>
        ${s.i < 0 ? '<p class="vuota">Dimmi «primo passo» (o premi ▶) quando sei pronto.</p>' : ''}</section></div>`;
    box.querySelector('.c-passi li.ora')?.scrollIntoView({ block: 'nearest' });
  };
  const comando = async (azione) => {
    const s = await post('/api/cucina', { azione }).catch(() => null);
    if (s) { aggiungiMessaggio('morgana', s.testo); disegna(s); }
  };
  const bottone = (testo, azione, titolo) => { const b = document.createElement('button'); b.textContent = testo; b.title = titolo; b.onclick = () => comando(azione); return b; };
  apriPannello('🍳 Cucina', box, [bottone('◀', 'indietro', 'Passo prima'), bottone('↻', 'ripeti', 'Ripeti il passo'),
    bottone('▶', 'avanti', 'Prossimo passo'), bottone('■', 'basta', 'Chiudi la ricetta')]);
  box.addEventListener('change', (e) => { const i = Number(e.target.dataset.i); if (e.target.checked) presi.add(i); else presi.delete(i); });
  const aggiorna = async () => { const s = await get('/api/cucina').catch(() => null); if (s) disegna(s); };
  await aggiorna();
  const timer = setInterval(aggiorna, 2500);
  pulisciPannello = () => clearInterval(timer);
}

// programmi creati da Morgana: le pagine web si vedono funzionare qui (isolate dal resto), gli altri file come codice. Quello che
// salvano arriva con un messaggio e lo tiene Morgana: alla riapertura lo ritrovano (vedi programmatore.py)
async function apriProgetto(url, nome, programma = null, percorso = '') {
  const box = document.createElement('div'); box.className = 'progetto';
  const pagina = /\.html?$/i.test(nome), titolo = programma ? `${programma.icona} ${programma.nome}` : '👨‍💻 ' + nome;
  const dove = percorso || decodeURIComponent(String(url).replace(/^\/media\/progetti\//, ''));
  const tasto = (testo, aiuto, fn) => { const b = document.createElement('button'); b.type = 'button'; b.textContent = testo; b.title = aiuto; b.onclick = fn; return b; };
  const azioni = [link('↗️ Apri nel browser', pagina ? '/programma/' + dove.split('/').map(encodeURIComponent).join('/') : url)];
  if (programma) {
    if (programma.prove) {
      const v = document.createElement('span'), tutte = programma.passate === programma.prove;
      v.className = 'provato' + (tutte && !programma.note?.length ? '' : ' attento');
      v.textContent = `${tutte ? '✅' : '⚠️'} ${programma.passate}/${programma.prove} controlli`;
      v.title = programma.note?.length ? 'Da sistemare: ' + programma.note.join('; ') : 'L\'ho provato davvero: si apre, i tasti funzionano, va bene anche sul telefono';
      azioni.unshift(v);
    }
    if (programma.note?.length) azioni.push(tasto('🔧 Sistemalo', programma.note.join('; '), () => invia(`Sistema il programma «${programma.nome}»`)));
    if (programma.indietro) azioni.push(tasto('↶ Versione di prima', `Adesso è la versione ${programma.versione}`, () => invia(`Torna alla versione di prima del programma «${programma.nome}»`)));
    azioni.push(tasto('🗂️ Cartella', 'I file sul Desktop', () => post('/api/programmi/cartella', { id: programma.id }).catch(() => {})));
  } else azioni.push(link('⬇️ Scarica', url, true));
  if (pagina) {
    box.innerHTML = `<iframe src="${esc(urlSicuro(url))}" allow="fullscreen; autoplay" sandbox="allow-scripts allow-forms allow-modals allow-popups allow-downloads allow-pointer-lock" title="${esc(nome)}"></iframe>`;
    apriPannello(titolo, box, azioni);
    const quadro = box.querySelector('iframe').contentWindow;
    let ultimi = null, attesa = 0;
    const salva = () => { if (ultimi) post('/api/programmi/memoria', { percorso: dove, dati: ultimi }).catch(() => {}); ultimi = null; };
    const ascolta = (e) => {
      if (e.source !== quadro || !e.data?.morganaProgramma) return;
      ultimi = e.data.dati; clearTimeout(attesa); attesa = setTimeout(salva, 250);
    };
    addEventListener('message', ascolta);
    pulisciPannello = () => { clearTimeout(attesa); salva(); removeEventListener('message', ascolta); };
    return;
  }
  apriPannello(titolo, box, azioni);
  try {
    const r = await fetch(url, { cache: 'no-store' });
    const pre = document.createElement('pre'); pre.className = 'codice';
    pre.textContent = (await r.text()).slice(0, 200000);
    box.replaceChildren(pre);
  } catch { box.textContent = 'Non riesco ad aprire il file.'; }
}

// «che programmi hai fatto?»: una scheda per ognuno
function apriProgrammi(elenco) {
  const box = document.createElement('div'); box.className = 'programmi';
  for (const u of elenco) {
    const p = u.programma, b = document.createElement('button'), testo = document.createElement('span'), nome = document.createElement('b'), sotto = document.createElement('small'), i = document.createElement('i');
    b.type = 'button'; i.textContent = p.icona; nome.textContent = p.nome; sotto.textContent = u.descrizione || '';
    testo.append(nome, sotto); b.append(i, testo);
    b.onclick = () => apriProgetto(u.url, u.nome, p, u.percorso);
    box.appendChild(b);
  }
  apriPannello('👩‍💻 I programmi che ho fatto', box);
}

// ---------------------------------------------------------------- mani (telecamera)
// «Finestre con le mani» (nel Visore, piccolo, mentre usi le altre app) e «Modella con le mani» (il modello 3D tra
// le tue mani, sopra l'immagine della telecamera). La telecamera si spegne appena chiudi il riquadro.
let maniAttive = null;
window.fermaMani = () => { if (maniAttive) chiudiPannello(); };  // la chiama Morgana quando nasconde la finestra
const AIUTO_FINESTRE = `<b>☝️ Indice</b> muove il puntatore · <b>🤏 Pinza</b> veloce = clic; tenuta prende la finestra e la sposta
  (lanciala di lato: va sull'altro schermo) · <b>🤏🤏 Pinza con due mani</b>: allargale o stringile e la finestra cresce o
  rimpicciolisce · <b>✌️ Due dita</b> su o giù scorrono; ferme la ingrandiscono · <b>🖐️ Mano aperta</b> passata di lato:
  metà schermo; ferma riapre l'ultima · <b>🙌 Due mani aperte</b>: il desktop (e di nuovo: tornano su) ·
  <b>✊ Pugno</b> la riduce · <b>👍 Pollice su</b>: sempre davanti · <b>🤟</b>: piccola nell'angolino ·
  <b>👎 Pollice giù</b> (tenuto) la chiude · indica qualcosa e chiedi <b>«cos'è questo?»</b>`;

// Con le mani occupate si comanda a voce, senza dire «Morgana»: finché il riquadro è aperto la pagina dice al programma «ci
// sono» (dove: a = argilla, o = ologramma, s = scrivania), e le frasi capite tornano qui (mani_voce). Se la pagina sparisce, dopo un po'
// l'ascolto torna quello di sempre
function vocePerMani(dove, suStato) {
  let vivo = true;
  const batti = async (azione) => {
    const r = await post('/api/mani', { azione, dove, pezzi: dove === 'o' ? pezziOlogramma : [] }).catch(() => null);
    if (!vivo) return;
    if (r && r.voce === undefined) suStato(false, 'La voce arriva dopo il prossimo riavvio di Morgana');
    else if (r?.perche) suStato(false, r.perche);
    else if (!r?.voce && continuo) suStato(true);  // ascolta la pagina, non il programma
    else suStato(!!r?.voce, 'Non sento il microfono');
  };
  batti('attiva');
  ribattiVoce = () => batti('viva');  // il telefono che fa da fotocamera ha acceso o spento il suo microfono
  const timer = setInterval(() => batti('viva'), 20000);
  return () => { vivo = false; clearInterval(timer); ribattiVoce = null; post('/api/mani', { azione: 'spegni' }).catch(() => {}); };
}
let ribattiVoce = null, pezziOlogramma = [];  // come si chiamano i pezzi dell'ologramma aperto: «togli il coperchio»
let fraseMani = null;  // chi esegue le frasi adesso: l'argilla o l'ologramma aperto
function voceMani(d) {
  if (!fraseMani) return;
  fraseMani(d);
  if (d.id) suonoComando();
}
async function suonoComando() {  // una nota sola, piano: «fatto», senza interrompere il lavoro con una frase
  try {
    const ctx = ctxAudio; if (!ctx || ctx.state !== 'running') return;
    const t = ctx.currentTime + 0.01, osc = ctx.createOscillator(), vol = ctx.createGain();
    osc.type = 'sine'; osc.frequency.value = 990;
    vol.gain.setValueAtTime(0.0001, t); vol.gain.exponentialRampToValueAtTime(0.045, t + 0.015); vol.gain.exponentialRampToValueAtTime(0.0001, t + 0.12);
    osc.connect(vol).connect(ctx.destination); osc.start(t); osc.stop(t + 0.14);
  } catch { /* nessun suono: pazienza */ }
}

async function apriMani(u) {
  const modo = u.modo === '3d' ? '3d' : 'finestre';
  const box = document.createElement('div'); box.className = `mani ${modo}`;
  box.innerHTML = `<video class="mani-video" playsinline muted></video><div class="mani-3d"></div>
    <canvas class="mani-tela"></canvas><div class="mani-stato" hidden><span></span><i></i></div>
    <p class="mani-aiuto">${modo === '3d' ? '' : AIUTO_FINESTRE}</p>`;
  const tasto = (testo, fn) => { const b = document.createElement('button'); b.textContent = testo; b.onclick = fn; return b; };
  const azioni = [];
  let scena = null, salvaTasto = null, zittaVoce = null;
  if (modo === '3d') {
    salvaTasto = tasto('💾 Salva', async () => {
      salvaTasto.disabled = true;
      const r = await scena?.salva().catch(() => null);
      salvaTasto.disabled = false;
      mostraStato({ testo: r?.ok ? '💾 Salvato' : 'Non sono riuscita a salvarlo', fatto: !!r?.ok, breve: true });
      if (!r?.ok) { aggiungiMessaggio('notifica', r?.messaggio || 'Non sono riuscita a salvare il modello.'); return; }
      aggiungiMessaggio('notifica', `Modello salvato (${r.nome}): lo trovi con gli altri modelli 3D, pronto da stampare o da aprire in Blender.`, { categoria: 'suggerimento' });
      post('/api/blender', { url: r.url }).then((b) => b?.messaggio && aggiungiMessaggio('notifica', b.messaggio)).catch(() => {});
    });
    azioni.push(tasto('⛶ A tutto schermo', () => (document.fullscreenElement ? document.exitFullscreen() : box.requestFullscreen()).catch(() => {})),
      tasto('🔄 Argilla nuova', () => scena?.comando('nuova')), salvaTasto);
  } else {
    // dove stanno comode le mani davanti alla telecamera: due angoli con la pinza, ricordati per le prossime volte
    azioni.push(tasto('🎯 Calibra', () => maniAttive?.suMani?.calibra?.()));
  }
  apriPannello(modo === '3d' ? '🖐️ Modella con le mani' : '🖐️ Finestre con le mani', box, azioni);
  if (VISORE) pywebviewPronto.then(() => window.pywebview?.api?.adatta?.(($('#pannello header').offsetHeight || 48) + (modo === '3d' ? 540 : 300), modo === '3d' ? 640 : 420, 'pagina', 'mani', true));
  const stato = box.querySelector('.mani-stato');
  let sparisce = 0;
  const mostraStato = (s) => {
    clearTimeout(sparisce);
    stato.hidden = !s;
    if (!s) return;
    if (modo === '3d') sparisce = setTimeout(() => { stato.hidden = true; }, s.breve ? 1500 : 6000);
    stato.querySelector('span').textContent = s.testo || '';
    stato.querySelector('i').style.width = `${Math.round((s.progresso ?? (s.fatto ? 1 : 0)) * 100)}%`;
    stato.classList.toggle('fatto', !!s.fatto);
  };
  let modulo, remota = null, chiuso = false;
  // chiuso mentre si carica: niente resta acceso, né la voce né la telecamera
  const spegni = () => { chiuso = true; zittaVoce?.(); scena?.ferma(); scena = null; fraseMani = null; remota?.chiudi(); };
  pulisciPannello = spegni;
  try { modulo = await import('/static/mani.js'); } catch {
    box.querySelector('.mani-aiuto').textContent = 'Non riesco a caricare il riconoscimento delle mani (serve internet la prima volta).'; return;
  }
  // senza webcam (o se l'ha chiesto): la fotocamera del telefono, che arriva qui come in una videochiamata
  if (chiuso) return;
  modulo.impostaSpecchio(true);
  const senza = !(await modulo.telecamere()).length;
  if (chiuso) return;
  if (u.telefono || senza) {
    const aiuto = box.querySelector('.mani-aiuto'), testo = aiuto.innerHTML, attesa = new AbortController();
    aiuto.innerHTML = '📱 <b>Uso il telefono come webcam.</b> Sul telefono tocca l\'avviso «📷 Fotocamera per il PC» (o, nell\'app, menu → 📡 Webcam per il PC) e appoggialo davanti a te.';
    pulisciPannello = () => { attesa.abort(); spegni(); };
    try {
      const { dalTelefono } = await import('/static/fotocamera_telefono.js');
      remota = await dalTelefono({ stato: (t) => { if (t) aiuto.textContent = t; }, segnale: attesa.signal });
    } catch (e) {
      if (attesa.signal.aborted) return;
      box.classList.add('senza');
      aiuto.innerHTML = `📷 <b>Non vedo nessuna telecamera</b> e il telefono non ha risposto (${esc(e?.message || 'niente')}).
        Apri l'app di Morgana sul telefono, menu → 📡 Webcam per il PC, oppure chiedimi di nuovo
        «${modo === '3d' ? 'modella con le mani' : 'comanda le finestre con le mani'}».`;
      return;
    }
    if (attesa.signal.aborted) { remota.chiudi(); return; }
    aiuto.innerHTML = testo;
    const verso = (l) => { modulo.impostaSpecchio(l !== 'environment'); box.classList.toggle('dritto', l === 'environment'); };
    verso(remota.lato); remota.suLato(verso);
    remota.suFine(() => { if (box.isConnected) aiuto.innerHTML = '📱 <b>Il telefono ha smesso di prestare la fotocamera.</b> Chiudi e richiedimelo quando vuoi.'; });
  }
  // la tela dello scheletro per nome: nel 3D c'è anche la tela del modello (un'altra <canvas>)
  const video = box.querySelector('video'), tela = box.querySelector('.mani-tela');
  const manda = (azione, p) => post('/api/mani', { azione, x: p?.x ?? 0.5, y: p?.y ?? 0.5, valore: p?.valore ?? 0 }).catch(() => null);
  try {
    if (modo === '3d') {
      const [argilla, voce] = await Promise.all([import('/static/argilla.js'), import('/static/voce_mani.js')]);
      await voce.prepara().catch(() => {});
      const esegui = (c, da, frase = '') => { if (c) scena?.comando(c.id, c.quanto, da, frase); };
      scena = await argilla.modella3D({
        contenitore: box.querySelector('.mani-3d'), riquadro: box, video, url: u.url, avvisa: mostraStato,
        suComando(id, valore) {
          if (id === 'frase') esegui(voce.capisci(valore, 'a'), 'tocco');
          else if (id === 'salva') salvaTasto.click();
          else if (id === 'chiudi') chiudiPannello();
        },
      });
      if (chiuso) { scena.ferma(); return; }
      fraseMani = (d) => {
        if (d.id) { scena.leggenda.detta(d.frase || ''); esegui(d, 'voce', d.frase); } else if (d.forse) mostraStato({ testo: `🎙️ Forse volevi dire «${d.forse}»?`, breve: true });
      };
    }
    // modellando, la voce comanda senza dire «Morgana»: da subito, mentre il riconoscimento delle mani si carica
    if (modo === '3d') zittaVoce = vocePerMani('a', (si, perche) => scena?.leggenda.microfono(si, perche));
    const suMani = modo === '3d' ? scena.suMani : modulo.comandaFinestre(manda, mostraStato);
    const telecamera = await modulo.avvia({ video, tela, suMani, altro: remota?.flusso, sopra: scena?.sopra });
    if (chiuso) { telecamera.ferma(); return; }
    maniAttive = { telecamera, scena, remota, suMani, video };
    window.__maniProva = { scena, modulo, suMani, telecamera };  // per le prove
    // così «cos'è questo?» usa la telecamera già accesa
    if (modo !== '3d') post('/api/mani', { azione: 'attiva' }).catch(() => {});
    if (modo === 'finestre') setTimeout(() => box.querySelector('.mani-aiuto')?.classList.add('corto'), 20000);
  } catch (e) {
    if (chiuso) return;
    box.querySelector('.mani-aiuto').textContent = `Non riesco ad avviare la telecamera o il riconoscimento delle mani (${e?.message || e}).`;
    zittaVoce?.(); scena?.ferma(); scena = null; fraseMani = null; remota?.chiudi();
    return;
  }
  pulisciPannello = () => {
    maniAttive?.telecamera.ferma(); maniAttive?.scena?.ferma(); maniAttive?.remota?.chiudi(); maniAttive = null; fraseMani = null;
    if (zittaVoce) zittaVoce(); else post('/api/mani', { azione: 'spegni' }).catch(() => {});
  };
}

// «Cos'è questo?» con il dito: la foto di quello che indichi (o tieni in mano) va a Morgana come un'immagine mandata
// in chat. Usa la telecamera delle mani se è già accesa, se no la accende un attimo e la rispegne.
const SPIEGA_FOTO = '[Foto dalla webcam, scattata adesso perché l\'ho chiesto: a destra l\'ingrandimento di quello che ' +
  'indico con il dito (o tengo in mano), a sinistra la scena intera con un riquadro su quella zona. Dimmi in breve cos\'è ' +
  'e a cosa serve; se non si capisce, dimmi come mostrartelo meglio.]';
async function indicaEChiedi(domanda) {
  domanda = domanda || 'Cos\'è questo?';
  let foto = null;
  try {
    const modulo = await import('/static/mani.js');
    if (maniAttive?.telecamera && maniAttive.video?.videoWidth) foto = await modulo.fotoIndicata(maniAttive.video, maniAttive.telecamera.mani());
    else if (!maniAttive && (await modulo.telecamere()).length) foto = await modulo.fotografaMano();
  } catch (e) { console.warn('indica', e); }
  if (!foto) {
    aggiungiMessaggio('notifica', 'Non riesco a fare la foto: serve una webcam (o il riquadro «🖐️ Mani» con la fotocamera del telefono).');
    return;
  }
  try {
    const fd = new FormData(); fd.append('file', foto, `indicato_${Date.now()}.jpg`);
    allegato = await post('/api/carica', fd);
  } catch { aggiungiMessaggio('notifica', 'Non sono riuscita a caricare la foto.'); return; }
  // il suo «Fammi vedere…» finisce prima della domanda (invia la zittirebbe a metà parola)
  const fine = Date.now() + 5000;
  await new Promise((ok) => setTimeout(ok, 250));
  while ((inRiproduzione || coda.length) && Date.now() < fine) await new Promise((ok) => setTimeout(ok, 120));
  invia(`${domanda} ${SPIEGA_FOTO}`, `🔍 ${domanda}`);
}

// documenti del laboratorio (Word, PowerPoint, Excel, PDF): anteprima del PDF, e i pulsanti per aprirli con il loro
// programma, aprire la cartella o scaricarli
const ICONE_DOCUMENTO = { docx: '📝', pptx: '📊', xlsx: '📗', pdf: '📕', csv: '📗', txt: '📄', md: '📄', html: '🌐', json: '📄' };
function apriDocumento(u) {
  const est = (u.nome.split('.').pop() || '').toLowerCase();
  const box = document.createElement('div'); box.className = 'documento';
  const apri = (cartella) => post('/api/apri_documento', { percorso: u.percorso, cartella })
    .then((r) => { if (r?.errore) aggiungiMessaggio('notifica', r.errore); }).catch(() => {});
  if (est === 'pdf') {
    box.innerHTML = `<iframe src="${esc(urlSicuro(u.url))}" title="${esc(u.nome)}"></iframe>`;  // PDF: Chrome non li mostra in sandbox
  } else {
    box.innerHTML = `<div class="doc-carta"><span class="doc-icona">${ICONE_DOCUMENTO[est] || '📄'}</span>
      <b>${esc(u.nome)}</b><small>Salvato in Progetti Morgana › Documenti, sul Desktop</small></div>`;
  }
  const tasto = (testo, fn) => { const b = document.createElement('button'); b.textContent = testo; b.onclick = fn; return b; };
  apriPannello(`${ICONE_DOCUMENTO[est] || '📄'} ${u.nome}`, box,
    [tasto('📂 Apri', () => apri(false)), tasto('🗂️ Cartella', () => apri(true)), link('⬇️ Scarica', u.url, true)]);
}

// modelli 3D gratuiti già fatti (Printables, MakerWorld): prima di crearne uno nuovo Morgana guarda se esiste già.
// «Apri» porta alla pagina nel browser, dove si scarica; «Crealo tu» lo fa creare lo stesso
function apriModelliOnline(u) {
  const box = document.createElement('div'); box.className = 'modelli-online';
  const n = (x) => Number(x || 0).toLocaleString('it-IT');
  box.innerHTML = `<p class="mo-succo">Esistono già ${u.modelli.length} modelli gratuiti di <b>${esc(u.cosa)}</b>, fatti
      da altri e già stampati. Premi «Apri» per scaricarlo dalla sua pagina.</p>
    <div class="mo-griglia">${u.modelli.map((m) => `<figure class="mo-carta">
      ${m.immagine ? `<img src="${esc(m.immagine)}" alt="${esc(m.titolo)}" loading="lazy" referrerpolicy="no-referrer">` : '<div class="mo-vuota">🧊</div>'}
      <figcaption><b>${esc(m.titolo)}</b>
        <small><span class="mo-sito">${esc(m.sito)}</span> ♥ ${n(m.mi_piace)} · ⬇ ${n(m.scaricati)}${m.stampe ? ` · 🖨 ${n(m.stampe)}` : ''}</small>
        <small class="mo-autore">${esc(m.autore ? 'di ' + m.autore : '')}${m.licenza ? ' · ' + esc(m.licenza) : ''}</small>
        <a class="mo-apri" href="${esc(urlSicuro(m.url))}" target="_blank" rel="noopener">🌐 Apri</a>
      </figcaption></figure>`).join('')}</div>
    <p class="mo-nota">Su MakerWorld per scaricare serve l'accesso con un account Bambu (gratis); su Printables no.</p>`;
  const crea = document.createElement('button'); crea.textContent = '🛠️ Crealo tu';
  crea.title = 'Morgana lo crea lo stesso, partendo da un\'immagine vera trovata online';
  crea.onclick = () => invia(`No, crea tu un modello 3D nuovo di ${u.cosa}`);
  apriPannello('🧊 Modelli 3D gratuiti già fatti', box, [crea]);
}

// «Occhio»: cosa Morgana tiene d'occhio da sola (prezzi, meteo, novità sul web, il PC, il riassunto del mattino)
const ICONE_SORVEGLIANZA = { prezzo: '📈', meteo: '🌦️', web: '🌐', pc: '🖥️', ogni_giorno: '☀️' };
async function apriSorveglianze() {
  leFunzioni.usata('sorveglianze');
  const box = document.createElement('div'); box.className = 'sorveglianze';
  const disegna = async () => {
    const d = await get('/api/sorveglianze').catch(() => ({ sorveglianze: [] }));
    const lista = d.sorveglianze || [];
    const quando = (t) => (t ? new Date(t * 1000).toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit' }) : 'non ancora');
    box.innerHTML = `<p class="sv-succo">${lista.length ? `Sto tenendo d'occhio <b>${lista.length}</b> ${lista.length === 1 ? 'cosa' : 'cose'} per te.` : 'Non sto tenendo d\'occhio niente.'}
        Quando succede te lo dico a voce${d.telefono ? ' e, se non sei al PC, sul telefono' : ' (collega il telefono con 📲 per saperlo anche fuori casa)'}.</p>
      ${lista.length ? `<ul class="sv-lista">${lista.map((s) => `<li>
        <span class="sv-icona">${ICONE_SORVEGLIANZA[s.tipo] || '👁️'}</span>
        <div><b>${esc(s.cosa)}</b><small>${esc(s.descrizione)}${s.chiamata ? ' · 📞 chiamata' : ''}${s.valore !== undefined ? ` · ultimo valore ${esc(s.valore)}` : ''}
          · controllata ${quando(s.controllata)}${s.ultimo_esito ? ` · «${esc(s.ultimo_esito)}»` : ''}</small></div>
        <button class="sv-togli icona" data-id="${esc(s.id)}" title="Smetti di tenerla d'occhio">✕</button></li>`).join('')}</ul>`
        : `<p class="sv-esempi">Prova a dirmi: «avvisami se domani piove», «tienimi d'occhio il bitcoin e avvisami se scende sotto 50.000 euro», «dimmi appena escono i biglietti del concerto di…», «ogni mattina alle 8 fammi il riassunto della giornata».</p>`}`;
    box.querySelectorAll('.sv-togli').forEach((b) => {
      b.onclick = async () => { await post('/api/sorveglianze/togli', { id: b.dataset.id }).catch(() => {}); disegna(); };
    });
  };
  await disegna();
  const chiedi = (testo, domanda) => { const b = document.createElement('button'); b.textContent = testo; b.onclick = () => invia(domanda); return b; };
  apriPannello('👁️ Tengo d\'occhio per te', box, [chiedi('☔ Pioggia', 'Avvisami se domani piove'),
    chiedi('☀️ Riassunto alle 8', 'Ogni mattina alle 8 fammi il riassunto della giornata'),
    chiedi('🌡️ Scheda video', 'Avvisami se la scheda video supera 85 gradi')]);
}

// «Telefono»: l'app di Morgana sul cellulare. Si collega una volta scrivendo sul telefono il codice di 6 cifre che
// compare qui. Poi chat, vocali, foto, chiamate di Morgana e ologramma.
let qrPronto = null;
function caricaQr() {
  qrPronto = qrPronto || new Promise((ok, no) => {
    const s = document.createElement('script');
    s.src = '/static/lib/qrcode/qrcode.min.js';
    s.onload = () => ok(window.qrcode); s.onerror = no; document.head.appendChild(s);
  });
  return qrPronto;
}
let timerCodice = null;
// l'app Android: collegata? che telefono, che versione, cosa può fare
function statoApp(a) {
  if (!a) return '';
  if (!a.collegata) return '<p class="tp-avviso">📱 <b>App Android</b>: non collegata adesso. Si scarica dal link qui sopra («⬇️ Scarica l\'app»), si apre una volta e si collega con il codice.</p>';
  const i = a.info || {}, p = i.permessi || {};
  const versione = parseInt(String(i.versione || '').split('.').pop(), 10) || 0;
  const NOMI = { notifiche_lette: '📨 messaggi', contatti: '👥 contatti', chiamate: '📞 chiamate', sms: '✉️ SMS', sopra_le_app: '🪟 apre le app',
    posizione: '📍 posizione', calendario: '📅 calendario', casa: '🏠 sa dov\'è casa' };
  const accesi = Object.entries(NOMI).filter(([k]) => p[k]).map(([, v]) => v);
  const spenti = Object.entries(NOMI).filter(([k]) => p[k] === false).map(([, v]) => v);
  const tasti = [['trova', '🔔 Fai squillare'], ['batteria', '🔋 Batteria'], ['posizione', '📍 Dov\'è'], ['parcheggio', '🅿️ Parcheggio'], ['notifiche', '📨 Messaggi']]
    .map(([a, t]) => `<button type="button" class="tp-cell" data-cell="${a}">${t}</button>`).join('');
  return `<div class="tp-cell-tasti">${tasti}</div><p class="tp-ok">✅ <b>App Android collegata</b>: ${esc(i.testo || 'telefono')} · versione ${esc(i.versione || '?')}
    ${a.versione_pronta > versione ? ` · <b>c'è la 1.${a.versione_pronta}</b>: sul telefono è arrivato l'avviso per aggiornarla` : ''}
    <br><small>${accesi.length ? 'Può: ' + accesi.join(', ') : ''}${spenti.length ? ` · Da accendere nell'app (☰ → ⚙️ Impostazioni → 📱 Cosa può fare sul telefono): ${spenti.join(', ')}` : ''}</small></p>`;
}
async function apriTelefonoPush(nuovo = false) {
  clearInterval(timerCodice);
  const box = document.createElement('div'); box.className = 'telefono-push';
  const d = await get(`/api/telefono/codice${nuovo ? '?nuovo=true' : ''}`).catch(() => null);
  if (!d) { box.innerHTML = '<p>Il telefono si collega solo da qui, dal PC.</p>'; apriPannello('📲 Telefono', box); return; }
  const indirizzo = d.indirizzi.installa || d.indirizzi.ovunque || d.indirizzi.casa;
  const quando = (t) => new Date(t * 1000).toLocaleDateString('it-IT', { day: 'numeric', month: 'short' });
  box.innerHTML = `<p class="tp-succo">L'<b>app di Morgana sul telefono</b>: mi scrivi, mi mandi vocali e foto, ti chiamo io quando serve
      e vedi i modelli 3D come ologrammi sulla fotocamera. Si collega <b>una volta sola</b>.</p>
    <ol class="tp-passi">
      <li>Sul telefono apri questo <b>link per installare Morgana</b> (o inquadra il QR):<br><code class="tp-canale">${esc(indirizzo)}</code>
        <button class="tp-copia">Copia</button>
        <br><small>${d.indirizzi.pubblico ? '🌍 Si apre da qualsiasi telefono, anche senza Tailscale: puoi mandarlo su WhatsApp. Chi non ha il codice può crearsi una Morgana tutta sua.'
          : d.indirizzi.https ? 'Per ora si apre solo con l\'app Tailscale accesa sul telefono (il link pubblico si sta preparando).'
          : `Con il Wi-Fi di casa va anche: ${esc(d.indirizzi.casa)}`}</small></li>
      <li>Scegli «Ho un codice» e scrivi:<div class="tp-codice">${esc(d.codice.slice(0, 3))} ${esc(d.codice.slice(3))}</div>
        <small class="tp-scade">Vale ancora <span>${Math.ceil(d.scade_tra / 60)}</span> minuti, per tutti i tuoi dispositivi (fino a 5).</small></li>
      <li><b>Android</b>: in cima alla pagina tocca <b>«⬇️ Scarica l'app»</b> e installala (è un'app vera, sempre collegata).
        <b>iPhone</b>: Condividi → «Aggiungi alla schermata Home».</li>
    </ol>
    ${statoApp(d.app)}
    <div class="tp-qr" aria-label="QR per collegare il telefono"></div>
    <p class="nota" style="text-align:center;margin:4px 0 0">📷 Oppure inquadra il QR con la fotocamera del telefono: si apre Morgana e si collega da sola (vale 10 minuti, come il codice).</p>
    ${d.indirizzi.https ? '<p class="tp-ok">✅ Indirizzo HTTPS attivo: sul telefono funzionano anche microfono, fotocamera e le chiamate ad app chiusa.</p>'
      : `<p class="tp-avviso">⚠️ <b>Microfono, fotocamera e chiamate ad app chiusa</b> sul telefono richiedono l'indirizzo HTTPS di Tailscale (gratis).
         ${d.link_https ? `Attivalo una volta con un clic, entrando con il tuo account Tailscale: <a href="${esc(d.link_https)}" target="_blank" rel="noopener">attiva l'HTTPS</a>. Poi riapri questo pannello: l'indirizzo cambia da solo.`
           : 'Accendi Tailscale sul PC e riapri questo pannello.'}</p>`}
    ${d.dispositivi.length ? `<h4>Telefoni collegati</h4><ul class="sv-lista">${d.dispositivi.map((t) => `<li><span class="sv-icona">📱</span>
      <div><b>${esc(t.nome)}</b><small>collegato il ${quando(t.creato)} · ${t.notifiche ? '🔔 chiamate anche ad app chiusa' : 'chiamate con l\'app aperta'}</small></div>
      <button class="sv-togli icona" data-id="${esc(t.id)}" title="Scollega questo telefono">✕</button></li>`).join('')}</ul>` : ''}`;
  box.querySelectorAll('.sv-togli').forEach((b) => {
    b.onclick = async () => { await post('/api/telefono/scollega', { id: b.dataset.id }).catch(() => {}); apriTelefonoPush(); };
  });
  // i comandi al telefono dal PC (app Android collegata): la risposta del telefono va in chat
  box.querySelectorAll('[data-cell]').forEach((b) => {
    b.onclick = async () => {
      b.disabled = true;
      const r = await post('/api/cellulare', { azione: b.dataset.cell }).catch(() => ({ testo: 'Il telefono non risponde.' }));
      aggiungiMessaggio('notifica', '📱 ' + (r.testo || r.errore || 'Fatto.'));
      b.disabled = false;
    };
  });
  box.querySelector('.tp-copia').onclick = () => navigator.clipboard?.writeText(indirizzo).catch(() => {});
  // 👫 per gli amici: la cartella con l'app sul Desktop; condivisa con OneDrive, il link funziona anche a PC spento
  const amici = document.createElement('section'); amici.className = 'tp-amici';
  box.appendChild(amici);
  get('/api/link_amici').then((la) => {
    amici.innerHTML = `<h4>👫 Passarla agli amici (anche a PC spento)</h4>
      <p class="nota">L'app per gli amici è nella cartella <b>${esc(la.cartella)}</b>${la.pronta ? '' : ' (arriva lì la prossima volta che si crea l\'app)'}.
        Una volta sola: tasto destro sulla cartella → <b>Condividi</b> (OneDrive) → «Chiunque abbia il link» → <b>Copia link</b>, e incollalo qui.
        Da quel momento «📤 Passa Morgana a un amico» sul telefono manda questo link, che funziona anche con il PC spento, e le versioni nuove ci finiscono da sole.</p>
      <div class="imp-tu"><input type="url" id="tp-link-amici" placeholder="https://1drv.ms/…" value="${esc(la.link)}" style="flex:1;min-width:260px">
        <button type="button" id="tp-link-salva">Salva</button></div><p class="nota" id="tp-link-msg"></p>`;
    amici.querySelector('#tp-link-salva').onclick = async () => {
      const link = amici.querySelector('#tp-link-amici').value.trim();
      const r = await fetch('/api/link_amici', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ link }) })
        .then((x) => x.json()).catch(() => ({ errore: 'Morgana non risponde: riprova.' }));
      amici.querySelector('#tp-link-msg').textContent = r.errore || (link ? '✅ Salvato: il telefono lo usa per gli amici.' : 'Tolto: si usa la pagina del PC.');
    };
  }).catch(() => {});
  caricaQr().then((qrcode) => {
    // il QR porta anche il codice: inquadrato con la fotocamera apre l'app Morgana (o la pagina) e si collega da solo
    const conCodice = /\/installa$/.test(indirizzo) ? indirizzo.replace(/\/installa$/, `/collega?codice=${d.codice}`) : indirizzo;
    const qr = qrcode(0, 'M'); qr.addData(conCodice); qr.make();
    box.querySelector('.tp-qr').innerHTML = qr.createSvgTag({ cellSize: 5, margin: 3, scalable: true });
  }).catch(() => { box.querySelector('.tp-qr').textContent = indirizzo; });
  let resta = d.scade_tra;
  timerCodice = setInterval(() => {  // il codice scade: se ne prepara uno nuovo da solo
    resta -= 5;
    const s = box.querySelector('.tp-scade span');
    if (!s || !box.isConnected) { clearInterval(timerCodice); return; }
    if (resta <= 0) apriTelefonoPush(true); else s.textContent = Math.ceil(resta / 60);
  }, 5000);
  const tasto = (testo, fn) => { const b = document.createElement('button'); b.textContent = testo; b.onclick = fn; return b; };
  apriPannello('📲 Telefono', box, [tasto('🔄 Nuovo codice', () => apriTelefonoPush(true)),
    ...(d.dispositivi.length ? [tasto('📞 Prova una chiamata', async () => {
      const r = await post('/api/telefono/prova_chiamata', {}).catch(() => ({ ok: false, errore: 'Morgana non risponde.' }));
      aggiungiMessaggio('notifica', r.ok ? 'Sto facendo squillare l\'app sul telefono.' : r.errore);
    })] : [])]);
}

// Ologramma: un progetto 3D come ologramma di particelle sopra la telecamera, comandato con le mani o con il mouse
// (la pagina è ologramma.html: la stessa che si apre dall'app del telefono)
const OPZIONI_OLOGRAMMA = {  // aperta con un comando: il laboratorio, i pezzi, il braccio robotico, la mano robotica
  laboratorio: { stile: 'laboratorio', vista: 'pezzi' }, pezzi: { vista: 'pezzi' }, braccio: { modello: 'braccio', stile: 'laboratorio' },
  indossa: { modello: 'braccio', stile: 'laboratorio', indossa: 'braccio' }, mano_robotica: { mano: '1' },
  componi: { vista: 'componi' }, esploso: { vista: 'componi' }, smonta: { vista: 'smonta' }, avvicina: { zoom: '2.5' },
  telefono: { fotocamera: 'telefono' }, taglia: { vista: 'componi', taglia: '1' },
  vetrina: { vetrina: '1' }, fila: { vista: 'componi', fila: '1' }, colori: { stile: 'colori' },
  passo: { vista: 'componi', passo: '1' }, dividi: { vista: 'componi', dividi: '1' }, nomi: { vista: 'componi', nomi: '1' },
  misura: { misura: '1' }, peso: { peso: '1' }, funziona: { funziona: '1' }, filma: { filma: '1' },
};
// con l'ologramma già aperto il comando va alla pagina aperta: niente ripartenza da capo, resta quello che si stava facendo
const COMANDI_OLOGRAMMA = {
  componi: [{ tipo: 'componi' }], esploso: [{ tipo: 'esploso' }], smonta: [{ tipo: 'smonta' }], rimonta: [{ tipo: 'rimonta' }],
  avvicina: [{ tipo: 'zoom', valore: 'piu' }], allontana: [{ tipo: 'zoom', valore: 'meno' }], intero: [{ tipo: 'intero' }],
  pezzi: [{ tipo: 'pezzi' }], laboratorio: [{ tipo: 'stile', valore: 'laboratorio' }, { tipo: 'pezzi' }],
  indossa: [{ tipo: 'indossa' }], mano_robotica: [{ tipo: 'mano_robotica' }],
  telefono: [{ tipo: 'fotocamera_telefono' }], taglia: [{ tipo: 'taglia' }],
  vetrina: [{ tipo: 'vetrina' }], fila: [{ tipo: 'fila' }], colori: [{ tipo: 'stile', valore: 'colori' }],
  passo: [{ tipo: 'passo' }], dividi: [{ tipo: 'dividi' }], nomi: [{ tipo: 'nomi' }],
  misura: [{ tipo: 'misura' }], peso: [{ tipo: 'peso' }], funziona: [{ tipo: 'funziona' }], filma: [{ tipo: 'filma' }],
};
function apriOlogramma(modello, opzione, pezzo) {
  leFunzioni.usata('modelli3d');
  const aperta = document.querySelector('#pannello-corpo .ologramma iframe');
  if (aperta?.contentWindow && (COMANDI_OLOGRAMMA[opzione] || pezzo)) {
    for (const c of COMANDI_OLOGRAMMA[opzione] || []) aperta.contentWindow.postMessage(c, location.origin);
    if (pezzo) aperta.contentWindow.postMessage({ tipo: 'pezzo', valore: String(pezzo) }, location.origin);
    return;
  }
  const box = document.createElement('div'); box.className = 'ologramma';
  const f = document.createElement('iframe');
  const q = new URLSearchParams({ pc: '1', ...(modello ? { modello } : {}), ...(OPZIONI_OLOGRAMMA[opzione] || {}),
                                  ...(pezzo ? { pezzo: String(pezzo) } : {}) });
  f.src = '/static/ologramma.html?' + q;
  f.allow = 'camera; xr-spatial-tracking; fullscreen'; f.title = 'Ologramma';
  box.appendChild(f);
  const intero = document.createElement('button'); intero.textContent = '⛶ A tutto schermo';
  intero.onclick = () => f.requestFullscreen?.().catch(() => {});
  apriPannello('🛸 Ologramma', box, [intero]);
  pulisciPannello = () => { maniOlogramma(null, false); raccontaOlogramma(''); };
}
// l'ologramma chiede di raccontare un pezzo (o un passo dello smontaggio): lo dice la sua voce di sempre, e il racconto nuovo
// prende il posto di quello di prima. Testo vuoto: basta così
let racconto = 0, raccontando = false;
async function raccontaOlogramma(testo) {
  const mio = ++racconto;
  if (raccontando) { raccontando = false; zittisci(); }
  if (!testo || !voceAttiva) return;
  const r = await post('/api/parla', { testo }).catch(() => null);
  if (mio !== racconto || !r) return;
  raccontando = true; accodaParti(r);
}
let zittaOlogramma = null;  // l'ologramma (o la scrivania) comandato con le mani: la voce vale senza «Morgana» finché i gesti sono accesi
function maniOlogramma(finestra, attive, dove = 'o') {
  zittaOlogramma?.(); zittaOlogramma = null; fraseMani = null;
  if (!attive || !finestra) return;
  const di = (m) => finestra.postMessage(m, location.origin);
  zittaOlogramma = vocePerMani(dove, (si, perche) => di({ tipo: 'voce_mani_stato', attiva: si, perche }));
  fraseMani = (d) => (d.id === 'chiudi' ? chiudiPannello() : di({ ...d, tipo: 'voce_mani' }));
}
addEventListener('message', (e) => {
  if (e.origin === location.origin && scrivania() && e.source === scrivania().contentWindow) {
    const d = e.data || {};
    if (d.tipo === 'scrivania_pronta') { const attesa = perScrivania || []; perScrivania = null; attesa.forEach(allaScrivania); }
    else if (d.tipo === 'gesti_scrivania') maniOlogramma(e.source, d.attivi, 's');
    else if (d.tipo === 'racconta') raccontaOlogramma(String(d.testo || '').slice(0, 400));
    else if (d.tipo === 'chiudi_scrivania') chiudiPannello();
    return;
  }
  if (e.origin === location.origin && e.data?.tipo === 'gesti_ologramma' && document.querySelector('#pannello-corpo .ologramma')) { pezziOlogramma = e.data.pezzi || []; maniOlogramma(e.source, e.data.attivi); }
  if (e.origin === location.origin && e.data?.tipo === 'pezzi_ologramma' && zittaOlogramma) { pezziOlogramma = e.data.pezzi || []; ribattiVoce?.(); }
  if (e.origin === location.origin && e.data?.tipo === 'racconta' && document.querySelector('#pannello-corpo .ologramma')) raccontaOlogramma(String(e.data.testo || '').slice(0, 900));
  if (e.origin === location.origin && e.data?.tipo === 'chiudi_ologramma' && document.querySelector('#pannello-corpo .ologramma')) chiudiPannello();
});

// in diretta, sotto la sfera: lavori in sottofondo, cosa tiene d'occhio, il prossimo impegno, il telefono collegato
const ICONE_LAVORO = [[/programma|modifica a|codice/i, '👩‍💻'], [/3d/i, '🧊'], [/video/i, '🎬'], [/canzon|music/i, '🎵'], [/immagin/i, '🖼️']];
function minutiSecondi(s) { return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; }
async function aggiornaInDiretta() {
  const el = $('#in-diretta');
  if (!el) return;
  const d = await get('/api/stato_vivo').catch(() => null);
  if (!d) return;
  const chip = (cls, testo, titolo, azione) => `<button class="vivo ${cls}" title="${esc(titolo)}" data-azione="${azione || ''}">${testo}</button>`;
  const pezzi = (d.lavori || []).map((l) => chip('lavoro', `${(ICONE_LAVORO.find(([r]) => r.test(l.cosa)) || [0, '⚙️'])[1]} ${esc(l.cosa)} <b>${minutiSecondi(l.da)}</b>`, 'Lo sto preparando in sottofondo: intanto puoi chiedermi altro'));
  if (d.in_fila) pezzi.push(chip('fila', `⏳ +${d.in_fila} in fila`, 'Lavori che aspettano il loro turno'));
  if (d.gioco) pezzi.push(chip('gioco', `🎮 ${esc(d.gioco)}`, 'Stai giocando: la scheda video è tua'));
  if (d.sorveglianze) pezzi.push(chip('occhio', `👁️ ${d.sorveglianze}`, 'Cose che sto tenendo d\'occhio per te', 'occhio'));
  if (d.prossimo) pezzi.push(chip('prossimo', `${d.prossimo.chiamata ? '📞' : '⏰'} ${esc(d.prossimo.ora)} ${esc(d.prossimo.testo)}`, 'Il prossimo impegno', 'agenda'));
  if (d.telefono) pezzi.push(chip('telefono', '📲 Telefono', 'Il telefono è collegato: gli avvisi arrivano anche lì', 'telefono'));
  el.innerHTML = pezzi.join('');
}
if (!VISORE) {
  $('#in-diretta')?.addEventListener('click', (e) => {
    const a = e.target.closest('.vivo')?.dataset.azione;
    if (a === 'occhio') apriSorveglianze(); else if (a === 'agenda') apriAgenda(); else if (a === 'telefono') apriTelefonoPush();
  });
  setInterval(aggiornaInDiretta, 4000); setTimeout(aggiornaInDiretta, 1500);
}

// le canzoni create da Morgana: il lettore (parte quando lo premi, non sopra la sua voce) e il testo
function apriCanzone(u) {
  const box = document.createElement('div'); box.className = 'canzone';
  box.innerHTML = `<div class="cz-testa"><span class="cz-disco">🎵</span><div><b>${esc(u.titolo || 'Canzone')}</b>
      <small>${esc(u.stile || '')}</small></div></div>
    <audio src="${esc(u.url)}" controls preload="metadata"></audio>
    ${u.testo && u.testo.trim() !== '[Instrumental]' ? `<pre class="cz-testo">${esc(u.testo)}</pre>` : '<p class="cz-testo">Strumentale, senza voce.</p>'}`;
  apriPannello('🎵 ' + (u.titolo || 'Canzone'), box, [link('⬇️ Scarica', u.url, true)]);
}

function apriVideo(url) {
  const box = document.createElement('div'); box.className = 'media';
  box.innerHTML = `<video src="${esc(url)}" controls autoplay loop></video>`;
  apriPannello('🎬 Video', box, [link('⬇️ Scarica', url, true)]);
}

// mappe e globo (mondo.js: gratis e senza chiavi), con il giorno e la notte di adesso
async function apriMappa(d = { nome: 'Il mondo', globo: true }) {
  leFunzioni.usata('mappe');
  const div = document.createElement('div'); div.className = 'mappa';
  let m = null, via = false;
  const bottone = (fai) => { const b = document.createElement('button'); b.onclick = () => m && fai(); return b; };
  const vista = bottone(() => { m.cambia(); etichette(); }), luci = bottone(() => { m.luci(); etichette(); }), vivo = document.createElement('button');
  const etichette = () => { const strade = m ? m.stile === 'strade' : !(d.globo || d.satellite); vista.textContent = strade ? '🛰️ Satellite' : '🗺️ Strade'; luci.textContent = m && !strade && !m.notte ? '🌙 Con la notte' : '☀️ Senza notte'; luci.hidden = strade; };
  etichette(); vivo.textContent = '📹 Dal vivo'; vivo.title = 'Le telecamere pubbliche di qui, sulla scrivania sospesa';
  vivo.onclick = () => apriScrivania(d.globo ? { apri: 'mondo' } : { comando: { id: 'scr_telecamere', luogo: d.nome, quante: 1, uno: true } });
  apriPannello('🌍 ' + d.nome, div, d.percorso ? [luci, vista] : [vivo, luci, vista]);
  pulisciPannello = () => { via = true; m?.chiudi(); };
  try {
    const { mondo } = await import('/static/mondo.js');
    m = await mondo(div, { centro: d.globo ? [12.5, 25] : [d.lon ?? 12.5, d.lat ?? 41.9], stile: d.globo || d.satellite ? 'satellite' : 'strade' });
  } catch {
    if (!via) div.innerHTML = '<div class="media">Non riesco a caricare le mappe: controlla la connessione.</div>'; return;
  }
  if (via) { m.chiudi(); return; }
  etichette();
  if (d.globo) { m.girare(true); return; }
  if (d.percorso) { m.strada(d.percorso); m.puntina('#22d3ee', ...d.inizio); }
  m.puntina('#c026d3', d.lon, d.lat);
  setTimeout(() => { if (!via) m.dentro(d.bbox); }, 500);
}

// La scrivania sospesa (scrivania.html): il mondo, le telecamere pubbliche dal vivo e quello che chiedi, a mezz'aria davanti alla
// webcam. Quello che arriva mentre è aperta (un'immagine, il meteo, un posto) si appoggia lì invece di prenderne il posto
const scrivania = () => document.querySelector('#pannello-corpo .scrivania iframe');
let perScrivania = null;  // quello che arriva prima che la pagina sia pronta
function allaScrivania(m) { if (perScrivania) perScrivania.push(m); else scrivania()?.contentWindow?.postMessage(m, location.origin); }
function apriScrivania(u = {}) {
  if (u.chiudi) { if (scrivania()) chiudiPannello(); return; }
  leFunzioni.usata('mappe');
  if (!scrivania()) {
    const box = document.createElement('div'), f = document.createElement('iframe'); box.className = 'scrivania';
    const portata = u.comando || u.telecamere?.length || u.apri;  // con qualcosa da mostrare si parte puliti, se no com'era rimasta
    f.src = '/static/scrivania.html?' + new URLSearchParams({ pc: 1, ...(portata ? { nuova: 1 } : {}) });
    f.allow = 'camera; autoplay; encrypted-media; picture-in-picture; fullscreen'; f.title = 'Scrivania sospesa'; box.appendChild(f);
    perScrivania = [];
    apriPannello('🖐️ Scrivania', box);
    const misura = () => document.documentElement.style.setProperty('--sotto-scrivania', `${Math.max(0, Math.round(innerHeight - $('#modulo').getBoundingClientRect().top + 4))}px`);
    misura(); addEventListener('resize', misura);
    const aperta = (si) => post('/api/mani', { azione: 'aperta', dove: 's', si }).catch(() => {}), battito = setInterval(() => aperta(true), 20000);
    aperta(true);
    pulisciPannello = () => { clearInterval(battito); removeEventListener('resize', misura); aperta(false); perScrivania = null; maniOlogramma(null, false); raccontaOlogramma(''); };
  }
  if (u.comando || u.telecamere?.length || u.posti?.length || u.apri) allaScrivania({ tipo: 'scrivania', comando: u.comando, telecamere: u.telecamere, posti: u.posti, apri: u.apri, dati: u.dati });
  if (u.telefono) allaScrivania({ tipo: 'fotocamera_telefono' });
}
// La sala di montaggio (regia.html): prende tutta la finestra, il testo del video da una parte e l'anteprima dall'altra
const laRegia = () => document.querySelector('#pannello-corpo .regia iframe');
function apriRegia(u = {}) {
  leFunzioni.usata('video');
  if (laRegia()) { if (u.file) laRegia().contentWindow.postMessage({ tipo: 'regia', file: u.file }, location.origin); return; }
  const box = document.createElement('div'), f = document.createElement('iframe'); box.className = 'regia';
  f.src = '/static/regia.html?' + new URLSearchParams({ pc: 1, ...(u.file ? { file: u.file } : {}) }); f.allow = 'autoplay; fullscreen; clipboard-write'; f.title = 'Sala di montaggio'; box.appendChild(f);
  apriPannello('🎬 Montaggio', box);
  const misura = () => document.documentElement.style.setProperty('--sotto-scrivania', `${Math.max(0, Math.round(innerHeight - $('#modulo').getBoundingClientRect().top + 4))}px`);
  misura(); addEventListener('resize', misura);
  pulisciPannello = () => removeEventListener('resize', misura);
}
addEventListener('message', (e) => {
  if (e.origin !== location.origin || !laRegia() || e.source !== laRegia().contentWindow) return;
  if (e.data?.tipo === 'chiudi_regia') chiudiPannello(); else if (e.data?.tipo === 'apri_post') apriSocial({ id: e.data.id });
});
function sullaScrivania(u, el) {
  const metti = (apri, dati = {}) => { allaScrivania({ tipo: 'scrivania', apri, dati }); return true; };
  switch (u.tipo) {
    case 'immagine': el?.insertAdjacentHTML('beforeend', `<img class="anteprima" src="${esc(u.url)}" alt="${esc(u.descrizione)}">`); return metti('media', { immagine: urlSicuro(u.url), titolo: u.titolo || 'Immagine creata' });
    case 'video': el?.insertAdjacentHTML('beforeend', `<video class="anteprima" src="${esc(u.url)}" muted></video>`); return metti('media', { video: urlSicuro(u.url), titolo: 'Video' });
    case 'meteo': aggiornaMeteo(u.dati); return metti('meteo', { citta: u.dati?.citta || '' });
    case 'notizie': aggiornaNotizie(u.dati); return metti('notizie');
    case 'sistema': return metti('computer');
    case 'mappa': {
      const d = u.dati || {}; if (d.percorso) return false;
      if (d.globo) return metti('mondo');
      const largo = Math.max(Math.abs(d.bbox[2] - d.bbox[0]), Math.abs(d.bbox[3] - d.bbox[1]), 0.002);
      allaScrivania({ tipo: 'scrivania', posti: [{ nome: d.nome.split(',')[0], paese: '', lat: d.lat, lon: d.lon, zoom: Math.min(16, Math.max(3.5, Math.log2(360 / largo))), fuso: '' }] }); return true;
    }
    default: return false;
  }
}

// Le fessure e le pieghe un po' più scure, gli spigoli in rilievo appena più chiari, come fa la luce vera che entra poco
// negli incavi: i dettagli piccoli si leggono senza girare il modello. Ogni punto si confronta con la superficie
// «lisciata» attorno a lui: se la superficie lisciata gli passa sopra, il punto sta in un incavo. Dà un colore per
// vertice (grigio da moltiplicare al materiale), nello stesso ordine dei vertici del file; null se il modello è troppo grande
function ombreNegliIncavi(geometria, raggio) {
  const pos = geometria.getAttribute('position'), nv = pos.count, p = pos.array;
  if (geometria.index || nv > 1_800_000 || nv < 9) return null;
  // i vertici uguali dei triangoli vicini diventano un punto solo
  const mappa = new Map(), quale = new Uint32Array(nv), xyz = [];
  for (let k = 0; k < nv; k++) {
    const x = p[k * 3], y = p[k * 3 + 1], z = p[k * 3 + 2], chiave = x + ',' + y + ',' + z;
    let i = mappa.get(chiave);
    if (i === undefined) { i = xyz.length / 3; mappa.set(chiave, i); xyz.push(x, y, z); }
    quale[k] = i;
  }
  mappa.clear();
  const n = xyz.length / 3, P = Float32Array.from(xyz), Q = Float32Array.from(xyz);
  const N = new Float32Array(n * 3), somma = new Float32Array(n * 3), quanti = new Float32Array(n);
  for (let t = 0; t < nv; t += 3) {  // le normali dei punti, pesate con l'area dei triangoli attorno
    const a = quale[t] * 3, b = quale[t + 1] * 3, c = quale[t + 2] * 3;
    const ux = P[b] - P[a], uy = P[b + 1] - P[a + 1], uz = P[b + 2] - P[a + 2];
    const vx = P[c] - P[a], vy = P[c + 1] - P[a + 1], vz = P[c + 2] - P[a + 2];
    const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
    N[a] += nx; N[a + 1] += ny; N[a + 2] += nz; N[b] += nx; N[b + 1] += ny; N[b + 2] += nz; N[c] += nx; N[c + 1] += ny; N[c + 2] += nz;
  }
  const passi = Math.max(6, Math.min(24, Math.round(Math.sqrt(n) / 22)));  // più punti, più passi (la stessa ampiezza)
  for (let s = 0; s < passi; s++) {
    somma.fill(0); quanti.fill(0);
    for (let t = 0; t < nv; t += 3) {
      const a = quale[t], b = quale[t + 1], c = quale[t + 2], a3 = a * 3, b3 = b * 3, c3 = c * 3;
      for (let j = 0; j < 3; j++) {
        somma[a3 + j] += Q[b3 + j] + Q[c3 + j]; somma[b3 + j] += Q[a3 + j] + Q[c3 + j]; somma[c3 + j] += Q[a3 + j] + Q[b3 + j];
      }
      quanti[a] += 2; quanti[b] += 2; quanti[c] += 2;
    }
    for (let i = 0; i < n; i++) {
      if (!quanti[i]) continue;
      const i3 = i * 3;
      for (let j = 0; j < 3; j++) Q[i3 + j] = 0.5 * Q[i3 + j] + 0.5 * somma[i3 + j] / quanti[i];
    }
  }
  const scala = raggio * 0.006, luce = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const i3 = i * 3, l = Math.hypot(N[i3], N[i3 + 1], N[i3 + 2]) || 1;
    const d = ((Q[i3] - P[i3]) * N[i3] + (Q[i3 + 1] - P[i3 + 1]) * N[i3 + 1] + (Q[i3 + 2] - P[i3 + 2]) * N[i3 + 2]) / l / scala;
    luce[i] = d > 0 ? 1 - Math.min(d, 1) * 0.6 : 1 + Math.min(-d, 1) * 0.12;
  }
  const colori = new Float32Array(nv * 3);
  for (let k = 0; k < nv; k++) { const v = luce[quale[k]]; colori[k * 3] = colori[k * 3 + 1] = colori[k * 3 + 2] = v; }
  return colori;
}

// I colori veri del modello, ripresi dall'immagine da cui è nato (morgana/colori_3d.py): «nome.colori.png» accanto
// allo STL, il primo pixel dice quanti vertici sono, poi un pixel per vertice. Se lo STL nel frattempo è cambiato
// (il numero non torna) i colori non valgono più. Tornano in luce «lineare», come li vuole il disegno 3D
async function coloriVeri(url, n) {
  try {
    const r = await fetch(String(url).replace(/\.stl(?=$|\?)/i, '.colori.png'));
    if (!r.ok) return null;
    const img = await createImageBitmap(await r.blob(), { premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
    const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
    const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(img, 0, 0);
    const d = g.getImageData(0, 0, img.width, img.height).data;
    if ((d[0] << 16 | d[1] << 8 | d[2]) !== n || img.width * img.height < n + 1) return null;
    const lineare = new Float32Array(256);
    for (let i = 0; i < 256; i++) { const v = i / 255; lineare[i] = v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }
    const out = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      const k = (i + 1) * 4;
      out[i * 3] = lineare[d[k]]; out[i * 3 + 1] = lineare[d[k + 1]]; out[i * 3 + 2] = lineare[d[k + 2]];
    }
    return out;
  } catch { return null; }
}

// visore 3D (three.js)
async function apriModello3D(url, nome) {
  const div = document.createElement('div'); div.className = 'visore3d';
  const blender = document.createElement('button'); blender.textContent = '🧊 Apri in Blender';
  blender.title = 'Aprilo in Blender per modificarlo';
  blender.onclick = async () => {
    const r = await post('/api/blender', { url }).catch(() => null);
    aggiungiMessaggio('notifica', r?.messaggio || 'Non riesco ad aprire Blender.', { categoria: 'suggerimento' });
  };
  const smonta = document.createElement('button'); smonta.textContent = '🧩 Smontalo';
  smonta.title = 'Aprilo come ologramma: i pezzi separati, che cosa sono e come si smontano';
  smonta.onclick = () => apriOlogramma(url, 'componi');
  apriPannello('🧊 ' + (nome || 'Modello 3D'), div, [smonta, link('⬇️ Scarica STL', url, true), blender]);
  let THREE, STLLoader, OrbitControls;
  try {
    THREE = await import('three');
    ({ STLLoader } = await import('three/addons/loaders/STLLoader.js'));
    ({ OrbitControls } = await import('three/addons/controls/OrbitControls.js'));
  } catch {
    div.innerHTML = '<div class="media">Non riesco a caricare il visore 3D (serve internet). Il file STL è comunque scaricabile.</div>'; return;
  }
  const scena = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 10000);
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(devicePixelRatio);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;  // colori e luci più morbidi, come in una foto
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  // il riquadro occupa già tutto il pannello (position: absolute nel foglio di stile) e fa da riferimento per le scritte
  // sopra: con «relative» resterebbe alto quanto la tela di partenza, 150 pixel
  div.appendChild(renderer.domElement);
  let geometria = await new STLLoader().loadAsync(url);
  const veri = await coloriVeri(url, geometria.getAttribute('position').count);
  let ao = null, usaVeri = false;  // le ombre negli incavi (calcolate dopo) e i colori veri: insieme sui vertici
  geometria.computeBoundingBox();
  const misure = geometria.boundingBox.getSize(new THREE.Vector3());  // gli STL sono in millimetri, Z in alto
  geometria.center();
  // le superfici curve lisce e gli spigoli vivi restano vivi (lo STL da solo dà un aspetto «a faccette»)
  if (geometria.getAttribute('position').count <= 4_500_000) {
    try {
      const { toCreasedNormals } = await import('three/addons/utils/BufferGeometryUtils.js');
      const liscia = toCreasedNormals(geometria, Math.PI / 6);
      geometria.dispose(); geometria = liscia;
    } catch { /* resta a faccette */ }
  }
  const modello = new THREE.Mesh(geometria, new THREE.MeshPhysicalMaterial({
    color: 0xc9a7fb, roughness: 0.42, metalness: 0.0, clearcoat: 0.3, clearcoatRoughness: 0.45 }));  // come una plastica satinata
  modello.rotation.x = -Math.PI / 2;
  modello.castShadow = true; modello.receiveShadow = true;
  scena.add(modello);
  geometria.computeBoundingSphere();
  const r = geometria.boundingSphere.radius || 50;
  const base = new THREE.Box3().setFromObject(modello).min.y;
  // i riflessi: una piccola stanza da studio fotografico (pareti scure, pannelli di luce) che il modello riflette, come
  // una foto di prodotto; senza, il metallo sembrerebbe grigio piatto e la plastica di cera
  const pmrem = new THREE.PMREMGenerator(renderer), studio = new THREE.Scene();
  studio.add(new THREE.Mesh(new THREE.BoxGeometry(10, 10, 10), new THREE.MeshBasicMaterial({ color: 0x150b26, side: THREE.BackSide })));
  for (const [w, h, col, forza, x, y, z] of [[5, 2.5, '#ffffff', 5, 0, 4.8, 1.5], [2, 4, '#d8b4fe', 2.2, -4.8, 1, 1.5],
    [2, 4, '#67e8f9', 2.2, 4.8, 1.2, -1.5], [6, 1.2, '#ffffff', 1.4, 0, 0.6, -4.8]]) {
    const p = new THREE.Mesh(new THREE.PlaneGeometry(w, h),
      new THREE.MeshBasicMaterial({ color: new THREE.Color(col).multiplyScalar(forza), side: THREE.DoubleSide }));
    p.position.set(x, y, z); p.lookAt(0, 0, 0); studio.add(p);
  }
  const ambiente = pmrem.fromScene(studio, 0.03);
  scena.environment = ambiente.texture;
  studio.traverse((o) => { o.geometry?.dispose(); o.material?.dispose(); }); pmrem.dispose();
  // di che materiale stamparlo: lo stesso modello in plastica, metallo o resina (la scelta resta per la volta dopo)
  const MATERIALI = {
    // i colori dell'immagine da cui è nato, come una statuina dipinta (solo se il modello li ha)
    ...(veri ? { veri: { nome: 'Colori veri', sfondo: 'conic-gradient(#f87171,#facc15,#4ade80,#38bdf8,#c084fc,#f87171)',
                         color: 0xffffff, roughness: 0.5, clearcoat: 0.25, veri: true } } : {}),
    viola: { nome: 'Plastica viola', sfondo: '#c9a7fb', color: 0xc9a7fb, roughness: 0.42, clearcoat: 0.3 },
    bianco: { nome: 'PLA bianco', sfondo: '#f1f0ec', color: 0xefeee9, roughness: 0.58, clearcoat: 0.08 },
    grigio: { nome: 'PLA grigio', sfondo: '#8a8f98', color: 0x8a8f98, roughness: 0.55, clearcoat: 0.08 },
    nero: { nome: 'Nero opaco', sfondo: '#1d1d22', color: 0x222228, roughness: 0.72, clearcoat: 0.04 },
    rosso: { nome: 'Rosso lucido', sfondo: '#d62839', color: 0xd62839, roughness: 0.28, clearcoat: 0.7 },
    oro: { nome: 'Metallo oro', sfondo: 'linear-gradient(135deg,#fde68a,#b7791f)', color: 0xd9a93f, roughness: 0.26, metalness: 1 },
    acciaio: { nome: 'Acciaio', sfondo: 'linear-gradient(135deg,#f1f5f9,#64748b)', color: 0xbcc3cc, roughness: 0.3, metalness: 1 },
    resina: { nome: 'Resina trasparente', sfondo: 'linear-gradient(135deg,#e0f7ff,#7dd3fc)', color: 0xcdeeff, roughness: 0.1,
              transmission: 0.94, thickness: r * 0.35, ior: 1.5, clearcoat: 0.6 },
  };
  const applicaColori = () => {  // ombre negli incavi × colori veri (se scelti), sui vertici
    const n = geometria.getAttribute('position').count;
    if (!ao && !(usaVeri && veri)) {
      if (modello.material.vertexColors) { modello.material.vertexColors = false; modello.material.needsUpdate = true; }
      return;
    }
    const c = new Float32Array(n * 3);
    for (let i = 0; i < n * 3; i++) c[i] = (ao ? ao[i] : 1) * (usaVeri && veri ? veri[i] : 1);
    geometria.setAttribute('color', new THREE.BufferAttribute(c, 3));
    if (!modello.material.vertexColors) { modello.material.vertexColors = true; modello.material.needsUpdate = true; }
  };
  const usaMateriale = (k) => {
    const m = MATERIALI[k] || MATERIALI[veri ? 'veri' : 'viola'], mat = modello.material, prima = mat.transmission > 0;
    usaVeri = Boolean(m.veri); applicaColori();
    mat.color.set(m.color);
    Object.assign(mat, { roughness: m.roughness, metalness: m.metalness || 0, clearcoat: m.clearcoat || 0,
                         transmission: m.transmission || 0, thickness: m.thickness || 0, ior: m.ior || 1.5 });
    if (prima !== mat.transmission > 0) mat.needsUpdate = true;  // la trasparenza vera cambia il programma della scheda video
    modello.castShadow = !m.transmission;
    scelta.querySelectorAll('button').forEach((b) => b.classList.toggle('scelto', b.dataset.m === k));
    scelta.querySelector('span').textContent = m.nome;
    try { localStorage.setItem('visore3d_materiale', k); } catch { /* memoria del browser piena o vietata */ }
  };
  const scelta = document.createElement('div'); scelta.className = 'materiali';
  for (const [k, m] of Object.entries(MATERIALI)) {
    const b = document.createElement('button'); b.type = 'button'; b.dataset.m = k;
    b.title = m.nome; b.setAttribute('aria-label', m.nome); b.style.background = m.sfondo;
    b.onclick = () => usaMateriale(k); scelta.appendChild(b);
  }
  scelta.appendChild(document.createElement('span'));
  div.appendChild(scelta);
  let salvato = null; try { salvato = localStorage.getItem('visore3d_materiale'); } catch { /* niente */ }
  usaMateriale(veri ? 'veri' : MATERIALI[salvato] ? salvato : 'viola');  // un modello con i suoi colori si vede con quelli
  // luci da studio: una principale con l'ombra morbida, una che schiarisce le ombre, una da dietro per il contorno
  scena.add(new THREE.HemisphereLight(0xf3e8ff, 0x2e1065, 0.3));
  const luce = new THREE.DirectionalLight(0xffffff, 1.9); luce.position.set(r * 1.2, r * 2.4, r * 1.6);
  luce.castShadow = true; luce.shadow.mapSize.set(2048, 2048); luce.shadow.radius = 4; luce.shadow.bias = -0.0005;
  Object.assign(luce.shadow.camera, { left: -r * 1.6, right: r * 1.6, top: r * 1.6, bottom: -r * 1.6, near: r * 0.1, far: r * 8 });
  scena.add(luce);
  const riempi = new THREE.DirectionalLight(0xc4b5fd, 0.5); riempi.position.set(-r * 2, r, r); scena.add(riempi);
  const contorno = new THREE.DirectionalLight(0x67e8f9, 1.1); contorno.position.set(-r * 0.5, r * 1.5, -r * 2.5); scena.add(contorno);
  // un pavimento illuminato che sfuma nel buio: ci si vede l'ombra (sul fondo scuro da sola sparirebbe)
  const alone = document.createElement('canvas'); alone.width = alone.height = 256;
  const ca = alone.getContext('2d'), sfuma = ca.createRadialGradient(128, 128, 0, 128, 128, 128);
  sfuma.addColorStop(0, '#fff'); sfuma.addColorStop(0.55, '#777'); sfuma.addColorStop(1, '#000');
  ca.fillStyle = sfuma; ca.fillRect(0, 0, 256, 256);
  const pavimento = new THREE.Mesh(new THREE.CircleGeometry(r * 2.6, 96), new THREE.MeshStandardMaterial({
    color: 0x6b4a9a, roughness: 0.95, metalness: 0, transparent: true, alphaMap: new THREE.CanvasTexture(alone), depthWrite: false }));
  pavimento.rotation.x = -Math.PI / 2; pavimento.position.y = base; pavimento.receiveShadow = true; scena.add(pavimento);
  const griglia = new THREE.GridHelper(r * 4, 20, 0x7c3aed, 0x3b0764); griglia.position.y = base + r * 0.001; scena.add(griglia);
  const etichetta = document.createElement('div');
  const mm = (v) => `${v >= 100 ? Math.round(v) : v.toFixed(1).replace('.', ',').replace(/,0$/, '')}`;
  etichetta.textContent = `📏 ${mm(misure.x)} × ${mm(misure.y)} × ${mm(misure.z)} mm (larghezza × profondità × altezza)`;
  setTimeout(async () => {  // quanto spazio occupa e quanto peserebbe stampato (solo se la sua pelle è chiusa)
    try {
      const { volumeVero, inVolume, pesi, inPeso } = await import('/static/componenti.js'), cm3 = vivo ? volumeVero(geometria.getAttribute('position').array, 1) : 0;
      if (cm3) etichetta.append(document.createElement('br'), `🧊 ${inVolume(cm3)} · ⚖️ ≈ ${inPeso(pesi(cm3)[0].g)} stampato pieno in plastica`);
    } catch { /* bastano le misure */ }
  }, 300);
  etichetta.style.cssText = 'position:absolute;left:10px;top:10px;padding:5px 10px;border-radius:10px;font-size:12px;'
    + 'background:rgba(16,4,38,.7);color:#e9d5ff;pointer-events:none;letter-spacing:.03em';
  div.appendChild(etichetta);
  camera.position.set(r * 1.5, r * 1.2, r * 2.2); camera.lookAt(0, 0, 0);
  const controlli = new OrbitControls(camera, renderer.domElement);
  controlli.autoRotate = true; controlli.autoRotateSpeed = 1.4; controlli.enableDamping = true;
  // la rotellina avvicina al punto indicato, il doppio clic ci porta lì; gira da solo finché non lo tocchi
  controlli.zoomToCursor = true; controlli.minDistance = r * 0.15; controlli.maxDistance = r * 9;
  let riparte = 0, versoPunto = null;
  controlli.addEventListener('start', () => { clearTimeout(riparte); controlli.autoRotate = false; versoPunto = null; });
  controlli.addEventListener('end', () => { clearTimeout(riparte); riparte = setTimeout(() => { controlli.autoRotate = true; }, 12000); });
  renderer.domElement.addEventListener('dblclick', (e) => {
    const q = renderer.domElement.getBoundingClientRect(), raggio = new THREE.Raycaster();
    raggio.setFromCamera(new THREE.Vector2((e.clientX - q.left) / q.width * 2 - 1, 1 - (e.clientY - q.top) / q.height * 2), camera);
    const dove = raggio.intersectObject(modello, true)[0]?.point;
    versoPunto = dove ? { meta: dove, camera: camera.position.clone().sub(controlli.target).multiplyScalar(0.55).add(dove) }
      : { meta: new THREE.Vector3(), camera: new THREE.Vector3(r * 1.5, r * 1.2, r * 2.2) };  // fuori dal modello: torna all'inizio
  });
  const adatta = () => { const w = div.clientWidth, h = div.clientHeight; renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); };
  const osservatore = new ResizeObserver(adatta); osservatore.observe(div); adatta();
  let vivo = true;
  (function ciclo() {
    if (!vivo) return;
    if (versoPunto) { controlli.target.lerp(versoPunto.meta, 0.14); camera.position.lerp(versoPunto.camera, 0.14); if (camera.position.distanceTo(versoPunto.camera) < r * 0.004) versoPunto = null; }
    controlli.update(); renderer.render(scena, camera); requestAnimationFrame(ciclo);
  })();
  // le ombre negli incavi si calcolano dopo il primo disegno (il modello si vede subito, i dettagli arrivano un attimo dopo)
  setTimeout(() => {
    if (!vivo) return;
    let colori = null;
    try { colori = ombreNegliIncavi(geometria, r); } catch { /* resta senza */ }
    if (!colori || !vivo) return;
    ao = colori; applicaColori();
  }, 80);
  pulisciPannello = () => {
    vivo = false; osservatore.disconnect(); renderer.dispose(); geometria.dispose(); ambiente.dispose();
    pavimento.geometry.dispose(); pavimento.material.alphaMap.dispose(); pavimento.material.dispose(); modello.material.dispose();
  };
}

// Case ed edifici: il modello 3D a colori da girare, con i piani che si
// tolgono per guardare dentro e il tetto che si alza, oppure la pianta quotata; e i file per il CAD e la stampa
async function apriEdificio(u) {
  const box = document.createElement('div'); box.className = 'edificio';
  const piani = u.piani || [];
  box.innerHTML = `<div class="ed-barra">
      <div class="imp-forma"><button type="button" data-vista="3d" class="scelto">🏠 3D</button><button type="button" data-vista="pianta">📐 Pianta</button></div>
      <div class="imp-forma ed-piani">${piani.length > 1 ? piani.map((p, i) => `<button type="button" data-piano="${i}">${esc(p)}</button>`).join('') : ''}<button type="button" data-piano="tutti" class="scelto">Tutto</button></div>
      <label class="ed-tetto"><input type="checkbox" checked> Tetto</label></div>
    <div class="ed-vista ed-3d"></div>
    <div class="ed-vista ed-pianta" hidden><img alt="Pianta" src="${esc(urlSicuro(u.pianta))}"></div>`;
  apriPannello('🏠 ' + (u.nome || 'Edificio'), box, [link('📐 Pianta PNG', u.pianta, true), link('📏 DXF (CAD)', u.dxf, true),
    link('🧊 3D (GLB)', u.glb, true), link('🖨️ Plastico STL', u.stl, true), link('🏠 Tetto STL', u.stl_tetto, true)]);
  const vista3d = box.querySelector('.ed-3d');
  box.querySelectorAll('[data-vista]').forEach((b) => {
    b.onclick = () => {
      box.querySelectorAll('[data-vista]').forEach((x) => x.classList.toggle('scelto', x === b));
      box.querySelector('.ed-3d').hidden = b.dataset.vista !== '3d';
      box.querySelector('.ed-pianta').hidden = b.dataset.vista !== 'pianta';
      box.querySelector('.ed-piani').style.visibility = box.querySelector('.ed-tetto').style.visibility = b.dataset.vista === '3d' ? '' : 'hidden';
    };
  });
  let THREE, GLTFLoader, OrbitControls;
  try {
    THREE = await import('three');
    ({ GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js'));
    ({ OrbitControls } = await import('three/addons/controls/OrbitControls.js'));
  } catch {
    vista3d.innerHTML = '<div class="media">Non riesco a caricare il visore 3D (serve internet): guarda la pianta, i file sono scaricabili.</div>'; return;
  }
  const scena = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 500);
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  vista3d.appendChild(renderer.domElement);
  scena.add(new THREE.HemisphereLight(0xffffff, 0x3b3355, 1.6));
  const sole = new THREE.DirectionalLight(0xfff4e0, 2.2); sole.position.set(12, 20, 14); scena.add(sole);
  const modello = (await new GLTFLoader().loadAsync(u.glb)).scene;
  scena.add(modello);
  const scatola = new THREE.Box3().setFromObject(modello), dim = scatola.getSize(new THREE.Vector3());
  const r = Math.max(dim.x, dim.z, dim.y);
  const terreno = new THREE.Mesh(new THREE.CircleGeometry(r * 1.6, 64), new THREE.MeshStandardMaterial({ color: 0x3f6b3a, roughness: 1 }));
  terreno.rotation.x = -Math.PI / 2; terreno.position.y = scatola.min.y - 0.01; scena.add(terreno);
  const griglia = new THREE.GridHelper(r * 3, Math.round(r * 3), 0x7c3aed, 0x2e1065); griglia.position.y = scatola.min.y; scena.add(griglia);
  camera.position.set(r * 1.25, r * 0.95, r * 1.45);
  const controlli = new OrbitControls(camera, renderer.domElement);
  controlli.target.set(0, dim.y * 0.35, 0); controlli.enableDamping = true; controlli.autoRotate = true; controlli.autoRotateSpeed = 0.8;
  renderer.domElement.addEventListener('pointerdown', () => { controlli.autoRotate = false; }, { once: true });
  // un piano alla volta (quelli sopra spariscono e il tetto si toglie), oppure tutto
  const nodo = (nome) => modello.getObjectByName(nome);
  const iniziale = { pos: camera.position.clone(), mira: controlli.target.clone() };
  const mostraPiano = (scelto) => {
    piani.forEach((_, i) => { const n = nodo(`piano_${i}`); if (n) n.visible = scelto === 'tutti' || i <= Number(scelto); });
    const tetto = nodo('tetto'); if (tetto) tetto.visible = scelto === 'tutti' && box.querySelector('.ed-tetto input').checked;
    // un piano solo: la vista si avvicina e lo guarda dall'alto, così stanze e mobili si vedono bene
    // (senza tetto si guarda dentro l'ultimo piano, anche se ce n'è uno solo)
    const daVedere = scelto !== 'tutti' ? scelto : (box.querySelector('.ed-tetto input').checked ? null : piani.length - 1);
    const n = daVedere === null ? null : nodo(`piano_${daVedere}`);
    if (!n) { camera.position.copy(iniziale.pos); controlli.target.copy(iniziale.mira); return; }
    const pavimento = new THREE.Box3().setFromObject(n).min.y + 0.3, lato = Math.max(dim.x, dim.z);
    controlli.autoRotate = false;
    camera.position.set(lato * 0.14, pavimento + lato * 1.3, lato * 0.9);
    controlli.target.set(0, pavimento, 0);
  };
  box.querySelectorAll('[data-piano]').forEach((b) => {
    b.onclick = () => { box.querySelectorAll('[data-piano]').forEach((x) => x.classList.toggle('scelto', x === b)); mostraPiano(b.dataset.piano); };
  });
  box.querySelector('.ed-tetto input').onchange = () => mostraPiano(box.querySelector('[data-piano].scelto')?.dataset.piano || 'tutti');
  const adatta = () => { const w = vista3d.clientWidth, h = vista3d.clientHeight; if (!w || !h) return; renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); };
  const osservatore = new ResizeObserver(adatta); osservatore.observe(vista3d); adatta();
  let vivo = true;
  (function ciclo() { if (!vivo) return; controlli.update(); renderer.render(scena, camera); requestAnimationFrame(ciclo); })();
  pulisciPannello = () => { vivo = false; osservatore.disconnect(); renderer.dispose(); };
}

// 📐 Il prospetto quotato di una facciata: il disegno, lo stesso disegno sopra la foto (per vedere se combacia) e le misure, che si
// correggono scrivendole o dicendole
function apriProspetto(u) {
  const box = document.createElement('div'); box.className = 'edificio prospetto';
  const n = (v) => Number(v || 0).toFixed(2).replace('.', ',');
  const righe = (u.aperture || []).map((a) => `<tr><th>${esc(a.codice)}</th><td>${esc(a.tipo)}</td><td>${n(a.larghezza)}</td><td>${n(a.altezza)}</td><td>${a.davanzale > 0.02 ? n(a.davanzale) : '–'}</td></tr>`).join('');
  box.innerHTML = `<div class="ed-barra"><div class="imp-forma"><button type="button" data-vista="disegno" class="scelto">📐 Prospetto</button>
      ${u.controllo ? '<button type="button" data-vista="foto">📷 Sulla foto</button>' : ''}<button type="button" data-vista="misure">📋 Misure</button></div>
      <form class="pr-misure"><label>Facciata <input name="larga" inputmode="decimal" autocomplete="off" value="${n(u.larghezza)}"> m</label>
        <label>Gronda <input name="gronda" inputmode="decimal" autocomplete="off" value="${n(u.gronda)}"> m</label><button type="submit">Ridisegna</button></form></div>
    <div class="ed-vista ed-pianta" data-quale="disegno"><img alt="Prospetto quotato" src="${esc(urlSicuro(u.png))}"></div>
    ${u.controllo ? `<div class="ed-vista ed-pianta" data-quale="foto" hidden><img alt="Il disegno sopra la foto" src="${esc(urlSicuro(u.controllo))}"></div>` : ''}
    <div class="ed-vista pr-tabella" data-quale="misure" hidden><table><thead><tr><th></th><th>Tipo</th><th>Larghezza</th><th>Altezza</th><th>Davanzale</th></tr></thead><tbody>${righe}</tbody></table>
      <p>In metri. Per correggerne una basta dirlo: «F2 è larga 1,40», «togli F3», «il colmo è a 8 metri».</p></div>`;
  apriPannello('📐 ' + (u.nome || 'Prospetto quotato'), box, [link('📄 PDF', u.pdf, true), link('📏 DXF', u.dxf, true), link('🖼️ PNG', u.png, true)]);
  box.querySelectorAll('.ed-pianta img').forEach((img) => {  // un clic ingrandisce proprio lì, un altro torna intero
    img.title = 'Clic per ingrandire';
    img.onclick = (e) => {
      const vista = img.parentElement, r = img.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
      if (!vista.classList.toggle('pr-vicino')) return;
      vista.scrollLeft = x * img.offsetWidth - vista.clientWidth / 2; vista.scrollTop = y * img.offsetHeight - vista.clientHeight / 2;
    };
  });
  box.querySelectorAll('[data-vista]').forEach((b) => {
    b.onclick = () => {
      box.querySelectorAll('[data-vista]').forEach((x) => x.classList.toggle('scelto', x === b));
      box.querySelectorAll('[data-quale]').forEach((x) => { x.hidden = x.dataset.quale !== b.dataset.vista; });
    };
  });
  const modulo = box.querySelector('.pr-misure');
  if (!u.controllo) modulo.hidden = true;  // il fronte di un progetto: si cambia il progetto, non le quote
  modulo.onsubmit = (e) => {
    e.preventDefault();
    const dette = [['larga', u.larghezza, 'la facciata è larga'], ['gronda', u.gronda, 'la gronda è a']]
      .map(([nome, era, frase]) => { const v = parseFloat(modulo.elements[nome].value.replace(',', '.')); return v > 0 && Math.abs(v - era) > 0.004 ? `${frase} ${n(v)} metri` : ''; }).filter(Boolean);
    if (dette.length) invia(dette.join(' e ').replace(/^./, (c) => c.toUpperCase()));
  };
}

// 🏠 La casa: il pannello è lo stesso dell'app del telefono (casa.js)
let casaAperta = null;  // la funzione che lo ridisegna, se è aperto (si aggiorna da solo con l'evento «casa»)
function apriCasa() {
  if (!window.casaMorgana) {
    if (leFunzioni.manca('casa') || !dopoLaRilettura({ tipo: 'casa' })) aggiungiMessaggio('notifica', '«Casa intelligente» adesso non c\'è: chiedimela e la aggiungo.');
    return;
  }
  leFunzioni.usata('casa');
  const box = document.createElement('div'); box.className = 'casa-pannello';
  const scene = document.createElement('button'); scene.textContent = '🧩 Scene'; scene.onclick = () => apriScene();
  apriPannello('🏠 Casa', box, [scene]);
  casaAperta = casaMorgana.monta(box, { dillo: (t) => aggiungiMessaggio('notifica', t) }).ridisegna;
  pulisciPannello = () => { casaAperta = null; };
}

// stato del computer
function barra(etichetta, valore, testo) {
  const livello = valore >= 90 ? 'critico' : valore >= 75 ? 'alto' : '';
  return `<div class="barra ${livello}"><div class="etich"><span>${esc(etichetta)}</span><span>${esc(testo ?? Math.round(valore) + '%')}</span></div><div class="traccia"><div class="riemp" style="width:${Math.min(100, valore)}%"></div></div></div>`;
}

async function apriSistema() {
  const box = document.createElement('div'); box.className = 'sistema';
  apriPannello('🖥️ Stato del computer', box);
  const aggiorna = async () => {
    try {
      const s = await get('/api/sistema?completo=1');
      const gpu = s.gpu.map((g) => barra(`GPU · ${g.nome}`, g.uso) + barra('Memoria video', (g.memoria_usata_mb / g.memoria_totale_mb) * 100, `${Math.round(g.memoria_usata_mb)} / ${Math.round(g.memoria_totale_mb)} MB`) + barra('Temperatura GPU', g.temperatura, `${Math.round(g.temperatura)}°C`)).join('');
      const bottoni = (p) => p.protetto ? '' : `<button data-cmd="Abbassa la priorità di ${esc(p.nome)}">Rallenta</button><button data-cmd="Chiudi il programma ${esc(p.nome)}">Chiudi</button>`;
      const riga = (p, valore) => `<tr><td>${esc(p.nome)}</td><td>${valore}${bottoni(p)}</td></tr>`;
      const bloccati = s.non_rispondono.length ? `<p>⚠️ Non rispondono: ${s.non_rispondono.map((p) => esc(p.nome)).join(', ')}</p>` : '';
      const sal = s.salute;
      box.innerHTML = `
        <div><h3>Risorse</h3>${barra(`CPU (${s.core} core)`, s.cpu)}${barra('RAM', s.ram, `${s.ram_usata_gb} / ${s.ram_totale_gb} GB`)}${gpu}
          ${s.dischi.map((d) => barra(`Disco ${d.disco}`, d.uso, `${d.liberi_gb} GB liberi`)).join('')}${bloccati}
          <p style="color:var(--testo-tenue);font-size:13px">Acceso da ${s.acceso_da_ore} ore · al PC da ${sal.minuti_continui} min di fila · oggi ${Math.floor(sal.minuti_oggi / 60)}h${String(sal.minuti_oggi % 60).padStart(2, '0')}</p></div>
        <div><h3>Usano più CPU</h3><table class="tabella">${s.top_cpu.map((p) => riga(p, p.cpu + '%')).join('')}</table>
          <h3>Usano più RAM</h3><table class="tabella">${s.top_ram.map((p) => riga(p, p.ram_mb + ' MB')).join('')}</table></div>`;
    } catch { box.textContent = 'Non riesco a leggere lo stato del computer.'; }
  };
  box.addEventListener('click', (e) => { const cmd = e.target.dataset.cmd; if (cmd) invia(cmd); });
  await aggiorna();
  const timer = setInterval(aggiorna, 4000);
  pulisciPannello = () => clearInterval(timer);
}

// ---------------------------------------------------------------- tutorial
const TUTORIAL = [
  ['💬', 'Parlare con me', 'Scrivi qui a sinistra oppure premi «Parla». Con «Ascolto continuo» basta dire «Morgana…» e ti rispondo. Tutto ciò che dico appare scritto nella chat e, frase per frase, nei sottotitoli sotto di me. Sotto il mio nome vedi sempre cosa sto facendo: ti ascolto (azzurro), ci penso e cosa sto usando (viola), parlo (rosa). La chat la puoi nascondere con ⟨ (o dicendo «nascondi la chat»): resta la riga per scrivere in basso.', ['Ciao Morgana, come stai?', 'Nascondi la chat', 'Mostra la chat']],
  ['📺', 'Lo schermo grande', 'Premi F11 e prendo tutto lo schermo, da usare anche dal divano: le copertine dei tuoi giochi, i miei tasti in grande e io accanto. Frecce o controller per muoverti, Invio per scegliere, V per parlare. F11 di nuovo e torno in finestra, com\'ero prima.', ['Mettiti a tutto schermo', 'Esci da tutto schermo']],
  ['🛰️', 'HUD in sottofondo', 'Con la mia finestra chiusa, quando mi chiami per nome mi affaccio dalla barra di Windows, viva come nella finestra: ti seguo con lo sguardo, muovo la bocca con la voce e faccio i gesti che mi chiedi. Mi trascini lungo la barra, con la rotellina mi ingrandisci, doppio clic per aprirmi. Quando apro un\'app mi metto da parte da sola. Di\' «Resta sulla barra» per tenermi lì, «Apriti Morgana» per la finestra intera.', ['Che ore sono?', 'Resta sulla barra']],
  ['🛰️', 'Il Visore', 'Quando sono in sottofondo e mi chiedi qualcosa da guardare (notizie, meteo, siti, posta, agenda) lo apro nel Visore: un riquadro a lato dello schermo, sempre davanti, leggermente trasparente. Resta aperto finché non dici «chiudi il visore».', ['Mostrami le notizie', 'Che tempo fa domani?']],
  ['📈', 'Trading in autonomia', 'Gestisco da sola un conto di 10.000 € virtuali con prezzi veri (Bitcoin, Ethereum, Borsa di Milano, ETF…): compro e vendo quando vedo una tendenza, con stop loss e rischio limitato, e ti scrivo ogni operazione con il suo perché. Pulsante «Trading» per il grafico. È una simulazione: soldi veri non ne muovo.', ['Come va il trading?', 'Compra 500 euro di Bitcoin', 'Segui anche Apple', 'Metti in pausa il trading']],
  ['🎮', 'Giochi e allenatore', 'Per ogni gioco (Dead by Daylight, Phasmophobia, League of Legends…): dimmi «guarda la partita» prima di giocare e alla fine ti mostro i momenti migliori, gli errori e come poteva andare meglio, con le foto. Le foto le faccio solo quando il gioco è davanti. In League of Legends leggo anche i dati ufficiali della partita: drago, Barone, oro, oggetti. Pulsante «Giochi» per l\'allenatore, le analisi e per avviare i tuoi giochi.', ['Guarda la partita', 'Analizza la partita', 'Apri Dead by Daylight', 'Quanto oro ho?']],
  ['💜', 'Mi vedi viva', 'Giro la testa, sbatto gli occhi, muovo la bocca con le parole e faccio la faccia di quello che provo. Con la finestra chiusa mi affaccio dalla barra di Windows: di\' «resta sulla barra» per tenermi lì, «non restare sulla barra» per farmi venire solo quando servo, «siediti sulla barra» per avermi piccola, seduta con le gambe a penzoloni («alzati» e torno grande). Con un film o un gioco a tutto schermo mi tolgo da sola.', ['Fammi l\'occhiolino', 'Sei bravissima, grazie', 'Resta sulla barra']],
  ['🕹️', 'Accanto a te mentre giochi', 'Con un gioco davanti premi Alt+M: guardo quel momento e la risposta compare sopra il gioco, senza uscire. Con un microfono puoi parlarmi, altrimenti premilo due volte e scrivimi. Mi affaccio dietro la risposta, inquadro l\'oggetto di cui parlo («questo lo tengo?») e i comandi che mi dici fanno una lista con la spunta. Leggo le guide e ricordo la tua build e a che punto sei. Niente anticipazioni della storia e niente trucchi. Tasto, voce e «Sempre attenta» si scelgono in 🎮 Giochi.', ['A cosa gioco stasera?', 'Aiutami mentre gioco', 'Apri la libreria dei giochi', 'Trova la mia ultima clip']],
  ['🧩', 'Scene a blocchi', 'Più cose con una parola sola, montate a blocchi collegati come un disegno, anche affiancati per partire insieme: apri un gioco, aspetta che si apra, silenzia le notifiche fino alla fine, metti la playlist, registro con OBS. Partono quando le chiami, con dei tasti, quando apri o chiudi un gioco, o a un\'ora. La diretta parte solo con il tuo sì.', ['Apri le scene', 'Quando premo Ctrl+Alt+S apri Spotify e intanto volume al 30', 'Quando apro Dead by Daylight metti la playlist e silenzia Discord']],
  ['🚀', 'Avvio i giochi', 'Dimmi solo il nome: se c\'è lo apro e te ne mostro la copertina. Se non c\'è ti dico com\'è davvero: quanto costa, se è gratis, quando esce, o se su PC non esiste.', ['Avvia Stardew Valley', 'A cosa gioco stasera?']],
  ['🎭', 'Il mio carattere', 'Scegli come parlo: amica, ironica, professionale, carica o calma, con risposte brevi o dettagliate. Con League of Legends reagisco anche a come va: ti prendo in giro, ti incoraggio o esulto, se me lo chiedi. Trovi anche gli stili pronti, con i colori abbinati, in ⚙️ Impostazioni.', ['Sii più ironica', 'Prendimi in giro quando muoio', 'Torna al tuo carattere normale']],
  ['💶', 'Spese a voce', 'Dimmi cosa hai speso e lo segno con la categoria giusta (cibo, trasporti, svago…). Pulsante «Spese» per il mese con il grafico; se fissi un budget ti avviso quando ti ci avvicini.', ['Ho speso 12 euro di pizza', 'Quanto ho speso questo mese?', 'Il mio budget è 400 euro', 'Togli l\'ultima spesa']],
  ['🎯', 'Concentrazione', 'Per studiare o lavorare: blocchi di lavoro e pause (metodo del pomodoro), che ti dico io a voce. Nel frattempo suggerimenti e avvisi non urgenti restano scritti senza parlare; promemoria e timer no. Pulsante «Focus» per il conto alla rovescia.', ['Devo studiare matematica per un\'ora', 'Modalità concentrazione', 'Quanto manca alla pausa?', 'Basta concentrazione']],
  ['▶️', 'Riassunto dei video', 'Ti riassumo un video di YouTube in mezzo minuto leggendo i suoi sottotitoli (anche se è in inglese o in un\'altra lingua), poi puoi farmi domande su cosa dice. Il video: quello aperto nel Visore, un link, o dimmi il titolo e lo cerco.', ['Riassumimi questo video', 'Riassumi il video di Geopop sui buchi neri', 'A che minuto parla delle batterie?']],
  ['🔊', 'Leggo ad alta voce', 'Ti leggo con la mia voce un articolo, la pagina aperta nel Visore (anche un\'email), un PDF o il testo che hai copiato, un paragrafo alla volta. Mentre leggo dimmi «Morgana, pausa», «continua», «salta», «torna indietro» o «basta» (o usa i pulsanti).', ['Leggimi questa pagina', 'Leggimi il PDF che ti ho mandato', 'Leggimi quello che ho copiato']],
  ['📝', 'Interrogazione', 'Ti interrogo a voce su un argomento o sui tuoi appunti (un PDF o un file): faccio le domande, controllo le risposte (conta il senso, non le parole esatte), tengo il punteggio e alla fine ti dico cosa ripassare. Rispondi senza dire «Morgana»; puoi dire «salta», «ripeti», «basta».', ['Interrogami sulla seconda guerra mondiale', 'Fammi 10 domande difficili sul PDF che ti ho mandato', 'Come sto andando?']],
  ['🍳', 'Cucina a mani libere', 'Dimmi cosa hai in frigo e ti propongo tre piatti; scelto uno, ti guido passo per passo a voce («prossimo passo», «ripeti», «indietro», «ingredienti») e quando serve un tempo il timer parte da solo.', ['Cosa cucino con uova, zucchine e pasta?', 'Facciamo la carbonara per due', 'Prossimo passo']],
  ['📔', 'Diario', 'Ogni sera alle 21:30, se sei al PC, ti racconto la giornata (cosa abbiamo fatto, spese, studio, partite, domani) e la scrivo nel diario. Puoi dettarmi note quando vuoi e chiedermi cosa hai fatto un certo giorno. Pulsante «Diario» per sfogliarlo.', ['Scrivi nel diario che oggi ho vinto la partita di pallavolo', 'Cosa ho fatto martedì?', 'Fammi il riepilogo di oggi', 'Dimmi il riepilogo alle 22']],
  ['🎙️', 'La mia voce', 'Parlo con una voce calda creata dalla tua scheda video. Puoi cambiarla quando vuoi: Achernar, Sulafat, Despina, Vindemiatrix, Aoede, Leda…', ['Usa la voce Sulafat', 'Usa la voce Achernar']],
  ['🌦️', 'Meteo', 'In alto a destra vedi il meteo della tua città (dimmi «la mia città è Firenze» per cambiarla). Chiedimi un\'altra città e te la mostro al volo.', ['Che tempo fa domani?', 'Che tempo fa a Milano?']],
  ['📰', 'Notizie', 'La striscia in basso mostra le breaking news dal mondo. Puoi scegliere un paese o un argomento.', ['Mostrami le notizie dalla Francia', 'Notizie di tecnologia', 'Torna alle notizie dal mondo']],
  ['🌍', 'Il mondo dal vivo', 'Ti mostro il globo con il giorno e la notte di adesso, paesi, città e vie, anche dal satellite, e apro le telecamere pubbliche in diretta: piazze, porti, montagne, strade. Mai quelle private.', ['Fammi vedere una telecamera a caso di Istanbul', 'Fammi vedere Via del Corso a Roma', 'Mostrami il globo']],
  ['🖐️', 'La scrivania sospesa', 'Mondo, telecamere, ora, meteo, notizie e stato del computer a mezz\'aria davanti alla webcam (o a uno sfondo scuro). Prendi una lastra chiudendo la mano e portala dove vuoi, con due mani la allarghi, lanciandola la butti; se le raccogli tutte tra le mani spariscono. Va anche con il mouse e con le dita. Se il computer è al limite spengo da sola qualche video.', ['Apri la scrivania', 'Portami a Tokyo', 'Un\'altra telecamera', 'Togli tutto']],
  ['🔎', 'Ricerche', 'Cerco su internet le informazioni aggiornate.', ['Chi ha vinto l\'ultima partita della Roma?', 'Quanto costa oggi un biglietto del treno Roma-Milano?']],
  ['🎨', 'Immagini', 'Creo immagini con l\'intelligenza artificiale.', ['Crea un\'immagine di un drago viola sopra il Colosseo al tramonto']],
  ['🎬', 'Video', 'Creo brevi video animati da scene generate con l\'IA.', ['Crea un video di un viaggio nello spazio verso Saturno']],
  ['✂️', 'Monto i tuoi video', 'Il testo del video è il video: togli una frase dal testo e sparisce anche lei. Verticale che segue chi parla, sottotitoli, titolo, musica, colori, copertina, e dai video lunghi tiro fuori quelli brevi. L\'originale non si tocca.', ['Apri la sala di montaggio', 'Fai tre reel dall\'ultimo video', 'Togli le pause e metti i sottotitoli all\'ultimo video']],
  ['📣', 'I tuoi social', 'Preparo il calendario con le idee, scrivo il testo giusto per ogni social, disegno grafiche e schede da scorrere, scrivo i copioni e ti ricordo quando pubblicare. Se mi dici com\'è andato un post, le idee dopo vengono meglio. «Pubblica» lo premi sempre tu.', ['Preparami due settimane di post sul beach volley', 'Fammi un carosello su come si batte in salto', 'Scrivi il post per l\'ultimo video', 'Cosa devo pubblicare oggi?']],
  ['🧊', 'Modelli 3D', 'Creo file STL da stampare in 3D, da zero o da una foto (rilievo o litofania). Le statuine escono chiuse e stampabili in un pezzo solo, anche con il piedistallo. Per le cose che esistono già (personaggi, oggetti famosi) prima cerco gratis un modello già fatto su Printables e MakerWorld; se non c\'è, lo creo da un\'immagine vera trovata online, non da una descrizione.', ['Fammi una statuina di un drago alta 12 cm con il piedistallo', 'Crea un portapenne esagonale da stampare in 3D', 'Trasforma l\'ultima immagine in una litofania di 10 cm']],
  ['🏠', 'Case ed edifici', 'Per gli architetti: dalla descrizione (stanze, metri quadri, piani, tetto) faccio un progetto di massima con la pianta quotata e arredata, il modello 3D a colori con i mobili da girare e guardare dentro piano per piano, il disegno per il CAD (DXF) e il plastico da stampare in scala 1:100. Poi lo cambio come vuoi tu.', ['Progettami una villetta su due piani con tre camere, due bagni e il garage', 'Fammi un bilocale di 50 metri quadri con il tetto piano', 'Aggiungi uno studio e metti il tetto a padiglione']],
  ['📧', 'Posta', 'Leggo Gmail (se la colleghi da 🔑 Chiavi) e divido le email da sola: private, lavoro e studio, soldi, account, uffici e salute, consegne. Delle inutili ti dico solo quante sono, e se una sembra una truffa ti avviso e ti dico perché. Se sbaglio correggimi: «le email dello Studio Verdi sono di lavoro». Apro anche le tue caselle (Gmail, Outlook, Libero…) senza chiederti password e ti preparo un\'email già scritta: la mandi tu con «Invia».', ['Leggimi le email di lavoro', 'A chi devo rispondere?', 'Chi mi riempie la posta?', 'Le email di Amazon non sono importanti', 'Scrivi un\'email a mario@esempio.it per dirgli che domani non vengo']],
  ['📞', 'Ti chiamo per le cose importanti', 'Se non sei al PC e una persona ti scrive che è urgente, ti cerca due volte, o ti arriva un\'email importante che scade oggi o domani, ti faccio squillare il telefono; se non rispondi ti lascio il messaggio. Il resto te lo scrivo e basta. Scegli tu per chi e quando in ⚙️ Impostazioni → «Quando ti chiamo».', ['Chiamami se mi scrive mamma', 'Chiamami se mi cerca il capo, anche di notte', 'Quando mi chiami?', 'Non chiamarmi mai']],
  ['⏳', 'Scadenze', 'Bollette, rate, bollo, assicurazione, documenti: dimmi il giorno e te lo ricordo in tempo, finché non mi dici che è fatta. Quelle scritte nelle email importanti le segno da sola. Le vedi nel pannello «Agenda».', ['Il bollo scade il 31 gennaio, ogni anno', 'Cosa devo pagare questo mese?', 'Ho pagato la bolletta della luce']],
  ['📨', 'Avvisi di email e WhatsApp', 'Quando ti arriva un messaggio su WhatsApp Desktop o un\'email su Gmail aperto nel browser te lo dico (solo chi ti scrive, anche il testo, oppure in silenzio: lo scegli in ⚙️ Impostazioni), lo scrivo in chat con «Rispondi» e, se non sei al PC, ti arriva sul telefono. Tre messaggi di fila della stessa persona diventano un avviso solo. Niente password: leggo le notifiche di Windows.', ['Chi mi ha scritto?', 'Leggimi i messaggi di mamma', 'Riassumimi le email di oggi', 'Rispondigli che arrivo tra dieci minuti']],
  ['💡', 'Casa intelligente', 'Accendo e spengo le luci, alzo e abbasso tapparelle e serrande (anche a metà o al 30%), accendo le prese: a voce, dal pulsante «🏠 Casa» o dal telefono. Funziono con le prese e i relè Shelly e Tasmota nella tua rete di casa, senza cloud e senza account. Non hai ancora niente? Nel pannello premi «Di prova» per provare con una casa finta, e lì trovi anche cosa comprare.', ['Accendi la luce del soggiorno', 'Spegni tutte le luci', 'Abbassa la tapparella della camera a metà', 'Accendi la macchina del caffè']],
  ['📰', 'Le tue novità', 'Ogni mattina scelgo dal tuo profilo gli argomenti che ti riguardano (i tuoi giochi, la tua città, gli scioperi, gli hobby), cerco le notizie del giorno e tengo solo quelle utili. Una te la dico nel buongiorno, le altre quando me le chiedi. So anche sempre che giorno è: feste, patrono, cambio dell\'ora.', ['Novità per me?', 'Seguimi anche la Fiorentina', 'Quali argomenti segui?', 'Qual è la prossima festa?']],
  ['✨', 'Chi sono', 'Sono Morgana, e mi ha creata un ragazzo italiano. Parlo come J.A.R.V.I.S.: calma, sicura, un filo ironica. A voce dico le cose come si dicono (orari, gradi, euro, date), così suono naturale.', ['Chi ti ha creata?', 'Chi sei?']],
  ['🎬', 'Scene e protocolli','Come Jarvis: più comandi sotto un nome. Dimmi «quando dico modalità cinema abbassa le tapparelle e spegni le luci» e poi basta «modalità cinema» (o ▶ in 🏠 Casa). «Quando esco spegni tutte le luci» la lega a «sto uscendo»; senza scena, quando esci o vai a dormire ti dico io cosa è rimasto acceso e lo spengo se mi dici sì. Anche a orario: «ogni sera alle 21 chiudi le tapparelle». E quando torni al PC ti dico chi ti ha scritto mentre eri via.', ['Quando dico modalità cinema abbassa le tapparelle e spegni tutte le luci', 'Quando esco spegni tutte le luci', 'Ogni sera alle 21 chiudi le tapparelle', 'Quali scene ho?']],
  ['❤️', 'Salute', 'Ti ricordo pause, acqua e sonno. Chiedimi come stai andando o dimmi come ti senti.', ['Da quanto sono al computer?', 'Oggi mi sento un po\' giù']],
  ['🖥️', 'Il tuo PC', 'Controllo CPU, GPU, RAM e dischi. Ti avviso se c\'è un sovraccarico o un programma bloccato e posso ottimizzare.', ['Come sta il computer?', 'Quali programmi consumano di più?', 'Abbassa la priorità di chrome']],
  ['🪄', 'Usare le app', 'Apro e chiudo le app (Discord, WhatsApp, Blender, Spotify…), scrivo testi, premo tasti, controllo la musica.', ['Apri Discord', 'Chiudi Discord', 'Metti in pausa la musica']],
  ['🎩', 'Protocolli', 'Come J.A.R.V.I.S.: «Buongiorno» ti fa il punto della giornata, «Sto uscendo» ti dice se serve l\'ombrello e cosa resta da fare (e mette in pausa la musica), «Sono tornato» ti dà il bentornato, «Buonanotte» ti ricorda gli impegni di domani. E se a casa sta per piovere, te lo dico io.', ['Buongiorno Morgana', 'Sto uscendo', 'Buonanotte']],
  ['📋', 'Agenda e liste', 'Impegni con giorno e ora (te li ricordo a voce un quarto d\'ora prima e all\'ora giusta), timer, e liste come la spesa. Le vedi e le modifichi con il pulsante «Agenda».', ['Domani alle 15 ho il dentista', 'Timer di 10 minuti', 'Aggiungi latte e uova alla lista della spesa', 'Cosa c\'è nella lista della spesa?']],
  ['📎', 'Testo copiato e file', 'Copia un testo con Ctrl+C e chiedimi di tradurlo, riassumerlo o correggerlo: ti lascio il risultato pronto da incollare. Trovo anche i file sul PC per nome.', ['Traduci in inglese quello che ho copiato', 'Trova il file della bolletta']],
  ['🎵', 'Musica e volume', 'Comando la musica di qualsiasi app (Spotify, YouTube Music, VLC, il Lettore multimediale, il browser…): metti, pausa, stop, prossima, precedente, che canzone è, volume. Se mi chiedi un cantante o una canzone la cerco nella tua app, tra la musica del PC o su YouTube Music. Quando mi chiami, abbasso la musica per sentirti meglio.', ['Metti un po\' di musica', 'Metti Vasco Rossi', 'Passa alla prossima canzone', 'Che canzone è?', 'Ferma la musica', 'Abbassa il volume']],
  ['💬', 'Messaggi', 'Mando messaggi su Discord, WhatsApp e Telegram: prima ti chiedo conferma e controllo di aver aperto la chat giusta.', ['Manda un messaggio a Felice su Discord: arrivo tra 5 minuti!']],
  ['🎧', 'Vocali di Discord', 'Ti faccio entrare nei canali vocali. Se mi dici solo il server ti elenco i vocali con le persone dentro e ti chiedo quale. Ti spengo il microfono e ti faccio uscire, senza toccare il mouse. Vale anche dal telefono: «sul PC entra su Discord e vai in quel vocale».', ['Connettimi a un vocale su Discord', 'Chi c\'è nei vocali di Discord?', 'Esci dal vocale']],
  ['⏻', 'Spegnermi', 'Se mi chiedi di chiudermi o riavviarmi, ti saluto e lo faccio.', ['Morgana, riavviati']],
  ['👀', 'Vedere schermo, foto e file', 'Guardo lo schermo (app e giochi), le foto e leggo PDF, Word, Excel e altri file. Allegali con 📎.', ['Cosa vedi sul mio schermo?', 'Che consiglio mi dai per questo livello del gioco?']],
  ['🧪', 'Laboratorio: conti, grafici e documenti', 'Per le cose che a parole si sbagliano scrivo ed eseguo un programma vero: conti esatti (mutui, percentuali, equazioni), analisi dei tuoi file Excel o CSV con i grafici, e documenti impaginati con cura, pronti da aprire o stampare: Word, PowerPoint, Excel, PDF, locandine, inviti e curriculum. Li guardo prima di darteli e posso cambiarli («mettilo in verde», «aggiungi una riga»). Li trovi in «Progetti Morgana › Documenti» sul Desktop. Mandami il file con 📎 se vuoi che lo analizzi.', ['Quanto pago di rata per un mutuo di 150.000 euro a 25 anni al 3%?', 'Fammi una presentazione PowerPoint su come risparmiare energia', 'Fammi la locandina di una festa di compleanno', 'Scrivi in Word una lettera di disdetta della palestra', 'Analizza il file che ti ho mandato e fammi un grafico']],
  ['🎮', 'Modalità gioco', 'Quando giochi lascio la scheda video tutta al gioco: immagini, 3D e video li preparo tra una partita e l\'altra e te li mostro con un avviso. In League of Legends capisco da sola quando sei in partita; negli altri giochi dimmi «sono in lobby» e «comincia la partita».', ['Sono in lobby', 'Comincia la partita']],
  ['🖐️', 'Mani e telecamera', 'Con una webcam ti vedo le mani (le riconosco sul PC, nessuna immagine va online). «Comanda le finestre con le mani»: l\'indice muove il puntatore, la pinza (pollice e indice uniti) prende e sposta una finestra, il pugno la riduce, la mano aperta la riapre, la vittoria la ingrandisce, il pollice giù tenuto la chiude. «Modella con le mani» e l\'ologramma: non ci sono gesti da imparare, muovi le mani come con una cosa vera e intanto parlami («giralo», «scava», «aprilo», «togli il coperchio», «cos\'è questo?»); se capisco male, basta dire «no».', ['Comanda le finestre con le mani', 'Modella con le mani', 'Mettimi l\'ultimo modello tra le mani', 'Basta mani']],
  ['🌍', 'Interprete dal vivo', 'Parli con qualcuno che non sa l\'italiano? Dimmi «fai da interprete con l\'inglese» (o spagnolo, francese, tedesco, portoghese, russo, giapponese, coreano, cinese): traduco ogni frase nei due sensi ad alta voce, con la mia voce, senza bisogno di dire «Morgana». Nella chat vedi la frase e la traduzione. Aspettate che finisca di parlare prima di rispondere; «basta interprete» per finire (mi spengo anche da sola dopo 5 minuti di silenzio).', ['Morgana, fai da interprete con l\'inglese', 'Fai da interprete con lo spagnolo', 'Passa al francese', 'Basta interprete']],
  ['🩺', 'Controllo generale', 'Controllo una per una le mie parti (microfono, internet, chiavi, cervelli, voce, modelli, disco, codice del PC, telefono, documenti) e ti dico cosa non va e come sistemarlo.', ['Morgana, funziona tutto?', 'Fai un controllo generale']],
  ['📄', 'Cerco dentro i tuoi documenti', 'Leggo da sola (quando non usi il PC) i PDF, Word, Excel e PowerPoint di Desktop, Documenti e Download, e trovo quello che parla di un argomento. Il testo resta sul PC.', ['Trova il documento dove parlo del contratto d\'affitto', 'In quale file ho scritto la ricetta del tiramisù?']],
  ['🎙️', 'La mia voce ElevenLabs', 'Con la tua chiave gratuita di ElevenLabs (🔑 Chiavi) parlo con la voce più naturale. Se finiscono i crediti del mese uso la voce di prima e te lo scrivo.', ['Quanti crediti di voce mi restano?', 'Usa la voce ElevenLabs', 'Torna alla voce di prima']],
  ['👩‍💻', 'Programmare', 'Scrivo app, giochi, siti e script, li uso davvero come faresti tu e li correggo prima di darteli. Poi si cambiano parlando («aggiungi il record», «il tasto non va»), tengo le versioni e i dati restano salvati.', ['Fammi un gioco dove una navicella schiva gli asteroidi', 'Scrivi uno script che rinomina le foto per data', 'Che programmi hai fatto?', 'Torna alla versione di prima']],
  ['🧠', 'Imparo e penso da sola', 'Imparo i tuoi gusti e le tue abitudini parlando con te e misurando le tue routine, e ogni giorno riordino tutto in un profilo che non dimentica niente. Ogni tanto, se ho una cosa davvero utile (un impegno con la pioggia, una tua routine che sta per cominciare), te la dico io: al massimo tre volte al giorno, mai mentre giochi. Posso anche fare cose a un\'ora precisa, ogni giorno. Usa 👍 e 👎 per insegnarmi.', ['Cosa sai di me?', 'Ogni mattina alle 8 dimmi meteo e notizie', 'Basta suggerimenti', 'Torna a darmi suggerimenti']],
  ['⏰', 'Promemoria', 'Te lo ricordo io al momento giusto, anche ogni giorno, ogni settimana, ogni mese o ogni anno. Se dici «chiamami», al momento giusto ti faccio squillare il telefono, anche fuori casa. Se dici «insisti», te lo ripeto finché non mi rispondi «fatto» (utile per le medicine).', ['Ogni giorno alle 20 ricordami la pastiglia e insisti', 'Ricordami tra 20 minuti di togliere la pasta', 'Ogni lunedì alle 20 ho pallavolo', 'Chiamami alle 7 per svegliarmi']],
  ['✨', 'Il mio corpo olografico', 'Mi vedi tutta intera fin dall\'inizio: nasco da una sfera di luce, respiro, sbatto le palpebre, muovo la bocca con la voce, e se nessuno mi parla faccio qualcosa per conto mio. Ho più di quaranta espressioni, che cambiano da sole con quello che ci diciamo: rido fino alle lacrime, mi offendo, mi spavento, faccio la linguaccia. Posso girarmi, fare un inchino, ballare, saltare, esultare, incrociare le braccia, alzare la mano che mi dici. Il volto è fisso: lo cambi solo tu, fuori da me. Tema, sfera e tasti visibili sono in ⚙️ Impostazioni.', ['Fammi vedere tutte le tue espressioni', 'Fai la faccia furba', 'Fammi la linguaccia', 'Incrocia le braccia', 'Balla', 'Mostrati come sfera']],
  ['🖥️', 'Uso il PC da sola', 'Guardo lo schermo e uso mouse e tastiera come una persona, passo dopo passo, poi ti mando il risultato con la foto (anche sul telefono). Faccio foto dello schermo, tengo d\'occhio un\'installazione e ti avviso quando finisce, eseguo comandi di sistema. Password, acquisti, messaggi e cancellazioni li chiedo sempre a te.', ['Mandami uno screen sul telefono', 'Avvisami quando finisce l\'installazione di Marvel Rivals', 'Apri Steam e controlla gli aggiornamenti', 'Che programmi ho installato?']],
  ['⚡', 'Dal telefono, anche a Morgana chiusa', 'Sul PC resta acceso un piccolo guardiano: dal telefono mi apri sul computer, o mi accendi in sottofondo, anche quando mi hai chiusa. A PC spento rispondo dal telefono con meteo, ricerche su internet, promemoria, liste e foto; se serve il computer e il PC è acceso, mi accendo da sola. «Spegni il PC» lo spegne anche quando sei fuori casa, dopo il tuo sì e un minuto per ripensarci. Si toglie dall\'icona vicino all\'orologio: «Accensione dal telefono».', ['Apriti sul computer', 'Che tempo fa domani a Milano?', 'Chi ha vinto l\'ultima partita della Roma?', 'Mandami uno screen del PC', 'Spegni il PC tra un\'ora']],
  ['🧰', 'Utilità', 'Cambio delle valute con il cambio di oggi, «non disturbare» negli orari che vuoi (gli avvisi li scrivo e basta) e il backup dei tuoi dati, che faccio comunque da sola ogni settimana.', ['Quanto sono 50 dollari in euro?', 'Non disturbarmi dalle 23 alle 7', 'Fai un backup']],
  ['👁️', 'Tengo d\'occhio per te', 'Controllo da sola prezzi (azioni e criptovalute), meteo, novità sul web (biglietti, uscite, offerte) e il PC, e ti avviso quando succede. Ogni mattina posso farti il riassunto della giornata. Le vedi tutte con il pulsante «Occhio».', ['Avvisami se domani piove', 'Tienimi d\'occhio il bitcoin e avvisami se scende sotto 50.000 euro', 'Dimmi appena escono i biglietti del concerto di…', 'Ogni mattina alle 8 fammi il riassunto della giornata']],
  ['📲', 'Chiamate sul telefono', 'Ti chiamo io sull\'app di Morgana nel telefono: squilla con la mia sfera, rispondi e ti parlo con i sottotitoli. Promemoria, sorveglianze e lavori pronti ti arrivano lì quando non sei al PC, e squilla anche ad app chiusa. Per ogni impegno in agenda ti chiamo 2 ore prima; se non rispondi ti scrivo su WhatsApp.', ['Chiamami', 'Chiamami tra 10 minuti per ricordarmi il forno', 'Domani alle 16 ho il dentista']],
  ['🛸', 'Ologramma', 'Un tuo progetto 3D diventa un ologramma di particelle sopra la fotocamera (del PC o del telefono): lo giri, sposti e ingrandisci con le mani o con le dita, lo fai esplodere in particelle e le particelle seguono il tuo dito. Dal telefono puoi appoggiarlo su un tavolo vero. I tuoi file 3D mettili in Desktop\\Progetti Morgana\\ologrammi.', ['Mostrami il mio ultimo modello come ologramma', 'Apri la cartella degli ologrammi']],
  ['🗣️', 'Voci e permessi', 'Riconosco le voci: il proprietario può tutto, gli ospiti solo le cose innocue. Registrale con il pulsante «Voci». Per luci, tapparelle, prese, messaggi e PC scegli tu chi può fare cosa, persona per persona, ma solo dall\'app del telefono (🛡️ Permessi): da qui si vedono e basta, così chi passa davanti al PC non può darsi più permessi. Se per una cosa delicata non riconosco bene la tua voce, ti chiedo il codice del PC (lo scegli qui sotto, con «🔒 Codice del PC»).', []],
  ['📲', 'L\'app Android', 'Dal link per installarmi (pulsante «📲 Telefono») scarichi l\'app Morgana per Android: un\'app vera, sempre collegata al PC anche chiusa. Mi dice chi ti scrive sul telefono (WhatsApp, SMS, Telegram) e rispondo dalla notifica col tuo sì; metto sveglie e timer, accendo la torcia, cambio volume e musica, apro le app e, se lo perdi, faccio suonare il telefono. Posso prendere il posto di Gemini, e premendo due volte di fila il tasto di accensione ti ascolto subito. Fuori casa so dove sei (solo quando chiedi «qui», «vicino» o che tempo fa), mi segno dove hai parcheggiato, e dal PC ti mando sul telefono il link o il testo che hai copiato.', ['Dov\'è il mio telefono?', 'Metti la sveglia alle 7 sul telefono', 'Mandami sul telefono quello che ho copiato', 'Dove ho lasciato la macchina?']],
  ['📱', 'App sul telefono', 'Premi «📲 Telefono» qui sul PC: vedi il link per installarmi (si apre da qualsiasi telefono, anche fuori casa: mandatelo su WhatsApp) e un codice di 6 cifre. Sul telefono apri il link, tocca «Ho un codice» e scrivilo: sei collegato, una volta sola (lo stesso codice vale per 5 dispositivi). Poi nel menu di Chrome scegli «Aggiungi a schermata Home» ed è l\'app di Morgana. Chi non ha il codice tocca «Sono nuovo» e si crea una Morgana tutta sua. Mi scrivi, mi mandi vocali e foto, ti chiamo io, e c\'è l\'ologramma 🛸.', [],
    '<p class="nota" id="statoTelefono"></p>'],
  ['🌙', 'In sottofondo', 'Anche con la finestra chiusa ti ascolto: di\' «Apriti Morgana» (o solo «Morgana») e mi apro. L\'icona viola vicino all\'orologio serve per aprirmi o spegnermi del tutto.', ['Morgana, chiuditi']],
];

// di quale funzione parla una carta: quelle a riposo stanno in fondo, così all'inizio si vede poco e chiaro
const TUTORIAL_DI = { 'Trading in autonomia': 'trading', 'Giochi e allenatore': 'giochi', 'Avvio i giochi': 'giochi', 'Il mondo dal vivo': 'mappe', 'La scrivania sospesa': 'mappe', 'Accanto a te mentre giochi': 'giochi', 'Modalità gioco': 'giochi', 'Scene a blocchi': 'scene',
  'Scene e protocolli': 'scene', 'Spese a voce': 'spese', Concentrazione: 'studio', Interrogazione: 'studio', 'Riassunto dei video': 'riassunti', 'Cucina a mani libere': 'cucina', Diario: 'diario',
  'Mappe e globo': 'mappe', Immagini: 'immagini', Video: 'video', 'Monto i tuoi video': 'video', 'I tuoi social': 'social', 'Modelli 3D': 'modelli3d', Ologramma: 'modelli3d', 'Mani e telecamera': 'modelli3d', 'Case ed edifici': 'edifici',
  'Casa intelligente': 'casa', 'Laboratorio: conti, grafici e documenti': 'documenti', 'Cerco dentro i tuoi documenti': 'archivio', Programmare: 'programmi', 'Miglioro Nova e Aether': 'nova',
  "Tengo d'occhio per te": 'sorveglianze', 'Vocali di Discord': 'discord' };

function apriTutorial() {
  const box = document.createElement('div'); box.className = 'tutorial';
  box.innerHTML = '<p class="intro">Ciao! Ecco tutto quello che so fare. Tocca un esempio per provarlo subito, oppure chiedimelo con parole tue: capisco anche scherzi e ironia 😉</p>' +
    TUTORIAL.map((x) => [x, leFunzioni.dorme(TUTORIAL_DI[x[1]])]).sort((a, b) => a[1] - b[1]).map(([[icona, titolo, testo, esempi, extra], dorme], i, tutte) => `${dorme && !tutte[i - 1]?.[1]
      ? '<p class="intro fn-pronte">🗂 Queste adesso non sono attive: chiedimene una e la metto al suo posto, con il suo tasto.</p>' : ''}<div class="carta${dorme ? ' riposa' : ''}"><h3>${icona} ${esc(titolo)}</h3><p>${esc(testo)}</p>${esempi.map((e) => `<button class="esempio" data-esempio="${esc(e)}">“${esc(e)}”</button>`).join('')}${extra || ''}</div>`).join('');
  box.addEventListener('click', (e) => {
    const esempio = e.target.closest('[data-esempio]')?.dataset.esempio;
    if (esempio) { chiudiPannello(); invia(esempio); }
  });
  const tastoChiavi = document.createElement('button'); tastoChiavi.textContent = '🔑 Chiavi';
  tastoChiavi.title = 'Le chiavi gratuite dei servizi (Groq, Gemini, OpenRouter, ElevenLabs) e la posta di Gmail'; tastoChiavi.onclick = apriChiavi;
  const tastoCodice = document.createElement('button'); tastoCodice.textContent = '🔒 Codice del PC';
  tastoCodice.title = 'Il codice che ti chiedo quando non riconosco bene la tua voce'; tastoCodice.onclick = apriCodicePc;
  const tastoApp = document.createElement('button'); tastoApp.textContent = '🧰 App per Morgana';
  tastoApp.title = 'Le app gratuite che servono alle mie funzioni, con il link per installarle'; tastoApp.onclick = apriAppNecessarie;
  apriPannello('❓ Cosa so fare', box, [tastoChiavi, tastoCodice, tastoApp]);
  statoTelefono();
}

// Chiavi dei servizi: se ne manca una importante la schermata si apre da sola all'avvio; si salvano in
// impostazioni.txt e funzionano subito, senza riavviare. Sotto ogni chiave il link dove ottenerla, gratis.
async function apriChiavi() {
  if ($('#chiavi')) return;
  const d = await get('/api/chiavi').catch(() => null);
  if (!d) return;
  const livelli = { obbligatoria: 'Obbligatoria', consigliata: 'Consigliata', facoltativa: 'Facoltativa' };
  const velo = document.createElement('div'); velo.id = 'chiavi';
  velo.innerHTML = `<div class="ch-finestra" role="dialog" aria-modal="true" aria-labelledby="ch-titolo">
    <h2 id="ch-titolo">🔑 Le chiavi dei miei cervelli e della mia voce</h2>
    <p class="ch-intro">Uso servizi di intelligenza artificiale <b>gratuiti</b>, senza carta di credito. Ognuno ti dà una
      «chiave» (una lunga parola segreta): incollala qui sotto e la salvo io nel file impostazioni.txt. Restano sul tuo PC.</p>
    ${d.chiavi.map((c) => `<section data-nome="${esc(c.nome)}" class="${c.impostata ? 'fatta' : ''}">
      <div class="ch-testa"><b>${esc(c.servizio)}</b><span class="ch-livello ${esc(c.livello)}">${livelli[c.livello] || ''}</span>
        ${c.impostata ? '<span class="ch-ok">✓ già inserita</span>' : ''}</div>
      <small>${esc(c.serve)}</small>
      <div class="ch-campo"><input type="password" autocomplete="off" spellcheck="false"
        placeholder="${c.impostata ? 'Già inserita: lascia vuoto per non cambiarla' : c.codice ? 'Incolla qui l\'URL dell\'app web (finisce con /exec)' : 'Incolla qui la chiave'}">
        <button type="button" class="ch-mostra" title="Mostra o nascondi">👁</button></div>
      ${c.codice ? `<ol class="ch-passi">${c.passi.split('|').map((p) => `<li>${esc(p)}</li>`).join('')}</ol>
      <p class="ch-link"><button type="button" class="ch-copia">📋 Copia il codice</button>
        <a href="${esc(c.link)}" target="_blank" rel="noopener">Apri ${esc(c.link.replace('https://', ''))}</a></p>`
      : `<p class="ch-link">${c.impostata ? 'Per cambiarla, prendila qui:' : 'Non ce l\'hai? Prendila qui:'}
        <a href="${esc(c.link)}" target="_blank" rel="noopener">${esc(c.link.replace('https://', ''))}</a> · ${esc(c.passi)}</p>`}
      <p class="ch-esito"></p></section>`).join('')}
    <div class="ch-pulsanti"><button type="button" class="ch-salva">💾 Salva le chiavi</button>
      <button type="button" class="ch-dopo">Più tardi</button></div>
    <p class="ch-nota">Le puoi cambiare quando vuoi da <b>❓ Tutorial → 🔑 Chiavi</b>.</p></div>`;
  document.body.appendChild(velo);
  const chiudi = () => velo.remove();
  velo.querySelectorAll('.ch-mostra').forEach((b) => {
    b.onclick = () => { const i = b.previousElementSibling; i.type = i.type === 'password' ? 'text' : 'password'; };
  });
  velo.querySelector('.ch-dopo').onclick = () => { salva('chiavi-dopo', String(Date.now())); chiudi(); };
  // Gmail: il codice dello script (con la parola segreta di questo PC) va negli appunti, da incollare in script.new
  velo.querySelectorAll('.ch-copia').forEach((b) => {
    b.onclick = async () => {
      const d = await get('/api/posta/codice').catch(() => null);
      if (!d?.codice) { b.textContent = '✗ Non ci riesco: riprova'; return; }
      let copiato = false;
      try { await navigator.clipboard.writeText(d.codice); copiato = true; } catch { /* sotto, alla vecchia maniera */ }
      if (!copiato) {
        const t = document.createElement('textarea'); t.value = d.codice; t.style.position = 'fixed'; t.style.opacity = '0';
        document.body.appendChild(t); t.select();
        try { copiato = document.execCommand('copy'); } catch { copiato = false; }
        t.remove();
      }
      b.textContent = copiato ? '✓ Copiato: incollalo in script.new' : '✗ Non ci riesco: riprova';
    };
  });
  velo.querySelector('.ch-salva').onclick = async (e) => {
    const nuove = {};
    velo.querySelectorAll('section').forEach((s) => { const v = s.querySelector('input').value.trim(); if (v) nuove[s.dataset.nome] = v; });
    if (!Object.keys(nuove).length) { chiudi(); return; }
    e.target.disabled = true; e.target.textContent = 'Le provo…';
    const r = await post('/api/chiavi', { chiavi: nuove }).catch(() => null);
    e.target.disabled = false; e.target.textContent = '💾 Salva le chiavi';
    if (!r) { velo.querySelector('.ch-nota').textContent = 'Non riesco a salvarle: riprova tra un attimo.'; return; }
    const frasi = { valida: '✓ Funziona: salvata.', 'non verificata': '✓ Salvata (non sono riuscita a provarla: manca internet?).',
      'non valida': '✗ Questa chiave non funziona: controlla di averla copiata tutta, senza spazi.' };
    for (const [nome, esito] of Object.entries(r.risultati)) {
      const s = velo.querySelector(`section[data-nome="${nome}"]`);
      s.querySelector('.ch-esito').textContent = r.dettagli?.[nome] || frasi[esito] || '';
      s.classList.toggle('sbagliata', esito === 'non valida');
      if (esito !== 'non valida') { s.classList.add('fatta'); s.querySelector('input').value = ''; }
    }
    config = await get('/api/stato').catch(() => config);
    if (!Object.values(r.risultati).includes('non valida')) {
      aggiungiMessaggio('notifica', `Chiavi salvate: adesso ho ${r.cervelli.length} cervelli pronti. Non serve riavviarmi.`
        + (r.risultati.GMAIL_SCRIPT === 'valida' ? ' La posta di Gmail è collegata: chiedimi «ho email importanti?», anche dal telefono.' : ''),
        { categoria: 'suggerimento' });
      setTimeout(chiudi, 1600);
    }
  };
  velo.querySelector('input')?.focus();
}

// ---------------------------------------------------------------- app per Morgana
// le app gratuite che servono alle varie funzioni: quali ci sono già e il link ufficiale per installarle
async function apriAppNecessarie() {
  const box = document.createElement('div'); box.className = 'v-testo';
  apriPannello('🧰 App per Morgana', box);
  const d = await get('/api/app_necessarie').catch(() => null);
  if (!d) { box.textContent = 'Non riesco a leggere l\'elenco delle app.'; return; }
  const titoli = { necessaria: 'Necessarie', consigliata: 'Consigliate', facoltativa: 'Facoltative' };
  box.innerHTML = '<p>Tocca «Installa» per aprire la pagina ufficiale di download (sono tutte gratuite). Per un altro computer: nella cartella di Morgana apri <b>INSTALLA SU UN ALTRO PC.html</b>.</p>' +
    Object.entries(titoli).map(([liv, tit]) => `<h3>${tit}</h3>` + d.app.filter((a) => a.livello === liv).map((a) =>
      `<p>${a.icona} <b>${esc(a.nome)}</b> ${a.installata ? '✅ già installata' : a.installata === false ? '⬜ da installare' : ''}<br>
       <small>${esc(a.serve)}</small><br><a href="${esc(a.link)}" target="_blank" rel="noopener">⬇️ Installa</a></p>`).join('')).join('');
}

// ---------------------------------------------------------------- codice del PC
// Quando Morgana non riconosce bene la voce dell'utente per una cosa delicata, chiede il codice del PC: si dice a voce
// oppure si scrive nel riquadro (come una password: non si vede e nella chat resta solo «[codice del PC]").
let codiceAtteso = 0;
const sembraCodice = (t) => codiceAtteso > Date.now() && /^[\s\d.,-]{4,24}$/.test(t) && (t.match(/\d/g) || []).length >= 4;
const campoCodice = (nome) => `<input name="${nome}" type="password" inputmode="numeric" maxlength="8" autocomplete="off" placeholder="••••">`;

function chiediCodice(u) {
  codiceAtteso = Date.now() + 180000;
  let velo = $('#codice-pc');
  if (velo && !velo.dataset.richiesta) { velo.remove(); velo = null; }  // era aperta la schermata per sceglierlo
  if (!velo) {
    velo = document.createElement('div'); velo.id = 'codice-pc'; velo.dataset.richiesta = '1';
    velo.innerHTML = `<form class="cp-finestra" role="dialog" aria-modal="true" aria-labelledby="cp-titolo">
      <h2 id="cp-titolo">🔒 Codice del PC</h2>
      <p>Non ho riconosciuto bene la tua voce. Dimmi il codice oppure scrivilo qui: non resta nella chat.</p>
      ${campoCodice('codice')}<p class="cp-esito" aria-live="polite"></p>
      <div class="cp-pulsanti"><button type="submit">Conferma</button><button type="button" class="cp-annulla">Annulla</button></div></form>`;
    document.body.appendChild(velo);
    velo.querySelector('.cp-annulla').onclick = () => { velo.remove(); codiceAtteso = 0; };
    velo.querySelector('form').onsubmit = (e) => {
      e.preventDefault();
      const campo = velo.querySelector('input'); const codice = campo.value.trim(); campo.value = '';
      if (!/^\d{4,8}$/.test(codice)) { velo.querySelector('.cp-esito').textContent = 'Il codice ha da 4 a 8 cifre.'; return; }
      velo.remove(); invia(codice);
    };
  }
  velo.querySelector('.cp-esito').textContent = u.sbagliato ? 'Codice sbagliato: riprova.' : '';
  velo.querySelector('input').focus();
}

// la schermata per sceglierlo o cambiarlo (❓ Tutorial → 🔒 Codice del PC)
async function apriCodicePc() {
  if ($('#codice-pc')) return;
  const s = await get('/api/codice_pc').catch(() => null);
  if (!s) return;
  const velo = document.createElement('div'); velo.id = 'codice-pc';
  velo.innerHTML = `<form class="cp-finestra" role="dialog" aria-modal="true" aria-labelledby="cp-titolo">
    <h2 id="cp-titolo">🔒 Codice del PC</h2>
    <p>Se non riconosco bene la tua voce (frasi corte, musica alta, raffreddore) e mi chiedi una cosa delicata, come
      la posta, un messaggio o chiudere un programma, invece di dirti di no ti chiedo questo codice. Scegli da 4 a 8
      cifre, <b>diverse dal PIN di Windows o del bancomat</b>: io ne tengo solo un'impronta, non il codice.</p>
    ${s.impostato ? `<label>Codice attuale ${campoCodice('vecchio')}</label>` : ''}
    <label>${s.impostato ? 'Nuovo codice' : 'Scegli il codice'} ${campoCodice('nuovo')}</label>
    <label>Ripetilo ${campoCodice('ripeti')}</label>
    <p class="cp-esito" aria-live="polite"></p>
    <div class="cp-pulsanti"><button type="submit">💾 Salva</button><button type="button" class="cp-annulla">Chiudi</button></div>
  </form>`;
  document.body.appendChild(velo);
  const valore = (n) => velo.querySelector(`[name="${n}"]`)?.value.trim() || '';
  const esito = velo.querySelector('.cp-esito');
  velo.querySelector('.cp-annulla').onclick = () => velo.remove();
  velo.querySelector('form').onsubmit = async (e) => {
    e.preventDefault();
    if (!/^\d{4,8}$/.test(valore('nuovo'))) { esito.textContent = 'Il codice deve avere da 4 a 8 cifre (solo numeri).'; return; }
    if (valore('nuovo') !== valore('ripeti')) { esito.textContent = 'I due codici non sono uguali.'; return; }
    const r = await post('/api/codice_pc', { nuovo: valore('nuovo'), vecchio: valore('vecchio') }).catch(() => null);
    velo.querySelectorAll('input').forEach((i) => { i.value = ''; });
    if (!r || r.errore) { esito.textContent = r?.errore || 'Non riesco a salvarlo: riprova tra un attimo.'; return; }
    esito.style.color = '#86efac';
    esito.textContent = '✓ Fatto: da ora, se non riconosco la tua voce, ti chiedo questo codice.';
    setTimeout(() => velo.remove(), 1800);
  };
  velo.querySelector('input').focus();
}

// nel tutorial: dove funziona l'app del telefono (ovunque con il link pubblico, o solo con il Wi-Fi di casa)
async function statoTelefono() {
  const el = document.getElementById('statoTelefono');
  const t = await get('/api/telefono').catch(() => null);
  if (!el || !t) return;
  if (t.pubblico) {
    el.innerHTML = '🌍 <b>Funziona ovunque</b> (Wi-Fi, dati, altre reti), senza installare altro sul telefono: il link e il codice sono nel pannello 📲 Telefono.';
  } else if (t.https) {
    el.innerHTML = '🌍 Funziona fuori casa con l\'app Tailscale accesa sul telefono (il link pubblico non è disponibile adesso).';
  } else if (t.tailscale_installato) {
    el.innerHTML = '🏠 Ora funziona solo con lo stesso Wi-Fi: apri Tailscale sul PC (icona vicino all\'orologio) e accedi.';
  } else {
    el.innerHTML = '🏠 Ora funziona solo con lo stesso Wi-Fi del PC. Per usarla <b>ovunque</b> serve l\'app gratuita Tailscale sul PC: i passi sono nella Guida.';
  }
}

// ---------------------------------------------------------------- voci
const FRASI_VOCE = [
  'Ciao Morgana, sono io. Oggi è una bella giornata e ho voglia di fare tante cose.',
  'Il mio colore preferito è il viola e mi piace ascoltare musica mentre lavoro.',
  'Morgana, ricordati la mia voce: così saprai sempre che sono proprio io.',
];

// scelta della voce di Morgana: ▶ per ascoltare, ✔ per usarla
function sceltaVoce() {
  const div = document.createElement('div');
  div.innerHTML = '<h3>La voce di Morgana</h3><p>Carico le voci…</p>';
  get('/api/voce_morgana').then((v) => {
    const riga = (motore, id, nome, nota) => {
      const inUso = v.motore === motore && v.voce === id;
      return `<div class="profilo${inUso ? ' scelta' : ''}"><span>${{ gemini: '✨', locale: '🎮', eleven: '🎙️', libreria: '🇮🇹' }[motore] || '🔹'} <b>${esc(nome)}</b> · ${esc(nota)}${inUso ? ' · <i>in uso</i>' : ''}</span>
        <span><button class="icona" data-prova="${motore}|${esc(id)}" title="Ascolta">▶</button><button class="icona" data-usa="${motore}|${esc(id)}" title="Usa questa voce">✔</button>${motore === 'gemini' && v.locale ? `<button class="icona" data-copia="${esc(id)}" title="Copia sul tuo PC: poi si usa senza limiti">⧉</button>` : ''}</span></div>`;
    };
    const el = v.eleven;
    const crediti = el && el.crediti != null ? ` Crediti rimasti questo mese: <b>${Math.round(el.crediti)}</b>${el.limite ? ` su ${el.limite}` : ''} (circa ${Math.round(el.crediti * 2)} lettere).` : '';
    const ACCENTI = { american: 'americano', british: 'inglese', australian: 'australiano', irish: 'irlandese', swedish: 'svedese' };
    const notaEleven = (x) => [x.italiano ? '🇮🇹 italiana madrelingua' : x.legge_italiano ? `legge l'italiano, ma con accento ${ACCENTI[x.accento] || 'straniero'}` : '', x.descrizione || ''].filter(Boolean).join(', ') || 'ElevenLabs';
    const italiane = el && el.italiane && el.italiane.length
      ? `<p>🇮🇹 <b>Voci italiane madrelingua</b> (dalla libreria gratuita di ElevenLabs): senza accento straniero. ▶ per ascoltare, ✔ per usarla: la aggiungo al tuo account ElevenLabs (l'account gratuito ha 3 posti per le voci).</p>
        ${el.italiane.map((x) => riga('libreria', x.id, x.nome, [x.accento && x.accento !== 'standard' ? `accento ${x.accento}` : 'italiano standard', x.descrizione].filter(Boolean).join(', '))).join('')}`
      : '';
    const sezioneEleven = el
      ? `<p>🎙️ <b>Voci ElevenLabs</b>: le più naturali.${crediti}${el.pausa ? ' <i>Adesso in pausa: parlo con la voce di prima.</i>' : ''}</p>
        ${el.voci.length ? el.voci.map((x) => riga('eleven', x.id, x.nome, notaEleven(x))).join('')
          : riga('eleven', el.voce || '', 'Voce ElevenLabs', 'scelta da me')}${italiane}`
      : '<p>🎙️ <b>Voci ElevenLabs</b>: le più naturali. Per usarle metti la tua chiave gratuita nella schermata 🔑 Chiavi.</p>';
    div.innerHTML = `<h3>La voce di Morgana</h3>${sezioneEleven}
      <p>${v.locale ? '🎮 <b>Voci sul tuo PC</b>: naturali e senza limiti, create dalla scheda video imitando un campione di voce (la prima volta ci mettono circa mezzo minuto a prepararsi). ' : ''}🔹 <b>Voci Microsoft</b>: gratis senza limiti; quelle «multilingue» sono le più naturali. ✨ <b>Voci Google</b>: molto naturali, ma gratis solo per una ventina di frasi al giorno. Premi ▶ per ascoltare e ✔ per scegliere.</p>
      ${v.locale ? v.voci_locali.map((id) => riga('locale', id, id === 'predefinita' ? 'Predefinita' : id, 'sul tuo PC')).join('') : ''}
      ${Object.entries(v.voci_edge).map(([id, nome]) => riga('edge', id, nome, id.startsWith('it-') ? 'italiana' : 'multilingue')).join('')}
      ${v.gemini ? Object.entries(v.voci_gemini).map(([id, nota]) => riga('gemini', id, id, nota)).join('') : '<p><i>Per le voci Google serve la chiave GEMINI_API_KEY.</i></p>'}`;
  }).catch(() => { div.innerHTML = '<h3>La voce di Morgana</h3><p>Non riesco a caricare le voci.</p>'; });
  div.addEventListener('click', async (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.prova) {
      const [motore, voce] = b.dataset.prova.split('|');
      b.textContent = '…';
      const r = await post('/api/prova_voce', { motore, voce }).catch(() => ({}));
      b.textContent = '▶';
      zittisci();
      if (r.audio) { coda.push({ url: r.audio, testo: '' }); prossimoAudio(); }
      if (motore !== 'edge' && r.scelta_rispettata === false) {
        aggiungiMessaggio('notifica', motore === 'libreria'
          ? 'Non riesco a scaricare la prova di questa voce adesso: riprova tra poco.'
          : motore === 'eleven'
          ? 'ElevenLabs adesso non risponde (crediti del mese finiti, chiave da sistemare o niente internet): hai sentito la mia voce di prima.'
          : motore === 'locale'
          ? 'La voce sul tuo PC non è ancora pronta: riprova tra mezzo minuto.'
          : r.audio ? 'La voce Google adesso non risponde (forse è finita la quota di oggi): hai sentito la sua copia sul tuo PC.'
            : 'La voce Google adesso non risponde (forse è finita la quota di oggi): riprova domani.', { categoria: 'sistema' });
      }
    }
    if (b.dataset.usa) {
      const [motore, voce] = b.dataset.usa.split('|');
      if (motore === 'libreria') {  // una voce italiana della libreria: si aggiunge all'account e si usa
        b.textContent = '…';
        const r = await post('/api/voce_libreria', { voce }).catch(() => ({ messaggio: 'ElevenLabs non risponde: riprova tra poco.' }));
        aggiungiMessaggio('notifica', r.messaggio, { categoria: r.ok ? 'suggerimento' : 'sistema' });
      } else {
        await post('/api/voce_morgana', { motore, voce }).catch(() => {});
      }
      div.replaceWith(sceltaVoce());
    }
    if (b.dataset.copia) {
      b.textContent = '…';
      const r = await post('/api/copia_voce', { voce: b.dataset.copia }).catch(() => ({ messaggio: 'Non sono riuscita a copiare la voce.' }));
      aggiungiMessaggio('notifica', r.messaggio, { categoria: r.ok ? 'suggerimento' : 'sistema' });
      div.replaceWith(sceltaVoce());
    }
  });
  return div;
}

async function apriVoci() {
  const box = document.createElement('div'); box.className = 'voci';
  const riconoscimento = document.createElement('div');
  box.append(sceltaVoce(), riconoscimento);
  apriPannello('🗣️ Voce e riconoscimento', box);
  config = await get('/api/stato').catch(() => config);
  if (!config.riconoscimento_voce) {
    riconoscimento.innerHTML = '<h3>Chi può parlarle</h3><p>Il riconoscimento delle voci non è installato. Riapri <b>installa.bat</b> (vedi GUIDA): il resto di Morgana funziona comunque.</p>';
    return;
  }
  const profili = config.voci_registrate.map((v) => `<div class="profilo"><span>🎙️ <b>${esc(v.nome)}</b> · ${esc(v.livello)}</span><button class="icona" data-elimina="${esc(v.nome)}" title="Elimina">🗑️</button></div>`).join('');
  riconoscimento.innerHTML = `
    <h3>Chi può parlarle</h3>
    <p>Registra le voci delle persone di casa. <b>Il proprietario</b> può fare tutto, <b>fidato</b> anche memoria, promemoria e 3D, <b>ospite</b> solo chiacchiere, meteo, notizie, mappe e immagini. Chi non è riconosciuto viene trattato come ospite. Registra per prima la tua voce come proprietario.</p>
    ${profili || '<p><i>Nessuna voce registrata: per ora chiunque parli è trattato come proprietario.</i></p>'}
    <h3>Nuova voce</h3>
    <div class="riga"><input id="voce-nome" placeholder="Nome (es. ${esc(config.nome_utente)})"><select id="voce-livello"><option value="proprietario">Proprietario</option><option value="fidato">Fidato</option><option value="ospite" selected>Ospite</option></select></div>
    <p>Premi «Registra» e leggi ad alta voce le 3 frasi, una alla volta, con la tua voce normale e alla solita distanza dal microfono.</p>
    <div class="frase" id="voce-frase">${esc(FRASI_VOCE[0])}</div>
    <div class="riga"><button class="primario" id="voce-registra">🎙️ Registra</button><span id="voce-esito"></span></div>`;
  box.querySelectorAll('[data-elimina]').forEach((b) => b.onclick = async () => {
    await fetch('/api/voci/' + encodeURIComponent(b.dataset.elimina), { method: 'DELETE' }); apriVoci();
  });
  // 🛡️ chi può fare cosa: qui si vede, si cambia dall'app del telefono (chi è al PC non se lo dà da solo)
  get('/api/permessi').then((p) => {
    const tabella = document.createElement('div'); tabella.className = 'permessi-pc';
    const cat = Object.entries(p.categorie);
    tabella.innerHTML = `<h3>🛡️ Cosa può fare ognuno</h3>
      <table class="tabella"><tr><th></th>${cat.map(([, n]) => `<th>${esc(n)}</th>`).join('')}</tr>
      ${p.persone.map((x) => `<tr><td><b>${esc(x.nome)}</b><br><small>${esc(x.livello)}${x.personalizzati ? ' · su misura' : ''}</small></td>${cat.map(([c]) => `<td>${x.permessi[c] ? '✅' : '—'}</td>`).join('')}</tr>`).join('')}</table>
      <p class="nota">Si cambiano dall'app di Morgana sul telefono: scorciatoia <b>🛡️ Permessi</b>. Dal PC no, così chi è davanti al computer non può darsi permessi da solo.</p>`;
    riconoscimento.prepend(tabella);
  }).catch(() => {});
  $('#voce-registra').onclick = async () => {
    const nome = $('#voce-nome').value.trim(), esito = $('#voce-esito');
    if (!nome) { esito.textContent = 'Scrivi prima il nome.'; return; }
    $('#voce-registra').disabled = true;
    if (orecchioPc) {
      // nell'app la voce si registra dal microfono del PC, lo stesso con cui Morgana ascolta: riconoscimento più sicuro
      const mostra = (n) => { $('#voce-frase').textContent = FRASI_VOCE[Math.min(n, FRASI_VOCE.length - 1)]; esito.textContent = `Leggi ad alta voce la frase ${Math.min(n + 1, 3)} di 3…`; };
      mostra(0);
      const segui = setInterval(() => get('/api/voci_pc').then((s) => { if (s.attiva) mostra(s.sentite); }).catch(() => {}), 400);
      try {
        const r = await post('/api/voci_pc', { nome, livello: $('#voce-livello').value });
        esito.textContent = r.messaggio || r.errore;
        if (r.ok) setTimeout(apriVoci, 1500);
      } catch (e) { esito.textContent = 'Registrazione non riuscita: ' + e.message; }
      clearInterval(segui);
      $('#voce-registra').disabled = false;
      return;
    }
    const campioni = [];
    try {
      for (let i = 0; i < FRASI_VOCE.length; i++) {
        $('#voce-frase').textContent = FRASI_VOCE[i];
        esito.textContent = `Leggi la frase ${i + 1} di 3…`;
        campioni.push(await mic.registraPer(5));
      }
      esito.textContent = 'Analizzo la voce…';
      const fd = new FormData(); fd.append('nome', nome); fd.append('livello', $('#voce-livello').value);
      campioni.forEach((c, i) => fd.append('campioni', c, `campione${i}.wav`));
      const r = await post('/api/voci', fd);
      esito.textContent = r.messaggio || r.errore;
      if (r.ok) setTimeout(apriVoci, 1500);
    } catch (e) { esito.textContent = 'Microfono non disponibile: ' + e.message; }
    $('#voce-registra').disabled = false;
  };
}

// ---------------------------------------------------------------- microfono
function codificaWav(blocchi, frequenza) {
  const totale = blocchi.reduce((n, b) => n + b.length, 0);
  const tutti = new Float32Array(totale); let pos = 0;
  for (const b of blocchi) { tutti.set(b, pos); pos += b.length; }
  const rapporto = frequenza / 16000, lunghezza = Math.floor(totale / rapporto);
  const pcm = new Int16Array(lunghezza);
  for (let i = 0; i < lunghezza; i++) {
    const inizio = Math.floor(i * rapporto), fine = Math.min(totale, Math.floor((i + 1) * rapporto));
    let somma = 0; for (let j = inizio; j < fine; j++) somma += tutti[j];
    const v = Math.max(-1, Math.min(1, somma / Math.max(1, fine - inizio)));
    pcm[i] = v < 0 ? v * 0x8000 : v * 0x7fff;
  }
  const buf = new ArrayBuffer(44 + pcm.length * 2), dv = new DataView(buf);
  const scrivi = (o, s) => { for (let i = 0; i < s.length; i++) dv.setUint8(o + i, s.charCodeAt(i)); };
  scrivi(0, 'RIFF'); dv.setUint32(4, 36 + pcm.length * 2, true); scrivi(8, 'WAVE'); scrivi(12, 'fmt ');
  dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true); dv.setUint32(24, 16000, true);
  dv.setUint32(28, 32000, true); dv.setUint16(32, 2, true); dv.setUint16(34, 16, true); scrivi(36, 'data');
  dv.setUint32(40, pcm.length * 2, true);
  new Int16Array(buf, 44).set(pcm);
  return new Blob([buf], { type: 'audio/wav' });
}

const mic = {
  stream: null, ctx: null, freq: 48000, attivo: false, inPausa: false, registrando: false,
  blocchi: [], prima: [], silenzio: 0, durata: 0, attesa: 0, rumore: 0.008, livello: 0, modalita: 'manuale', cattura: null,
  async apri() {
    if (this.stream) { if (this.ctx.state === 'suspended') await this.ctx.resume(); return; }
    // il filtro anti-rumore del browser deforma la voce e peggiora la trascrizione: lo lasciamo spento
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: false, autoGainControl: true } });
    // a 16 kHz (la frequenza della trascrizione) il browser converte l'audio con la qualità migliore
    try { this.ctx = new AudioContext({ sampleRate: 16000 }); } catch { this.ctx = new AudioContext(); }
    this.freq = this.ctx.sampleRate;
    const sorgente = this.ctx.createMediaStreamSource(this.stream);
    const nodo = this.ctx.createScriptProcessor(2048, 1, 1);
    const muto = this.ctx.createGain(); muto.gain.value = 0;
    sorgente.connect(nodo); nodo.connect(muto); muto.connect(this.ctx.destination);
    nodo.onaudioprocess = (e) => this.campione(e.inputBuffer.getChannelData(0));
  },
  campione(dati) {
    const copia = new Float32Array(dati);
    let somma = 0; for (const v of copia) somma += v * v;
    const rms = Math.sqrt(somma / copia.length), dur = copia.length / this.freq;
    this.livello = rms;
    if (this.cattura) { this.cattura.blocchi.push(copia); if (performance.now() >= this.cattura.fine) { const c = this.cattura; this.cattura = null; c.fatto(codificaWav(c.blocchi, this.freq)); } return; }
    if (!this.attivo || this.inPausa) { this.registrando = false; return; }
    const soglia = Math.max(0.01, this.rumore * 2.5);
    if (!this.registrando) {
      // teniamo gli ultimi 0,6 secondi: così l'inizio della frase ("Mor-gana") non viene tagliato
      this.prima.push(copia);
      while (this.prima.length * dur > 0.6) this.prima.shift();
      this.rumore = this.rumore * 0.95 + rms * 0.05;
      if (rms > soglia) { this.registrando = true; this.blocchi = [...this.prima]; this.silenzio = 0; this.durata = 0; }
      else if (this.modalita === 'manuale' && (this.attesa += dur) > 8) this.ferma();
    } else {
      this.blocchi.push(copia); this.durata += dur;
      // mentre parli la soglia è più bassa, per non tagliare le parole dette piano o le pause brevi
      this.silenzio = rms < soglia * 0.7 ? this.silenzio + dur : 0;
      if (this.silenzio > 1.3 || this.durata > 20) this.fineFrase();
    }
  },
  fineFrase() {
    const blocchi = this.blocchi, durata = this.durata;
    this.registrando = false; this.blocchi = [];
    if (durata < 0.6) return;
    if (this.modalita === 'manuale') this.ferma();
    inviaVoce(codificaWav(blocchi, this.freq));
  },
  async avvia(modalita) {
    await this.apri();
    this.modalita = modalita; this.attivo = true; this.attesa = 0; this.registrando = false;
    if (modalita === 'continua') statoDiRiposo(); else impostaStato('ascolto');
  },
  ferma() { this.attivo = false; this.registrando = false; if (stato === 'ascolto' || stato === 'attesa') impostaStato('riposo'); },
  async registraPer(secondi) {
    await this.apri();
    return new Promise((fatto) => { this.cattura = { blocchi: [], fine: performance.now() + secondi * 1000, fatto }; });
  },
};

function moduloVoce(wav, modalita, soloControllo = false) {
  const fd = new FormData();
  fd.append('audio', wav, 'voce.wav');
  fd.append('modalita', modalita);
  fd.append('voce_attiva', voceAttiva ? 'si' : 'no');
  fd.append('solo_controllo', soloControllo ? 'si' : 'no');
  return fd;
}

async function inviaVoce(wav) {
  let modalita = !continuo ? 'manuale' : inConversazione() ? 'conversazione' : 'continua';
  mic.inPausa = true;  // niente nuove registrazioni mentre elaboro questa frase
  try {
    if (modalita === 'continua') {
      // 1) controllo veloce sul PC: mi hanno chiamata?
      const c = await post('/api/voce', moduloVoce(wav, 'continua', true));
      if (c.ignorato) { statoDiRiposo(); return; }
      if (c.errore) { aggiungiMessaggio('notifica', c.errore, { categoria: 'sistema' }); statoDiRiposo(); return; }
      zittisci();
      if (c.attivata) {  // ha detto solo "Morgana": rispondo subito e ascolto
        aggiungiMessaggio('morgana', c.testo);
        fineParlatoTs = Date.now();
        if (voceAttiva && (c.audio_parti?.length || c.audio)) accodaParti(c); else impostaStato('ascolto');
        return;
      }
      modalita = 'conversazione';  // "Morgana, che tempo fa?": ora la frase si elabora per intero
    }
    impostaStato('pensa');
    const r = await post('/api/voce', moduloVoce(wav, modalita));
    if (r.ignorato) { statoDiRiposo(); return; }
    if (r.errore) { aggiungiMessaggio('notifica', r.errore, { categoria: 'sistema' }); statoDiRiposo(); return; }
    zittisci();
    if (r.attivata) { aggiungiMessaggio('morgana', r.testo); fineParlatoTs = Date.now(); accodaParti(r); return; }
    const nome = r.parlante && r.parlante !== config.nome_utente ? `🎙️ ${r.parlante}` : '🎙️ Tu';
    aggiungiMessaggio('utente', r.trascrizione, { parlante: nome });
    gestisciRisposta(r, r.trascrizione);
  } catch (e) { registra(`voce: ${e.message}`); statoDiRiposo(); }
  finally { if (stato !== 'parla') mic.inPausa = false; }
}

// riserva: riconoscimento vocale del browser se manca la chiave Groq
let riconoscitore = null;
function ascoltoBrowser() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) { aggiungiMessaggio('notifica', 'Per parlarmi a voce serve la chiave GROQ_API_KEY nel file impostazioni.txt (vedi GUIDA).', { categoria: 'sistema' }); return; }
  riconoscitore?.abort();
  riconoscitore = new SR(); riconoscitore.lang = 'it-IT'; riconoscitore.continuous = continuo; riconoscitore.interimResults = false;
  riconoscitore.onresult = (e) => {
    const t = e.results[e.results.length - 1][0].transcript;
    if (continuo && !/morgan/i.test(t) && Date.now() - ultimoScambio > 25000) return;
    invia(t.replace(/^\W*(ehi|ok|ciao)?\W*morgana\W*/i, '') || t);
  };
  riconoscitore.onend = () => { if (continuo) { try { riconoscitore.start(); } catch { /* già attivo */ } } else statoDiRiposo(); };
  riconoscitore.start(); impostaStato('ascolto');
}

$('#btn-mic').onclick = async () => {
  preparaAnalizzatore(); zittisci();
  if (orecchioPc) {  // il PC ascolta subito, senza bisogno di dire «Morgana»
    post('/api/ascolta_ora', {}).catch(() => {});
    fineParlatoTs = Date.now(); impostaStato('ascolto');
    return;
  }
  if (!config.ascolto_server) { ascoltoBrowser(); return; }
  if (continuo) { fineParlatoTs = Date.now(); statoDiRiposo(); return; }  // ascolta subito, senza dire il nome
  if (mic.attivo) { mic.ferma(); return; }
  try { await mic.avvia('manuale'); }
  catch (e) { registra(`microfono: ${e.message}`); aggiungiMessaggio('notifica', 'Non riesco ad accedere al microfono. Controlla che sia collegato e di aver premuto «Consenti».', { categoria: 'sistema' }); }
};

async function impostaContinuo(attivo, avvisa = true) {
  continuo = attivo;
  salva('continuo', attivo ? 'si' : 'no');
  $('#btn-continuo').classList.toggle('attivo', attivo);
  if (orecchioPc) {
    await post('/api/ascolto', { attivo }).catch(() => {});
    statoDiRiposo();
    if (avvisa) aggiungiMessaggio('notifica', attivo ? 'Ascolto sempre attivo: chiamami dicendo «Morgana» o «Apriti Morgana», anche con la finestra chiusa.' : 'Non ti ascolto più finché non riaccendi l\'ascolto.', { categoria: 'suggerimento' });
    return;
  }
  if (!config.ascolto_server) { if (attivo) ascoltoBrowser(); else { riconoscitore?.abort(); statoDiRiposo(); } return; }
  if (!attivo) { mic.ferma(); statoDiRiposo(); return; }
  try {
    await mic.avvia('continua');
    registra('microfono attivo: ascolto sempre attivo');
    if (avvisa) aggiungiMessaggio('notifica', `Ascolto sempre attivo: chiamami dicendo «${config.parola || 'Morgana'}». Dopo che ti ho risposto, per qualche secondo puoi parlarmi anche senza chiamarmi.`, { categoria: 'suggerimento' });
  } catch (e) {
    registra(`microfono non disponibile: ${e.message}`);
    continuo = false; $('#btn-continuo').classList.remove('attivo'); statoDiRiposo();
    aggiungiMessaggio('notifica', 'Non riesco ad accedere al microfono: controlla che sia collegato.', { categoria: 'sistema' });
  }
}
$('#btn-continuo').onclick = () => { preparaAnalizzatore(); impostaContinuo(!continuo); };

function aggiornaBottoneVoce() { $('#btn-voce').classList.toggle('attivo', voceAttiva); $('#btn-voce span').textContent = voceAttiva ? '🔊' : '🔇'; }
$('#btn-voce').onclick = () => { voceAttiva = !voceAttiva; salva('voce', voceAttiva ? 'si' : 'no'); if (!voceAttiva) zittisci(); aggiornaBottoneVoce(); };
$('#btn-mappa').onclick = () => apriMappa();
$('#btn-sistema').onclick = apriSistema;
$('#btn-occhio').onclick = () => apriSorveglianze();
$('#btn-telefono').onclick = () => apriTelefonoPush();
$('#btn-ologramma').onclick = () => apriOlogramma();
$('#btn-migliorie').onclick = () => suMisura.apri();
$('#btn-agenda').onclick = () => apriAgenda();
$('#btn-trading').onclick = () => apriTrading();
// i pulsanti possono andare su due o tre righe (finestra stretta): il pannello resta sopra di loro
new ResizeObserver(() => document.documentElement.style.setProperty('--altezza-comandi', `${$('#comandi').offsetHeight}px`))
  .observe($('#comandi'));
$('#btn-spese').onclick = () => apriSpese();
if (!VISORE) {  // i timer in corso, come anelli che si consumano (anelli.js): si guardano anche a ogni messaggio nuovo
  const timer = anelli($('#centro'), { get });
  let poi = 0;
  new MutationObserver(() => { clearTimeout(poi); poi = setTimeout(timer.aggiorna, 700); }).observe($('#messaggi'), { childList: true });
}
$('#btn-casa').onclick = () => apriCasa();
$('#btn-focus').onclick = () => apriConcentrazione();
$('#btn-diario').onclick = () => apriDiario();
$('#btn-giochi').onclick = () => apriGiochi();
// (la voce e il tutorial si aprono dalla cima delle Impostazioni, o a voce)
$('#btn-impostazioni').onclick = () => apriImpostazioni();
$('#btn-pulisci').onclick = () => { messaggi.replaceChildren(); };
$('#btn-testo').onclick = () => { const g = document.body.classList.toggle('testo-grande'); salva('testo-grande', g ? 'si' : 'no'); };
if (leggi('testo-grande') === 'si') document.body.classList.add('testo-grande');

// ---------------------------------------------------------------- la chat: visibile o nascosta
// La chat si può mostrare o nascondere. Nascosta: Morgana ha tutto il
// centro, le risposte si leggono nei sottotitoli e la riga per scrivere scende in basso, sopra i tasti.
// La scelta resta (anche dopo un riavvio) ed è la stessa a voce: «nascondi la chat», «mostra la chat».
// `ricorda` no: si fa da parte solo per un po', perché accanto si è aperto il riquadro di un social e lo spazio è poco.
let chatDaParte = false, chatTenuta = false;
let laGrande = null;   // la schermata grande di F11 (grande.js): finché è accesa la chat la tiene lei
function stringiChat(si) {
  if (laGrande?.acceso()) return;
  if (!si) chatTenuta = false;
  if (si && !chatDaParte && !chatTenuta && !document.body.classList.contains('senza-chat')) { chatDaParte = true; mostraChatUI(false, false); }
  else if (!si && chatDaParte) { chatDaParte = false; mostraChatUI(true, false); }
}
function mostraChatUI(visibile, ricorda = true) {
  if (VISORE) return;
  if (ricorda) { chatDaParte = false; chatTenuta = visibile; }  // l'ha voluta lui: resta così
  const prima = !document.body.classList.contains('senza-chat');
  document.body.classList.toggle('senza-chat', !visibile);
  if (ricorda) salva('chat', visibile ? 'si' : 'no');
  const modulo = $('#modulo'), chip = $('#allegato-chip');
  (visibile ? $('#chat') : $('#centro')).append(chip, modulo);
  if (visibile && !prima) { scorriGiu(); $('#chat').classList.remove('rientra'); void $('#chat').offsetWidth; $('#chat').classList.add('rientra'); }
  if (!visibile) $('#sotto-azioni').replaceChildren();
}
function cambiaChat(visibile) {
  mostraChatUI(visibile);
  post('/api/interfaccia', { chat: visibile }).then((r) => { interfaccia = { ...interfaccia, ...(r.impostazioni || {}) }; }).catch(() => {});
}
$('#btn-chat-via').onclick = () => cambiaChat(false);
$('#btn-chat').onclick = () => { cambiaChat(true); input.focus(); };
mostraChatUI(leggi('chat') !== 'no');  // subito com'era, prima ancora di sentire il programma

// ---------------------------------------------------------------- aspetto: tema, sfera o ologramma, tasti visibili
let interfaccia = { tema: leggi('tema') || 'ametista', forma: 'sfera', avatar: '', tasti_nascosti: [] };
let avatar = null, avatarId = '', avatarModulo = '', pannelloImpostazioni = false;
// i pezzi che Morgana ha aggiunto alla sua finestra (il Visore e l'HUD restano essenziali)
const schedeMigliorie = (attiva) => {  // il pannello 🧩: cosa ha imparato, i pezzi della finestra, le funzioni sveglie e a riposo
  const nav = document.createElement('nav'); nav.className = 'mg-schede';
  for (const [quale, testo, apri] of [['capacita', '🧬 Cosa ho imparato', () => suMisura.apri()], ...(laDaSola.ciSono() ? [['da_sola', '⚡ Da sola', () => laDaSola.apri()]] : []),
    ['finestra', '🧩 La mia finestra', () => pezziNuovi.apri()],
    ...(iSocial.acceso() && !leFunzioni.dorme('social') ? [['social', '📣 Social', () => apriSocial()]] : []),
    ...(leFunzioni?.ciSono() ? [['funzioni', '🗂 Le mie funzioni', () => leFunzioni.apri()]] : [])]) {
    const b = document.createElement('button'); b.type = 'button'; b.textContent = testo; b.onclick = apri;
    if (quale === attiva) b.setAttribute('aria-current', 'page');
    nav.append(b);
  }
  return nav;
};
const pezziNuovi = VISORE ? null : migliorie({ centro: $('#centro'), apriPannello, pannelloAperto: () => !$('#pannello').hidden, get, post, schede: schedeMigliorie });
// le funzioni che ha imparato da sola per chi la usa, e i loro risultati
const suMisura = capacita({ rispondi: rispondiDomanda, apriPannello, pannelloAperto: () => !$('#pannello').hidden, get, post, schede: schedeMigliorie, invia, inHtml: schedaInHtml, urlSicuro,
  avvisa: (t) => aggiungiMessaggio('notifica', t), scegliFile: () => $('#file').click(),
  prepara: (t) => { cambiaChat(true); input.value = t; adattaInput(); input.focus(); }, regala: (id) => iRegali.prepara(id) });
// una funzione imparata da mandare a un amico, o ricevuta (morgana/regalo.py)
const iRegali = regali({ apriPannello, chiudiPannello, post, avvisa: (t) => aggiungiMessaggio('notifica', t) });
// quello che fa da sola: a un'ora, quando arriva qualcosa, o dopo averlo visto fare (morgana/da_sola.py)
const laDaSola = daSola({ apriPannello, pannelloAperto: () => !$('#pannello').hidden, get, post, schede: schedeMigliorie });
// i giochi regalati e gli sconti (morgana/offerte.py), i post e le novità dei social (morgana/social.py)
// la barra dei social sul bordo della finestra, col riquadro accanto (morgana/lato.py)
const ilLato = VISORE ? null : lato({ get, post, nellaFinestra: MODO_APP, stringi: stringiChat, usata: () => leFunzioni.usata('social') });
const leOfferte = offerte({ apriPannello, pannelloAperto: () => !$('#pannello').hidden, get, post, schede: (q) => schedeGiochi(q), diLato: ilLato });
const iSocial = social({ apriPannello, pannelloAperto: () => !$('#pannello').hidden, get, post, schede: schedeMigliorie, diLato: ilLato, apriMontaggio: () => apriRegia() });
// il primo incontro con chi la installa (morgana/conoscersi.py)
const presentazioni = primoIncontro({ apriPannello, chiudiPannello, allaChiusura: (f) => { pulisciPannello = f; }, get,
  post: async (dove, dati) => { const r = await post(dove, dati); if (r.nome) config.nome_utente = r.nome; return r; }, avvisa: (t) => aggiungiMessaggio('morgana', t) });
// F11: a tutto schermo, con le copertine dei giochi e i tasti grandi, da usare con le frecce o il controller
laGrande = VISORE ? null : grande({ get, post, nellaFinestra: MODO_APP, nome: () => config.nome_utente, apriGiochi, pannelloAperto: () => !$('#pannello').hidden, chiudiPannello,
  chat: { visibile: () => !document.body.classList.contains('senza-chat'), mostra: (si) => mostraChatUI(si, false) },
  dopo: () => requestAnimationFrame(() => dispatchEvent(new Event('resize'))) });
window.laGrande = laGrande;
// quelle che usa restano sveglie, le altre riposano (morgana/funzioni.py)
const leFunzioni = funzioni({ apriPannello, pannelloAperto: () => !$('#pannello').hidden, get, post, schede: schedeMigliorie, avvisa: (t) => aggiungiMessaggio('notifica', t) });

function applicaInterfaccia(imp, infoAvatar) {
  interfaccia = { ...interfaccia, ...(imp || {}) };
  colTema = applicaTema(interfaccia.tema); salva('tema', interfaccia.tema); pezziNuovi?.colori(); figuraHud?.colori();
  const nascosti = new Set([...(interfaccia.tasti_nascosti || []), ...(interfaccia.a_riposo || [])]);  // tolti da lui, o di funzioni che dormono
  for (const b of document.querySelectorAll('#comandi > button')) b.hidden = nascosti.has(b.id);
  if (typeof interfaccia.chat === 'boolean' && !chatDaParte && !laGrande?.acceso()) mostraChatUI(interfaccia.chat);
  laGrande?.tasti();
  impostaForma(interfaccia.forma, infoAvatar);
}
async function caricaInterfaccia() {
  try { const d = await get('/api/interfaccia'); applicaInterfaccia(d.impostazioni, d.avatar); return d; } catch { return null; }
}

// La figura viva fa la faccia giusta: dalle parole di chi le parla e dalla sua risposta (umori.js). Ferma da un pezzo, si
// appisola; si sveglia appena qualcuno le parla
const provaGesto = (k) => { ultimoGesto = ultimaCosa = Date.now(); dorme = false; avatar?.gesto?.(k); };   // dai bottoni delle impostazioni
let vivaNonVa = false, ultimeParole = '', ultimaCosa = Date.now(), dorme = false, ultimoGesto = 0;
function reagisci(tipo, testo, categoria) {
  ultimaCosa = Date.now();
  if (dorme) { dorme = false; avatar?.sentimento?.('sorpresa', 1.4); }
  if (tipo === 'utente') { ultimeParole = testo; const u = umoreSubito(testo); if (u) avatar?.sentimento?.(u.nome, u.secondi); return; }
  const u = tipo === 'morgana' ? umore(ultimeParole, testo) : categoria === 'promemoria' ? { nome: 'sorpresa', secondi: 3 } : null;
  if (tipo === 'morgana') ultimeParole = '';
  if (tipo === 'morgana' && Date.now() - ultimoGesto < 3000) return;   // sta facendo il gesto chiesto: «Complici, eh?» non le cambia la faccia
  if (u) avatar?.sentimento?.(u.nome, u.secondi);
}
setInterval(() => {
  if (!avatar?.sentimento || !avatarVisibile || !['attesa', 'riposo'].includes(stato)) { if (stato !== 'attesa' && stato !== 'riposo') ultimaCosa = Date.now(); return; }
  if (Date.now() - ultimaCosa > 7 * 60 * 1000) { dorme = true; avatar.sentimento('assonnata', 30); }
}, 20000);
// i suoni della voce, per la forma della bocca: aperta sulle «a», tonda sulle «o» e le «u», stretta sulle «s» e le «i»
function frequenzeVoce() {
  if (stato !== 'parla' || !spettro) return null;
  const media = (a, b) => { let s = 0; for (let i = a; i <= b; i++) s += spettro[i]; return s / (b - a + 1) / 255; };
  const bassi = media(1, 3), medi = media(4, 12), alti = media(14, 42);
  return bassi + medi + alti > 0.02 ? { bassi: bassi * 0.8, medi, alti: alti * 1.5 } : null;
}

// Il corpo olografico (i disegni in web/volto) prende il posto della sfera (se la scheda video della finestra non ce la
// fa, resta la sfera)
async function impostaForma(forma, info) {
  // «viva» = il disegno a strati (avatar_vivo.js); «ologramma» = il disegno intero (avatar2d.js); «3d» = il modello .vrm
  // dell'utente (avatar_vrm.js), se c'è
  const vrm = forma === '3d' && !!info?.vrm, viva = forma === 'viva' && !!info?.viva && !vivaNonVa;
  const voluto = ['viva', 'ologramma', '3d'].includes(forma) && (!!info?.fronte || vrm) && !VISORE && !!window.WebGLRenderingContext;
  if (!voluto) { avatarVisibile = false; $('#morgana').classList.remove('con-avatar'); $('#avatar3d').hidden = true; return; }
  $('#morgana').classList.add('con-avatar'); $('#avatar3d').hidden = false; avatarVisibile = true;
  // il modello 3D: di solito solo il volto al centro; con un pannello aperto esce intero e si mette di lato
  $('#morgana').classList.toggle('vrm', vrm || viva); $('#centro').classList.toggle('con-vrm', vrm || viva); $('#morgana').classList.toggle('viva', viva);
  const modulo = viva ? '/static/avatar_vivo.js' : vrm ? '/static/avatar_vrm.js' : '/static/avatar2d.js';
  const chiave = `${modulo}|${info.fronte}|${info.schiena}|${vrm ? info.vrm.url : ''}`;  // si ricarica solo se cambia qualcosa
  if (avatarId === chiave) return;
  avatarId = chiave;
  try {
    if (avatar && avatarModulo !== modulo) {  // da disegno a 3D o viceversa: una tela nuova
      avatar.distruggi(); avatar = null;
      const vecchia = $('#avatar3d'), nuova = vecchia.cloneNode(false);
      vecchia.replaceWith(nuova);
    }
    if (!avatar) {
      const { avviaAvatar } = await import(modulo);
      avatar = await avviaAvatar($('#avatar3d'), { leggi: () => ({ stato, livello: orb.liscio, colori: colTema.avatar(stato), voce: frequenzeVoce() }), inizio: leggi('inquadratura', '') === 'mezzo' ? 'mezzo' : 'intera' });
      avatarModulo = modulo;
    }
    await avatar.carica(info);
    if (viva) caricaUmori();
    avatar.regola?.({ azzera: true });   // sempre al suo posto: si muove da sola, non con il mouse
    try { localStorage.removeItem('regola_avatar'); } catch { /* niente */ }
    avatar.presenta?.(!$('#pannello').hidden);   // dove l'avevi messa e quanto grande
  } catch (e) {
    registra(`ologramma non caricato: ${e.message}`);
    if (viva) { vivaNonVa = true; avatarId = ''; impostaForma('ologramma', info); return; }   // questa scheda video non ce la fa: il disegno intero
    avatarId = ''; avatarVisibile = false; $('#morgana').classList.remove('con-avatar'); $('#avatar3d').hidden = true;
  }
}

// ⚙️ Impostazioni: i 10 temi, sfera o ologramma (il volto è fisso), i tasti da vedere, chi sei
async function apriImpostazioni() {
  const d = await get('/api/interfaccia').catch(() => null);
  if (!d) return;
  const imp = d.impostazioni, box = document.createElement('div'); box.className = 'impostazioni';
  const esa = (c) => `rgb(${c.join(',')})`;
  const temi = Object.entries(TEMI).map(([id, t]) => `<button type="button" class="imp-tema${id === imp.tema ? ' scelto' : ''}" data-tema="${id}">
      <span class="campione" style="background:linear-gradient(135deg, ${t.fondi[0]} 0%, ${esa(t.primario)} 40%, ${esa(t.rosa)} 72%, ${esa(t.accento)} 100%)"></span>${esc(t.nome)}</button>`).join('');
  const dorme = (id) => (imp.a_riposo || []).includes(id);  // i tasti delle funzioni che non ha non si elencano: tornano con la loro funzione
  const tasti = Object.entries(d.tasti).filter(([id]) => !dorme(id)).map(([id, nome]) => `<label><input type="checkbox" data-tasto="${id}" ${imp.tasti_nascosti.includes(id) ? '' : 'checked'}> ${esc(nome)}</label>`).join('');
  box.innerHTML = `
    <section class="imp-principali">
      <button type="button" id="imp-apri-voce"><span>🗣️</span><b>La mia voce</b><small>scegli come parlo e chi può darmi ordini</small></button>
      <button type="button" id="imp-apri-tutorial"><span>❓</span><b>Tutorial</b><small>cosa so fare, le chiavi e il codice del PC</small></button>
      <button type="button" id="imp-apri-scene"><span>🧩</span><b>Scene</b><small>più cose con una parola, o da sole quando apri un gioco</small></button>
    </section>
    <section id="imp-agg" hidden></section>
    <section><h3>🎨 Tema</h3><div class="imp-temi">${temi}</div><p class="nota">Puoi anche dirmelo: «Morgana, metti il tema smeraldo».</p></section>
    <section id="imp-carattere" hidden></section>
    <section><h3>✨ Il mio aspetto</h3>
      <div class="imp-forma">${d.avatar?.viva ? `<button type="button" data-forma="viva" class="${imp.forma === 'viva' ? 'scelto' : ''}">💜 Viva</button>` : ''}<button type="button" data-forma="ologramma" class="${imp.forma === 'ologramma' ? 'scelto' : ''}">🛸 Ologramma</button>${d.avatar?.vrm ? `<button type="button" data-forma="3d" class="${imp.forma === '3d' ? 'scelto' : ''}">🧊 3D</button>` : ''}<button type="button" data-forma="sfera" class="${imp.forma === 'sfera' ? 'scelto' : ''}">🔮 Sfera</button></div>
      ${d.avatar?.fronte ? `<div class="imp-avatar"><div class="imp-av scelto"><img src="${esc(d.avatar.fronte)}" alt=""><b>Morgana</b></div></div>` : ''}
      <p class="nota">🔒 Il mio volto e il mio corpo sono fissi: sono i disegni nella cartella <b>web\\volto</b> di Morgana. Io non li posso cambiare (nemmeno se me lo chiedi): li cambi solo tu, a mano, sostituendo quei file. Il tema cambia solo la luce intorno a me. Posso però muovermi: «girati», «fai un inchino», «balla», «annuisci», «fai un giro»…</p>
      ${imp.forma === 'viva' ? '<div class="imp-facce" id="imp-facce"></div><p class="nota">Toccane una e guardami, oppure dimmelo: «fai la faccia furba», «fammi la linguaccia», «fammi un cuore con le mani». Di solito però vengono da sole, da quello che ci diciamo. Se mi preferisci a mezzo busto: «a mezzo busto»; per rivedermi tutta: «figura intera».</p>' : ''}
      <p class="nota">🧊 ${d.avatar?.vrm ? `In 3D uso il modello <b>${esc(d.avatar.vrm.nome)}.vrm</b> che hai fatto con VRoid Studio.` : 'Per un 3D vero, con braccia e mani: crea il mio corpo con <b>VRoid Studio</b> (gratis su Steam), esportalo come <b>VRM</b> e salvalo nella cartella <b>web\\volto</b> con il nome <b>morgana.vrm</b>: appena lo trovo mi mostro in 3D.'}</p></section>
    <section><h3>💬 Chat</h3>
      <div class="imp-forma"><button type="button" data-chat="si" class="${imp.chat !== false ? 'scelto' : ''}">💬 Visibile</button><button type="button" data-chat="no" class="${imp.chat === false ? 'scelto' : ''}">🫥 Nascosta</button></div>
      <p class="nota">Nascosta: le mie risposte le leggi nei sottotitoli sotto di me, e per scrivermi resta la riga in basso. Si riapre con 💬 o dicendo «mostra la chat».</p></section>
    <section><h3>⌨️ Tasti in basso</h3><div class="imp-tasti">${tasti}</div><p class="nota">«Parla» e «Impostazioni» restano sempre.</p></section>
    <section><h3>📨 Avvisi di email e WhatsApp</h3>
      <div class="imp-forma" id="imp-arrivi-modo"><button type="button" data-modo="chi">🔔 A voce chi scrive</button><button type="button" data-modo="tutto">🗣️ Anche il testo</button><button type="button" data-modo="silenzio">🤫 Solo scritti</button></div>
      <div class="imp-tasti" style="margin-top:10px"><label><input type="checkbox" id="imp-arrivi-attivi"> Attivi</label><label><input type="checkbox" id="imp-arrivi-whatsapp"> 💬 WhatsApp</label><label><input type="checkbox" id="imp-arrivi-email"> 📧 Email</label><label><input type="checkbox" id="imp-arrivi-telefono"> 📲 Anche sul telefono quando non sei al PC</label></div>
      <p class="nota" id="imp-arrivi-stato">…</p>
      <p class="nota">Li vedo dalle notifiche di Windows: WhatsApp Desktop già le manda. Per le email di <b>Gmail</b>: in Gmail ⚙️ → «Visualizza tutte le impostazioni» → «Notifiche desktop» → «Notifiche nuova posta attive», poi «Consenti» quando il browser lo chiede (Gmail deve restare aperto in una scheda). Anche a voce: «leggimi i messaggi quando arrivano», «avvisami in silenzio».</p></section>
    <section><h3>📞 Quando ti chiamo</h3>
      <div class="imp-forma" id="imp-urg"><button type="button" data-urg="urgenze">🚨 Urgenze e persone scelte</button><button type="button" data-urg="scelti">👤 Solo persone scelte</button><button type="button" data-urg="mai">✍️ Mai, scrivimi</button></div>
      <div class="imp-persone" id="imp-urg-persone"></div>
      <form class="imp-nuovo" id="imp-urg-nuovo"><input type="text" maxlength="40" placeholder="Chi? Il nome come in rubrica" aria-label="Nome della persona"><button>＋ Chiamami se mi cerca</button></form>
      <p class="nota" id="imp-urg-stato">…</p>
      <p class="nota">Se non sei al PC e ti scrivono una cosa urgente ti squilla il telefono; se non rispondi in due minuti ti lascio il messaggio. Mai per pubblicità, gruppi o possibili truffe, al massimo una volta ogni 10 minuti, e di notte solo per chi scegli tu. Anche a voce: «chiamami se mi scrive mamma», «quando mi chiami?».</p></section>
    <section><h3>🌙 Non disturbare</h3>
      <div class="imp-tu"><label><input type="checkbox" id="imp-nd"> Attivo</label><span></span>
        <span>Dalle</span><input type="time" id="imp-nd-da"><span>Alle</span><input type="time" id="imp-nd-a"></div>
      <p class="nota">In quelle ore non parlo da sola: gli avvisi li scrivo in chat. Promemoria e chiamate restano.</p></section>
    <section><h3>💾 Backup</h3><p class="nota" id="imp-backup-stato">…</p>
      <div class="imp-nuovo"><button type="button" id="imp-backup">💾 Fai un backup adesso</button></div>
      <p class="nota">Ogni settimana lo faccio da sola (tengo gli ultimi 5) in Desktop\\Progetti Morgana\\Backup: memoria, impegni, liste, voci e aspetti. Le chiavi dei servizi non ci vanno.</p></section>
    <section><h3>👤 Tu</h3><div class="imp-tu"><span>Città del meteo</span><input type="text" id="imp-citta" maxlength="60" value="${esc(d.utente.citta || '')}"></div>
      <p class="nota">Ti chiamo «${esc(d.utente.nome)}». Per cambiarlo dimmi «chiamami …» oppure scrivi NOME_UTENTE nel file impostazioni.txt.</p>
      <div class="imp-salvato" id="imp-msg"></div></section>`;
  const facce = box.querySelector('#imp-facce');
  if (facce) import('/static/viva_facce.js').then(({ NOMI, GESTI_NOMI }) => {   // le sue espressioni e i suoi gesti, da provare
    const fila = (nomi) => Object.entries(nomi).map(([k, n]) => `<button type="button" data-faccia="${k}">${esc(n)}</button>`).join('');
    facce.innerHTML = `<b>Le mie espressioni</b>${fila(NOMI)}<b>I miei gesti</b>${fila(GESTI_NOMI)}`;
    facce.onclick = (e) => { const k = e.target.closest('[data-faccia]')?.dataset.faccia; if (k) provaGesto(k); };
  }).catch(() => facce.remove());
  const cambia = (dati) => post('/api/interfaccia', dati).then((r) => { applicaInterfaccia(r.impostazioni, r.avatar); apriImpostazioni(); }).catch(() => {});
  box.querySelector('#imp-apri-voce').onclick = () => apriVoci();
  box.querySelector('#imp-apri-tutorial').onclick = () => apriTutorial();
  box.querySelector('#imp-apri-scene').onclick = () => apriScene();
  const zonaCarattere = box.querySelector('#imp-carattere');
  const mostraCarattere = (c) => {  // come parla: uno stile pronto, il modo, la lunghezza, due righe scritte da lui
    const cambiaC = (dati) => post('/api/carattere', dati).then(mostraCarattere).catch(() => {});
    zonaCarattere.hidden = false;
    zonaCarattere.innerHTML = `<h3>🎭 Il mio carattere</h3>
      <div class="imp-stili">${Object.entries(c.stili).map(([k, n]) => `<button type="button" data-stile="${k}" title="Colori e carattere insieme">${esc(n)}</button>`).join('')}</div>
      <div class="imp-modi">${Object.entries(c.modi).map(([k, m]) => `<button type="button" data-modo-c="${k}" class="${k === c.scelto.modo ? 'scelto' : ''}"><b>${esc(m.nome)}</b><small>${esc(m.descrizione)}</small></button>`).join('')}</div>
      <p class="nota">Risposte</p><div class="imp-forma">${Object.entries(c.lunghezze).map(([k, n]) => `<button type="button" data-lunghe="${k}" class="${k === c.scelto.lunghezza ? 'scelto' : ''}">${esc(n)}</button>`).join('')}</div>
      <form class="imp-regole"><input maxlength="300" value="${esc(c.scelto.regole)}" placeholder="Come vuoi che ti parli? Es. chiamami capo, esempi pratici" aria-label="Come vuoi che ti parli"><button>Salva</button></form>
      ${c.eventi ? `<p class="nota">🎮 Quando giochi</p><div class="imp-eventi">${Object.entries(c.eventi).map(([k, e]) => `<div><span>${esc(e.nome)}</span><div class="imp-forma"><button type="button" data-evento="${k}" data-come="" class="${c.scelto.reazioni[k] ? '' : 'scelto'}">Niente</button>${Object.entries(e.scelte).map(([v, n]) => `<button type="button" data-evento="${k}" data-come="${v}" class="${c.scelto.reazioni[k] === v ? 'scelto' : ''}">${esc(n)}</button>`).join('')}</div></div>`).join('')}</div>` : ''}
      <p class="nota">Oppure dimmelo: «sii più ironica», «risposte più brevi», «prendimi in giro quando muoio», «torna al tuo carattere normale». In partita me ne accorgo da sola solo con League of Legends.</p>`;
    zonaCarattere.querySelectorAll('[data-stile]').forEach((b) => { b.onclick = () => cambiaC({ stile: b.dataset.stile }); });
    zonaCarattere.querySelectorAll('[data-modo-c]').forEach((b) => { b.onclick = () => cambiaC({ modo: b.dataset.modoC }); });
    zonaCarattere.querySelectorAll('[data-evento]').forEach((b) => { b.onclick = () => cambiaC({ reazioni: { [b.dataset.evento]: b.dataset.come } }); });
    zonaCarattere.querySelectorAll('[data-lunghe]').forEach((b) => { b.onclick = () => cambiaC({ lunghezza: b.dataset.lunghe }); });
    zonaCarattere.querySelector('form').onsubmit = (e) => { e.preventDefault(); cambiaC({ regole: e.target.querySelector('input').value }); };
  };
  get('/api/carattere').then(mostraCarattere).catch(() => {});
  sezioneAggiornamenti(box.querySelector('#imp-agg'));
  box.querySelectorAll('[data-tema]').forEach((b) => { b.onclick = () => cambia({ tema: b.dataset.tema }); });
  box.querySelectorAll('[data-forma]').forEach((b) => { b.onclick = () => cambia({ forma: b.dataset.forma }); });
  box.querySelectorAll('[data-chat]').forEach((b) => { b.onclick = () => { mostraChatUI(b.dataset.chat === 'si'); cambia({ chat: b.dataset.chat === 'si' }); }; });
  box.querySelectorAll('[data-tasto]').forEach((c) => {
    c.onchange = () => cambia({ tasti_nascosti: [...imp.tasti_nascosti.filter(dorme), ...[...box.querySelectorAll('[data-tasto]')].filter((x) => !x.checked).map((x) => x.dataset.tasto)] });
  });
  get('/api/arrivi').then((ar) => {  // gli avvisi di email e WhatsApp
    const imp = ar.impostazioni, cambiaArrivi = (dati) => post('/api/arrivi', dati).then(() => apriImpostazioni()).catch(() => {});
    box.querySelectorAll('[data-modo]').forEach((b) => { b.classList.toggle('scelto', b.dataset.modo === imp.modo); b.onclick = () => cambiaArrivi({ modo: b.dataset.modo }); });
    for (const k of ['attivi', 'whatsapp', 'email', 'telefono']) {
      const c = box.querySelector(`#imp-arrivi-${k}`); c.checked = !!imp[k]; c.onchange = () => cambiaArrivi({ [k]: c.checked });
    }
    box.querySelector('#imp-arrivi-stato').textContent = ar.accesso
      ? `✅ Windows mi lascia leggere le notifiche. Ultimi arrivati: ${ar.ultimi.length ? ar.ultimi.slice(0, 3).map((x) => x.mittente).join(', ') : 'nessuno nelle ultime 24 ore'}. Per avvisarti dei messaggi, WhatsApp sul PC deve restare aperto (anche ridotto a icona).`
      : '⚠️ Windows non mi lascia leggere le notifiche: Impostazioni di Windows → Privacy e sicurezza → Notifiche → consenti l\'accesso alle notifiche.';
  }).catch(() => {});
  const mostraUrgenze = (u) => {  // quando posso far squillare il telefono (urgenze.py)
    const cambiaUrg = (dati) => post('/api/urgenze', dati).then(mostraUrgenze).catch(() => {});
    box.querySelectorAll('[data-urg]').forEach((b) => { b.classList.toggle('scelto', b.dataset.urg === u.chiama); b.onclick = () => cambiaUrg({ chiama: b.dataset.urg }); });
    const lista = box.querySelector('#imp-urg-persone');
    lista.innerHTML = u.persone.map((p) => `<span class="imp-persona" data-chi="${esc(p.nome)}"><b>${esc(p.nome)}</b><label><input type="checkbox"${p.notte ? ' checked' : ''}> anche di notte</label><button type="button" class="icona" title="Togli">✕</button></span>`).join('');
    lista.querySelectorAll('.imp-persona').forEach((s) => {
      s.querySelector('input').onchange = (e) => cambiaUrg({ aggiungi: s.dataset.chi, notte: e.target.checked });
      s.querySelector('button').onclick = () => cambiaUrg({ togli: s.dataset.chi });
    });
    box.querySelector('#imp-urg-stato').textContent = u.telefono ? '✅ Il telefono è collegato.' : '⚠️ Il telefono non è collegato: finché non lo colleghi (📲 Telefono) te lo dico solo qui.';
    box.querySelector('#imp-urg-nuovo').onsubmit = (e) => { e.preventDefault(); const i = e.target.querySelector('input'); if (i.value.trim()) { cambiaUrg({ aggiungi: i.value.trim() }); i.value = ''; } };
  };
  get('/api/urgenze').then(mostraUrgenze).catch(() => {});
  get('/api/non_disturbare').then((nd) => {
    box.querySelector('#imp-nd').checked = nd.attivo; box.querySelector('#imp-nd-da').value = nd.da; box.querySelector('#imp-nd-a').value = nd.a;
  }).catch(() => {});
  const salvaNd = () => post('/api/non_disturbare', { attivo: box.querySelector('#imp-nd').checked,
    da: box.querySelector('#imp-nd-da').value, a: box.querySelector('#imp-nd-a').value }).catch(() => {});
  ['#imp-nd', '#imp-nd-da', '#imp-nd-a'].forEach((s) => { box.querySelector(s).onchange = salvaNd; });
  const statoBackup = () => get('/api/backup').then((b) => {
    const u = b.backup[0];
    box.querySelector('#imp-backup-stato').textContent = u ? `Ultimo backup: ${new Date(u.quando * 1000).toLocaleString('it-IT')} (${u.mb} MB) · ${b.backup.length} salvati` : 'Nessun backup ancora.';
  }).catch(() => {});
  statoBackup();
  box.querySelector('#imp-backup').onclick = async (e) => {
    e.target.disabled = true; e.target.textContent = '💾 Salvo…';
    await post('/api/backup', {}).catch(() => {});
    e.target.disabled = false; e.target.textContent = '💾 Fai un backup adesso'; statoBackup();
  };
  box.querySelector('#imp-citta').onchange = async (e) => {
    const r = await post('/api/impostazioni/citta', { citta: e.target.value.trim() }).catch(() => null);
    box.querySelector('#imp-msg').textContent = r?.citta ? `✓ Città del meteo: ${r.citta}` : 'Città non trovata.';
    if (r?.meteo) aggiornaMeteo(r.meteo);
  };
  apriPannello('⚙️ Impostazioni', box);
  pannelloImpostazioni = true;
  pulisciPannello = () => { pannelloImpostazioni = false; };
}

// ---------------------------------------------------------------- aggiornamenti di Morgana
// Sui PC degli amici: sì/no agli aggiornamenti automatici, «Controlla» e «Aggiorna adesso». Sul PC di chi la crea:
// la versione pronta e il tasto per pubblicarla su GitHub.
async function sezioneAggiornamenti(sez) {
  const d = await get('/api/aggiornamenti').catch(() => null);
  if (!d || (!d.ricevi?.ricevuta && !d.pubblica)) return;
  sez.hidden = false;
  const r = d.ricevi, p = d.pubblica;
  let html = '<h3>🔄 Aggiornamenti</h3>';
  if (r.ricevuta) {
    const nuova = r.nuova;
    html += `<p class="nota">Hai la versione <b>${r.versione}</b>.${nuova ? ` <b>C'è la ${nuova.versione}</b>${nuova.note ? `: ${esc(nuova.note.replace(/[.\s]+$/, ''))}` : ''}.` : ' È l\'ultima.'}</p>
      <div class="imp-forma"><button type="button" data-agg="si" class="${r.consenso === 'si' ? 'scelto' : ''}">⚡ Mi aggiorno da sola</button><button type="button" data-agg="no" class="${r.consenso === 'no' ? 'scelto' : ''}">✋ Prima te lo chiedo</button></div>
      <p class="nota">Da sola: quando non usi il PC (mai mentre giochi o parlo), e poi te lo scrivo. Se una versione nuova non partisse bene, torno da sola a quella di prima.</p>
      <div class="imp-nuovo"><button type="button" id="imp-agg-controlla">🔎 Controlla adesso</button>${nuova ? '<button type="button" id="imp-agg-installa">⬇️ Aggiorna adesso</button>' : ''}</div>
      <p class="nota" id="imp-agg-msg"></p>`;
  }
  if (p) {
    const fatta = p.pubblicata || {};
    html += p.repo
      ? `<p class="nota">📦 <b>Per gli amici</b> (GitHub, progetto <b>${esc(p.repo)}</b>): versione pronta <b>${p.pc}</b> (app 1.${p.app}); pubblicata: <b>${fatta.pc || 'nessuna'}</b>${fatta.pc ? ` (app ${fatta.app ? `1.${fatta.app}` : 'non ancora'})` : ''}${fatta.data ? ` il ${esc(fatta.data)}` : ''}.${p.da_pubblicare ? ' <b>C\'è una versione nuova da pubblicare.</b>' : ''}${p.da_sola ? ' Le altre Morgane la prendono da sole a ogni aggiornamento del progetto.' : ''}</p>
        <div class="imp-nuovo"><input type="text" id="imp-pub-note" maxlength="300" placeholder="Cosa c'è di nuovo, in breve (facoltativo)"><button type="button" id="imp-pub">📦 Pubblica per gli amici</button></div>
        <p class="nota">La pagina da dare a chi non ce l'ha ancora: <b>${esc(p.pagina)}</b></p><p class="nota" id="imp-pub-msg"></p>`
      : `<p class="nota">📦 <b>Per gli amici</b>: per pubblicare gli aggiornamenti su GitHub serve un account GitHub gratuito con un progetto pubblico «morgana» e la sua chiave in 🔑 Chiavi (i passi sono nella Guida, «Darla agli amici»).${p.chiave ? ' La chiave c\'è: <button type="button" id="imp-pub-collega">🔗 Collega</button>' : ''}</p><p class="nota" id="imp-pub-msg"></p>`;
  }
  sez.innerHTML = html;
  const msg = (id, t) => { const el = sez.querySelector(id); if (el) el.textContent = t; };
  sez.querySelectorAll('[data-agg]').forEach((b) => { b.onclick = async () => { await post('/api/aggiornamenti', { azione: 'consenso', valore: b.dataset.agg === 'si' }).catch(() => {}); sezioneAggiornamenti(sez); }; });
  const controlla = sez.querySelector('#imp-agg-controlla');
  if (controlla) controlla.onclick = async () => { controlla.disabled = true; msg('#imp-agg-msg', 'Controllo…'); await post('/api/aggiornamenti', { azione: 'controlla' }).catch(() => {}); sezioneAggiornamenti(sez); };
  const installa = sez.querySelector('#imp-agg-installa');
  if (installa) installa.onclick = async () => { installa.disabled = true; const x = await post('/api/aggiornamenti', { azione: 'installa' }).catch(() => ({ messaggio: 'Morgana non risponde.' })); msg('#imp-agg-msg', x.messaggio || ''); };
  const pubblica = sez.querySelector('#imp-pub');
  if (pubblica) pubblica.onclick = async () => {
    pubblica.disabled = true; msg('#imp-pub-msg', '⏳ Provo il codice e pubblico (ci vuole qualche minuto)…');
    const x = await post('/api/aggiornamenti', { azione: 'pubblica', note: sez.querySelector('#imp-pub-note').value.trim() }).catch(() => ({ messaggio: 'Morgana non risponde.' }));
    msg('#imp-pub-msg', (x.ok ? '✅ ' : '⚠️ ') + (x.messaggio || '')); pubblica.disabled = false;
  };
  const collega = sez.querySelector('#imp-pub-collega');
  if (collega) collega.onclick = async () => { const x = await post('/api/aggiornamenti', { azione: 'collega' }).catch(() => ({})); if (x.ok) sezioneAggiornamenti(sez); else msg('#imp-pub-msg', '⚠️ ' + (x.messaggio || 'Non riesco.')); };
}

// L'avviso in alto, sui PC degli amici: la prima volta chiede se aggiornarsi da sola; poi, se c'è una versione nuova
// e l'utente vuole decidere lui, offre «Aggiorna adesso».
let avvisoAggRimandato = 0;
async function avvisoAggiornamento() {
  if (Date.now() < avvisoAggRimandato || $('#avviso-agg')) return;
  const d = await get('/api/aggiornamenti').catch(() => null);
  const r = d?.ricevi;
  if (!r?.ricevuta) return;
  let testo = '', tasti = [];
  if (!r.consenso) {
    testo = '🔄 Quando esce una versione nuova di Morgana, vuoi che mi aggiorni da sola (mentre non usi il PC)?';
    tasti = [['Sì, da sola', () => post('/api/aggiornamenti', { azione: 'consenso', valore: true })], ['Chiedimelo prima', () => post('/api/aggiornamenti', { azione: 'consenso', valore: false })]];
  } else if (r.nuova && r.consenso === 'no') {
    testo = `✨ C'è la versione ${r.nuova.versione} di Morgana${r.nuova.note ? `: ${r.nuova.note.replace(/[.\s]+$/, '')}` : ''}.`;
    tasti = [['⬇️ Aggiorna adesso', () => post('/api/aggiornamenti', { azione: 'installa' }).then((x) => aggiungiMessaggio('notifica', x.messaggio, { categoria: 'sistema' }))],
             ['Più tardi', () => { avvisoAggRimandato = Date.now() + 6 * 3600 * 1000; }]];
  } else return;
  const div = document.createElement('div'); div.id = 'avviso-agg';
  const p = document.createElement('span'); p.textContent = testo; div.appendChild(p);
  for (const [nome, fa] of tasti) {
    const b = document.createElement('button'); b.type = 'button'; b.textContent = nome;
    b.onclick = () => { div.remove(); Promise.resolve(fa()).catch(() => {}); };
    div.appendChild(b);
  }
  document.body.appendChild(div);
}

// L'app si aggiorna da sola: quando Morgana sul PC ha file nuovi, ogni finestra aperta (anche l'app del telefono) si
// ricarica appena è libera, senza reinstallare niente.
let versioneCaricata = '';
async function controllaVersione() {
  try {
    const { versione } = await get('/api/versione');
    if (!versioneCaricata) versioneCaricata = versione;
    else ricaricaSeAggiornata(versione);
  } catch { /* PC spento o Morgana che si riavvia */ }
}
function ricaricaSeAggiornata(versione) {
  if (!versione || !versioneCaricata || versione === versioneCaricata) return;
  const prova = () => {  // mai mentre parla, ascolta o pensa: si aspetta che sia libera
    if (stato === 'parla' || stato === 'pensa' || mic.registrando || inRiproduzione) { setTimeout(prova, 4000); return; }
    try { sessionStorage.setItem('morgana_riletta', String(Date.now())); } catch { /* si rivede l'accensione */ }
    location.reload();
  };
  prova();
}
document.addEventListener('visibilitychange', () => { if (!document.hidden) controllaVersione(); });
setInterval(controllaVersione, 5 * 60 * 1000);

// ---------------------------------------------------------------- meteo, notizie, barra di stato
function aggiornaMeteo(m) {
  if (!m || !m.citta) return;
  $('#meteo').innerHTML = `
    <div class="m-citta">${esc(m.citta)}</div>
    <div class="m-ora"><span class="m-icona">${m.icona}</span><span class="m-temp">${m.temperatura}°</span></div>
    <div class="m-desc">${esc(m.descrizione)}</div>
    <div class="m-dettagli">Percepiti ${m.percepita}° · Umidità ${m.umidita}% · Vento ${m.vento} km/h</div>
    <div class="m-giorni">${m.giorni.slice(1, 4).map((g) => `<div><b>${esc(g.giorno)}</b>${g.icona}<br>${g.min}° / ${g.max}°</div>`).join('')}</div>`;
}

function aggiornaNotizie(n) {
  if (!n) return;
  $('#notizie-paese').textContent = n.paese;
  const nastro = $('#nastro-testo');
  nastro.innerHTML = n.titoli.length
    ? n.titoli.map((t) => `<a href="${esc(urlSicuro(t.link))}" target="_blank" rel="noopener">${esc(t.titolo)}</a><span class="fonte">${esc(t.fonte)}</span>`).join('<span class="sep">◆</span>')
    : 'Nessuna notizia al momento.';
  nastro.style.animation = 'none'; void nastro.offsetWidth; nastro.style.animation = '';
  nastro.style.animationDuration = Math.max(45, nastro.textContent.length * 0.17) + 's';
}

async function aggiornaBarra() {
  try {
    const s = await get('/api/sistema');
    const segna = (el, v) => { el.classList.toggle('alto', v >= 75 && v < 90); el.classList.toggle('critico', v >= 90); };
    $('#st-cpu').textContent = `CPU ${Math.round(s.cpu)}%`; segna($('#st-cpu'), s.cpu);
    $('#st-ram').textContent = `RAM ${Math.round(s.ram)}%`; segna($('#st-ram'), s.ram);
    const g = s.gpu?.[0];
    $('#st-gpu').textContent = g ? `GPU ${Math.round(g.uso)}% · ${Math.round(g.temperatura)}°` : '';
    if (g) segna($('#st-gpu'), Math.max(g.uso, g.temperatura));
    $('#st-pc').textContent = `⏱ ${s.salute.minuti_continui} min`;
  } catch { /* server non pronto */ }
}

// ---------------------------------------------------------------- notifiche spontanee
function collegaWS() {
  const ws = new WebSocket(`ws://${location.host}/ws`);
  wsCorrente = ws;
  let ping;
  // ricollegata dopo un riavvio di Morgana: se nel frattempo è stata aggiornata, la finestra si ricarica da sola
  ws.onopen = () => { ping = setInterval(() => ws.readyState === 1 && ws.send('ping'), 25000); controllaVersione(); };
  ws.onmessage = (e) => {
    const d = JSON.parse(e.data);
    if (d.tipo === 'zittisci') {  // «stop»: smette subito di parlare e ascolta il comando nuovo
      if (!MODO_APP) return;
      zittisci();
      impostaStato('ascolto');
      return;
    }
    if (d.tipo === 'abbassa' || d.tipo === 'rialza') {  // le parlano sopra / non era per lei
      if (MODO_APP) abbassaVoce(d.tipo === 'abbassa');
      return;
    }
    if (d.tipo === 'mani_voce') { voceMani(d); return; }  // un comando detto mentre le mani lavorano
  if (d.tipo === 'mani_sente') { ribattiVoce?.(); return; }
    if (d.tipo === 'ascolto' && orecchioPc) {  // il PC ha sentito una frase: sta elaborando
      // non la zittiamo qui: se arriva una risposta nuova, quella sì la interrompe (risposta_vocale)
      if (inRiproduzione) return;
      if (d.stato === 'pensa') {
        if (stato !== 'pensa') { suonoAscolto(); mostraDidascalia(''); mostraDetto('…', '🎙️'); }
        impostaStato('pensa');
      } else statoDiRiposo();
      return;
    }
    if (d.tipo === 'risposta_vocale') {  // risposta a ciò che il microfono del PC ha sentito
      if (!MODO_APP) return;
      zittisci();
      if (d.attivata) { aggiungiMessaggio('morgana', d.testo); fineParlatoTs = Date.now(); accodaParti(d); impostaStato('ascolto'); return; }
      // chi ha parlato: «Tu» per l'utente, il nome per le altre voci che riconosce
      const chi = d.chi && d.chi !== config.nome_utente ? (d.chi === 'una persona che non conosco' ? 'Voce nuova' : d.chi) : 'Tu';
      aggiungiMessaggio('utente', d.trascrizione, d.scritta ? {} : { parlante: '🎙️ ' + chi });   // «scritta»: nella mini chat sopra la figura sulla barra
      mostraDetto(d.trascrizione, chi);
      gestisciRisposta(d, d.trascrizione);
      return;
    }
    if (d.tipo === 'migliorie') { pezziNuovi?.nuovo(d); return; }  // ne sta costruendo una, o ne è cambiata una
    if (d.tipo === 'domanda_chiusa') { domandaChiusa(d); return; }  // ha risposto dal telefono (o da un'altra finestra)
    if (d.tipo === 'interfaccia' && d.impostazioni) { applicaInterfaccia(d.impostazioni, d.avatar); return; }  // un tasto va o torna
    if (d.tipo === 'funzioni') { leFunzioni.nuovo(d); return; }
    if (d.tipo === 'offerte') { leOfferte.nuovo(d); return; }
    if (d.tipo === 'social') { iSocial.nuovo(d); ilLato?.aggiorna(); return; }
  if (d.tipo === 'lato' || d.tipo === 'lato_ora') { ilLato?.nuovo(d); return; }  // la barra dei social è cambiata
    if (d.tipo === 'da_sola') { laDaSola.nuovo(d); return; }  // un automatismo è partito, o sta guardando come si fa
    if (d.tipo === 'capacita_stato') { suMisura.nuovo(d); return; }  // sta imparando qualcosa
    if (d.tipo === 'casa') { if (casaAperta) casaAperta(); return; }  // un dispositivo è cambiato (anche dal telefono)
    if (d.tipo === 'schermo_intero') { if (MODO_APP) laGrande?.metti(!!d.si); return; }  // chiesto a voce o dal telefono
    if (d.tipo === 'fotocamera_telefono') {  // il telefono fa da webcam: si apre quello che ha scelto lui
      if (!MODO_APP) return;
      if (d.per === 'modella') apriMani({ modo: '3d', telefono: true });
      else if (d.per === 'finestre') apriMani({ modo: 'finestre', telefono: true });
      else if (d.per === 'scrivania') apriScrivania({ telefono: true });
      else apriOlogramma(null, 'telefono');
      return;
    }
    // una scena che va avanti, un passo alla volta (nel suo disegno, se è aperto), o più cose chieste in una frase
  if (d.tipo === 'scena_viva' || d.tipo === 'comandi_vivi') { if (MODO_APP && !(d.tipo === 'scena_viva' && leScene?.viva(d))) (iPassi ||= montaPassi($('#centro'))).scena(d); return; }
    if (d.tipo === 'fase') {  // mentre pensa: lo strumento che sta usando (solo per le richieste fatte al PC)
      if (d.canale === 'pc') mostraFase(d.testo);
      return;
    }
    if (d.tipo === 'dici') {  // dai pulsanti di lettura e ricetta (anche premuti nel Visore): parla la finestra
      if (!MODO_APP) return;
      if (d.ferma) zittisci();
      accodaParti(d);
      return;
    }
    if (d.tipo === 'interfaccia') {  // tema o aspetto cambiati (a voce, dal telefono o da un'altra finestra)
      applicaInterfaccia(d.impostazioni, d.avatar);
      if (pannelloImpostazioni && !$('#pannello').hidden) apriImpostazioni();
      return;
    }
    if (d.tipo === 'gesto') {  // «girati», «fai un inchino»…: lo fa il suo corpo olografico
      ultimoGesto = Date.now(); if (d.nome === 'intera' || d.nome === 'mezzo') salva('inquadratura', d.nome);   // come la vuole vedere: se lo ricorda
      if (avatar && avatarVisibile) avatar.gesto(d.nome);
      else setTimeout(() => avatar?.gesto(d.nome), 1500);  // appena tornata ologramma (era sfera)
      return;
    }
    if (d.tipo === 'sentimento') { ultimaCosa = Date.now(); avatar?.sentimento?.(d.nome, d.secondi || 6); return; }  // una partita vinta, un avviso
    if (d.tipo === 'aggiornata') { ricaricaSeAggiornata(d.versione); return; }
    if (d.tipo !== 'notifica') return;
    const elNotifica = aggiungiMessaggio('notifica', d.testo, { categoria: d.categoria, conferma: d.conferma, azioni: d.azioni });
    (d.ui || []).forEach((u) => gestisciUI(u, elNotifica));  // es. la canzone fatta dopo la partita
    if (d.categoria === 'suggerimento') suMisura?.aggiorna?.();  // il pannello aperto mostra subito la novità o la domanda
    const parlera = d.parla !== false && stato !== 'pensa' && voceAttiva && (d.audio_parti?.length || d.audio);
    if (stato !== 'pensa') {  // mentre lavora a una tua richiesta i sottotitoli restano suoi (l'avviso è nella chat)
      mostraDetto('');
      mostraDidascalia(d.testo, parlera ? { fermo: true } : { ritmo: RITMO_LETTURA });
    }
    if (d.parla !== false && stato !== 'pensa') accodaParti(d);  // gli avvisi «muti» (es. trading) restano scritti
  };
  ws.onclose = () => { clearInterval(ping); setTimeout(collegaWS, 3000); };
}

// ---------------------------------------------------------------- avvio
// ---------------------------------------------------------------- Visore (il riquadro laterale)
function apriNotizie(n) {
  const box = document.createElement('div'); box.className = 'v-notizie';
  box.innerHTML = (n?.titoli || []).map((t) => `<a class="v-notizia" href="${esc(urlSicuro(t.link))}" data-sito="${esc(urlSicuro(t.link))}"><b>${esc(t.titolo)}</b><small>${esc(t.fonte || '')}</small></a>`).join('')
    || '<p class="v-vuoto">Nessuna notizia al momento.</p>';
  box.addEventListener('click', (e) => {  // l'articolo si apre qui dentro (con la barra per tornare indietro)
    const a = e.target.closest('[data-sito]');
    if (!a) return;
    e.preventDefault(); post('/api/visore/sito', { url: a.dataset.sito }).catch(() => {});
  });
  apriPannello('📰 Notizie · ' + (n?.paese || 'Mondo'), box);
}

function apriMeteo(m) {
  if (!m?.citta) return;
  const box = document.createElement('div'); box.className = 'v-meteo';
  const ore = (m.prossime_ore || []).map((h) => `<div><b>${esc(h.ora)}</b>${h.temperatura}°<small>${h.pioggia}% 💧</small></div>`).join('');
  const giorni = (m.giorni || []).map((g) => `<li><b>${esc(g.giorno)}</b><span>${g.icona}</span><span>${esc(g.descrizione || '')}</span><span>${g.min}° / ${g.max}°</span><small>${g.pioggia}% 💧</small></li>`).join('');
  box.innerHTML = `
    <div class="v-adesso"><span class="v-icona">${m.icona}</span><span class="v-temp">${m.temperatura}°</span>
      <div><b>${esc(m.descrizione)}</b><small>Percepiti ${m.percepita}° · Umidità ${m.umidita}% · Vento ${m.vento} km/h</small></div></div>
    ${ore ? `<div class="v-ore">${ore}</div>` : ''}<ul class="v-giorni">${giorni}</ul>`;
  apriPannello('🌦️ ' + m.citta, box);
}

function apriTesto(titolo, testo) {
  const box = document.createElement('div'); box.className = 'v-testo';
  box.innerHTML = formatta(testo || '');
  apriPannello(titolo || '💬 Morgana', box);
}

// YouTube: il video parte subito in un lettore piccolo (il Visore si stringe attorno al video)
let videoGrande = false;
function apriYoutube(u) {
  const box = document.createElement('div'); box.className = 'v-video';
  box.innerHTML = `<iframe src="https://www.youtube.com/embed/${encodeURIComponent(u.id)}?autoplay=1&rel=0&playsinline=1" title="Video di YouTube"
    allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>`;
  const grande = document.createElement('button');
  grande.textContent = '⛶'; grande.title = 'Più grande / più piccolo';
  grande.onclick = () => { videoGrande = !videoGrande; adattaVisore(u); };
  videoGrande = false;
  apriPannello('▶️ YouTube', box, [grande, link('↗ YouTube', u.url)]);
}

// Il Visore prende la misura giusta per ciò che mostra, in proporzione allo schermo: un video la sua forma,
// un'immagine la sua, una mappa larga, una spiegazione larga quanto si legge bene, liste e meteo alti quanto sono
// lunghi, notizie e trading tutta l'altezza. «Più grande» / «più piccola» la corregge (e Morgana se lo ricorda).
const pywebviewPronto = new Promise((ok) => {
  if (window.pywebview?.api) ok(); else addEventListener('pywebviewready', ok, { once: true });
});
let osservaVisore = null;
async function adattaVisore(u) {
  await pywebviewPronto;
  const api = window.pywebview?.api;
  if (!api?.adatta) return;
  if (osservaVisore) { osservaVisore.disconnect(); osservaVisore = null; }
  const W = screen.availWidth || 1920, H = screen.availHeight || 1040;
  const tra = (v, a, b) => Math.round(Math.max(a, Math.min(b, v)));
  const testata = $('#pannello header').offsetHeight || 48;
  const tipo = u.tipo || 'testo';
  const LARGHEZZE = {
    youtube: videoGrande ? tra(W * 0.62, 900, 1500) : tra(W * 0.42, 640, 1100), video: tra(W * 0.4, 560, 900),
    immagine: tra(W * 0.4, 480, 900), mappa: tra(W * 0.42, 640, 1100), modello3d: tra(W * 0.38, 600, 900),
    codice: tra(W * 0.6, 900, 1400), trading: tra(W * 0.4, 680, 900), scheda: tra(W * 0.34, 560, 760),
    lettura: tra(W * 0.34, 560, 760), notizie: 500, cucina: 560, spese: 540, diario: 560, sistema: 540,
    lol: tra(W * 0.4, 640, 900), giochi: tra(W * 0.4, 640, 900),
    tutorial: 600, lista: 440, agenda: 460, partita: tra(W * 0.36, 600, 820),
  };
  let largo = LARGHEZZE[tipo] || 480;
  const alto = (a) => testata + Math.round(a) + 2;
  if (tipo === 'youtube') return api.adatta(alto(largo * 9 / 16), largo, 'video', tipo);
  if (tipo === 'mani' && $('#pannello-corpo .mani-3d') && $('#pannello-corpo .arg-barra, #pannello-corpo .lm')) return api.adatta(alto(540), 640, 'pagina', tipo, true);  // per modellare serve posto
  if (tipo === 'mani') return api.adatta(alto(300), 420, 'pagina', tipo, true);  // piccolo: lo schermo resta libero
  if (tipo === 'video' || tipo === 'immagine') {  // la forma dell'immagine o del video, senza bordi vuoti
    const media = $('#pannello-corpo video, #pannello-corpo img');
    if (!media) return api.adatta('pieno', largo, 'pagina', tipo);
    const misura = () => {
      const l = media.videoWidth || media.naturalWidth, a = media.videoHeight || media.naturalHeight;
      if (!l || !a) return api.adatta('pieno', largo, 'pagina', tipo);
      const massimo = H * 0.88 - testata - 16;  // una foto verticale: più stretta invece che più alta dello schermo
      if (largo * a / l > massimo) largo = Math.max(320, Math.round(massimo * l / a));
      api.adatta(alto(largo * a / l) + 16, largo, tipo === 'video' ? 'video' : 'pagina', tipo);
    };
    if (media.videoWidth || (media.complete && media.naturalWidth)) misura();
    else media.addEventListener(media.tagName === 'VIDEO' ? 'loadedmetadata' : 'load', misura, { once: true });
    return;
  }
  if (tipo === 'mappa') return api.adatta(alto(largo * 0.75), largo, 'pagina', tipo);
  if (tipo === 'modello3d') return api.adatta(alto(largo * 0.85), largo, 'pagina', tipo);
  if (['codice', 'trading', 'notizie', 'tutorial', 'partita', 'lol', 'giochi'].includes(tipo)) return api.adatta('pieno', largo, 'pagina', tipo);
  // il resto (meteo, liste, spiegazioni, spese, ricette...): alto quanto il contenuto, e si riadatta quando il
  // contenuto cambia (i dati arrivano dopo, una voce in più nella lista...)
  const corpo = $('#pannello-corpo');
  let ultimo = 0, attesa = null;
  const invia = () => {
    const contenuto = corpo.firstElementChild ? corpo.firstElementChild.scrollHeight : 200;
    const voluto = testata + contenuto + 10;
    if (Math.abs(voluto - ultimo) < 8) return;
    ultimo = voluto;
    api.adatta(voluto, largo, 'pagina', tipo, true);
  };
  invia();
  if (corpo.firstElementChild && window.ResizeObserver) {
    osservaVisore = new ResizeObserver(() => { clearTimeout(attesa); attesa = setTimeout(invia, 150); });
    osservaVisore.observe(corpo.firstElementChild);
  }
}

function gestisciUIVisore(u) {
  if (u.tipo === 'notizie') apriNotizie(u.dati);
  else if (u.tipo === 'meteo') apriMeteo(u.dati);
  else if (u.tipo === 'testo') apriTesto(u.titolo, u.testo);
  else if (u.tipo === 'youtube') apriYoutube(u);
  else gestisciUI(u, null);  // mappe, immagini, video, 3D, programmi, agenda, trading, PC: come nella finestra
  requestAnimationFrame(() => adattaVisore(u));
}

async function avvioVisore() {
  document.body.classList.add('visore');
  $('#chiudi-pannello').onclick = () => post('/api/visore/chiudi', {}).catch(() => {});
  const vuoto = () => {
    const box = document.createElement('div'); box.className = 'v-vuoto';
    box.textContent = 'Visore pronto: chiedimi notizie, meteo, una mappa, un video o un sito e lo vedi qui. Per chiudermi: «chiudi il visore».';
    apriPannello('🛰️ Visore', box);
  };
  const mostra = (ui) => {
    (ui || []).forEach(gestisciUIVisore);
    if ($('#pannello').hidden) { vuoto(); requestAnimationFrame(() => adattaVisore({ tipo: 'testo' })); }
  };
  try { config = await get('/api/stato'); } catch { /* il visore va lo stesso */ }
  caricaInterfaccia();  // i colori del tema anche nel Visore
  mostra((await get('/api/visore/ultimo').catch(() => ({ ui: [] }))).ui);
  const collega = () => {  // solo per sapere cosa mostrare: niente voce, niente microfono
    const ws = new WebSocket(`ws://${location.host}/ws`);
    let ping;
    ws.onopen = () => { ping = setInterval(() => ws.readyState === 1 && ws.send('ping'), 25000); };
    ws.onmessage = (e) => { const d = JSON.parse(e.data); if (d.tipo === 'visore') mostra(d.ui); else if (d.tipo === 'mani_voce') voceMani(d); else if (d.tipo === 'mani_sente') ribattiVoce?.(); };
    ws.onclose = () => { clearInterval(ping); setTimeout(collega, 3000); };
  };
  collega();
}

// quanto suona la voce adesso, e come: serve alla bocca della figura piccola sulla barra delle app (con la finestra chiusa la
// sfera e l'ologramma sono fermi, quindi si legge da qui)
function voceAdesso() {
  if (stato !== 'parla' || !analizzatore || !(!audio.paused || fontiGrezze.length)) return null;
  analizzatore.getByteFrequencyData(spettro);
  return { livello: Math.min(1, spettro.reduce((a, b) => a + b, 0) / spettro.length / 110), voce: frequenzeVoce() };
}
let figuraHud = null;
async function avviaFiguraHud() {
  if (!MODO_APP || figuraHud || typeof OffscreenCanvas === 'undefined') return;
  const { figuraPiccola } = await import('/static/hud_viva.js');
  const tre = (c) => [1, 3, 5].map((i) => parseInt(String(c).slice(i, i + 2), 16) / 255);
  figuraHud = figuraPiccola({ get, registra, analisi: voceAdesso, colori: () => ({ ascolto: tre(colTema.avatar('ascolto').a), pensa: tre(colTema.avatar('pensa').a), parla: tre(colTema.avatar('parla').lame) }) });
  figuraHud.cerca();
}

async function avvio() {
  if (VISORE) { avvioVisore(); return; }
  setTimeout(() => avviaFiguraHud().catch((e) => registra(`figura piccola: ${e.message}`)), 3500);   // prima la finestra, poi lei
  aggiornaBottoneVoce();
  try { config = await get('/api/stato'); } catch { $('#stato-testo').textContent = 'Programma non raggiungibile'; return; }
  impostaStato('riposo');
  await caricaInterfaccia();  // tema, sfera o ologramma, tasti visibili
  collegaWS();
  get('/api/meteo').then(aggiornaMeteo).catch(() => {});
  get('/api/notizie').then(aggiornaNotizie).catch(() => { $('#nastro-testo').textContent = 'Notizie non disponibili'; });
  setInterval(() => get('/api/meteo').then(aggiornaMeteo).catch(() => {}), 15 * 60 * 1000);
  setInterval(() => get('/api/notizie').then(aggiornaNotizie).catch(() => {}), 10 * 60 * 1000);
  aggiornaBarra(); setInterval(aggiornaBarra, 4000);
  setTimeout(avvisoAggiornamento, 20000); setInterval(avvisoAggiornamento, 30 * 60 * 1000);

  let saluto;
  if (!config.cervelli.length) {
    saluto = `Ciao ${config.nome_utente}! Sono Morgana. Per ora non ho ancora un cervello collegato: incolla la chiave gratuita di Groq nella schermata delle chiavi (si apre da sola, oppure ❓ Tutorial → 🔑 Chiavi) e sono subito pronta.`;
  } else {
    const ora = new Date().getHours();
    const momento = ora < 6 ? 'Ancora sveglio? Ciao' : ora < 13 ? 'Buongiorno' : ora < 18 ? 'Buon pomeriggio' : 'Buonasera';
    saluto = `${momento} ${config.nome_utente}! Sono qui: chiamami dicendo «${config.parola || 'Morgana'}» oppure scrivimi.`;
  }
  // nella finestra dell'app: il briefing stile J.A.R.V.I.S. (ora, meteo, impegni), detto a voce.
  // Se Morgana è partita nascosta con Windows, arriva la prima volta che la finestra si mostra (lo dice app.py),
  // e di nuovo se torni dopo più di 3 ore. Una scheda del browser resta in silenzio con il saluto semplice.
  if (MODO_APP && config.cervelli.length) {
    let ultimoSaluto = 0;
    const briefing = async () => {
      if (Date.now() - ultimoSaluto < 3 * 3600 * 1000) return;
      ultimoSaluto = Date.now();
      // niente «sto pensando» mentre il saluto si prepara: appena accesa (la voce si sta ancora caricando) il saluto
      // aspetta lei, e intanto Morgana è già in ascolto
      try {
        const r = await get(`/api/benvenuto?voce_attiva=${voceAttiva ? 1 : 0}`);
        // vuoto: ti ha già salutato da poco, oppure nel frattempo le hai già chiesto qualcosa
        if (!r.testo) return;
        await fineAvvio;  // parla quando l'animazione di accensione ha svelato l'interfaccia
        aggiungiMessaggio('morgana', r.testo);
        if (r.silenzioso) return;  // il saluto scritto resta nella chat: niente voce né scritte in sovrimpressione
        mostraDidascalia(r.testo, voceAttiva && r.audio_parti?.length ? { fermo: true } : { ritmo: RITMO_LETTURA });
        accodaParti(r);
      } catch (e) { registra(`briefing non riuscito: ${e.message}`); aggiungiMessaggio('morgana', saluto); }
    };
    window.morganaVisibile = briefing;
    if (!new URLSearchParams(location.search).has('nascosta')) briefing();
  } else {
    aggiungiMessaggio('morgana', saluto);
    mostraDidascalia(saluto, { ritmo: RITMO_LETTURA });
  }
  // appena installata: prima ci si presenta, poi le chiavi o il tutorial
  const primaVolta = !leggi('tutorial-visto'), daConoscere = MODO_APP && !VISORE && await presentazioni.serve();
  if (primaVolta) { salva('tutorial-visto', '1'); if (!daConoscere) setTimeout(() => { if ($('#pannello').hidden) apriTutorial(); }, 1200); }  // se intanto ha aperto altro, non glielo si copre
  // manca una chiave importante: la schermata delle chiavi (se manca solo quella consigliata e hai detto «più tardi»,
  // te la ripropone dopo una settimana; senza quella obbligatoria sempre)
  const manca = config.chiavi_mancanti || [];
  const rimandata = Date.now() - Number(leggi('chiavi-dopo') || 0) < 7 * 86400 * 1000;
  const servonoChiavi = manca.includes('GROQ_API_KEY') || (manca.length && !rimandata);
  const poi = servonoChiavi ? apriChiavi : primaVolta && daConoscere ? apriTutorial : null;
  if (daConoscere) fineAvvio.then(() => setTimeout(() => presentazioni.apri(poi), 600));
  else if (servonoChiavi) fineAvvio.then(() => setTimeout(apriChiavi, 600));  // dopo l'animazione di accensione
  // l'ascolto sempre attivo parte da solo (si spegne con il pulsante «Ascolto continuo»)
  // (solo nella finestra dell'app: una scheda del browser aperta per sbaglio non deve ascoltare)
  orecchioPc = MODO_APP && config.ascolto_pc;
  if (orecchioPc) {  // nell'app ascolta il PC (anche a finestra chiusa): qui mostriamo solo lo stato
    continuo = !!config.orecchio_attivo;
    $('#btn-continuo').classList.toggle('attivo', continuo);
    statoDiRiposo();
  } else if (leggi('continuo') !== 'no' && config.ascolto_server && MODO_APP) {
    impostaContinuo(true, false);
  }
}
avvio();

// accesso dalla console del browser, utile per provare le funzioni dell'interfaccia
window.morgana = { invia, gestisciUI, apriTutorial, apriMappa, apriSistema };

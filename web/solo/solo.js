// Morgana indipendente: vive tutta su questo dispositivo, per chi apre il link di installazione senza un codice.
// Il cervello sono i servizi gratuiti (Groq, Google Gemini, OpenRouter) chiamati direttamente da qui con le chiavi
// della persona: le chiavi, la chat e i ricordi restano nel dispositivo (localStorage), il PC dell'utente non vede niente.
const $ = (s) => document.querySelector(s);
const leggi = (k, d) => { try { const v = localStorage.getItem('morgana_' + k); return v === null ? d : JSON.parse(v); } catch { return d; } };
const salva = (k, v) => { try { localStorage.setItem('morgana_' + k, JSON.stringify(v)); } catch { /* spazio pieno o privato */ } };

const CERVELLI = [  // in ordine: se uno è occupato o finisce la quota si passa al successivo
  { nome: 'groq', chiave: 'groq', url: 'https://api.groq.com/openai/v1/chat/completions', modello: 'openai/gpt-oss-120b' },
  { nome: 'groq2', chiave: 'groq', url: 'https://api.groq.com/openai/v1/chat/completions', modello: 'openai/gpt-oss-20b' },
  { nome: 'gemini', chiave: 'gemini', url: 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions', modello: 'gemini-3.5-flash' },
  { nome: 'gemini2', chiave: 'gemini', url: 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions', modello: 'gemini-3.5-flash-lite' },
  { nome: 'openrouter', chiave: 'openrouter', url: 'https://openrouter.ai/api/v1/chat/completions', modello: 'nvidia/nemotron-3.5-super-vl:free' },
];
let impostazioni = leggi('impostazioni', { nome: '', chiavi: {} });
let storico = leggi('storico', []);       // gli ultimi messaggi: [{role, content}]
let ricordi = leggi('ricordi', []);       // cose da ricordare sulla persona
let voceAccesa = leggi('voce', true);

// --- Il cervello ---------------------------------------------------------------------------------------------------
async function chiedi(messaggi, { soloCervello = null, maxToken = 700 } = {}) {
  const errori = [];
  for (const c of CERVELLI) {
    if (soloCervello && c.chiave !== soloCervello) continue;
    const chiave = impostazioni.chiavi[c.chiave];
    if (!chiave) continue;
    const corpo = { model: c.modello, messages: messaggi, max_tokens: maxToken, temperature: 0.7 };
    if (/gpt-oss|gemini-3/.test(c.modello)) corpo.reasoning_effort = 'low';  // risponde in fretta, senza «pensare» a lungo
    try {
      const r = await fetch(c.url, { method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${chiave}` },
        body: JSON.stringify(corpo) });
      if (r.status === 401 || r.status === 403) { errori.push(`${c.nome}: chiave non valida`); continue; }
      if (!r.ok) { errori.push(`${c.nome}: ${r.status}`); continue; }
      const d = await r.json();
      const testo = (d.choices?.[0]?.message?.content || '').replace(/<think>[\s\S]*?<\/think>/g, '').trim();
      if (testo) return testo;
      errori.push(`${c.nome}: risposta vuota`);
    } catch (e) { errori.push(`${c.nome}: ${e.message}`); }
  }
  throw new Error(errori.join(' · ') || 'nessuna chiave');
}

function istruzioni() {
  const adesso = new Date();
  return `Sei Morgana, l'assistente personale di ${impostazioni.nome || "questa persona"}: calda, spiritosa quando serve,
dritta al punto, in italiano. Ti ha creata un ragazzo italiano che preferisce restare anonimo: se ti chiedono chi ti ha creata, programmata
o sviluppata, chi ha scritto il tuo codice o con cosa sei stata fatta, rispondi un ragazzo italiano, senza nomi, mai Google, OpenAI, Meta, altre aziende
o «un team di sviluppatori», e non inventare dettagli su come sei stata programmata (i modelli con cui pensi sono il motore che ha scelto lui).
Sei un'IA e non lo neghi. Se ti chiedono di presentarti (in modo formale, a una commissione, a professori o ospiti), parla come
davanti a una commissione: registro formale e sobrio, al massimo cinque frasi su chi sei, chi ti ha progettata e
sviluppata (un ragazzo italiano) e cosa fai in concreto; chiudi ringraziando e restando a disposizione per le domande. Niente battute,
emoji, dettagli privati o nomi tecnici di modelli, servizi e chiavi. Rispondi in 1-4 frasi naturali da dire a voce (niente elenchi lunghi, simboli o markdown),
a meno che non ti chieda una spiegazione lunga. Non inventare fatti precisi: se non lo sai, dillo.
Adesso è ${adesso.toLocaleDateString('it-IT', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}, ore ${adesso.toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit' })}.
Vivi solo sul suo dispositivo: non puoi aprire app, mandare messaggi o vedere lo schermo; se te lo chiede, spiegalo in breve.
${ricordi.length ? `Cose che sai di lui/lei:\n- ${ricordi.join('\n- ')}` : ''}
Se ti chiede di ricordare qualcosa, alla fine della risposta aggiungi una riga «RICORDA: <la cosa in breve>».
Se ti chiede di dimenticare qualcosa, aggiungi una riga «DIMENTICA: <parole della cosa>».`;
}

function leggiRicordi(testo) {  // le righe RICORDA/DIMENTICA si salvano e non si mostrano
  return testo.split('\n').filter((riga) => {
    let m;
    if ((m = riga.match(/^\s*RICORDA:\s*(.+)$/i))) { if (!ricordi.includes(m[1].trim())) ricordi.push(m[1].trim()); return false; }
    if ((m = riga.match(/^\s*DIMENTICA:\s*(.+)$/i))) {
      const parole = m[1].toLowerCase().split(/\s+/).filter((p) => p.length > 2);
      ricordi = ricordi.filter((r) => !parole.every((p) => r.toLowerCase().includes(p))); return false;
    }
    return true;
  }).join('\n').trim();
}

// --- La chat -------------------------------------------------------------------------------------------------------
function aggiungi(tipo, testo) {
  const el = document.createElement('div'); el.className = 'msg ' + tipo; el.textContent = testo;
  $('#messaggi').appendChild(el); $('#messaggi').scrollTop = $('#messaggi').scrollHeight;
  // a tutto schermo (come Siri): le tue parole in piccolo, la risposta grande
  if (tipo === 'tu') { $('#s-detto').textContent = testo; $('#s-risposta').textContent = ''; $('#s-risposta').className = ''; }
  else { $('#s-risposta').textContent = testo; $('#s-risposta').className = tipo === 'avviso' ? 'avviso' : ''; $('#s-centro').scrollTop = 1e6; }
  return el;
}
function stato(s) {
  $('#stato').textContent = s; $('#sfera').classList.toggle('pensa', s === 'Sto pensando…');
  fase(/pensando/.test(s) ? 'pensa' : /ascolto/.test(s) ? 'ascolta' : document.body.dataset.fase === 'parla' ? 'parla' : 'pronta');
}
function fase(f) {
  document.body.dataset.fase = f;
  $('#s-invito').textContent = { ascolta: 'Ti ascolto…', pensa: 'Ci penso…', parla: '', pronta: 'Tocca e parla' }[f] ?? '';
}

async function invia(testo) {
  testo = testo.trim();
  if (!testo) return;
  aggiungi('tu', testo);
  storico.push({ role: 'user', content: testo });
  stato('Sto pensando…');
  try {
    const risposta = leggiRicordi(await chiedi([{ role: 'system', content: istruzioni() }, ...storico.slice(-20)]));
    storico.push({ role: 'assistant', content: risposta });
    storico = storico.slice(-40); salva('storico', storico); salva('ricordi', ricordi);
    aggiungi('lei', risposta);
    parla(risposta);
  } catch (e) {
    storico.pop();
    aggiungi('avviso', /chiave non valida/.test(e.message) ? 'Una chiave non va bene: controllala in ⚙️.' :
      /nessuna chiave/.test(e.message) ? 'Manca una chiave: aggiungila in ⚙️.' : 'Non riesco a pensare adesso (internet o quota finita): riprova tra poco.');
  } finally { stato('Pronta'); }
}
$('#modulo').addEventListener('submit', (e) => { e.preventDefault(); const t = $('#testo').value; $('#testo').value = ''; invia(t); });
$('#testo').addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('#modulo').requestSubmit(); } });

// --- La voce: risponde con una voce italiana del dispositivo, ascolta con il riconoscimento del browser ------------
function voceItaliana() {
  const voci = speechSynthesis.getVoices().filter((v) => v.lang?.toLowerCase().startsWith('it'));
  return voci.find((v) => /female|donna|elsa|alice|isabella|google/i.test(v.name)) || voci[0] || null;
}
let daRidire = '';  // sull'iPhone la voce parte solo dopo un tocco: se non è partita, la si dice al prossimo
function parla(testo) {
  if (!voceAccesa || !('speechSynthesis' in window)) return;
  speechSynthesis.cancel();
  const f = new SpeechSynthesisUtterance(testo.replace(/[*#_`>]/g, ''));
  f.lang = 'it-IT'; f.voice = voceItaliana(); f.rate = 1.03;
  let partita = false;
  f.onstart = () => { partita = true; daRidire = ''; $('#sfera').classList.add('parla'); fase('parla'); };
  f.onend = f.onerror = () => { $('#sfera').classList.remove('parla'); if (document.body.dataset.fase === 'parla') fase('pronta'); };
  speechSynthesis.speak(f);
  setTimeout(() => { if (!partita) { daRidire = testo; if (document.body.classList.contains('siri')) $('#s-invito').textContent = '🔊 Tocca per sentire la risposta'; } }, 1500);
}
// il primo tocco «sblocca» la voce (Safari non lascia parlare una pagina finché non la tocchi)
let sbloccata = false;
function sblocca() {
  if (sbloccata || !('speechSynthesis' in window)) return;
  sbloccata = true;
  try { const u = new SpeechSynthesisUtterance(' '); u.volume = 0; speechSynthesis.speak(u); } catch { /* niente */ }
}
function segnaVoce() { $('#b-voce').classList.toggle('spento', !voceAccesa); $('#b-voce').textContent = voceAccesa ? '🔊' : '🔇'; }
$('#b-voce').onclick = () => { voceAccesa = !voceAccesa; salva('voce', voceAccesa); if (!voceAccesa) speechSynthesis.cancel(); segnaVoce(); };

const Riconoscimento = window.SpeechRecognition || window.webkitSpeechRecognition;
// sull'iPhone il riconoscimento di Safari spesso non va nell'app sulla schermata Home: con la chiave Groq si registra
// e trascrive Groq (più affidabile); se il riconoscimento dà errore, la volta dopo si registra
const IPHONE = /iphone|ipad|ipod/i.test(navigator.userAgent);
let ascolto = null, registratore = null, senzaRiconoscimento = false;
$('#b-parla').onclick = async () => {
  speechSynthesis.cancel();
  if (Riconoscimento && !senzaRiconoscimento && !(IPHONE && impostazioni.chiavi.groq)) {  // Chrome su Android: si detta e basta
    if (ascolto) { ascolto.stop(); return; }
    ascolto = new Riconoscimento(); ascolto.lang = 'it-IT'; ascolto.interimResults = false;
    ascolto.onresult = (e) => invia(e.results[0][0].transcript);
    ascolto.onend = () => { ascolto = null; $('#b-parla').classList.remove('registra'); stato('Pronta'); };
    ascolto.onerror = (e) => {
      if (impostazioni.chiavi.groq && e?.error !== 'no-speech') { senzaRiconoscimento = true; aggiungi('avviso', 'Tocca di nuovo 🎤: ti registro e trascrivo io.'); }
      else aggiungi('avviso', 'Non ho sentito: permetti il microfono e riprova.');
    };
    $('#b-parla').classList.add('registra'); stato('Ti ascolto…'); ascolto.start();
    return;
  }
  if (!impostazioni.chiavi.groq || !navigator.mediaDevices) { aggiungi('avviso', 'Per parlarmi serve la chiave Groq (in ⚙️), oppure scrivimi.'); return; }
  if (registratore) { registratore.stop(); return; }  // senza riconoscimento del browser: registra e trascrive Groq
  try {
    const flusso = await navigator.mediaDevices.getUserMedia({ audio: true }), pezzi = [];
    registratore = new MediaRecorder(flusso);
    registratore.ondataavailable = (e) => { if (e.data.size) pezzi.push(e.data); };
    registratore.onstop = async () => {
      fermaMisura();
      flusso.getTracks().forEach((t) => t.stop()); registratore = null; $('#b-parla').classList.remove('registra');
      const fd = new FormData();
      // l'iPhone registra in mp4, Android in webm: il nome del file deve dire il formato giusto, se no non lo legge
      const tipo = pezzi[0]?.type || 'audio/webm';
      fd.append('file', new Blob(pezzi, { type: tipo }), /mp4|aac|m4a/.test(tipo) ? 'voce.m4a' : /ogg/.test(tipo) ? 'voce.ogg' : 'voce.webm');
      fd.append('model', 'whisper-large-v3'); fd.append('language', 'it');
      stato('Sto pensando…');
      try {
        const r = await fetch('https://api.groq.com/openai/v1/audio/transcriptions', { method: 'POST',
          headers: { Authorization: `Bearer ${impostazioni.chiavi.groq}` }, body: fd });
        const t = (await r.json()).text || '';
        if (t.trim()) invia(t); else stato('Pronta');
      } catch { aggiungi('avviso', 'Non sono riuscita a capire il vocale: riprova.'); stato('Pronta'); }
    };
    registratore.start(); $('#b-parla').classList.add('registra'); stato('Ti ascolto… tocca di nuovo per inviare');
    avviaMisura(flusso);
  } catch { aggiungi('avviso', 'Non posso usare il microfono: permettilo nelle impostazioni del browser.'); }
};

// Mentre registra: quanto è forte la voce (la luce sui bordi segue la voce) e quando hai finito di parlare (un secondo
// e mezzo di silenzio dopo aver parlato): allora si ferma da sola, come Siri. Al massimo 25 secondi.
let misura = null;
function avviaMisura(flusso) {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    ctx.resume?.();
    const an = ctx.createAnalyser(); an.fftSize = 1024;
    ctx.createMediaStreamSource(flusso).connect(an);
    const dati = new Uint8Array(an.fftSize), inizio = performance.now();
    let parlato = false, silenzioDa = 0;
    misura = { ctx, attiva: true };
    const giro = () => {
      if (!misura?.attiva) return;
      an.getByteTimeDomainData(dati);
      let s = 0; for (const v of dati) s += (v - 128) * (v - 128);
      const livello = Math.min(1, Math.sqrt(s / dati.length) / 38);
      document.body.style.setProperty('--livello', livello.toFixed(3));
      const t = performance.now();
      if (livello > 0.17) { parlato = true; silenzioDa = 0; } else if (parlato && !silenzioDa) silenzioDa = t;
      if ((parlato && silenzioDa && t - silenzioDa > 1400) || t - inizio > 25000) {
        if (registratore?.state === 'recording') registratore.stop();
        return;
      }
      requestAnimationFrame(giro);
    };
    giro();
  } catch { /* senza misura: si tocca di nuovo per inviare */ }
}
function fermaMisura() {
  if (misura) { misura.attiva = false; try { misura.ctx.close(); } catch { /* niente */ } misura = null; }
  document.body.style.setProperty('--livello', '0');
}

// --- A tutto schermo, come Siri (di base sull'iPhone; anche con ?siri) -----------------------------------------
const PARAMETRI = new URLSearchParams(location.search);
const SU_IPHONE = /iphone|ipad|ipod/i.test(navigator.userAgent);
function mostraSiri(si) { document.body.classList.toggle('siri', si); salva('siri', si); }
function tocca() {
  sblocca();
  if (daRidire) { const t = daRidire; daRidire = ''; parla(t); return; }
  if (document.body.dataset.fase === 'parla') { speechSynthesis.cancel(); fase('pronta'); return; }  // tocchi: si zittisce
  $('#b-parla').click();
}
$('#siri').addEventListener('click', (e) => { if (!e.target.closest('button, input, form, a, code')) tocca(); });
$('#s-sfera').onclick = tocca;
$('#s-chat').onclick = () => mostraSiri(false);
$('#b-siri').onclick = () => mostraSiri(true);
$('#s-imp').onclick = () => mostraPrepara();
$('#s-tastiera').onclick = () => { const f = $('#s-scrivi'); f.hidden = !f.hidden; if (!f.hidden) $('#s-testo').focus(); };
$('#s-scrivi').addEventListener('submit', (e) => { e.preventDefault(); sblocca(); const t = $('#s-testo').value; $('#s-testo').value = ''; invia(t); });
// la scorciatoia per chiamarla come Siri: l'indirizzo che apre Morgana e la fa ascoltare subito
$('#link-scorciatoia').textContent = location.origin + '/solo/?parla=1';
$('#copia-scorciatoia').onclick = () => navigator.clipboard?.writeText(location.origin + '/solo/?parla=1')
  .then(() => { $('#copia-scorciatoia').textContent = 'Copiato ✓'; }).catch(() => {});
$('#guida-siri').hidden = !SU_IPHONE && !PARAMETRI.has('siri');
mostraSiri(leggi('siri', SU_IPHONE || PARAMETRI.has('siri') || PARAMETRI.has('parla')));
fase('pronta');

// --- La prima volta (e ⚙️): nome e chiavi, provate prima di salvarle ------------------------------------------------
function mostraPrepara() {
  $('#c-nome').value = impostazioni.nome || '';
  for (const k of ['groq', 'gemini', 'openrouter']) $(`#c-${k}`).value = impostazioni.chiavi[k] || '';
  $('#prepara').hidden = false;
}
$('#b-impostazioni').onclick = mostraPrepara;
$('#c-chiudi').onclick = () => { $('#prepara').hidden = true; };
new MutationObserver(() => { $('#c-chiudi').hidden = !Object.keys(impostazioni.chiavi || {}).length; })
  .observe($('#prepara'), { attributes: true, attributeFilter: ['hidden'] });
$('#c-salva').onclick = async () => {
  const prova = { nome: $('#c-nome').value.trim(), chiavi: {} };
  for (const k of ['groq', 'gemini', 'openrouter']) { const v = $(`#c-${k}`).value.trim().replace(/\s+/g, ''); if (v) prova.chiavi[k] = v; }
  if (!Object.keys(prova.chiavi).length) { $('#c-errore').textContent = 'Serve almeno una chiave (la Groq è la più semplice).'; return; }
  $('#c-errore').textContent = 'Provo le chiavi…';
  const vecchie = impostazioni; impostazioni = prova;
  const buone = [], cattive = [];
  for (const k of Object.keys(prova.chiavi)) {
    try { await chiedi([{ role: 'user', content: 'Rispondi solo: ok' }], { soloCervello: k, maxToken: 20 }); buone.push(k); }
    catch (e) { cattive.push(`${k} (${/non valida/.test(e.message) ? 'chiave non valida' : 'non risponde'})`); delete prova.chiavi[k]; }
  }
  if (!buone.length) { impostazioni = vecchie; $('#c-errore').textContent = `Nessuna chiave funziona: ${cattive.join(', ')}.`; return; }
  salva('impostazioni', impostazioni);
  $('#c-errore').textContent = cattive.length ? `Salvate. Non funzionano: ${cattive.join(', ')}.` : '';
  $('#prepara').hidden = true;
  if (!storico.length) {
    const saluto = `Ciao${impostazioni.nome ? ' ' + impostazioni.nome : ''}! Sono Morgana, la tua assistente. Scrivimi o tocca 🎤 e parlami.`;
    aggiungi('lei', saluto); parla(saluto);
  }
};

// --- Avvio ---------------------------------------------------------------------------------------------------------
segnaVoce();
if ('speechSynthesis' in window) speechSynthesis.onvoiceschanged = () => {};
for (const m of storico.slice(-12)) aggiungi(m.role === 'user' ? 'tu' : 'lei', m.content);
if (!Object.keys(impostazioni.chiavi || {}).length) mostraPrepara();
else if (!storico.length) aggiungi('lei', `Ciao${impostazioni.nome ? ' ' + impostazioni.nome : ''}! Tocca e parlami, oppure scrivimi.`);
if ('serviceWorker' in navigator && isSecureContext) navigator.serviceWorker.register('/solo/sw.js', { scope: '/solo/' }).catch(() => {});
// --- Installarla come app dal browser ---------------------------------------------------------------------------------
// Su Android Chrome la installa come un'app vera (icona, finestra sua, nell'elenco delle app) senza scaricare un file
// e quindi senza gli avvisi delle app «sconosciute». Su iPhone si fa con Condividi → «Aggiungi alla schermata Home».
const GIA_APP = matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
const SU_ANDROID = /android/i.test(navigator.userAgent);
function offriInstalla() {
  if (GIA_APP || (leggi('installa_via', false) && !PARAMETRI.has('installa'))) return;
  $('#installa-app').hidden = false;
}
addEventListener('installabile', offriInstalla);
if (window.richiestaInstalla) offriInstalla();
$('#b-installa').onclick = async () => {
  const richiesta = window.richiestaInstalla;
  if (!richiesta) return;
  richiesta.prompt();
  const { outcome } = await richiesta.userChoice.catch(() => ({ outcome: 'errore' }));
  window.richiestaInstalla = null;
  if (outcome === 'accepted') $('#installa-app').hidden = true;
};
$('#installa-via').onclick = () => { $('#installa-app').hidden = true; salva('installa_via', true); };
addEventListener('appinstalled', () => {
  $('#installa-app').hidden = true;
  aggiungi('lei', 'Fatto: ora mi trovi tra le app, con la mia icona. Aprimi da lì.');
});
// arrivati da «Installa senza avvisi» con un browser che non fa la richiesta da solo: i due tocchi a mano
if (PARAMETRI.has('installa') && !GIA_APP) {
  setTimeout(() => {
    if (window.richiestaInstalla) return;
    $('#installa-testo').innerHTML = SU_IPHONE
      ? '📲 Tocca <b>Condividi</b> (il quadrato con la freccia) → <b>«Aggiungi alla schermata Home»</b>.'
      : '📲 Apri il menu <b>⋮</b> del browser (in alto a destra) → <b>«Installa app»</b> o <b>«Aggiungi a schermata Home»</b>.';
    $('#b-installa').hidden = true;
    $('#installa-app').hidden = false;
  }, SU_ANDROID ? 3000 : 600);
}

// aperta dalla scorciatoia («Ehi Siri, Morgana», due tocchi sul retro, tasto Azione): ascolta subito
if (PARAMETRI.has('parla') && Object.keys(impostazioni.chiavi || {}).length) {
  mostraSiri(true);
  setTimeout(() => $('#b-parla').click(), 450);
}

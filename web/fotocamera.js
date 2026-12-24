// Il telefono fa da webcam al PC: finché questa pagina è aperta, le finestre di Morgana sul PC che vogliono una
// telecamera (l'ologramma, «Modella con le mani», le finestre con le mani) usano questa, senza toccare altro.
// Il video va dritto alla finestra del PC (WebRTC, come una videochiamata); se le due reti non si raggiungono così,
// passa da Morgana sul PC un'immagine alla volta (JPEG), più leggera o più nitida secondo quanto regge il collegamento.
// 📸 «Fanne un 3D»: la foto (di un oggetto o di una persona) va al PC, che ne fa un modello 3D e lo apre nell'ologramma.
// Se il telefono è coricato ma il suo schermo resta in piedi (rotazione bloccata), le immagini escono girate: il verso
// giusto lo dice la gravità, e il PC (o la foto) si raddrizza da solo.
(() => {
  const $ = (s) => document.querySelector(s);
  const video = $('#video'), PARAMETRI = new URLSearchParams(location.search);
  const PER = { ologramma: '🛸 l\'ologramma', modella: '🖐️ «Modella con le mani»', finestre: '🪟 le finestre con le mani' };
  let flusso = null, pc = null, canale = null, mittente = null, ws = null, giro = 0;
  let lato = PARAMETRI.get('lato') === 'environment' ? 'environment' : 'user';
  let per = PER[PARAMETRI.get('per')] ? PARAMETRI.get('per') : 'ologramma';
  let blocco = null, tempoNota = null, chiusa = false, dalVivo = false;

  function stato(testo, tipo = '') {
    $('#stato span').textContent = testo;
    $('#stato').className = tipo;
  }
  function nota(testo, secondi = 7) {
    const n = $('#nota'); n.textContent = testo; n.style.opacity = 1;
    clearTimeout(tempoNota); tempoNota = setTimeout(() => { n.style.opacity = 0; }, secondi * 1000);
  }
  async function json(url, opzioni) {
    const r = await fetch(url, opzioni);
    if (!r.ok) throw new Error(String(r.status));
    return r.json();
  }
  const manda = (url, dati) => json(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(dati || {}) });
  const aspetta = (ms) => new Promise((r) => setTimeout(r, ms));
  const allaFinestra = (d) => {  // un messaggio alla pagina del PC, dal filo che c'è
    const testo = JSON.stringify(d);
    try { if (canale?.readyState === 'open') { canale.send(testo); return; } } catch { /* l'altro */ }
    if (ws?.readyState === 1) ws.send(testo);
  };

  async function accendi() {
    const nuovo = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: lato, width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 30 } }, audio: false });
    const traccia = nuovo.getVideoTracks()[0];
    traccia.contentHint = 'motion';  // conta il movimento delle mani, più dei dettagli fermi
    if (mittente) await mittente.replaceTrack(traccia).catch(() => {});
    if (flusso) flusso.getTracks().forEach((t) => t.stop());
    flusso = nuovo;
    video.srcObject = flusso;
    video.classList.toggle('specchio', lato === 'user');
    await video.play().catch(() => {});
    gira = daGirare(); allaFinestra({ lato, gira });
    girato();
  }
  function girato() {  // in piedi il PC (che è largo) vedrebbe una striscia: meglio appoggiarlo di lato
    const inPiedi = gira % 180 ? video.videoWidth > video.videoHeight : video.videoHeight > video.videoWidth;
    if (video.videoWidth && inPiedi) nota('↻ Gira il telefono in orizzontale: il PC vede più largo e le mani stanno sempre dentro.', 9);
  }

  // --- Com'è tenuto il telefono -----------------------------------------------------------------------------------------
  // `gira`: di quanti gradi, in senso orario, va girata l'immagine della fotocamera per averla dritta (di solito 0)
  let gravita = null, gira = 0, giraDa = 0;
  const VERSO = /iPhone|iPad|iPod/.test(navigator.userAgent) ? -1 : 1;  // lì la gravità ha il segno opposto
  function daGirare() {
    if (!gravita || Math.hypot(gravita.x, gravita.y) < 5) return gira;  // sdraiato sul tavolo: vale il verso di prima
    const vero = Math.atan2(gravita.x, gravita.y) * 180 / Math.PI;
    const d = (((vero - (screen.orientation?.angle ?? window.orientation ?? 0)) % 360) + 360) % 360;
    const quarto = Math.round(d / 90) * 90;
    if (Math.abs(d - quarto) > 32) return gira;  // a metà strada: non si cambia idea
    return (lato === 'user' ? quarto : 360 - quarto) % 360;
  }
  addEventListener('devicemotion', ({ accelerationIncludingGravity: g }) => {
    if (!g || g.x == null || g.y == null) return;
    const x = g.x * VERSO, y = g.y * VERSO;
    gravita = gravita ? { x: gravita.x * 0.85 + x * 0.15, y: gravita.y * 0.85 + y * 0.15 } : { x, y };
    const nuovo = daGirare(), ora = performance.now();
    if (nuovo === gira) { giraDa = 0; return; }
    if (!giraDa) giraDa = ora;
    if (ora - giraDa > 500) { gira = nuovo; giraDa = 0; allaFinestra({ gira }); }
  });

  // --- La strada che passa dal PC ------------------------------------------------------------------------------------------
  // Un video compresso (dieci volte più leggero delle foto), oppure, se questo telefono non sa farlo, un'immagine alla volta.
  // Quanto ci mettono le conferme dice quanto regge il collegamento: `minimo` è il viaggio a strada libera; se ci mettono
  // molto di più c'è la coda e si rimpicciolisce, se no si fa più nitido. In viaggio ne stanno quanti ne servono per non
  // aspettare le conferme, mai di più: il ritardo non cresce. Se una conferma si perde, dopo un secondo si riparte lo stesso.
  const MISURE = [[416, 0.45, 350e3], [544, 0.5, 600e3], [640, 0.55, 900e3], [800, 0.6, 1.4e6], [960, 0.66, 2e6]];
  const riserva = { attiva: false, livello: 2, viaggio: [], ritardo: 0, minimo: 0, cambiato: 0, occupato: false, tela: null, ultima: -1, modo: 'jpeg', detto: 0 };
  const inViaggio = () => Math.min(8, Math.max(2, Math.ceil(((riserva.minimo || 60) + 40) / 33)));

  const video1 = { enc: null, codec: '', misura: '', intero: true, via: 0 };
  async function scegliVideo(leggibili) {  // il formato che questo telefono sa fare in fretta e il PC sa leggere
    if (!window.VideoEncoder || !window.VideoFrame || !Array.isArray(leggibili)) return '';
    for (const codec of leggibili) {
      try { if ((await VideoEncoder.isConfigSupported(formatoVideo(codec, 640, 360, 900e3))).supported) return codec; } catch { /* il prossimo */ }
    }
    return '';
  }
  const formatoVideo = (codec, width, height, bitrate) => ({ codec, width, height, bitrate, framerate: 30, latencyMode: 'realtime', bitrateMode: 'variable', ...(codec.startsWith('avc') ? { avc: { format: 'annexb' } } : {}) });
  function spegniVideo() { const e = video1.enc; video1.enc = null; video1.misura = ''; try { e?.close(); } catch { /* già chiuso */ } }
  function senzaVideo() { spegniVideo(); video1.codec = ''; riserva.modo = 'jpeg'; riserva.viaggio = []; }
  function mandaPezzo(pezzo) {
    if (!riserva.attiva || ws?.readyState !== 1) return;
    const dati = new Uint8Array(pezzo.byteLength + 5), v = new DataView(dati.buffer);
    v.setUint8(0, pezzo.type === 'key' ? 1 : 0); v.setUint32(1, Math.round(pezzo.timestamp / 1000) >>> 0);
    pezzo.copyTo(dati.subarray(5)); ws.send(dati);
  }
  function fotogrammaVideo(ora) {
    const r = riserva, [largo, , bit] = MISURE[r.livello], s = Math.min(1, largo / Math.max(video.videoWidth, video.videoHeight));
    const W = Math.round(video.videoWidth * s / 16) * 16, H = Math.round(video.videoHeight * s / 2) * 2, misura = `${W}x${H}`;
    if (!video1.enc || video1.enc.state === 'closed') {
      video1.enc = new VideoEncoder({ output: mandaPezzo, error: () => senzaVideo() });
      video1.misura = ''; video1.intero = true;
    }
    if (video1.misura !== misura) { video1.enc.configure(formatoVideo(video1.codec, W, H, bit)); video1.misura = misura; video1.intero = true; }
    if (video1.enc.encodeQueueSize > 1) return;
    const f = new VideoFrame(video, { timestamp: Math.round(ora * 1000) });  // a rimpicciolirlo ci pensa chi lo comprime
    video1.enc.encode(f, { keyFrame: video1.intero }); f.close(); video1.intero = false;
    r.viaggio.push(ora);
  }
  function ancora(si) {
    if (si === riserva.attiva) return;
    riserva.attiva = si; riserva.viaggio = []; riserva.occupato = false; riserva.minimo = 0; riserva.ritardo = 0; riserva.cambiato = performance.now();
    if (si) prossima(); else spegniVideo();
  }
  function prossima() {
    if (!riserva.attiva || chiusa) return;
    let fatto = false;  // a ogni fotogramma nuovo; se il telefono non li segnala (schermo occupato), comunque ogni tanto
    const vai = () => { if (fatto) return; fatto = true; clearTimeout(t); fotogramma(); prossima(); };
    const t = setTimeout(vai, video.requestVideoFrameCallback ? 120 : 33);
    video.requestVideoFrameCallback?.(vai);
  }
  async function fotogramma() {
    const ora = performance.now(), r = riserva;
    if (r.viaggio.length && ora - r.viaggio[0] > 1000) { r.viaggio = []; r.livello = Math.max(0, r.livello - 1); }
    if (r.occupato || r.viaggio.length >= inViaggio() || ws?.readyState !== 1 || !video.videoWidth || video.currentTime === r.ultima) return;
    r.ultima = video.currentTime;
    if (video1.codec) { try { fotogrammaVideo(ora); return; } catch { senzaVideo(); } }  // non ci riesce: si va avanti con le immagini
    r.occupato = true;
    try {
      const [largo, qualita] = MISURE[r.livello], s = Math.min(1, largo / Math.max(video.videoWidth, video.videoHeight));
      const W = Math.round(video.videoWidth * s / 2) * 2, H = Math.round(video.videoHeight * s / 2) * 2;
      if (!r.tela) r.tela = window.OffscreenCanvas ? new OffscreenCanvas(W, H) : document.createElement('canvas');
      if (r.tela.width !== W || r.tela.height !== H) { r.tela.width = W; r.tela.height = H; }
      r.tela.getContext('2d', { alpha: false }).drawImage(video, 0, 0, W, H);
      const b = r.tela.convertToBlob ? await r.tela.convertToBlob({ type: 'image/jpeg', quality: qualita })
        : await new Promise((ok) => r.tela.toBlob(ok, 'image/jpeg', qualita));
      const dati = await b.arrayBuffer();
      if (r.attiva && ws?.readyState === 1) { ws.send(dati); r.viaggio.push(ora); }
    } catch { /* un'immagine persa */ } finally { r.occupato = false; }
  }
  function confermata() {
    const r = riserva, da = r.viaggio.shift(), ora = performance.now();
    if (!da) return;
    r.ritardo = r.ritardo ? r.ritardo * 0.8 + (ora - da) * 0.2 : ora - da;
    r.minimo = r.minimo ? Math.min(r.minimo + 0.15, ora - da) : ora - da;  // la rete può cambiare: risale piano
    if (ora - r.detto > 5000) { r.detto = ora; allaFinestra({ misura: { ritardo: Math.round(r.ritardo), modo: r.modo } }); }
    if (ora - r.cambiato < 1500) return;
    const coda = r.ritardo - r.minimo;
    if ((coda > 70 || r.ritardo > 420) && r.livello > 0) { r.livello--; r.cambiato = ora; r.ritardo = 0; r.salito = 0; }
    else if (coda < 28 && r.livello < MISURE.length - 1 && ora - r.cambiato > (r.salito ? 6000 : 2500)) { r.livello++; r.salito = 1; r.cambiato = ora; r.ritardo = 0; }
  }

  function apriFilo(id, mio) {
    try { ws?.close(); } catch { /* già chiuso */ }
    const w = ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws/fotocamera?parte=telefono&id=${id}`);
    w.onmessage = ({ data }) => {
      if (w !== ws || typeof data !== 'string') return;
      if (data === 'k') { confermata(); return; }
      let d;
      try { d = JSON.parse(data); } catch { return; }
      if (d.insieme) w.send(JSON.stringify({ lato, gira }));
      if (d.vai) scegliVideo(d.video).then((codec) => {
        if (w !== ws) return;
        video1.codec = codec; video1.intero = true; riserva.modo = codec || 'jpeg';
        if (codec) w.send(JSON.stringify({ formato: codec }));
        ancora(true); vivo(mio);
      });
      if (d.intero) video1.intero = true;
      if (d.basta) ancora(false);
      if (d.solo) { ancora(false); if (dalVivo && mio === giro) finita(); }  // la finestra del PC si è chiusa
    };
    w.onclose = () => { if (w === ws) { ancora(false); ws = null; } };
  }
  function vivo(mio) {
    if (mio !== giro || chiusa) return;
    dalVivo = true;
    $('#riprova').hidden = true;
    stato('Il PC vede la fotocamera: muovi le mani davanti al telefono.', 'dal-vivo');
    setTimeout(seguiVoce, 1200);
  }
  // La finestra sul PC si è chiusa: la fotocamera resta pronta per la prossima, come una webcam collegata
  function finita() {
    if (chiusa || !dalVivo) return;
    dalVivo = false;
    attendi('Il PC ha chiuso la finestra. La fotocamera resta pronta: riaprila quando vuoi, sul PC o da qui sotto.');
  }

  function indirizziPronti(ms = 1200) {
    if (pc.iceGatheringState === 'complete') return Promise.resolve();
    return new Promise((fatto) => {
      const fine = () => { pc?.removeEventListener('icegatheringstatechange', controlla); clearTimeout(t); fatto(); };
      const controlla = () => { if (pc?.iceGatheringState === 'complete') fine(); };
      const t = setTimeout(fine, ms);
      pc.addEventListener('icegatheringstatechange', controlla);
    });
  }

  // aspetta che una finestra del PC chieda la fotocamera, e gliela dà
  async function attendi(testo) {
    const mio = ++giro;
    chiudiCollegamento();
    stato(testo, 'pronta');
    while (mio === giro && !chiusa) {
      let r = null;
      try { r = await json('/api/fotocamera/richiesta'); } catch { await aspetta(3000); continue; }
      if (mio !== giro || chiusa) return;
      if (!r.ok) continue;
      collega({ apri: false });
      return;
    }
  }
  function chiudiCollegamento() {
    ancora(false);
    const w = ws; ws = null;
    try { w?.close(); } catch { /* già chiuso */ }
    try { pc?.close(); } catch { /* già chiusa */ }
    pc = null; canale = null; mittente = null;
  }

  // apri: sul PC si apre la finestra scelta (se nessuna sta già aspettando); subito: anche se ce n'è una aperta
  async function collega({ apri = true, subito = false } = {}) {
    const mio = ++giro;
    dalVivo = false;
    $('#riprova').hidden = true;
    chiudiCollegamento();
    stato('Mi presento al PC…');
    let stun = [];
    try {
      stun = (await json('/api/fotocamera/stato')).stun || [];
    } catch {
      stato('Il PC non risponde: apri Morgana sul PC (e qui l\'app collegata al PC).', 'errore'); $('#riprova').hidden = false; return;
    }
    if (mio !== giro || chiusa) return;
    pc = new RTCPeerConnection({ iceServers: stun.map((urls) => ({ urls })) });
    const p = pc;
    canale = pc.createDataChannel('info');
    canale.onopen = () => allaFinestra({ lato, gira });
    mittente = pc.addTransceiver(flusso.getVideoTracks()[0], { direction: 'sendonly', streams: [flusso] }).sender;
    pc.onconnectionstatechange = () => {
      if (mio !== giro || chiusa || p !== pc) return;
      const s = p.connectionState;
      if (s === 'connected') {
        vivo(mio);
        const m = mittente.getParameters();  // fluido prima che nitido: le mani si seguono meglio
        m.encodings = m.encodings?.length ? m.encodings : [{}];
        m.encodings[0].maxBitrate = 2_500_000; m.encodings[0].maxFramerate = 30;
        m.degradationPreference = 'maintain-framerate';
        mittente.setParameters(m).catch(() => {});
      } else if (s === 'failed' || s === 'disconnected') {
        setTimeout(() => { if (mio === giro && p.connectionState !== 'connected' && !riserva.attiva && dalVivo) finita(); }, 6000);
      }
    };
    await pc.setLocalDescription(await pc.createOffer());
    await indirizziPronti();
    if (mio !== giro || chiusa) return;
    let id;
    try {
      const r = await manda('/api/fotocamera/offerta', { sdp: pc.localDescription.sdp, lato, per: apri ? per : '', subito });
      id = r.id;
    } catch {
      stato('Il PC non ha ricevuto la fotocamera: riprova.', 'errore'); $('#riprova').hidden = false; return;
    }
    apriFilo(id, mio);
    stato(apri ? `Apro ${PER[per]} sul PC…` : 'Mi collego al PC…');
    for (let i = 0; i < 4 && mio === giro && !chiusa; i++) {  // fino a circa 100 secondi
      let r = null;
      try { r = await json(`/api/fotocamera/risposta?id=${id}`); } catch { await aspetta(2000); }
      if (mio !== giro || chiusa) return;
      if (r?.ok) {
        await p.setRemoteDescription({ type: 'answer', sdp: r.sdp }).catch(() => {});
        if (!dalVivo) stato('Mi collego al PC…');
        setTimeout(() => {
          if (mio === giro && !chiusa && !dalVivo) {
            stato('Il video non arriva al PC: controlla che Morgana sul PC sia aperta e riprova.', 'errore');
            $('#riprova').hidden = false;
          }
        }, 15000);
        return;
      }
      if (dalVivo) return;
      if (!apri) { attendi('La fotocamera è pronta: aprila sul PC o da qui sotto.'); return; }  // chi la voleva non c'è più
    }
    if (mio === giro && !chiusa) { stato('Il PC non ha risposto: Morgana è aperta sul PC?', 'errore'); $('#riprova').hidden = false; }
  }

  // --- 📸 La foto per il 3D -----------------------------------------------------------------------------------------------
  // Il modello nasce tutto da questa foto: si scatta con la fotocamera vera (molto più nitida del video), dritta, e prima
  // di mandarla la si vede, con un consiglio se è scura, mossa o tagliata.
  const FOTO_LATO = 2400;
  const tela = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; };
  function grigi(sorgente, w, h) {
    const c = tela(w, h), x = c.getContext('2d', { willReadFrequently: true });
    x.drawImage(sorgente, 0, 0, w, h);
    const d = x.getImageData(0, 0, w, h).data, g = new Float32Array(w * h);
    for (let i = 0; i < g.length; i++) g[i] = d[i * 4] * 0.3 + d[i * 4 + 1] * 0.59 + d[i * 4 + 2] * 0.11;
    return g;
  }
  function nitidezza(sorgente) {  // quanto sono netti i bordi (una foto mossa ne ha pochi), qualunque sia la luce
    const w = 240, h = Math.max(2, Math.round(240 * (sorgente.height || sorgente.videoHeight) / (sorgente.width || sorgente.videoWidth)));
    const g = grigi(sorgente, w, h);
    let somma = 0, luce = 0, n = 0;
    for (let y = 1; y < h - 1; y++) {
      for (let x = 1; x < w - 1; x++) {
        const i = y * w + x, l = 4 * g[i] - g[i - 1] - g[i + 1] - g[i - w] - g[i + w];
        somma += l * l; luce += g[i]; n++;
      }
    }
    luce /= n;
    return { netta: Math.sqrt(somma / n) / Math.max(20, luce), luce };
  }
  function girata(sorgente, gradi, latoMassimo = FOTO_LATO) {
    const w = sorgente.width || sorgente.videoWidth, h = sorgente.height || sorgente.videoHeight;
    const s = Math.min(1, latoMassimo / Math.max(w, h)), W = Math.round(w * s), H = Math.round(h * s);
    const c = gradi % 180 ? tela(H, W) : tela(W, H), x = c.getContext('2d', { alpha: false });
    x.imageSmoothingQuality = 'high';
    x.translate(c.width / 2, c.height / 2); x.rotate(gradi * Math.PI / 180);
    x.drawImage(sorgente, -W / 2, -H / 2, W, H);
    return c;
  }
  function comeIlVideo(foto, fermo) {  // certi telefoni salvano la foto girata rispetto al video: si mette nello stesso verso
    const N = 24, base = grigi(fermo, N, N);
    const centra = (v) => { let m = 0; for (const n of v) m += n; m /= v.length; return v.map((n) => n - m); };
    const b = centra(base);
    let migliore = { voto: -Infinity, gradi: 0 };
    for (const gradi of [0, 90, 180, 270]) {
      const g = girata(foto, gradi, 400);
      if ((g.width > g.height) !== (fermo.width > fermo.height)) continue;
      const a = centra(grigi(g, N, N));
      let ab = 0, aa = 0, bb = 0;
      for (let i = 0; i < a.length; i++) { ab += a[i] * b[i]; aa += a[i] * a[i]; bb += b[i] * b[i]; }
      const voto = ab / Math.sqrt(aa * bb || 1);
      if (voto > migliore.voto) migliore = { voto, gradi };
    }
    return migliore.gradi;
  }
  async function scatta() {  // → la foto migliore che si riesce a fare, nel verso del video
    let fermo = null, meglio = -1;
    for (let i = 0; i < 5; i++) {  // tra cinque fotogrammi il più nitido: serve comunque, se la foto vera non riesce
      const f = girata(video, 0), n = nitidezza(f).netta;
      if (n > meglio) { meglio = n; fermo = f; }
      await aspetta(45);
    }
    try {
      const traccia = flusso.getVideoTracks()[0];
      if (!window.ImageCapture || !traccia) return fermo;
      const foto = await Promise.race([new ImageCapture(traccia).takePhoto(), aspetta(5000).then(() => null)]);
      if (!foto) return fermo;
      const img = await createImageBitmap(foto);
      if (Math.max(img.width, img.height) <= Math.max(fermo.width, fermo.height)) return fermo;
      return girata(img, comeIlVideo(img, fermo));
    } catch { return fermo; }
  }
  async function contoAllaRovescia() {
    const n = $('#conto');
    for (const k of [3, 2, 1]) { n.textContent = k; n.hidden = false; await aspetta(800); if (chiusa) break; }
    n.hidden = true;
  }
  function rivedi(foto) {  // → true: va bene; false: la rifà
    const { netta, luce } = nitidezza(foto), consigli = [];
    if (luce < 62) consigli.push('🔦 È scura: metti una luce davanti (non dietro).');
    if (netta < 0.045) consigli.push('🤚 Sembra mossa: tieni fermo il telefono.');
    $('#rivedi img').src = foto.toDataURL('image/jpeg', 0.8);
    $('#rivedi p').textContent = consigli.length ? consigli.join(' ')
      : 'Il soggetto è tutto dentro e si vede bene? Se è una persona ne faccio un busto.';
    $('#rivedi').hidden = false;
    return new Promise((ok) => {
      $('#rifai').onclick = () => { $('#rivedi').hidden = true; ok(false); };
      $('#vabene').onclick = () => { $('#rivedi').hidden = true; ok(true); };
    });
  }
  async function fanneUn3D() {
    if (!video.videoWidth) return;
    const b = $('#foto3d'); b.disabled = true;
    $('#mirino').classList.add('acceso');
    try {
      if (lato === 'user') await contoAllaRovescia();  // il tempo di mettersi in posa
      if (chiusa) return;
      const foto = girata(await scatta(), gira);  // com'è davvero (non specchiata come nell'anteprima) e dritta
      $('#lampo').style.opacity = 0.8; setTimeout(() => { $('#lampo').style.opacity = 0; }, 120);
      try { navigator.vibrate?.(30); } catch { /* niente vibrazione */ }
      if (!await rivedi(foto)) return;
      // dritta: il telefono sapeva com'era tenuto, quindi l'ha già raddrizzata lui
      const r = await manda('/api/fotocamera/foto3d', { immagine: foto.toDataURL('image/jpeg', 0.93), dritta: !!gravita });
      nota(r.ok ? '📸 Mandata! Il PC fa il modello 3D (qualche minuto) e te lo apre nell\'ologramma: ti avviso quando è pronto.'
                : `📸 ${r.errore || 'Non è riuscita.'}`, 9);
    } catch { nota('📸 La foto non è arrivata al PC: riprova.', 6); } finally {
      $('#mirino').classList.remove('acceso'); b.disabled = false;
    }
  }

  // --- 🎙️ I comandi a voce ------------------------------------------------------------------------------------------------
  // Le mani lavorano davanti al telefono, che è la cosa più vicina a chi parla: finché sul PC c'è un modello tra le mani,
  // sente lui «più grande», «gonfia», «annulla»… Le frasi vanno solo al PC, che le capisce da sé. Il tasto lo spegne.
  const VOCE = 'fotocamera_voce';
  const leggi = () => { try { return localStorage.getItem(VOCE) !== 'no'; } catch { return true; } };
  let vuoleVoce = leggi(), orecchio = null, apre = false, detta = false;
  function tastoVoce(perche = '') {
    const b = $('#voce'), acceso = !!orecchio;
    b.setAttribute('aria-pressed', String(vuoleVoce));
    b.classList.toggle('acceso', acceso);
    b.querySelector('i').textContent = vuoleVoce ? '🎙️' : '🔇';
    b.querySelector('span').textContent = !vuoleVoce ? 'Voce spenta' : acceso ? 'Ti sento' : 'Voce';
    b.title = perche || (vuoleVoce ? 'Sento i comandi a voce mentre modelli: tocca per spegnere' : 'Tocca per comandare anche a voce');
  }
  function zitto() { orecchio?.ferma(); orecchio = null; tastoVoce(); }
  async function seguiVoce() {
    let r = null;
    if (dalVivo && !chiusa) r = await json(`/api/mani/frase?sento=${orecchio ? 1 : 0}`).catch(() => null);
    const serve = !!(r?.ok && r.dove && vuoleVoce && dalVivo && !chiusa);
    if (!serve) { if (orecchio) { zitto(); json('/api/mani/frase?sento=0').catch(() => {}); } return; }
    if (orecchio || apre) return;
    apre = true;
    try {
      const { orecchioMani } = await import('/static/orecchio_mani.js');
      const o = await orecchioMani({ dove: 'pc', suFrase: (d) => {
        if (d.id) { nota(`🎙️ «${d.frase}»`, 2); try { navigator.vibrate?.(12); } catch { /* niente vibrazione */ } } else if (d.forse) nota(`🎙️ Forse volevi dire «${d.forse}»?`, 3);
      } });
      if (chiusa || !dalVivo || !vuoleVoce) { o.ferma(); return; }
      orecchio = o; tastoVoce();
      if (!detta) { detta = true; nota('🎙️ Con le mani occupate dillo: «più grande», «gira a destra», «annulla»…', 6); }
      json('/api/mani/frase?sento=1').catch(() => {});
    } catch (e) { vuoleVoce = false; tastoVoce(e?.message || ''); nota(`🎙️ ${e?.message || 'Non riesco a sentirti'}.`, 6); } finally { apre = false; }
  }
  $('#voce').onclick = () => {
    vuoleVoce = !vuoleVoce;
    try { localStorage.setItem(VOCE, vuoleVoce ? 'si' : 'no'); } catch { /* vale per questa volta */ }
    if (!vuoleVoce) { zitto(); json('/api/mani/frase?sento=0').catch(() => {}); } else { tastoVoce(); seguiVoce(); }
  };
  tastoVoce();
  setInterval(seguiVoce, 4000);

  async function tieniAcceso() {
    try { blocco = await navigator.wakeLock?.request('screen'); } catch { /* lo schermo si spegnerà da solo */ }
  }
  function smetti() {
    allaFinestra({ fine: true });
    chiusa = true; giro++; zitto();
    chiudiCollegamento();
    flusso?.getTracks().forEach((t) => t.stop());
    blocco?.release?.().catch(() => {});
    manda('/api/fotocamera/fine', {}).catch(() => {});
    const torna = PARAMETRI.get('torna') || '';
    location.href = /^\/(?![/\\])/.test(torna) ? torna : '/telefono';
  }

  function scegli(quale) {
    per = quale;
    document.querySelectorAll('#per button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.per === per)));
  }
  document.querySelectorAll('#per button').forEach((b) => {
    b.onclick = () => { scegli(b.dataset.per); if (flusso) collega({ apri: true, subito: true }); };
  });
  scegli(per);
  $('#cambia').onclick = async () => {
    lato = lato === 'user' ? 'environment' : 'user';
    try { await accendi(); } catch { nota('Non riesco ad accendere l\'altra fotocamera.'); }
  };
  $('#foto3d').onclick = () => fanneUn3D();
  $('#riprova').onclick = () => (flusso ? collega() : avvia());
  $('#smetti').onclick = () => smetti();
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible' && !chiusa) tieniAcceso(); });
  addEventListener('pagehide', () => { if (!chiusa) { allaFinestra({ fine: true }); chiusa = true; zitto(); chiudiCollegamento(); } });
  addEventListener('orientationchange', () => setTimeout(girato, 800));

  async function avvia() {
    if (!navigator.mediaDevices?.getUserMedia || !window.RTCPeerConnection) {
      stato('Qui la fotocamera non si può prestare: apri questa pagina dall\'app di Morgana.', 'errore'); return;
    }
    $('#riprova').hidden = true;
    try { await accendi(); } catch {
      stato('Non riesco ad accendere la fotocamera (permesso negato?).', 'errore'); $('#riprova').hidden = false; return;
    }
    tieniAcceso();
    if (video.videoWidth >= video.videoHeight) nota('Appoggia il telefono davanti a te: sul PC vedi quello che vede lui e le tue mani comandano il modello.', 9);
    collega();
  }
  window.__fotocamera = { riserva, MISURE, scatta, girata, comeIlVideo, get gira() { return gira; }, get dalVivo() { return dalVivo; }, get ws() { return ws; }, get pc() { return pc; }, get orecchio() { return orecchio; } };  // per le prove
  avvia();
})();

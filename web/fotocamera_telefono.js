// La fotocamera del telefono per le pagine del PC (l'ologramma, «Modella con le mani»), come se fosse una webcam.
// Il PC la chiede (se la pagina «Webcam per il PC» è già aperta sul telefono parte da sola, se no al telefono arriva
// l'avviso) e il telefono la offre. Il video ha due strade: dritto dal telefono a questa pagina (WebRTC, come una
// videochiamata) oppure, se telefono e PC non si raggiungono così, un'immagine alla volta passando da Morgana sul PC.
// La seconda parte da sola dopo un paio di secondi; se poi quella diretta arriva, si passa a quella (è più nitida).
// Chi usa il video non si accorge del cambio: `flusso` è sempre lo stesso. Nessuna immagine viene salvata.
// Se il telefono è coricato ma il suo schermo non gira, dice lui di quanto raddrizzare l'immagine (`gira`).
const ATTESA_DIRETTA = 2200, ATTESA_TOTALE = 20000;

async function json(url, opzioni) {
  const r = await fetch(url, opzioni);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}
const manda = (url, dati) => json(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(dati || {}) });

// la descrizione completa con tutti gli indirizzi (senza scambiarli uno alla volta: due messaggi in tutto)
function indirizziPronti(pc, ms = 2000) {
  if (pc.iceGatheringState === 'complete') return Promise.resolve();
  return new Promise((fatto) => {
    const fine = () => { pc.removeEventListener('icegatheringstatechange', controlla); clearTimeout(t); fatto(); };
    const controlla = () => { if (pc.iceGatheringState === 'complete') fine(); };
    const t = setTimeout(fine, ms);
    pc.addEventListener('icegatheringstatechange', controlla);
  });
}

// Chiede la fotocamera al telefono e aspetta che arrivi. stato(testo): a che punto siamo. Restituisce
// { flusso, lato, via, chiudi(), suFine(fn), suLato(fn) }; un errore se l'utente annulla (segnale) o se non si collega.
export async function dalTelefono({ stato = () => {}, segnale = null } = {}) {
  const chiesta = await manda('/api/fotocamera/chiedi');
  stato(chiesta.pronto ? '📱 Il telefono è già pronto: mi collego…' : chiesta.telefono
    ? '📱 Sul telefono tocca l\'avviso «📷 Fotocamera per il PC» (oppure, nell\'app: menu → 📡 Webcam per il PC).'
    : '📱 Apri l\'app di Morgana sul telefono: menu → 📡 Webcam per il PC.');
  let ultimo = 0;
  for (;;) {
    if (segnale?.aborted) throw new Error('annullato');
    let o;
    try { o = await json(`/api/fotocamera/offerta?dopo=${ultimo}`, { signal: segnale || undefined }); } catch (e) {
      if (segnale?.aborted) throw new Error('annullato');
      await new Promise((r) => setTimeout(r, 2000));
      continue;
    }
    if (!o.ok) continue;
    ultimo = o.id;
    stato('📱 Il telefono ha risposto: mi collego…');
    try { return await collega(o, stato, segnale); } catch (e) {
      if (segnale?.aborted) throw new Error('annullato');
      stato(`📱 ${e.message || 'Il collegamento non è riuscito'}: riprova dal telefono.`);
    }
  }
}

// le immagini che passano dal PC: ognuna si disegna su una tela, e la tela fa da telecamera. La tela ha la forma del
// video (dritto o di lato) e un lato lungo sempre uguale: quando il telefono si gira se ne fa una nuova, se no il video
// resterebbe tagliato nella forma di prima
const LATO_TELA = 960;
// dove il browser sa farlo, un fotogramma arrivato diventa subito una telecamera, senza passare da una tela (che aggiunge ritardo)
function telecameraDiretta() {
  if (!window.MediaStreamTrackGenerator || !window.VideoFrame) return null;
  const traccia = new MediaStreamTrackGenerator({ kind: 'video' }), penna = traccia.writable.getWriter();
  let ultimo = 0;
  const metti = async (immagine, w, h) => {  // sempre grande uguale: chi guarda non si accorge quando il telefono cambia misura
    const s = LATO_TELA / Math.max(w, h), quando = ultimo = Math.max(ultimo + 1, Math.round(performance.now() * 1000));
    const f = new VideoFrame(immagine, { timestamp: quando, displayWidth: Math.round(w * s / 2) * 2, displayHeight: Math.round(h * s / 2) * 2 });
    try { await penna.write(f); } catch { f.close(); }
  };
  return { traccia, metti };
}
function telaDaTelecamera() {
  const diretta = telecameraDiretta();
  if (diretta) {
    return {
      traccia: diretta.traccia,
      async disegna(dati) { const img = await createImageBitmap(new Blob([dati], { type: 'image/jpeg' })); await diretta.metti(img, img.width, img.height); img.close(); },
      mostra(f) { diretta.metti(f, f.displayWidth, f.displayHeight); f.close(); },
    };
  }
  let tela = null, c = null, traccia = null;
  const metti = (img, w, h) => {
      const s = LATO_TELA / Math.max(w, h), forma = w / h;
      if (!tela || Math.abs(tela.width / tela.height - forma) > 0.04) {
        traccia?.stop();
        tela = document.createElement('canvas');
        tela.width = Math.round(w * s / 2) * 2; tela.height = Math.round(h * s / 2) * 2;
        c = tela.getContext('2d', { alpha: false });
        c.imageSmoothingQuality = 'high';
        traccia = tela.captureStream(0).getVideoTracks()[0];
      }
      c.drawImage(img, 0, 0, tela.width, tela.height);
      traccia.requestFrame?.();
  };
  return {
    get traccia() { return traccia; },
    async disegna(dati) { const img = await createImageBitmap(new Blob([dati], { type: 'image/jpeg' })); metti(img, img.width, img.height); img.close(); },
    mostra(f) { metti(f, f.displayWidth, f.displayHeight); f.close(); },
  };
}

// Il video compresso che arriva dal telefono: ogni pezzo comincia con 1 (intero) o 0 (solo le differenze da quello prima) e
// l'istante. suFotogramma riceve i fotogrammi; serveIntero chiede al telefono di ricominciare da uno intero
const LEGGIBILI = ['vp8', 'avc1.42E01F'];
async function cosaLeggo() {
  if (!window.VideoDecoder || !window.EncodedVideoChunk) return [];
  const si = await Promise.all(LEGGIBILI.map((codec) => VideoDecoder.isConfigSupported({ codec }).then((r) => r.supported, () => false)));
  return LEGGIBILI.filter((_, i) => si[i]);
}
function lettoreVideo(suFotogramma, serveIntero) {
  let d = null, codec = '', chiesto = 0;
  const intero = () => { const ora = performance.now(); if (ora - chiesto > 400) { chiesto = ora; serveIntero(); } };
  return {
    formato(c) { if (LEGGIBILI.includes(c)) codec = c; },
    leggi(dati) {
      const v = new DataView(dati), chiave = v.getUint8(0) === 1;
      if (!codec) return false;
      if (!d || d.state === 'closed') {
        if (!chiave) { intero(); return false; }
        d = new VideoDecoder({ output: suFotogramma, error: () => { d = null; intero(); } });
        d.configure({ codec, optimizeForLatency: true });
      }
      try { d.decode(new EncodedVideoChunk({ type: chiave ? 'key' : 'delta', timestamp: v.getUint32(1) * 1000, data: new Uint8Array(dati, 5) })); } catch { d = null; intero(); return false; }
      return true;
    },
    ferma() { try { d?.close(); } catch { /* già chiuso */ } d = null; },
  };
}

// un video girato di 90, 180 o 270 gradi in senso orario: una tela che lo ridisegna dritto a ogni fotogramma. Il video
// che fa da fonte sta nella pagina (invisibile): fuori dalla pagina certi browser non fanno partire quello che arriva
// dalla rete, e la copia dritta resterebbe ferma.
function raddrizza(traccia, gradi) {
  const v = document.createElement('video');
  v.muted = true; v.playsInline = true; v.srcObject = new MediaStream([traccia]);
  v.setAttribute('aria-hidden', 'true');
  v.style.cssText = 'position:fixed;left:0;top:0;width:2px;height:2px;opacity:0;pointer-events:none;z-index:-1';
  document.body.append(v);
  const tela = document.createElement('canvas'), c = tela.getContext('2d', { alpha: false });
  tela.width = gradi % 180 ? 720 : 1280; tela.height = gradi % 180 ? 1280 : 720;
  const uscita = tela.captureStream(0).getVideoTracks()[0];
  let vivo = true, ultimo = 0;
  const disegna = () => {
    if (!vivo) return;
    const w = v.videoWidth, h = v.videoHeight;
    if (w) {
      const W = gradi % 180 ? h : w, H = gradi % 180 ? w : h;
      if (tela.width !== W || tela.height !== H) { tela.width = W; tela.height = H; }
      c.setTransform(1, 0, 0, 1, W / 2, H / 2); c.rotate(gradi * Math.PI / 180);
      c.drawImage(v, -w / 2, -h / 2);
      uscita.requestFrame?.();
    }
    ultimo = performance.now();
  };
  const ancora = () => { disegna(); if (vivo && v.requestVideoFrameCallback) v.requestVideoFrameCallback(ancora); };
  // se i fotogrammi non arrivano da soli (o il browser non sa avvisarne) si ridisegna comunque, 25 volte al secondo
  const riserva = setInterval(() => { if (performance.now() - ultimo > 60) disegna(); }, 40);
  v.play().catch(() => {}); ancora();
  return { traccia: uscita, ferma() { vivo = false; clearInterval(riserva); uscita.stop(); v.srcObject = null; v.remove(); } };
}

function collega(o, stato, segnale) {
  return new Promise((fatto, no) => {
    const suFine = new Set(), suLato = new Set(), inizio = performance.now();
    const flusso = new MediaStream();
    let lato = o.lato === 'environment' ? 'environment' : 'user', chiuso = false, pronto = false, via = '';
    let pc = null, ws = null, diretta = null, tela = null, insieme = false, chiesto = false;
    let gira = 0, grezza = null, dritta = null;  // il video come arriva, e quello raddrizzato (se serve)

    const chiudi = (avvisa = true) => {
      if (chiuso) return;
      chiuso = true;
      clearTimeout(tRiserva); clearTimeout(tTutto);
      removeEventListener('pagehide', smetti);
      try { pc?.close(); } catch { /* già chiusa */ }
      try { ws?.close(); } catch { /* già chiuso */ }
      dritta?.ferma(); grezza?.stop(); lettore.ferma();
      flusso.getTracks().forEach((t) => t.stop());
      manda('/api/fotocamera/fine', { id: o.id }).catch(() => {});
      if (!pronto) { no(new Error(segnale?.aborted ? 'annullato' : 'Il video non arriva dal telefono')); return; }
      if (avvisa) suFine.forEach((fn) => fn());
    };
    const smetti = () => chiudi(false);
    addEventListener('pagehide', smetti);
    segnale?.addEventListener('abort', () => chiudi(false));

    const mostra = () => {  // la traccia che vede chi usa il video: quella che arriva, o la sua copia raddrizzata
      if (chiuso || !grezza) return;
      const vecchia = dritta;
      dritta = gira ? raddrizza(grezza, gira) : null;
      const buona = dritta ? dritta.traccia : grezza;
      for (const t of flusso.getVideoTracks()) if (t !== buona) flusso.removeTrack(t);
      if (!flusso.getVideoTracks().includes(buona)) flusso.addTrack(buona);
      vecchia?.ferma();
    };
    const usa = (traccia, strada) => {  // da adesso il video è questo (la strada diretta o quella che passa dal PC)
      if (chiuso || !traccia) return;
      if (traccia !== grezza) { grezza = traccia; mostra(); }
      if (via !== strada) {
        via = strada;
        manda('/api/fotocamera/via', { id: o.id, via, secondi: (performance.now() - inizio) / 1000 }).catch(() => {});
      }
      if (pronto) return;
      pronto = true; clearTimeout(tTutto); stato('');
      fatto({ flusso, get lato() { return lato; }, get via() { return via; }, chiudi: () => chiudi(false),
              suFine: (fn) => suFine.add(fn), suLato: (fn) => suLato.add(fn) });
    };
    const dilloAlTelefono = (d) => { if (ws?.readyState === 1) ws.send(JSON.stringify(d)); };
    const leggo = cosaLeggo().catch(() => []);
    const vai = async () => { const video = await leggo; if (!chiuso && chiesto) dilloAlTelefono({ vai: 1, video }); };
    const riserva = (si) => {  // chiede al telefono di mandare (o di smettere di mandare) le immagini passando dal PC
      if (chiuso) return;
      if (si) { chiesto = true; if (insieme) vai(); }
      else if (chiesto) { chiesto = false; dilloAlTelefono({ basta: 1 }); }
    };
    const messaggio = (testo) => {
      let d;
      try { d = JSON.parse(testo); } catch { return; }
      if (d.lato) { lato = d.lato === 'environment' ? 'environment' : 'user'; suLato.forEach((fn) => fn(lato)); }
      if ('gira' in d && [0, 90, 180, 270].includes(d.gira) && d.gira !== gira) { gira = d.gira; mostra(); }
      if (d.insieme) { insieme = true; if (chiesto) vai(); }
      if (d.formato) lettore.formato(d.formato);
      if (d.misura) misura = d.misura;
      if (d.solo) { insieme = false; if (via !== 'diretta' && pronto) setTimeout(() => { if (!insieme && via !== 'diretta') chiudi(); }, 3000); }
      if (d.fine) chiudi();
    };

    // la strada che passa dal PC (è anche il filo per i messaggi: quale fotocamera, «ho finito»)
    ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws/fotocamera?parte=pc&id=${o.id}`);
    ws.binaryType = 'arraybuffer';
    let ultimaImmagine = 0, arrivati = 0, primo = 0, misura = null, detto = false;
    const arrivata = () => {
      if (ws.readyState === 1) ws.send('k');  // arrivata: il telefono può mandare la prossima
      ultimaImmagine = performance.now(); arrivati++; primo ||= ultimaImmagine;
      if (!diretta && tela?.traccia) usa(tela.traccia, 'pc');
      if (!detto && ultimaImmagine - primo > 12000) {  // una volta sola, per il diario: quanto corre davvero
        detto = true;
        manda('/api/fotocamera/via', { id: o.id, via, secondi: (primo - inizio) / 1000, alsecondo: arrivati * 1000 / (ultimaImmagine - primo), ritardo: misura?.ritardo, modo: misura?.modo }).catch(() => {});
      }
    };
    const lettore = lettoreVideo((f) => { if (chiuso) { f.close(); return; } tela = tela || telaDaTelecamera(); tela.mostra(f); arrivata(); }, () => dilloAlTelefono({ intero: 1 }));
    ws.onmessage = async ({ data }) => {
      if (typeof data === 'string') { messaggio(data); return; }
      if (new Uint8Array(data, 0, 1)[0] !== 0xFF) { if (!lettore.leggi(data) && ws.readyState === 1) ws.send('k'); return; }
      tela = tela || telaDaTelecamera();
      try { await tela.disegna(data); } catch { /* un'immagine rovinata: si aspetta la prossima */ }
      arrivata();
    };
    ws.onclose = () => { insieme = false; if (pronto && !diretta && via === 'pc') chiudi(); };
    const tRiserva = setTimeout(() => { if (!diretta) riserva(true); }, window.RTCPeerConnection && o.sdp ? ATTESA_DIRETTA : 0);
    const tTutto = setTimeout(() => { if (!pronto) chiudi(false); }, ATTESA_TOTALE);

    // la strada diretta
    if (!window.RTCPeerConnection || !o.sdp) return;
    pc = new RTCPeerConnection({ iceServers: (o.stun || []).map((urls) => ({ urls })) });
    let traccia = null;
    // le mani vogliono il fotogramma più nuovo, non il più regolare: niente attese per metterli in fila
    pc.ontrack = (e) => { traccia = e.track; try { e.receiver.jitterBufferTarget = 0; } catch { /* decide il browser */ } controlla(); };
    pc.ondatachannel = ({ channel }) => { channel.onmessage = ({ data }) => { if (typeof data === 'string') messaggio(data); }; };
    const controlla = () => {
      if (chiuso) return;
      const s = pc.connectionState;
      if (s === 'connected' && traccia) {
        diretta = traccia; usa(traccia, 'diretta'); riserva(false);
      } else if (['failed', 'disconnected', 'closed'].includes(s)) {
        // si è interrotta: si continua con le immagini che passano dal PC; se non arrivano nemmeno quelle è finita
        if (diretta) {
          diretta = null; riserva(true);
          setTimeout(() => { if (!diretta && performance.now() - ultimaImmagine > 3500) chiudi(); }, 5000);
        } else if (s === 'failed') riserva(true);
      }
    };
    pc.onconnectionstatechange = controlla;
    (async () => {
      await pc.setRemoteDescription({ type: 'offer', sdp: o.sdp });
      await pc.setLocalDescription(await pc.createAnswer());
      await indirizziPronti(pc);
      if (!chiuso) await manda('/api/fotocamera/risposta', { id: o.id, sdp: pc.localDescription.sdp });
    })().catch((e) => { console.warn('fotocamera', e); riserva(true); });
  });
}

// Il telefono presta la sua fotocamera al PC: il video va dritto alla finestra di Morgana sul PC (WebRTC, come una
// videochiamata, nella rete di casa o con Tailscale), dove le mani comandano l'ologramma e «Modella con le mani».
// 📸 «Fanne un 3D»: la foto dell'oggetto va al PC, che ne fa un modello 3D e lo apre nell'ologramma.
(() => {
  const $ = (s) => document.querySelector(s);
  const video = $('#video'), PARAMETRI = new URLSearchParams(location.search);
  let flusso = null, pc = null, canale = null, mittente = null, giro = 0, lato = PARAMETRI.get('lato') === 'environment' ? 'environment' : 'user';
  let blocco = null, tempoNota = null, chiusa = false;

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

  async function accendi() {
    const nuovo = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: lato, width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 30 } }, audio: false });
    const traccia = nuovo.getVideoTracks()[0];
    traccia.contentHint = 'motion';  // conta il movimento delle mani, più dei dettagli fermi
    if (mittente) await mittente.replaceTrack(traccia);
    if (flusso) flusso.getTracks().forEach((t) => t.stop());
    flusso = nuovo;
    video.srcObject = flusso;
    video.classList.toggle('specchio', lato === 'user');
    await video.play().catch(() => {});
    if (canale?.readyState === 'open') canale.send(JSON.stringify({ lato }));
  }

  function indirizziPronti(ms = 3000) {
    if (pc.iceGatheringState === 'complete') return Promise.resolve();
    return new Promise((fatto) => {
      const fine = () => { pc.removeEventListener('icegatheringstatechange', controlla); clearTimeout(t); fatto(); };
      const controlla = () => { if (pc.iceGatheringState === 'complete') fine(); };
      const t = setTimeout(fine, ms);
      pc.addEventListener('icegatheringstatechange', controlla);
    });
  }

  async function collega() {
    const mio = ++giro;
    $('#riprova').hidden = true;
    if (pc) { try { pc.close(); } catch { /* già chiusa */ } }
    stato('Mi presento al PC…');
    let stun = [];
    try { stun = (await json('/api/fotocamera/stato')).stun || []; } catch {
      stato('Il PC non risponde: apri Morgana sul PC (e qui l\'app collegata al PC).', 'errore'); $('#riprova').hidden = false; return;
    }
    pc = new RTCPeerConnection({ iceServers: stun.map((urls) => ({ urls })) });
    canale = pc.createDataChannel('info');
    canale.onopen = () => canale.send(JSON.stringify({ lato }));
    mittente = pc.addTransceiver(flusso.getVideoTracks()[0], { direction: 'sendonly', streams: [flusso] }).sender;
    pc.onconnectionstatechange = () => {
      if (mio !== giro || chiusa) return;
      const s = pc.connectionState;
      if (s === 'connected') {
        stato('Il PC vede la fotocamera: muovi le mani davanti al telefono.', 'dal-vivo');
        const p = mittente.getParameters();  // fluido prima che nitido: le mani si seguono meglio
        p.encodings = p.encodings?.length ? p.encodings : [{}];
        p.encodings[0].maxBitrate = 2_500_000; p.encodings[0].maxFramerate = 30;
        p.degradationPreference = 'maintain-framerate';
        mittente.setParameters(p).catch(() => {});
      } else if (s === 'failed' || s === 'disconnected') {
        stato('Il collegamento con il PC si è interrotto.', 'errore'); $('#riprova').hidden = false;
      }
    };
    await pc.setLocalDescription(await pc.createOffer());
    await indirizziPronti();
    let id;
    try { id = (await manda('/api/fotocamera/offerta', { sdp: pc.localDescription.sdp, lato })).id; } catch {
      stato('Il PC non ha ricevuto la fotocamera: riprova.', 'errore'); $('#riprova').hidden = false; return;
    }
    stato('Aspetto il PC… (si apre da solo l\'ologramma con questa fotocamera)');
    for (let i = 0; i < 4 && mio === giro && !chiusa; i++) {  // fino a circa 100 secondi
      let r = null;
      try { r = await json(`/api/fotocamera/risposta?id=${id}`); } catch { await new Promise((ok) => setTimeout(ok, 2000)); }
      if (mio !== giro || chiusa) return;
      if (r?.ok) {
        await pc.setRemoteDescription({ type: 'answer', sdp: r.sdp });
        stato('Mi collego al PC…');
        setTimeout(() => {
          if (mio === giro && !chiusa && pc.connectionState !== 'connected') {
            stato('Il video non arriva al PC: telefono e PC devono stare nella stessa rete Wi-Fi, oppure tutti e due con Tailscale.', 'errore');
            $('#riprova').hidden = false;
          }
        }, 20000);
        return;
      }
    }
    if (mio === giro && !chiusa) { stato('Il PC non ha risposto: Morgana è aperta sul PC?', 'errore'); $('#riprova').hidden = false; }
  }

  async function fanneUn3D() {
    if (!video.videoWidth) return;
    const b = $('#foto3d'); b.disabled = true;
    $('#mirino').classList.add('acceso');
    const c = document.createElement('canvas');
    c.width = video.videoWidth; c.height = video.videoHeight;
    c.getContext('2d').drawImage(video, 0, 0);  // com'è davvero (non specchiato come nell'anteprima): scritte e lati giusti
    $('#lampo').style.opacity = 0.8; setTimeout(() => { $('#lampo').style.opacity = 0; }, 120);
    try { navigator.vibrate?.(30); } catch { /* niente vibrazione */ }
    try {
      const r = await manda('/api/fotocamera/foto3d', { immagine: c.toDataURL('image/jpeg', 0.92) });
      nota(r.ok ? '📸 Mandata! Il PC fa il modello 3D (qualche minuto) e te lo apre nell\'ologramma: ti avviso quando è pronto.'
                : `📸 ${r.errore || 'Non è riuscita.'}`, 9);
    } catch { nota('📸 La foto non è arrivata al PC: riprova.', 6); }
    setTimeout(() => { $('#mirino').classList.remove('acceso'); b.disabled = false; }, 1500);
  }

  async function tieniAcceso() {
    try { blocco = await navigator.wakeLock?.request('screen'); } catch { /* lo schermo si spegnerà da solo */ }
  }
  function smetti() {
    chiusa = true; giro++;
    try { canale?.readyState === 'open' && canale.send(JSON.stringify({ fine: true })); } catch { /* niente */ }
    try { pc?.close(); } catch { /* già chiusa */ }
    flusso?.getTracks().forEach((t) => t.stop());
    blocco?.release?.().catch(() => {});
    manda('/api/fotocamera/fine', {}).catch(() => {});
    const torna = PARAMETRI.get('torna') || '';
    location.href = /^\/(?![/\\])/.test(torna) ? torna : '/telefono';
  }

  $('#cambia').onclick = async () => {
    lato = lato === 'user' ? 'environment' : 'user';
    try { await accendi(); } catch { nota('Non riesco ad accendere l\'altra fotocamera.'); }
  };
  $('#foto3d').onclick = () => fanneUn3D();
  $('#riprova').onclick = () => (flusso ? collega() : avvia());
  $('#smetti').onclick = () => smetti();
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible' && !chiusa) tieniAcceso(); });
  addEventListener('pagehide', () => { if (!chiusa) { chiusa = true; try { pc?.close(); } catch { /* niente */ } } });

  async function avvia() {
    if (!navigator.mediaDevices?.getUserMedia || !window.RTCPeerConnection) {
      stato('Qui la fotocamera non si può prestare: apri questa pagina dall\'app di Morgana.', 'errore'); return;
    }
    $('#riprova').hidden = true;
    try { await accendi(); } catch {
      stato('Non riesco ad accendere la fotocamera (permesso negato?).', 'errore'); $('#riprova').hidden = false; return;
    }
    tieniAcceso();
    nota('Appoggia il telefono davanti a te: le tue mani comandano l\'ologramma e «Modella con le mani» sul PC. 📸 fa un modello 3D di un oggetto.', 9);
    collega();
  }
  avvia();
})();

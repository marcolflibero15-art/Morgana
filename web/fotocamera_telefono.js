// La fotocamera del telefono per le pagine del PC (l'ologramma, «Modella con le mani»), come se fosse una webcam.
// Il PC la chiede (al telefono arriva l'avviso «📷 Fotocamera per il PC»), il telefono la offre e il video va dritto dal
// telefono a questa pagina (WebRTC, come una videochiamata): nella rete di casa o con Tailscale. Dal PC di Morgana
// passano solo i due messaggi per presentarsi; nessuna immagine viene salvata.
const ATTESA_COLLEGAMENTO = 20000;

async function json(url, opzioni) {
  const r = await fetch(url, opzioni);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}
const manda = (url, dati) => json(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(dati || {}) });

// la descrizione completa con tutti gli indirizzi (senza scambiarli uno alla volta: due messaggi in tutto)
function indirizziPronti(pc, ms = 3000) {
  if (pc.iceGatheringState === 'complete') return Promise.resolve();
  return new Promise((fatto) => {
    const fine = () => { pc.removeEventListener('icegatheringstatechange', controlla); clearTimeout(t); fatto(); };
    const controlla = () => { if (pc.iceGatheringState === 'complete') fine(); };
    const t = setTimeout(fine, ms);
    pc.addEventListener('icegatheringstatechange', controlla);
  });
}

// Chiede la fotocamera al telefono e aspetta che arrivi. stato(testo): a che punto siamo. Restituisce
// { flusso, lato, chiudi(), suFine(fn), suLato(fn) }; un errore se l'utente annulla (segnale) o se non si collega.
export async function dalTelefono({ stato = () => {}, segnale = null } = {}) {
  const chiesta = await manda('/api/fotocamera/chiedi');
  stato(chiesta.telefono
    ? '📱 Sul telefono tocca l\'avviso «📷 Fotocamera per il PC» (oppure, nell\'ologramma del telefono: ⋯ Altro → 📡 Presta al PC).'
    : '📱 Apri l\'app di Morgana sul telefono: nell\'ologramma, ⋯ Altro → 📡 Presta al PC.');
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

async function collega(o, stato, segnale) {
  const pc = new RTCPeerConnection({ iceServers: (o.stun || []).map((urls) => ({ urls })) });
  const suFine = new Set(), suLato = new Set();
  let lato = o.lato === 'environment' ? 'environment' : 'user', chiuso = false;
  const chiudi = (avvisa = true) => {
    if (chiuso) return;
    chiuso = true;
    try { pc.close(); } catch { /* già chiusa */ }
    manda('/api/fotocamera/fine', { id: o.id }).catch(() => {});
    if (avvisa) suFine.forEach((fn) => fn());
  };
  pc.ondatachannel = ({ channel }) => {
    channel.onmessage = ({ data }) => {
      try {
        const d = JSON.parse(data);
        if (d.lato) { lato = d.lato === 'environment' ? 'environment' : 'user'; suLato.forEach((fn) => fn(lato)); }
        if (d.fine) chiudi();
      } catch { /* messaggio rovinato */ }
    };
  };
  // pronto quando c'è il video E il collegamento è fatto davvero (il video «annunciato» arriva subito, anche se poi
  // telefono e PC non si raggiungono)
  const NON_ARRIVA = 'Il video non arriva: telefono e PC devono essere nella stessa rete Wi-Fi, oppure tutti e due con Tailscale acceso';
  const arrivato = new Promise((ok, no) => {
    let traccia = null;
    const t = setTimeout(() => no(new Error(NON_ARRIVA)), ATTESA_COLLEGAMENTO);
    const prova = () => {
      if (traccia && pc.connectionState === 'connected') { clearTimeout(t); ok(traccia); }
      else if (['failed', 'closed'].includes(pc.connectionState)) { clearTimeout(t); no(new Error(NON_ARRIVA)); }
    };
    pc.ontrack = (e) => { traccia = e.streams[0] || new MediaStream([e.track]); prova(); };
    pc.addEventListener('connectionstatechange', prova);
    segnale?.addEventListener('abort', () => { clearTimeout(t); no(new Error('annullato')); });
  });
  pc.onconnectionstatechange = () => {
    if (['failed', 'closed'].includes(pc.connectionState)) chiudi();
    else if (pc.connectionState === 'disconnected') setTimeout(() => { if (pc.connectionState === 'disconnected') chiudi(); }, 4000);
  };
  try {
    await pc.setRemoteDescription({ type: 'offer', sdp: o.sdp });
    await pc.setLocalDescription(await pc.createAnswer());
    await indirizziPronti(pc);
    await manda('/api/fotocamera/risposta', { id: o.id, sdp: pc.localDescription.sdp });
    const flusso = await arrivato;
    stato('');
    return { flusso, get lato() { return lato; }, chiudi: () => chiudi(false), suFine: (fn) => suFine.add(fn), suLato: (fn) => suLato.add(fn) };
  } catch (e) {
    chiudi(false);
    throw e;
  }
}

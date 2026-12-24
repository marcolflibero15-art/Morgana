// L'orecchio della pagina mentre le mani lavorano davanti alla fotocamera del telefono: sente le frasi brevi e le fa capire
// al PC (il primo ascolto, quello che non manda niente online). Le frasi lunghe si buttano: non sono comandi.
// Sul telefono senza PC le scrive Groq, come i vocali: solo se l'utente l'ha acceso, e solo mentre si vedono le mani.
const ONDA = 16000, BLOCCO = 1024, PRIMA = 5, SILENZIO = 6, MASSIMO = 5;  // blocchi da 64 ms; secondi

export function inWav(pezzi, frequenza) {
  const n = pezzi.reduce((s, p) => s + p.length, 0), b = new DataView(new ArrayBuffer(44 + n * 2));
  const scrivi = (o, s) => [...s].forEach((c, i) => b.setUint8(o + i, c.charCodeAt(0)));
  scrivi(0, 'RIFF'); b.setUint32(4, 36 + n * 2, true); scrivi(8, 'WAVEfmt '); b.setUint32(16, 16, true); b.setUint16(20, 1, true); b.setUint16(22, 1, true);
  b.setUint32(24, frequenza, true); b.setUint32(28, frequenza * 2, true); b.setUint16(32, 2, true); b.setUint16(34, 16, true); scrivi(36, 'data'); b.setUint32(40, n * 2, true);
  let o = 44;
  for (const p of pezzi) for (const v of p) { b.setInt16(o, Math.max(-1, Math.min(1, v)) * 32767, true); o += 2; }
  return b.buffer;
}

// Divide il suono in frasi: `blocco(dati)` riceve i pezzi del microfono, `suFrase(pezzi)` le frasi finite
export function divisore({ suFrase, blocchiMassimi }) {
  let rumore = 0.006, prima = [], frase = null, forti = 0, zitto = 0;
  return (dati) => {
    let s = 0; for (const v of dati) s += v * v;
    const forte = Math.sqrt(s / dati.length), parla = forte > Math.max(0.011, rumore * 3);
    if (!parla) rumore += (forte - rumore) * 0.06;  // quanto è rumorosa la stanza, adesso
    if (!frase) {
      prima.push(dati); if (prima.length > PRIMA) prima.shift();
      forti = parla ? forti + 1 : 0;
      if (forti >= 2) { frase = prima; prima = []; zitto = 0; }
      return;
    }
    frase.push(dati); zitto = parla ? 0 : zitto + 1;
    if (zitto >= SILENZIO) { if (frase.length <= blocchiMassimi) suFrase(frase); frase = null; forti = 0; } else if (frase.length > blocchiMassimi * 3) { frase = null; forti = 0; rumore *= 2; }
  };
}

const SOLA = 'mani_voce_sola', AL_MINUTO = 15;
export function voceSola(si) { try { if (si === undefined) return localStorage.getItem(SOLA) === 'si'; localStorage.setItem(SOLA, si ? 'si' : 'no'); } catch { /* niente memoria */ } return !!si; }
const chiaveSola = () => { try { return JSON.parse(localStorage.getItem('morgana_chiavi') || 'null')?.groq || ''; } catch { return ''; } };
// chi capisce la frase quando non c'è il PC: Groq la scrive, le regole della pagina dicono che comando è
async function senzaPc({ dove, nomi, vede, avvisa }) {
  const chiave = chiaveSola();
  if (!chiave) throw new Error('Per la voce qui serve il PC acceso');
  if (!voceSola()) throw Object.assign(new Error('Senza PC la voce va a Groq'), { accendi: true });
  const v = await import('./voce_mani.js'), regole = await v.prepara(), mandate = [];
  let fermo = 0;
  return async (audio) => {
    const adesso = Date.now(); while (mandate.length && adesso - mandate[0] > 60000) mandate.shift();
    if (!vede() || adesso < fermo || mandate.length >= AL_MINUTO) return null;  // nessuna mano davanti: non sta parlando al modello
    mandate.push(adesso);
    const pezzi = nomi(), modulo = new FormData();
    modulo.append('file', new Blob([audio], { type: 'audio/wav' }), 'frase.wav'); modulo.append('model', 'whisper-large-v3'); modulo.append('language', 'it'); modulo.append('temperature', '0'); modulo.append('response_format', 'verbose_json');
    modulo.append('prompt', regole.attese[dove] + (pezzi.length ? ` Pezzi: ${[...new Set(pezzi.map((n) => n.replace(/\s+\d+(-\d+)?$/, '').toLowerCase()))].slice(0, 14).join(', ')}.` : ''));
    const r = await fetch('https://api.groq.com/openai/v1/audio/transcriptions', { method: 'POST', headers: { Authorization: `Bearer ${chiave}` }, body: modulo, signal: AbortSignal.timeout(8000) });
    if (r.status === 429) { fermo = Date.now() + 30000; avvisa('🎙️ Troppe frasi di fila: ti risento tra mezzo minuto.'); return null; }
    if (r.status === 401) { fermo = Infinity; avvisa('🎙️ La chiave di Groq non va più: la voce qui è spenta.'); return null; }
    if (!r.ok) return null;
    const d = await r.json(), incerta = (d.segments || []).some((s) => s.no_speech_prob > 0.5 || s.avg_logprob < -1);
    const c = incerta ? null : v.capisci(d.text, dove, pezzi);
    return c && { ...c, frase: v.normale(d.text) };
  };
}

// pezzi(): come si chiamano i pezzi del modello, adesso; vede(): si vedono le mani? (dove non c'è, senza PC non si ascolta)
export async function orecchioMani({ dove, suFrase, pezzi: nomi = () => [], vede = null, avvisa = () => {} }) {
  const pronto = await fetch('/api/mani/frase').then((r) => (r.ok ? r.json() : null)).catch(() => null);
  if (!pronto?.ok && !vede) throw new Error('Per la voce qui serve il PC acceso');
  const capita = pronto?.ok ? (audio) => fetch(`/api/mani/frase?dove=${dove}&pezzi=${encodeURIComponent(nomi().slice(0, 40).join('|'))}`, { method: 'POST', headers: { 'Content-Type': 'audio/wav' }, body: audio }).then((r) => r.json())
    : await senzaPc({ dove, nomi, vede, avvisa });
  let flusso;
  try { flusso = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } }); } catch { throw new Error('Il microfono non è permesso'); }
  let ctx; try { ctx = new AudioContext({ sampleRate: ONDA }); } catch { ctx = new AudioContext(); }
  await ctx.resume().catch(() => {});
  const sorgente = ctx.createMediaStreamSource(flusso), nodo = ctx.createScriptProcessor(BLOCCO * Math.max(1, Math.round(ctx.sampleRate / ONDA)) >= 4096 ? 4096 : BLOCCO, 1, 1), muto = ctx.createGain();
  muto.gain.value = 0; sorgente.connect(nodo); nodo.connect(muto); muto.connect(ctx.destination);
  let vivo = true, occupato = false;
  const dividi = divisore({
    blocchiMassimi: Math.round(MASSIMO * ctx.sampleRate / nodo.bufferSize),
    async suFrase(pezzi) {
      if (occupato || !vivo) return;
      occupato = true;
      const d = await capita(inWav(pezzi, ctx.sampleRate)).catch(() => null);
      occupato = false;
      if (vivo && d && (d.id || d.forse)) suFrase(d);
    },
  });
  nodo.onaudioprocess = (e) => { if (vivo) dividi(new Float32Array(e.inputBuffer.getChannelData(0))); };
  return { sola: !pronto?.ok, ferma() { vivo = false; nodo.onaudioprocess = null; flusso.getTracks().forEach((t) => t.stop()); ctx.close().catch(() => {}); } };
}

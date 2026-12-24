// L'orecchio della pagina mentre le mani lavorano davanti alla fotocamera del telefono: sente le frasi brevi e le fa capire
// al PC (il primo ascolto, quello che non manda niente online). Le frasi lunghe si buttano: non sono comandi.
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

export async function orecchioMani({ dove, suFrase, pezzi: nomi = () => [] }) {  // nomi(): come si chiamano i pezzi del modello, adesso
  const pronto = await fetch('/api/mani/frase').then((r) => (r.ok ? r.json() : null)).catch(() => null);
  if (!pronto?.ok) throw new Error('Per la voce qui serve il PC acceso');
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
      const d = await fetch(`/api/mani/frase?dove=${dove}&pezzi=${encodeURIComponent(nomi().slice(0, 40).join('|'))}`, { method: 'POST', headers: { 'Content-Type': 'audio/wav' }, body: inWav(pezzi, ctx.sampleRate) }).then((r) => r.json()).catch(() => null);
      occupato = false;
      if (vivo && d && (d.id || d.forse)) suFrase(d);
    },
  });
  nodo.onaudioprocess = (e) => { if (vivo) dividi(new Float32Array(e.inputBuffer.getChannelData(0))); };
  return { ferma() { vivo = false; nodo.onaudioprocess = null; flusso.getTracks().forEach((t) => t.stop()); ctx.close().catch(() => {}); } };
}

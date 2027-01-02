// Legge la voce della scheda video mentre arriva, in un thread a parte, e la passa direttamente al lettore continuo
// (voce_worklet.js) senza passare dalla finestra. Se la finestra è occupata (un pannello che si apre, i sottotitoli,
// le animazioni), il suono continua ad arrivare: prima in quei momenti la voce si fermava a metà parola.
let stop = null;

// da PCM 16 bit (byte) a numeri tra -1 e 1; un byte rimasto a metà passa al pezzo dopo
function pcmInNumeri(byte, avanzo) {
  if (avanzo) { const u = new Uint8Array(avanzo.length + byte.length); u.set(avanzo); u.set(byte, avanzo.length); byte = u; }
  const resto = byte.length % 2 ? byte.slice(-1) : null;
  const n = (byte.length - (resto ? 1 : 0)) / 2, vista = new DataView(byte.buffer, byte.byteOffset, n * 2);
  const numeri = new Float32Array(n);
  for (let i = 0; i < n; i++) numeri[i] = vista.getInt16(i * 2, true) / 32768;
  return [numeri, resto];
}

self.onmessage = async ({ data }) => {
  if (data.tipo === 'ferma') { if (stop) stop.abort(); return; }
  if (data.tipo !== 'leggi') return;
  const { url, porta, primaVoce } = data;
  stop = new AbortController();
  let secondi = 0, avanzo = null, timer = null, scaduta = false;
  // la voce deve cominciare entro il limite e non fermarsi per più di 10 secondi a metà
  const scadenza = (ms) => { clearTimeout(timer); timer = setTimeout(() => { scaduta = true; stop.abort(); }, ms); };
  try {
    scadenza(primaVoce || 55000);
    const r = await fetch(url, { signal: stop.signal });
    if (!r.ok || !r.body) throw new Error(`risposta ${r.status}`);
    const lettore = r.body.getReader();
    for (;;) {
      const { done, value } = await lettore.read();
      if (done) break;
      const [numeri, resto] = pcmInNumeri(value, avanzo); avanzo = resto;
      if (!numeri.length) continue;
      secondi += numeri.length / 24000;
      scadenza(10000);
      porta.postMessage({ tipo: 'pezzo', dati: numeri }, [numeri.buffer]);
    }
    clearTimeout(timer);
    porta.postMessage({ tipo: 'fine' });
    self.postMessage({ tipo: 'fatto', secondi });
  } catch (e) {
    clearTimeout(timer);
    if (secondi) porta.postMessage({ tipo: 'fine' });  // suona quello che è arrivato
    self.postMessage({ tipo: 'errore', secondi, messaggio: scaduta ? 'la voce non arriva' : String((e && e.message) || e) });
  }
};

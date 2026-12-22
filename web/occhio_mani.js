// Il riconoscimento delle mani su un filo a parte. Riconoscere una mano costa da pochi millisecondi (PC con una buona
// scheda video) a quasi un decimo di secondo (telefoni economici): fatto nella pagina, per tutto quel tempo l'ologramma
// resta fermo e va a scatti. Qui lavora in un «Worker»: la pagina gli passa un'immagine piccola della fotocamera e
// continua a disegnare; quando ha finito, arrivano i punti della mano e parte subito l'immagine più recente.
// Si adatta da solo all'apparecchio: prova la scheda video e, se non è velocissima, il processore. A parità sceglie il
// processore: la scheda video dei telefoni (e dei PC senza una scheda a parte) serve tutta all'ologramma, e chiederle
// anche le mani fa andare a scatti tutti e due. La scelta resta ricordata. Se anche così è lento segue una mano sola
// (cercare la seconda costa il doppio).
// Se il browser non sa farlo (o qualcosa va storto) chi lo usa torna al riconoscimento nella pagina.

const LATO = 512;            // il lato lungo dell'immagine che si guarda: per le mani basta e avanza
const LENTO = 22;            // millisecondi con la scheda video: oltre, si prova il processore
const LENTO_CPU = 45;        // millisecondi con il processore: oltre, si prova la scheda video
const VANTAGGIO = 1.7;       // la scheda video deve essere almeno così più veloce del processore, se no non conviene
const TROPPO_LENTO = 75;     // oltre, anche con la strada migliore: una mano sola
const RICORDO = 'occhio_mani';

// il programma del Worker (un Worker «classico»: il riconoscitore carica un suo file con importScripts)
const CODICE = `
let M = null, file = null, ric = null, conf = null, tempi = [], misure = {}, prova = 'strada', cambio = false, prossimo = 0;
const mediana = (l) => l.slice().sort((a, b) => a - b)[l.length >> 1];
function crea(delegate) {
  return M.GestureRecognizer.createFromOptions(file, {
    baseOptions: { modelAssetPath: conf.modello, delegate }, canvas: new OffscreenCanvas(1, 1), runningMode: 'VIDEO',
    numHands: conf.mani, minHandDetectionConfidence: 0.5, minHandPresenceConfidence: 0.5, minTrackingConfidence: 0.5 });
}
async function usa(delegate) {
  const nuovo = await crea(delegate);
  ric?.close(); ric = nuovo; conf.delegate = delegate; tempi = [];
}
async function inizia(c) {
  conf = c;
  M = await import(c.base + '/vision_bundle.mjs');
  file = await M.FilesetResolver.forVisionTasks(c.base + '/wasm');
  const altra = c.delegate === 'GPU' ? 'CPU' : 'GPU';
  try { await usa(c.delegate); } catch (e) { misure[c.delegate] = 1e9; await usa(altra); }
  prova = c.scelto ? '' : 'strada';
  postMessage({ pronto: true, delegate: conf.delegate, mani: conf.mani });
}
async function valuta() {  // dopo qualche immagine con una mano davvero in vista: quale strada
  misure[conf.delegate] = mediana(tempi);
  const altra = conf.delegate === 'GPU' ? 'CPU' : 'GPU';
  if (misure[conf.delegate] > (conf.delegate === 'GPU' ? ${LENTO} : ${LENTO_CPU}) && misure[altra] === undefined) {
    try { await usa(altra); } catch { misure[altra] = 1e9; }
    return;
  }
  const meglio = (misure.GPU ?? 1e9) * ${VANTAGGIO} < (misure.CPU ?? 1e9) || misure.GPU <= ${LENTO} ? 'GPU' : 'CPU';
  if (meglio !== conf.delegate && misure[meglio] < 1e9) await usa(meglio);
  tempi = []; prova = 'mani';
}
async function contaMani() {  // poi, a motore caldo (le prime immagini costano di più): una mano o due
  const costo = mediana(tempi);
  if (costo > ${TROPPO_LENTO} && conf.mani > 1) { conf.mani = 1; await ric.setOptions({ numHands: 1 }); }
  prova = '';
  postMessage({ scelta: { delegate: conf.delegate, mani: conf.mani, costo: Math.round(costo) } });
}
onmessage = async ({ data }) => {
  if (data.inizia) { try { await inizia(data.inizia); } catch (e) { postMessage({ errore: String(e && e.message || e) }); } return; }
  const { immagine, t } = data;
  if (!immagine) return;
  if (!ric || cambio) { immagine.close(); postMessage({ t, ris: null }); return; }
  const da = performance.now();
  let ris = null;
  try {
    prossimo = Math.max(prossimo + 1, Math.round(da));  // il riconoscitore vuole tempi sempre crescenti
    const r = ric.recognizeForVideo(immagine, prossimo);
    ris = { landmarks: r.landmarks, worldLandmarks: r.worldLandmarks, gestures: r.gestures, handedness: r.handedness || r.handednesses };
  } catch (e) { /* un'immagine persa */ }
  immagine.close();
  const costo = performance.now() - da;
  postMessage({ t, ris, costo });
  if (!prova || !ris || !ris.landmarks.length) return;
  tempi.push(costo);
  // dieci misure bastano (le prime due sono di riscaldamento); se è lentissimo si decide prima
  const basta = prova === 'mani' ? tempi.length >= 40 : tempi.length >= 10 || (tempi.length >= 5 && mediana(tempi.slice(2)) > 90);
  if (!basta) return;
  tempi = tempi.slice(prova === 'mani' ? 20 : 2); cambio = true;
  try { await (prova === 'mani' ? contaMani() : valuta()); } catch (e) { prova = ''; }
  cambio = false;
};`;

const leggi = () => { try { return JSON.parse(localStorage.getItem(RICORDO) || 'null'); } catch { return null; } };
const scrivi = (v) => { try { localStorage.setItem(RICORDO, JSON.stringify(v)); } catch { /* memoria piena o vietata */ } };

// base: da dove si carica MediaPipe; modello: il file del riconoscitore. suRisultato(ris, t): i punti della mano (uguali a
// quelli di recognizeForVideo) e quando è stata presa l'immagine; suScelta: come ha deciso di lavorare. prima: da quale
// strada si comincia la prima volta ('CPU' sui telefoni, dove di solito vince; 'GPU' sui PC)
export async function occhioMani({ base, modello, suRisultato, suScelta = () => {}, prima = 'GPU', attesa = 45000 }) {
  if (!window.Worker || !window.OffscreenCanvas) throw new Error('questo browser non lo sa fare');
  const piccola = new OffscreenCanvas(LATO, LATO), c = piccola.getContext('2d', { alpha: false });
  if (!c || !piccola.transferToImageBitmap) throw new Error('questo browser non lo sa fare');
  const indirizzo = URL.createObjectURL(new Blob([CODICE], { type: 'text/javascript' }));
  const filo = new Worker(indirizzo);
  let occupato = false, chiuso = false, costo = 0, partita = 0, info = {}, rotto = null;
  const ricordo = leggi();
  try {
    await new Promise((ok, no) => {
      const t = setTimeout(() => no(new Error('il riconoscitore non risponde')), attesa);
      filo.onerror = (e) => { clearTimeout(t); no(new Error(e.message || 'il filo a parte non parte')); };
      filo.onmessage = ({ data }) => {
        if (data.errore) { clearTimeout(t); no(new Error(data.errore)); }
        if (data.pronto) { clearTimeout(t); info = data; ok(); }
      };
      filo.postMessage({ inizia: { base, modello, delegate: ricordo?.delegate || prima, mani: ricordo?.mani || 2, scelto: !!ricordo } });
    });
  } catch (e) { filo.terminate(); URL.revokeObjectURL(indirizzo); throw e; }
  filo.onerror = (e) => { rotto?.(e); };
  filo.onmessage = ({ data }) => {
    if (chiuso) return;
    if (data.scelta) { Object.assign(info, data.scelta); scrivi(data.scelta); suScelta(data.scelta); return; }
    if (data.t === undefined) return;
    occupato = false;
    if (data.costo) costo = costo ? costo * 0.85 + data.costo * 0.15 : data.costo;
    if (data.ris) suRisultato(data.ris, data.t);
  };
  return {
    // si può dare un'altra immagine? (se il filo non risponde da due secondi si riprova: un'immagine persa, non un blocco)
    get libero() { return !occupato || performance.now() - partita > 2000; },
    get costo() { return costo; },
    get info() { return info; },
    set seSiRompe(fn) { rotto = fn; },
    guarda(video, t = performance.now()) {
      if (chiuso || !video.videoWidth) return false;
      const s = Math.min(1, LATO / Math.max(video.videoWidth, video.videoHeight));
      const w = Math.max(2, Math.round(video.videoWidth * s)), h = Math.max(2, Math.round(video.videoHeight * s));
      if (piccola.width !== w || piccola.height !== h) { piccola.width = w; piccola.height = h; }
      c.drawImage(video, 0, 0, w, h);
      const immagine = piccola.transferToImageBitmap();
      occupato = true; partita = performance.now();
      filo.postMessage({ immagine, t }, [immagine]);
      return true;
    },
    chiudi() { chiuso = true; filo.terminate(); URL.revokeObjectURL(indirizzo); },
  };
}

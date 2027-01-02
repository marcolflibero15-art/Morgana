// Le espressioni di Morgana: che occhi, che bocca, che sopracciglia e che segni ha quando prova qualcosa; e i pezzi del viso che
// nei suoi disegni non ci sono (occhi a cuore, a stella, a spirale, lacrime, linguaccia, bocca da gatta, ombre, rossori…),
// disegnati qui una volta sola, con le stesse linee, su un foglio che avatar_vivo.js stende sul viso: seguono la testa quando
// si gira, si chiudono con le palpebre e stanno sotto la frangia.
import { foglioVuoto } from './viva_segni.js';

/** Come sta il viso: occhi e bocca; «dentro» = cosa c'è negli occhi; «viso» = cosa compare sul viso; segno accanto alla testa; rossore;
 *  testa (gira, su/giù, inclina); ciglia = sopracciglia (fuori e dentro, sinistra e destra); guarda = dove tiene gli occhi; mano = il gesto che
 *  di solito lo accompagna; e come si muove: molla (saltella), ride, trema, tempo (segue la musica), sonno, salto (sobbalza all'inizio), dondola. */
export const SENTIMENTI = {
  neutra: { occhi: 'aperti', bocca: 'chiusa', ciglia: [3, -12] },
  felice: { occhi: 'felici', bocca: 'riso', segno: 'scintille', rossore: 0.5, testa: [0, -0.07, -0.05], molla: 1, ciglia: [-6, -12] },
  contenta: { occhi: 'aperti', bocca: 'sorriso', rossore: 0.3, testa: [0, 0, -0.04], ciglia: [-5, -15] },
  affetto: { occhi: 'felici', bocca: 'sorriso', segno: 'cuori', rossore: 1, testa: [0.06, 0, -0.1], ciglia: [0, -16], mano: 'cuore_mani' },
  arrabbiata: { occhi: 'arrabbiati', bocca: 'broncio', segno: 'rabbia', testa: [-0.14, 0.1, 0.04], ciglia: [8, 16] },
  assonnata: { occhi: 'socchiusi', bocca: 'chiusa', segno: 'zzz', testa: [0.04, 0.2, 0.08], sonno: 1, ciglia: [2, -20] },
  sorpresa: { occhi: 'sorpresi', bocca: 'o', segno: 'esclama', testa: [0, -0.13, 0], salto: 1, ciglia: [-10, -27] },
  confusa: { occhi: 'tristi', bocca: 'u', segno: 'spirale', testa: [0.12, -0.04, 0.12], ciglia: [10, -26, -8, -12], mano: 'pensosa' },
  triste: { occhi: 'tristi', bocca: 'broncio', segno: 'goccia', testa: [0.06, 0.16, 0.06], ciglia: [12, -28] },
  imbarazzata: { occhi: 'aperti', bocca: 'sorriso', segno: 'goccia', rossore: 1, testa: [0.2, 0.07, 0.06], guarda: [0.9, 0.3], ciglia: [2, -22], mano: 'guance' },
  musica: { occhi: 'chiusi', bocca: 'sorriso', segno: 'note', testa: [0, 0, 0], tempo: 1, ciglia: [-4, -14] },
  curiosa: { occhi: 'sorpresi', bocca: 'chiusa', segno: 'domanda', testa: [0.08, -0.05, 0.1], ciglia: [-10, -24, 0, -6] },
  idea: { occhi: 'sorpresi', bocca: 'sorriso', segno: 'lampadina', testa: [0, -0.09, -0.03], salto: 0.5, ciglia: [-9, -24], mano: 'indica' },
  // allegre
  risata: { occhi: 'felici', bocca: 'riso', viso: ['gocce'], rossore: 0.8, testa: [0, -0.16, 0.06], ride: 1, ciglia: [-8, -16] },
  entusiasta: { occhi: 'sorpresi', bocca: 'riso', dentro: 'stelle', segno: 'scintille', rossore: 0.6, testa: [0, -0.1, -0.04], molla: 1.5, salto: 0.8, ciglia: [-10, -22], mano: 'esulta' },
  festosa: { occhi: 'felici', bocca: 'riso', segno: 'coriandoli', rossore: 0.6, testa: [0, -0.1, 0.05], molla: 1.3, ciglia: [-8, -14], mano: 'esulta' },
  golosa: { occhi: 'sorpresi', bocca: 'riso', dentro: 'stelle', viso: ['bava'], rossore: 0.7, testa: [0.03, -0.03, 0.08], molla: 0.6, ciglia: [-8, -20] },
  orgogliosa: { occhi: 'chiusi', bocca: 'sorriso', segno: 'scintille', rossore: 0.25, testa: [-0.1, -0.2, -0.03], ciglia: [-6, -10], mano: 'fianchi' },
  determinata: { occhi: 'arrabbiati', bocca: 'ghigno', segno: 'fiamma', testa: [0, 0.03, 0.02], ciglia: [2, 12], guarda: [0, 0], mano: 'fianchi' },
  sollevata: { occhi: 'chiusi', bocca: 'o', segno: 'sbuffo', rossore: 0.2, testa: [0.05, 0.02, 0.07], ciglia: [4, -20] },
  // dolci
  innamorata: { occhi: 'sorpresi', bocca: 'sorriso', dentro: 'cuori', segno: 'cuori', rossore: 1, testa: [0.04, -0.03, -0.1], ciglia: [-4, -20], dondola: 1, guarda: [0, 0], mano: 'guance' },
  bacio: { occhi: 'occhiolino', bocca: 'bacio', segno: 'cuori', rossore: 0.8, testa: [0.05, 0, -0.1], ciglia: [-2, -14] },
  timida: { occhi: 'aperti', bocca: 'chiusa', viso: ['vampa_guance'], rossore: 1, testa: [0.16, 0.18, 0.08], guarda: [0.6, 0.85], ciglia: [8, -26], dondola: 0.7 },
  commossa: { occhi: 'tristi', bocca: 'sorriso', dentro: 'lucidi', viso: ['gocce'], rossore: 0.7, testa: [0.03, 0.05, 0.06], ciglia: [8, -28] },
  supplica: { occhi: 'sorpresi', bocca: 'onda', dentro: 'lucidi', rossore: 0.6, testa: [0, 0.16, 0.08], ciglia: [10, -30], guarda: [0, -0.35] },
  sognante: { occhi: 'aperti', bocca: 'sorriso', dentro: 'lucidi', segno: 'petali', rossore: 0.5, testa: [0.12, -0.14, -0.08], guarda: [0.35, -0.9], ciglia: [-4, -20], dondola: 1, mano: 'guancia' },
  // furbe
  furba: { occhi: 'socchiusi', bocca: 'ghigno', testa: [-0.1, 0.05, 0.07], ciglia: [4, 6, -12, -10], guarda: [0, 0] },
  birichina: { occhi: 'occhiolino', bocca: 'lingua', segno: 'scintille', rossore: 0.5, testa: [0.06, -0.03, -0.13], ciglia: [-4, -12, 2, 0], mano: 'vittoria' },
  gattina: { occhi: 'felici', bocca: 'gatta', segno: 'cuori', rossore: 0.9, testa: [0, 0, 0.13], ciglia: [-4, -14], dondola: 1 },
  scettica: { occhi: 'socchiusi', bocca: 'piatta', testa: [0.14, -0.03, 0.06], ciglia: [6, 8, -14, -18], guarda: [-0.35, 0] },
  concentrata: { occhi: 'socchiusi', bocca: 'piatta', testa: [0, 0.09, 0], ciglia: [4, 9], guarda: [0, 0.25] },
  // storte
  furiosa: { occhi: 'arrabbiati', bocca: 'denti', viso: ['vampata'], segno: 'fiamma', trema: 0.7, testa: [0, 0.13, 0], ciglia: [10, 21] },
  offesa: { occhi: 'chiusi', bocca: 'gonfia', segno: 'nuvola', rossore: 0.5, testa: [0.34, -0.1, 0.03], ciglia: [4, 12], mano: 'conserte' },
  annoiata: { occhi: 'socchiusi', bocca: 'piatta', segno: 'puntini', testa: [0.1, 0.08, 0.13], ciglia: [4, 2], guarda: [0.75, -0.5] },
  disgustata: { occhi: 'socchiusi', bocca: 'onda', viso: ['nausea'], segno: 'nuvola', testa: [0.2, -0.05, -0.08], ciglia: [2, 15], guarda: [-0.6, 0.35] },
  delusa: { occhi: 'tristi', bocca: 'piatta', segno: 'spezzato', testa: [-0.05, 0.17, 0.05], ciglia: [12, -22], guarda: [0, 0.6] },
  preoccupata: { occhi: 'tristi', bocca: 'onda', segno: 'goccia', testa: [0.05, 0.05, 0.05], ciglia: [12, -32] },
  piange: { occhi: 'tristi', bocca: 'urlo', dentro: 'lucidi', viso: ['rivoli'], cade: 'lacrima', rossore: 0.5, testa: [0, 0.06, 0.05], trema: 0.35, ciglia: [14, -34] },
  spaventata: { occhi: 'sorpresi', bocca: 'onda', dentro: 'punti', viso: ['ombra'], trema: 1, salto: 0.9, testa: [0.07, -0.06, 0], ciglia: [4, -34] },
  scioccata: { occhi: 'sorpresi', bocca: 'urlo', dentro: 'punti', viso: ['ombra'], segno: 'fulmine', salto: 1.2, testa: [0, -0.12, 0], ciglia: [-12, -30] },
  stordita: { occhi: 'sorpresi', bocca: 'onda', dentro: 'spirali', segno: 'stelline', testa: [0, 0.03, 0], gira: 1, ciglia: [6, -20] },
  // il corpo
  sbadiglio: { occhi: 'chiusi', bocca: 'a', viso: ['gocce'], testa: [0.04, -0.22, 0.07], ciglia: [-2, -24] },
  infreddolita: { occhi: 'socchiusi', bocca: 'denti', viso: ['gelo'], segno: 'neve', trema: 1.1, testa: [0, 0.12, 0], ciglia: [8, -18], mano: 'conserte' },
  accaldata: { occhi: 'socchiusi', bocca: 'a', viso: ['vampa_guance'], segno: 'sole', cade: 'sudore', rossore: 0.5, testa: [0.07, -0.05, 0.08], ciglia: [8, -14] },
};

/** Le facce disegnate apposta (visi.webp): per ogni sentimento quali occhi e sopracciglia (volto), quale bocca (labbra; '' = quella di sopra), le
 *  lacrime (0 = senza), quale rossore e quanto (rosse) e, dei pezzi disegnati qui sotto, quali restano. Finché il foglio non c'è vale tutto quello sopra. */
export const VOLTI = {
  contenta: { volto: 'dolce', rosse: ['lieve', 0.7] }, felice: { volto: 'ridente', rosse: ['lieve', 1] }, risata: { volto: 'ridente', rosse: ['media', 0.9], resta: ['gocce'] }, festosa: { volto: 'ridente', rosse: ['lieve', 1] },
  entusiasta: { volto: 'brillante', rosse: ['media', 0.8] }, golosa: { volto: 'brillante', rosse: ['lieve', 1] }, orgogliosa: { labbra: 'dolce', rosse: ['lieve', 0.6] }, determinata: { volto: 'rabbiosa', labbra: 'furba' },
  affetto: { volto: 'ridente', labbra: 'dolce', rosse: ['media', 1] }, innamorata: { volto: 'sognante', rosse: ['forte', 1] }, bacio: { volto: 'linguaccia', labbra: '', rosse: ['lieve', 1] }, timida: { volto: 'sfuggente', labbra: 'dolce', rosse: ['forte', 0.75] },
  imbarazzata: { volto: 'sfuggente', rosse: ['forte', 0.9] }, commossa: { volto: 'piangente', labbra: 'dolce', rosse: ['media', 1] }, supplica: { volto: 'piangente', labbra: 'sfuggente', lacrime: 0, rosse: ['media', 0.9] }, sognante: { volto: 'sognante', labbra: 'dolce', rosse: ['media', 0.8], guarda: [0.1, -0.35] },
  furba: { volto: 'furba', rosse: ['lieve', 0.5] }, birichina: { volto: 'linguaccia', rosse: ['lieve', 1] }, gattina: { volto: 'ridente', labbra: '', rosse: ['lieve', 1] }, scettica: { volto: 'furba', labbra: '', guarda: [-0.3, 0] }, curiosa: { volto: 'brillante', labbra: 'dolce', rosse: ['lieve', 0.5] }, idea: { volto: 'brillante', labbra: 'furba', rosse: ['lieve', 0.6] }, musica: { volto: 'ridente', labbra: 'dolce', rosse: ['lieve', 0.7] },
  sorpresa: { volto: 'sgranata', rosse: ['lieve', 0.6] }, scioccata: { volto: 'sgranata', resta: ['ombra'] }, spaventata: { volto: 'sgranata', labbra: 'sfuggente', resta: ['ombra'] }, confusa: { volto: 'furba', labbra: 'sfuggente', guarda: [0.35, -0.3] }, preoccupata: { volto: 'piangente', labbra: 'sfuggente', lacrime: 0 },
  triste: { volto: 'piangente', labbra: 'piangente', lacrime: 0, guarda: [0, 0.35] }, delusa: { volto: 'assonnata', labbra: 'piangente', lacrime: 0, guarda: [0, 0.4] }, piange: { volto: 'piangente', rosse: ['media', 1], resta: ['rivoli'] },
  arrabbiata: { volto: 'rabbiosa', labbra: 'offesa', rosse: ['lieve', 0.6] }, furiosa: { volto: 'rabbiosa', rosse: ['media', 0.8], resta: ['vampata'] }, offesa: { volto: 'offesa', rosse: ['media', 0.9] }, annoiata: { volto: 'assonnata', labbra: '', lacrime: 0, guarda: [0.5, -0.1] }, disgustata: { volto: 'offesa', labbra: 'sfuggente', resta: ['nausea'] },
  assonnata: { volto: 'assonnata', labbra: '', lacrime: 0, rosse: ['lieve', 0.5] }, sbadiglio: { volto: 'assonnata', rosse: ['lieve', 0.7] }, infreddolita: { volto: 'sfuggente', labbra: 'rabbiosa', guarda: [-0.4, 0], resta: ['gelo'] }, accaldata: { volto: 'assonnata', labbra: 'sognante', lacrime: 0, rosse: ['forte', 0.8] },
};
/** I nomi sul foglio, in ordine: dove sta ognuno nella tabella delle trasparenze. */
export const VISI = ['dolce', 'ridente', 'furba', 'sfuggente', 'rabbiosa', 'piangente', 'sgranata', 'offesa', 'linguaccia', 'assonnata', 'brillante', 'sognante'], ROSSE = ['lieve', 'media', 'forte'];
/** Bocche spalancate: mentre parla, nelle pause tra le parole non restano aperte. */
export const SPALANCATE = new Set(['ridente', 'brillante', 'sgranata', 'assonnata', 'rabbiosa', 'linguaccia']);

/** Come si chiamano, per chi le vuole provare una per una. */
export const NOMI = { contenta: '🙂 Contenta', felice: '😄 Felice', risata: '😂 Ride', entusiasta: '🤩 Entusiasta', festosa: '🎉 Festosa', orgogliosa: '😌 Orgogliosa', determinata: '🔥 Determinata', golosa: '😋 Golosa', sollevata: '😮‍💨 Sollevata',
  affetto: '🥰 Affettuosa', innamorata: '😍 Innamorata', bacio: '😘 Bacio', timida: '☺️ Timida', imbarazzata: '😅 Imbarazzata', commossa: '🥹 Commossa', supplica: '🥺 Ti prego', sognante: '🌸 Sognante',
  furba: '😏 Furba', birichina: '😜 Linguaccia', gattina: '😺 Gattina', curiosa: '🧐 Curiosa', idea: '💡 Idea', scettica: '🤨 Scettica', concentrata: '🎯 Concentrata', musica: '🎵 Musica',
  sorpresa: '😮 Sorpresa', scioccata: '😱 Scioccata', spaventata: '😨 Spaventata', confusa: '😵‍💫 Confusa', stordita: '💫 Stordita', preoccupata: '😟 Preoccupata', triste: '😔 Triste', delusa: '💔 Delusa', piange: '😭 Piange',
  arrabbiata: '😠 Arrabbiata', furiosa: '🤬 Furiosa', offesa: '😤 Offesa', annoiata: '🙄 Annoiata', disgustata: '🤢 Disgustata', assonnata: '😴 Assonnata', sbadiglio: '🥱 Sbadiglia', infreddolita: '🥶 Infreddolita', accaldata: '🥵 Accaldata' };
export const GESTI_NOMI = { saluta: '👋 Saluta', posa: '✌️ In posa', vittoria: '✌️ Vittoria', indica: '☝️ Indice', zitta: '🤫 Silenzio', pensosa: '🤔 Ci pensa', conserte: '🙅 Braccia conserte', fianchi: '💪 Mani sui fianchi', pollice: '👍 Pollice in su', cuore_mani: '🫶 Cuore con le mani', guance: '🤗 Mani sulle guance', guancia: '💭 Mano sulla guancia', presenta: '🫴 Ti presento…', esulta: '🙌 Esulta', occhiolino: '😉 Occhiolino', annuisci: '✅ Sì', no: '❌ No',
  spalle: '🤷 Spallucce', inchino: '🙇 Inchino', giro: '🔄 Giravolta', balla: '💃 Balla', salta: '⬆️ Salta', punte: '🩰 In punta di piedi', batte: '👢 Batte il piede', dondola: '🍃 Dondola', sgranchisciti: '🧘 Si stiracchia', esplodi: '✨ In scintille', viso: '🔍 Da vicino' };

// --- i pezzi nuovi ------------------------------------------------------------------------------------------------------
// nei punti del disegno (il mezzo busto è 1254 × 1254): la bocca è attorno a (631, 401), gli occhi a (566, 300) e (695, 300)
const LINEA = '#561a29', DENTRO = '#5b1830', LINGUA = '#df6a7d', LINGUA_CHIARA = '#f29aa6', BOCCA = [631, 401], OCCHIO = [[564, 299], [696, 299]];

/** Una pennellata che si assottiglia alle punte, lungo una curva data da quattro punti. */
function pennello(c, [ax, ay], [bx, by], [cx, cy], [dx, dy], grosso, colore = LINEA, punte = 0.18) {
  const su = [], giu = [], N = 22;
  for (let i = 0; i <= N; i++) {
    const t = i / N, u = 1 - t, x = u * u * u * ax + 3 * u * u * t * bx + 3 * u * t * t * cx + t * t * t * dx, y = u * u * u * ay + 3 * u * u * t * by + 3 * u * t * t * cy + t * t * t * dy;
    let tx = 3 * u * u * (bx - ax) + 6 * u * t * (cx - bx) + 3 * t * t * (dx - cx), ty = 3 * u * u * (by - ay) + 6 * u * t * (cy - by) + 3 * t * t * (dy - cy); const l = Math.hypot(tx, ty) || 1; tx /= l; ty /= l;
    const w = grosso / 2 * (punte + (1 - punte) * Math.sin(Math.PI * t) ** 0.7); su.push([x - ty * w, y + tx * w]); giu.push([x + ty * w, y - tx * w]);
  }
  c.fillStyle = colore; c.beginPath(); for (const [x, y] of [...su, ...giu.reverse()]) c.lineTo(x, y); c.closePath(); c.fill();
}
const ellisse = (c, x, y, a, b, colore, giro = 0) => { c.fillStyle = colore; c.beginPath(); c.ellipse(x, y, a, b, giro, 0, 7); c.fill(); };
const sfumata = (c, x, y, r, colore, piatta = 1) => { c.save(); c.translate(x, y); c.scale(1, piatta); const g = c.createRadialGradient(0, 0, 0, 0, 0, r); g.addColorStop(0, colore); g.addColorStop(0.55, colore.replace(/[\d.]+\)$/, (a) => `${parseFloat(a) * 0.62})`)); g.addColorStop(1, colore.replace(/[\d.]+\)$/, '0)')); c.fillStyle = g; c.beginPath(); c.arc(0, 0, r, 0, 7); c.fill(); c.restore(); };
function cuore(c, x, y, r) {
  c.beginPath(); c.moveTo(x, y + r * 0.98); c.bezierCurveTo(x - r * 1.5, y - r * 0.08, x - r * 0.78, y - r * 1.18, x, y - r * 0.4); c.bezierCurveTo(x + r * 0.78, y - r * 1.18, x + r * 1.5, y - r * 0.08, x, y + r * 0.98); c.closePath();
}
function stella(c, x, y, r, dentro, punte = 5) { c.beginPath(); for (let i = 0; i < punte * 2; i++) { const a = -Math.PI / 2 + i * Math.PI / punte, q = i % 2 ? dentro : r; c.lineTo(x + Math.cos(a) * q, y + Math.sin(a) * q); } c.closePath(); }
function lacrima(c, x, y, l, giro = 0) {   // una goccia, con il suo riflesso
  c.save(); c.translate(x, y); c.rotate(giro); c.beginPath(); c.moveTo(0, -l); c.bezierCurveTo(l * 0.18, -l * 0.4, l * 0.62, -l * 0.05, l * 0.56, l * 0.36); c.arc(0, l * 0.36, l * 0.56, 0, Math.PI); c.bezierCurveTo(-l * 0.62, -l * 0.05, -l * 0.18, -l * 0.4, 0, -l); c.closePath();
  const g = c.createLinearGradient(0, -l, 0, l); g.addColorStop(0, 'rgba(219,240,255,.9)'); g.addColorStop(1, 'rgba(125,196,246,.95)'); c.fillStyle = g; c.fill(); c.strokeStyle = 'rgba(72,118,190,.9)'; c.lineWidth = 1.6; c.stroke();
  ellisse(c, -l * 0.18, l * 0.3, l * 0.13, l * 0.22, 'rgba(255,255,255,.95)', 0.3); c.restore();
}
/** Una bocca aperta: contorno, dentro scuro, lingua e denti. */
function aperta(c, forma, { lingua = null, denti = null, labbro = null } = {}) {
  if (labbro) ellisse(c, ...labbro, 'rgba(226,128,146,.38)');
  forma(); c.save(); c.clip(); const g = c.createLinearGradient(0, 380, 0, 445); g.addColorStop(0, '#45101f'); g.addColorStop(1, DENTRO); c.fillStyle = g; c.fillRect(540, 360, 190, 100);
  if (lingua) { ellisse(c, ...lingua, LINGUA); ellisse(c, lingua[0], lingua[1] + lingua[3] * 0.28, lingua[2] * 0.7, lingua[3] * 0.62, LINGUA_CHIARA); c.strokeStyle = 'rgba(178,62,84,.55)'; c.lineWidth = 1.4; c.beginPath(); c.moveTo(lingua[0], lingua[1] - lingua[3] * 0.7); c.lineTo(lingua[0], lingua[1] + lingua[3] * 0.5); c.stroke(); }
  if (denti) { c.fillStyle = '#fdf8fb'; c.beginPath(); denti(); c.fill(); }
  c.restore(); forma(); c.strokeStyle = LINEA; c.lineWidth = 2.6; c.lineJoin = 'round'; c.stroke();
}
const [BX] = BOCCA;
/** La tinta colora la pelle, non gli occhi. */
const occhiPuliti = (c) => { c.globalCompositeOperation = 'destination-out'; for (const [x, y] of [[559, 307], [701, 307]]) { c.save(); c.translate(x, y); c.scale(1, 0.36); const g = c.createRadialGradient(0, 0, 22, 0, 0, 44); g.addColorStop(0, 'rgba(0,0,0,.95)'); g.addColorStop(1, 'rgba(0,0,0,0)'); c.fillStyle = g; c.beginPath(); c.arc(0, 0, 44, 0, 7); c.fill(); c.restore(); } c.globalCompositeOperation = 'source-over'; };
const onda = (c, da, a, y, alto, giri) => { const su = [], giu = [], N = 48; for (let i = 0; i <= N; i++) { const t = i / N, x = da + (a - da) * t, yy = y + alto * Math.sin(t * Math.PI * 2 * giri), w = 1.7 * (0.35 + 0.65 * Math.sin(Math.PI * t) ** 0.6); su.push([x, yy - w]); giu.push([x, yy + w]); } c.fillStyle = LINEA; c.beginPath(); for (const [x, yy] of [...su, ...giu.reverse()]) c.lineTo(x, yy); c.closePath(); c.fill(); };

// nome: dove sta [x, y, largo, alto]; per chi sta negli occhi, di quale disegno segue la palpebra; «sulviso»: si ferma ai bordi del viso
const PEZZI = {
  gatta: { r: [592, 380, 78, 44], fai(c) { ellisse(c, BX, 415, 11, 3, 'rgba(226,128,146,.42)'); pennello(c, [600, 390], [602, 409], [626, 412], [631.6, 394.5], 3.7); pennello(c, [630.4, 394.5], [636, 412], [660, 409], [662, 390], 3.7); pennello(c, [626, 393], [629, 395.5], [633, 395.5], [636, 393], 2.6); } },
  onda: { r: [590, 384, 82, 36], fai(c) { ellisse(c, BX, 411, 13, 3, 'rgba(226,128,146,.35)'); onda(c, 600, 662, 401, 3.9, 2.5); } },
  denti: { r: [588, 376, 88, 50], fai(c) {
    const f = () => { c.beginPath(); c.moveTo(600, 392); c.bezierCurveTo(614, 384, 648, 384, 662, 392); c.bezierCurveTo(669, 398, 667, 411, 660, 413); c.bezierCurveTo(646, 407, 616, 407, 602, 413); c.bezierCurveTo(595, 411, 593, 398, 600, 392); c.closePath(); };
    f(); c.fillStyle = '#fdf8fb'; c.fill(); c.save(); c.clip(); c.strokeStyle = 'rgba(120,58,78,.6)'; c.lineWidth = 1.3; c.beginPath(); c.moveTo(592, 401); c.quadraticCurveTo(631, 393, 670, 401); c.stroke();
    for (const x of [607, 616, 625.5, 636.5, 646, 655]) { c.beginPath(); c.moveTo(x, 382); c.lineTo(x + (x - 631) * 0.05, 416); c.stroke(); } const g = c.createLinearGradient(0, 385, 0, 395); g.addColorStop(0, 'rgba(120,58,90,.35)'); g.addColorStop(1, 'rgba(120,58,90,0)'); c.fillStyle = g; c.fillRect(590, 380, 84, 16); c.restore();
    f(); c.strokeStyle = LINEA; c.lineWidth = 2.7; c.lineJoin = 'round'; c.stroke(); } },
  lingua: { r: [590, 380, 86, 58], fai(c) {
    c.beginPath(); c.moveTo(627, 401); c.bezierCurveTo(625, 417, 629, 429, 638.5, 429); c.bezierCurveTo(648, 429, 652, 415, 650, 399); c.closePath(); const g = c.createLinearGradient(0, 400, 0, 430); g.addColorStop(0, LINGUA); g.addColorStop(1, LINGUA_CHIARA); c.fillStyle = g; c.fill(); c.strokeStyle = LINEA; c.lineWidth = 2; c.stroke();
    c.strokeStyle = 'rgba(178,62,84,.7)'; c.lineWidth = 1.5; c.beginPath(); c.moveTo(638.5, 404); c.lineTo(639, 418); c.stroke(); ellisse(c, 634, 421, 2.2, 3.4, 'rgba(255,255,255,.7)', 0.3);
    pennello(c, [600, 390], [608, 405], [650, 408], [664, 387], 3.8); } },
  ghigno: { r: [590, 372, 92, 46], fai(c) {
    aperta(c, () => { c.beginPath(); c.moveTo(618, 403); c.bezierCurveTo(634, 401, 654, 396, 670, 383); c.bezierCurveTo(667, 402, 652, 412, 637, 411); c.bezierCurveTo(628, 410, 622, 407, 618, 403); c.closePath(); }, { lingua: [644, 413, 15, 7], denti: () => { c.moveTo(618, 403); c.bezierCurveTo(634, 401, 654, 396, 670, 383); c.lineTo(668, 391); c.bezierCurveTo(655, 402, 640, 406, 622, 407); } });
    pennello(c, [599, 401], [606, 404], [620, 405], [632, 402], 3); pennello(c, [663, 389], [668, 385], [672, 381], [675, 379], 3, LINEA, 0.3); } },
  piatta: { r: [600, 390, 62, 26], fai(c) { ellisse(c, BX, 410, 11, 2.8, 'rgba(226,128,146,.38)'); pennello(c, [608, 402], [620, 400.5], [642, 400.5], [654, 402], 3.1); } },
  gonfia: { r: [528, 352, 206, 74], fai(c) {
    for (const v of [-1, 1]) { const x = BX + v * 64; sfumata(c, x, 384, 36, 'rgba(244,122,140,.46)', 0.8); pennello(c, [x - v * 24, 405], [x - v * 14, 412], [x + v * 4, 412], [x + v * 14, 403], 1.6, 'rgba(150,66,84,.5)'); }
    pennello(c, [619, 407], [622, 396], [640, 396], [643, 407], 3.6); pennello(c, [624, 413], [628, 415], [634, 415], [638, 413], 1.8, 'rgba(150,66,84,.6)'); } },
  urlo: { r: [580, 368, 102, 84], fai(c) { aperta(c, () => { c.beginPath(); c.moveTo(598, 389); c.bezierCurveTo(610, 379, 620, 388, 631, 385); c.bezierCurveTo(642, 388, 652, 379, 664, 389); c.bezierCurveTo(671, 405, 664, 440, 650, 441); c.bezierCurveTo(642, 444, 620, 444, 612, 441); c.bezierCurveTo(598, 440, 591, 405, 598, 389); c.closePath(); }, { lingua: [631, 436, 24, 15], labbro: [631, 445, 17, 4.5], denti: () => { c.moveTo(596, 380); c.lineTo(666, 380); c.lineTo(664, 393); c.bezierCurveTo(646, 398, 616, 398, 598, 393); } }); } },
  bacio: { r: [604, 382, 56, 44], fai(c) {   // le labbra in fuori
    const g = c.createLinearGradient(0, 390, 0, 416); g.addColorStop(0, '#cf5f76'); g.addColorStop(1, '#ee94a5'); c.fillStyle = g; c.beginPath(); c.moveTo(617, 402); c.bezierCurveTo(620, 395, 626, 391, 631, 394.5); c.bezierCurveTo(636, 391, 642, 395, 645, 402); c.bezierCurveTo(642, 411, 637, 415, 631, 415); c.bezierCurveTo(625, 415, 620, 411, 617, 402); c.closePath(); c.fill(); c.strokeStyle = 'rgba(120,40,58,.75)'; c.lineWidth = 1.6; c.stroke();
    pennello(c, [618, 402], [624, 404.5], [638, 404.5], [644, 402], 2.6); ellisse(c, 627, 409.5, 4.2, 1.7, 'rgba(255,255,255,.72)', -0.15); } },
  // negli occhi
  cuori: { r: [520, 268, 220, 64], occhi: 'sorpresi', via: true, fai(c) { for (const [x, y] of OCCHIO) { cuore(c, x, y + 0.5, 20.5); const g = c.createLinearGradient(0, y - 20, 0, y + 22); g.addColorStop(0, '#ff2f74'); g.addColorStop(1, '#ff86b3'); c.fillStyle = g; c.fill(); c.strokeStyle = '#9c0f3f'; c.lineWidth = 2.6; c.lineJoin = 'round'; c.stroke(); ellisse(c, x - 8.5, y - 7.5, 5, 3.9, 'rgba(255,255,255,.95)', -0.6); ellisse(c, x + 6, y + 6, 2.2, 2.2, 'rgba(255,255,255,.75)'); } } },
  stelle: { r: [520, 264, 220, 70], occhi: 'sorpresi', via: true, fai(c) { for (const [x, y] of OCCHIO) { const g = c.createRadialGradient(x, y, 2, x, y, 21); g.addColorStop(0, '#7c3aed'); g.addColorStop(0.8, '#5b21b6'); g.addColorStop(1, '#2e1065'); ellisse(c, x, y, 20.5, 22.5, g); stella(c, x, y + 0.8, 18.5, 8.2); const o = c.createLinearGradient(0, y - 18, 0, y + 16); o.addColorStop(0, '#fff8c9'); o.addColorStop(1, '#ffc930'); c.fillStyle = o; c.fill(); c.strokeStyle = 'rgba(146,88,4,.55)'; c.lineWidth = 1.1; c.stroke(); ellisse(c, x - 9.5, y - 11.5, 4.4, 3.6, '#fff', -0.5); ellisse(c, x + 10, y + 11, 2.2, 2.2, 'rgba(255,255,255,.9)'); } } },
  spirali: { r: [520, 268, 220, 64], occhi: 'sorpresi', via: true, fai(c) { c.lineCap = 'round'; OCCHIO.forEach(([x, y], n) => { c.strokeStyle = '#5b21b6'; c.lineWidth = 3.6; c.beginPath(); for (let a = 0.4; a < Math.PI * 6; a += 0.14) c.lineTo(x + Math.cos(a * (n ? -1 : 1)) * a * 1.16, y + Math.sin(a * (n ? -1 : 1)) * a * 1.16); c.stroke(); }); } },
  punti: { r: [530, 280, 200, 40], occhi: 'sorpresi', via: true, fai(c) { for (const [x, y] of OCCHIO) { ellisse(c, x, y, 9.4, 10.2, '#2e1065'); ellisse(c, x, y + 0.6, 7.2, 7.8, '#7c3aed'); ellisse(c, x, y + 0.5, 3, 3.4, '#1e0a45'); ellisse(c, x - 3, y - 3.6, 2.2, 2, '#fff'); } } },
  lucidi: { r: [512, 264, 236, 72], occhi: 'tristi', fai(c) { for (const [x, y] of [[563, 300], [697, 300]]) { ellisse(c, x - 8, y - 2.5, 6, 5.4, 'rgba(255,255,255,.96)', -0.4); ellisse(c, x + 8, y + 9.5, 3.9, 3.6, 'rgba(255,255,255,.92)'); ellisse(c, x - 6, y + 12, 2.1, 1.9, 'rgba(255,255,255,.8)'); const g = c.createLinearGradient(0, y + 9, 0, y + 25); g.addColorStop(0, 'rgba(205,232,255,0)'); g.addColorStop(0.7, 'rgba(205,232,255,.7)'); g.addColorStop(1, 'rgba(178,216,255,0)'); c.fillStyle = g; c.beginPath(); c.ellipse(x, y + 17, 30, 7, 0, 0, 7); c.fill(); } } },
  // sul viso
  gocce: { r: [494, 288, 272, 52], fai(c) { lacrima(c, 514, 320, 12, 0.45); lacrima(c, 745, 320, 12, -0.45); } },
  rivoli: { r: [516, 306, 228, 140], sulviso: true, fai(c) { for (const v of [-1, 1]) { const x = BX + v * 69; c.beginPath(); c.moveTo(x - 15, 317); c.bezierCurveTo(x - 13, 352, x - 11 - v * 3, 396, x - 9 - v * 9, 440); c.lineTo(x + 10 - v * 9, 440); c.bezierCurveTo(x + 11 - v * 3, 396, x + 14, 352, x + 17, 317); c.closePath(); const g = c.createLinearGradient(0, 315, 0, 442); g.addColorStop(0, 'rgba(206,234,255,.92)'); g.addColorStop(0.75, 'rgba(150,208,250,.78)'); g.addColorStop(1, 'rgba(150,208,250,.2)'); c.fillStyle = g; c.fill(); c.strokeStyle = 'rgba(88,136,205,.62)'; c.lineWidth = 1.7; c.stroke(); c.strokeStyle = 'rgba(255,255,255,.9)'; c.lineWidth = 3; c.lineCap = 'round'; c.beginPath(); c.moveTo(x - 6, 326); c.bezierCurveTo(x - 5, 352, x - 4 - v * 2, 376, x - 3 - v * 5, 402); c.stroke(); } } },
  bava: { r: [652, 390, 26, 52], fai(c) { lacrima(c, 664, 420, 13); } },
  ombra: { r: [476, 176, 310, 178], sulviso: true, fai(c) { const g = c.createLinearGradient(0, 185, 0, 350); g.addColorStop(0, 'rgba(38,22,92,.78)'); g.addColorStop(0.55, 'rgba(52,34,112,.5)'); g.addColorStop(1, 'rgba(70,50,130,0)'); c.fillStyle = g; c.fillRect(470, 170, 320, 190); c.strokeStyle = 'rgba(30,16,74,.55)'; c.lineWidth = 1.9; c.lineCap = 'round'; for (let i = 0; i < 9; i++) { const x = 536 + i * 24; c.beginPath(); c.moveTo(x, 200); c.lineTo(x, 262 + (i * 37) % 23); c.stroke(); } } },
  vampa_guance: { r: [492, 316, 276, 88], sulviso: true, fai(c) { for (const v of [-1, 1]) sfumata(c, BX + v * 74, 354, 50, 'rgba(238,74,100,.5)', 0.6); sfumata(c, BX, 352, 74, 'rgba(240,84,108,.22)', 0.42); c.strokeStyle = 'rgba(200,44,76,.42)'; c.lineWidth = 1.8; c.lineCap = 'round'; for (const v of [-1, 1]) for (let i = -2; i <= 2; i++) { const x = BX + v * 76 + i * 10; c.beginPath(); c.moveTo(x + 4, 346); c.lineTo(x - 4, 361); c.stroke(); } } },
  vampata: { r: [476, 176, 310, 292], sulviso: true, fai(c) { const g = c.createLinearGradient(0, 180, 0, 460); g.addColorStop(0, 'rgba(226,34,52,.46)'); g.addColorStop(0.6, 'rgba(232,60,76,.24)'); g.addColorStop(1, 'rgba(232,60,76,.05)'); c.fillStyle = g; c.fillRect(470, 170, 320, 300); occhiPuliti(c); } },
  nausea: { r: [476, 176, 310, 292], sulviso: true, fai(c) { const g = c.createLinearGradient(0, 180, 0, 460); g.addColorStop(0, 'rgba(70,110,140,.42)'); g.addColorStop(0.5, 'rgba(112,158,112,.3)'); g.addColorStop(1, 'rgba(128,172,112,.1)'); c.fillStyle = g; c.fillRect(470, 170, 320, 300); c.strokeStyle = 'rgba(52,76,110,.5)'; c.lineWidth = 1.7; c.lineCap = 'round'; for (let i = 0; i < 6; i++) { const x = 560 + i * 28; c.beginPath(); c.moveTo(x, 205); c.lineTo(x, 250 + (i * 31) % 17); c.stroke(); } occhiPuliti(c); } },
  gelo: { r: [476, 176, 310, 292], sulviso: true, fai(c) { const g = c.createLinearGradient(0, 180, 0, 460); g.addColorStop(0, 'rgba(88,136,230,.42)'); g.addColorStop(0.6, 'rgba(128,172,240,.22)'); g.addColorStop(1, 'rgba(128,172,240,.16)'); c.fillStyle = g; c.fillRect(470, 170, 320, 300); occhiPuliti(c); sfumata(c, 634, 352, 25, 'rgba(236,70,90,.78)', 0.8); for (const v of [-1, 1]) sfumata(c, BX + v * 76, 356, 34, 'rgba(236,84,110,.45)', 0.6); } },
};
export const FACCE = Object.keys(PEZZI);
/** Le bocche disegnate qui: si scelgono per nome come quelle dei suoi disegni. */
export const BOCCHE_NUOVE = ['gatta', 'onda', 'denti', 'lingua', 'ghigno', 'piatta', 'gonfia', 'urlo', 'bacio'];
/** Quelli che stanno al posto dell'iride (che intanto non si vede). */
export const SENZA_IRIDE = new Set(FACCE.filter((n) => PEZZI[n].via));

/** Il foglio con i pezzi nuovi e dove sta ognuno, nello stesso modo degli strati di viva.json. «viso» è lo strato del viso sul foglio
 *  della figura: quello che sta sulla pelle si ferma ai suoi bordi. */
export function foglioFacce(figura, viso) {
  const K = 2, LARGO = 1400, strati = []; let x = 2, y = 2, riga = 0;
  for (const n of FACCE) {   // in fila, a capo quando non ci sta più
    const r = PEZZI[n].r, w = r[2] * K, h = r[3] * K; if (x + w + 2 > LARGO) { x = 2; y += riga + 4; riga = 0; }
    strati.push({ n, t: 'faccia', r, k: K, u: [x, y], q: [Math.max(2, Math.ceil(r[2] / 11)), Math.max(2, Math.ceil(r[3] / 11))], occhi: PEZZI[n].occhi }); x += w + 4; riga = Math.max(riga, h);
  }
  const tela = foglioVuoto(LARGO, y + riga + 2), c = tela.getContext('2d');
  for (const s of strati) {
    const p = PEZZI[s.n], dentro = () => { c.beginPath(); c.rect(s.u[0], s.u[1], s.r[2] * K, s.r[3] * K); c.clip(); c.translate(s.u[0] - s.r[0] * K, s.u[1] - s.r[1] * K); c.scale(K, K); };
    if (!p.sulviso || !figura || !viso) { c.save(); dentro(); p.fai(c); c.restore(); continue; }
    const f = foglioVuoto(s.r[2] * K, s.r[3] * K), d = f.getContext('2d'); d.translate(-s.r[0] * K, -s.r[1] * K); d.scale(K, K); d.save(); p.fai(d); d.restore();
    d.globalCompositeOperation = 'destination-in'; d.drawImage(figura, viso.u[0], viso.u[1], viso.r[2] * viso.k, viso.r[3] * viso.k, ...viso.r); c.drawImage(f, s.u[0], s.u[1]);
  }
  return { tela, strati, w: LARGO, h: tela.height };
}

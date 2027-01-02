// La figura piccola sulla barra delle app, dal vivo: la stessa Morgana della finestra (avatar_vivo.js), disegnata qui, in un
// lavoro in sottofondo che va avanti anche a finestra chiusa, e mandata un'immagine alla volta al programma (hud_viva.py),
// che la mostra senza riquadro sopra le altre finestre. Così parla con la bocca della voce vera, guarda, reagisce e fa i
// gesti, invece di ripetere fotogrammi già pronti. Se questa scheda video non tiene il passo lo dice, e restano quelli.
import { avviaAvatar, PICCOLA, SEDUTA } from './avatar_vivo.js';

// cosa si inquadra (nei punti del disegno): il centro, da che altezza a che altezza, larghezza minima, sfumatura (nessuna).
// In basso finisce dove la taglia il bordo della barra; di lato e in alto c'è posto per le mani e per un salto
const VISTA = [630.5, -250, 1080, 10, 9999], NASCOSTA = 1150;
// piccola (seduta sul bordo, o lì in piedi) arriva con un salto: spunta da dietro il bordo, lo scavalca con le gambe raccolte e atterra; per
// andarsene fa il contrario. Per alzarsi e per risedersi un saltello, e in aria cambia posa
const PESO = 15600, IN_CIMA = { seduta: -430, piedi: -240 }, SOTTO = { seduta: 1700, piedi: 3520 }, SALE = PICCOLA.sale, QUOTA = PICCOLA.quota;
const QUOTA_SEDUTA = (SEDUTA.bordo - SEDUTA.vista[1]) / (SEDUTA.vista[2] - SEDUTA.vista[1]);
const ALONE = { ascolto: 0.5, pensa: 0.34, parla: 0.3 };

let ws = null, dove = null, avatar = null, avvio = null, gl = null, tela = null, finale = null, gira = false, riposa = false, rinuncia = false, falliti = 0;
let accesa = false, misura = [388, 293], stato = 'attesa', voce = null, sentita = 0, colori = {}, fuori = false;
// la posa chiesta (a mezzo busto, seduta sul bordo, in piedi) e quella che si vede; a che punto è il salto, quanto è raccolta, se le gambe pendono davanti
let posa = 'busto', figura = 'seduta', piccola = false, presa = false, gambe = 1100, fase = 'via', aria = 0, davanti = false, lampo = 0;
let giu = NASCOSTA, giuVa = 0, prima = 0, ultimaCosa = 0, dorme = false, cammina = 0, massimo = 60, costo = 6, numero = 0, conta = [0, 0, 0];
const alone = [0.4, 0.9, 1, 0];
const adesso = () => performance.now();
const pausa = (ms) => new Promise((r) => { setTimeout(r, ms); });
const dillo = (d) => { if (ws?.readyState === 1) ws.send(JSON.stringify(d)); };

// --- il collegamento con il programma ---------------------------------------------------------------------------------------
function collega() {
  if (!dove || ws) return;
  ws = new WebSocket(`ws://127.0.0.1:${dove.porta}/${dove.chiave}`); ws.binaryType = 'arraybuffer';
  ws.onopen = () => { falliti = 0; prepara(); };
  ws.onmessage = (e) => { try { ordine(JSON.parse(e.data)); } catch (x) { guasto(x); } };
  ws.onclose = () => { ws = null; accesa = false; postMessage({ accesa }); if (++falliti < 40) setTimeout(collega, 1500 * Math.min(8, falliti)); else postMessage({ persa: true }); };
}
function guasto(e) { dillo({ errore: String(e?.message || e).slice(0, 200) }); }

function ordine(d) {
  if (d.riposa !== undefined && !(riposa && rinuncia)) { riposa = d.riposa; if (riposa) smonta(); else prepara(); }
  if (d.misura) misura = d.misura;
  if (d.gambe !== undefined) gambe = d.gambe;
  if (d.seduta !== undefined && !d.posa) d.posa = d.seduta ? 'seduta' : 'busto';   // da un programma aperto prima dell'aggiornamento
  if (d.posa && d.posa !== posa) { const era = piccola; posa = d.posa; piccola = posa !== 'busto'; if (!era || !piccola) daCapo(); else ultimaCosa = adesso(); }
  if (d.presa !== undefined) { presa = d.presa; ultimaCosa = adesso(); }
  if (d.stato) { if (d.stato !== stato) ultimaCosa = adesso(); stato = d.stato; }
  if (d.accesa !== undefined && d.accesa !== accesa) {
    accesa = d.accesa; postMessage({ accesa });
    if (accesa) { daCapo(); prima = 0; ultimaCosa = adesso(); conta = [0, 0, 0]; }
  }
  if (d.subito) { giu = giuVa = aria = 0; if (piccola) figura = posa; fase = 'siede'; davanti = true; }   // era già a vista
  if (d.fuori !== undefined && d.fuori !== fuori) { fuori = d.fuori; ultimaCosa = adesso(); }
  if (d.cammina !== undefined) { cammina = d.cammina; ultimaCosa = adesso(); }
  if (avatar) {
    if (d.guarda !== undefined || d.verso !== undefined || d.cammina !== undefined) avatar.rivolgi(d);
    if (d.scuoti) { avatar.scuoti(d.scuoti[0], d.scuoti[1]); ultimaCosa = adesso(); }
    if (d.prova) { const [nome, quanto] = d.prova; dorme = nome === 'assonnata' && quanto > 100; if (!avatar.sentimento(nome, quanto)) avatar.gesto(nome); ultimaCosa = adesso(); }
    if (d.gesto) { dorme = false; avatar.gesto(d.gesto); ultimaCosa = adesso(); }
  }
  if (accesa && avatar && !gira) ciclo();
}

/** Quanto si inquadra attorno al bordo: di solito c'è posto anche per stare in piedi; un'immagine più bassa è solo per lei seduta. */
const bassa = () => misura[1] < misura[0] * 2;

function daCapo() { if (piccola) figura = posa; giu = piccola ? SOTTO[figura] : NASCOSTA; giuVa = aria = 0; fase = 'via'; davanti = false; }
/** Spunta da sotto il bordo (passa appena oltre e si assesta) e quando se ne va si abbassa. */
function affaccia(dt) {
  for (let resta = dt; resta > 1e-5; resta -= 1 / 120) { const p = Math.min(resta, 1 / 120); giuVa += ((fuori ? 0 : NASCOSTA) - giu) * (fuori ? 95 : 130) * p - giuVa * (fuori ? 14.5 : 23) * p; giu += giuVa * p; }
  giu = Math.max(-70, giu);
}
function salta(dt) {
  if (fuori && fase === 'via') daCapo();
  const cima = IN_CIMA[figura], spinta = (quanto) => -Math.sqrt(2 * PESO * Math.max(1, quanto));
  if (fuori && (fase === 'via' || fase === 'scende')) { fase = 'sale'; davanti = false; giuVa = spinta(giu - cima); }
  if (!fuori && (fase === 'siede' || fase === 'cala' || fase === 'passa')) { fase = 'stacca'; giuVa = spinta(giu - cima); }
  if (!fuori && fase === 'sale') { fase = 'scende'; giuVa = Math.max(giuVa, 0); }
  if (fuori && fase === 'siede' && figura !== posa) { fase = 'passa'; giuVa = spinta(giu - IN_CIMA.piedi + (posa === 'piedi' ? SALE : 0)); }   // si alza, o si risiede
  for (let resta = dt; resta > 1e-5; resta -= 1 / 240) {
    const p = Math.min(resta, 1 / 240);
    if (fase === 'siede') { giuVa += ((figura === 'piedi' && presa ? -130 : 0) - giu) * 420 * p - giuVa * 19 * p; giu += giuVa * p; continue; }   // sollevata mentre la trascinano
    if (fase === 'via') { giu = SOTTO[figura]; giuVa = 0; break; }
    giuVa += PESO * p; giu += giuVa * p;
    if (fase === 'passa' && giuVa >= 0) { if (figura !== posa) { giu += posa === 'piedi' ? SALE : -SALE; figura = posa; lampo = 1; } fase = 'cala'; davanti = true; }
    else if (giuVa >= 0 && fase === 'sale') { fase = 'cala'; davanti = true; } else if (giuVa >= 0 && fase === 'stacca') { fase = 'scende'; davanti = false; }
    if (fase === 'cala' && giu >= 0) { giu = 0; fase = 'siede'; if (figura === 'piedi') { giuVa = 0; avatar.atterra(); } else giuVa = 760; }   // atterra, e il colpo la fa molleggiare
    if (fase === 'scende' && giu >= SOTTO[figura]) { fase = 'via'; }
  }
  const quanta = fase === 'via' ? 0 : fase !== 'siede' ? 1 : figura === 'piedi' && presa ? 0.75 : 0;
  aria += (quanta - aria) * Math.min(1, dt * (quanta ? 26 : 11)); lampo = Math.max(0, lampo - dt * 3.4);
}

// --- la figura --------------------------------------------------------------------------------------------------------------
const FINE_V = `#version 300 es
  in vec2 a; void main() { gl_Position = vec4(a, 0.0, 1.0); }`;
// dal disegno (il doppio più grande) all'immagine da consegnare: contorni morbidi, un'ombra leggera che la stacca da quello che c'è
// dietro, la luce di quando ascolta, pensa o parla; già capovolta e con i colori nell'ordine che vuole Windows
const FINE_F = `#version 300 es
  precision highp float;
  uniform sampler2D foglio; uniform vec2 misura; uniform vec4 alone; uniform float livello, nitido, bordo; out vec4 esce;
  void main() {
    vec2 uv = vec2(gl_FragCoord.x / misura.x, 1.0 - gl_FragCoord.y / misura.y);
    vec4 c = textureLod(foglio, uv, nitido);
    float v = 0.45 * textureLod(foglio, uv, livello + 2.0).a + 0.33 * textureLod(foglio, uv, livello + 3.0).a + 0.22 * textureLod(foglio, uv, livello + 4.0).a;
    float ombra = 0.42 * smoothstep(0.06, 0.8, v), luce = alone.a * smoothstep(0.03, 0.75, v);
    vec4 dietro = vec4(alone.rgb * luce, luce); dietro += (1.0 - dietro.a) * vec4(0.0, 0.0, 0.0, ombra);
    float y = 1.0 - uv.y;
    if (y > bordo) {   // le gambe pendono davanti alla barra, che spesso è scura: invece dell'ombra, un filo di luce attorno
      float filo = 0.62 * smoothstep(0.04, 0.6, textureLod(foglio, uv, livello + 2.4).a) ; dietro = mix(dietro, vec4(vec3(0.73, 0.6, 0.98) * filo, filo), smoothstep(bordo, bordo + 0.02, y));
    }
    dietro *= step(0.02, dietro.a);
    esce = (c + (1.0 - c.a) * dietro).bgra;
  }`;

function programmaFinale() {
  const p = gl.createProgram();
  for (const [tipo, testo] of [[gl.VERTEX_SHADER, FINE_V], [gl.FRAGMENT_SHADER, FINE_F]]) {
    const s = gl.createShader(tipo); gl.shaderSource(s, testo); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    gl.attachShader(p, s);
  }
  gl.bindAttribLocation(p, 0, 'a'); gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
  const u = Object.fromEntries(['foglio', 'misura', 'alone', 'livello', 'nitido', 'bordo'].map((n) => [n, gl.getUniformLocation(p, n)]));
  const quadro = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, quadro); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  return { p, u, quadro, copia: gl.createTexture(), esito: gl.createTexture(), cornice: gl.createFramebuffer(), presa: gl.createBuffer(), w: 0, h: 0, dati: null };
}

async function prepara() {
  if (riposa || avvio || !ws) return;
  if (avatar) { dillo({ pronta: true, gambe: avatar.siediti(true) }); avatar.siediti(false); return; }
  avvio = (async () => {
    tela = new OffscreenCanvas(64, 64);
    const a = await avviaAvatar(tela, { guidata: true });
    gl = tela.getContext('webgl2'); if (!gl) throw new Error('questa scheda video non ha WebGL 2');
    await a.carica({}); finale = programmaFinale();
    let intere = false; for (let i = 0; i < 80 && !(intere = a.siediti(true)); i++) await pausa(50);   // anche le gambe, così si siede subito
    a.siediti(false); avatar = a;
    tela.addEventListener('webglcontextlost', () => { smonta(); setTimeout(prepara, 4000); });
    const info = gl.getExtension('WEBGL_debug_renderer_info'), scheda = info ? String(gl.getParameter(info.UNMASKED_RENDERER_WEBGL)).slice(0, 120) : '';
    if (/swiftshader|basic render|llvmpipe|warp/i.test(scheda)) { dillo({ lenta: true }); riposa = rinuncia = true; smonta(); return; }   // senza scheda video farebbe tutto il processore: meglio i fotogrammi già pronti
    dillo({ pronta: true, scheda, gambe: intere });
  })().catch((e) => { avatar = null; guasto(e); }).finally(() => { avvio = null; if (riposa) smonta(); });
  await avvio;
}
function smonta() {   // durante una partita la scheda video è del gioco
  const a = avatar; avatar = finale = gl = null; accesa = false; postMessage({ accesa });
  if (a) { dillo({ pronta: false }); try { a.distruggi(); } catch { /* già persa */ } }
}

function misure(w, h) {   // il disegno si fa più grande e poi si rimpicciolisce: contorni morbidi (piccola sul bordo: quattro volte)
  const doppio = Math.min(piccola ? 4 : 2, 2400 / w), W = Math.round(w * doppio), A = Math.round(h * doppio), f = finale;
  if (f.w === w && f.h === h && f.doppio === doppio) return;
  f.w = w; f.h = h; f.doppio = doppio; f.nitido = Math.max(0, Math.log2(doppio) - 1); tela.width = W; tela.height = A; f.dati = new Uint8Array(16 + w * h * 4); f.livelli = Math.floor(Math.log2(Math.max(W, A)));
  gl.bindTexture(gl.TEXTURE_2D, f.copia); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, W, A, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
  for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_MAX_LEVEL, 7]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
  gl.bindTexture(gl.TEXTURE_2D, f.esito); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
  gl.bindFramebuffer(gl.FRAMEBUFFER, f.cornice); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, f.esito, 0); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  gl.bindBuffer(gl.PIXEL_PACK_BUFFER, f.presa); gl.bufferData(gl.PIXEL_PACK_BUFFER, w * h * 4, gl.STREAM_READ); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null);
}

/** L'ultimo passaggio, e la lettura senza fermare la scheda video (la voce si genera lì). */
async function consegna(w, h) {
  const f = finale, W = tela.width, A = tela.height;
  gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, f.copia); gl.copyTexSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 0, 0, W, A); gl.generateMipmap(gl.TEXTURE_2D);
  gl.bindFramebuffer(gl.FRAMEBUFFER, f.cornice); gl.viewport(0, 0, w, h); gl.disable(gl.BLEND); gl.useProgram(f.p);
  gl.uniform1i(f.u.foglio, 0); gl.uniform2f(f.u.misura, w, h); gl.uniform4fv(f.u.alone, alone); gl.uniform1f(f.u.livello, Math.max(0, Math.log2(W / 776))); gl.uniform1f(f.u.nitido, f.nitido); gl.uniform1f(f.u.bordo, piccola && figura === 'seduta' && fase === 'siede' ? bassa() ? QUOTA_SEDUTA : QUOTA : 2);
  gl.bindBuffer(gl.ARRAY_BUFFER, f.quadro); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0); gl.drawArrays(gl.TRIANGLES, 0, 3);
  gl.bindBuffer(gl.PIXEL_PACK_BUFFER, f.presa); gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, 0);
  const segnale = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0); gl.flush();
  gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  for (let giri = 0; ; giri++) {
    const g = gl; if (!g || finale !== f) return false;
    const s = g.clientWaitSync(segnale, 0, 0);
    if (s === g.ALREADY_SIGNALED || s === g.CONDITION_SATISFIED) break;
    if (s === g.WAIT_FAILED || giri > 400) throw new Error('la scheda video non risponde');
    await pausa(1);
  }
  gl.deleteSync(segnale);
  gl.bindBuffer(gl.PIXEL_PACK_BUFFER, f.presa); gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, 0, f.dati, 16); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null);
  new DataView(f.dati.buffer).setUint32(0, w, true); new DataView(f.dati.buffer).setUint32(4, h, true); new DataView(f.dati.buffer).setUint32(8, ++numero, true);
  if (ws?.readyState === 1 && ws.bufferedAmount < f.dati.length) ws.send(f.dati);   // se il programma è indietro si salta, non si fa la coda
  return true;
}

function ritmo(t) {   // quanti disegni al secondo: fluida quando si muove, tranquilla quando non succede niente
  if (Math.abs(giuVa) > 4 || cammina || (piccola && fase !== 'siede')) return massimo;
  if (stato === 'pensa' || stato === 'parla') return Math.min(massimo, 30);   // la voce si genera sulla stessa scheda video
  if (dorme && t - ultimaCosa > 3000) return 15;
  return t - ultimaCosa < 12000 ? massimo : Math.min(massimo, 30);
}

async function ciclo() {
  if (gira) return; gira = true;
  try {
    while (accesa && avatar) {
      const t = adesso(), dt = prima ? Math.min(0.12, (t - prima) / 1000) : 1 / 60; prima = t;
      if (!avatar.siediti(piccola && figura === 'seduta', { davanti, aria, gambe, piedi: piccola && figura === 'piedi' })) daCapo(); else if (piccola) salta(dt); else affaccia(dt);   // finché le gambe non sono caricate aspetta sotto
      const suona = voce && t - sentita < 250 ? voce : null, parla = stato === 'parla';
      const L = suona ? suona.livello : parla ? 0.34 + 0.22 * Math.sin(t * 0.0089) + 0.1 * Math.sin(t * 0.0231) : 0;
      const forza = (ALONE[stato] || 0) * (stato === 'pensa' ? 0.75 + 0.25 * Math.sin(t * 0.004) : 1) + (parla ? 0.4 * L : 0) + (piccola ? 0.5 * lampo : 0), c = colori[stato];
      if (c) for (let i = 0; i < 3; i++) alone[i] += (c[i] - alone[i]) * Math.min(1, dt * 6);
      alone[3] += (forza - alone[3]) * Math.min(1, dt * 6);
      const [w, h] = misura; misure(w, h);
      if (!avatar.avanza(dt, { stato, livello: L, voce: parla ? suona?.voce || null : null, giu, vista: !piccola ? VISTA : bassa() ? SEDUTA.vista : PICCOLA.viste[figura] })) { await pausa(30); continue; }
      if (!await consegna(w, h)) break;
      const speso = adesso() - t, ogni = 1000 / ritmo(t); costo += (speso - costo) * 0.06;
      passoAdatto(); conta[0]++; conta[1] += speso; if (!conta[2]) conta[2] = t;
      if (conta[0] === 240) { dillo({ ritmo: Math.round(240000 / (adesso() - conta[2])), ms: Math.round(conta[1] / 24) / 10 }); }
      await pausa(Math.max(0, ogni - (adesso() - t) - 0.6));
    }
  } catch (e) { if (avatar) { guasto(e); smonta(); } } finally { gira = false; }
}
function passoAdatto() {   // la scheda video è occupata o piccola: meno disegni; se non bastano, tornano i fotogrammi già pronti
  if (costo > 1000 / massimo && massimo > 20) { massimo = massimo > 30 ? 30 : 20; costo = 6; }
  else if (costo > 60) { dillo({ lenta: true }); riposa = rinuncia = true; smonta(); }
  else if (massimo < 60 && costo < 350 / massimo && conta[0] % 600 === 599) massimo = massimo < 30 ? 30 : 60;
}

// --- dalla finestra: dove collegarsi, i colori del tema, quanto suona la voce -------------------------------------------------
onmessage = ({ data: d }) => {
  if (d.dove) { if (dove?.chiave !== d.dove.chiave) { dove = d.dove; falliti = 0; if (ws) ws.close(); else collega(); } else { falliti = 0; collega(); } }
  if (d.colori) colori = d.colori;
  if (d.voce) { voce = d.voce; sentita = adesso(); }
};

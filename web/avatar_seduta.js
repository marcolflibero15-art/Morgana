// La posa seduta sul bordo (della barra o di una finestra): gambe accavallate, una mano sul bordo e l'altra al mento o sul ginocchio.
// Testa, capelli e busto sono quelli della figura (avatar_vivo.js); qui ci sono i pezzi che le stanno attorno, presi dal disegno in cui
// sta seduta (viva/seduta.webp). Ogni pezzo è una rete di punti che si piega a ogni fotogramma: il piede dondola, il cappotto resta
// indietro, le braccia seguono le spalle ma le mani restano dove sono posate.

const tra = (v, a, b) => Math.max(a, Math.min(b, v)), liscio = (a, b, x) => { const t = tra((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
// dal disegno seduto ai punti della figura: la fibbia della cintura sta nello stesso posto, e le spalle combaciano
const K = 1.78, X = (x) => 645 + (x - 541) * K, Y = (y) => 1019 + (y - 571) * K, PASSO = 26;
export const BORDO = 1631, FONDO = Y(1531);   // dove passa il bordo, e fin dove arriva lo stivale quando c'è posto

const VERTICI = 'precision highp float; attribute vec2 aP, aUv; uniform vec4 vista; varying vec2 vUv; varying float vY; void main() { vUv = aUv; vY = aP.y; gl_Position = vec4(aP.x * vista.x + vista.z, aP.y * vista.y + vista.w, 0.0, 1.0); }';
const FRAMMENTI = `
  #ifdef GL_FRAGMENT_PRECISION_HIGH
  precision highp float;
  #else
  precision mediump float;
  #endif
  uniform sampler2D mappa; uniform float forza, luce, orlo; uniform vec3 tinta; varying vec2 vUv; varying float vY;
  void main() { vec4 c = texture2D(mappa, vUv); c.rgb += tinta * luce * c.a; gl_FragColor = c * (forza * (1.0 - smoothstep(orlo - 3.0, orlo + 3.0, vY))); }`;

const gira = (p, cx, cy, a, k = 1) => { const s = Math.sin(a) * k, c = Math.cos(a) * k, x = p[0] - cx, y = p[1] - cy; p[0] = cx + x * c - y * s; p[1] = cy + x * s + y * c; };
/** Come si piega ogni pezzo: «p» è il punto (nelle misure del disegno seduto), «s» lo stato; torna quanto segue il busto e quanto il mento. */
const PIEGA = {
  cappotto(p, s) { const w = liscio(890, 1450, p[1]), lato = p[0] < 541 ? -1 : 1; p[0] += w * (60 * s.dondola + 7 * s.onda(1.1, p[1] * 0.006 + p[0] * 0.003) + lato * 10 * s.aria); p[1] -= w * 26 * s.aria; return 0; },
  sotto(p, s) { gira(p, 526, 1232, (0.05 * s.scalcia * s.onda(1.05, 1.2) + 0.3 * s.dondola) * liscio(1205, 1262, p[1])); gira(p, 578, 790, (0.4 * s.dondola + 0.012 * s.scalcia * s.onda(1.05, 2)) * liscio(780, 930, p[1])); return 0; },
  sopra(p, s) {   // la gamba accavallata: dal ginocchio in giù dondola piano, e il piede batte il tempo
    const giu = liscio(690, 900, p[1]) * liscio(560, 625, p[0]);
    gira(p, 797, 1095, (0.13 * s.scalcia * s.onda(2.1) - 0.05 * s.scalcia + 0.3 * s.dondola) * liscio(1066, 1135, p[1]) * liscio(735, 760, p[0]));
    gira(p, 650, 660, (0.4 * s.dondola - 0.028 * s.scalcia * (0.5 + 0.5 * s.onda(1.05, 0.8)) - 0.1 * s.aria) * giu); return 0;
  },
  vita: (p) => 1 - liscio(585, 665, p[1]),
  braccio_s: (p) => 1 - liscio(470, 850, p[1]),   // la mano resta posata sul bordo
  mento(p, s) {   // l'avambraccio sta su, la mano tocca il mento e lo segue; per posarsi sul ginocchio gira attorno al gomito
    const su = 1 - liscio(330, 560, p[1]); if (s.posa > 0) { const w = s.posa * (1 - liscio(470, 640, p[1])); gira(p, 722, 610, -1.15 * w, 1 - 0.55 * w); }
    return [1, su * (1 - s.posa)];
  },
  ginocchio(p, s) { const w = (1 - liscio(640, 725, p[0])) * liscio(560, 610, p[1]); if (s.posa < 1) gira(p, 722, 640, 1.5 * (1 - s.posa) * w); return 1 - liscio(470, 640, p[1]); },
};

export function pezziSeduti(gl, programma) {
  let prog = programma(gl, VERTICI, FRAMMENTI), reti = {}; const posti = gl.createBuffer();
  /** Dalla lista dei pezzi (nome, posto nel disegno, posto nel foglio) alle reti di punti. */
  function prepara({ w: W, h: H, pezzi }) {
    for (const [nome, x0, y0, w, h, u, v, uw, vh] of pezzi) {
      const nx = Math.ceil(w / PASSO), ny = Math.ceil(h / PASSO), n = (nx + 1) * (ny + 1), punti = new Float32Array(n * 2), uv = new Float32Array(n * 2), lati = [];
      for (let j = 0, i = 0; j <= ny; j++) for (let q = 0; q <= nx; q++, i += 2) { punti[i] = x0 + w * q / nx; punti[i + 1] = y0 + h * j / ny; uv[i] = (u + uw * q / nx) / W; uv[i + 1] = (v + vh * j / ny) / H; if (q < nx && j < ny) { const a = j * (nx + 1) + q, b = a + nx + 1; lati.push(a, b, a + 1, a + 1, b, b + 1); } }
      const r = { punti, adesso: new Float32Array(n * 2), uv: gl.createBuffer(), lati: gl.createBuffer(), quanti: lati.length };
      gl.bindBuffer(gl.ARRAY_BUFFER, r.uv); gl.bufferData(gl.ARRAY_BUFFER, uv, gl.STATIC_DRAW); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, r.lati); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(lati), gl.STATIC_DRAW); reti[nome] = r;
    }
  }
  /** Disegna un pezzo. s: onda, dondola, scalcia, aria, posa (0 mano al mento, 1 sul ginocchio), corte (quanto si accorcia sotto il bordo), busto(x, y), mento [x, y] */
  function metti(nome, s, { foglio, vista, luce, tinta, orlo, forza = 1 }) {
    const r = reti[nome], piega = PIEGA[nome]; if (!r || forza <= 0.003) return;
    const p = [0, 0], fuori = r.adesso;
    for (let i = 0; i < fuori.length; i += 2) {
      p[0] = r.punti[i]; p[1] = r.punti[i + 1]; const segue = piega(p, s), b = segue[0] ?? segue; let x = X(p[0]), y = Y(p[1]);
      if (y > BORDO) y = BORDO + (y - BORDO) * s.corte;
      if (b > 0) { const [bx, by] = s.busto(x, y); x += (bx - x) * b; y += (by - y) * b; }
      if (segue[1]) { x += s.mento[0] * segue[1]; y += s.mento[1] * segue[1]; }
      fuori[i] = x; fuori[i + 1] = y;
    }
    const { a, u } = prog; gl.useProgram(prog.p); gl.bindTexture(gl.TEXTURE_2D, foglio);
    gl.bindBuffer(gl.ARRAY_BUFFER, posti); gl.bufferData(gl.ARRAY_BUFFER, fuori, gl.DYNAMIC_DRAW); gl.enableVertexAttribArray(a.aP); gl.vertexAttribPointer(a.aP, 2, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, r.uv); gl.enableVertexAttribArray(a.aUv); gl.vertexAttribPointer(a.aUv, 2, gl.FLOAT, false, 0, 0); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, r.lati);
    gl.uniform1i(u.mappa, 0); gl.uniform4fv(u.vista, vista); gl.uniform1f(u.forza, forza); gl.uniform1f(u.luce, luce); gl.uniform3fv(u.tinta, tinta); gl.uniform1f(u.orlo, orlo);
    gl.drawElements(gl.TRIANGLES, r.quanti, gl.UNSIGNED_SHORT, 0);
  }
  return { prepara, metti };
}

// Come Morgana compare e scompare: una sfera di luce che gira si scioglie in migliaia di granelli, e ognuno vola al suo posto,
// con il suo colore, dai piedi in su; per andarsene fanno la strada al contrario. I granelli si prendono da com'è in quel momento.
const PUNTI_V = `
  precision highp float;
  attribute vec2 aDove; attribute vec3 aCol; attribute vec4 aCaso;
  uniform vec4 vista, sfera;              // sfera: centro, raggio, tempo
  uniform vec2 campo;                     // dove cominciano i piedi e dove finisce la testa
  uniform float quanto, punto; uniform vec3 luce;
  varying vec4 vC;
  void main() {
    float su = clamp((campo.x - aDove.y) / (campo.x - campo.y), 0.0, 1.0);
    float k = clamp((quanto * 1.35 - 0.3 * su - 0.22 * aCaso.x) / 0.5, 0.0, 1.0); k = k * k * (3.0 - 2.0 * k);
    float giro = aCaso.y * 6.2832 + sfera.w * (0.5 + 0.5 * aCaso.w), alto = 2.0 * aCaso.z - 1.0, r = sqrt(1.0 - alto * alto), fondo = r * sin(giro);
    vec2 inizio = sfera.xy + sfera.z * (0.82 + 0.18 * aCaso.w) * vec2(r * cos(giro), alto + 0.22 * fondo);
    float volo = sin(3.14159 * k), a = aCaso.y * 6.2832 + k * 4.6;
    vec2 p = mix(inizio, aDove, k) + volo * (70.0 + 210.0 * aCaso.w) * vec2(cos(a), 0.55 * sin(a));
    gl_Position = vec4(p.x * vista.x + vista.z, p.y * vista.y + vista.w, 0.0, 1.0);
    gl_PointSize = max(1.0, punto * (0.65 + 0.8 * aCaso.w) * (1.0 + 0.5 * volo) * mix(0.72 + 0.3 * fondo, 0.95, k));
    vec3 c = mix(luce * (0.75 + 0.45 * fondo), aCol * 1.1 + 0.16 * luce, smoothstep(0.1, 0.85, k));
    vC = vec4(c, (0.55 + 0.45 * mix(0.5 + 0.5 * fondo, 1.0, k)) * (1.0 - smoothstep(0.9, 1.0, k)) * smoothstep(-0.16, 0.0, quanto));
  }`;
const PUNTI_F = `
  precision mediump float; varying vec4 vC;
  void main() { float d = length(gl_PointCoord - 0.5) * 2.0, a = (1.0 - smoothstep(0.25, 1.0, d)) * vC.a; gl_FragColor = vec4(vC.rgb * a, a * 0.55); }`;

/** Dove sono arrivati i granelli: da 0 (nessuno) a 1 (fino alla testa). */
export const arrivati = (quanto) => Math.min(1, Math.max(0, (quanto * 1.35 - 0.6) / 0.32));

export function scintille(gl, programma) {
  const prog = programma(gl, PUNTI_V, PUNTI_F), dati = gl.createBuffer(); let quanti = 0, campo = [0, 1];
  return {
    get pronte() { return quanti > 0; },
    /** Prende i granelli dall'immagine appena disegnata; «vista» è quella con cui è stata disegnata. */
    semina(vista, massimo) {
      const w = gl.drawingBufferWidth, h = gl.drawingBufferHeight, px = new Uint8Array(w * h * 4); gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, px);
      const buoni = [], ogni = Math.max(1, Math.floor(Math.sqrt((w * h) / 90000)));
      for (let y = 0; y < h; y += ogni) for (let x = 0; x < w; x += ogni) if (px[(y * w + x) * 4 + 3] > 150) buoni.push(y * w + x);
      if (buoni.length < 50) { quanti = 0; return false; }
      quanti = Math.min(massimo, buoni.length); const v = new Float32Array(quanti * 9); let giu = -1e9, su = 1e9;
      for (let i = 0; i < quanti; i++) {
        const o = buoni[Math.floor(Math.random() * buoni.length)], x = o % w, y = Math.floor(o / w), a = px[o * 4 + 3] / 255;
        const X = ((x + Math.random() * ogni) / w * 2 - 1 - vista[2]) / vista[0], Y = ((y + Math.random() * ogni) / h * 2 - 1 - vista[3]) / vista[1]; if (Y > giu) giu = Y; if (Y < su) su = Y;
        v.set([X, Y, px[o * 4] / 255 / a, px[o * 4 + 1] / 255 / a, px[o * 4 + 2] / 255 / a, Math.random(), Math.random(), Math.random(), Math.random()], i * 9);
      }
      campo = [giu, su]; gl.bindBuffer(gl.ARRAY_BUFFER, dati); gl.bufferData(gl.ARRAY_BUFFER, v, gl.STATIC_DRAW); return true;
    },
    /** Fino a che altezza del disegno la figura si vede già. */
    soglia: (quanto) => campo[0] - (campo[0] - campo[1]) * arrivati(quanto),
    get alta() { return campo[0] - campo[1]; },
    disegna(vista, quanto, { centro, raggio, tempo, punto, luce }) {
      if (!quanti) return;
      const { a, u } = prog; gl.useProgram(prog.p); gl.bindBuffer(gl.ARRAY_BUFFER, dati);
      for (const [n, c, da] of [['aDove', 2, 0], ['aCol', 3, 8], ['aCaso', 4, 20]]) { gl.enableVertexAttribArray(a[n]); gl.vertexAttribPointer(a[n], c, gl.FLOAT, false, 36, da); }
      gl.uniform4fv(u.vista, vista); gl.uniform4f(u.sfera, centro[0], centro[1], raggio, tempo); gl.uniform2f(u.campo, campo[0], campo[1]); gl.uniform1f(u.quanto, quanto); gl.uniform1f(u.punto, punto); gl.uniform3fv(u.luce, luce);
      gl.drawArrays(gl.POINTS, 0, quanti);
    },
  };
}

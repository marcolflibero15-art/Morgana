// La voce della scheda video arriva a pezzi (24 kHz): qui diventa un'unica onda continua, ricampionata alla frequenza
// della scheda audio, senza gradini tra un pezzo e l'altro. Prima di partire tiene da parte un po' di suono; se il
// suono finisce prima che arrivi il pezzo dopo, sfuma invece di "scattare" e riparte appena ne ha di nuovo abbastanza.
class VoceDiretta extends AudioWorkletProcessor {
  constructor(opzioni) {
    super();
    const o = (opzioni && opzioni.processorOptions) || {};
    const fonte = o.frequenza || 24000;
    this.passo = fonte / sampleRate;  // campioni della voce per ogni campione in uscita
    this.riserva = Math.round((o.riserva || 0.25) * fonte);  // quanto suono serve per partire
    this.ripresa = Math.round((o.ripresa || 0.2) * fonte);  // quanto ne serve per ripartire dopo una pausa
    this.massimaRipresa = Math.round(1.6 * fonte);
    // 12 millesimi per salire o scendere di volume: con meno, una pausa a metà parola si sentiva come uno scatto
    this.sfuma = Math.max(1, Math.round(0.012 * sampleRate));
    this.buffer = new Float32Array(1 << 20);  // anello: si allarga se la voce è molto avanti
    this.scritti = 0;  // campioni ricevuti in tutto
    this.pos = 0;  // dove sta suonando (con la virgola)
    this.volume = 0;
    this.stato = 'attesa';  // attesa | suona | muto | fine
    this.finiti = false;  // non arriva altro
    this.fermata = false;
    this.mutoDa = 0;
    const ricevi = ({ data }) => {
      if (data.tipo === 'pezzo') this.aggiungi(data.dati);
      else if (data.tipo === 'fine') this.finiti = true;
      else if (data.tipo === 'ferma') { this.fermata = true; this.finiti = true; }
      // il canale diretto con chi legge la voce dal server (voce_lettore.js): i pezzi non passano dalla finestra
      else if (data.tipo === 'porta' && data.porta) data.porta.onmessage = ricevi;
    };
    this.port.onmessage = ricevi;
  }

  aggiungi(dati) {
    const n = dati.length;
    const vivi = this.scritti - Math.floor(this.pos) + 4;
    if (vivi + n > this.buffer.length) {
      let dim = this.buffer.length;
      while (vivi + n > dim) dim *= 2;
      const nuovo = new Float32Array(dim), da = Math.max(0, Math.floor(this.pos) - 2);
      for (let i = da; i < this.scritti; i++) nuovo[i & (dim - 1)] = this.buffer[i & (this.buffer.length - 1)];
      this.buffer = nuovo;
    }
    const m = this.buffer.length - 1;
    for (let i = 0; i < n; i++) this.buffer[(this.scritti + i) & m] = dati[i];
    this.scritti += n;
  }

  campione(i) {
    if (i < 0 || i >= this.scritti) return 0;
    return this.buffer[i & (this.buffer.length - 1)];
  }

  process(_, uscite) {
    const out = uscite[0][0];
    if (!out) return this.stato !== 'fine';
    const disponibili = this.scritti - this.pos;
    // fermata mentre era zitta, o non è arrivato niente: finisce subito
    if (this.stato !== 'suona' && this.stato !== 'fine' && (this.fermata || (this.finiti && disponibili <= 0))) {
      this.stato = 'fine';
    } else if (this.stato === 'attesa' &&(disponibili >= this.riserva || (this.finiti && disponibili > 0))) {
      this.stato = 'suona'; this.port.postMessage({ tipo: 'partito' });
    } else if (this.stato === 'muto' && (disponibili >= this.ripresa || this.finiti)) {
      this.stato = 'suona';
      this.port.postMessage({ tipo: 'buco', ms: Math.round((currentTime - this.mutoDa) * 1000) });
      // se il suono arriva più lento della voce, a ogni pausa si aspetta un po' più di scorta: poche pause invece di
      // tanti singhiozzi
      this.ripresa = Math.min(this.ripresa * 2, this.massimaRipresa);
    }
    const passoVolume = 1 / this.sfuma;
    for (let k = 0; k < out.length; k++) {
      if (this.stato !== 'suona') { out[k] = 0; continue; }
      const resta = this.scritti - this.pos;
      // scende di volume se sta per restare senza suono (o se l'hanno fermata), altrimenti sale fino a 1
      const scendi = this.fermata || (!this.finiti && resta < (this.sfuma + 2) * this.passo);
      this.volume = scendi ? Math.max(0, this.volume - passoVolume) : Math.min(1, this.volume + passoVolume);
      const i = Math.floor(this.pos), f = this.pos - i;
      // interpolazione cubica (Catmull-Rom) tra i campioni vicini: più pulita di quella lineare
      const a = this.campione(i - 1), b = this.campione(i), c = this.campione(i + 1), d = this.campione(i + 2);
      const v = b + 0.5 * f * (c - a + f * (2 * a - 5 * b + 4 * c - d + f * (3 * (b - c) + d - a)));
      out[k] = v * this.volume;
      this.pos += this.passo;
      if (this.volume === 0 && scendi) {
        if (this.fermata) { this.stato = 'fine'; }
        else { this.stato = 'muto'; this.mutoDa = currentTime; }
      } else if (this.finiti && this.pos >= this.scritti) {
        this.stato = 'fine';
      }
    }
    if (this.stato === 'fine' && !this.avvisato) { this.avvisato = true; this.port.postMessage({ tipo: 'finito' }); }
    return this.stato !== 'fine';
  }
}

registerProcessor('voce-diretta', VoceDiretta);

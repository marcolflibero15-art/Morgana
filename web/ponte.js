// Il collegamento con il PC senza Tailscale (vedi morgana/ponte.py). Diretto, come in una videochiamata (WebRTC), quando
// la rete lo permette; se no cifrato su ntfy.sh (la riserva: più lenta, e con un limite di messaggi al giorno). Per «presentarsi»
// i due si scambiano gli indirizzi su ntfy, cifrati: chi gestisce ntfy vede solo lettere a caso.
// Per la pagina è come fetch() (Ponte.fetch) e come il WebSocket degli avvisi (Ponte.eventi).
(() => {
  const enc = new TextEncoder(), dec = new TextDecoder();
  const VALIDITA = 600000, PEZZO = 15000;
  let cfg = null, chiave = null, pronto = null, segnaPronto = null;
  let pc = null, canale = null, stato = 'avvio', seq = 0, ultimoPong = 0, prossimoTentativo = 0, attesaTentativo = 30000, apertura = false;
  const attese = new Map(), pezzi = new Map(), visti = new Map(), sulEvento = new Set(), sulloStato = new Set();
  pronto = new Promise((ok) => { segnaPronto = ok; });

  // --- la cifratura (la stessa del PC: AES-256-GCM, compresso, con l'ora e un numero a caso) ------------------------
  function b64(u8) {
    let s = '';
    for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000));
    return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  }
  function deb64(s) {
    const t = String(s || '').trim().replace(/-/g, '+').replace(/_/g, '/');
    const b = atob(t + '==='.slice((t.length + 3) % 4));
    const u = new Uint8Array(b.length); for (let i = 0; i < b.length; i++) u[i] = b.charCodeAt(i);
    return u;
  }
  const flussoIn = async (u8, t) => new Uint8Array(await new Response(new Blob([u8]).stream().pipeThrough(t)).arrayBuffer());
  const caso = (n) => [...crypto.getRandomValues(new Uint8Array(n))].map((x) => x.toString(16).padStart(2, '0')).join('');
  async function cifra(dati, argomento) {
    const piano = enc.encode(JSON.stringify({ ...dati, ts: Date.now(), n: caso(8) }));
    const compresso = await flussoIn(piano, new CompressionStream('deflate-raw'));
    const nonce = crypto.getRandomValues(new Uint8Array(12));
    const ct = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv: nonce, additionalData: enc.encode(argomento) }, chiave, compresso));
    const tutto = new Uint8Array(12 + ct.length); tutto.set(nonce); tutto.set(ct, 12);
    return b64(tutto);
  }
  async function decifra(testo, argomento) {
    try {
      const u = deb64(testo);
      const piano = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: u.subarray(0, 12), additionalData: enc.encode(argomento) }, chiave, u.subarray(12));
      const dati = JSON.parse(dec.decode(await flussoIn(new Uint8Array(piano), new DecompressionStream('deflate-raw'))));
      const adesso = Date.now();
      if (!dati.n || Math.abs(adesso - (dati.ts || 0)) > VALIDITA || visti.has(dati.n)) return null;
      visti.set(dati.n, adesso);
      if (visti.size > 2000) for (const [k, q] of visti) if (adesso - q > VALIDITA * 2) visti.delete(k);
      return dati;
    } catch { return null; }
  }

  function cambiaStato(s) {
    if (s === stato) return;
    stato = s;
    for (const f of sulloStato) { try { f(s); } catch { /* chi ascolta sbaglia: pazienza */ } }
  }

  // --- ntfy: presentarsi e la riserva --------------------------------------------------------------------------------
  // quando ntfy ha detto di no l'ultima volta: per dieci minuti non si insiste (consuma batteria e non serve)
  let rifiutato = 0;
  const bloccato = () => Date.now() - rifiutato < 600000;
  let svegliaAscolto = () => {};
  let rifiuti = 0;  // ntfy può rifiutare i messaggi mandati da una pagina: la rete c'è, ma la risposta non si può leggere
  async function pubblica(dati) {
    const corpo = await cifra(dati, cfg.pc);
    svegliaAscolto();  // la risposta arriva di lì: niente attese lunghe adesso
    let r;
    try { r = await fetch(`${cfg.ntfy}/${cfg.pc}`, { method: 'POST', body: corpo }); } catch (e) {
      if (navigator.onLine !== false && ++rifiuti >= 3) { rifiuti = 2; rifiutato = Date.now(); throw Object.assign(new Error('ntfy rifiuta i messaggi'), { limite: true }); }
      throw e;
    }
    rifiuti = 0;
    if (r.status === 429) rifiutato = Date.now();
    if (r.status === 429) throw Object.assign(new Error('ntfy: finiti i messaggi di oggi'), { limite: true });
    if (!r.ok) throw new Error('ntfy ' + r.status);
  }
  async function testoDi(m) {
    if (!m.attachment?.url) return m.message || '';
    if (!String(m.attachment.url).startsWith(cfg.ntfy) || (m.attachment.size || 0) > 3000000) return '';
    const r = await fetch(m.attachment.url); return r.ok ? r.text() : '';
  }
  async function ascoltaNtfy() {
    let da = Math.floor(Date.now() / 1000) - 5, attesa = 2000;
    for (;;) {
      // con l'app dietro le altre non si richiama: se serve, la sveglia la parte dell'app che resta in ascolto
      while (document.hidden || navigator.onLine === false) await new Promise((ok) => setTimeout(ok, 3000));
      try {
        const r = await fetch(`${cfg.ntfy}/${cfg.tel}/json?since=${da}`);
        if (!r.ok || !r.body) throw new Error('ntfy ' + r.status);
        attesa = 2000;
        const lettore = r.body.getReader();
        let resto = '';
        for (;;) {
          const { value, done } = await lettore.read();
          if (done) break;
          resto += dec.decode(value, { stream: true });
          const righe = resto.split('\n'); resto = righe.pop();
          for (const riga of righe) {
            if (!riga.trim()) continue;
            let m; try { m = JSON.parse(riga); } catch { continue; }
            if (m.event !== 'message') continue;
            da = m.id || da;
            const dati = await decifra(await testoDi(m), cfg.tel);
            if (dati) arrivato(dati, 'ntfy');
          }
        }
      } catch { /* ricomincia */ }
      await new Promise((ok) => { const t = setTimeout(ok, attesa); svegliaAscolto = () => { clearTimeout(t); ok(); }; });
      attesa = Math.min(attesa * 2, rifiuti >= 2 ? 600000 : 60000);
    }
  }

  // un messaggio dal PC (sul collegamento diretto o su ntfy)
  function arrivato(dati) {
    if (dati.t === 'pz') {  // un pezzo di un messaggio lungo
      const p = pezzi.get(dati.id) || []; p[dati.i] = dati.d; pezzi.set(dati.id, p);
      if (p.filter((x) => x !== undefined).length < dati.n) return;
      pezzi.delete(dati.id);
      try { dati = JSON.parse(p.join('')); } catch { return; }
    }
    if (dati.t === 'pong') { ultimoPong = Date.now(); return; }
    if (dati.t === 'ev') { for (const f of sulEvento) { try { f(dati.d); } catch { /* idem */ } } return; }
    const chi = attese.get(String(dati.id));
    if (chi) { attese.delete(String(dati.id)); chi(dati); }
  }
  function aspetta(id, ms) {
    return new Promise((ok, ko) => {
      const timer = setTimeout(() => { attese.delete(String(id)); ko(new Error('nessuna risposta dal PC')); }, ms);
      attese.set(String(id), (d) => { clearTimeout(timer); ok(d); });
    });
  }
  // una promessa che può fallire quando non la aspetta più nessuno (il messaggio non è partito): non è un errore della pagina
  const tranquilla = (p) => { p.catch(() => {}); return p; };

  // --- il collegamento diretto -----------------------------------------------------------------------------------------
  function mandaCanale(dati) {
    const testo = JSON.stringify(dati);
    if (testo.length <= PEZZO) { canale.send(testo); return; }
    const id = caso(4), n = Math.ceil(testo.length / PEZZO);
    for (let i = 0; i < n; i++) canale.send(JSON.stringify({ t: 'pz', id, i, n, d: testo.slice(i * PEZZO, (i + 1) * PEZZO) }));
  }
  const diretto = () => canale?.readyState === 'open';
  const tempi = {};  // quanto ci mette ogni passo dell'ultimo collegamento diretto (ms), per capire se è lento
  async function apriDiretto() {
    if (!window.RTCPeerConnection) throw new Error('niente WebRTC');
    const t0 = performance.now(), segna = (k) => { tempi[k] = Math.round(performance.now() - t0); };
    for (const k of Object.keys(tempi)) delete tempi[k];
    chiudiDiretto();
    pc = new RTCPeerConnection({ iceServers: (cfg.stun || []).map((urls) => ({ urls })) });
    canale = pc.createDataChannel('morgana', { ordered: true });
    const aperto = tranquilla(new Promise((ok, ko) => {
      canale.onopen = ok;
      setTimeout(() => ko(new Error('il collegamento diretto non si apre')), 15000);
    }));
    canale.onmessage = (e) => { try { arrivato(JSON.parse(e.data)); } catch { /* messaggio rotto */ } };
    canale.onclose = () => { if (stato === 'diretto') { cambiaStato('cerco'); prossimoTentativo = Date.now() + 1500; } };
    pc.onconnectionstatechange = () => { if (['failed', 'disconnected'].includes(pc?.connectionState) && stato === 'diretto') canale?.close(); };
    // gli indirizzi di rete: quelli di casa e quello visto da fuori (grazie al server STUN). Appena c'è quello di fuori
    // si parte (di solito in mezzo secondo); al massimo si aspetta un secondo e mezzo
    const raccolti = new Promise((ok) => {
      const t = setTimeout(ok, 1500);
      const fatto = () => { clearTimeout(t); setTimeout(ok, 120); };
      pc.onicecandidate = (e) => { if (!e.candidate || / typ srflx /.test(e.candidate.candidate)) fatto(); };
      pc.onicegatheringstatechange = () => { if (pc.iceGatheringState === 'complete') fatto(); };
    });
    await pc.setLocalDescription(await pc.createOffer());
    await raccolti; segna('indirizzi');
    const id = 'o' + caso(4), risposta = tranquilla(aspetta(id, 20000));
    await pubblica({ t: 'offerta', id, sdp: pc.localDescription.sdp }); segna('offerta');
    const r = await risposta; segna('risposta');
    if (!r.sdp) throw new Error(r.errore || 'il PC non vuole il diretto');
    await pc.setRemoteDescription({ type: 'answer', sdp: r.sdp });
    await aperto; segna('aperto');
    ultimoPong = Date.now();
    cambiaStato('diretto');
  }
  function chiudiDiretto() {
    try { canale?.close(); } catch { /* già chiuso */ }
    try { pc?.close(); } catch { /* idem */ }
    canale = null; pc = null;
  }

  // Tiene in piedi il collegamento: il diretto appena si può (e di nuovo se cade); intanto, se il PC risponde su ntfy,
  // la riserva. Se il PC non risponde affatto (spento, o Morgana chiusa) si riprova sempre più di rado: ogni tentativo
  // costa due messaggi ntfy, e ce ne sono 250 al giorno.
  async function custode() {
    for (let primo = true; ; primo = false) {
      if (!primo) await new Promise((ok) => setTimeout(ok, 1000));
      if (document.hidden) continue;
      if (diretto()) {
        if (Date.now() - ultimoPong > 20000) try { mandaCanale({ t: 'ping' }); } catch { /* cade */ }
        if (Date.now() - ultimoPong > 50000) { chiudiDiretto(); cambiaStato('cerco'); }
        continue;
      }
      if (Date.now() < prossimoTentativo) continue;
      if (stato !== 'riserva') cambiaStato('cerco');
      try {
        apertura = true;
        await apriDiretto();
        attesaTentativo = 30000;
      } catch (e) {
        chiudiDiretto();
        apertura = false;
        if (e?.limite) { cambiaStato('spento'); prossimoTentativo = Date.now() + 3600000; continue; }
        // il diretto non passa: il PC c'è almeno sulla riserva?
        if (stato !== 'riserva') {
          try { const r = await richiesta({ m: 'GET', p: '/api/telefono/io' }, 25000); cambiaStato(r.s < 500 ? 'riserva' : 'spento'); }
          catch { cambiaStato('spento'); }
        }
        prossimoTentativo = Date.now() + attesaTentativo;
        attesaTentativo = Math.min(attesaTentativo * 2, 600000);
      } finally { apertura = false; }
    }
  }
  document.addEventListener('visibilitychange', () => {  // tornato all'app: si riprova subito
    if (!document.hidden && !diretto() && cfg && !bloccato()) { prossimoTentativo = 0; attesaTentativo = 30000; }
  });

  // la rete è tornata (o è cambiata): si ricomincia da capo
  window.addEventListener('online', () => { rifiuti = 0; rifiutato = 0; if (!diretto()) { prossimoTentativo = 0; attesaTentativo = 30000; } });

  // --- le richieste --------------------------------------------------------------------------------------------------
  async function richiesta(req, ms = 180000) {
    // mentre il diretto si sta aprendo (all'avvio dell'app ci vuole qualche secondo) si aspetta lui: ogni richiesta
    // sulla riserva costa due dei 250 messaggi ntfy del giorno
    for (let i = 0; i < 40 && !diretto() && apertura; i++) await new Promise((ok) => setTimeout(ok, 200));
    const id = ++seq, pacchetto = { t: 'req', id, g: cfg.gettone, ua: navigator.userAgent, ...req };
    const risposta = tranquilla(aspetta(id, ms));
    if (diretto()) mandaCanale(pacchetto);
    else await pubblica(pacchetto);
    return risposta;
  }
  // come fetch(): Ponte.fetch('/api/chat', { method: 'POST', body: … })
  async function fetchPonte(percorso, init = {}) {
    await pronto;
    const metodo = (init.method || 'GET').toUpperCase();
    const h = {};
    let corpo = init.body ?? null;
    for (const [k, v] of Object.entries(init.headers instanceof Headers ? Object.fromEntries(init.headers) : init.headers || {})) h[k.toLowerCase()] = v;
    if (corpo instanceof FormData || corpo instanceof URLSearchParams) {
      const fatto = new Response(corpo); h['content-type'] = fatto.headers.get('content-type'); corpo = new Uint8Array(await fatto.arrayBuffer());
    } else if (corpo instanceof Blob) { h['content-type'] ||= corpo.type; corpo = new Uint8Array(await corpo.arrayBuffer()); }
    else if (typeof corpo === 'string') { h['content-type'] ||= 'text/plain;charset=UTF-8'; corpo = enc.encode(corpo); }
    else if (corpo instanceof ArrayBuffer) corpo = new Uint8Array(corpo);
    const lavoro = richiesta({ m: metodo, p: percorso, h, b: corpo ? b64(corpo) : '' }, diretto() ? 180000 : 90000);
    const r = await (init.signal ? Promise.race([lavoro, new Promise((_, ko) => {
      if (init.signal.aborted) ko(new DOMException('fermata', 'AbortError'));
      init.signal.addEventListener('abort', () => ko(new DOMException('fermata', 'AbortError')));
    })]) : lavoro);
    if (!diretto() && stato !== 'riserva' && r.s < 500) cambiaStato('riserva');
    const vuota = [101, 204, 205, 304].includes(r.s);
    return new Response(vuota ? null : deb64(r.b || ''), { status: r.s || 502, headers: r.h || {} });
  }

  window.Ponte = {
    async configura(c) {
      if (!c?.chiave || !c?.pc || !c?.tel || !c?.gettone) return false;
      cfg = { ntfy: 'https://ntfy.sh', stun: ['stun:stun.l.google.com:19302'], ...c };
      chiave = await crypto.subtle.importKey('raw', deb64(cfg.chiave), 'AES-GCM', false, ['encrypt', 'decrypt']);
      segnaPronto(true);
      apertura = !!window.RTCPeerConnection;  // il primo tentativo del diretto parte subito: le richieste lo aspettano
      ascoltaNtfy(); custode();
      return true;
    },
    attivo: () => !!cfg,
    stato: () => stato,
    tempi: () => ({ ...tempi }),
    fetch: fetchPonte,
    eventi(f) { sulEvento.add(f); },
    cambi(f) { sulloStato.add(f); },
    // (per le prove)
    _cifra: (d, a) => cifra(d, a), _decifra: (t, a) => decifra(t, a),
  };
})();

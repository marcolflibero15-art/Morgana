// Le cose che Morgana sa dire subito, senza cervello, quando risponde il telefono da solo: feste, tempo, cosa sa fare davvero.
// Le stesse regole di sapere.py; le espressioni e le risposte stanno in sapere.json, uno solo per tutti e due.
(() => {
  let E = null;
  const GIORNI = ['domenica', 'lunedì', 'martedì', 'mercoledì', 'giovedì', 'venerdì', 'sabato'];
  const MESI = ['gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno', 'luglio', 'agosto', 'settembre', 'ottobre', 'novembre', 'dicembre'];
  const PARTI = { mattina: [6, 12], pomeriggio: [12, 18], sera: [18, 24], notte: [0, 6] };
  const pronto = (async () => {
    try { const r = await fetch('/static/sapere.json'); if (r.ok) E = await r.json(); } catch { /* senza elenco risponde il cervello, come prima */ }
  })();
  const liscia = (p) => p.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '');
  function parole(testo) {
    let dette = String(testo || '').normalize('NFC').match(/[\p{L}\p{N}]+/gu) || [], lisce = dette.map(liscia);
    const via = (da, a) => { dette = dette.slice(da, a); lisce = lisce.slice(da, a); };
    while (lisce.length && ['morgana', 'ehi', 'hey', 'ok', 'ciao', 'senti', 'scusa'].includes(lisce[0])) via(1);
    while (lisce.length && ['morgana', 'grazie', 'favore', 'cortesia'].includes(lisce[lisce.length - 1])) {
      const n = lisce.length, per = ['favore', 'cortesia'].includes(lisce[n - 1]) && n > 1 && lisce[n - 2] === 'per';
      via(0, per ? n - 2 : n - 1);
    }
    return [dette, lisce];
  }
  const spoglia = (t) => parole(t)[1].join(' ');
  const tutta = (e, s) => new RegExp(`^(?:${e})$`).test(s);
  const inizia = (e, s) => { const m = s.match(new RegExp(`^(?:${e})(?= |$)`)); return m ? m[0] : ''; };
  const quante = (s) => (s ? s.split(' ').length : 0);

  // --- Le feste
  const due = (n) => String(n).padStart(2, '0');
  const iso = (d) => `${d.getFullYear()}-${due(d.getMonth() + 1)}-${due(d.getDate())}`;
  const fraGiorni = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
  function pasqua(anno) {
    const q = Math.floor, a = anno % 19, b = q(anno / 100), c = anno % 100, d = q(b / 4), e = b % 4, g = q((8 * b + 13) / 25);
    const h = (19 * a + b - d - g + 15) % 30, i = q(c / 4), k = c % 4, j = (32 + 2 * e + 2 * i - h - k) % 7, m = q((a + 11 * h + 22 * j) / 451), t = h + j - 7 * m + 114;
    return new Date(anno, q(t / 31) - 1, (t % 31) + 1);
  }
  function festa(d) {
    if (!E) return ['', false];
    const p = pasqua(d.getFullYear()), chiave = `${d.getMonth() + 1}-${d.getDate()}`;
    if (iso(d) === iso(p)) return ['Pasqua', true];
    if (iso(d) === iso(fraGiorni(p, 1))) return ['Pasquetta', true];
    if (E.feste[chiave]) return [E.feste[chiave], true];
    return [E.quasi_feste[chiave] || '', false];
  }
  const dettaFesta = (d = new Date()) => [['È', d], ['Domani è', fraGiorni(d, 1)]].map(([quando, g]) => {
    const [nome, vero] = festa(g);
    return nome ? ` ${quando} ${nome}${vero ? ', giorno festivo: molti negozi sono chiusi o fanno orario ridotto' : ''}.` : '';
  }).join('');
  const oggiAParole = (d = new Date()) => { const [nome] = festa(d); return `${GIORNI[d.getDay()]} ${d.getDate()} ${MESI[d.getMonth()]}${nome ? ', ' + nome : ''}`; };

  // --- Il tempo
  const VUOTO = () => ({ chiede: '', quando: '', citta: '', qui: false, casa: false });
  function tempoChiesto(testo, prima = null) {
    const t = E?.tempo, [dette, lisce] = parole(testo);
    if (!t || !lisce.length || lisce.length > 14) return null;
    let trovato = VUOTO();
    const pezzo = (i) => {
      const resto = lisce.slice(i).join(' ');
      for (const [nome, e] of t.quando) {
        const m = inizia(e, resto);
        if (m) { if (trovato.quando) return 0; trovato.quando = nome; return quante(m); }
      }
      for (const chiave of ['qui', 'casa']) { const m = inizia(t[chiave], resto); if (m) { trovato[chiave] = true; return quante(m); } }
      if (['a', 'ad', 'di', 'in', 'per'].includes(lisce[i]) && i + 1 < lisce.length && !trovato.citta) {
        let fine = i + 1;
        while (fine < lisce.length && fine - i <= 4) {
          const coda = lisce.slice(fine).join(' ');
          if (fine > i + 1 && [...t.quando.map(([, e]) => e), t.tempo, t.pioggia, t.gradi].some((e) => inizia(e, coda))) break;
          fine++;
        }
        const citta = lisce.slice(i + 1, fine);
        if (citta.some((p) => tutta(t.non_citta, p) || /^\d+$/.test(p)) || citta.join(' ').length < 2) return 0;
        trovato.citta = dette.slice(i + 1, fine).join(' ').replace(/\b(l|d|all|dell|nell|sant) (?=[\p{L}])/giu, "$1'");
        return fine - i;
      }
      return 0;
    };
    const coda = (i) => { while (i < lisce.length) { const n = pezzo(i); if (!n) return false; i += n; } return true; };
    if (prima && lisce[0] === 'e' && lisce.length > 1) {  // «e domani?», «e a Milano?»
      if (coda(1) && (trovato.quando || trovato.citta || trovato.qui || trovato.casa)) {
        return { ...prima, quando: trovato.quando || prima.quando, citta: trovato.citta || (trovato.qui || trovato.casa ? '' : prima.citta), qui: trovato.qui, casa: trovato.casa };
      }
      trovato = VUOTO();
    }
    let i = lisce[0] === 'e' ? 1 : 0;
    for (let giro = 0; giro < 2; giro++) if (i < lisce.length) i += pezzo(i);
    const resto = lisce.slice(i).join(' ');
    for (const chiede of ['tempo', 'pioggia', 'gradi']) {
      const m = inizia(`${t.inizio}(?:${t[chiede]})`, resto);
      if (m) { trovato.chiede = chiede; return coda(i + quante(m)) ? trovato : null; }
    }
    return null;
  }
  const a = (citta) => (/^a/i.test(citta) ? 'ad ' : 'a ') + citta;
  const gradi = (n) => (n < 0 ? `${n === -1 ? "c'è" : 'ci sono'} ${-n} grad${n === -1 ? 'o' : 'i'} sotto zero` : n === 1 ? "c'è 1 grado" : n === 0 ? 'ci sono zero gradi' : `ci sono ${n} gradi`);
  const pioggia = (p) => (p >= 55 ? `pioggia probabile, ${p} per cento: prendi l'ombrello` : p >= 25 ? `un po' di rischio di pioggia, ${p} per cento` : 'niente pioggia');
  const cielo = (codice, quando) => E.tempo[quando][codice] || (quando === 'adesso' ? 'il tempo è variabile' : 'variabile');
  const pezzoGiorno = (g) => `${cielo(g.codice, 'poi')}, tra ${g.min} e ${g.max} gradi, ${pioggia(g.pioggia || 0)}`;
  const maiuscola = (s) => s.slice(0, 1).toUpperCase() + s.slice(1);
  const daIso = (s) => { const [x, y, z] = s.split('-').map(Number); return new Date(x, y - 1, z); };
  function tempoDetto(m, chiede = 'tempo', quandoTutto = '', adesso = new Date()) {
    const citta = a(m.citta), giorni = m.giorni, oggi = giorni.length ? giorni[0].data : iso(adesso), base = daIso(oggi);
    const perData = Object.fromEntries(giorni.map((g) => [g.data, g])), fra = (n) => perData[iso(fraGiorni(base, n))];
    const [quando, parte = ''] = quandoTutto.split(':'), oraDi = (h) => parseInt(h.ora, 10);
    if (['', 'adesso', 'oggi'].includes(quando) && !parte) {
      const g = giorni[0], ora = adesso.getHours(), dopo = (m.prossime_ore || []).filter((h) => h.data === oggi && oraDi(h) > ora);
      if (chiede === 'pioggia') {
        if (m.codice >= 51) { const smette = dopo.find((h) => h.pioggia < 30); return `Sì, ${citta} ${cielo(m.codice, 'adesso')}.${smette ? ` Dovrebbe smettere verso le ${oraDi(smette)}.` : ''}`; }
        const bagnata = dopo.find((h) => h.pioggia >= 50);
        if (bagnata) return `Adesso no, ma ${citta} verso le ${oraDi(bagnata)} è probabile: ${bagnata.pioggia} per cento. Prendi l'ombrello.`;
        const resto = dopo.length ? Math.max(...dopo.map((h) => h.pioggia)) : g.pioggia || 0;
        return `No, ${citta} non piove${resto < 25 ? ', e oggi non dovrebbe.' : `. Più tardi c'è un po' di rischio, ${resto} per cento.`}`;
      }
      const sentita = Math.abs(m.percepita - m.temperatura) < 3 ? '' : `, ma se ne sentono ${m.percepita}`;
      const prima = `${maiuscola(citta)} ${gradi(m.temperatura)}${sentita}${chiede === 'tempo' ? `${sentita ? ',' : ''} e ${cielo(m.codice, 'adesso')}` : ''}`;
      if (ora >= 20 && quando !== 'adesso' && fra(1)) return `${prima}. Domani ${pezzoGiorno(fra(1))}.`;  // di sera quello che conta è domani
      return `${prima}. Oggi tra ${g.min} e ${g.max} gradi${m.codice < 51 ? `, ${pioggia(g.pioggia || 0)}.` : '.'}`;
    }
    if (quando === 'weekend') {
      const scelti = [0, 1, 2, 3, 4, 5, 6].filter((n) => [0, 6].includes(fraGiorni(base, n).getDay())).slice(0, base.getDay() === 0 ? 1 : 2).map(fra).filter(Boolean);
      return scelti.length ? `${maiuscola(citta)}: ${scelti.map((g) => `${GIORNI[daIso(g.data).getDay()]} ${pezzoGiorno(g)}`).join('; ')}.` : '';
    }
    if (quando === 'giorni') return `${maiuscola(citta)}: ${giorni.slice(0, 3).map((g, i) => `${['oggi', 'domani', 'dopodomani'][i]} ${pezzoGiorno(g)}`).join('; ')}.`;
    let n = ['oggi', 'domani', 'dopodomani'].indexOf(quando), nome = n > 0 ? quando : '';
    if (n < 0) { const voluto = +quando[1]; n = (voluto - base.getDay() + 7) % 7 || 7; nome = GIORNI[voluto]; }
    let g = fra(n);
    if (parte) {
      const [da, al] = PARTI[parte];
      if (parte === 'notte') n += 1;  // «stanotte» è già domani
      const giorno = iso(fraGiorni(base, n)), ore = (m.prossime_ore || []).filter((h) => h.data === giorno && oraDi(h) >= da && oraDi(h) < al);
      if (!ore.length) return '';
      nome = quando === 'oggi' ? { mattina: 'stamattina', pomeriggio: 'oggi pomeriggio', sera: 'stasera', notte: 'stanotte' }[parte] : `${nome} ${parte}`;
      const t = ore.map((h) => h.temperatura), codici = ore.map((h) => h.codice), peggio = Math.max(...codici), volte = (c) => codici.filter((x) => x === c).length;
      g = { codice: peggio >= 45 ? peggio : [...new Set(codici)].sort((x, y) => volte(y) - volte(x))[0], min: Math.min(...t), max: Math.max(...t), pioggia: Math.max(...ore.map((h) => h.pioggia)) };
    }
    if (!g) return '';
    const p = g.pioggia || 0;
    if (chiede === 'pioggia') {
      return p >= 55 ? `Sì, ${nome} ${citta} è probabile che piova: ${p} per cento.`
        : p >= 25 ? `Forse: ${nome} ${citta} c'è il ${p} per cento di probabilità. Meglio portare l'ombrello.` : `No, ${nome} ${citta} non dovrebbe piovere.`;
    }
    if (g.max - g.min <= 1) return `${maiuscola(nome)} ${citta}: ${cielo(g.codice, 'poi')}, intorno ai ${g.max} gradi, ${pioggia(p)}.`;
    return `${maiuscola(nome)} ${citta}: ${pezzoGiorno(g)}.`;
  }
  async function leggi(url) {
    const c = new AbortController(), t = setTimeout(() => c.abort(), 9000);
    try { const r = await fetch(url, { signal: c.signal }); return r.ok ? await r.json() : null; } catch { return null; } finally { clearTimeout(t); }
  }
  async function chiediTempo(citta, punto) {  // gli stessi dati (gratis, senza chiave) di servizi.meteo
    let l = punto && { name: punto.citta || citta || 'dove sei', latitude: Math.round(punto.lat * 100) / 100, longitude: Math.round(punto.lon * 100) / 100 };  // (il punto preciso resta sul telefono: per il tempo basta la zona)
    if (!l) l = (await leggi(`https://geocoding-api.open-meteo.com/v1/search?name=${encodeURIComponent(String(citta).split(',')[0].trim())}&count=1&language=it&format=json`))?.results?.[0];
    if (!l) return null;
    const f = await leggi(`https://api.open-meteo.com/v1/forecast?latitude=${l.latitude}&longitude=${l.longitude}&current=temperature_2m,apparent_temperature,weather_code`
      + '&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max&hourly=precipitation_probability,weather_code,temperature_2m&timezone=auto&forecast_days=8&forecast_hours=60');
    if (!f?.current || !f.daily) return null;
    const R = Math.round, h = f.hourly || { time: [] };
    return {
      citta: l.name, codice: f.current.weather_code, temperatura: R(f.current.temperature_2m), percepita: R(f.current.apparent_temperature),
      giorni: f.daily.time.map((d, i) => ({ data: d, codice: f.daily.weather_code[i], min: R(f.daily.temperature_2m_min[i]), max: R(f.daily.temperature_2m_max[i]), pioggia: f.daily.precipitation_probability_max[i] || 0 })),
      prossime_ore: h.time.map((x, i) => ({ data: x.slice(0, 10), ora: x.slice(11, 16), codice: h.weather_code[i], temperatura: R(h.temperature_2m[i]), pioggia: h.precipitation_probability[i] || 0 })),
    };
  }

  // --- Cosa sa fare davvero
  function soFare(testo, { solo = false } = {}) {
    const frase = spoglia(testo), n = quante(frase);
    if (!E || n < 2 || n > 16) return null;
    if (tutta(E.cosa_sai, frase)) return { id: 'tutto', testo: solo ? E.riassunto_solo : E.riassunto, pc: false, si: true };
    const m = frase.match(new RegExp(E.abile)), chiede = m || (E.chiede && frase.match(new RegExp(E.chiede)));  // «puoi collegarti a Steam?» è sempre una domanda su cosa sa fare
    const c = chiede && E.capacita.find((x) => (m || x.anche_puoi) && tutta(x.cosa, chiede[1]));
    if (!c) return null;
    const si = c.si !== false;
    const via = c.funzione && typeof mancaQui === 'function' && mancaQui(c.funzione);  // è nel magazzino del PC (telefono.js)
    return { id: c.id, testo: c.testo + (via ? E.non_ce_solo : c.prova && si ? ` Prova con «${c.prova}».` : ''), pc: !!c.pc && !via, si, dalTelefono: c.dal_telefono || '' };
  }

  // --- I fatti precisi e le cose pericolose: non si dicono a memoria (sapere.py: da_verificare)
  function daVerificare(testo) {
    const frase = spoglia(testo), n = quante(frase), c = (r) => new RegExp(r).test(frase);
    if (!E?.fatti || n < 3 || n > 40) return null;
    if (c(E.pericoli.domanda) && c(E.pericoli.cosa)) return E.pericoli;
    return c(E.fatti.domanda) && !c(E.fatti.altro) ? E.fatti : null;
  }

  // --- «È aperto?»
  function chiedeSeAperto(testo, prima = '') {
    const d = E?.aperture, frase = spoglia(testo);
    if (!d || !frase || quante(frase) > 22) return false;
    const altro = new RegExp(d.altro).test(frase);
    if (new RegExp(d.domanda).test(frase)) return !altro;
    return !!prima && new RegExp(d.seguito).test(frase) && quante(frase) <= 7 && !altro && chiedeSeAperto(prima);
  }
  const diceSeAperto = (r) => !!E && new RegExp(E.aperture.detto).test(spoglia(r));
  const controllaApertura = () => E.aperture.controlla.replace('{oggi}', oggiAParole());
  const aperturaNonControllata = () => {
    const [nome, vero] = festa(new Date());
    return E.aperture.onesta.replace('{oggi}', vero ? `oggi è ${nome} e molti cambiano orario` : 'gli orari cambiano');
  };

  let ultimo = { quando: 0, chiesto: null };  // l'ultima domanda sul tempo: per «e domani?»
  // Prima del cervello, da solo: la frase pronta, o '' se ci deve pensare lui
  async function rispondi(testo, { citta = '', dove = null, solo = false, chiusa = false } = {}) {
    await pronto;
    if (!E) return '';
    const t = tempoChiesto(testo, Date.now() - ultimo.quando < 180000 ? ultimo.chiesto : null);
    if (t) {
      const p = t.citta || t.casa ? null : dove?.(), punto = p && p.lat != null ? p : null;
      if (!t.citta && !punto && !citta) return '';
      const m = await chiediTempo(t.citta || citta, punto), detto = m && tempoDetto(m, t.chiede, t.quando);
      if (detto) { ultimo = { quando: Date.now(), chiesto: t }; return detto; }
      return '';
    }
    const c = soFare(testo, { solo });
    if (!c) return '';
    if (c.dalTelefono && !chiusa) return c.dalTelefono;  // senza PC si fa anche da qui
    if (c.pc && solo) return '';  // senza nessun PC lo spiega il cervello, che sa che cosa può fare questo telefono
    return c.testo + (c.pc && c.si ? ` ${chiusa ? E.serve_morgana : E.serve_pc}` : '');
  }
  window.sapere = {
    pronto, rispondi, festa, dettaFesta, oggiAParole, tempoChiesto, tempoDetto, chiediTempo, soFare, chiedeSeAperto, diceSeAperto, controllaApertura, aperturaNonControllata,
    daVerificare, serveDove: (testo) => { const t = tempoChiesto(testo); return !!t && !t.citta && !t.casa; },
    sulPc: () => E?.sul_pc || '',
  };
})();

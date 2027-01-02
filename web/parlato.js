// Il testo come si DICE, per quando il telefono parla da solo (a PC spento o senza PC): orari, date, soldi, misure, sigle e
// numeri scritti in parole, così la voce non inciampa. Sono le stesse regole di morgana/parlato.py, che valgono per il PC:
// cambiandole lì vanno cambiate anche qui. window.comeSiDice(testo, { parola: 'come si dice' })
(() => {
  const L = '\\wÀ-ÖØ-öø-ÿ', CONFINE = `(?:(?<=[${L}])(?![${L}])|(?<![${L}])(?=[${L}]))`;
  // le lettere accentate contano come lettere (in JavaScript \w e \b non le vedono)
  const X = (src, flag = 'g') => {
    let fuori = '', dentro = false;
    for (let i = 0; i < src.length; i++) {
      const c = src[i];
      if (c === '\\') {
        const d = src[++i];
        fuori += d === 'w' ? (dentro ? L : `[${L}]`) : d === 'b' ? CONFINE : c + d;
      } else { if (c === '[' && !dentro) dentro = true; else if (c === ']') dentro = false; fuori += c; }
    }
    return new RegExp(fuori, flag);
  };
  const MESI = 'gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre'.split(' ');
  const MESE = `(?:${MESI.join('|')})`, S = String.raw;
  const UNITA = [[S`[Kk][Mm]/h`, 'chilometri orari'], [S`[Kk][Mm]`, 'chilometri'], [S`[Kk][Gg]`, 'chili'], ['cm', 'centimetri'],
    ['mm', 'millimetri'], ['(?:m²|m2|mq)', 'metri quadrati'], ['(?:m³|m3|mc)', 'metri cubi'], ['ml', 'millilitri'],
    ['k[Ww]h', 'chilowattora'], ['k[Ww]', 'chilowatt'], ['mAh', 'milliampere ora'], ['W', 'watt'], ['V', 'volt'],
    ['(?:Mbps|Mb/s|Mbit/s)', 'megabit al secondo'], ['(?:Gbps|Gb/s)', 'gigabit al secondo'], ['MB/s', 'mega al secondo'],
    ['GB/s', 'giga al secondo'], ['GB', 'giga'], ['MB', 'mega'], ['[Kk]B', 'kilobyte'], ['TB', 'tera'], ['GHz', 'gigahertz'],
    ['MHz', 'megahertz'], ['kHz', 'chilohertz'], ['Hz', 'hertz'], ['(?:fps|FPS)', 'fotogrammi al secondo'], ['kcal', 'chilocalorie'],
    ['ms', 'millisecondi'], ['min', 'minuti'], ['sec', 'secondi'], ['gg', 'giorni'], ['h', 'ore'], ['m', 'metri'], ['g', 'grammi'],
    ['l', 'litri'], ['s', 'secondi']].map(([a, b]) => [X(S`(\d)\s?` + a + S`(?![\w'’/²³])`), `$1 ${b}`]);
  const ABBREVIAZIONI = [[S`\b(ecc|etc)\.(?=\s*$)`, 'eccetera.'], [S`\bp\.\s?es\.\s`, 'per esempio '], [S`\bes\.\s`, 'per esempio '],
    [S`\becc\.?(?=\s|$|[,;)])`, 'eccetera'], [S`\betc\.?(?=\s|$|[,;)])`, 'eccetera'], [S`\b(?:n|nr|num)\.\s?(?=\d)`, 'numero '],
    [S`\bn[°º]\s?(?=\d)`, 'numero '], [S`\btel\.\s`, 'telefono '], [S`\bvs\.?\s`, 'contro '], [S`\bdott\.ssa\s`, 'dottoressa '],
    [S`\bdott\.\s`, 'dottor '], [S`\bdr\.\s`, 'dottor '], [S`\bsig\.ra\s`, 'signora '], [S`\bsig\.\s`, 'signor '],
    [S`\bprof\.ssa\s`, 'professoressa '], [S`\bprof\.\s`, 'professor '], [S`\bavv\.\s`, 'avvocato '], [S`\bing\.\s`, 'ingegner '],
    [S`\bca\.\s`, 'circa '], [S`\bpag\.\s`, 'pagina '], [S`\bart\.\s(?=\d)`, 'articolo '], [S`\bcap\.\s(?=\d)`, 'capitolo '],
    [S`\bfig\.\s(?=\d)`, 'figura '], [S`\bs\.p\.a\.?(?!\w)`, 'S.P.A.'], [S`\bs\.r\.l\.?(?!\w)`, 'S.R.L.'],
    [S`\ba\.\s?c\.(?!\w)`, 'avanti Cristo'], [S`\bd\.\s?c\.(?!\w)`, 'dopo Cristo'], [S`\bh\s?24\b`, '24 ore su 24'],
    [S`\bmax\.?\s(?=\d)`, 'massimo '], [S`\bmin\.?\s(?=\d)`, 'minimo '], [S`\bc/o\s`, 'presso ']].map(([a, b]) => [X(a, 'gi'), b]);
  const SINGOLARI = { minuti: 'minuto', secondi: 'secondo', ore: 'ora', giorni: 'giorno', metri: 'metro', chili: 'chilo', chilometri: 'chilometro',
    centimetri: 'centimetro', millimetri: 'millimetro', grammi: 'grammo', litri: 'litro', gradi: 'grado', dollari: 'dollaro',
    settimane: 'settimana', mesi: 'mese', anni: 'anno', millisecondi: 'millisecondo', millilitri: 'millilitro' };
  const CONTABILI = new Set([...Object.values(SINGOLARI), ...('euro giga mega tera watt volt chilowatt chilowattora milione miliardo persona '
    + 'volta notifica cosa partita domanda chiamata foto canzone pagina riga parola lista email mail idea fetta tazza messaggio promemoria '
    + 'impegno appuntamento evento file video gol punto posto passo esempio compito libro film episodio capitolo cucchiaio cucchiaino '
    + 'bicchiere pezzo modello problema errore tentativo quarto terzo turno round articolo pacchetto ordine biglietto tavolo caffè '
    + 'aggiornamento programma documento amico amica').split(' ')]);
  const FEMMINILI = new Set(('ora settimana persona volta notifica cosa partita domanda chiamata foto canzone pagina riga parola lista '
    + 'email mail idea fetta tazza amica').split(' '));
  const ORDINALI = ['', ...('primo secondo terzo quarto quinto sesto settimo ottavo nono decimo undicesimo dodicesimo tredicesimo quattordicesimo '
    + 'quindicesimo sedicesimo diciassettesimo diciottesimo diciannovesimo ventesimo ventunesimo ventiduesimo ventitreesimo').split(' ')];
  const femminile = (n) => `${ORDINALI[n].slice(0, -1)}a`;
  const ORDINATI = '(?:posto|giorno|piano|tempo|turno|set|anno|mese|capitolo|livello|classificato|round|gol|articolo|secolo|premio|tentativo|incontro|episodio|passo|punto)';
  const RE_NOMI = '(?:Enrico|Luigi|Carlo|Francesco|Giovanni|Paolo|Pio|Benedetto|Leone|Elisabetta|Emanuele|Umberto|Federico|Filippo|Ferdinando|Guglielmo|Giorgio|Riccardo|Edoardo|Gregorio|Innocenzo|Clemente|Sisto|Alessandro|Napoleone|Caterina|Giacomo|Nicola|Pietro|Cosimo|Amedeo|Alfonso|Ludovico|Martino|Urbano|Giulio|Bonifacio)';
  const VERSIONI = S`(?:versione|versioni|version|release|aggiornamento|APK|app|Python|iOS|Android|Windows|Gemini|GPT|Bluetooth|USB|DirectX|HDMI|driver|patch|v\.?)`;
  const GARA = X(S`\b(partit|gol|vint|vinc|pers[oi]\b|pareggi|batt|sconfi|risultat|set\b|finit|vittori|punteggio|campionat|serie a|girone|rigori|derby|squadr|segnat)`, 'i');
  const CONTATI = X(S`^(?:minut|second|ore\b|ora\b|giorn|settiman|mes[ei]|ann[io]|volt[ae]|person|eur|metr|chil|gramm|litr|gigab|giga|mega|punt|pezz|cucchia|bicchier|fett|tazz|fotogramm|per cento|centimetr|millimetr|km|kg|cm|mm|%|€|min|h\b|pagin|rig|parol|fras|episod|paragraf|ripetizion|seri[ei] da)`, 'i');

  const ora = (h, m) => (m === 0 ? `${h}` : m === 30 ? `${h} e mezza` : m === 15 ? `${h} e un quarto` : `${h} e ${m}`);
  function romano(t) {
    if (!/^X{0,3}(?:IX|IV|V?I{0,3})$/.test(t)) return 0;
    const v = { I: 1, V: 5, X: 10 };
    return [...t].reduce((n, c, i) => n + ((v[t[i + 1]] || 0) > v[c] ? -v[c] : v[c]), 0);
  }
  function euro(intero, dec) {
    intero = intero.replace(/[.\s]/g, '');
    const nome = intero === '1' ? 'un euro' : `${intero} euro`;
    if (!dec || !+dec) return nome;
    const cent = +dec.padEnd(2, '0').slice(0, 2);
    return intero === '0' ? `${cent} centesimi` : `${nome} e ${cent}`;
  }
  function corto(m, intero, dec) {
    if (dec.length <= 2) return `${intero},${dec}`;
    const zeri = dec.length - dec.replace(/^0+/, '').length, tieni = intero === '0' ? Math.max(2, zeri + 2) : 2;
    return (+`${intero}.${dec}`).toFixed(tieni).replace(/0+$/, '').replace(/\.$/, '').replace('.', ',');
  }
  // le regole, già pronte: [cosa cercare, con che cosa cambiarlo]
  const UNA = S`(?=\s+e\s+(?:\d|mezz|un\s)|\s*[.,;:!?)]?(?:\s|$))(?![.,:]?\d)(?!\s+\d)`, SEGUE = S`(?=\s+e\s+(?:\d|mezz|un\s))`;
  const mese = (m) => (m >= 1 && m <= 12 ? MESI[m - 1] : '');
  const PRIMA = [
    [/[‐‑−]/g, '-'], [/[\u00a0\u2009\u202f\u2007]/g, ' '],
    [X(S`(?<![\d.,/-])\b([0-3]\d) (0[1-9]|1[0-2]) ((?:19|20)\d\d)\b`), '$1/$2/$3'],
    [X(S`\b(il|dal|al|del|entro|scade|scadono|giorno)\s([0-3]?\d)[ -](0[1-9])\b(?![\d/:-]|\.\d)`, 'gi'), '$1 $2/$3'],
    [X(S`\b((?:19|20)\d\d)-([01]\d)-([0-3]\d)\b`), (t, a, m, g) => (mese(+m) ? `${+g} ${mese(+m)} ${a}` : t)],
    [X(S`\b([0-3]?\d)([/-])([01]?\d)\2((?:19|20)\d\d)\b`), (t, g, _, m, a) => (mese(+m) ? `${+g} ${mese(+m)} ${a}` : t)],
    [X(S`\b(il|dal|al|del|entro il|entro|scade|scadono|fino al|giorno|luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica)\s+([0-3]?\d)/([01]?\d)\b(?!/)`, 'gi'),
      (t, p, g, m) => (mese(+m) && +g >= 1 && +g <= 31 ? `${p} ${+g} ${mese(+m)}` : t)],
    [X(S`\b(dall|all|dell|nell|sull|l)['’]\s?1\s?[°º]?\s+(?=` + MESE + S`\b)`, 'gi'), (t, a) => `${{ l: 'il', dall: 'dal', all: 'al', dell: 'del', nell: 'nel', sull: 'sul' }[a.toLowerCase()]} primo `],
    [X(S`(?<![\d/.,:])\b1\s?[°º]?\s+(?=` + MESE + S`\b)`, 'gi'), 'primo '],
    [X(S`\b(il|dal|al|del)\s+(8|11)\s+(?=` + MESE + S`\b)`, 'gi'), (t, a, g) => `${{ il: "l'", dal: "dall'", al: "all'", del: "dell'" }[a.toLowerCase()]}${g} `],
    [X(S`(\bdalle\s+|\bore\s+)?\b([01]?\d|2[0-3]):([0-5]\d)\s?[-–—]\s?([01]?\d|2[0-3]):([0-5]\d)\b`, 'gi'), 'dalle $2:$3 alle $4:$5'],
    [X(S`\b([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?\b`), (t, h, m) => ora(+h, +m)],
    [X(S`\b(alle|ore|dalle|fino alle|verso le|entro le)\s+([01]?\d|2[0-3])\.([0-5]\d)\b(?![.,]?\d)`, 'gi'), (t, p, h, m) => `${p} ${ora(+h, +m)}`],
    ...[['1', "l'una", "ll'una"], ['0?0', 'mezzanotte', ' mezzanotte']].flatMap(([n, nome, art]) => [
      [X(S`\b(S|s)ono\s+le\s+` + n + S`\b` + UNA), (t, s) => (s === 'S' ? 'È ' : 'è ') + nome],
      [X(S`\b(a|da|de|A|Da|De)lle\s+` + n + S`\b` + UNA), (t, p) => (art[0] === ' ' ? p.replace(/^de$/, 'di').replace(/^De$/, 'Di') : p) + art],
      [X(S`\b(verso|entro|per|fino|prima|dopo|circa|quasi|tra|fra)\s+le\s+` + n + S`\b` + UNA, 'gi'), (t, p) => `${p} ${nome}`],
      [X(S`\ble\s+` + n + S`\b` + SEGUE), nome], [X(S`\bLe\s+` + n + S`\b` + SEGUE), nome[0].toUpperCase() + nome.slice(1)]]),
    [X(S`\b(\d{1,2})\s?h\s?(\d{1,2})\s?(?:m|min)?\b`), (t, h, m) => `${+h} ore e ${+m} minuti`],
    [X(S`\b([1-9]|1\d|2[0-3])\s?ª`), (t, n) => femminile(+n)],
    [X(S`\b([1-9]|1\d|2[0-3])\s?(?:º|°(?=\s+` + ORDINATI + S`\b))(?!\s?C\b)`), (t, n) => ORDINALI[+n]],
    [X(S`\b([XVI]{1,5})\s+(secolo|sec\.)`), (t, r) => (ORDINALI[romano(r)] ? `${ORDINALI[romano(r)]} secolo` : t)],
    [X(S`\b(` + RE_NOMI + S`|[Ss]ecolo|[Cc]apitolo|[Aa]tto|[Pp]apa)\s+([XVI]{1,5})(?![\w'’])`), (t, chi, r) => (ORDINALI[romano(r)]
      ? `${chi} ${/^(Elisabetta|Caterina)$/.test(chi) ? femminile(romano(r)) : ORDINALI[romano(r)]}` : t)],
    [X(S`\b(I{1,3}|IV)\s+(?=([Gg]uerr|[Rr]epubblic|[Pp]arte\b|[Ee]dizione|[Cc]lasse\b|[Ff]ase\b))`), (t, r) => `${femminile(romano(r))} `],
    [X(S`\b(?:II|III|IV|VII|VIII|IX|XI|XII|XIII|XIV|XV|XVI|XVII|XVIII|XIX|XX|XXI)\b(?!['’])`), (t) => `${romano(t)}`],
    [X(S`\b(tra\s+|fra\s+|dai?\s+)?(?<![\w.,/-])(-?\d+)\s?°?\s?[/–-]\s?(-?\d+)\s?°\s?(?:C(?!\w))?`, 'gi'),
      (t, p, a, b) => (/^[tf]ra/i.test(p || '') ? `${p}${a} e ${b} gradi` : `${p || 'da '}${a} a ${b} gradi`).replaceAll(' -', ' meno ')],
    [X(S`(?<![\w.])-\s?(\d+(?:[.,]\d+)?)\s?°\s?(?:C(?!\w))?`), 'meno $1 gradi'],
    [X(S`(\d+(?:[.,]\d+)?)\s?°\s?C\b`), '$1 gradi'], [X(S`(\d+(?:[.,]\d+)?)\s?°\s?F\b`), '$1 gradi Fahrenheit'], [X(S`(\d+(?:[.,]\d+)?)\s?°`), '$1 gradi'],
  ];
  const INTERVALLO = X(S`(\b(?:da|tra|fra)\s+)?(?<![\w.,/:+-])(0|[1-9]\d{0,3})\s?[-–]\s?(0|[1-9]\d{0,3})(?![\w/]|[.,:-]\d|-)`, 'gi');
  function intervallo(gara) {
    return (m, p, a, b, dove, tutto) => {
      p = p || '';
      const dopo = tutto.slice(dove + m.length, dove + m.length + 24).trimStart(), x = +a, y = +b, da = /^da /i.test(p), tra = /^[tf]ra /i.test(p);
      if (CONTATI.test(dopo) && y > x) return `${p}${a} ${da ? 'a' : tra ? 'e' : 'o'} ${b}`;
      if (a.length === 4 && x >= 1000 && x <= 2100 && (b.length === 2 || b.length === 4)) return `${p}${a} ${b}`;
      if (da) return `${p}${a} a ${b}`;
      if (tra) return `${p}${a} e ${b}`;
      return y <= x || gara ? `${p}${a} a ${b}` : `${p}da ${a} a ${b}`;
    };
  }
  const AL = { mese: 'al mese', anno: "all'anno", giorno: 'al giorno', ora: "all'ora", kWh: 'al chilowattora', kg: 'al chilo', litro: 'al litro' };
  const FRAZIONI = { '1/2': 'mezzo', '1/3': 'un terzo', '2/3': 'due terzi', '1/4': 'un quarto', '3/4': 'tre quarti' };
  const DOPO = [
    [/€\s?\/\s?/g, '€ '],
    [X(S`€\s?(\d{1,3}(?:[.\s]\d{3})+|\d+)(?:,(\d{1,2}))?(?!\d)`), (t, a, b) => euro(a, b)],
    [X(S`(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?\s?€`), (t, a, b) => euro(a, b)],
    [X(S`\b(milion[ei]|miliard[oi])\s?€`), '$1 di euro'], [/€/g, ' euro'],
    [X(S`\b(euro(?: e \d+)?|centesimi)\s+(mese|anno|giorno|ora|kWh|kg|litro)\b(?=\s*(?:[.,;:!?)]|$))`), (t, a, b) => `${a} ${AL[b]}`],
    [X(S`\$\s?(\d(?:[\d.,]*\d)?)`), '$1 dollari'], [X(S`(\d(?:[\d.,]*\d)?)\s?\$`), '$1 dollari'],
    [X(S`\b(` + VERSIONI + S`)\s?(\d+)\.(\d+)(?:\.(\d+))?\b(?!\.\d)`, 'gi'), (t, v, a, b, c) => `${/^v\.?$/i.test(v) ? 'versione' : v} ${[a, b, c].filter(Boolean).join(' punto ')}`],
    [X(S`(?<![\d.,])(\d+),(\d+)(?![.,]?\d)`), corto],
    [X(S`(?<![\w.,-])(0|\d+)\.(\d{1,2}|\d{4,}|(?<=\b0\.)\d{3})(?![.,]?\d|\w)`), corto],
    [X(S`(?<![\w.,-])-\s?(\d+(?:,\d+)?)\s?(?=%)`), 'meno $1'],
    [X(S`(?<![\w.,])\+\s?(?=\d+(?:,\d+)?(?!\d))(?!\d{2}\s?\d{6})`), 'più '],
    [X(S`(\d+(?:[.,]\d+)?)\s?%`), '$1 per cento'], [X(S`(\d+)\s?[x×]\s?(\d+)`), '$1 per $2'],
    ...UNITA, ...ABBREVIAZIONI,
    [X(S`(?<![\w/.,])24/7(?![\w/])`), '24 ore su 24'],
    [X(S`(?<![\w/.,])(1/2|1/3|2/3|1/4|3/4)(?![\w/]|[.,]\d)`), (t) => FRAZIONI[t]],
    [X(S`(?<![\w/.,])(\d{1,4})/(\d{1,4})(?![\w/]|[.,]\d)`), '$1 su $2'],
    [X(S`(?<![\d.,:/+-])\b1 ([a-zè]+)(?!\w)(?!\s\d)`), (t, n) => {
      n = SINGOLARI[n] || n;
      if (!CONTABILI.has(n)) return t;
      return !FEMMINILI.has(n) ? `un ${n}` : /^[aeiou]/.test(n) ? `un'${n}` : `una ${n}`;
    }],
    [/\s&\s/g, ' e '], [X(S`\be/o\b`), 'o'], [X(S`\b([a-zà-ù]{3,})/([a-zà-ù]{3,})\b(?!/)`), '$1 o $2'], [/[~≈]\s?(?=\d)/g, 'circa '],
    [/(?<=\d)\s\+\s(?=\d)/g, ' più '], [X(S`(?<=\w)\s=\s(?=\w)`), ' uguale '], [/\s?(→|->|=>)\s?/g, ': '], [/(^|\n)\s*[-•·]\s+/g, '$1'],
  ];
  const FINE = [
    [/([^\n]*[^\s.!?:;,…])[ \t]*\n+(?=\s*\S)/g, (t, r) => r + (r.length < 45 ? ', ' : '. ')],
    [/\s[-–—]\s/g, ', '], [/\s?\(\s*\)/g, ''], [/\s?\(([^()]{1,120})\)/g, ', $1,'], [/\[[^\]]{0,40}\]/g, ''], [/([!?])[!?]+/g, '$1'],
    [/,\s*([.,;:!?])/g, '$1'], [/\s+([,.;:!?])/g, '$1'], [/[ \t]+/g, ' '],
  ];
  const applica = (t, regole) => regole.reduce((s, [cosa, come]) => s.replace(cosa, come), t);
  function aVoce(testo) {
    let t = applica(testo || '', PRIMA);
    t = applica(t.replace(INTERVALLO, intervallo(GARA.test(t))), DOPO);
    if ((t.match(/(?:^|\n)\s*\d{1,2}[.)]\s+\S/g) || []).length > 1) {
      t = t.replace(/(^|\n)\s*(\d{1,2})[.)]\s+([^\n]*)/g, (_, a, n, r) => {
        const o = ORDINALI[+n];
        return `${a}${o ? o[0].toUpperCase() + o.slice(1) : n}: ${r}${/[.!?:;,…]\s*$/.test(r) ? '' : '.'}`;
      });
    }
    return applica(t, FINE).trim();
  }

  // ------------------------------------------------------- numeri in parole, sigle, telefoni, indirizzi
  const CIFRE = 'zero uno due tre quattro cinque sei sette otto nove dieci undici dodici tredici quattordici quindici sedici diciassette diciotto diciannove'.split(' ');
  const DECINE = ['', '', 'venti', 'trenta', 'quaranta', 'cinquanta', 'sessanta', 'settanta', 'ottanta', 'novanta'];
  function sottoMille(n) {
    if (n < 20) return n ? CIFRE[n] : '';
    if (n < 100) { const d = DECINE[Math.floor(n / 10)], u = n % 10; return (u === 1 || u === 8 ? d.slice(0, -1) : d) + (u ? CIFRE[u] : ''); }
    const c = n < 200 ? 'cento' : `${CIFRE[Math.floor(n / 100)]}cento`, resto = sottoMille(n % 100);
    return (resto.startsWith('ott') ? c.slice(0, -1) : c) + resto;
  }
  function inParole(n) {
    if (n === 0) return 'zero';
    if (n >= 1e12) return [...String(n)].map((c) => CIFRE[+c]).join(' ');
    const pezzi = [];
    for (const [grande, uno, molti] of [[1e9, 'un miliardo', 'miliardi'], [1e6, 'un milione', 'milioni']]) {
      if (n >= grande) { const k = Math.floor(n / grande); pezzi.push(k === 1 ? uno : `${sottoMille(k)} ${molti}`); n %= grande; }
    }
    if (n) {
      const m = Math.floor(n / 1000);
      let coda = (!m ? '' : m === 1 ? 'mille' : `${sottoMille(m)}mila`) + sottoMille(n % 1000);
      if (n > 20 && coda.endsWith('tre')) coda = `${coda.slice(0, -1)}é`;
      pezzi.push(coda);
    }
    return pezzi.join(' ');
  }
  const LETTERE = { A: 'a', B: 'bi', C: 'ci', D: 'di', E: 'e', F: 'effe', G: 'gi', H: 'acca', I: 'i', J: 'gei', K: 'cappa', L: 'elle', M: 'emme', N: 'enne',
    O: 'o', P: 'pi', Q: 'cu', R: 'erre', S: 'esse', T: 'ti', U: 'u', V: 'vu', W: 'vu doppia', X: 'ics', Y: 'ipsilon', Z: 'zeta' };
  const DETTE = { AI: 'intelligenza artificiale', IA: 'intelligenza artificiale', TV: 'tivù', OK: 'okay', USA: 'Stati Uniti', UE: 'Unione Europea',
    DJ: 'digèi', ID: 'ai di', IP: 'ai pi', IT: 'ai ti', UK: 'iu chei', VS: 'contro', BMW: 'bi emme vu', WC: 'vu ci', WWW: 'vu vu vu', FAQ: 'fàc',
    JSON: 'gèison', JPEG: 'gèi peg', JPG: 'gèi peg', PNG: 'pi enne gi', README: 'rìd mi', HUD: 'ad', CEO: 'si i o', LOL: 'lol', SPA: 'esse pi a',
    WIFI: 'uaifai', KO: 'cappa o', OLED: 'oled', GIF: 'gif' };
  const PAROLE = new Set(('ISTAT INPS INAIL COVID CISL CONI ANSA ENEL ISEE SPID UNESCO UNICEF INTERPOL NASDAQ LINUX NO SI SÌ VI DI DA IL LA LE LO IN SU IO TU '
    + 'UN MA SE CI NE AL TI MI E O A È NON PER CON CHE UNA GLI DEL PIÙ ORA OGGI MAI POI QUI THE AND OF MY FOR YOU NEW BIG ALL RED OLD ONE ON UP PRO MAX '
    + 'PLUS MINI ULTRA').split(' '));
  const V = 'AEIOUÀÈÉÌÒÙ', M = '[A-ZÀÈÉÌÒÙ]', PARLABILE = new RegExp(`^(?:[^${V}]?[${V}])+[^${V}]?$`), VOCALE = new RegExp(`[${V}]`);
  const lettere = (s) => [...s].map((c) => LETTERE[c] || c).join(' ');
  const PLURALE = X(S`\b(le|delle|alle|dalle|nelle|sulle|altre|molte|tante|queste|varie|più)\s+$`, 'i');
  function sigla(s, prima = '', gridato = false) {
    if ((s === 'AI' || s === 'IA') && PLURALE.test(prima)) return 'intelligenze artificiali';
    if (DETTE[s] && !(gridato && ['IT', 'ID', 'SPA'].includes(s))) return DETTE[s];
    if (/\d/.test(s)) return s.match(/\d+|[^\W\d_]+|[À-Ù]+/g).map((p) => (/\d/.test(p) ? p : p.length > 1 ? sigla(p) : lettere(p))).join(' ');
    if (PAROLE.has(s)) return s.toLowerCase();
    if (s.length === 2 || !VOCALE.test(s)) return lettere(s);
    if (s.length >= 5) return s[0] + s.slice(1).toLowerCase();
    return PARLABILE.test(s) ? s.toLowerCase() : lettere(s);
  }
  const GRIDATO = X(S`\b` + `${M}{5,}` + S`\s+` + `${M}{2,}|` + S`\b` + `${M}{2,}` + S`\s+` + `${M}{5,}`, '');
  const PUNTATE = X(S`\b((?:[A-Z]\.){2,})(?!\w)`), WIFI = X(S`\bWi-?Fi\b`), USBC = X(S`\bUSB-C\b`);
  const SIGLA = X(S`(?<!\w)(?:` + `${M}{2,}` + S`\d*|` + `${M}{1,4}` + S`-?\d{1,4}` + `${M}{0,2}|` + S`\d{1,4}` + `${M}{1,3}` + S`)(?!\w)`);
  const cifre = (t) => [...t].filter((c) => /\d/.test(c)).map((c) => CIFRE[+c]).join(' ');
  function telefono(m, prefisso, primo, altro) {
    const resto = altro.replace(/\D/g, '');
    if (!prefisso && primo[0] !== '0' && resto.length !== 6 && resto.length !== 7) return m;
    const gruppi = [primo];
    for (let i = 0; i < resto.length;) {
      const manca = resto.length - i, passo = manca === 4 ? 4 : manca === 2 ? 2 : 3;
      gruppi.push(resto.slice(i, i + passo)); i += passo;
    }
    return (prefisso ? 'più trentanove, ' : '') + gruppi.map(cifre).join(', ');
  }
  function numero(m, dove, tutto) {
    let s = m;
    if (/^\d{1,3}(?:\.\d{3})+(?:,\d+)?$/.test(s)) s = s.replaceAll('.', '');
    const [intero, dec] = s.split(','), n = +intero;
    if (!dec) {
      if (intero.length > 1 && intero[0] === '0') return cifre(intero);
      const dopo = tutto.slice(dove + m.length, dove + m.length + 14);
      return inParole(n) + (n >= 1e6 && n % 1e6 === 0 && /^\s+(?!(?:di|e|o)(?![a-zà-ù]))[a-zà-ù]/.test(dopo) ? ' di' : '');
    }
    const zeri = dec.length - dec.replace(/^0+/, '').length;
    return `${inParole(n)} virgola ${[...Array(zeri).fill('zero'), ...(+dec ? [inParole(+dec)] : [])].join(' ')}`;
  }
  const FINALI = { eu: 'e u', io: 'ai o', tv: 'ti vu' };
  function indirizzo(m) {
    const s = m.replace('www.', ''), i = s.lastIndexOf('.'), coda = s.slice(i + 1);
    const corpo = s.slice(0, i).replaceAll('@', ' chiocciola ').replaceAll('.', ' punto ').replaceAll('_', ' trattino basso ').replaceAll('-', ' trattino ');
    return `${corpo} punto ${FINALI[coda.toLowerCase()] || coda}`;
  }
  const SITO = X(S`\b(?:[\w.-]+@)?(?:[\w-]+\.)+(?:it|com|org|net|eu|io|tv)\b(?!\.\w)`, 'gi');
  const FILE = X(S`\b([\w-]{2,})\.(stl|pdf|jpe?g|png|mp3|mp4|zip|docx?|xlsx?|txt|html?|exe|apk|json|gif)\b`);
  const TELEFONO = X(S`(?<![\w.,])(\+39[\s.]?|0039[\s.]?)?(3\d\d|0\d{1,3})[\s./-]?(\d{3}[\s.-]?\d{2}[\s.-]?\d{1,3}|\d{5,8})(?![\w]|[.,]\d)`);
  const RETE = X(S`\b(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})\b(?!\.\d)`), MENO = X(S`(?<![\w.,])-(?=\d)`);
  const DI_BASE = { medico: 'mèdico', medici: 'mèdici', tailscale: 'tèilschèil' };
  const nudo = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\s+/g, ' ').trim();
  let lessico = { di: '', voci: {}, regola: null };
  function insegnate(t, voci) {
    const tutte = { ...DI_BASE, ...voci }, di = JSON.stringify(tutte);
    if (lessico.di !== di) {
      const chiavi = Object.keys(tutte).sort((a, b) => b.length - a.length).map((k) => k.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/ /g, '\\s+'));
      lessico = { di, voci: tutte, regola: X(S`(?<!\w)(` + chiavi.join('|') + S`)(?!\w)`, 'gi') };
    }
    return t.replace(lessico.regola, (m) => lessico.voci[nudo(m)] || m);
  }
  function pronuncia(testo, voci) {
    let t = insegnate(testo, voci).replace(SITO, indirizzo).replace(FILE, (_, a, b) => `${a} punto ${sigla(b.toUpperCase())}`).replace(TELEFONO, telefono);
    t = t.replace(RETE, (m, a, b, c, d) => ([b, c, d].every((x) => x.length === 3) && !['192', '172', '127', '255'].includes(a) ? m : [a, b, c, d].join(' punto ')));
    const gridato = GRIDATO.test(t);
    t = t.replace(PUNTATE, (m) => lettere(m.replaceAll('.', ''))).replace(WIFI, 'uaifai').replace(USBC, 'u esse bi ci');
    t = t.replace(SIGLA, (m, dove, tutto) => sigla(m.replaceAll('-', ''), tutto.slice(0, dove), gridato));
    t = t.replace(MENO, 'meno ').replace(/\d{1,3}(?:\.\d{3})+(?:,\d+)?(?![.,]?\d)|\d+(?:,\d+)?/g, numero);
    return t.replace(/\s+([,.;:!?])/g, '$1').replace(/[ \t]+/g, ' ');
  }
  window.comeSiDice = (testo, voci = {}) => {
    try { return pronuncia(aVoce(String(testo ?? '')), voci || {}); } catch (e) { console.warn('pronuncia', e); return testo; }
  };
  window.comeSiDice.leggibile = aVoce;
})();

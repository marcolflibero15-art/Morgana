# Morgana

Morgana è un'assistente personale per Windows e Android, in italiano. Parla e ascolta, ha un volto olografico e
una sola memoria condivisa tra computer e telefono.

## Cosa sa fare

- **Sul PC**: apre e chiude app, sistema le finestre (anche con i gesti delle mani davanti alla webcam), mette la
  musica con qualsiasi app, legge documenti e schermate, cerca sul web le informazioni aggiornate.
- **Agenda**: promemoria, impegni, liste, spese, scadenze, diario, avvisi all'ora giusta. Le cose urgenti arrivano come
  una chiamata, il resto scritto.
- **Posta**: divide le email importanti, private, di lavoro, da pagare e inutili, e avvisa se una sembra una truffa.
- **Funzioni su misura**: qui c'è la Morgana di base, più il motore con cui impara. Dalle esigenze di chi la usa (un
  architetto, un programmatore, un chimico…) scrive le funzioni che servono, le prova e tiene solo quelle che
  funzionano. Restano sul PC di chi le usa: ogni Morgana diventa diversa.
- **Poche funzioni per volta**: all'inizio ci sono solo quelle di tutti i giorni. Le altre riposano e si svegliano
  quando servono; quello che non si usa più torna a riposo o nel cassetto dei ricordi, e se lo si richiede ricompare
  subito. Non si cancella niente.
- **Fa delle cose da sola**: nota cosa si ripete e si offre di farlo, lavora a un'ora o quando arriva un file o
  un'email, impara un lavoro guardando come lo fa chi la usa e lo rifà con il suo sì. Le password non le legge.
- **Primo incontro e regali**: a chi la installa fa quattro domande e sveglia solo quello che serve; una funzione
  imparata si può regalare a un amico con un file, senza i dati di chi l'ha creata.
- **Si adatta al computer**: guarda i componenti e i programmi che ci sono e fa ogni cosa al meglio per quelli, da un
  portatile vecchio a un computer potente. Racconta ogni novità, e resta dentro la legge.
- **Telefono**: un'app Android che continua la stessa conversazione, con chiamate e avvisi di Morgana; senza PC
  acceso funziona anche da sola. Si aggiorna con un tasto, e Morgana ci aggiunge i pulsanti e le piccole funzioni
  utili a chi la usa.
- **Casa intelligente**: luci, tapparelle, clima, porte e sensori nella rete di casa (Shelly, Tasmota, WLED, Yeelight,
  Philips Hue, e le altre marche con Home Assistant), scene e automazioni dette a voce. C'è anche una casa di prova.
- **Ologramma e 3D**: il volto olografico, modelli 3D da smontare passo passo, con la scheda di ogni componente
  (a cosa serve, materiale, peso, come si toglie), e argilla da modellare. Davanti alla webcam non ci sono gesti da
  imparare: si muovono le mani come con una cosa vera e intanto si parla («giralo», «togli il coperchio», «cos'è
  questo?»). Immagini disegnate sulla scheda video.
- **Sicurezza**: chiede conferma prima delle azioni delicate, anche sul telefono con i pulsanti Sì e No, riconosce la
  voce del proprietario e non manda niente a nessuno senza il suo sì.

La guida completa, con tutte le frasi da dire, è in [GUIDA.html](GUIDA.html).

## Cosa serve

- Windows 10 o 11 e Python 3.11 (se manca, `installa.bat` lo installa).
- Una chiave gratuita di **Groq** (il cervello). Facoltative: **Google Gemini** (la vista), **OpenRouter**
  (cervelli di riserva), **ElevenLabs** (la voce più naturale). Nessuna chiede la carta di credito.
- Facoltativi: una webcam per i gesti, una scheda video NVIDIA per la voce e le immagini sul PC.

## Installazione

1. Scarica il progetto (**Code → Download ZIP**) ed estrailo.
2. Doppio clic su `installa.bat`.
3. Avvia Morgana con l'icona sul Desktop o con `avvia_morgana.bat`. Al primo avvio si apre la schermata delle
   chiavi: sotto ogni servizio c'è il link per farne una gratis.

L'app per Android si crea con `app_telefono/crea_app.ps1` (servono Java 17 e gli strumenti Android).

## I tuoi dati

Chiavi, impostazioni, memoria e conversazioni restano sul tuo PC, in `%LOCALAPPDATA%\Morgana`: in questo progetto
non c'è niente di personale.

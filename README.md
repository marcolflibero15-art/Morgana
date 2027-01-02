# Morgana

Morgana è un'assistente personale per Windows e Android, in italiano. Parla e ascolta, ha un volto olografico e
una sola memoria condivisa tra computer e telefono.

## Cosa sa fare

- **Sul PC**: apre e chiude app, sistema le finestre, mette la musica con qualsiasi app, legge documenti e schermate, cerca
  sul web le informazioni aggiornate.
- **Agenda**: promemoria, impegni, liste, scadenze, avvisi all'ora giusta. Le cose urgenti arrivano come una chiamata, il
  resto scritto.
- **Posta**: divide le email importanti, private, di lavoro, da pagare e inutili, e avvisa se una sembra una truffa.
- **Immagini, documenti e programmi**: disegni e illustrazioni fatti sulla scheda video, con i ritocchi a parole («falla
  verde», «togli il lampione»); Word, Excel, PDF, locandine e curriculum impaginati; app, giochi e siti provati prima di darli.
- **Funzioni su misura**: qui c'è la Morgana di base, più il motore con cui impara. Dalle esigenze di chi la usa (un
  architetto, un programmatore, un chimico…) scrive le funzioni che servono, le prova e tiene solo quelle che
  funzionano. Restano sul PC di chi le usa: ogni Morgana diventa diversa.
- **Poche funzioni, e le altre quando servono**: qui c'è solo quello che serve a tutti. Il resto sta in un magazzino a parte
  (l'elenco è qui sotto): basta chiedere («come va il trading?», «accendi le luci») e Morgana si offre di aggiungere la
  funzione, mette il suo tasto nella finestra e fa subito quello che era stato chiesto. Quello che non si usa più torna a
  riposo, e se lo si richiede ricompare: non si cancella niente.
- **Fa delle cose da sola**: nota cosa si ripete e si offre di farlo, lavora a un'ora o quando arriva un file o
  un'email, impara un lavoro guardando come lo fa chi la usa e lo rifà con il suo sì. Le password non le legge.
- **Primo incontro e regali**: a chi la installa fa quattro domande e sveglia solo quello che serve; una funzione
  imparata si può regalare a un amico con un file, senza i dati di chi l'ha creata.
- **Impara anche dalle pagine pubbliche**: una funzione imparata può leggere una pagina di internet, ripetersi da sola
  e avvisare solo quando qualcosa cambia.
- **Si adatta al computer**: guarda i componenti e i programmi che ci sono e fa ogni cosa al meglio per quelli, da un
  portatile vecchio a un computer potente. Racconta ogni novità, e resta dentro la legge.
- **Si aggiorna da sola**: quando qui esce una versione nuova ogni Morgana la trova, controlla che sia firmata da chi la fa e la
  installa mentre il PC non si usa. La prima volta chiede se va bene; chiavi, ricordi e funzioni aggiunte restano.
- **Telefono**: un'app Android che continua la stessa conversazione, con chiamate e avvisi di Morgana; senza PC
  acceso funziona anche da sola. Si aggiorna con un tasto, e Morgana ci aggiunge i pulsanti e le piccole funzioni
  utili a chi la usa.
- **Sicurezza**: chiede conferma prima delle azioni delicate, anche sul telefono con i pulsanti Sì e No, riconosce la
  voce del proprietario e non manda niente a nessuno senza il suo sì.

## Cosa si può aggiungere

Non è nel programma: si chiede a Morgana, che lo scarica dal ramo `funzioni` di questo progetto (pochi secondi) dopo aver
controllato che sia proprio quello giusto. Si può anche premere «Aggiungi» in 🧩 Migliorie → «Le mie funzioni».

- **Casa intelligente**: luci, tapparelle, clima, porte e sensori nella rete di casa (Shelly, Tasmota, WLED, Yeelight,
  Philips Hue, e le altre marche con Home Assistant), scene e automazioni dette a voce. C'è anche una casa di prova.
- **Ologramma e 3D**: modelli 3D e ologrammi da smontare passo passo, con la scheda di ogni componente
  (a cosa serve, materiale, peso, come si toglie), e argilla da modellare. Davanti alla webcam non ci sono gesti da
  imparare: si muovono le mani come con una cosa vera e intanto si parla («giralo», «togli il coperchio», «cos'è
  questo?»). «Fallo funzionare» mette in moto i pezzi come nell'oggetto vero, e un giro si può filmare.
- **Video**: brevi video da una descrizione o da un'immagine, orizzontali o verticali, con i suoni del posto; e la sala di
  montaggio, dove si taglia un video togliendo le parole dal suo testo.
- **Giochi gratis, sconti e social**: guarda i negozi e avvisa quando regalano un gioco che merita o quando uno dei
  giochi che si vogliono è in forte sconto; prepara i post, li ricorda all'ora scelta e raccoglie le novità. Non chiede
  password: «Ottieni» e «Pubblica» li preme sempre la persona.
- **I social di lato**: una barra di icone sul bordo della finestra apre ogni social in un riquadro accanto, con
  l'accesso fatto dalla persona; sul telefono una linguetta apre le app. Gli avvisi sui giochi seguono i generi e i
  negozi scelti, e la lista dei desideri di Steam o di Epic si legge dalla sua pagina quando si preme il tasto.
- **Giochi**: l'allenatore, la libreria con le copertine, l'aiuto sopra il gioco con Alt+M.
- **Mappe e mondo dal vivo**: il globo con il giorno e la notte veri, le telecamere pubbliche, la scrivania sospesa.
- **Case ed edifici**: planimetrie, plastici da stampare, il prospetto quotato di una facciata dalla sua foto.
- **Spese e conti del mese**, **Studio** (concentrazione e interrogazioni), **Cucina** passo per passo, **Diario** della sera,
  **Tengo d'occhio** (prezzi, siti, meteo), **Riassunti dei video**, **Trading simulato** (soldi finti, prezzi veri).

La guida completa, con tutte le frasi da dire, è in [GUIDA.html](GUIDA.html).

## Cosa serve

- Windows 10 o 11 e Python 3.11 (se manca, `installa.bat` lo installa).
- Una chiave gratuita di **Groq** (il cervello). Facoltative: **Google Gemini** (la vista), **OpenRouter**
  (cervelli di riserva), **ElevenLabs** (la voce più naturale). Nessuna chiede la carta di credito.
- Facoltativi: una webcam per comandare gli ologrammi con le mani, una scheda video NVIDIA per la voce e le immagini sul PC.

## Installazione

1. Scarica il progetto (**Code → Download ZIP**) ed estrailo.
2. Doppio clic su `installa.bat`.
3. Avvia Morgana con l'icona sul Desktop o con `avvia_morgana.bat`. Al primo avvio si apre la schermata delle
   chiavi: sotto ogni servizio c'è il link per farne una gratis.

Non serve tornare qui per le versioni nuove: Morgana le prende da sola (⚙️ Impostazioni → Aggiornamenti). Chi l'ha scaricata prima
della versione 53 la scarica un'ultima volta e la estrae sopra la vecchia: chiavi e ricordi stanno in un'altra cartella e restano.

## Sul telefono (Android)

1. Dal telefono apri **[MorganaAmici.apk](../../releases/latest/download/MorganaAmici.apk)** e scaricalo.
2. Aprilo: se Android lo chiede, permetti al browser di installare app, poi **Installa**. L'app non viene dal Play Store, per questo
   può comparire un avviso: **Altri dettagli** → **Installa comunque**.
3. Apri Morgana e segui i passi: funziona da sola, anche senza PC, con una chiave gratuita di Groq.

Anche l'app trova da sola le versioni nuove: la prima volta chiede se installarle senza chiedere. Chi ha la 1.43 o una più vecchia
installa questa una volta a mano: compare accanto alla vecchia, che poi si può togliere (le chiavi e i ricordi salvati nella vecchia
non passano da soli a quella nuova).

Chi vuole crearsela da sé usa `app_telefono/crea_app.ps1` (servono Java 17 e gli strumenti Android).

## I tuoi dati

Chiavi, impostazioni, memoria e conversazioni restano sul tuo PC, in `%LOCALAPPDATA%\Morgana`: in questo progetto
non c'è niente di personale.

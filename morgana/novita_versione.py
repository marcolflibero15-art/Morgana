"""Le novità del programma, una riga ciascuna: alla prima accensione con una versione nuova Morgana dice quelle che l'utente non ha
ancora visto (vedi crescita.novita_versione). Si aggiungono in fondo, con il numero dopo: quelli vecchi non si cambiano."""

NOVITA = (
    (1, "📞", "Ti chiamo per le cose importanti", "le urgenze vere arrivano come una chiamata sul telefono, il resto scritto; scegli tu cosa in Impostazioni, «Quando ti chiamo»"),
    (2, "📬", "Posta divisa per bene", "importanti, private, lavoro, da pagare e inutili, con l'avviso se una email sembra una truffa"),
    (3, "⏳", "Scadenze", "bollette, documenti e rate: dimmele, o le trovo nella posta, e te le ricordo in tempo"),
    (4, "🧬", "Imparo funzioni su misura per te", "dimmi di cosa ti occupi o «impara a…»: le scrivo, le provo e tengo solo quelle che funzionano"),
    (5, "🖥", "Mi adatto a questo computer", "guardo che componenti e programmi hai e faccio ogni funzione al meglio per quelli"),
    (6, "📱", "Le domande arrivano sul telefono", "quando mi serve il tuo sì te lo chiedo anche lì, con i pulsanti Sì e No"),
    (7, "🔔", "Domande e avvisi non si perdono più", "se il telefono dorme o è senza rete, arrivano appena si ricollega"),
    (8, "🔎", "Ricerca sul web più solida", "se un motore non risponde provo gli altri, e uso solo pagine che si aprono davvero"),
    (9, "🔄", "L'app del telefono si aggiorna con un tasto, e si adatta a te", "nel menu ☰, «Aggiorna Morgana»: cerca la versione nuova e ti costruisce tasti e piccole funzioni"),
    (10, "🏠", "Casa intelligente più completa", "luci con colore e luminosità, clima, porte e sensori, molte più marche e automazioni come «al tramonto chiudi le tapparelle»: premi 🏠 Casa, c'è anche una casa di prova"),
    (11, "🖐️", "Modellare con le mani è più facile", "fai come con dell'argilla vera, e con le mani occupate basta dirlo: «più grande», «gonfia», «annulla». Vale anche per l'ologramma"),
    (12, "🙌", "Con le mani niente più comandi da imparare", "muovile come con una cosa vera e intanto parlami: «giralo», «aprilo», «togli il coperchio», «prendi questo»; se capisco male basta «no»"),
    (13, "🧩", "Modelli che si smontano davvero", "passo passo e nell'ordine giusto, con la scheda di ogni componente: a cosa serve, materiale, peso, come si toglie. Un modello tutto d'un pezzo si separa con «🪄 Dividi»"),
    (14, "📲", "L'ologramma nell'app anche a computer spento", "dalla 1.39 mani, pezzi, passo passo e schede funzionano nel telefono da solo; la voce si accende con «🎙️ Accendi» e le frasi le scrive Groq"),
    (15, "⚡", "Ologramma più scattante e modelli fatti meglio", "il modello segue le mani subito, anche con il telefono come fotocamera; gli oggetti nascono dalle foto vere, a colori e già divisi nei loro componenti, e li ricontrollo prima di darteli"),
    (16, "🕹️", "Accanto a te mentre giochi", "premi Alt+M sopra il gioco: guardo quel momento e ti rispondo lì, senza uscire. In 🎮 Giochi c'è la libreria con le copertine e un quaderno per ogni gioco"),
    (17, "🧩", "Scene a blocchi, timer ad anello e il mio carattere", "le scene partono anche da sole quando apri un gioco; in Impostazioni scegli come ti parlo; e dalla barra posso sedermi sulle finestre: «siediti sulla finestra»"),
    (18, "🎨", "Creo meglio immagini, video, modelli 3D e ologrammi", "immagini più grandi e ripassate nei dettagli, video più nitidi e senza scatti, modelli 3D colorati da ogni lato e ologrammi anche a colori veri: dimmi «mettilo a colori»"),
    (19, "👩‍💻", "Programmo davvero, e capisco meglio", "app, giochi e script li scrivo, li provo e li correggo prima di darteli, e poi si cambiano parlando; le richieste doppie le faccio tutte, e quando mi correggi («no, ho detto…», «d'ora in poi…») imparo"),
    (20, "📱", "Capisco meglio anche dal telefono da solo", "dalla 1.40 le richieste doppie, le correzioni («intendevo…»), i tuoi modi di dire e le regole («d'ora in poi…») valgono anche a computer spento, e quello che imparo passa al PC"),
    (21, "📏", "L'ologramma diventa un banco da lavoro", "misuri tra due punti con il dito o le mani («prendi il metro»), i pezzi pesano e cadono («metti la gravità»), i progetti del tuo programma 3D si aggiornano da soli quando li esporti, e c'è il visore"),
    (22, "🎨", "Documenti belli e programmi provati davvero", "Word, PowerPoint, Excel e PDF escono impaginati come da un grafico, faccio anche locandine, inviti e curriculum, e posso cambiarli («mettilo in verde»); app e giochi li uso come farebbe una persona prima di darteli"),
    (23, "🗂", "Tengo sveglie solo le funzioni che usi", "quelle ferme riposano, senza pesare sul computer, e quello che avevo imparato e non serve va nel cassetto: non cancello niente, se me ne chiedi una torna subito. Le vedi in 🧩 Migliorie, «Le mie funzioni»"),
    (24, "⚡", "Adesso faccio delle cose da sola", "noto cosa ripeti e mi offro di farlo io, lavoro a un'ora o quando arriva un file o un'email, imparo un lavoro guardando come lo fai tu («guarda come faccio…») e puoi regalare una mia funzione a un amico. Trovi tutto in 🧩 Migliorie, «Da sola»"),
    (25, "🎁", "Giochi gratis, sconti e social", "guardo io i negozi di giochi: ti scrivo quando regalano un gioco che merita o quando uno di quelli che vuoi è in forte sconto, e ti apro la pagina giusta. Per i social ti scrivo i post, te li ricordo all'ora che vuoi e raccolgo le novità. «Ottieni» e «Pubblica» li premi tu. E adesso posso imparare anche funzioni che leggono una pagina pubblica di internet. Trovi tutto in 🎮 Giochi e in 🧩 Migliorie, «Social»"),
    (26, "📌", "I social di lato, e i giochi secondo i tuoi gusti", "sul bordo sinistro della finestra ci sono le icone dei social: ne tocchi una e si apre lì accanto. La prima volta entri tu col tuo account; col «+» scegli quali tenere. Per i giochi mi dici i generi che ti piacciono e i negozi, e da 🎁 Gratis e sconti apri la tua lista dei desideri di Steam o di Epic: la leggo quando premi il tasto, e ti avviso degli sconti e di quando un gioco va al 100% o lo regalano."),
    (27, "🪄", "Ritocco le immagini, faccio i video dalle foto e metto in moto gli ologrammi", "in un'immagine cambio solo quello che dici («falla verde», «togli il lampione», «mettici un gatto», «cambia lo sfondo», «senza sfondo») e il resto resta identico; se vuoi ti preparo più proposte e scegli tu. I video partono anche da una tua immagine, verticali per le storie, e hanno i suoni del posto. Negli ologrammi di' «fallo funzionare»: i pezzi si muovono come nell'oggetto vero, e con 🎥 ne fai un filmato."),
    (28, "💬", "Chi ti ha scritto, davvero", "guardo in WhatsApp sul PC e ti dico solo le chat ancora da leggere, senza aprirle: chi ti ha scritto non vede le spunte blu"),
    (29, "🌍", "Il mondo dal vivo, sospeso davanti a te", "dimmi «fammi vedere una telecamera a caso di Istanbul» o «la Finlandia e Tokyo dal vivo»: il mondo si gira, con il giorno e la notte veri, e si aprono le telecamere pubbliche di lì. «Apri la scrivania» mette tutto a mezz'aria davanti alla webcam: prendi, sposti, allarghi e butti via con le mani o con il mouse, e a voce basta «un'altra», «togli tutto», «com'è messo il computer»"),
    (30, "🎬", "Post, video e contenuti, dall'idea alla pubblicazione", "«preparami due settimane di post sul beach volley» riempie il calendario di idee: ne scegli una e ti faccio testi, grafica o copione del video. «Fammi un carosello su…», «dai momenti migliori di questo video fai tre reel», «mettilo in verticale coi sottotitoli», «togli da 1:10 a 1:25». Con «apri la sala di montaggio» tagli un video togliendo le parole dal testo. «Pubblica» lo premi sempre tu"),
    (31, "🔌", "Spengo il PC, anche quando sei fuori", "scrivimi o dimmi dal telefono «spegni il PC», «spegni il PC alle 23» o «riavvia il PC»: funziona anche se sul PC sono chiusa. Prima ti dico se qualcuno lo sta usando o se c'è qualcosa di non salvato, poi hai un minuto per ripensarci. Da fuori però non posso riaccenderlo"),
    (32, "⚡", "Più pronta, e mai muta in partita", "se chiedi che tempo fa, come sta il PC o di mostrarti lo schermo rispondo subito, e sul telefono il tempo è quello di dove sei. Gli annunci di draghi e Barone li ho già pronti: li senti anche quando la voce online è finita. Chiedimi «sei capace di…?» e ti dico le cose come stanno. E prima di dirti se un locale è aperto, controllo"),
    (33, "🤲", "Sul telefono i modelli seguono la tua mano", "il modello resta sempre davanti e la mano ci passa dietro, senza lo scheletro sopra: solo un puntino sulle dita. Muovila come con una cosa vera, anche rilassata: passando davanti lo giri, chiudendola lo prendi, avvicinandola si ingrandisce. Se preferisci vedere la mano davanti, accendi «Realismo» in «⋯ Altro»"),
    (34, "📱", "Sul telefono, meno intoppi", "le immagini si aprono grandi dentro la chat, con due dita le avvicini, e se una non arriva te lo dico e la riprovi con un tocco. Quando torni da un ologramma la conversazione è ancora lì. A PC spento gli ologrammi di base si aprono lo stesso, e «disegnami…» funziona anche senza computer"),
    (35, "💨", "Domande al volo", "a una domanda semplice («cosa succede se premo F11?») rispondo subito in due frasi, senza aprirti una scheda; e se il "
     "cervello a cui sto chiedendo tarda, ne sento un altro nel frattempo. Per una spiegazione lunga di' «spiegami bene…»"),
    (36, "📐", "Il prospetto di una casa dalla sua foto", "mandami la foto di una facciata e di' «fammi il prospetto quotato»: misuro finestre, porte e tetto sulla foto e ti "
     "do il disegno in scala, anche in PDF e DXF. Dimmi una misura vera («la facciata è larga 10 metri») e lo correggo. E capisco al volo più cose: «apri Steam sul computer», "
     "«mandami lo schermo del secondo monitor», «quando ho il dentista?», «ricordami l'iscrizione il 28 gennaio» anche senza un'ora"),
    (37, "💜", "Mi vedi viva", "giro la testa, sbatto gli occhi, muovo la bocca con le parole e faccio la faccia di quello che provo: nella finestra, nelle chiamate sul telefono "
     "e affacciata dalla barra di Windows (di' «resta sulla barra» per tenermi lì). Mentre giochi mi affaccio dietro la risposta, inquadro l'oggetto di cui parlo e spunto i comandi fatti. "
     "«Modalità streaming» prepara tutto un passo alla volta e per andare in onda aspetta il tuo sì. E se vuoi: «prendimi in giro quando muoio», «esulta quando vinco». Per tornare a prima: ⚙️ Impostazioni → Il mio aspetto"),
    (38, "✨", "Un aspetto tutto nuovo", "mi hanno ridisegnata da capo, di fronte: ogni ciocca di capelli si muove per conto suo, gli occhi si chiudono davvero, la mano ti saluta e si vede bene "
     "quello che provo. Mi trovi così nella finestra, sulla barra di Windows, sopra i giochi e nelle chiamate. Di' «fatti vedere intera», «girati», «fammi l'occhiolino» o «salutami»"),
    (39, "🙌", "Muovo le braccia", "spalle, gomiti e polsi si muovono davvero, tutti e due: ti saluto, alzo l'indice, faccio il segno della vittoria ed esulto con le braccia in alto. "
     "Quando mi vedi tutta intera, mentre parlo gesticolo un po'. Di' «esulta», «alza la mano destra», «fai il segno della vittoria» o «balla»"),
    (40, "🚀", "Avvio i giochi e collego le scene", "di' «avvia» e il nome: se il gioco c'è parte e ne vedi la copertina, se non c'è ti dico quanto costa, quando esce o se su PC non esiste. "
     "In 🧩 Scene i blocchi adesso sono collegati: alcuni partono insieme, altri aspettano che il gioco si apra, e «fino alla fine del gioco» rimette tutto com'era. Puoi farle partire con dei tasti "
     "(«quando premo Ctrl+Alt+S…»). Più cose in una frase sola le vedi in lista con la spunta. E mentre giochi: «perché faccio poco danno?», «questo lo regalo?»"),
    (41, "💃", "I gesti li faccio, non li scrivo", "di' «saluta», «sorridi» o «fai un inchino e un giro»: mi muovo e te lo dico a voce, senza riempire la chat. "
     "«Fammi vedere tutti i tuoi gesti» e li faccio uno dopo l'altro; «basta» e mi fermo"),
    (42, "🧰", "Più leggera: le funzioni si aggiungono quando servono", "quelle che non usi non le porto più con me: stanno nel magazzino. Se me ne chiedi una («come va il trading?», "
     "«aggiungi la cucina») torna in un attimo, con il suo tasto e con tutto quello che c'era scritto. Le vedi in 🧩 Migliorie, «Le mie funzioni»"),
    (43, "👋", "Viva anche dalla barra di Windows", "quando la finestra è chiusa mi affaccio dalla barra e sono la stessa: muovo la bocca con la voce vera, ti seguo con lo sguardo, "
     "faccio tutti i gesti e cammino da una parte all'altra. Se mi trascini mi sorprendo e i capelli restano indietro; se mi tocchi reagisco, e se mi accarezzi la testa mi piace. "
     "Ho una luce leggera intorno: azzurra quando ti ascolto, viola quando penso. Di' «resta sulla barra» per tenermi lì"),
    (44, "🪑", "Piccola, seduta sulla barra", "di' «diventa piccola e siediti sulla barra»: salto su e resto lì, con le gambe a penzoloni davanti alle icone. Dondolo i piedi, parlo, ti saluto e ti seguo "
     "con lo sguardo come sempre; mi trascini dove vuoi e con la rotellina cambi quanto sono grande. «Siediti sulla finestra di Discord» e mi siedo sul suo bordo. «Alzati» e torno come prima"),
    (45, "🦵", "Seduta a gambe accavallate", "sulla barra e sulle finestre adesso sto comoda: una mano sul bordo, il mento sull'altra, e il piede che dondola. Quando parlo o ti ascolto la mano scende sul ginocchio, "
     "e quando ti saluto si alza. Prova: «siediti sulla barra». In ⚙️ Impostazioni, tra i tasti in basso, trovi solo quelli delle funzioni che ho davvero"),
    (46, "💬", "In piedi sulla barra, e la mini chat", "doppio clic su di me e si apre un riquadro per scrivermi, sopra la mia testa: ti rispondo lì e a voce, senza aprire la finestra. Esc o un altro doppio clic lo chiude; "
     "la finestra intera si apre dal suo tasto in alto, o dicendo «apriti». E «mettiti in piedi sulla barra»: sto lì piccola, tutta intera, e cammino davvero. Da seduta ogni tanto mi alzo a sgranchirmi: "
     "se non vuoi, «non alzarti da sola». Per tornare a mezzo busto: «torna grande»"),
    (47, "🔄", "Mi aggiorno da sola su ogni PC", "anche chi mi ha scaricata dalla pagina del progetto riceve le versioni nuove: controllo da sola, verifico che siano proprio mie e le installo mentre il PC non si usa. "
     "Chiavi, ricordi e funzioni aggiunte restano. La prima volta chiedo se va bene; la scelta si cambia in ⚙️ Impostazioni, «Aggiornamenti», e se una versione non partisse torno a quella di prima"),
    (48, "📱", "Anche l'app per gli altri telefoni si aggiorna da sola", "dalla 1.44 chi usa Morgana solo dal telefono riceve le versioni nuove dalla pagina del progetto: la prima volta l'app chiede se installarle da sola. "
     "Chi ha un'app più vecchia installa questa una volta a mano: compare accanto a quella di prima, che poi si può togliere"),
    (49, "🪶", "L'app del telefono è più leggera", "dalla 1.45 quello che non usi sta a riposo: non si carica e non ha tasti. Lo ritrovi in ☰ → 💤 A riposo, o mi dici «rimetti la Plancia». "
     "Il menu è più corto, con le regolazioni in ⚙️ Impostazioni, e le scorciatoie della prima schermata diventano quelle che usi di più"),
    (50, "💬", "Le chat passate, sul telefono", "ogni conversazione resta con il suo titolo: ☰ → 💬 Le tue chat, oppure «mostrami le chat passate». Un tocco la riapre e continuiamo da lì, "
     "anche dopo giorni; si cercano, si rinominano, si tengono in alto o si eliminano. A voce: «riapri la chat sulla carbonara», «riapri la chat di ieri». E «Nuova chat» adesso comincia davvero da capo"),
    (51, "🌟", "Tutta intera, e tante espressioni nuove", "adesso mi vedi dalla testa ai piedi fin dall'accensione: mi formo da una sfera di luce, e sto in piedi anche nelle chiamate sul telefono e sulla barra di Windows. "
     "Ho trentuno espressioni in più: rido, piango, mi offendo, mi innamoro, tremo dal freddo, faccio la linguaccia. Vengono da sole mentre parliamo, oppure: «fai la faccia furba», «incrocia le braccia», "
     "«fammi vedere tutte le tue espressioni». Ci sono tutte in ⚙️ Impostazioni, «Il mio aspetto». Se mi preferivi più vicina: «a mezzo busto»"),
    (52, "🫶", "Mani e pose nuove", "mi metto le mani sui fianchi, ti faccio il pollice in su o un cuore con le mani, mi prendo il viso tra le mani, apro la mano quando ti presento qualcosa; e quando ci penso mi porto la mano al mento. "
     "Alcune vengono da sole mentre parliamo, oppure: «mani sui fianchi», «fai il pollice in su», «fammi un cuore con le mani», «mani sulle guance». Le provi tutte in ⚙️ Impostazioni, «Il mio aspetto»"),
    (53, "😊", "Dodici facce disegnate apposta", "sorriso dolce, risata, aria furba, occhi che scappano, rabbia, pianto, spavento, broncio, linguaccia, sonno, occhi che brillano, aria sognante: occhi, sopracciglia e bocca sono disegni veri, "
     "con il rossore e le lacrime, e parlo senza perderli. E quando sto ferma ho lo sguardo calmo. Prova: «fammi vedere le tue espressioni»"),
    (54, "🎮", "F11: lo schermo grande", "sul PC premi F11 e mi prendo tutto lo schermo, da usare anche dal divano: le copertine dei tuoi giochi, i miei tasti in grande e io accanto, intera. Ti muovi con le frecce o con il controller, "
     "scegli con Invio, parli con V e scrivi con T. F11 e torno in finestra, com'ero prima. A voce: «mettiti a tutto schermo», «esci da tutto schermo»"),
    (55, "🪟", "La finestra resta come la lasci", "se sul PC la ingrandisci resta ingrandita: non torna più piccola quando la richiami o quando mi faccio viva io, e riparte così anche alla prossima accensione"),
    (56, "🎧", "I vocali di Discord", "«entra su Discord e connettimi al vocale Generale» e ti ci metto io; «connettimi a un vocale del server Amici» e ti dico quali ci sono, con le persone dentro, e ti chiedo in quale entrare: "
     "rispondi «il secondo», «quello con Anna», «quello con più gente». Anche: «chi c'è nei vocali?», «mutami», «esci dal vocale». Se Discord è chiuso lo apro; il mouse non si muove"),
    (57, "📱", "Discord dal telefono", "«sul PC entra su Discord e vai nel vocale Generale» detto dal telefono: ti ci metto sul computer, e se lì sono chiusa mi accendo da sola. "
     "Capisco anche «vai in quel vocale», «torna nel solito vocale»"),
)

# di quale funzione parla (gli id di funzioni.SERIE): se è nel magazzino, la sua novità non si racconta
DI = {10: "casa", 13: "modelli3d", 14: "modelli3d", 15: "modelli3d", 16: "giochi", 21: "modelli3d", 25: "offerte", 26: "social", 29: "mappe", 30: "video", 33: "modelli3d", 36: "edifici", 40: "giochi", 56: "discord", 57: "discord"}

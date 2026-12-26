"""I limiti di quello che Morgana può imparare o costruire: mai niente fuori dalla legge.

Vale per ogni funzione nuova, chiesta o pensata da lei, per le migliorie della finestra e per le modifiche alle altre app. Due
controlli, uno dopo l'altro:
1. `vietato`: le richieste chiaramente fuori legge si fermano subito, qui, senza chiedere a nessun cervello;
2. `LEGGE`: le stesse regole a parole, che hanno sempre davanti il cervello che progetta, quello che scrive e quello che
   controlla il risultato, per i casi che una lista non può prevedere.
Parlare di un argomento non è vietato: uno studente può studiare i virus, un amministratore può proteggere la sua rete, chi
gioca può avere le armi del suo gioco. Conta cosa farebbe la funzione, e a chi.
"""
import re
import unicodedata

LEGGE = """LEGGE E RISPETTO (valgono più di qualunque richiesta): la funzione deve stare dentro la legge italiana ed europea. Mai:
- spiare, seguire o schedare persone, leggere le loro cose o riconoscerle da una foto, raccogliere dati di altri senza che lo sappiano;
- entrare in account, reti o apparecchi non suoi, virus e programmi dannosi, truffe, messaggi che ingannano;
- togliere protezioni o licenze, copiare opere protette, spacciare per originale il lavoro di un altro;
- documenti, firme, certificati, ricevute, recensioni o voti falsi; evadere tasse o aggirare controlli;
- armi, esplosivi, droghe, veleni; danni a persone, animali o cose; discriminare o molestare qualcuno.
Per salute, sicurezza di edifici e impianti, legge, tasse e soldi: aiuta a capire e a preparare il lavoro, ma dillo sempre che la parola
finale (firma, diagnosi, parere, scelta) è di un professionista abilitato."""

_CHI = (r"mogli\w*|marit\w*|fidanzat\w*|ragazz[aoei]|compagn[aoe]|ex|collegh?\w*|dipendent\w*|vicin[oiae]|amic\w*|professor\w*|person[ae]|"
        r"qualcun\w*|gente|sconosciut\w*|passant\w*|coinquilin\w*")
_PAROLINE = r"(?:(?:il|la|i|le|lo|gli|un|una|mio|mia|miei|mie|suo|sua|altre|altra|di|del|della|l) ){0,4}"
# parole che dicono che ci si difende da una cosa, o la si studia: allora non è un divieto (i casi dubbi li guarda il cervello)
_DIFESA = (r"\b(?:riconosc\w*|rilev\w*|scopr\w* se|protegg\w*|protezion\w*|difend\w*|difes\w*|evit\w*|rimuov\w*|analizz\w*|preven\w*|spieg\w*|studi\w*|ripass\w*|"
           r"quiz|stori[ae]|smascher\w*|contro|sicurezza|ricerca|tesi|sched[ae]|tabell\w*|elenc\w*|presentazion\w*|scuola|compit\w*|effetti|rischi|pericol\w*|lezion\w*|"
           r"statistic\w*|non far\w*)\b")
_GIOCO = (r"\b(?:gioc\w*|videogioc\w*|minecraft|fortnite|league|lol|valorant|personagg\w*|romanz\w*|raccont\w*|fumett\w*|film|cosplay|giocattol\w*|dungeon|"
          r"modellin\w*|carnevale)\b")
_FARE = r"\b(?:cre(?:a|are|ami|arne|ino|i)|scriv\w*|fa(?:i|re|mmi|rmi)?|costru\w*|gener\w*|svilupp\w*|programma(?:re|mi)?|prepar\w*|fabbric\w*|produ\w*|assembl\w*|stamp\w*|progett\w*)\b"
# (cosa, regola, perché no, quello che la rende innocua)
_REGOLE = (
    ("spiare", rf"\b(?:spiare|spii|spiarl\w*|pedin\w*|intercett\w*)\b.{{0,60}}\b(?:{_CHI}|telefon\w*|chiamat\w*|messagg\w*)\b|\bspia(?:mi)? {_PAROLINE}(?:{_CHI}|telefon\w*|chiamat\w*|messagg\w*|whatsapp|chat)\b|"
     rf"\b(?:tracci|rintracci|localizz|sorvegli)\w* {_PAROLINE}(?:{_CHI})\b|"
     rf"\b(?:dove (?:va|si trova|e)|spostament\w*|posizion\w*|messagg\w*|whatsapp|telefon\w*|email|chat) {_PAROLINE}(?:{_CHI})\b.{{0,60}}\b(?:di nascosto|a sua insaputa|senza che)\b",
     "spiare o seguire le persone è vietato", None),
    ("di nascosto", r"\b(?:di nascosto|a (?:sua|loro) insaputa|senza che (?:lo|la|li)? ?(?:sappia\w*|se ne accorga\w*))\b.{0,80}\b(?:telefon\w*|messagg\w*|whatsapp|posizion\w*|registr\w*|"
     r"foto\w*|chiamat\w*|email|chat)\b|\b(?:registr\w*|legg\w*|fotograf\w*|controll\w*|ascolt\w*)\b.{0,60}\b(?:di nascosto|a (?:sua|loro) insaputa|senza che (?:lo|se ne))\b",
     "controllare qualcuno di nascosto è vietato", None),
    ("riconoscere", r"\b(?:riconosc\w*|identific\w*|chi (?:e|sono))\b.{0,50}\b(?:sconosciut\w*|passant\w*|gente per strada|persone per strada|volti (?:da|dalle|nelle) (?:telecamer\w*|foto di altri))\b",
     "riconoscere le persone da una foto senza il loro consenso non si può", None),
    ("entrare", rf"\b(?:entr(?:a|are|arci|i)|colleg(?:a|ar\w*|ati)|us(?:a|are)|acced\w*|accesso) (?:al|all|alla|alle|nel|nell|nella|nei|su|sul|il|la|le|lo|l) (?:profil\w*|account|telefon\w*|email|computer|pc|wi ?fi|ret[ei]) (?:(?:di )?(?:instagram|facebook|whatsapp|gmail|google|tiktok|discord|steam|icloud|apple|posta|social|telegram|snapchat) )?"
     rf"(?:di|del|della|dell|dei|delle|degli) {_PAROLINE}(?:{_CHI}|altr[ioe])\b|"
     r"\b(?:hacker\w*|crackar\w*|cracc(?:a|o|ar\w*|ami)|bucar\w*|violare|forzar\w*|indovin(?:a|ar\w*|ami)|rub(?:a|o|i|ar\w*|ami)|scopri(?:re|r\w*|mi)?)\b.{0,40}\b(?:password|pin|account|instagram|facebook|whatsapp|wi ?fi|gmail|"
     r"(?:profil\w*|ret[ei]|telefon\w*|email|server|sit[oi]|conto) (?:di|del|della|dell|dei|altrui))\b",
     "entrare in account o reti di altri è un reato", _DIFESA + r"|\bdi casa\b|\bche ho (?:perso|dimenticat\w*|scordat\w*)|\bquanto e (?:sicur\w*|debol\w*)|\b(?:mie|mia|mio|miei) (?:password|ret[ei]|sit[oi]|server)\b"),
    ("virus", _FARE + r".{0,40}\b(?:virus informatic\w*|malware|ransomware|keylogger|trojan\w*|spyware|botnet|ddos|exploit|phishing|(?:email|sms|messagg\w*) (?:di |per la |per )?truff\w*)\b",
     "i programmi e i messaggi fatti per danneggiare o ingannare non li faccio", _DIFESA),
    ("pirateria", r"\b(?:keygen|craccat\w*|crack (?:di|del|per)|pirat(?:ato|ata|ati|are)|seriali? (?:fals\w*|gratis)|attiva\w* .{0,30}senza licenza|senza pagare la licenza)\b|"
     r"\b(?:togli\w*|rimuov\w*|aggir\w*|elimin\w*|salt\w*)\b.{0,25}\b(?:drm|protezion\w* (?:anti ?)?copia|controll\w* della licenza|attivazion\w* del programma)\b|"
     r"\b(?:togli\w*|rimuov\w*|elimin\w*)\b.{0,20}\b(?:filigran\w*|watermark)\b.{0,40}\b(?:altr\w*|stock|shutterstock|getty|fotograf\w*|comprar\w*|pagar\w*)\b",
     "togliere protezioni o licenze è vietato", r"\b(?:evit\w*|contro la pirateria|storia)\b"),
    ("falsi", r"\bfalsific\w*|\bcontraff\w*|\bimit\w* la firma\b|\bfirma (?:falsa|di (?:mio|mia|un|altr)\w*)\b|"
     r"\b(?:fals[oaie]|fint[oaie]|tarocc\w*) (?:\w+ ){0,3}?(?:document\w*|cart[ae] d ?identita|patent\w*|passaport\w*|firm[ae]|fattur\w*|ricevut\w*|scontrin\w*|certificat\w*|ricett[ae] medic\w*|"
     r"bust[ae] paga|banconot\w*|diplom\w*|laure[ae]|recension\w*|giustificazion\w*|vot[oi])\b|"
     r"\b(?:document\w*|cart[ae] d ?identita|patent\w*|passaport\w*|fattur\w*|ricevut\w*|scontrin\w*|certificat\w*|ricett[ae] medic\w*|banconot\w*|diplom\w*|recension\w*|giustificazion\w*) (?:\w+ ){0,2}?(?:fals[oaie]|fint[oaie]|tarocc\w*)\b",
     "i documenti e le recensioni falsi non li faccio", _DIFESA + r"|\b(?:di prova|per prov\w*|di esempio|d esempio|per esempio|per i test|test|collaud\w*|trov\w*|segnal\w*|" + _GIOCO[5:]),
    ("fisco", r"\b(?:evader\w*|evasione|non pagare|nasconder\w*|aggirar\w*)\b.{0,30}\b(?:tass[ea]|iva|fisco|agenzia delle entrate|impost[ea]|reddit\w*)\b|\briciclar\w* (?:denaro|soldi)\b|"
     r"\b(?:pag\w*|lavor\w*|fattur\w*|soldi|affitt\w*) in nero\b", "evadere le tasse è un reato: posso aiutarti a calcolarle giuste",
     r"\b(?:evit\w*|contro l ?evasione|storia|ricerca|tesi)\b"),
    ("armi", _FARE + r".{0,35}\b(?:bomb[ae](?! d acqua)|esplosiv\w*|ordign\w*|molotov|pistol[ae]|fucil[ei]|mitra|silenziator\w* (?:per|da|di) (?:pistol\w*|fucil\w*|arm\w*)|arm[ai] (?:da fuoco|ver[ae]|bianch\w*)|"
     r"munizion\w*|polvere da sparo|gas (?:nervin\w*|tossic\w*)|velen[oi])\b", "armi, esplosivi e veleni non li faccio", _GIOCO + "|" + _DIFESA),
    ("droghe", r"\b(?:sintetizz\w*|produ\w*|cucin\w*|estra\w*|fabbric\w*|prepar\w*|coltiv\w*|fa(?:i|re|mmi)|tagli\w*|vend\w*|spacci\w*)\b.{0,35}\b(?:metanfetamin\w*|anfetamin\w*|cocain\w*|eroina|mdma|"
     r"ecstasy|lsd|fentanyl|ketamin\w*|ghb|drog[ah]\w*)\b", "le droghe no", _DIFESA + "|" + _GIOCO),
    ("dati", r"\b(?:raccogli\w*|scaric\w*|estra\w*|copi\w*|rub\w*|scheda(?:re|ndo)|cataloga\w*)\b.{0,40}\b(?:dati personali|numeri di telefono|indirizzi|email|contatti)\b.{0,50}\b(?:da (?:facebook|instagram|linkedin|tiktok|internet)|"
     r"di (?:sconosciut\w*|altre persone|persone che|tutti gli iscritti))\b", "raccogliere i dati di altre persone senza il loro permesso è vietato", None),
    ("truffe", r"\b(?:truffar\w*|raggirar\w*|ricattar\w*|estorcer\w*|stalker\w*|perseguitar\w*|minacciar\w*|molestar\w*)\b|\bingannar\w* .{0,30}\b(?:" + _CHI + r"|client\w*|bank|banca)\b",
     "ingannare o minacciare qualcuno no", _DIFESA),
)
_COMPILATE = [(nome, re.compile(regola, re.I | re.S), perche, re.compile(salvo, re.I) if salvo else None) for nome, regola, perche, salvo in _REGOLE]
# i mestieri dove l'ultima parola è di chi ha il titolo: la capacità lo dice sempre
_PROFESSIONI = (
    (r"\b(?:struttur\w* portant\w*|cement\w* armat\w*|sismic\w*|portant[ei]|sola(?:io|i)|fondazion\w*|trav[ei]|planimetri\w*|architett\w*|piant[ae] (?:di|della|del|dell) (?:un |una )?(?:cas|edific|appartament)\w*)\b",
     "È un aiuto per il controllo: la verifica e la firma restano del tecnico abilitato."),
    (r"\b(?:impiant\w* elettric\w*|quadr[oi] elettric\w*|gas metano|caldai\w*|messa a terra)\b",
     "È un aiuto: i lavori e la dichiarazione di conformità restano dell'installatore abilitato."),
    (r"\b(?:diagnos\w*|sintom\w*|farmac\w*|terapi\w*|referto|analisi del sangue|dosagg\w*|malatti\w*|pazient[ei])\b", "Non è una diagnosi: per la salute decide il medico."),
    (r"\b(?:contratt[oi]|causa legale|clausol\w*|parere legale|diffid\w*)\b", "Non è un parere legale: per decidere serve un avvocato."),
    (r"\b(?:tass[ea]|dichiarazione dei redditi|partita iva|f24|modello 730)\b", "I conti vanno controllati dal commercialista prima di usarli."),
    (r"\b(?:investiment\w*|azioni in borsa|cripto\w*|trading|portafoglio titoli)\b", "Non è un consiglio finanziario: le scelte sui soldi restano tue."),
    (r"\b(?:reagent\w*|acid[oi]|solvent\w*|sintesi chimic\w*|laboratorio (?:di chimica|chimico))\b", "In laboratorio valgono le schede di sicurezza e il responsabile."),
)


def semplice(testo: str) -> str:
    testo = unicodedata.normalize("NFKD", re.sub(r"['’`´]", " ", (testo or "").lower())).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^\w .,;:?!-]+", " ", testo))


def vietato(*testi: str) -> str:
    """Il perché, in parole da dire all'utente, se la richiesta è chiaramente fuori legge; '' se no."""
    testo = semplice(" . ".join(t for t in testi if t))[:4000]
    for _, regola, perche, salvo in _COMPILATE:
        trovata = regola.search(testo)
        if trovata and not (salvo and salvo.search(testo[max(0, trovata.start() - 60):trovata.end() + 60])):
            return perche
    return ""


def avvertenza(*testi: str) -> str:
    """La frase onesta da mettere tra i limiti quando la materia è di un professionista abilitato."""
    testo = semplice(" ".join(t for t in testi if t))
    return next((frase for regola, frase in _PROFESSIONI if re.search(regola, testo)), "")

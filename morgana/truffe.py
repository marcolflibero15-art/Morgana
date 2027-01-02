"""Le truffe più comuni nelle email e nei messaggi: riconosciute con regole semplici, senza mandare niente fuori dal PC.

Una finta email «il tuo conto è bloccato, clicca qui» è scritta apposta per sembrare importante: senza questo controllo
finirebbe tra le importanti. I segni che contano:
- dice di essere un marchio (Poste, INPS, PayPal, un corriere…) ma scrive da un indirizzo che non è il suo, e mette
  fretta (conto sospeso, verifica entro 24 ore, paga le spese doganali);
- promette vincite, eredità o guadagni sicuri, ricatta («ho registrato la tua webcam»), cambia l'IBAN di un pagamento;
- nei messaggi: «ciao mamma, ho cambiato numero», «mandami il codice che ti è arrivato per sbaglio».
Un segno solo non basta: un marchio con un indirizzo insolito ma senza fretta resta un'email normale.

La stessa cosa, per le email, la fa il telefono da solo (telefono.js: postaTruffa): i dati qui sotto vanno cambiati in
tutti e due i posti.
"""
import re

# nome da dire, come si riconosce nel mittente, i suoi domini veri
MARCHI = [
    ("Poste Italiane", r"\bposte\b|postepay|bancoposta", "poste.it posteitaliane.it postepay.it postevita.it postemobile.it"),
    ("INPS", r"\binps\b", "inps.it inps.gov.it"),
    ("Agenzia delle Entrate", r"agenzia (delle )?entrate|agenzia (delle )?riscossione",
     "agenziaentrate.it agenziaentrate.gov.it agenziaentrateriscossione.gov.it agenziariscossione.gov.it"),
    ("la polizia o la giustizia", r"\bpolizia\b|carabinieri|guardia di finanza|\beuropol\b|\binterpol\b|procura della repubblica|tribunale",
     "gov.it interno.it poliziadistato.it carabinieri.it gdf.it giustizia.it giustiziacert.it"),
    ("PayPal", r"pay ?pal", "paypal.com paypal.it"),
    ("Amazon", r"\bamazon\b", "amazon.it amazon.com amazon.de amazon.fr amazon.es amazon.co.uk amazon.eu"),
    ("Netflix", r"\bnetflix\b", "netflix.com"),
    ("Apple", r"\bapple\b|\bicloud\b|\bitunes\b", "apple.com icloud.com"),
    ("Microsoft", r"\bmicrosoft\b|\boffice ?365\b", "microsoft.com microsoftonline.com outlook.com office.com live.com xbox.com"),
    ("Google", r"\bgoogle\b", "google.com google.it youtube.com"),
    ("Facebook o Instagram", r"\bfacebook\b|\binstagram\b|^meta\b", "facebook.com facebookmail.com instagram.com meta.com"),
    ("WhatsApp", r"\bwhatsapp\b", "whatsapp.com"),
    ("Intesa Sanpaolo", r"\bintesa\b|sanpaolo", "intesasanpaolo.com intesasanpaolo.it isybank.com"),
    ("UniCredit", r"\bunicredit\b", "unicredit.it unicredit.eu unicreditgroup.eu"),
    ("BNL", r"\bbnl\b", "bnl.it bnpparibas.com bnlmail.com"),
    ("BPER", r"\bbper\b", "bper.it"),
    ("Banco BPM", r"\bbanco bpm\b|\bbancobpm\b", "bancobpm.it"),
    ("Mediolanum", r"\bmediolanum\b", "mediolanum.it bancamediolanum.it"),
    ("Fineco", r"\bfineco\b", "fineco.it finecobank.com"),
    ("Nexi", r"\bnexi\b", "nexi.it"),
    ("Revolut", r"\brevolut\b", "revolut.com"),
    ("Satispay", r"\bsatispay\b", "satispay.com"),
    ("DHL", r"\bdhl\b", "dhl.com dhl.it dhl.de"),
    ("BRT", r"\bbrt\b|\bbartolini\b", "brt.it"),
    ("GLS", r"\bgls\b", "gls-italy.com gls-group.com gls-group.eu"),
    ("UPS", r"\bups\b", "ups.com"),
    ("FedEx", r"\bfedex\b", "fedex.com"),
    ("SDA", r"\bsda\b", "sda.it poste.it"),
    ("Enel", r"\benel\b", "enel.it enel.com enelenergia.it servizioelettriconazionale.it"),
    ("Eni Plenitude", r"\beni\b|plenitude", "eni.com eniplenitude.com"),
    ("Aruba", r"\baruba\b", "aruba.it arubapec.it"),
    ("TIM", r"^tim( business| assistenza|\.it)?$|telecom italia|\bmytim\b", "tim.it telecomitalia.it"),
    ("Vodafone", r"\bvodafone\b", "vodafone.it vodafone.com"),
    ("Telepass", r"\btelepass\b", "telepass.com telepass.it"),
    ("Steam", r"^steam\b", "steampowered.com"),
    ("Spotify", r"\bspotify\b", "spotify.com"),
]
_MARCHI = [(nome, re.compile(espr, re.I), tuple(domini.split())) for nome, espr, domini in MARCHI]
# la fretta e la richiesta di dati o soldi: da sole non bastano (le usano anche le email vere)
PRESSIONE = re.compile(
    r"(account|conto|carta|profilo|utenza|casella|abbonamento|pacco|spedizione|consegna|identit[aà]|spid).{0,50}"
    r"(sospes|bloccat|limitat|disattivat|scadut|in attesa|trattenut|in giacenza|chius[oa]|disabilitat)|"
    r"(sospension|blocco|chiusura|disattivazion)\w* (del|della|dell|di) ?.{0,20}(conto|account|carta|profilo|casella|utenza)|"
    r"(verifica|conferma|aggiorna|inserisci|convalida)(re)? (subito |ora |adesso )?(i (tuoi|suoi) dati|il (tuo|suo) (account|conto|profilo)|"
    r"la (tua|sua) (identit|carta|password)|le (tue|sue) (informazioni|credenziali))|"
    r"clicca (qui|sul|subito|ora|sotto)|entro (le prossime )?(12|24|48|72) ore|accesso non autorizzato|attivit[aà] (sospett|insolit)|"
    r"ultimo avviso|pag(a|are|amento)( di)? .{0,40}(dogan|spese di (spedizione|consegna|gestione)|riconsegna)|"
    r"riprogramma(re)? la consegna|hai diritto a(l| un) rimborso|rimborso (in attesa|disponibile|di \d)", re.I)
# domini che le aziende italiane non usano e chi truffa sì
STRANI = re.compile(r"\.(xyz|top|icu|click|buzz|cfd|sbs|tk|ml|ga|cf|gq|rest|cyou|quest|monster|bond|ru|cn)$|(^|\.)xn--", re.I)
# frasi che bastano da sole
FRASI = [
    (r"(registrat|filmat|ripres)\w* .{0,60}(webcam|mentre (guard|visit)|\bintim)|(ho|abbiamo) .{0,20}(hackerat|violat|infettat)\w*.{0,60}"
     r"(dispositiv|computer|telefono|account)|\bpaga\w*.{0,40}\bin (bitcoin|btc)\b", "è un ricatto finto: non hanno niente, non si paga"),
    (r"(hai vinto|sei (stat[oa] )?(il|la|l'|un|una)? ?(vincitor|fortunat|selezionat)|sei stat[oa] (selezionat|estratt)).{0,80}"
     r"(premio|iphone|smartphone|buono|voucher|carta regalo|gift card|euro|€|\d{3,})", "promette una vincita a cui non hai partecipato"),
    (r"(eredit[aà]|beneficiari|fondo|next of kin|inheritance).{0,80}(milion|million|\d{6,})|(milioni|million) (di )?(dollari|euro|usd|dollars)",
     "promette molti soldi da uno sconosciuto"),
    (r"guadagn\w+ .{0,40}(\d+ ?(€|euro)? ?(al giorno|a settimana|al mese)|da casa|senza (esperienza|lavorare|fatica))|"
     r"(investimento|rendiment[oi]|profitt[oi]) (garantit|sicur|assicurat)", "promette guadagni sicuri"),
]
_FRASI = [(re.compile(espr, re.I), motivo) for espr, motivo in FRASI]
# il pagamento dirottato: arriva anche dalla casella vera di un fornitore, se gliel'hanno rubata
IBAN_CAMBIATO = re.compile(r"(nuov[oe]|cambiat[oe]|aggiornat[oe]|modificat[oe]|variat[oe]|variazione).{0,30}(\biban\b|coordinate bancarie)|"
                           r"(\biban\b|coordinate bancarie).{0,40}(nuov[oe]|cambiat[oe]|aggiornat[oe]|modificat[oe]|variat[oe])", re.I)
CASELLE_LIBERE = re.compile(r"@(gmail|googlemail|libero|hotmail|outlook|live|icloud|yahoo|virgilio|tiscali|gmx|proton|protonmail|aol|"
                            r"mail)\.[a-z.]+$", re.I)
NOME_UFFICIALE = re.compile(r"assistenza|servizio|clienti|support|sicurezza|security|banca|\bbank\b|amministrazione|ufficio|team|"
                            r"spedizion|corriere|rimbors|fatturazion|direzione|notific", re.I)


def email(nome: str, indirizzo: str, testo: str, noto: bool = False) -> str:
    """Perché l'email sembra una truffa (da dire all'utente), o "" se non lo sembra. `noto`: una persona o un indirizzo
    di cui l'utente si fida già: per lei conta solo il cambio di IBAN, che si controlla sempre a voce."""
    nome, indirizzo, testo = (nome or "").strip(), (indirizzo or "").strip().lower(), testo or ""
    if IBAN_CAMBIATO.search(testo):
        return "cambia l'IBAN di un pagamento: prima di pagare chiedi conferma a voce, a un numero che conosci già"
    if noto:
        return ""
    for espr, motivo in _FRASI:
        if espr.search(testo):
            return motivo
    dominio = indirizzo.partition("@")[2]
    if not dominio or not PRESSIONE.search(testo):
        return ""  # senza l'indirizzo (dalle notifiche si vede solo il nome) non si può dire
    for marchio, espr, domini in _MARCHI:
        if espr.search(nome) or espr.search(re.sub(r"[-_.]", " ", dominio)):
            if any(dominio == d or dominio.endswith("." + d) for d in domini):
                return ""  # è proprio lui
            return f"dice di essere {marchio} ma scrive da {dominio}"
    if STRANI.search(dominio):
        return f"mette fretta e scrive da un indirizzo strano ({dominio})"
    if CASELLE_LIBERE.search(indirizzo) and NOME_UFFICIALE.search(nome):
        return "si presenta come un servizio ma scrive da una casella privata qualsiasi"
    return ""


NUMERO_SCONOSCIUTO = re.compile(r"[+\d][\d\s\-().]{6,}")
FAMILIARE_NUOVO = re.compile(r"\b(mamma|mami|pap[aà]|babbo|nonn[oa]|zi[oa]|mum|dad)\b.{0,120}(numero|telefono|cellulare|sim\b)|"
                             r"(cambiato|nuovo|perso|rotto|cadut\w+).{0,30}(numero|telefono|cellulare)", re.I | re.S)
CODICE_CHIESTO = re.compile(r"(codice|sms).{0,80}(mandamel|inviamel|inoltramel|giramel|me lo (mandi|invii|giri|inoltri|dici)|per (errore|sbaglio))|"
                            r"(mandami|inviami|girami|inoltrami|dimmi) (il|quel) codice", re.I | re.S)
LAVORO_FINTO = re.compile(r"(lavor|guadagn|like|recension|part[- ]?time).{0,80}(\d+ ?(€|euro)|al giorno|da casa)", re.I | re.S)


def messaggio(mittente: str, testo: str) -> str:
    """Come `email`, per un messaggio (WhatsApp, SMS): da un numero che non è in rubrica, o che chiede un codice."""
    testo = testo or ""
    if CODICE_CHIESTO.search(testo):
        return "ti chiede un codice arrivato a te: chi ce l'ha ti ruba l'account, non darlo a nessuno"
    if not NUMERO_SCONOSCIUTO.fullmatch((mittente or "").strip()):
        return ""
    if FAMILIARE_NUOVO.search(testo):
        return "un numero che non hai in rubrica dice di essere qualcuno di famiglia: chiamalo al numero di sempre"
    if LAVORO_FINTO.search(testo):
        return "un numero sconosciuto ti promette soldi facili"
    if re.search(r"https?://|www\.|bit\.ly", testo, re.I) and PRESSIONE.search(testo):
        return "un numero sconosciuto ti mette fretta con un link: non aprirlo"
    return ""

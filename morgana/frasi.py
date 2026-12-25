"""Le frasi veloci di Morgana, detta in tanti modi diversi: per le risposte immediate (senza il cervello online) una
frase fissa suona da macchina. Ogni chiave ha molte varianti; ne esce una a caso, mai la stessa dell'ultima volta, e
ogni tanto con un tocco legato al momento (notte fonda, mattina presto)."""
import random
from datetime import datetime

VARIANTI = {
    "aperto": ["Ecco {nome}.", "Ecco a te {nome}.", "Ecco qua: {nome}.", "{nome} è davanti a te.",
               "Ci sono: {nome}.", "Subito: {nome}.", "{nome}, come desideri.", "Detto fatto: {nome}."],
    "aperto_visore": ["Ecco {nome} nel Visore.", "{nome} nel Visore, a portata d'occhio.", "Te l'ho messo nel Visore: {nome}.",
                      "Nel Visore: {nome}."],
    "timer": ["Timer di {durata} partito.", "Ok, {durata}: conto io.", "Parte il conto alla rovescia: {durata}.",
              "Timer avviato, {durata}.", "{durata}, ci penso io a ricordartelo.", "Conto {durata}, poi ti chiamo."],
    "visore_chiuso": ["Visore chiuso.", "Chiuso.", "Tolto di mezzo.", "Visore via.", "Sparito.", "Fatto, niente più Visore."],
    "torna_in_grande": ["Eccomi, di nuovo in grande.", "Torno a pieno schermo.", "Finestra intera, come vuoi."],
    "sottofondo": ["Vado in sottofondo: chiamami quando vuoi.", "Mi faccio da parte, sono qui se serve.",
                   "Resto dietro le quinte: basta chiamarmi.", "Mi metto in disparte. Sai dove trovarmi.",
                   "Torno nell'ombra, ma ti ascolto.", "Sparisco, ma non troppo: chiamami e ci sono."],
    "link_telefono": ["Fatto: il link è aperto sul telefono.", "Te l'ho aperto sul telefono.", "Ce l'hai sul telefono.",
                      "Guarda il telefono: è già lì."],
    "finestra_ridotta": ["Fatto: ho ridotto «{titolo}».", "«{titolo}» ridotta.", "Messa da parte «{titolo}».",
                         "«{titolo}» giù nella barra."],
    "finestra_grande": ["«{titolo}» a tutto schermo.", "Ingrandita: «{titolo}».", "Ecco «{titolo}» in grande."],
    "finestra_normale": ["«{titolo}» di nuovo normale.", "Rimessa com'era: «{titolo}».", "«{titolo}» torna alla sua misura."],
    "finestra_chiusa": ["Ho chiuso «{titolo}». Se c'era qualcosa da salvare, te lo chiede lei.",
                        "«{titolo}» chiusa. Se aveva qualcosa di non salvato, te lo chiede.",
                        "Chiusa «{titolo}»: se serviva salvare, la vedi chiedertelo."],
    "video": ["Ecco: {titolo}.", "Parte: {titolo}.", "Te lo metto: {titolo}.", "In onda: {titolo}."],
    "ora": ["Sono le {ora}.", "Le {ora}.", "Segna le {ora}.", "Il mio orologio dice le {ora}.", "Sono le {ora} esatte."],
    "annullato": ["Va bene, annullato.", "Lasciamo perdere, allora.", "Annullato, nessun problema.", "Ok, non lo faccio.",
                  "Come non detto."],
    "musica_avanti": ["Passata alla prossima.", "Avanti la prossima.", "Cambio brano.", "Prossima canzone."],
    "musica_indietro": ["Torno alla precedente.", "Quella di prima, eccola.", "Indietro di una."],
    "musica": ["Musica.", "Si suona.", "Musica, maestro."],
    # i gesti dell'ologramma
    "gesto_girati": ["Ecco le mie spalle.", "Mi giro.", "Di spalle, come vuoi.", "Giro di boa.", "Fatto, ti do le spalle."],
    "gesto_voltati": ["Eccomi di nuovo.", "Rieccomi.", "Di nuovo faccia a faccia.", "Torno a guardarti."],
    "gesto_giro": ["Una giravolta.", "Un giro tondo.", "Piroetta!", "Ecco un giro su me stessa."],
    "gesto_annuisci": ["Sì, sì.", "Annuisco.", "Assolutamente sì."],
    "gesto_no": ["No, no.", "Decisamente no.", "Nemmeno per sogno."],
    "gesto_inchino": ["Ai tuoi ordini.", "Un inchino, con eleganza.", "Riverente, come si deve."],
    "gesto_salta": ["Hop!", "Un salto.", "Su e giù."],
    "gesto_balla": ["Un po' di ritmo.", "Si balla!", "Passo di danza.", "Attenzione: talento in arrivo."],
    "gesto_inclina": ["Così?", "Testa inclinata, sguardo curioso.", "Inclino la testa."],
    "gesto_destra": ["Guardo a destra.", "Verso destra."],
    "gesto_sinistra": ["Guardo a sinistra.", "Verso sinistra."],
    "gesto_occhiolino": ["Occhiolino.", "Ti faccio l'occhiolino.", "Complici, eh?"],
    "gesto_saluta": ["Ciao!", "Eccomi, ciao!", "Un saluto anche a te."],
    "gesto_avvicinati": ["Mi avvicino.", "Più vicina.", "Eccomi più vicino."],
    "hud_destra": ["Vado a destra.", "Mi sposto a destra.", "Arrivo, vado di là."],
    "hud_sinistra": ["Vado a sinistra.", "Mi sposto a sinistra.", "Cammino un po' a sinistra."],
    "hud_centro": ["Vengo al centro.", "Mi metto in mezzo.", "Eccomi, al centro."],
    "hud_siediti": ["Mi siedo qui sopra.", "Ecco, da quassù vedo tutto.", "Salgo io."],
    "hud_scendi": ["Torno giù.", "Eccomi di nuovo sulla barra.", "Scendo."],
    "hud_grande": ["Un po' più grande.", "Eccomi più grande.", "Cresco un pochino."],
    "hud_piccola": ["Un po' più piccola.", "Mi faccio piccola.", "Eccomi più piccolina."],
    "gesto_allontanati": ["Faccio un passo indietro.", "Un po' più in là.", "Mi allontano un poco."],
    "gesto_sparisci": ["Sparita.", "Invisibile, ma ti sento.", "Puff."],
    "gesto_riappari": ["Rieccomi.", "Di nuovo qui.", "Ricompaio."],
    "gesto_normale": ["Torno come prima.", "Tutto com'era.", "Rieccomi al mio posto."],
    "gesto_esplodi": ["Mi scompongo in luce.", "Un attimo di scintille.", "Luce, e poi di nuovo io."],
    "gesto_sgranchisciti": ["Ah, ci voleva.", "Una bella stiracchiata.", "Mi sgranchisco un attimo.",
                            "Stare ferma in un ologramma stanca anche me."],
    "gesto_spalle": ["Boh.", "Chi lo sa.", "Mah."],
}
# un tocco in più, ogni tanto, legato all'ora (solo dove ha senso)
TOCCHI = {
    "ora": {"notte": [" Tardi, eh?", " L'ora dei pensieri lunghi.", " Il mondo dorme, noi no."],
            "presto": [" Mattiniero, oggi.", " Il caffè è d'obbligo."]},
}
_ultime: dict[str, str] = {}


def _momento(ora: int) -> str:
    return "notte" if 1 <= ora < 5 else "presto" if 5 <= ora < 7 else ""


def frase(chiave: str, **dati) -> str:
    """Una variante a caso (mai quella dell'ultima volta) con i dati al loro posto."""
    scelte = VARIANTI.get(chiave) or [chiave]
    possibili = [s for s in scelte if s != _ultime.get(chiave)] or scelte
    scelta = random.choice(possibili)
    _ultime[chiave] = scelta
    testo = scelta.format(**dati)
    tocchi = TOCCHI.get(chiave, {}).get(_momento(datetime.now().hour))
    if tocchi and random.random() < 0.35:
        testo += random.choice(tocchi)
    return testo[0].upper() + testo[1:] if testo else testo

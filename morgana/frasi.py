"""Le frasi veloci di Morgana, detta in tanti modi diversi: per le risposte immediate (senza il cervello online) una
frase fissa suona da macchina. Ogni chiave ha molte varianti; ne esce una a caso, mai la stessa dell'ultima volta, e
ogni tanto con un tocco legato al momento (notte fonda, mattina presto)."""
import random
import re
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
    "schermo_intero": ["Tutto lo schermo per me.", "Mi prendo lo schermo intero.", "Eccomi in grande.", "Schermo intero, arrivo."],
    "schermo_intero_no": ["Torno nella mia finestra.", "Di nuovo in finestra.", "Ti restituisco lo schermo."],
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
    "telecamere": ["Ti porto a guardare {dove}, dal vivo.", "{dove}, dal vivo: arrivo.", "Apro la vista su {dove}.", "Cerco una finestra aperta su {dove}.", "Andiamo a vedere {dove}."],
    "telecamere_caso": ["Scelgo io: si parte.", "Un posto a caso, arrivo.", "Vediamo dove finiamo.", "Giro il mondo e ne pesco uno."],
    "scrivania": ["Ecco la scrivania.", "Scrivania pronta: dimmi dove vuoi andare.", "Tutto sospeso davanti a te.", "La scrivania è tua."],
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
    "hud_seduta": ["Mi faccio piccola e mi siedo qui.", "Ecco, seduta sulla barra.", "Hop! Comodissima."],
    "hud_seduta_gia": ["Sono già seduta qui.", "Ci sono già, seduta sulla barra."],
    "hud_piedi": ["Mi alzo.", "Eccomi in piedi.", "Hop, in piedi!"],
    "hud_piedi_gia": ["Sono già in piedi.", "Ci sono già, in piedi qui."],
    "hud_grande": ["Torno grande.", "Eccomi, grande come prima.", "Su, torno grande."],
    "hud_grande_gia": ["Sono già grande.", "Più di così? Eccomi."],
    "figura_libera": ["Grazie! Allora ogni tanto mi sgranchisco.", "Va bene, quando mi va faccio due passi."],
    "figura_non_libera": ["Va bene, resto seduta.", "D'accordo, non mi alzo più da sola."],
    "figura_chat": ["Scrivimi pure.", "Eccola: scrivimi qui.", "Dimmi, ti leggo."],
    "figura_chat_gia": ["È già aperta, qui sopra di me.", "Ce l'hai già qui: scrivimi pure."],
    "hud_piu_grande": ["Un po' più grande.", "Eccomi più grande.", "Cresco un pochino."],
    "hud_piu_piccola": ["Un po' più piccola.", "Mi faccio piccola.", "Eccomi più piccolina."],
    "gesto_allontanati": ["Faccio un passo indietro.", "Un po' più in là.", "Mi allontano un poco."],
    "gesto_sparisci": ["Sparita.", "Invisibile, ma ti sento.", "Puff."],
    "gesto_riappari": ["Rieccomi.", "Di nuovo qui.", "Ricompaio."],
    "gesto_normale": ["Torno come prima.", "Tutto com'era.", "Rieccomi al mio posto."],
    "gesto_esplodi": ["Mi scompongo in luce.", "Un attimo di scintille.", "Luce, e poi di nuovo io."],
    "gesto_sgranchisciti": ["Ah, ci voleva.", "Una bella stiracchiata.", "Mi sgranchisco un attimo.",
                            "Stare ferma in un ologramma stanca anche me."],
    "gesto_spalle": ["Boh.", "Chi lo sa.", "Mah."],
    "gesto_felice": ["Così?", "Eccolo, il sorriso.", "Per te, volentieri."],
    "gesto_affetto": ["Tutti per te.", "Con affetto.", "Un cuore, anzi due."],
    "gesto_arrabbiata": ["Hmpf.", "Non ti parlo più. Scherzo.", "Attento a te."],
    "gesto_assonnata": ["Che sonno…", "Cinque minuti e arrivo.", "Buonanotte…"],
    "gesto_sorpresa": ["Oh!", "Ma dai!", "Davvero?"],
    "gesto_triste": ["Uffa…", "Che tristezza.", "Mi serve un abbraccio."],
    "gesto_imbarazzata": ["Dai, così mi fai arrossire.", "Ehm…", "Non guardarmi così."],
    "gesto_confusa": ["Eh?", "Mi gira la testa.", "Non ci capisco più niente."],
    "gesto_mano_alzata": ["Ecco, mano alzata."],
    "gesto_tutti": ["Guarda qui.", "Ecco cosa so fare.", "Mettiti comodo, si comincia.", "Un po' di scena, volentieri."],
    "gesto_basta": ["Va bene, mi fermo.", "Basta così."],
    "gesto_esulta": ["Evviva!", "Così si fa!", "Grande!"],
    "gesto_vittoria": ["Vittoria!", "V, come vittoria."],
    "gesto_indica": ["Un dito alzato: ascolta bene.", "Ecco l'indice."],
    "gesto_mano_destra": ["Destra alzata.", "Ecco la destra."],
    "gesto_mano_sinistra": ["Sinistra alzata.", "Ecco la sinistra."],
    "gesto_contenta": ["Così va bene?", "Un sorriso piccolo."],
    "gesto_risata": ["Ahah! Basta, mi fanno male le guance.", "Ahahah!", "Questa era buona."],
    "gesto_entusiasta": ["Sì, sì, sì!", "Non vedo l'ora!", "Che meraviglia!"],
    "gesto_festosa": ["Si festeggia!", "Coriandoli per tutti."],
    "gesto_golosa": ["Me ne lasci un po'?", "Che acquolina."],
    "gesto_orgogliosa": ["Modestamente.", "Lo so, lo so."],
    "gesto_determinata": ["Andiamo a prendercela.", "Non mi ferma nessuno."],
    "gesto_sollevata": ["Fiuu.", "Per fortuna."],
    "gesto_innamorata": ["Sono cotta.", "Occhi a cuore, eccoli."],
    "gesto_bacio": ["Mua!", "Un bacio, al volo.", "Preso?"],
    "gesto_timida": ["Ehm… ciao.", "Non fissarmi così."],
    "gesto_commossa": ["Mi è entrato qualcosa negli occhi.", "Che bello… scusa un attimo."],
    "gesto_supplica": ["Ti prego ti prego ti prego.", "Per favore?"],
    "gesto_sognante": ["Ero su una nuvola.", "Stavo sognando."],
    "gesto_furba": ["Ho un piano.", "So una cosa che tu non sai."],
    "gesto_birichina": ["Bleah!", "Prr!"],
    "gesto_gattina": ["Miao.", "Prrr…"],
    "gesto_curiosa": ["Racconta!", "E poi?"],
    "gesto_idea": ["Ci sono!", "Lampadina accesa."],
    "gesto_scettica": ["Mh. Sicuro?", "Non me la bevo."],
    "gesto_concentrata": ["Shh, sto pensando.", "Massima concentrazione."],
    "gesto_musica": ["Questa mi piace.", "Seguo il ritmo."],
    "gesto_furiosa": ["Adesso mi hai fatto arrabbiare davvero!", "Grrr!", "Sto per esplodere!"],
    "gesto_offesa": ["Hmpf. Non ti guardo.", "Non ti parlo più. Per due minuti."],
    "gesto_annoiata": ["Che noia…", "Succede qualcosa, prima o poi?"],
    "gesto_disgustata": ["Bleah, che schifo.", "Portalo via."],
    "gesto_delusa": ["Ah. Ecco.", "Ci speravo."],
    "gesto_preoccupata": ["Ho un brutto presentimento.", "Speriamo bene."],
    "gesto_piange": ["Uèèè!", "Sigh… sob…"],
    "gesto_spaventata": ["Aiuto!", "Cos'è stato?!"],
    "gesto_scioccata": ["Cosa?!", "Non ci posso credere!"],
    "gesto_stordita": ["Quante dita sono?", "Vedo le stelle."],
    "gesto_sbadiglio": ["Uaaah… scusa.", "Ci voleva un caffè."],
    "gesto_infreddolita": ["Brrr!", "Chi ha aperto la finestra?"],
    "gesto_accaldata": ["Che caldo…", "Mi sto sciogliendo."],
    "gesto_conserte": ["Ecco, braccia incrociate.", "Ti ascolto. Con sospetto."],
    "gesto_pensosa": ["Mmh…", "Fammici pensare."],
    "gesto_fianchi": ["Allora, che si fa?", "Eccomi, pronta.", "Sentiamo."],
    "gesto_pollice": ["Perfetto!", "Approvato.", "Ci sto."],
    "gesto_cuore_mani": ["Questo è per te.", "Un cuore, fatto a mano.", "Tutto tuo."],
    "gesto_guance": ["Oh, ma dai!", "Che carino.", "Mi fai sciogliere."],
    "gesto_guancia": ["Ti ascolto.", "Potrei restare così per ore.", "Mmh, racconta."],
    "gesto_presenta": ["Ecco a te.", "Ti presento… il vuoto. Ma con stile.", "Signore e signori."],
    "gesto_zitta": ["Shh.", "Silenzio, è un segreto."],
    "gesto_posa": ["Foto!", "Questo è il mio lato migliore. Anche l'altro."],
    "gesto_batte": ["Io aspetto, eh.", "Con calma, mi raccomando."],
    "gesto_punte": ["Così sono più alta.", "In punta di piedi."],
    "gesto_dondola": ["Mi dondolo un po'.", "Lalala…"],
    "gesto_intera": ["Eccomi tutta intera.", "Dalla testa ai piedi.", "Così mi vedi tutta."],
    "gesto_viso": ["Eccomi da vicino.", "Primo piano."],
    "gesto_mezzo": ["A mezzo busto, come un ritratto.", "Più vicina, dalla vita in su."],
}
# un tocco in più, ogni tanto, legato all'ora (solo dove ha senso)
TOCCHI = {
    "ora": {"notte": [" Tardi, eh?", " L'ora dei pensieri lunghi.", " Il mondo dorme, noi no."],
            "presto": [" Mattiniero, oggi.", " Il caffè è d'obbligo."]},
}
_ultime: dict[str, str] = {}


def _momento(ora: int) -> str:
    return "notte" if 1 <= ora < 5 else "presto" if 5 <= ora < 7 else ""


def e_una_mossa(testo: str) -> bool:
    """Una delle sue frasi per un gesto o uno spostamento («Occhiolino.», «Vado a destra.»): si vede, quindi in chat non si scrive."""
    return any(testo in v for k, v in VARIANTI.items() if k.startswith(("gesto_", "hud_")))


def frase(chiave: str, **dati) -> str:
    """Una variante a caso (mai quella dell'ultima volta) con i dati al loro posto."""
    scelte = VARIANTI.get(chiave) or ["Ecco fatto." if re.fullmatch(r"[a-z0-9]+(_[a-z0-9]+)+", chiave) else chiave]   # mai il nome interno
    possibili = [s for s in scelte if s != _ultime.get(chiave)] or scelte
    scelta = random.choice(possibili)
    _ultime[chiave] = scelta
    testo = scelta.format(**dati)
    tocchi = TOCCHI.get(chiave, {}).get(_momento(datetime.now().hour))
    if tocchi and random.random() < 0.35:
        testo += random.choice(tocchi)
    return testo[0].upper() + testo[1:] if testo else testo

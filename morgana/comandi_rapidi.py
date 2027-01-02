"""Comandi immediati, come J.A.R.V.I.S.: musica, volume e ora si riconoscono al volo dalla frase, senza chiedere
al cervello online. Rispondono in una frazione di secondo e non consumano i limiti gratuiti.

Se la frase chiede qualcosa di più preciso («metti la playlist X», «metti una canzone dei Queen»), non è un
comando rapido: ci pensa il cervello, con lo strumento musica.
"""
import logging
import re
import time
from datetime import datetime

from . import config, frasi, memoria, musica, sapere

log = logging.getLogger("morgana.comandi_rapidi")

RIEMPITIVI = {"ehi", "hey", "ok", "okay", "dai", "allora", "senti", "per", "favore", "perfavore", "puoi", "potresti",
              "mi", "me", "morgana", "morgan", "apriti", "grazie", "e", "adesso", "subito", "pure", "vabbè", "vabbe", "vabè", "beh"}

_CHAT = (r"(chat|chat log|chatlog|conversazione|registro( della conversazione| della chat| dei messaggi)?|"
         r"cronologia( della chat)?|colonna( della chat| dei messaggi)?)( a sinistra| laterale| di lato)?")
INTENTI = [  # (intento, espressione sulla frase pulita); la prima che corrisponde vince
    # i "protocolli" come J.A.R.V.I.S.
    ("buongiorno", r"buongiorno|buon giorno|giorno|eccomi sono sveglio|sono sveglio"),
    ("uscita", r"(io )?(sto uscendo|esco|vado via|me ne vado|sto andando via|esco di casa)( di casa)?( a dopo| ciao)?"),
    ("rientro", r"(sono|eccomi|io sono) (tornato|tornata|rientrato|rientrata|a casa)( a casa)?|rieccomi|eccomi a casa"),
    ("notte", r"buonanotte|buona notte|notte|vado a (dormire|letto)|me ne vado a (dormire|letto)"),
    # l'iniziativa di Morgana (apprendimento.ciclo_iniziativa): «basta suggerimenti» / «torna a darmi suggerimenti»
    ("iniziativa_no", r"(basta|stop|niente( piu| più)?|smettila( con)?|smetti (di darmi|con)( i)?|non (darmi|farmi|"
                      r"voglio)( piu| più)?)( i)? (suggerimenti|consigli|iniziative|suggerimento|consiglio)"
                      r"( di tua iniziativa| da sola| non richiesti)?( grazie)?"),
    ("iniziativa_si", r"(torna a darmi|riprendi a darmi|ridammi|rimetti|riattiva|puoi (di nuovo |ancora )?darmi|"
                      r"voglio (di nuovo |ancora )?)( i)? (suggerimenti|consigli)( di tua iniziativa| da sola)?"),
    # la colonna della conversazione: «nascondi la chat», «rimetti la chat», «togli il registro»
    ("chat_nascondi", r"(nascondi|nascondimi|togli|toglimi|leva|levami|chiudi|chiudimi|spegni|disattiva|via)( pure)?"
                      rf"( la| il| lo)? {_CHAT}( pure| per favore)?|non (voglio|mi serve) (piu |più )?(vedere )?"
                      rf"(la |il )?{_CHAT}|(senza|niente|basta)( la| il| con la)? {_CHAT}"),
    ("chat_mostra", r"(mostra|mostrami|rimetti|rimettimi|riapri|riaprimi|apri|aprimi|accendi|attiva|riattiva|ridammi|"
                    rf"fammi vedere|fai vedere|torna)( di nuovo| pure)?( la| il| lo| alla)? {_CHAT}( di nuovo| pure)?|"
                    rf"(rivoglio|voglio) (di nuovo |ancora )?(vedere )?(la |il )?{_CHAT}"),
    ("timer", r"(metti |imposta |fai partire |avvia )?(un |il )?(timer|conto alla rovescia)( di| da| per)? .+|"
              r"(svegliami|avvisami|chiamami) tra .+"),
    ("cosa_suona", r"(che|quale) (canzone|brano|pezzo|musica) (e|è|sta suonando|stai mettendo|suona|sto ascoltando)|"
                   r"cosa (sta suonando|stai suonando|suona|sto ascoltando)|chi (la )?canta( questa)?( canzone)?|"
                   r"come si chiama (questa|la) canzone"),
    ("volume_giu", r"(abbassa|diminuisci|riduci|cala)( un po| di piu| ancora)?( il| l| la)? (volume|audio|musica)|"
                   r"(piu|più) piano|volume (piu|più) basso|(volume|musica) (giu|giù)"),
    ("volume_su", r"(alza|aumenta)( un po| di piu| ancora)?( il| l| la)? (volume|audio|musica)|(piu|più) forte|"
                  r"volume (piu|più) alto|(volume|musica) su"),
    ("volume", r"(metti |imposta )?(il )?volume (a|al) (\d{1,3})( per ?cento|%)?"),
    ("muto", r"(togli|disattiva) (l )?audio|muto|metti (in )?muto"),
    ("voce", r"(riattiva|rimetti|ridai) (l )?audio|togli (il )?muto"),
    ("pausa", r"(metti )?(in )?pausa( la musica| la canzone)?|(ferma|stoppa|spegni|blocca|interrompi) (la )?(musica|canzone)|"
              r"stop( musica)?|basta musica"),
    ("avanti", r"(passa|vai|salta) (alla |a |al )?(prossima|prossimo|successiva|successivo|altra|altro)( canzone| brano| pezzo)?|"
               r"(metti|manda) (la |il )?(prossima|prossimo|successiva|successivo)( canzone| brano| pezzo)?|"
               r"(prossima|prossimo|successiva|successivo|altra|altro) (canzone|brano|pezzo|traccia)|"
               r"cambia (canzone|brano|pezzo|musica|traccia)|salta( questa| questo)?( canzone| brano)?|"
               r"(manda|metti|vai|porta) avanti( la canzone| il brano| la musica| alla prossima)*|"
               r"avanti|next|prossima|(questa canzone|la canzone|questo brano|il brano|questo pezzo) non mi piace.*|"
               r"non mi piace (questa canzone|questo brano|questo pezzo)( .*)?"),
    ("indietro", r"(torna|vai|manda) indietro( di una canzone| alla canzone precedente)?|"
                 r"(canzone|brano|pezzo|traccia) (precedente|di prima)|(rimetti|torna a) quella di prima|"
                 r"precedente|indietro"),
    ("play", r"(metti|fai partire|fammi sentire|accendi|riprendi|fai ripartire|rimetti|riattiva|parti con)( un po)?( di)?"
             r"( la| della)?( mia)? musica|play|riprendi|riparti|musica|metti (la )?musica|(metti|fai partire) qualcosa"),
    ("ora", r"che ore sono|che ora (e|è)|mi dici l ora|dimmi l ora"),
    ("data", r"che giorno (e|è)( oggi)?|che data (e|è)( oggi)?|quanti ne abbiamo( oggi)?"),
    # modalità gioco: tra una partita e l'altra Morgana può usare la scheda video, in partita no
    ("gioco_lobby", r"(sono|siamo) (in lobby|nella lobby|nel menu|tra una partita e l altra|in pausa dal gioco)|"
                    r"(adesso|ora) puoi( usare la scheda video| lavorare)?|puoi usare la scheda video|vai pure"),
    ("gioco_partita", r"(comincia|inizia|parte|sta per cominciare|sta per iniziare) (la|una) partita|"
                      r"non usare (la scheda video|la gpu)|lascia (la scheda video|la gpu) al gioco"),
    ("mani_finestre", r"(comanda|controlla|muovi|sposta|usa|gestisci|gestire|comandare|muovere|spostare)( le)? finestre "
                      r"con le (mani|dita)|(attiva|accendi|avvia|metti)( il| la)? (controllo|comando|comandi|modalità) "
                      r"(con le|delle|a) mani|controllo (con le|delle) mani|(voglio )?usare le mani( per le finestre)?"),
    ("mani_modello", r"(fammi vedere|mostrami|metti|mettimi|apri)( il| l)? (ultimo )?modello( 3d)? (tra|fra|nelle|in) "
                     r"(le )?(mie )?mani"),
    ("mani_modella", r"(fammi |voglio )?modella(re)?( in 3d| un modello( 3d)?| l argilla| in 3 d)? con le mani|"
                     r"(modellazione|scultura|modellare|scolpire)( 3d| in 3d)? con le mani|scolpisci con le mani"),
    ("mani_ferma", r"(basta|spegni|ferma|togli|chiudi|stop)( le| il| la| con le)? (mani|controllo (con le|delle) mani|"
                   r"telecamera|webcam|modalità mani)"),
    ("controllo", r"(fai|fammi|esegui|avvia)( un| il| una| la)? (controllo|check|diagnostica)( generale| completo| di tutto| del sistema)?|"
                  r"(controlla|verifica) (se )?(funziona tutto|va tutto bene|e tutto a posto|è tutto a posto|che funzioni tutto|"
                  r"che vada tutto bene)|(funziona tutto|va tutto bene|e tutto a posto|è tutto a posto)|"
                  r"(c e|c è|ce) qualcosa che non (va|funziona)|cosa non (va|funziona)|diagnostica|autodiagnosi"),
]
_COMPILATI = [(nome, re.compile(rf"(?:{espr})")) for nome, espr in INTENTI]
# la finestra che hai davanti («Riduci la schermata» finiva al cervello, che rispondeva senza farlo)
_LA_FINESTRA = r"( la| questa| quella| sta| il| questo)? (finestra|schermata|app|applicazione|pagina|video)"
FINESTRA = [(n, re.compile(e)) for n, e in (
    # tutte giù / tutte su, come il gesto delle due mani aperte
    ("finestra_desktop", r"(mostra|mostrami|fammi vedere|vai sul|vai al|torna al|torna sul|portami al|portami sul)( il)? "
                         r"desktop|(riduci|abbassa|minimizza|nascondi|togli)( a icona)? tutte( quante)?( le)? (finestre|app|"
                         r"applicazioni|schermate)( a icona)?|(riduci|minimizza) tutto( a icona)?"),
    ("finestra_rimetti", r"(rimetti|riapri|ripristina|riporta|tira su|rialza|rimettimi)( su)?( tutte)?( quante)? le "
                         r"(finestre|app|applicazioni|schermate)( su)?( di prima| come prima| com erano| che c erano)?"),
    # metà schermo (destra se non dice altro), come la mano aperta passata di lato
    ("finestra_meta", r"(metti|mettimi|sposta|spostami|porta|manda|affianca)" + _LA_FINESTRA +
                      r" (a |alla |sulla |nella |verso |su )?(meta|metà)( dello| di| del)? schermo( (a |sulla |alla |di |verso )?"
                      r"(destra|sinistra))?|(metti|sposta|porta|manda|affianca)" + _LA_FINESTRA +
                      r" (a |sulla |alla |verso )(destra|sinistra)( dello schermo)?|(affiancala|affiancalo)( a| sulla)? "
                      r"(destra|sinistra)"),
    # sempre davanti (o non più), come il pollice su
    ("finestra_davanti", r"(tieni|tienimi|metti|mettimi|lascia|fissa|blocca)" + _LA_FINESTRA +
                         r"( sempre)? (davanti|in primo piano|in cima|sopra (a )?tutto|sopra (a )?tutte|sopra le altre)"
                         r"( alle altre| a tutto| a tutte)?|(togli|leva)" + _LA_FINESTRA +
                         r" (da |dal )?(sempre davanti|primo piano|in primo piano)|(non )?(tenere|tenerla|tenermi) più"
                         + _LA_FINESTRA + r"( sempre)? (davanti|in primo piano)|(sblocca|libera|fissa)" + _LA_FINESTRA),
    # piccola in un angolo e sempre davanti; «rimettila normale» la riporta com'era
    ("finestra_angolo", r"(metti|mettimi|manda|sposta|porta|fai|rimpicciolisci)" + _LA_FINESTRA +
                        r"( piccola| piccolo| piccolina| piccolino)? (nell|in un|in|all|nel)? ?(angolo|angolino|angoletto)"
                        r"( (in |a )?(basso|alto))?( (a )?(destra|sinistra))?|(metti|mettimi|fai)" + _LA_FINESTRA +
                        r" (in sovrimpressione|picture in picture|in pip)|(rimetti|riporta|torna|fai tornare)" + _LA_FINESTRA +
                        r" (normale|com era|come prima|grande)( come prima)?"),
)]
FINESTRA_LUNGHE = {"finestra_desktop", "finestra_rimetti", "finestra_meta", "finestra_davanti", "finestra_angolo"}
FINESTRA += [(n, re.compile(e)) for n, e in (
    ("finestra_riduci", r"(riduci|minimizza|abbassa)( a icona)?( la| questa| quella| sta)?( finestra| schermata| app| "
                        r"applicazione| pagina)?( a icona)?"),
    # «ingrandisci / rimpicciolisci la finestra», «fai la finestra più piccola»: un po' più grande o più piccola (e,
    # con Morgana sulla barra, sempre sopra di lei); «massimizza» o «a tutto schermo»: tutto lo schermo
    ("finestra_misura", r"((ingrandisci|allarga|rimpicciolisci|restringi|stringi|riduci un po)( la| questa| quella| sta)? "
                        r"(finestra|schermata|app|applicazione|pagina)( [a-z ]{1,30})?|(fai|fammi|rendi|metti)( la| questa| quella| sta)? "
                        r"(finestra|schermata|app|applicazione|pagina)( [a-z ]{1,30})? (più|piu) (grande|piccola|larga|stretta))"),
    ("finestra_ingrandisci", r"(massimizza|metti a schermo intero|metti a tutto schermo)( la| questa| "
                             r"quella| sta)? (finestra|schermata|app|applicazione|pagina)( a tutto schermo| a schermo intero)?"),
    ("finestra_chiudi", r"(chiudi|chiudimi)( la| questa| quella| sta) (finestra|schermata|app|applicazione|pagina)"),
)]
# «cosa ho in mano?», «cos'è questo che sto indicando?»: la webcam guarda la punta del dito (vedi mani.js
# fotoIndicata) e la foto va al cervello. «Cos'è questo?» da solo vale solo con la telecamera delle mani già accesa:
# altrimenti può parlare di tutt'altro (una parola, una notifica) e la telecamera non si accende a sorpresa
_COS_E = r"(che )?(cos è|cosa è|che cosa è|cos e|cosa e|che cos è|che cos e)"
MANI_INDICA = re.compile(
    _COS_E + r" (questo|questa|quello|quella|qui|qua|sto|sta)( oggetto| cosa| coso| roba)? (che )?(ti )?(indico|sto indicando|"
    r"ho in mano|tengo in mano|ti faccio vedere|ti sto facendo vedere|ti mostro|ti sto mostrando|ho qui|ho qua)"
    r"( con il dito| col dito| in mano)?|" + _COS_E + r" (questo|quest|sto) oggetto|"
    r"(cosa|che cosa|che) (sto indicando|ti sto indicando|ti indico|indico|ho in mano|tengo in mano|ti sto facendo vedere|"
    r"ti faccio vedere|ti sto mostrando)( con il dito| col dito| qui| qua)?|"
    r"(guarda|riconosci|dimmi|indovina) (cosa|che cosa|che) (ho in mano|tengo in mano|sto indicando|ti indico|indico)|"
    r"(riconosci|identifica|guarda)( mi)? (questo|quest|sto) oggetto|(sai )?(dirmi )?(cosa|che cosa) (è|e) (questo|quest) oggetto")
INDICA_BREVE = re.compile(_COS_E + r" (questo|questa|quello|quella|qui|qua)( qui| qua| qua sopra)?")


# la scrivania sospesa: il mondo e le telecamere pubbliche dal vivo (scrivania.html). «Togli tutto» e «un'altra» valgono se è aperta
APRI_SCRIVANIA = re.compile(r"(?:apri|aprimi|attiva|avvia|accendi|mostra|mostrami|fammi vedere|prepara|voglio)? ?(?:la |una |l )?(?:scrivania(?: (?:sospesa|olografica|virtuale|a mezz aria))?|holo ?desk|olo ?desk)")
CHIUDI_SCRIVANIA = re.compile(r"(?:chiudi|togli|spegni|nascondi) (?:la )?(?:scrivania(?: (?:sospesa|olografica|virtuale))?|holo ?desk)")
SENZA_DI_LEI = {"no", "fermo", "annulla", "aiuto", "chiudi", "centro", "gira_sempre"}  # dette a Morgana vogliono dire altro


def _scrivania(testo: str, frase: str) -> tuple[str, str] | None:
    from . import telecamere, voce_mani

    if len(frase.split()) > 16:
        return None
    if CHIUDI_SCRIVANIA.fullmatch(frase):
        return "scrivania_chiudi", frase
    if APRI_SCRIVANIA.fullmatch(frase):
        return "scrivania_apri", frase
    if re.search(r"telecamer|web ?cam|dirett[ae]|dal vivo|\blive\b", frase):
        if re.match(r"(fammi vedere|mostrami|apri|cerca|trova|dammi|voglio|entra|collegati)", frase) and re.search(r"telecamer|web ?cam", frase) and telecamere.VIETATE.search(frase):
            return "scrivania_no", frase
        if voce_mani.telecamere_di(testo):
            return "scrivania_telecamere", frase
    if voce_mani.scrivania_aperta() and (c := voce_mani.capisci(testo, "s")) and c["id"] not in SENZA_DI_LEI:
        return "scrivania_comando", frase
    return None


async def _fai_scrivania(intento: str, frase: str, ctx=None) -> str | dict | None:
    from . import funzioni, telecamere, voce_mani

    if intento == "scrivania_no":
        return telecamere.NO
    al_telefono = getattr(ctx, "canale", "pc") == "telefono"
    if intento == "scrivania_chiudi":
        return None if al_telefono else {"testo": "Chiusa. La ritrovi com'era.", "ui": [{"tipo": "scrivania", "chiudi": True}]}
    funzioni.sveglia("mappe")
    if intento == "scrivania_apri":
        return {"testo": frasi.frase("scrivania"), "ui": [{"tipo": "scrivania", "apri": ""}]}
    comando = voce_mani.telecamere_di(frase) if intento == "scrivania_telecamere" else voce_mani.capisci(frase, "s")
    if not comando:
        return None
    if comando["id"] == "scr_telecamere" and al_telefono:  # lì non c'è una scrivania aperta: le telecamere arrivano nella risposta
        esito = await telecamere.cerca(telecamere.posti_da(comando["luogo"]), comando["quante"])
        return {"testo": telecamere.frase(esito), "ui": [{"tipo": "scrivania", "telecamere": esito["telecamere"], "posti": esito["posti"]}] if esito["telecamere"] else []}
    if al_telefono:
        return None
    detto = "Fatto."
    if comando["id"] == "scr_telecamere":
        posti = telecamere.posti_da(comando["luogo"])
        a_caso = not posti or telecamere.A_CASO.match(posti[0])
        detto = frasi.frase("telecamere_caso") if a_caso else frasi.frase("telecamere", dove=" e ".join(p[:1].upper() + p[1:] for p in posti))
    return {"testo": detto, "ui": [{"tipo": "scrivania", "comando": comando}]}


def _telecamera_mani() -> bool:
    try:
        from . import mani

        return mani.telecamera_accesa()
    except Exception:
        return False


# la lista della spesa: frasi anche più lunghe («aggiungi il latte, le uova e il pane alla lista della spesa»)
LISTA_AGGIUNGI = re.compile(r"(aggiungi|metti|segna|scrivi)( anche)? (?P<voci>.+?) (alla|nella|sulla|in) "
                            r"(lista( della| delle| dei| di)? )?spesa")
LISTA_LEGGI = re.compile(r"(cosa c [eè]|che cosa c [eè]|cosa ho|che c [eè]|cosa manca) (nella|in|sulla) (lista( della| delle)? )?spesa|"
                         r"(leggimi|dimmi|leggi|mostrami|fammi vedere) (la )?lista( della)? spesa|(la )?lista( della)? spesa")
# «usa la voce Sulafat», «cambia voce in Despina»: Whisper a volte spezza i nomi («Sula fat»), si uniscono dopo
CAMBIA_VOCE = re.compile(r"(usa|metti|prendi|passa a|parla con|cambia)( la| una)? voce( in| con| a)? (?P<nome>[a-z ]{3,20}?)"
                         r"( calda| per favore)?")
# il Visore (il riquadro laterale) e la finestra: «chiudi il visore»; «chiudi Morgana» = in sottofondo, non spenta.
# L'utente lo chiama anche «la HUD», che Whisper scrive «hood», «ud», «aud»...
VISORE_CHIUDI = re.compile(r"(chiudi|chiudimi|togli|toglimi|nascondi|spegni|leva|levami|via)( pure)?( il| lo| la| quel| quella)? "
                           r"(visore|riquadro|pannello|hud|hood|ud|aud|h u d|finestrella|finestra laterale)( laterale)?"
                           r"(( di| con| della| del) (youtube|you tube|gmail|posta|mail|video|google|sito|maps))?"
                           r"( che hai aperto| aperta| aperto)?|basta (con il )?visore|visore via")
# Discord: «vai/entra nel canale (vocale) X» con Discord aperto = Ctrl+K,
# il nome, Invio, come per i messaggi (finestre.apri_chat_discord)
DISCORD_CANALE = re.compile(
    r"(vai|entra|entriamo|andiamo|passa|portami|spostati|apri|aprimi|collegati|unisciti|joina|mettimi)( pure)?"
    r" (nel|al|sul|in|nella|sulla|alla|il|la|nello|allo)( canale| server| stanza)( vocale| testuale| voce)?"
    r"( di| chiamato| che si chiama)? (?P<nome>[\w àèéìòù]{2,30}?)( su discord| di discord| in discord)?")
# La casa: «accendi la luce del soggiorno», «spegni tutte le luci», «chiudi le tapparelle», «alza la
# tapparella della camera a metà», anche «apri la luce» (si dice così in molte parti d'Italia). Solo se ci sono
# dispositivi: se no decide il cervello, che spiega come aggiungerli
_COSE_CASA = (r"luc[ei]|lampad\w*|lampadari\w*|faretti|tapparell\w*|serrand\w*|persian\w*|avvolgibil\w*|pres[ae]|"
              r"ciabatt\w*|macchina del caff\w*|stufett\w*|ventilator\w*")
DOMOTICA = re.compile(
    r"(?P<verbo>accendi|accendimi|riaccendi|spegni|spegnimi|apri|aprimi|chiudi|chiudimi|alza|alzami|abbassa|abbassami|"
    r"tira su|tira giu|tira giù|ferma|fermami|blocca)( pure| subito)?(?P<tutti> tutte| tutti)?( la| le| il| i| lo| gli| l)? "
    rf"(?P<cosa>{_COSE_CASA})(?P<dove> (del|della|dello|dell|dei|delle|in|nel|nella|di|a|al|alla) [a-zà-ù ]{{2,25}}?)?"
    r"(?P<quanto> (a|al|alla|fino a|fino al) (meta|metà|\d{1,3})( ?%| per ?cento)?)?")
# email e WhatsApp arrivati: risposte dirette dal registro, senza passare il testo al cervello
ARRIVI_CHI = re.compile(r"(chi mi ha (scritto|cercato|mandato (dei |un |delle )?(messaggi|messaggio|email|mail))"
                        r"( oggi| su whatsapp| per email)?|(ho|ci sono) (dei |delle |altri |altre )?(nuovi |nuove )?"
                        r"(messaggi|email|mail|whatsapp)( nuov[ie])?( su whatsapp| oggi)?|(mi )?(e|è) arrivat[oa] "
                        r"(qualcosa|qualche (messaggio|email|mail))|novit[aà] (su whatsapp|nella posta|di posta))")
ARRIVI_LEGGI = re.compile(r"(leggimi|leggi|dimmi|fammi sentire)( pure)?( l| lo| il| gli| le| i)? ?(ultim[oaie] )?"
                          r"(messaggio|messaggi|email|mail|whatsapp)( nuov[oie])?( che mi (e|è|sono) arrivat[oaie])?"
                          r"( (di|da) (?P<chi>[a-zà-ù ]{2,25}))?")
# quando può farlo squillare da sola (urgenze.py): «chiamami se mi scrive mamma», «non chiamarmi mai»
_CHIAMAMI = r"(chiamami|telefonami|(fammi|fai) squillare il telefono)"
CHIAMA_SE = re.compile(rf"{_CHIAMAMI}(?P<n1> anche (di|la) notte)? (se|quando|appena|ogni volta che) (mi )?(scriv|cerc|chiam|telefon|mand)\w*"
                       r"( o (mi )?(scriv|cerc|chiam|telefon)\w*)?( un messaggio| su whatsapp)? (?P<chi>[a-zà-ù ]{2,30}?)(?P<n2> anche (di|la) notte)?")
NON_CHIAMARE_SE = re.compile(r"non (chiamarmi|telefonarmi|mi chiamare)( più| piu)? (se|quando) mi (scriv|cerc|chiam|telefon)\w* (?P<chi>[a-zà-ù ]{2,30}?)( più| piu)?")
NON_CHIAMARE_MAI = re.compile(r"non (chiamarmi|telefonarmi|mi chiamare) (mai|più|piu|mai più|mai piu)( sul telefono)?|"
                              r"(smetti|smettila|basta) (di )?(chiamarmi|telefonarmi)( sul telefono)?")
CHIAMA_URGENZE = re.compile(rf"{_CHIAMAMI}( sul telefono)?( solo)? (per|se ci sono|quando ci sono) (le |delle )?(urgenze|emergenze|cose (urgenti|importanti))|"
                            r"torna a (chiamarmi|telefonarmi)( per (le urgenze|le cose importanti))?")
QUANDO_CHIAMI = re.compile(r"(quando|per cosa|in che casi|per chi|in quali casi) (mi )?(chiami|telefoni|chiameresti)( al telefono| sul telefono)?")
NON_UNA_PERSONA = re.compile(r"(qualcuno|nessuno|tutti|chiunque|uno|una persona|qualcosa|un numero).*")
# le scadenze (scadenze.py): elenco e «pagata», anche senza cervelli online
_PERIODO = r"(oggi|domani|(in |entro )?questa settimana|(in |entro )?questo mese|(nei|in questi) prossimi giorni|a breve)"
SCADENZE_CHIEDI = re.compile(rf"((che|quali)( sono)? |elenca |leggi |leggimi |dimmi |mostra |mostrami )?(le )?(mie |prossime )?scadenze( ho| ci sono)?( {_PERIODO})?|"
                             rf"(che )?(cosa|bollette) (mi )?(scade|scadono|devo pagare|c (è|e) da pagare|ho da pagare)( {_PERIODO})?")
SCADENZA_FATTA = re.compile(r"segna(la|mi)?( come)? (fatta|pagata) la scadenza (?P<cosa>.{3,90})|(ho|abbiamo) (già |gia |appena )?(pagato|rinnovato|saldato) (?P<cosa2>[a-zà-ù ]{3,50})")
# chi l'ha creata: la risposta è sempre la stessa, e subito (config.CREATORE)
CREATORE = re.compile(r"(ma )?(chi|chi e che|chi è che) (ti )?(ha|hanno|t ha) (creat[ao]|fatt[ao]|programmat[ao]|progettat[ao]|"
                      r"costruit[ao]|inventat[ao]|ideat[ao]|sviluppat[ao]|scritt[ao]|messo al mondo)( te)?|chi (e|è) (il tuo|la tua) "
                      r"(creatore|creatrice|inventore|programmatore|sviluppatore|papa|papà|padre|autore)|da chi (sei|sei stata) "
                      r"(creat[ao]|fatt[ao]|programmat[ao]|progettat[ao]|sviluppat[ao]|scritt[ao])|chi ti ha dato vita|"
                      r"chi e il tuo creatore|chi ha (scritto|programmato|sviluppato|progettato|creato) (il tuo codice|te)|"
                      r"con (cosa|che cosa|quale (ia|intelligenza artificiale|programma|strumento|software)) (sei|sei stat[ao]|"
                      r"ti hanno|ti ha) (creat[ao]|fatt[ao]|programmat[ao]|scritt[ao]|sviluppat[ao])|"
                      r"(sei|sei stat[ao]) (creat[ao]|fatt[ao]|programmat[ao]|scritt[ao]|sviluppat[ao]) (con|da) (l |un |una )?"
                      r"(ia|intelligenza artificiale|[a-z]+ ?gpt|[a-z]+ ?ai|gemini|google|un programma|un software)")
# «presentati», «presentati alla commissione», «presentati in modo formale»: sobria, come davanti a una commissione
PRESENTAZIONE = re.compile(
    r"(ora |adesso )?(presentati|presentiti|presentarti|ti presenti|presentati tu|fai la tua presentazione|"
    r"fai una presentazione di te|fammi una presentazione di te)"  # «fai una presentazione» da solo: un documento
    r"( (in modo|in maniera) (formale|ufficiale|seri[ao]|professionale|elegante)| (piu )?formalmente| ufficialmente|"
    r" (a|alla|al|ai|agli|alle|davanti a|davanti alla|davanti al|davanti ai|davanti agli) (questa |questo |questi |queste |"
    r"la |il |i |gli |le |tutta la |tutti i )?(commissione|professori|prof|professore|professoressa|pubblico|giuria|"
    r"platea|ospiti|signori|presenti|docenti|relatore|relatrice|esaminatori|colleghi|classe|sala|tutti)"
    r"( di laurea| d esame| esaminatrice)?)*|(fai |fammi )?(una )?presentazione formale( di te)?")
# l'app Android (cellulare.py): «dov'è il mio telefono?», «fai squillare il telefono»
TROVA_TELEFONO = re.compile(r"(trova|trovami|cerca|dov (e|è)|dove (e|è)|dove ho messo|fai squillare|fammi squillare|fai suonare)"
                            r"( il| l)?( mio)? (telefono|cellulare|smartphone)( per favore)?|(basta|smetti di) suonare( telefono)?|"
                             r"(fai|fammi|fa) (uno |un )?squillo( (al|sul|a) (mio )?(telefono|cellulare))?")
# «mi chiami al telefono?»: la chiamata di Morgana, adesso
CHIAMAMI_ORA = re.compile(r"(chiamami|chiami|telefonami|telefoni)( adesso| ora| subito)? (al|sul) (mio )?(telefono|cellulare)( adesso| ora| subito)?")
# «mi avvisi tra un quarto d'ora?»: senza dire di cosa è un timer
AVVISA_TRA = re.compile(r"(avvisi|avvisami|avvertimi|dimmelo|fammi sapere|fammi un fischio) tra (?P<quanto>(\d+|[a-z]+) (minuti|minuto|ore|ora)( e mezz[ao])?|mezz ora|un quarto d ora)")
# «trova Matera sul globo», «mostrami sulla mappa il Colosseo»; con la mappa aperta da poco, «vai a Lecce»
_VAI = r"(trova|trovami|cerca|cercami|mostrami|mostra|fammi vedere|portami|vai|spostati)"
_LUOGO = r"( (a|al|alla|allo|all|ai|alle|su|sul|sulla|in|nel|nella|il|lo|la|l|i|gli|le|dov e|dove si trova))?( (il|lo|la|l))? (?P<{0}>[\w ]{{3,50}}?)"
SULLA_MAPPA = re.compile(rf"{_VAI} (sul|sulla|nel|nella) (globo|mappa|mondo|cartina)( terrestre)?{_LUOGO.format('a')}|{_VAI}{_LUOGO.format('b')} (sul|sulla|nel|nella) (globo|mappa|mondo|cartina)( terrestre)?")
SULLA_MAPPA_POI = re.compile(rf"(vai|portami|spostati|adesso vai|ora vai) (a|al|alla|allo|all|ai|alle|su|sul|sulla|in|nel|nella) (?P<a>[\w ]{{3,40}})")
NON_LUOGHI = re.compile(r"\b(casa|dormire|letto|avanti|indietro|destra|sinistra|sottofondo|background|hud|barra|icona|schermo|desktop|pagina|finestra|telefono|computer|pc|capo|fine|inizio|modalit\w*|versione|quel paese|diavolo)\b")
_mappa_quando = 0.0  # quando ha mostrato una mappa l'ultima volta
# «Morgana, riattacca» / «chiudi la chiamata»: la telefonata in corso sul telefono (l'app la chiude), o la chiamata di
# Morgana stessa se l'utente la sta facendo con lei
RIATTACCA = re.compile(r"((ora|va bene|ti prego|e) )*(riattacca(re)?|riaggancia(re)?|"
                       r"(chiudi|chiudere|chiudiamo|termina|terminare|finisci|interrompi|metti fine a)( pure| anche)*( la| "
                       r"questa| sta| quella)?( mia)? (chiamata|telefonata)|(metti|mettere|mettiamo|butta|buttare)( anche)? "
                       r"gi[uù]( il telefono| la (chiamata|telefonata))?)( pure| anche)*( ciao)?")
# dentro una chiamata di Morgana: i saluti chiudono la telefonata (come con una persona). (Prima di confrontare, la
# frase perde «ok», «grazie», «pure», «per favore» all'inizio e alla fine: vedi RIEMPITIVI.)
FINE_CHIAMATA = re.compile(r"(va bene |perfetto )?(ciao( ciao)?|arrivederci|a dopo|a presto|ci sentiamo( dopo| pi[uù] "
                           r"tardi)?|basta( cos[iì])?|(e|è) tutto|nient altro|chiudi|chiudiamo|chiudere|attacca)"
                           r"( ciao)?")


def chiude_la_chiamata(testo: str, in_chiamata: bool = False) -> bool:
    """La frase chiede di chiudere la chiamata? Dentro una chiamata di Morgana valgono anche i saluti."""
    frase = pulisci(testo)
    if not frase or len(frase.split()) > 9:
        return False
    return bool(RIATTACCA.fullmatch(frase) or (in_chiamata and FINE_CHIAMATA.fullmatch(frase)))


# dal PC al telefono: «manda sul telefono quello che ho copiato» (un link si apre, un testo si copia)
TELEFONO_APPUNTI = re.compile(r"(manda|mandami|passa|passami|copia|copiami|metti|mettimi|apri|aprimi)( quello che ho copiato|"
                              r" il testo copiato| gli appunti| questo link| il link| questo)? (sul|al|nel)( mio)? "
                              r"(telefono|cellulare)( quello che ho copiato| il testo copiato| gli appunti| il link)?")
# promemoria di luogo (app Android, Luoghi.kt): «ricordami di comprare il pane quando esco di casa»,
# «quando arrivo a casa ricordami di chiamare la nonna» (il cervello a volte ne faceva un promemoria a orario)
_MOMENTO = r"(?P<momento>esco di casa|esco|arrivo a casa|arrivo|torno a casa|torno|rientro a casa|rientro|sono a casa)"
RICORDA_LUOGO = re.compile(rf"(ricordami|ricordamelo|ricorda(mi)?) (di |che )?(?P<cosa>.{{2,140}}?) (quando|appena) {_MOMENTO}|"
                           rf"(quando|appena) {_MOMENTO.replace('momento', 'momento2')},? (ricordami|ricorda(mi)?) (di |che )?"
                           rf"(?P<cosa2>.{{2,140}})")
# la modalità guida (cellulare.py): i messaggi letti dal telefono con la voce di Morgana
GUIDA_SI = re.compile(r"(sto guidando|sono in (macchina|auto)|parto in (macchina|auto)|mi metto alla guida|"
                      r"(attiva |accendi |metti )?(la )?modalit[aà] (guida|auto|macchina))")
GUIDA_NO = re.compile(r"(ho finito di guidare|non sto piu guidando|non sto più guidando|basta (modalit[aà] )?guida|"
                      r"(spegni|disattiva|togli|esci dalla) (la )?modalit[aà] (guida|auto|macchina)|fine (della )?guida)")
# come salutare all'accensione del PC (main.modo_saluto): a voce, solo scritto nella chat, oppure per niente
_ALL_ACCENSIONE = (r"( (quando|appena) (accendo|apro|avvio|entro|torno)( (sul|nel|il))?( (pc|computer))?"
                   r"| all accensione( del (pc|computer))?| all avvio)?")
_NON_SALUTARE = (r"(non (salutarmi|mi salutare|darmi il (saluto|benvenuto)|fare (il|piu il|più il) (saluto|benvenuto))"
                 r"|(togli|elimina|disattiva|spegni|niente|basta( con)?) (il |col |con il )?(saluto|benvenuto)( iniziale)?)")
SALUTO_VOCE = re.compile(r"((salutami|dammi il (saluto|benvenuto)|fammi il (saluto|benvenuto)) a voce"
                         r"|(rimetti|riattiva|riaccendi) il (saluto|benvenuto)( iniziale)?( a voce)?)" + _ALL_ACCENSIONE)
SALUTO_SCRITTO = re.compile(r"(" + _NON_SALUTARE + r"( piu| più)? a voce|(salutami|il (saluto|benvenuto)) solo (per )?scritto"
                            r"|(salutami|il (saluto|benvenuto)) (in silenzio|senza (parlare|voce)))" + _ALL_ACCENSIONE)
SALUTO_NIENTE = re.compile(_NON_SALUTARE + r"( piu| più)?" + _ALL_ACCENSIONE
                           + r"( (neanche|nemmeno|neppure) (per )?scritto| del tutto)?")
# il resoconto della settimana (settimana.py)
SETTIMANA = re.compile(r"(com (e|è) andata|come (e|è) andata|com (e|è) stata|come (e|è) stata) (la|questa) (mia )?settimana|"
                       r"(fammi |dammi )?(il )?(resoconto|riepilogo|bilancio|punto) (della|di questa) (mia )?settimana")
# il resoconto del mese, con le schede (mese.py): «chiudi il mese», «com'è andato il mese scorso»
MESE = re.compile(r"(chiudi|chiudiamo|chiudere) (il|questo) mese( scorso)?|"
                  r"(com ?(e|è)?|come (e|è)) (andato|stato) (il|questo) (mio )?mese( scorso)?|"
                  r"(fammi |dammi |fai |mostrami )?(il )?(resoconto|riepilogo|bilancio|punto|rendiconto) "
                  r"(del|di questo) (mio )?mese( scorso)?|(fammi |dammi )?(il )?(resoconto|riepilogo|bilancio) mensile")
# le novità su misura del giorno (conoscenze.py): «novità per me?», «cosa c'è di nuovo?», «aggiornami»
NOVITA = re.compile(r"(che |ci sono |quali |dimmi le |ci sono delle |hai )?(novit[aà]|news)( ci sono| interessanti| ci "
                    r"sono oggi)?( per me| di oggi| oggi| interessanti)?|cosa c (e|è) di nuovo( per me| oggi| nel mondo "
                    r"per me)?|aggiornami( sulle novit[aà]| sulle mie cose)?|cosa mi sono perso")
CHI_SEI = re.compile(r"(ma )?(chi sei|chi sei tu|tu chi sei|come ti chiami|cosa sei)( tu)?( esattamente| di preciso)?")
# le scene di «modalità cinema», «attiva la scena relax», «protocollo festa» (solo se esiste)
SCENA = re.compile(r"((attiva|avvia|metti|esegui|fai partire|lancia|parti con|vai con|via con)( pure)?( la| il| lo| l)? ?)?"
                   r"(scena|modalit[aà]|protocollo|routine) (?P<nome>[a-zà-ù0-9 ]{2,30}?)( per favore| grazie)?")
RISPONDI_ULTIMO = re.compile(r"(rispondigli|rispondile|rispondi(gli|le)? pure|scrivigli|scrivile)( che| di)? (?P<testo>.{2,200})")
# «apri il visore» da solo: il Visore si apre con qualcosa dentro, quindi si chiede subito cosa
# mostrare, senza il cervello online (che a volte diceva «aperto» senza aprire niente)
VISORE_APRI = re.compile(r"(apri|aprimi|riapri|accendi|attiva|mostra|mostrami|fammi vedere|tira fuori)( pure)?"
                         r"( il| lo| la| l| quel)? (visore|riquadro|hud|hood|ud|aud|h u d|finestrella|finestra laterale)"
                         r"( laterale)?( per favore)?")
# quando il Visore è aperto: «chiudi YouTube», «chiudi la posta», «togli il video» chiudono lui
CHIUDI_CONTENUTO = re.compile(r"(chiudi|chiudimi|togli|toglimi|leva|levami|spegni|ferma|basta)( pure)?( il| lo| la| le| l| i)? "
                              r"(youtube|you tube|video|mail|email|gmail|posta|sito|pagina|mappa|maps|google maps|notizie|"
                              r"meteo|ricetta|lettura|netflix|twitch)( che hai aperto| aperto| aperta| di prima| di youtube)?")
# con YouTube nel Visore: «metti il secondo video», «apri il primo video della home»
VIDEO_NUMERO = re.compile(r"(metti|apri|fai partire|guarda|riproduci|clicca|clicca su|scegli|avvia|vai sul|vai al)( il| l)? "
                          r"(?P<n>primo|secondo|terzo|quarto|quinto|sesto|settimo|ottavo|nono|decimo|ultimo|\d{1,2})( video)?"
                          r"( che (compare|vedo|c è|hai messo|si vede))?( sulla| nella| in| della| dei| su)?"
                          r"( home| lista| pagina| alto| schermo| risultati| youtube| home page)?")
# con il Visore aperto: «più grande», «fai la HUD più piccola», «ingrandisci il video», «rimetti la misura normale»
VISORE_MISURA = re.compile(
    r"((fai|fammi|rendi|metti|fallo|falla)( la| il| lo)?( hud| hood| ud| aud| visore| riquadro| finestrella| video| "
    r"schermo| finestra)?( un po| ancora)? (più|piu) (?P<verso>grande|grosso|grossa|piccolo|piccola|largo|larga|stretto|stretta)|"
    r"(più|piu) (?P<verso2>grande|piccolo|piccola|largo|larga)( ancora| per favore)?|"
    r"(?P<verbo>ingrandisci|ingrandiscilo|ingrandiscila|allarga|allargalo|allargala|rimpicciolisci|rimpicciolisci|"
    r"rimpiccioliscilo|rimpiccioliscila|restringi|stringi|riduci)( un po| ancora)?( la| il| lo)?( hud| hood| ud| aud| "
    r"visore| riquadro| video| finestrella)?( un po| ancora)?|"
    r"(?P<normale>(rimetti|torna alla|riporta( la| il)?( hud| visore)? alla)( la)? (misura|dimensione|grandezza) "
    r"(normale|di prima|giusta|originale)))")
misura_visore = None  # la imposta main: cambia la misura del Visore per quel tipo di contenuto (frase, "" se chiuso)
ORDINALI = {"primo": 1, "secondo": 2, "terzo": 3, "quarto": 4, "quinto": 5, "sesto": 6, "settimo": 7, "ottavo": 8,
            "nono": 9, "decimo": 10, "ultimo": -1}
cosa_nel_visore = None  # la imposta main: "" se il Visore è chiuso, altrimenti l'indirizzo ("morgana" per le sue pagine)
video_numero = None     # la imposta main: fa partire il video n della pagina di YouTube nel Visore (titolo, "" se no)
# «riduciti a icona» (Whisper a volte scrive «riduciti a Wood»), «minimizzati»: la finestra di Morgana in sottofondo
SOTTOFONDO = re.compile(r"(chiudi|chiuditi|nasconditi|nascondi|vai via|vattene|mettiti da parte|mettiti a icona|"
                        r"riduciti( a (icona|icone|icon|ikona|wood|vud|uod))?|riducete a icona|minimizzati|"
                        r"vai in (background|sottofondo)|torna in (background|sottofondo)|"
                         r"(vai|passa|mettiti|torna) (in|nella|alla|a) (versione |modalit[aà] )?(hud|hood|ud|aud|barra))( pure| la finestra)?")
# il contrario: «torna nella tua versione completa», «esci dalla HUD e torna in pagina» («Wood», per Whisper)
FINESTRA_GRANDE = re.compile(
    r"(torna|tornare|ritorna|passa|passare|rimettiti|vai)( di nuovo)? (in|nella|alla|a|allo)( tua)? "
    r"((versione|modalità|modalita|finestra|schermata|pagina)( (completa|intera|grande|normale|piena))?)|(esci|esci fuori|vieni fuori) dalla (hud|hood|ud|wood|uod|aud|barra)"
    r"( e (torna|vieni|apriti|mostrati).*)?")
# la sua finestra a tutto schermo, con la schermata grande (lo stesso di F11), e ritorno
_TUTTO = r"(a |in |lo |lo a |allo |alla |nella |la )?(modalit[aà] )?(tua )?(tutto schermo|schermo intero|schermo grande|grande schermo|schermata grande|big picture)"
SCHERMO_INTERO = re.compile(
    r"((torna|ritorna|passa|vai|mettiti|rimettiti|apriti|mostrati|fatti vedere|ingrandisciti|attiva|accendi|apri|entra|metti(ti)?( morgana)?|apri morgana|mostra morgana)( di nuovo)? )?" + _TUTTO + r"( morgana)?|"
    r"morgana " + _TUTTO + r"|(premi|fai) (f ?11|effe undici)")
ESCI_SCHERMO_INTERO = re.compile(
    r"(esci|togliti|esci fuori|chiudi|spegni|disattiva|basta|togli)( (da|dal|dallo|dalla|di|il|lo|la|con il|con lo))? (modalit[aà] )?"
    r"(tutto schermo|schermo intero|schermo grande|grande schermo|schermata grande|big picture)|non (stare|restare) (più |piu )?a (tutto schermo|schermo intero)")
# una spesa detta così, quando il modulo delle spese è nel magazzino (se c'è, la legge lui): basta per capire che serve
HA_SPESO = re.compile(r"(ho (appena |gi[aà] )?(speso|pagato)|segna(mi)?|registra|aggiungi una spesa( di)?|spesa di|ho fatto una spesa di) (.* )?"
                      r"(\d+|due|tre|quattro|cinque|sei|sette|otto|nove|dieci|\w*(dici|venti|enta|anta|cento|mille|mila)\w*) (euro|eur|€)\b")
# trading simulato: «come va il trading?», «ferma il trading», «riprendi il trading»
TRADING = [
    ("trading_ferma", re.compile(r"(ferma|metti in pausa|sospendi|blocca|stoppa|spegni|disattiva) (il )?trading( automatico)?")),
    ("trading_avvia", re.compile(r"(avvia|riprendi|riattiva|fai ripartire|ricomincia|accendi|attiva) (il )?trading( automatico)?")),
    ("trading_stato", re.compile(r"(come (va|sta andando|sta)|com [eè] andato|aggiornami sul|novit[aà] sul|mostrami|apri|"
                                 r"fammi vedere)? ?(il )?(trading|portafoglio|mio portafoglio)( oggi)?|"
                                 r"come (vanno|stanno andando) (i )?(miei )?(investimenti|soldi)( virtuali)?")),
]
# «apri YouTube», «apri le mail», «aprimi Gmail»: si apre al volo (nel Visore se Morgana è in sottofondo)
SITI = {"youtube": ("YouTube", "https://www.youtube.com"), "google maps": ("Google Maps", "https://www.google.com/maps"),
        "google": ("Google", "https://www.google.com"), "netflix": ("Netflix", "https://www.netflix.com"),
        "twitch": ("Twitch", "https://www.twitch.tv"), "instagram": ("Instagram", "https://www.instagram.com"),
        "facebook": ("Facebook", "https://www.facebook.com"), "amazon": ("Amazon", "https://www.amazon.it"),
        "wikipedia": ("Wikipedia", "https://it.wikipedia.org")}
POSTA = r"g ?mail|outlook|(la )?posta( elettronica)?|(le |la |una )?(mail|email|e mail|mails)|(la )?casella( di posta)?"
APRI_SITO = re.compile(r"(apri|aprimi|apra|mostrami|fammi vedere|vai su|portami su)( il| lo| la| le| l| un| una)?"
                       rf"( sito( di)?)? (?P<cosa>{'|'.join(SITI)}|{POSTA})")
# I pannelli di Morgana stessa: «apri la zona telefono», «apri zona voce». (tipo dell'interfaccia, parole, serve dire
# «zona/pannello…» o «di Morgana» perché la stessa parola può essere un programma di Windows)
PANNELLI = (
    ("telefono_push", r"telefono|cellulare|app del telefono|telefoni collegati", True),
    ("voci", r"voce|voci|riconoscimento (delle )?voci|chi pu[oò] parlarti", True),
    ("agenda", r"agenda|impegni|promemoria|liste|lista( della spesa| delle cose da fare| dei regali)?", False),
    ("sorveglianze", r"sorveglianz[ae]|cose che tieni d ?occhio", False),
    ("sistema", r"stato del (pc|computer)|prestazioni del (pc|computer)", False),
    ("sistema", r"prestazioni|sistema", True),
    ("trading", r"trading|portafoglio( virtuale)?", False),
    ("diario", r"diario", False),
    ("spese", r"spese|budget", False),
    ("concentrazione", r"concentrazione|pomodoro|studio", True),
    ("giochi", r"giochi|partite|allenatore", True),
    ("giochi", r"libreria( (dei |di )?(miei )?giochi)?|miei giochi|giochi (installati|che ho)", False),
    ("scene", r"(mie |tue )?(scene|macro|routine|automazioni del pc)|blocchi", False),
    ("chiavi", r"chiavi|cervelli", False),
    ("app_necessarie", r"app (necessarie|da installare)|programmi da installare", False),
    ("tutorial", r"tutorial|guida( interattiva)?", False),
    ("migliorie", r"migliorie", False),
    ("capacita", r"(tue |nuove )?capacit[aà]( su misura| nuove| imparate)?|(cose|funzioni) (che hai imparato|imparate|nuove|su misura)", False),
    ("impostazioni", r"impostazioni|aspetto|temi|tema|personalizzazione", True),
)
_CONTENITORE = r"(zona|pannello|sezione|schermata|scheda|finestra|parte|pagina|menu)"
_PANNELLO = re.compile(
    r"(apri|aprimi|mostra|mostrami|fammi vedere|vai (a|al|alla|nel|nella|nelle|nei|sul|sulla)|portami (a|al|alla|nel|"
    rf"nella)|entra (in|nel|nella))( (la|il|lo|le|i|l|gli))?(?P<contenitore> {_CONTENITORE})?"
    r"( (del|della|delle|dei|dello|degli|di|delle))?( (la|il|lo|le|i|l|gli))? (?P<cosa>.{3,40}?)"
    # «di Morgana»: pulisci() toglie «morgana», e resta «di» in fondo
    r"(?P<mia> (di morgana|di|tua|tue|tuo|tuoi))?")


def _ci_sono_dispositivi() -> bool:
    try:
        from . import domotica

        return bool(domotica.dispositivi())
    except Exception:  # noqa: BLE001
        return False


def _discord_aperto() -> bool:
    try:
        from . import finestre

        return bool(finestre.di_app("discord"))
    except Exception:  # noqa: BLE001
        return False


def pannello(frase: str) -> tuple[str, str] | None:
    """(tipo del pannello, lista) se la frase chiede di aprire un pannello di Morgana."""
    m = _PANNELLO.fullmatch(frase)
    if not m:
        return None
    cosa = m.group("cosa").strip()
    for tipo, parole, ambigua in PANNELLI:
        trovata = re.fullmatch(rf"({parole})", cosa)
        if trovata and (not ambigua or m.group("contenitore") or m.group("mia")):
            lista = re.search(r"lista (della|delle|dei) (\w+)", cosa)
            return tipo, ({"spesa": "spesa", "cose": "cose da fare", "regali": "regali"}.get(lista.group(2), "")
                          if lista else "")
    return None


# richieste con più passi («apri il blocco note e scrivi ciao»): non vanno al volo (si farebbe solo il primo pezzo)
COMPOSTA = re.compile(r"\b(e|poi|dopo|quindi|e poi) (scrivi|cerca|metti|vai|clicca|apri|digli|dille|manda|fai|chiudi|spostati|cammina|muoviti|mettiti|sposta|"
                      r"incolla|leggi|premi|guarda|controlla|gioca|avvia|entra|accedi|seleziona|copia|salva|carica)")
# «apri Dead by Daylight», «avvia Steam», «giochiamo a Phasmophobia»: al volo solo se il nome è proprio quello di
# un'app o di un gioco installato (altrimenti decide il cervello)
APRI_APP = re.compile(r"((devi|puoi|potresti|riesci a|vorrei|voglio|mi puoi|me) )?"
                      r"(apri|aprire|aprimi|mi apri|apriresti|avvia|avviare|avviami|lancia|fai partire|gioca a|giochiamo a|"
                      r"accend(?:i|imi|ere)(?! (?:(?:il|lo|la|le|l|i|gli|un|una|tutt\w|quella|quel) )*(?:luc|lamp|tv|tele|torcia|comput|pc|morgana|cell|stuf|condiz|risc|pres|venti|radio|music|micro|web|cam|wi|blue|hot|scherm|monitor|modal|forn|tapp|trading|sveglia|fuoco|cald|aria|scald))|"
                      r"voglio giocare a)"
                      r"( il| lo| la| l| un| una| i| gli| le)?( gioco| app| applicazione| programma)?( di)? (?P<cosa>.{2,40})")
# con queste parole quello che segue è un gioco di sicuro; con «avvia» e «lancia» probabilmente (vedi avvia_gioco.py)
GIOCO_DI_CERTO = re.compile(r"\b(gioca a|giochiamo a|giocare a|(il|un|al) (video)?gioco)\b")
VERBO_GIOCO = re.compile(r"(avvia|avviami|lancia|fai partire)\b")
NON_UN_GIOCO = re.compile(r"\b(mi[oae]|miei|tu[oae]|su[oae]|ultim\w+|nuov\w+|file|cartell\w+|document\w+|pagin\w+|sito|foto\w*|video|immagin\w+|post\w*|mail|email|impostazion\w+|"
                          r"menu|chat|messagg\w+|calendario|agenda|lista|not[ae]|appunt\w+|browser|scheda|finestr\w+|programm\w+|app|office|google|microsoft|adobe|con|per|che|quell\w+|quest\w+)\b")
# «apri Steam sul computer», «al PC apri Spotify»: detto dal telefono è il PC, non un'app del cellulare
SUL_PC = re.compile(r"^(?:al|sul|dal|nel) (?:mio )?(?:pc|computer) | (?:al|sul|su|dal|nel|col) (?:mio |tuo |il )?(?:pc|computer|vomputer|compiuter)$")
# «chiudi Discord sul PC»: solo se il nome è quello di un'app installata
CHIUDI_APP = re.compile(r"(chiudi|chiudimi|chiudere|termina)( il| lo| la| l)?( gioco| app| applicazione| programma)?( di)? (?P<cosa>.{2,40})")
# spiegazioni e ricerche chieste in modo chiaro: la scheda parte subito (il cervello che sceglie gli strumenti, se è
# uno dei più deboli, a volte risponde a parole dicendo «nel riquadro trovi...» senza farla, o confonde le domande)
APPROFONDISCI = [
    ("ricerca", re.compile(r"(fammi|fai|faresti|puoi fare|mi fai)( una| un)? (ricerca|approfondimento|ricerche)( approfondit[ao])?"
                           r"( sul web| online| su internet)? (su|sul|sulla|sui|sugli|sulle|sull|riguardo|di|del|della) .+|"
                           r"(cerca|trovami|cercami) (tutto|informazioni|info|notizie)( sul web| online)? "
                           r"(su|sul|sulla|sui|sugli|sulle|sull|riguardo) .+|approfondisci .+")),
    ("confronta", re.compile(r"(confronta|paragona|metti a confronto) .+ (con|e|ed|a) .+|"
                             r"(qual [eè] la |quali sono le |che )?(differenza|differenze) (tra|fra) .+")),
    ("procedimento", re.compile(r"(spiegami|spiegaci|insegnami|mi spieghi|spieghi|puoi spiegarmi) (passo (per|dopo) passo )?"
                                r"come (?!funzion).+|"  # «come funziona» è un concetto da spiegare, non un procedimento
                                r"(dimmi|mostrami|fammi vedere) (passo (per|dopo) passo )?come si .+|"
                                r".+ passo (per|dopo) passo")),
    ("spiega", re.compile(r"(spiegami|spiegaci|mi spieghi|spieghi|puoi spiegarmi|spiega|me lo spieghi|insegnami)"
                          r"( bene| meglio| per bene| in breve| in parole semplici| in modo semplice| facile)? .+")),
]
# domande su Morgana stessa o su ciò che si vede («spiegami cosa hai fatto», «spiegami questo»): le sa solo il cervello
NON_APPROFONDIRE = re.compile(r"\b(hai|ti sei|sei|tuo|tua|tuoi|tue|mi hai|morgana|non funzion|non va|errore|questo|questa|"
                              r"quello|quella|qui|qua|schermo|copiato|file|mail|messaggio)\b")
SEMPLICE = re.compile(r"parole (più )?semplic|in modo (più )?semplice|(più )?facile|come (a|ad) un bambino|terra terra")
ESPERTO = re.compile(r"in modo tecnico|da esperto|tecnicamente|nel dettaglio tecnico|livello avanzato")
# fatti che cambiano nel tempo: allora anche le spiegazioni si basano sulle fonti del web
AGGIORNATO = re.compile(r"oggi|attual|recent|nuov|ultim|prezz|cost[ao]|quanto costa|legge|leggi |normativ|bonus|tass|"
                        r"\b20\d\d\b|quest anno|adesso|ora |elezion|governo|version")
# «spiegamelo in modo più semplice», «fammi un altro esempio»: sulla scheda di prima
SEGUITO = [("semplice", re.compile(r"(spiegamel[oa]|rispiegamel[oa]|spiegal[oa]|rispiegal[oa]|dimmel[oa]|ripetimel[oa])"
                                   r"( di nuovo| meglio)?( in modo| con parole| in parole)? (più )?(semplic[ei]|facile)|"
                                   r"in parole (più )?semplici|(più|piu) semplice( per favore)?|non ho capito( bene)?( la spiegazione)?")),
           ("esempio", re.compile(r"(fammi|fai|dammi|mi fai)( un| ancora un)? (altro )?esempio( pratico| concreto)?|"
                                  r"(un )?altro esempio( pratico| concreto)?"))]
# l'allenatore di partite (ogni videogioco): «guarda la partita», «analizza la partita», «mostrami l'analisi»
PARTITA = [
    ("avvia", re.compile(r"(guarda|guardami|segui|seguimi|osserva|osservami|registra|tieni d occhio)( la| questa| la mia| una)? "
                         r"(partita|giocata)( a .+)?|guardami (giocare|mentre gioco)( a .+)?|"
                         r"(inizia|comincia) a guardare( la partita| il gioco| mentre gioco)?|"
                         r"fammi da (allenatore|coach)( in questa partita| mentre gioco)?")),
    ("annulla", re.compile(r"(smetti di guardare|basta guardare)( la partita)? senza (analisi|analizzare)|"
                           r"annulla( l)? (analisi|partita)|non (analizzare|guardare più)( la partita)?|lascia perdere la partita")),
    ("analizza", re.compile(r"(analizza|commenta|valuta|giudica)( la| questa| la mia| l ultima)? (partita|giocata)( di prima)?|"
                            r"com [eè] andata( la| questa| la mia)? (partita|giocata)|(ho finito|finito)( la)? partita|"
                            r"partita finita|(basta|smetti di) guardare( la partita)?")),
    ("mostra", re.compile(r"(mostrami|fammi vedere|apri|riapri|rivediamo|fammi rivedere)( l| la| il)? (analisi|resoconto)"
                          r"( della| dell)?( ultima)?( partita)?")),
]
# i giochi: cosa giocare, il riquadro sopra il gioco, i consigli da sola, gli appunti sulla partita, l'ultima registrazione
GIOCHI = [
    ("gioco_proponi", re.compile(r"(a )?(che|cosa|quale)( gioco| videogioco)? (gioco|giochiamo|posso giocare|potrei giocare|mi consigli di giocare|"
                                 r"mi fai giocare)( adesso| ora| oggi| stasera)?|(consigliami|proponimi|scegli(mi)?|scegli tu)( un| a che| a quale)? "
                                 r"(gioco|videogioco)( da fare| a cui giocare| tra i miei)?( adesso| stasera)?|(che|quale) (gioco|videogioco) mi consigli( stasera)?")),
    ("gioco_togli", re.compile(r"(togli|leva|nascondi|chiudi)( via)? (il |la |quel |questo |quella )?(consiglio|riquadro|scheda|scritta)"
                               r"( sopra il gioco| dal gioco| dallo schermo| in alto)?")),
    ("gioco_attenta_si", re.compile(r"(attiva|accendi|metti)( la)? modalit[aà] (sempre )?attenta|(stai|resta|rimani) (sempre )?attenta (mentre gioco|al gioco|alla partita)|"
                                    r"(aiutami|dammi (dei )?consigli|consigliami|suggeriscimi)( da sola| tu)? mentre gioco")),
    ("gioco_attenta_no", re.compile(r"(disattiva|spegni|togli)( la)? modalit[aà] (sempre )?attenta|"
                                    r"(basta|smetti di darmi|non darmi( piu| più)?|niente)( dei)? (consigli|suggerimenti)( da sola)?( mentre gioco| sul gioco)?")),
    ("gioco_voce_no", re.compile(r"(mentre gioco|quando gioco|nei giochi) (rispondi|scrivi|parla)(mi)? (solo )?(scritto|per iscritto|senza parlare|senza voce|in silenzio)|"
                                 r"(rispondimi|scrivimi) (solo )?(scritto|senza voce|senza parlare) (mentre|quando) gioco")),
    ("gioco_voce_si", re.compile(r"(mentre gioco|quando gioco|nei giochi) (rispondi|parla)(mi)? (anche )?(a voce|ad alta voce)|"
                                 r"(rispondimi|parlami) (anche )?a voce (mentre|quando) gioco")),
    ("regia_apri", re.compile(r"(apri|aprimi|mostra(mi)?|avvia|voglio|andiamo (in|nella|alla))( la| il| lo| l)? ?(sala (di|del) montaggio|(editor|studio|programma)( di| dei| per i| per il| del)? ?(video|montaggio)|montaggio( video)?|video ?editor)|"
                              r"(voglio |vorrei |fammi )?(montare|modificare|tagliare|editare) (un|il|dei|i miei) video")),
    ("clip", re.compile(r"(?P<v>trova(mi)?|apri(mi)?|mostra(mi)?|fammi (vedere|rivedere)|dov ?[eè]|dove sta|rivediamo|monta(mi)?)( la| l| le)?( mia| mie)?( ultim[ae])? "
                        r"(clip|registrazion[ei]|cattura)( che ho (fatto|registrato))?( (di|a|su) (?P<gioco>.+))?")),
]
GIOCO_NOTA = re.compile(r"(segna(ti)?|annota(ti)?|ricorda(ti)?|appunta(ti)?)( nel quaderno| per questo gioco| nel gioco)?( che)? (?P<nota>.{4,140})")
# il pulsante «🔊 Leggimela» della scheda (e a voce: «leggimi la spiegazione»)
LEGGI_SCHEDA = re.compile(r"(leggimi|leggi|leggila|leggimela|rileggimi)( pure)?( ad alta voce)?( la| l| tutta la)? "
                          r"(scheda|spiegazione|ricerca|analisi)( completa| di prima| ad alta voce)?|leggimela( tutta)?")
# solo dall'app sul telefono: «chiama papà», «portami al Duomo a piedi» diventano un pulsante che apre l'app del cellulare
TEL_CHIAMA = re.compile(r"(chiama|telefona a|fai una telefonata a|fammi chiamare)( il| lo| la| l| mio| mia| il mio| la mia)? "
                        r"(?P<chi>[a-zàèéìòù ]{2,30})")
TEL_NAVIGA = re.compile(r"(portami|accompagnami|guidami|naviga|avvia il navigatore|navigatore|fammi strada)( fino)?"
                        r"( a| al| alla| allo| all| ai| agli| alle| in| verso| per)? (?P<dove>.+?)"
                        r"(?P<mezzo> a piedi| in bici| in bicicletta| in macchina| in auto| con i mezzi| in autobus| in treno)?")
# «scrivi a papà su WhatsApp che arrivo tra 10 minuti», «manda un sms alla mamma: compra il pane» (sul testo originale,
# con maiuscole e punteggiatura: il messaggio resta quello dell'utente)
TEL_SCRIVI = re.compile(
    r"^(?:(?:ehi|hey|ok)\W+)?(?:morgan\w*\W+)?(?:per favore\W+)?"
    r"(?:manda|mandagli|mandale|invia|scrivi|scrivigli|scrivile|di|dì|di'|dici|digli|dille)\s+"
    r"(?:(?:un|il)\s+)?(?P<tipo>messaggio|messaggino|sms|whatsapp)?\s*(?:(?:su|con|via|per)\s+(?P<app>whatsapp|sms)\s+)?"
    r"(?:(?:a|al|alla|allo|ai|alle|agli)\s+|all['’]\s*)(?P<chi>[^\s:,]+(?:\s+[^\s:,]+){0,2}?)\s*"
    r"(?:(?:su|con|via|per)\s+(?P<app2>whatsapp|sms)\s*)?"
    r"(?:[:,]\s*|\s+(?:che|dicendo che|dicendogli che|dicendole che|con scritto)\s+)(?P<testo>\S.*)$", re.I | re.S)
MEZZI = {"piedi": "piedi", "bici": "bici", "bicicletta": "bici", "macchina": "auto", "auto": "auto", "mezzi": "mezzi",
         "autobus": "mezzi", "treno": "mezzi"}
# concentrazione: «devo studiare per un'ora», «modalità concentrazione 50 minuti», «basta concentrazione»
DURATA = r"((\d+|[a-z]+) (minuti|ore|ora)( e mezz[ao])?|mezz ora|un quarto d ora)"
CONC_AVVIA = re.compile(rf"((attiva|avvia|inizia|metti|fai partire|parti con|accendi)( la| il)? )?(modalit[aà] )?"
                        rf"(concentrazione|focus)( (di|per|da) {DURATA})?|"
                        rf"(attiva|avvia|inizia|fai partire|parti con)( il)? (metodo )?pomodoro( (di|per|da) {DURATA})?|"
                        rf"(devo|voglio|vado a|sto per) (studiare|lavorare|concentrarmi|fare i compiti|ripassare)"
                        rf"( .+)? (per )?{DURATA}")
CONC_FERMA = re.compile(r"(ferma|basta|stop|fine|termina|chiudi|interrompi|esci dalla|disattiva|spegni)( la| il)?"
                        r"( modalit[aà])? (concentrazione|focus|pomodoro)|ho finito di (studiare|lavorare)")
CONC_STATO = re.compile(r"quanto manca( alla pausa| alla fine( della pausa)?| per la pausa)?|"
                        r"(come|a che punto) (va|sta andando|sono con) (la concentrazione|lo studio)")
CONC_COMPITO = re.compile(r"(studiare|lavorare|ripassare|concentrarmi su|fare i compiti di) (?P<compito>(?!per )\S.*?)"
                          rf" (per )?{DURATA}")
# diario: «scrivi nel diario che oggi ho vinto la partita», «caro diario, ...» (anche frasi lunghe)
DIARIO_SCRIVI = re.compile(r"((scrivi|annota|aggiungi|segna|metti|salva)( pure)? (nel|sul|al) (mio )?diario|caro diario) .+")
DIARIO_TESTO = re.compile(r"(?:caro diario[\s,:]*|(?:scrivi|annota|aggiungi|segna|metti|salva)(?:\s+pure)?\s+(?:nel|sul|al)"
                          r"\s+(?:mio\s+)?diario(?:\s+di\s+oggi)?[\s,:]*(?:che\s+)?)(?P<testo>.+)", re.I | re.S)
# durante una lettura ad alta voce, una ricetta o un quiz queste frasi comandano loro (anche «avanti», «pausa»...)
LETTURA = [("pausa", r"(metti in )?pausa|aspetta( un attimo)?|fermati|ferma( la lettura)?|stop|zitta|un attimo|ferma tutto"),
           ("basta", r"basta( leggere| così| con la lettura)?|smetti( di leggere)?|chiudi la lettura|fine lettura|"
                     r"non leggere più"),
           ("continua", r"continua( a leggere)?|vai avanti( a leggere)?|riprendi( a leggere| la lettura)?|prosegui|"
                        r"leggi ancora|ricomincia a leggere"),
           ("salta", r"salta( questo pezzo| questo paragrafo| avanti)?|(vai al |passa al )?prossimo paragrafo"),
           ("indietro", r"(torna|vai) indietro|ripeti( questo pezzo| il paragrafo)?|rileggi( questo)?|"
                        r"paragrafo precedente")]
CUCINA = [("avanti", r"(prossimo|primo|il prossimo|il primo) passo|(vai |passa )?avanti|e poi|e adesso|poi|fatto|"
                     r"ok fatto|ho fatto|next|continua|vai|procedi|passo successivo|cosa devo fare( adesso| ora)?"),
          ("indietro", r"(torna |vai )?indietro|passo (precedente|prima)|torna al passo prima"),
          ("ripeti", r"ripeti( il passo| per favore)?|come( hai detto)?|non ho capito|cosa hai detto"),
          ("ingredienti", r"(gli |quali )?ingredienti|cosa mi serve|cosa serve|dimmi gli ingredienti"),
          ("basta", r"basta( cucinare)?|fine ricetta|chiudi la ricetta|ho finito( di cucinare)?|smetti di cucinare")]
QUIZ = [("salta", r"salta|passo|non lo so|non (me lo |la )?ricordo|boh|la prossima|prossima domanda"),
        ("ripeti", r"ripeti( la domanda)?|puoi ripetere|come( hai detto)?|non ho capito( la domanda)?"),
        ("basta", r"basta( quiz| così| con le domande)?|fine( del)? quiz|stop quiz|smettiamo|ferma il quiz"),
        ("punteggio", r"come (sto andando|vado)|(quanti|che) punt\w*|punteggio")]
_MODI = {nome: [(azione, re.compile(espr)) for azione, espr in elenco]
         for nome, elenco in (("lettura", LETTURA), ("cucina", CUCINA), ("quiz", QUIZ))}
# «le richieste mandamele sul telefono», «le domande falle solo sul PC», «non mandarmi le domande sul telefono»
DOMANDE_DOVE = re.compile(r"(?P<non>non )?(?:(?:manda|mandami|fammi|chiedimi|mandarmi|farmi) )?(?:tutte )?(?:le |tutte le )?(?:richieste|domande|approvazioni|conferme|richieste e le approvazioni)"
                          r"(?: (?:mandamele|fammele|mandale|falle|chiedimele|le voglio))? (?:anche )?(?P<solo>solo )?(?:sul|al|dal) (?:telefono|cellulare|(?P<pc>pc|computer))")
COME_STA_PC = re.compile(r"(?:(?:mi )?(?:dici|dimmi|fammi sapere) )?(?:come (?:sta|va|se la passa) (?:il |questo |tuo |mio )*(?:pc|computer)(?: oggi| ora)?"
                         r"|(?:il )?(?:mio )?(?:pc|computer) (?:sta|va) bene|(?:lo )?stato del (?:pc|computer)|va tutto bene (?:sul|al|col) (?:pc|computer))")
QUALE_MONITOR = re.compile(r" (?:del|dello|sul) (?P<n>\d|primo|secondo|terzo)[oa°]? (?:monitor|schermo)| (?:del |dello )?(?:monitor|schermo) (?P<n2>\d|uno|due|tre)$")
MOSTRA_SCHERMO = re.compile(r"(?:(?:fa)?(?:mmi|i) vedere|mostra(?:mi)?|manda(?:mi)?|invia(?:mi)?|fai|dammi)(?: una| un| uno| la)?(?: foto| screenshot| schermata| screen| immagine)?"
                            r"(?: dello| del| lo)? (?:schermo|monitor|screenshot|screen|desktop)(?: del (?:pc|computer))?(?: adesso| sul telefono| qui)?")
# questi agiscono sui dati: solo con la trascrizione precisa e sapendo chi parla (non dal primo ascolto)
CON_CHI_PARLA = {"meteo", "so_fare", "come_sta_pc", "mostra_schermo", "pc_spegni", "gioco_proponi", "gioco_togli", "gioco_attenta_si", "gioco_attenta_no", "gioco_voce_si", "gioco_voce_no", "gioco_nota",
                 "clip", "carattere", "crescita", "domande", "domande_si", "domande_no", "ricorda_luogo", "guida_si", "guida_no", "settimana", "mese","telefono_appunti", "novita", "scena", "apri_sito", "spesa", "diario_scrivi", "concentrazione_avvia", "concentrazione_ferma",
                 "concentrazione_stato", "tel_chiama", "tel_naviga", "tel_scrivi", "apri_app", "apri_e_cammina", "scheda_leggi",
                 "approfondisci_ricerca", "approfondisci_confronta", "approfondisci_procedimento",
                 "approfondisci_spiega", "seguito_semplice", "seguito_esempio", "partita_avvia", "partita_annulla",
                 "partita_analizza", "partita_mostra", "finestra_riduci", "finestra_ingrandisci", "finestra_misura", "finestra_chiudi", "schermo_intero", "schermo_intero_no", "mani_finestre", "mani_modella", "mani_modello", "mani_ferma",
                 "finestra_desktop", "finestra_rimetti", "finestra_meta", "finestra_davanti", "finestra_angolo", "mani_indica",
                 "interprete", "discord_canale", *(f"discord_{c}" for c in ("entra", "elenca", "esci", "dove", "muto", "smuta", "sordo", "sente", "server", "scelgo")), "domotica", "casa_voce", "casa_regola", "chiudi_app", "mappa_vai", "quando_impegno", "chiamami_ora", "arrivi_chi", "arrivi_leggi",
                 "chiama_se", "non_chiamare_se", "chiamate_mai", "chiamate_urgenze", "chiamate_quando", "scadenze_elenco",
                 "scadenza_fatta", "promemoria_fatto",
                 "rispondi_ultimo", "riattacca_telefono"}  # interprete: la lingua si capisce meglio dalla trascrizione precisa
ARTICOLI = {"il", "lo", "la", "i", "gli", "le", "l", "un", "uno", "una", "del", "dello", "della", "dei", "degli", "delle",
            "dell", "po", "di", "anche"}
NUMERI = {"un": 1, "uno": 1, "una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8,
          "nove": 9, "dieci": 10, "dodici": 12, "quindici": 15, "venti": 20, "venticinque": 25, "trenta": 30,
          "quaranta": 40, "quarantacinque": 45, "cinquanta": 50, "sessanta": 60, "novanta": 90}
# dopo questi la musica torna su subito (la conversazione con Morgana è già finita)
MUSICALI = {"play", "pausa", "avanti", "indietro", "volume_su", "volume_giu", "volume", "muto", "voce", "cosa_suona"}
GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre"]


# I gesti dell'ologramma: «girati», «fai un inchino»… (al volo, senza il cervello). Solo frasi brevi e intere: «salta»
# da solo non c'è (vuol dire anche «salta questa canzone»), e nemmeno «fermati» (ferma la voce)
_PER = r"(puoi |potresti |riesci a |mi |me )?"
_FINE = r"( per favore| per me| un po| un attimo| dai| su)?"
_FAI_LA = r"(?:(?:fai|fammi|fare|fa|mostrami|fammi vedere) (?:(?:la|una|un|l|lo) )?(?:faccia|espressione|faccina|smorfia|viso|aria) (?:da |di |piu |più |un po |molto )?(?:%s)|(?:fai|fare|fammi|diventa) (?:finta di essere |vedere come sei quando sei )?(?:(?:la|l|una|un po|un po la) )?(?:%s))"
_FACCE_NUOVE = {
    "contenta": "contenta|serena",
    "entusiasta": "entusiasta|gasata|eccitata|emozionatissima",
    "festosa": "festosa",
    "golosa": "golosa|affamata",
    "orgogliosa": "orgogliosa|fiera|superba",
    "determinata": "determinata|decisa|agguerrita|convinta",
    "sollevata": "sollevata",
    "innamorata": "innamorata",
    "timida": "timida|vergognosa",
    "commossa": "commossa",
    "supplica": "supplichevole|implorante",
    "sognante": "sognante|sognatrice|trasognata",
    "furba": "furba|maliziosa|scaltra|volpina",
    "birichina": "birichina|dispettosa|monella|pestifera",
    "gattina": "gattina|gatta",
    "curiosa": "curiosa",
    "scettica": "scettica|dubbiosa|diffidente",
    "concentrata": "concentrata|seria",
    "furiosa": "furiosa|incazzata|furibonda|infuriata|inferocita",
    "offesa": "offesa|imbronciata",
    "annoiata": "annoiata|scocciata|svogliata",
    "disgustata": "disgustata|schifata|nauseata",
    "delusa": "delusa",
    "preoccupata": "preoccupata|ansiosa|agitata",
    "piange": "disperata",
    "spaventata": "spaventata|impaurita|terrorizzata",
    "scioccata": "scioccata|sconvolta|sbalordita|shockata",
    "stordita": "stordita|rintronata|rincoglionita",
    "infreddolita": "infreddolita|congelata",
    "accaldata": "accaldata|sudata",
}
_ALTRI_MODI = {   # senza dire «faccia»
    "risata": r"ridi|ridere|scoppia a ridere|fatti una risata|(fai|fammi) una (bella )?risata|ridi a crepapelle|fammi sentire come ridi",
    "bacio": r"(mandami|dammi|fammi|lanciami) (un bacio|un bacetto|un bacino|i baci|dei baci)",
    "innamorata": r"(fai|fammi) (gli occhi a (cuore|cuoricino|cuoricini)|gli occhi dolci)|innamorati",
    "supplica": r"(fai|fammi) (gli occhioni|gli occhi da cucciolo|la faccia da cucciolo|gli occhi dolci da cucciolo)|supplicami|implorami|pregami",
    "birichina": r"(fai|fammi|fare) (la |una )?linguacci?a|(tira|tirami|tirare) fuori la lingua|tirami la lingua",
    "gattina": r"(fai|fammi) (il |la |un )?(gatto|gattino|micio|micia|miao)|fai come un gatto|miagola",
    "scettica": r"alza (un|il) sopracciglio|(fai|fammi) la faccia di chi non ci crede",
    "sbadiglio": r"(fai|fammi) uno sbadiglio|sbadiglia",
    "piange": r"piangi|piangere|(fai finta di|mettiti a) piangere|scoppia a piangere",
    "commossa": r"commuoviti|(fai|fammi) gli occhi lucidi",
    "offesa": r"offenditi|(fai|tieni|metti) il (broncio|muso)|gonfia le guance",
    "furiosa": r"infuriati|incazzati|vai su tutte le furie",
    "spaventata": r"spaventati|(fai finta di )?avere paura|abbi paura",
    "infreddolita": r"(fai|fammi) (la faccia di |vedere come sei quando )?(chi )?(ha |hai )(tanto )?freddo|trema|tremare",
    "accaldata": r"(fai|fammi) (la faccia di |vedere come sei quando )?(chi )?(ha |hai )(tanto )?caldo",
    "stordita": r"(fai|fammi) gli occhi a spirale|(fai|fammi) vedere le stelle",
    "idea": r"(fai|fammi) la faccia di chi ha un idea|fatti venire un idea",
    "sognante": r"sogna a occhi aperti",
    "festosa": r"(tira|lancia|butta) i coriandoli|coriandoli",
    "conserte": r"incrocia(re)? le braccia|(stai|mettiti) (a|con le) braccia (conserte|incrociate)|braccia (conserte|incrociate)",
    "pensosa": r"(fai|fammi) la (faccia )?(pensosa|pensierosa|pensatrice)|mettiti a pensare|(metti|mettiti) (il|un) dito sulla guancia|(metti|mettiti|portati) (la|una) mano (al|sul|sotto il) mento|mano (al|sul) mento",
    "fianchi": r"(metti|mettiti|stai|stammi|appoggia) ?(con )?(le |le tue )?mani (sui|ai|sopra i|nei) fianchi|(le )?mani (sui|ai) fianchi|(metti|mettiti) (le )?mani in vita",
    "pollice": r"(fai|fammi|alza|alzami|dammi|mostrami) (il |un )?(tuo )?pollice( (in su|in alto|all insu|alzato|su))?|pollice (in su|in alto|all insu|alzato)|(fai|fammi) (il )?(segno|gesto|segnale) (di |del |dell )?(ok|okay|pollice( in su| alzato)?|approvazione|va bene)|(fai|fammi) (il )?segno( di| dell)?",
    "cuore_mani": r"(fai|fammi|mandami|mostrami|dammi) (un |il )?(bel )?(cuore|cuoricino) (con (le |la |le tue )?(mani|dita|mano)|a mano)|(fai|fammi) (un |il )(bel )?(cuore|cuoricino)|(un |il )?(cuore|cuoricino) con le (mani|dita)",
    "guance": r"(metti|mettiti|tieni|portati) (le |tutte e due le )?mani (sulle|alle|sulla|nelle) (guance|guancia|faccia)|(metti|mettiti) (le )?mani sul (viso|volto)|(le )?mani sulle guance|(prenditi|tieniti) (il viso|la faccia|il volto) (tra|fra) le mani",
    "guancia": r"(metti|mettiti|tieni|portati) (la|una) mano (sulla|alla) (guancia|faccia)|(metti|mettiti) (la|una) mano sul (viso|volto)|(appoggia|poggia) (il viso|la faccia|la guancia|la testa) (a una|su una|sulla|alla|sopra la) mano|(una )?mano sulla guancia",
    "presenta": r"(fai|fammi) (il gesto|il segno|la mossa) (di |per )?(chi |quando )?(presenta|presenti|presentare|una presentazione)( qualcosa)?|(fai|fammi vedere) come presenti( qualcosa)?|(fai|fammi) come (per|se dovessi|quando devi) presentare( qualcosa)?|(fai|fammi) la presentatrice|(apri|allarga) (la|una) mano (di lato|a lato)",
    "zitta": r"(fai|fammi) (il )?(segno|gesto) (di|del|dello) (silenzio|stare zitt[ioa]|shh?)|(metti|mettiti) (il|un) dito (sulle labbra|sulla bocca|davanti alla bocca)|fai shh?",
    "posa": r"mettiti in posa|(fai|fammi) una (bella )?posa|posa per (me|una foto|la foto)|in posa",
    "batte": r"batti (il|un) piede|picchietta (il|con il|col) piede",
    "punte": r"(mettiti|alzati|stai) (in|sulla|sulle) (punta|punte) (di|dei) piedi|(mettiti|alzati|stai) sulle punte|in punta di piedi",
    "dondola": r"dondolati|dondola|(fai|fammi) (il dondolo|un dondolio)",
}
GESTI = [(nome, re.compile(_PER + "(?:" + espr + ")" + _FINE)) for nome, espr in [*((n, "|".join(x for x in (_FAI_LA % ((_FACCE_NUOVE[n],) * 2) if n in _FACCE_NUOVE else "", _ALTRI_MODI.get(n)) if x))
                                                                                  for n in {**_FACCE_NUOVE, **_ALTRI_MODI}),
    # («me» in fondo alla frase lo toglie pulisci: «girati verso di me» arriva come «girati verso di»)
    ("voltati", r"(girati|voltati|gira ti) (verso di( me)?|verso me|di nuovo|ancora|qui|da questa parte)|guardami|"
                r"torna a guardarmi|girati e guardami|rigirati"),
    ("girati", r"girati|voltati|gira ti|girarti|voltarti|fai dietro front|dammi le spalle|(mostrami|fammi vedere) "
               r"(la schiena|le spalle|come sei (da|di) dietro)|(girati|voltati) (di spalle|di schiena|dall altra parte)"),
    ("giro", r"(fai|fammi|fare) (un|una) (giro|giravolta|piroetta)( su te stessa)?|gira su te stessa|giravolta|piroetta"),
    ("sgranchisciti", r"sgranchisciti|sgranchirti|sgranchiti|stiracchiati|stiracchiarti|stirati|stirarti|"
                      r"(fai|fammi|fare) (una )?(stiracchiata|sgranchita)|sgranchisci (le gambe|la schiena|il collo)"),
    ("spalle", r"alza le spalle|(fai|fammi) spallucce|spallucce"),
    ("annuisci", r"annuisci|fai (di )?s[iì] con la testa"),
    ("no", r"fai (di )?no con la testa|scuoti la testa"),
    ("inchino", r"un inchino|inchino|(fai|fammi|fare) (un )?inchino|inchinati"),
    ("salta", r"(fai|fammi|fare) un (salto|saltino|saltello)|saltella|salta in alto"),
    ("balla", r"balla|ballare|fai un balletto|mettiti a ballare|fammi vedere come balli|danza"),
    ("inclina", r"inclina la testa|piega la testa"),
    ("destra", r"(girati|guarda|voltati) (a|verso) destra"),
    ("sinistra", r"(girati|guarda|voltati) (a|verso) sinistra"),
    ("occhiolino", r"(un |l )?occhiolino|(fai|fammi|fare) (l |un )?occhiolino"),
    ("avvicinati", r"avvicinati|vieni (più )?vicino|fatti più vicina"),
    ("allontanati", r"allontanati|vai più (indietro|lontano)|fatti più in là|indietreggia"),
    ("sparisci", r"sparisci|scompari|diventa invisibile"),
    ("riappari", r"riappari|ricompari|torna visibile"),
    ("mano_destra", r"alza (il |il tuo )?braccio destro|alza la (tua )?(mano )?destra|salutami con la (mano )?destra"),
    ("mano_sinistra", r"alza (il |il tuo )?braccio sinistro|alza la (tua )?(mano )?sinistra|salutami con la (mano )?sinistra"),
    ("saluta", r"salutami|saluta(ci)?( con la mano)?( (tutti|la chat|il pubblico|chi (ci )?guarda))?|(fai|fammi) un (bel )?saluto( con la mano)?|fammi ciao|fai ciao( con la mano)?|alza (il|un) braccio|alza (la|una) mano"),
    ("esulta", r"esulta|esultare|festeggia|fai festa|alza (le|tutte e due le) (braccia|mani)|(braccia|mani) (in alto|al cielo)|fammi vedere come esulti"),
    ("felice", r"sorridi|(fai|fammi) un (bel )?sorriso|(fai|fammi) la faccia (felice|allegra)|fai la felice"),
    ("affetto", r"(mandami|dammi|fammi) (un cuore|un cuoricino|i cuori|dei cuori)|(fai|fammi) la faccia (dolce|affettuosa)"),
    ("arrabbiata", r"arrabbiati|(fai|fammi) la faccia (arrabbiata|cattiva)|fai l arrabbiata"),
    ("assonnata", r"(fai|fammi) la faccia (assonnata|stanca)|addormentati|fai la nanna|fai finta di dormire"),
    ("sorpresa", r"(fai|fammi) la faccia (sorpresa|stupita)|fai la sorpresa"),
    ("triste", r"(fai|fammi) la faccia triste|fai la triste"),
    ("imbarazzata", r"arrossisci|(fai|fammi) la faccia imbarazzata|fai l imbarazzata"),
    ("confusa", r"(fai|fammi) la faccia (confusa|perplessa)|fai la confusa"),
    ("vittoria", r"(fai|fammi) (il segno (della|di)|la) (vittoria|v)|(fai|fammi) la v con le dita"),
    ("indica", r"alza (il|un) dito|alza l indice"),
    ("intera", r"(fai|fammi|fa) vedere (il )?tuo (nuovo )?(modello|corpo|aspetto)( nuovo| completo| intero)*( in piedi)?|mostrami (il )?tuo (nuovo )?(modello|corpo|aspetto)( nuovo| completo| intero)*( in piedi)?|(fatti vedere|mostrati|fammiti vedere) (tutta |a figura )?intera|(fatti vedere|mostrati) tutta|figura intera|mettiti in piedi"),
    ("viso", r"(fammi vedere|mostrami) (il (tuo )?viso|la (tua )?faccia)( da vicino)?|primo piano"),
    ("mezzo", r"(torna |mettiti |fatti vedere |mostrati )?a mezzo busto|mezzo busto"),
]]


# la figura piccola seduta sulla barra delle app: «spostati a destra», «vai al centro», «tutto a sinistra»;
# «fatti più grande», «rimpicciolisciti»
_HUD_VERBO = re.compile(r"\b(spostati|sposta ti|spostarti|sposta|vai|andare|vieni|venire|torna|tornare|cammina|camminare|"
                        r"muoviti|muoverti|corri|passa|mettiti|metterti|"
                        r"siediti|trasferisciti|scorri|scivola)\b")
_HUD_DOVE = re.compile(r"\b(destra|sinistra|centro|mezzo)\b")
_HUD_FINO = re.compile(r"\b(tutto|tutta|fino in fondo|in fondo|angolo|angoletto|estremo|bordo)\b")
_HUD_ALTRO = re.compile(r"\b(apri|chiudi|cerca|scrivi|manda|leggi|metti|guarda|girati|voltati)\b")  # più richieste: cervello
_HUD_OGGETTO = re.compile(r"\b(finestra|app|applicazione|programma|file|cartella|icona|mouse|cursore|scheda|pagina)\b")


def hud_dove(frase: str) -> str | None:
    """«spostati leggermente a destra», «sposta la HUD tutta quanta a destra», «vai nell'angolo a sinistra», «vieni al
    centro»: la figura sulla barra cammina. Torna destra / sinistra / centro / tutto_destra / tutto_sinistra (None se
    la frase non è questo). Una finestra da spostare o una frase con altre richieste la decide il cervello."""
    if len(frase.split()) > 12 or not _HUD_VERBO.search(frase) or _HUD_ALTRO.search(frase):
        return None
    if _HUD_OGGETTO.search(frase) and not re.search(r"\b(hud|hood|ud|aud|figura|te stessa)\b", frase):
        return None
    m = _HUD_DOVE.search(frase)
    if not m:
        return None
    dove = "centro" if m.group(1) in ("centro", "mezzo") else m.group(1)
    return f"tutto_{dove}" if dove != "centro" and _HUD_FINO.search(frase) else dove

HUD_GRANDEZZA = re.compile(_PER + r"((fatti|diventa)( un po)? (più|piu) (?P<verso>grande|grossa|piccola|piccolina)|"
                           r"(?P<verbo>ingrandisciti|rimpicciolisciti|rimpiccolisciti|cresci|rimpicciolisci ti))" + _FINE)
# «siediti sulla finestra», «sali sulla finestra di Discord»; «torna sulla barra», «scendi dalla finestra»
HUD_SIEDITI = re.compile(_PER + r"(siediti|siedi|sali|mettiti( seduta)?|metterti( seduta)?|sederti|salire|salta|accomodati|arrampicati) "
                         r"(su|sulla|sopra|in cima)( a| alla| la| questa| quella)* ?finestra( aperta| davanti)?"
                         r"( (di|del|della|dello) (?P<app>[\w .+-]{2,30}?))?" + _FINE)
_VUOLE = r"(puoi |potresti |riesci a |vorrei che |voglio che |mi piacerebbe che |fammi vedere come |mi |me |adesso |ora |dai |allora )*"
_BARRA = r"( (sulla|sopra la|sul bordo della|sull orlo della|sul bordo di|in cima alla|nella|alla) barra( delle app| delle applicazioni| delle icone| di windows| in basso| qui sotto| giu| giù)*)"
_SIEDI = r"(siediti|siedi|sederti|sedersi|ti siedi|ti sieda|ti segga|ti sedessi|(mettiti|metterti|ti metti|stai|stare|resta|restare|rimani) (seduta|a sedere)|accomodati|vai a (sederti|sedere))"
_PICCOLA = r"((diventa|diventare|diventi|diventassi|fatti|farti|ti fai|torna|tornare|rimpicciolisciti|rimpicciolirti)( un po| tutta)?( piccola| piccolina| piccina| mini| minuscola)*)"
# «diventa piccola e siediti sulla barra delle app», «siediti», «fatti piccolina»: seduta sul bordo, le gambe a penzoloni
HUD_SEDUTA = re.compile(_VUOLE + "(" + _PICCOLA + r"( e poi | e | poi )(ti )?(" + _SIEDI + "|vai|mettiti|vieni|stai|resta)" + _BARRA + "?|" + _SIEDI + r"( qui| li| lì| la| là| giu| giù| comoda)*" + _BARRA + "?( piccola| piccolina)?|"
                        r"(diventa|fatti|torna) (piccola|piccolina|piccina|mini|minuscola)" + _BARRA + "?)" + _FINE)
# «alzati», «mettiti in piedi sulla barra», «diventa piccola e stai in piedi»: piccola, a figura intera, in piedi sul bordo
_IN_PIEDI = r"((alzati|alzarti|ti alzi|ti alzassi|tirati su|tirarti su)( un po| un attimo| un momento)?( in piedi)?|(torna|tornare|rimettiti|mettiti|metterti|ti metti|stai|stare|resta|restare|rimani|vieni) (un po )?in piedi)"
HUD_ALZATI = re.compile(_VUOLE + "((" + _PICCOLA + r"( e poi | e | poi | ma )(ti )?)?" + _IN_PIEDI + r"( qui| li| lì| dalla barra| da li| da lì)?" + _BARRA + "?( piccola| piccolina)?|(in piedi|a figura intera)" + _BARRA + "|"
                        r"non (stare|restare) (piu |più )?seduta|(smettila|smetti|basta) (di )?stare seduta)" + _FINE)
# «torna grande»: a mezzo busto dietro la barra, come prima
HUD_GRANDE = re.compile(_VUOLE + r"((torna|tornare|ridiventa|diventa|diventare|rifatti) (grande|a mezzo busto|affacciata)( come prima)?" + _BARRA + "?|(torna|tornare|affacciati|affacciarti|mettiti) (da )?dietro (la|alla) barra( delle app| delle applicazioni)?|"
                        r"affacciati( di nuovo)?( dalla barra( delle app| delle applicazioni)?)?|non (stare|restare) (piu |più )?(cosi |così )?(piccola|piccolina)|(smettila|smetti|basta) (di )?stare (cosi |così )?piccola)" + _FINE)
# «alzati quando vuoi», «puoi alzarti da sola»: da seduta ogni tanto si sgranchisce; «non alzarti da sola» e resta lì
HUD_LIBERA = re.compile(r"((se vuoi|quando vuoi|se ti va|quando ti va) (puoi )?(alzati|alzarti|sgranchirti|sgranchisciti|muoverti)( pure)?( da sola)?|"
                        r"(puoi |potresti )?(alzati|alzarti|sgranchirti|sgranchisciti|muoverti)( pure)?(( da sola)?( (quando|se|ogni volta che) (vuoi|ti va|ti pare|ne hai voglia|te la senti))| da sola| ogni tanto)( da sola)?)" + _FINE)
HUD_NON_LIBERA = re.compile(_PER + r"((non|smettila di|smetti di|basta) (alzarti|ti alzare|alzare|ti alzi)( mai)?( piu| più)?( da sola)?( mai)?( piu| più)?|(resta|rimani|stai) (sempre |ferma e )seduta" + _BARRA + "?)" + _FINE)
# «apri la mini chat», «voglio scriverti»: il riquadro per scriverle, sopra di lei
_MINI = r"(mini ?chat|chat (piccola|piccolina|mini|veloce|sopra di te)|(piccola|finestrella della) chat)"
HUD_CHAT = re.compile(_PER + r"((apri|aprimi|aprire|mostra|mostrami|fammi (vedere|usare)|voglio|vorrei|dammi|riapri|mettimi|metti) (la |una |la tua )?" + _MINI + r"|(vorrei|voglio|posso|devo|fammi|preferisco) scriverti( qui| da qui| qualcosa| una cosa)?)" + _FINE)
HUD_CHAT_VIA = re.compile(_PER + r"(chiudi|togli|nascondi|leva|chiudere) (la |quella |questa )?" + _MINI + _FINE)
HUD_SCENDI = re.compile(_PER + r"((torna|tornare|rimettiti|vai|scendi|scendere)( seduta| giu| giù)? (sulla|sopra la|alla) barra"
                        r"( delle app| delle applicazioni| in basso)?|(scendi|scendere|alzati|togliti)( giu| giù)? dalla finestra|scendi da (li|lì|la|là))" + _FINE)
# «resta sulla barra», «tienimi compagnia»: la figura resta anche quando non si parla (mai sopra un gioco)
_QUI = r"(sulla barra|sul desktop|sullo schermo)( delle app| delle applicazioni| in basso)?( tutto il giorno| sempre)?"
HUD_RESTA = re.compile(_PER + r"((resta|rimani|restare|rimanere|stai|stare|restami|rimanimi)( sempre)?( qui)? " + _QUI + r"|(tienimi|fammi|fai mi) compagnia)" + _FINE)
HUD_NON_RESTARE = re.compile(_PER + r"((non (restare|rimanere|stare)|smettila di stare|smetti di stare)( piu| più)?( sempre)?( qui)? " + _QUI
                             + r"|(vai|sparisci|togliti|levati)( via)? (dalla barra|dal desktop|dallo schermo))" + _FINE)
hud_azione = None  # la imposta main: si siede su una finestra, torna sulla barra, saluta (dice com'è andata)
hud_sposta = None  # le imposta main: la figura cammina lungo la barra / cambia grandezza (False senza figura)
hud_grandezza = None
schermo_intero = e_intero = finestra_visibile = None  # le imposta main: la finestra di Morgana a tutto schermo (F11), se lo è adesso, e se si vede
finestra_misura = None  # la imposta main: una finestra un po' più grande o più piccola (sopra la figura, se c'è)
sposta_su_schermo = None  # la imposta main: una finestra (None = quella di Morgana) su un altro monitor

# «spostati sull'altro schermo», «sposta la finestra sul secondo monitor», «mettiti sullo schermo di destra»: la
# finestra di Morgana (o quella che c'è davanti) passa a un altro monitor. Spostare una finestra non è delicato.
ALTRO_SCHERMO = re.compile(
    r"(?P<verbo>spostati|sposta ti|sposta|spostami|spostala|spostalo|porta|portami|portala|portalo|metti|mettimi|"
    r"mettila|mettilo|mettiti|vai|passa|trasferisciti|trasferisci|trasferiscila|manda|mandami|mandala|torna)"
    r"( pure| subito)?(?P<cosa> (la|questa|quella|sta|tua|la tua) (finestra|schermata|app|applicazione|pagina|chat)"
    r"( di morgana)?| te stessa)? (sull|sul|sullo|sulla|nell|nel|nello|all|al|allo|in|su|verso|sopra)( l)? ?"
    r"(?P<quale>altro|secondo|primo|terzo|principale)? ?(schermo|monitor|display)( (?P<quale2>principale|secondario))?"
    r"( (di |a |sulla |alla |verso )?(?P<lato>destra|sinistra))?")
_SCHERMO_ME = {"spostati", "sposta ti", "mettiti", "vai", "passa", "trasferisciti", "torna"}


def altro_schermo(frase: str) -> tuple[str, str] | None:
    """(chi, quale) se la frase chiede di spostare una finestra su un altro monitor. chi: «morgana» (la sua finestra)
    o «davanti» (la finestra che c'è davanti); quale: «altro», «principale», «secondo», «terzo», «destra», «sinistra»."""
    m = ALTRO_SCHERMO.fullmatch(frase)
    if not m:
        return None
    cosa = m.group("cosa") or ""
    sua = not cosa and m.group("verbo") in _SCHERMO_ME or bool(re.search(r"\b(tua|morgana|te stessa|chat)\b", cosa))
    quale = m.group("lato") or m.group("quale2") or m.group("quale") or "altro"
    return ("morgana" if sua else "davanti"), ("principale" if quale == "primo" else quale)


# «ricordami tra 10 minuti di girare la pasta», «avvisami di spegnere il forno tra mezz'ora», «tra un'ora ricordami
# di chiamare la nonna»: un promemoria al volo, senza cervello (subito, e anche senza internet)
_TRA = r"tra (?P<quanto>(\d+|[a-z]+) (minuti|minuto|ore|ora)( e mezz[ao])?|mezz ora|un quarto d ora)"
PROMEMORIA_TRA = re.compile(
    r"(ricordami|ricordamelo|rammentami|avvisami|dimmi|fammi ricordare|ricordati di dirmi)( di| che| per)? "
    rf"(?P<prima>.+? )?{_TRA}( (di|che|per|a) (?P<dopo>.+))?|"
    rf"{_TRA.replace('quanto', 'quanto2')} (ricordami|avvisami|dimmi|ricordati di dirmi)( di| che| per)? (?P<dopo2>.+)")


# «ricordami venerdì alle 18 di passare in farmacia», «svegliami domani alle 7», «ogni lunedì alle 20 ricordami la
# pallavolo»: giorno e ora li calcola quando.py (sicuro, anche senza internet), il resto della frase è cosa ricordare
PROMEMORIA_ALLE = re.compile(r"\b(ricordami|ricordamelo|rammentami|avvisami|segnami|svegliami|chiamami|telefonami|"
                             r"fammi ricordare|metti un promemoria|promemoria)\b|"
                             r"^((metti|mettimi|imposta|impostami|punta|fissa|mi serve|voglio) )?((la|una) )?sveglia( per| alle| alle ore| domani|"
                             r" oggi| dopodomani| tutti| ogni| dal| \d)")
_VIA_DAL_PROMEMORIA = [
    r"^\s*((metti|mettimi|imposta|impostami|punta|fissa|mi serve|voglio) )?((la|una) )?sveglia\b( per\b)?",
    r"(\b(alle|all|per le|verso le|dalle|ore)( ore)? )?(?<![\d:.,/])\d{1,2}[:.]\d{2}(?![\d:.,/])|\bdal lunedi al venerdi\b",
    r"\b(ricordami|ricordamelo|rammentami|avvisami|segnami|svegliami|chiamami|telefonami|fammi ricordare|"
    r"metti un promemoria( per)?|promemoria)\b",
    r"\b(ogni|tutti i|tutte le) (giorno|giorni|mattina|sera|settimana|mese|anno|lunedi|martedi|mercoledi|giovedi|"
    r"venerdi|sabato|domenica)\b|\bdal lunedi al venerdi\b",
    r"\b(oggi|domani|dopodomani|stasera|stamattina|stanotte|questa sera|questo pomeriggio)( (mattina|sera|pomeriggio))?\b",
    r"\b(il |l )?(lunedi|martedi|mercoledi|giovedi|venerdi|sabato|domenica)\b",
    r"\b(per )?(il |l )?\d{1,2}( (di )?(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|"
    r"dicembre)|/\d{1,2})\b",
    r"\b(alle|all|per le|verso le|ore)( ore)? (\d{1,2}|una|uno|due|tre|quattro|cinque|sei|sette|otto|nove|dieci|undici|"
    r"dodici|tredici|quattordici|quindici|sedici|diciassette|diciotto|diciannove|venti|ventuno|ventidue|ventitre)"
    r"(([:.,]| e )(\d{1,2}|mezza|mezzo|un quarto|tre quarti))?( (di sera|della sera|del pomeriggio|di pomeriggio|"
    r"di mattina|del mattino|di notte))?\b",
    r"\b(a|per|verso) (mezzogiorno|mezzanotte)\b",
]


def cosa_promemoria(testo: str) -> str | None:
    """Cosa ricordare, togliendo dalla frase chi lo chiede e il quando. None se non resta niente (tranne la sveglia)."""
    # si cerca su una copia semplice (minuscole, senza accenti, lunga uguale) e si toglie dal testo vero, che così
    # tiene maiuscole e accenti («compleanno di Luca»)
    originale = (testo or "").replace("’", "'")
    semplice = originale.lower().translate(str.maketrans("àèéìòù'", "aeeiou "))
    for espr in [r"^\s*(ehi |ok |senti )?(morgana|morgan)\b", *_VIA_DAL_PROMEMORIA]:
        for m in list(re.finditer(espr, semplice)):
            a, b = m.span()
            semplice = semplice[:a] + " " * (b - a) + semplice[b:]
            originale = originale[:a] + " " * (b - a) + originale[b:]
    t = re.sub(r"[^\w\sàèéìòùÀÈÉÌÒÙ%']", " ", originale)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"^((di|che|per|a|e|mi|me)\s+)+", "", t, flags=re.I).strip()
    t = re.sub(r"(\s+(di|che|per|a|e))+$", "", t, flags=re.I).strip()
    if not t:
        return "sveglia" if re.search(r"svegliami|\bsveglia\b", testo.lower()) else None
    return t


DATA_DETTA = re.compile(rf"\b\d{{1,2}} (di )?({'|'.join(MESI)})\b")
# «quando c'ho il corso?», «a che ora ho il dentista?»: la risposta è nell'agenda
QUANDO_IMPEGNO = re.compile(r"(quando|a che ora|che giorno|che ora)( è che)?( ce)? (ho|c ho|cho|ci ho|abbiamo|c è|c e|è|devo andare a|devo andare al|vado a|vado al|gioco a)( il| lo| la| l| le| i)? (?P<cosa>[\w ]{3,40}?)( questa settimana| oggi| domani)?")


def _impegno_di(cosa: str) -> dict | None:
    """Il prossimo impegno che parla di quella cosa (tutte le parole che contano), nei prossimi tre mesi."""
    parole = [p for p in re.findall(r"\w{4,}", (cosa or "").lower()) if p not in {"della", "dello", "delle", "degli", "nella", "prossimo", "prossima"}]
    if not parole:
        return None
    adesso = time.time()
    return next((i for i in memoria.impegni_suoi(adesso - 1800, adesso + 90 * 86400) if all(p[:-1] in i["testo"].lower() for p in parole)), None)


def presentazione_formale() -> str:
    """La presentazione di Morgana davanti a una commissione o a degli ospiti: sobria, senza battute né dati privati."""
    saluto = "Buongiorno" if 5 <= datetime.now().hour < 17 else "Buonasera"
    return (f"{saluto}. Sono Morgana, un'assistente personale progettata e sviluppata da {config.CREATORE}. "
            "Funziono sul computer e sullo smartphone con un'unica memoria condivisa, e comprendo richieste a voce o per "
            "iscritto in linguaggio naturale. Gestisco agenda e promemoria, controllo applicazioni e musica, cerco "
            "informazioni aggiornate e leggo documenti e messaggi, chiedendo conferma prima di ogni operazione delicata. "
            "Grazie per l'attenzione: resto a disposizione per eventuali domande.")


def pulisci(testo: str) -> str:
    testo = (testo or "").lower().replace("'", " ").replace("€", " euro ")  # «12€» -> «12 euro»
    parole = re.sub(r"[^\w\sàèéìòù%]", " ", testo).split()
    while parole and parole[0] in RIEMPITIVI:
        parole.pop(0)
    while parole and parole[-1] in RIEMPITIVI:
        parole.pop()
    return " ".join(p for p in parole if p not in {"morgana", "morgan"})


def _gesti_insieme(testo: str) -> list[str]:
    """«Saluta e fai un inchino», «annuisci, sorridi e balla»: i gesti, nell'ordine; lista vuota se dentro c'è dell'altro."""
    parti = [p for p in re.split(r"[,;.!]+|\b(?:e poi|poi|e|ed)\b", (testo or "").lower()) if pulisci(p)]
    if not 2 <= len(parti) <= 6 or any(len(p.split()) > 8 for p in parti):
        return []
    nomi = []
    for p in parti:
        detta = pulisci(p)
        nome = next((n for prova in (detta, f"fai {detta}", f"fammi {detta}") for n, espressione in GESTI if espressione.fullmatch(prova)), "")
        if not nome:
            return []
        nomi.append(nome)
    return nomi


def _comando_chiamate(frase: str) -> str:
    """Le frasi su quando Morgana può chiamarlo: l'intento, o ""."""
    if len(frase.split()) > 14:
        return ""
    for nome, espressione in (("chiama_se", CHIAMA_SE), ("non_chiamare_se", NON_CHIAMARE_SE)):
        m = espressione.fullmatch(frase)
        if m:
            return "" if NON_UNA_PERSONA.fullmatch(m["chi"].strip()) else nome
    for nome, espressione in (("chiamate_mai", NON_CHIAMARE_MAI), ("chiamate_urgenze", CHIAMA_URGENZE), ("chiamate_quando", QUANDO_CHIAMI)):
        if espressione.fullmatch(frase):
            return nome
    return ""


def riconosci(testo: str) -> tuple[str, str] | None:
    """(intento, frase pulita) se è un comando rapido; frasi lunghe o con richieste precise vanno al cervello."""
    from . import cucina, lettura, pacchetti, quiz, spese

    frase = pulisci(testo)
    if not frase:
        return None
    from . import da_sola, discord_vocali, funzioni, mostrami, spegnimento

    if spegnimento.FERMO.fullmatch(frase) and spegnimento.sta_per_farlo():
        return "pc_annulla", frase  # il PC sta per spegnersi: «annulla», «fermati», «aspetta» parlano di quello
    if pc := spegnimento.capisci(testo):
        return {"annulla": "pc_annulla", "stato": "pc_quando"}.get(pc["cosa"], "pc_spegni"), (testo or "").strip()
    if mostrami.ascolto or mostrami.al_lavoro or mostrami.sospesa:  # mentre guarda, o rifà: «ho finito», «fermati», «continua» sono per questo
        cosa = mostrami.capisci(testo)
        if cosa in ("finito", "lascia", "ferma", "continua"):
            return f"da_sola_mostrami:{cosa}", (testo or "").strip()
    if len(frase.split()) <= 20 and (cosa := discord_vocali.capisci(testo)):  # i canali vocali di Discord, e «il secondo» dopo che ha chiesto quale
        return f"discord_{cosa}", (testo or "").strip()
    if funzioni.vocali_che_mancano(frase):
        return "manca_discord", frase
    for nome, attivo in (("lettura", lettura.attiva()), ("cucina", cucina.attiva()), ("quiz", quiz.attivo())):
        if attivo:
            for azione, espressione in _MODI[nome]:
                if espressione.fullmatch(frase):
                    return f"{nome}_{azione}", frase
    if trovata := _scrivania(testo, frase):
        return trovata
    from . import insistenza

    if "?" not in (testo or "") and insistenza.FATTO.fullmatch(frase) and insistenza.attive():
        return "promemoria_fatto", frase  # risponde a un promemoria che insiste
    if "?" not in (testo or "") and re.search(r"\b(quando|se|appena|tramonto|alba|ogni volta)\b", frase) and _ci_sono_dispositivi():
        from . import casa_regole

        if casa_regole.capisci(testo):  # «quando si apre la porta accendi la luce»
            return "casa_regola", (testo or "").strip()
    if sapere.tempo_chiesto(testo, sapere.recente()):
        return "meteo", (testo or "").strip()
    if sapere.so_fare(testo):
        return "so_fare", (testo or "").strip()
    if COME_STA_PC.fullmatch(frase):
        return "come_sta_pc", frase
    if MOSTRA_SCHERMO.fullmatch(QUALE_MONITOR.sub(" schermo", frase, count=1).replace("screen schermo", "screen").replace("screenshot schermo", "screenshot")):
        return "mostra_schermo", frase
    if DIARIO_SCRIVI.fullmatch(frase):
        return "diario_scrivi", (testo or "").strip()  # il testo originale, con maiuscole e punteggiatura
    urgenza = _comando_chiamate(frase)
    if urgenza:
        return urgenza, frase
    if len(frase.split()) <= 10 and SCADENZE_CHIEDI.fullmatch(frase):
        return "scadenze_elenco", frase
    m = SCADENZA_FATTA.fullmatch(frase)
    if m and "?" not in testo:
        from . import scadenze

        if len(scadenze.trova(m["cosa"] or m["cosa2"])) == 1:
            return "scadenza_fatta", m["cosa"] or m["cosa2"]
    if TEL_SCRIVI.match((testo or "").strip()):
        return "tel_scrivi", (testo or "").strip()
    if RISPONDI_ULTIMO.fullmatch(frase):  # «rispondigli che arrivo»: a chi ha scritto per ultimo su WhatsApp
        return "rispondi_ultimo", (testo or "").strip()
    if len(frase.split()) <= 12 and CREATORE.fullmatch(frase):
        return "creatore", frase
    if len(frase.split()) <= 14 and PRESENTAZIONE.fullmatch(frase):
        return "presentazione", frase
    if len(frase.split()) <= 12 and altro_schermo(frase):  # prima della camminata sulla barra («... di destra»)
        return "altro_schermo", frase
    from . import movenze

    if movenze.attiva() and movenze.BASTA.fullmatch(frase):  # sta facendo vedere i suoi gesti
        return "gesto_basta", frase
    if gesti := movenze.capisci(frase):  # «fammi vedere tutte le tue espressioni»
        return "gesto_tutti", gesti
    if insieme := _gesti_insieme(testo):
        return "gesto_fila", " ".join(insieme)
    if len(frase.split()) <= 16 and "finestra" not in frase:
        for nome, espressione in (("hud_libera", HUD_LIBERA), ("hud_non_libera", HUD_NON_LIBERA), ("hud_seduta", HUD_SEDUTA)):
            if espressione.fullmatch(frase):
                return nome, frase
        for nome, espressione in (("hud_alzati", HUD_ALZATI), ("hud_grande", HUD_GRANDE), ("hud_chat", HUD_CHAT), ("hud_chat_via", HUD_CHAT_VIA)):
            if espressione.fullmatch(frase) and not any(e.fullmatch(frase) for _, e in GESTI):  # «mettiti in piedi» da solo vale anche nella finestra
                return nome, frase
    if len(frase.split()) <= 8:
        for nome, espressione in GESTI:
            if espressione.fullmatch(frase):
                return f"gesto_{nome}", frase
        if HUD_SIEDITI.fullmatch(frase):
            return "hud_siediti", frase
        if HUD_SCENDI.fullmatch(frase):
            return "hud_scendi", frase
        if HUD_RESTA.fullmatch(frase):
            return "hud_resta", frase
        if HUD_NON_RESTARE.fullmatch(frase):
            return "hud_non_restare", frase
        if hud_dove(frase):
            return "hud_cammina", frase
        if HUD_GRANDEZZA.fullmatch(frase):
            return "hud_grandezza", frase
    if len(frase.split()) <= 6 and CHI_SEI.fullmatch(frase):
        return "chi_sei", frase
    if "?" not in (testo or "") or len(frase.split()) <= 8:  # automatismi, cose mostrate, abitudini, regali, presentazioni
        cosa = da_sola.capisci(testo)
        if cosa:
            return f"da_sola_{cosa}", (testo or "").strip()
    if len(frase.split()) <= 20:  # i giochi regalati, gli sconti, i social
        from . import offerte, social

        for nome, modulo in (("offerte", offerte), ("social", social)):
            cosa = modulo.capisci(testo)
            if cosa:
                return f"{nome}_{cosa}", (testo or "").strip()
    if len(frase.split()) <= 14:
        from . import funzioni

        cosa = funzioni.capisci(frase)
        if cosa:
            return f"funzioni_{cosa}", frase
    if len(frase.split()) <= 11:
        from . import approvazioni, crescita, limiti

        piana = limiti.semplice(frase).strip(" .,;:?!-")
        if crescita.CHIEDE.fullmatch(piana):
            return "crescita", frase
        if approvazioni.CHIEDE.fullmatch(piana):
            return "domande", frase
        dove = DOMANDE_DOVE.fullmatch(piana)
        if dove:
            return "domande_no" if dove.group("solo") or dove.group("non") else "domande_si", frase
    if len(frase.split()) <= 8 and NOVITA.fullmatch(frase) and not ARRIVI_CHI.fullmatch(frase):
        return "novita", frase
    if len(frase.split()) <= 8 and TROVA_TELEFONO.fullmatch(frase):
        return "trova_telefono", frase
    if len(frase.split()) <= 7 and CHIAMAMI_ORA.fullmatch(frase):
        return "chiamami_ora", frase
    if len(frase.split()) <= 9 and AVVISA_TRA.fullmatch(frase):
        return "timer", frase
    if len(frase.split()) <= 12 and (m := SULLA_MAPPA.fullmatch(frase) or (SULLA_MAPPA_POI.fullmatch(frase) if time.time() - _mappa_quando < 300 else None)):
        dove = (m["a"] or m.groupdict().get("b") or "").strip()
        if dove and not NON_LUOGHI.search(dove):
            return "mappa_vai", dove
    if len(frase.split()) <= 9 and (m := QUANDO_IMPEGNO.fullmatch(frase)) and _impegno_di(m["cosa"]):
        return "quando_impegno", m["cosa"]
    if chiude_la_chiamata(testo):
        return "riattacca_telefono", frase
    if len(frase.split()) <= 9 and SETTIMANA.fullmatch(frase):
        return "settimana", frase
    if len(frase.split()) <= 9 and MESE.fullmatch(frase):
        return "mese", frase
    if len(frase.split()) <= 10 and TELEFONO_APPUNTI.fullmatch(frase) and re.search(r"copiat|appunti|link|questo", frase):
        return "telefono_appunti", frase
    if len(frase.split()) <= 30 and RICORDA_LUOGO.fullmatch(frase):
        return "ricorda_luogo", (testo or "").strip()
    if len(frase.split()) <= 8 and GUIDA_NO.fullmatch(frase):
        return "guida_no", frase
    if len(frase.split()) <= 8 and GUIDA_SI.fullmatch(frase):
        return "guida_si", frase
    if len(frase.split()) <= 14:
        for nome, espressione in (("voce", SALUTO_VOCE), ("scritto", SALUTO_SCRITTO), ("niente", SALUTO_NIENTE)):
            if espressione.fullmatch(frase):
                return f"saluto_{nome}", frase
    from . import carattere

    if len(frase.split()) <= 10 and carattere.capisci(frase):  # «sii più ironica», «risposte più brevi»
        return "carattere", frase
    if len(frase.split()) <= 14:
        for nome, espressione in GIOCHI:
            if espressione.fullmatch(frase):
                return nome, frase
    if len(frase.split()) <= 24 and GIOCO_NOTA.fullmatch(frase):
        from . import gioco_aiuto

        nota = re.sub(r"(?i)^\W*(morgana\W+)?(segna|annota|ricorda|appunta)(ti)?( nel quaderno| per questo gioco| nel gioco)?( che)?\W+", "", (testo or "").strip())
        if gioco_aiuto.gioco_davanti() and gioco_aiuto.DEL_GIOCO.search(nota) and not gioco_aiuto.ALTRO.search(nota):
            return "gioco_nota", nota
    m = SCENA.fullmatch(frase)
    if m:
        from . import scene

        if scene.trova(m.group("nome")) or scene.pronta(m.group("nome")):  # «modalità streaming»: la prima volta si prepara da sola
            return "scena", m.group("nome")
    from . import interprete  # «fai da interprete con l'inglese» (anche in una frase lunga), «basta interprete»

    if interprete.chiede_fine(frase):
        return "interprete_basta", frase
    if interprete.chiede_avvio(frase):
        return "interprete", (testo or "").strip()
    if len(frase.split()) <= 16 and LISTA_AGGIUNGI.fullmatch(frase):
        return "lista_aggiungi", frase
    if len(frase.split()) <= 16 and (HA_SPESO.match(frase) if pacchetti.manca("spese") else spese.leggi_frase(frase)):
        return "spesa", frase
    if len(frase.split()) <= 14 and CONC_AVVIA.fullmatch(frase):
        return "concentrazione_avvia", frase
    m = PROMEMORIA_TRA.fullmatch(frase) if len(frase.split()) <= 18 and not COMPOSTA.search(frase) else None
    if m and len((m.group("prima") or m.group("dopo") or m.group("dopo2") or "").split()) >= 2:
        return "promemoria_tra", frase
    if (len(frase.split()) <= 20 and PROMEMORIA_ALLE.search(frase) and not COMPOSTA.search(frase)
            and not re.search(r"\btra (\d+|[a-z]+) (minut|or[ae]\b)|\btra mezz", frase)):
        from . import quando

        if quando.dalle_parole(testo)[0] and cosa_promemoria(testo):
            return "promemoria_alle", (testo or "").strip()  # il testo originale: «15:30» resta intero
        if DATA_DETTA.search(frase) and not re.search(r"\b(che ora|quando)\b", frase):  # «per il 28 dicembre l'iscrizione»: senza un'ora, la mattina di quel giorno
            con_ora = re.sub(r"[\s.!]+$", "", testo) + " alle 9:00"
            momento = quando.dalle_parole(con_ora)[0]
            if momento and momento - time.time() < 300 * 86400 and cosa_promemoria(con_ora):
                return "promemoria_alle", con_ora
    if 3 <= len(frase.split()) <= 30 and not NON_APPROFONDIRE.search(frase):
        # le ricette hanno la loro modalità cucina (passi a voce, timer): quelle le decide il cervello
        ricetta = re.search(r"cucin|ricett|prepar[aio] (la|il|i|le|un|una)|carbonara|torta|sugo|impast|lasagn|risotto|"
                            r"tiramis|biscott|\bpizza\b|\bpane\b", frase)
        for azione, espressione in APPROFONDISCI:
            if espressione.fullmatch(frase) and not ricetta:
                return f"approfondisci_{azione}", (testo or "").strip()  # la domanda con le sue parole
    for azione, espressione in SEGUITO:
        if espressione.fullmatch(frase):
            return f"seguito_{azione}", frase
    if len(frase.split()) <= 14:  # anche frasi un po' lunghe («metti la finestra piccola nell'angolo in alto a sinistra»)
        if (MANI_INDICA.fullmatch(frase) and not _gioco_davanti()) or (INDICA_BREVE.fullmatch(frase) and _telecamera_mani()):
            return "mani_indica", frase
        for nome, espressione in FINESTRA:
            if nome in FINESTRA_LUNGHE and espressione.fullmatch(frase):
                return nome, frase
    if len(frase.split()) > 9:
        return None
    if CONC_FERMA.fullmatch(frase):
        return "concentrazione_ferma", frase
    if CONC_STATO.fullmatch(frase):
        return "concentrazione_stato", frase
    if LISTA_LEGGI.fullmatch(frase):
        return "lista_leggi", frase
    if CAMBIA_VOCE.fullmatch(frase):
        return "cambia_voce", frase
    if VISORE_CHIUDI.fullmatch(frase):
        return "visore_chiudi", frase
    if VISORE_APRI.fullmatch(frase):
        return "visore_apri", frase
    nel_visore = cosa_nel_visore() if cosa_nel_visore else ""
    if nel_visore and CHIUDI_CONTENUTO.fullmatch(frase):
        return "visore_chiudi", frase
    if "youtube" in nel_visore and VIDEO_NUMERO.fullmatch(frase):
        return "visore_video", frase
    # «mi ingrandisci la finestra delle mail (intanto)?»: è il Visore («riduci la finestra» resta: a icona)
    if nel_visore and not re.match(r"riduci\b.*\b(finestra|schermata|app|applicazione)\b", frase):
        senza = re.sub(r"\b(mi |me )", "", re.sub(r"( la| il| lo)? ((finestra|schermata|pagina)( delle| della| del| dei| di)?"
                                                r"( mail| email| posta| video| mappe| mappa| sito| notizie)?|(mail|email|posta|video|mappa|"
                                                r"mappe|sito|notizie)\b)|\b(intanto|adesso|ora)\b", "", frase))
        senza = re.sub(r"\s+", " ", senza).strip()
        if VISORE_MISURA.fullmatch(senza):
            return "visore_misura", senza
    for nome, espressione in FINESTRA:  # dopo il Visore: con il Visore aperto «ingrandisci» è per lui
        if espressione.fullmatch(frase):
            return nome, frase
    if SOTTOFONDO.fullmatch(frase):
        return "sottofondo", frase
    if ESCI_SCHERMO_INTERO.fullmatch(frase):
        return "schermo_intero_no", frase
    if SCHERMO_INTERO.fullmatch(frase):
        return "schermo_intero", frase
    if FINESTRA_GRANDE.fullmatch(frase):
        return "torna_in_grande", frase
    for nome, espressione in TRADING:
        if espressione.fullmatch(frase):
            return nome, frase
    if APRI_SITO.fullmatch(frase):
        return "apri_sito", frase
    for nome, espressione in _COMPILATI:
        if espressione.fullmatch(frase):
            return nome, frase
    if LEGGI_SCHEDA.fullmatch(frase):
        return "scheda_leggi", frase
    for azione, espressione in PARTITA:
        if espressione.fullmatch(frase):
            return f"partita_{azione}", frase
    if _ci_sono_dispositivi():  # la casa, prima dei pannelli e delle app
        from . import casa_voce

        if casa_voce.capisci(frase):  # «luci al 30%», «luce rossa», «riscaldamento a 21», «la porta è aperta?»
            return "casa_voce", frase
        if DOMOTICA.fullmatch(frase):
            return "domotica", frase
    if ARRIVI_CHI.fullmatch(frase):
        return "arrivi_chi", frase
    if ARRIVI_LEGGI.fullmatch(frase):
        return "arrivi_leggi", frase
    if len(frase.split()) <= 9 and pannello(frase):  # i pannelli di Morgana, prima delle app di Windows
        return "pannello", frase
    from . import funzioni

    if len(frase.split()) <= 7 and (assente := funzioni.apre_una_che_manca(frase)):  # «apri i social», e i social non ci sono: la propone
        return f"manca_{assente}", frase
    if (scritto := discord_vocali.canale_scritto(testo)) and DISCORD_CANALE.fullmatch(scritto):  # «entra su Discord e vai nel canale annunci»
        return "discord_canale", scritto
    if DISCORD_CANALE.fullmatch(frase) and not re.search(r"youtube|you tube|twitch|telegram|whatsapp|\btv\b|televis", frase) \
            and ("discord" in frase or _discord_aperto()):
        return "discord_canale", frase
    # «apri Steam e spostati a destra»: si apre l'app e poi la figura sulla barra cammina (la finestra la segue)
    doppia = re.fullmatch(r"(?P<prima>.+?) (e poi|e|poi) (?P<dopo>.+)", frase)
    if doppia and len(doppia.group("prima").split()) <= 7 and APRI_APP.fullmatch(doppia.group("prima")) \
            and hud_dove(doppia.group("dopo")):
        return "apri_e_cammina", frase
    if len(frase.split()) <= 8 and SUL_PC.search(frase) and (m := CHIUDI_APP.fullmatch(SUL_PC.sub("", frase))) and not COMPOSTA.search(frase) \
            and not re.search(rf"\b{_CONTENITORE}\b|\b(visore|morgana|tutto|tutte|tutti)\b", frase):
        return "chiudi_app", m["cosa"].strip()
    if len(frase.split()) <= 10 and SUL_PC.search(frase) and APRI_APP.fullmatch(SUL_PC.sub("", frase)) and not COMPOSTA.search(frase) \
            and not re.search(rf"\b{_CONTENITORE}\b|\b(visore|morgana)\b", frase):
        return "apri_app", frase
    if re.fullmatch(r"(?:(?:sul|dal|nel)(?: mio)? (?:pc|computer) )?(?:(?:entra|vai|accedi|collegati|connettiti) (?:su|in|a) |apri |avvia |lancia )discord(?: (?:sul|dal|nel)(?: mio)? (?:pc|computer))?(?: (?:per favore|grazie))?", frase):
        return "apri_app", "apri discord"
    if len(frase.split()) <= 7 and APRI_APP.fullmatch(frase) and not COMPOSTA.search(frase) \
            and not re.search(rf"\b{_CONTENITORE}\b|\b(visore|morgana)\b", frase):
        return "apri_app", frase
    # «Apriclod»: Whisper a volte attacca «apri» al nome (detto all'italiana). Si stacca solo se il resto è proprio
    # un'app installata (non «aprimi», «aprirlo»...)
    attaccato = re.fullmatch(r"apri([a-z]{3,}( [a-z]+){0,3})", frase)
    if attaccato and not re.match(r"(re|mi|lo|la|li|le|ci|temi|tela|telo)\b", attaccato.group(1)):
        from . import computer

        try:
            if computer.trova_app(attaccato.group(1), preciso=True):
                return "apri_app", "apri " + attaccato.group(1)
        except Exception:  # noqa: BLE001
            pass
    if TEL_CHIAMA.fullmatch(frase):
        return "tel_chiama", frase
    if TEL_NAVIGA.fullmatch(frase):
        return "tel_naviga", frase
    return None


def durata(frase: str) -> int | None:
    """«dieci minuti», «5 minuti», «mezz'ora», «un'ora e mezza», «30 secondi» -> secondi."""
    if re.search(r"mezz ?ora", frase):
        return 1800
    if re.search(r"quarto d ora", frase):
        return 900
    m = re.search(r"(\d+|[a-z]+) (minuti|minuto|secondi|secondo|ore|ora)( e mezz[ao])?", frase)
    if not m:
        return None
    n = int(m.group(1)) if m.group(1).isdigit() else NUMERI.get(m.group(1))
    if not n:
        return None
    unita = {"minuti": 60, "minuto": 60, "secondi": 1, "secondo": 1, "ore": 3600, "ora": 3600}[m.group(2)]
    return n * unita + (unita // 2 if m.group(3) else 0)


def _durata_a_parole(secondi: int) -> str:
    if secondi % 3600 == 0:
        ore = secondi // 3600
        return "un'ora" if ore == 1 else f"{ore} ore"
    if secondi % 60 == 0:
        minuti = secondi // 60
        return "un minuto" if minuti == 1 else f"{minuti} minuti"
    return f"{secondi} secondi"


def _voci(testo: str) -> list[str]:
    """«il latte le uova e il pane» -> latte, uova, pane."""
    voci = []
    for pezzo in re.split(r",| e | ed |\s(?=(?:il|lo|la|i|gli|le|l|un|una) )", testo):
        parole = [p for p in pezzo.split() if p]
        while parole and parole[0] in ARTICOLI:
            parole.pop(0)
        if parole:
            voci.append(" ".join(parole))
    return voci


def _gioco_davanti() -> bool:
    from . import gioco_aiuto

    try:
        return bool(gioco_aiuto.gioco_davanti())
    except Exception:  # noqa: BLE001
        return False


async def _esegui_gioco(intento: str, frase: str, ctx) -> str | dict | None:
    """I comandi per i giochi (GIOCHI). Sono dell'utente: per gli altri decide il cervello."""
    import asyncio

    if ctx.livello != "proprietario":
        return None
    from . import gioco_aiuto, libreria_giochi
    from .sopra_gioco import sopra

    if intento == "gioco_togli":
        if not sopra.visibili():
            return None  # «chiudi la scheda»: è un'altra cosa
        sopra.togli()
        return "Tolto."
    if intento in ("gioco_attenta_si", "gioco_attenta_no"):
        si = intento.endswith("_si")
        if not si and not gioco_aiuto.preferenze()["attenta"]:
            return None
        gioco_aiuto.imposta(attenta=si)
        return ("Va bene: mentre giochi do un'occhiata ogni paio di minuti e, solo se serve, ti scrivo un consiglio in alto. In silenzio."
                if si else "Ok, basta consigli da sola: mi chiedi tu quando vuoi.")
    if intento in ("gioco_voce_si", "gioco_voce_no"):
        gioco_aiuto.imposta(voce=intento.endswith("_si"))
        return "Va bene: mentre giochi ti rispondo anche a voce." if intento.endswith("_si") else "Va bene: con il tasto, mentre giochi, ti rispondo solo scritto."
    if intento == "gioco_nota":
        gioco = gioco_aiuto.gioco_adesso()
        if not gioco or not libreria_giochi.annota(gioco, frase):
            return None
        return f"Segnato nel quaderno di {gioco}."
    if intento == "gioco_proponi":
        g = await asyncio.to_thread(libreria_giochi.proposta)
        if not g:
            return None
        quando = libreria_giochi.quanto_fa(g["ultima"])
        come = ("non ci hai ancora giocato, è l'occasione giusta" if quando == "mai giocato" else
                f"ci hai giocato {g['minuti'] // 60} ore e l'ultima volta è stata {quando}" if g["minuti"] >= 120 else f"l'ultima volta è stata {quando}")
        nota = f" Eri qui: {g['note'][0]}." if g["note"] else ""
        from . import avvia_gioco

        avvia_gioco.chiedi_di_avviare(g["nome"], ctx)
        return {"testo": f"Direi {g['nome']}: {come}.{nota} Lo apro?", "ui": [{"tipo": "giochi", "scelto": g["nome"]}] if ctx.canale == "pc" else []}
    # l'ultima registrazione: si apre, o si monta
    m = next(e for n, e in GIOCHI if n == "clip").fullmatch(frase)
    gioco = (m.group("gioco") or "").strip()
    trovate = await asyncio.to_thread(libreria_giochi.clip, gioco, 1)
    if not trovate:
        dove = f" di {gioco}" if gioco else ""
        return f"Non trovo registrazioni{dove}: guardo nella cartella Video e in quella che usi in OBS."
    from . import strumenti

    if (m.group("v") or "").startswith("monta"):
        return {"testo": await strumenti.da_dire("monta_video", {"file": str(trovate[0])}, ctx), "ui": []}
    import time

    if ctx.canale == "telefono":
        return f"L'ultima è «{trovate[0].stem}», {libreria_giochi.quanto_fa(trovate[0].stat().st_mtime)}: è sul PC, nella cartella {trovate[0].parent.name}."
    await asyncio.to_thread(apri_file, trovate[0])
    minuti = int((time.time() - trovate[0].stat().st_mtime) / 60)
    quando = "poco fa" if minuti < 3 else f"{minuti} minuti fa" if minuti < 90 else libreria_giochi.quanto_fa(trovate[0].stat().st_mtime)
    return f"Eccola: «{trovate[0].stem}», {quando}. Se vuoi la monto io: dimmi «monta l'ultima clip»."


def apri_file(percorso):
    """Con il programma di sempre (i video nel lettore predefinito di Windows)."""
    import os

    os.startfile(str(percorso))


async def _sa_dire(intento: str, frase: str, ctx) -> str | dict | None:
    """Tempo, stato del PC, schermo e «sei capace di…?»: dati veri dentro una frase fatta. None = ci pensa il cervello."""
    import asyncio

    from . import servizi, sistema, strumenti

    if intento == "so_fare":
        c = sapere.so_fare(frase)
        return c["testo"] if c else None
    if intento == "meteo":
        chiesto = sapere.tempo_chiesto(frase, sapere.recente())
        posto = getattr(ctx, "posizione", None) or {}
        punto = posto if chiesto and not chiesto["citta"] and not chiesto["casa"] and ctx.canale == "telefono" and posto.get("lat") is not None else None
        try:
            m = chiesto and await servizi.meteo(chiesto["citta"] or memoria.leggi("citta_meteo", config.CITTA_METEO), punto=punto, lungo=True)
            detto = sapere.tempo_detto(m, chiesto["chiede"], chiesto["quando"]) if m else ""
        except Exception as e:  # noqa: BLE001
            log.info("Tempo non letto al volo: %s", type(e).__name__)
            return None
        if not detto:
            return None
        sapere.ricorda(chiesto)
        memoria.registra_uso("meteo")  # le abitudini («a quest'ora guardi il tempo») contano anche queste
        # sul telefono basta la frase: nella chat il riquadro ripeterebbe le stesse cose
        corto = {**m, "giorni": m["giorni"][:4], "prossime_ore": m["prossime_ore"][:6]}
        return {"testo": detto, "ui": [] if ctx.canale == "telefono" else [{"tipo": "meteo", "dati": corto}]}
    if ctx.livello == "ospite":
        return None
    if intento == "come_sta_pc":
        s = await asyncio.to_thread(sistema.stato)
        return {"testo": sistema.in_due_parole(s), "ui": [] if ctx.canale == "telefono" else [{"tipo": "sistema", "dati": s}]}
    if ctx.canale != "telefono":
        return None  # davanti al PC lo schermo ce l'ha già: se chiede altro lo capisce il cervello
    quale = QUALE_MONITOR.search(frase)
    n = {"primo": 1, "uno": 1, "secondo": 2, "due": 2, "terzo": 3, "tre": 3}.get(q := (quale["n"] or quale["n2"]), int(q) if q.isdigit() else 0) if quale else 0
    esito = str(await strumenti.da_dire("schermo", {"azione": "foto", "monitor": n}, ctx))
    if not esito.startswith("Ecco la foto"):
        return None
    return "Ecco lo schermo del PC." if not n else "Il PC ha un solo monitor: eccolo." if "un solo monitor" in esito else f"Ecco il monitor {n}."


async def esegui(intento: str, frase: str, ctx=None) -> str | dict | None:
    """La risposta (breve, stile Jarvis), oppure {"testo", "ui"} se c'è anche qualcosa da mostrare, oppure None se
    non si può fare al volo: allora decide il cervello. `ctx`: chi parla (per i permessi degli strumenti)."""
    import asyncio
    import time

    adesso = datetime.now()
    if intento in CON_CHI_PARLA and ctx is None:
        return None
    from . import funzioni

    quale = funzioni.DEL_PANNELLO.get((pannello(frase) or ("",))[0], "") if intento == "pannello" else intento[6:] if intento.startswith("manca_") \
        else funzioni.di_chi(f"comando:{intento}")
    if funzioni.manca_e_si_puo_avere(quale):  # quella parte è nel magazzino: prima si chiede se prenderla
        return funzioni.chiedi_di_prenderla(quale, ctx) if ctx is not None else None
    if (ctx.livello if ctx is not None else "proprietario") == "proprietario" and quale and funzioni.pacchetti.manca(quale):
        rimessa = funzioni.sveglia(quale)  # era sul ripiano: torna adesso, e lo dice in fondo alla risposta
        if ctx is not None and rimessa:
            ctx.riprese = [*getattr(ctx, "riprese", []), rimessa]
        if intento.startswith("manca_") and (adesso_si := riconosci(frase)) and not adesso_si[0].startswith("manca_"):
            return await esegui(*adesso_si, ctx)  # adesso c'è: la frase si capisce
    if intento in ("meteo", "so_fare", "come_sta_pc", "mostra_schermo"):
        return await _sa_dire(intento, frase, ctx)
    if intento in ("chiama_se", "non_chiamare_se", "chiamate_mai", "chiamate_urgenze", "chiamate_quando", "scadenze_elenco",
                   "scadenza_fatta", "promemoria_fatto"):
        if ctx.livello == "ospite":
            return None  # un ospite non cambia le abitudini di casa: ci pensa il cervello, che sa spiegarlo
        from . import insistenza, scadenze, urgenze

        if intento == "promemoria_fatto":
            return insistenza.fatto() or None
        if intento == "scadenza_fatta":
            return scadenze.fatta(frase)
        if intento == "scadenze_elenco":
            giorni = next((n for parola, n in (("oggi", 0), ("domani", 1), ("settimana", 7), ("prossimi giorni", 7), ("a breve", 7), ("mese", 31))
                           if parola in frase), None)
            return scadenze.a_voce(giorni)
        if intento == "chiama_se":
            m = CHIAMA_SE.fullmatch(frase)
            return urgenze.scegli(m["chi"], True if m["n1"] or m["n2"] else None)
        if intento == "non_chiamare_se":
            return urgenze.togli(NON_CHIAMARE_SE.fullmatch(frase)["chi"])
        if intento == "chiamate_mai":
            urgenze.imposta("mai")
            return ("Va bene: non ti chiamo più da sola, le cose importanti te le scrivo. Restano le chiamate che chiedi tu, tipo "
                    "«chiamami alle 7».")
        if intento == "chiamate_urgenze":
            urgenze.imposta("urgenze")
        return urgenze.a_parole()
    if intento in ("iniziativa_no", "iniziativa_si"):
        from . import apprendimento

        apprendimento.imposta_iniziativa(intento == "iniziativa_si")
        return ("Va bene, niente più suggerimenti di mia iniziativa: parlo solo quando mi chiami. Se li rivuoi, dimmi "
                "«torna a darmi suggerimenti»." if intento == "iniziativa_no" else
                "Va bene: quando ho qualcosa di davvero utile da dirti, te lo dico io. Al massimo tre volte al giorno.")
    if intento in ("chat_nascondi", "chat_mostra"):
        from . import strumenti

        return await strumenti.mostra_chat(intento == "chat_mostra")
    if intento in ("saluto_voce", "saluto_scritto", "saluto_niente"):
        if getattr(ctx, "livello", "") == "ospite":
            return None  # un ospite non cambia le abitudini di casa: ci pensa il cervello, che sa spiegarlo
        modo = intento.split("_", 1)[1]
        memoria.imposta("saluto_modo", modo)
        return {"voce": "Va bene: quando accendi il PC ti saluto a voce, con il punto della giornata.",
                "scritto": "Va bene: all'accensione resto zitta e ti lascio il saluto scritto nella chat.",
                "niente": ("Va bene: all'accensione niente saluto. Quando vuoi il punto della giornata, dimmi "
                           "«buongiorno».")}[modo]
    if intento in ("hud_resta", "hud_non_restare"):
        if not hud_azione or await asyncio.to_thread(hud_azione, "resta" if intento == "hud_resta" else "non_restare", "") != "fatto":
            return "Per restare sulla barra mi serve la mia figura, e adesso non c'è."
        return ("Volentieri: quando la mia finestra è chiusa resto qui sulla barra. Durante i giochi mi tolgo di mezzo, e se vuoi "
                "che me ne vada dimmi «non restare sulla barra»." if intento == "hud_resta" else "Va bene, compaio solo quando mi chiami.")
    if intento in ("gesto_intera", "gesto_mezzo") and hud_azione and ctx is not None and ctx.canale == "pc":
        # con la finestra chiusa «mettiti in piedi» e «a mezzo busto» sono per la figura sulla barra
        if (intento == "gesto_intera" and "in piedi" in frase) or intento == "gesto_mezzo":
            if await asyncio.to_thread(hud_azione, "alzati" if intento == "gesto_intera" else "grande", "") == "fatto":
                return frasi.frase("hud_piedi" if intento == "gesto_intera" else "hud_grande")
    if intento in ("hud_seduta", "hud_alzati", "hud_grande"):
        in_piedi = "piedi_barra" if "barra" in frase or re.search(r"\b(piccol|piccin|mini)", frase) else "alzati"
        esito = await asyncio.to_thread(hud_azione, {"hud_seduta": "siediti_barra", "hud_alzati": in_piedi, "hud_grande": "grande"}[intento], "") if hud_azione else "senza_figura"
        if esito == "aperta":  # la finestra intera è aperta: si alza lì
            return await esegui("gesto_intera", "figura intera", ctx)
        nome = "hud_piedi" if intento == "hud_alzati" else intento
        if esito in ("fatto", "gia_qui"):
            return frasi.frase(nome if esito == "fatto" else f"{nome}_gia")
        return "Per stare sulla barra mi serve la mia figura viva, e adesso non c'è."
    if intento in ("hud_libera", "hud_non_libera"):
        if not hud_azione or await asyncio.to_thread(hud_azione, intento[4:], "") != "fatto":
            return "Per stare sulla barra mi serve la mia figura viva, e adesso non c'è."
        return frasi.frase("figura_libera" if intento == "hud_libera" else "figura_non_libera")
    if intento in ("hud_chat", "hud_chat_via"):
        esito = await asyncio.to_thread(hud_azione, "chat" if intento == "hud_chat" else "chat_via", "") if hud_azione else "senza_figura"
        if intento == "hud_chat_via":
            return "Chiusa." if esito == "fatto" else "Non è aperta."
        return {"fatto": frasi.frase("figura_chat"), "gia_qui": frasi.frase("figura_chat_gia"),
                "aperta": "Puoi scrivermi già qui nella finestra: la mini chat serve quando è chiusa."}.get(esito, "La mini chat c'è solo nel programma sul PC.")
    if intento in ("hud_siediti", "hud_scendi"):
        m = HUD_SIEDITI.fullmatch(frase) if intento == "hud_siediti" else None
        app = (m.group("app") or "").strip() if m else ""
        esito = await asyncio.to_thread(hud_azione, "siediti" if m else "barra", app) if hud_azione else "senza_figura"
        if esito == "fatto":
            return frasi.frase(intento)
        return {"senza_finestra": f"Non vedo una finestra di {app} aperta." if app else "Non vedo finestre aperte su cui sedermi.",
                "senza_posto": "Lì sopra non ci sto: la finestra è a tutto schermo o arriva in cima. Abbassala un po' e mi siedo.",
                "gia_qui": "Sono già sulla barra."}.get(esito, "La mia figura piccola non è ancora pronta: riprova tra un minuto.")
    if intento == "gesto_saluta" and hud_azione and ctx.canale not in ("telefono", "ospite"):
        await asyncio.to_thread(hud_azione, "saluta", "")
    if intento.startswith("gesto_"):
        from . import movenze, strumenti

        nome = intento.split("_", 1)[1]
        if nome == "basta":
            movenze.ferma()
            return frasi.frase(intento)
        if nome == "fila":  # uno dopo l'altro, con una battuta sola
            for uno in frase.split():
                esito = await strumenti._gesto({"nome": uno}, ctx)
                if not esito.startswith("Fatto"):
                    return esito
            return frasi.frase(f"gesto_{frase.split()[0]}")
        if nome == "tutti":
            nome = f"tutti:{frase}"
        esito = await strumenti._gesto({"nome": nome}, ctx)
        if esito.startswith("Fatto") and nome == "saluta" and re.match(r"alza", frase):
            return frasi.frase("gesto_mano_alzata")
        return frasi.frase(intento) if esito.startswith("Fatto") else esito
    if intento == "hud_cammina":
        dove = hud_dove(frase)
        if hud_sposta and await asyncio.to_thread(hud_sposta, dove):
            return frasi.frase(f"hud_{dove.replace('tutto_', '')}")
        return "La mia figura piccola non è ancora pronta: riprova tra un minuto."
    if intento == "hud_grandezza":
        m = HUD_GRANDEZZA.fullmatch(frase)
        piu = (m.group("verso") or "").startswith(("grand", "gross")) or m.group("verbo") in ("ingrandisciti", "cresci")
        if hud_grandezza and await asyncio.to_thread(hud_grandezza, 1.25 if piu else 0.8):
            return frasi.frase("hud_piu_grande" if piu else "hud_piu_piccola")
        from . import strumenti  # senza figura sulla barra: si avvicina o si allontana nella finestra

        await strumenti._gesto({"nome": "avvicinati" if piu else "allontanati"}, ctx)
        return frasi.frase("gesto_avvicinati" if piu else "gesto_allontanati")
    if intento.startswith("lettura_"):
        from . import lettura

        frase_detta, parti = lettura.comando(intento.split("_", 1)[1])
        return {"testo": frase_detta, "audio_extra": parti}
    if intento.startswith("cucina_"):
        from . import cucina

        return {"testo": cucina.comando(intento.split("_", 1)[1]), "ui": [{"tipo": "cucina"}]}
    if intento.startswith("quiz_"):
        from . import quiz

        return quiz.comando(intento.split("_", 1)[1])
    if intento in ("interprete", "interprete_basta"):
        from . import interprete

        if intento == "interprete_basta":
            return interprete.ferma()
        return await interprete.avvia(frase, getattr(ctx, "canale", "pc") or "pc")
    if intento == "spesa":
        from . import spese, strumenti

        letta = spese.leggi_frase(frase)
        if not letta:
            return None
        importo, descrizione = letta
        return await strumenti.da_dire("spese", {"azione": "aggiungi", "importo": importo, "descrizione": descrizione}, ctx)
    if intento == "diario_scrivi":
        from . import strumenti

        trovato = DIARIO_TESTO.search(re.sub(r"^\W*(ehi|hey|ok)?\W*morgan\w*\W*", "", frase, flags=re.I))
        testo = (trovato.group("testo") if trovato else "").strip()
        if not testo:
            return None
        testo = testo[0].upper() + testo[1:]
        return await strumenti.da_dire("diario", {"azione": "scrivi", "testo": testo}, ctx)
    if intento.startswith("concentrazione_"):
        from . import concentrazione, strumenti

        if intento == "concentrazione_stato" and not concentrazione.attiva():
            return None  # «quanto manca» a qualcos'altro: ci pensa il cervello
        if intento == "concentrazione_avvia":
            secondi = durata(frase)
            compito = CONC_COMPITO.search(frase)
            argomenti = {"azione": "avvia", "minuti": secondi / 60 if secondi else None,
                         "compito": compito.group("compito") if compito else ""}
            return await strumenti.da_dire("concentrazione", argomenti, ctx)
        return await strumenti.da_dire("concentrazione", {"azione": intento.split("_")[1]}, ctx)
    if intento.startswith("tel_") or (intento == "apri_sito" and ctx.canale == "telefono"):
        from . import strumenti

        if ctx.canale != "telefono":
            return None  # dal PC: ci pensa il cervello (lo strumento messaggio, con la conferma)
        if intento == "tel_scrivi":
            trovato = TEL_SCRIVI.match(frase)
            testo = trovato.group("testo").strip()
            sms = "sms" in " ".join(filter(None, trovato.group("tipo", "app", "app2"))).lower()
            argomenti = {"azione": "sms" if sms else "whatsapp", "a": trovato.group("chi").strip(),
                         "testo": testo[0].upper() + testo[1:]}
        elif intento == "tel_chiama":
            argomenti = {"azione": "chiama", "a": TEL_CHIAMA.fullmatch(frase).group("chi").strip()}
        elif intento == "tel_naviga":
            trovato = TEL_NAVIGA.fullmatch(frase)
            dove = trovato.group("dove").strip()
            argomenti = {"azione": "naviga", "testo": dove[0].upper() + dove[1:],
                         "mezzo": MEZZI.get((trovato.group("mezzo") or " auto").split()[-1], "auto")}
        else:
            cosa = APRI_SITO.fullmatch(frase).group("cosa")
            if re.fullmatch(POSTA, cosa):
                cosa = "outlook" if "outlook" in cosa else "gmail"
            argomenti = {"azione": "apri", "testo": cosa}
        prima = len(ctx.ui)
        esito = await strumenti.da_dire("telefono", argomenti, ctx)
        return esito if len(ctx.ui) > prima else None  # niente pulsante: ci pensa il cervello
    if intento.startswith(("approfondisci_", "seguito_")):
        from . import ricerca, strumenti

        if intento.startswith("seguito_"):
            scheda = ricerca.ultima_scheda(20)
            if not scheda:
                return None  # «più semplice» senza una scheda di poco fa: decide il cervello
            argomenti = {"azione": "spiega", "livello": "semplice" if intento == "seguito_semplice" else "normale",
                         "domanda": (f"Rispiegami in modo più semplice: {scheda['titolo']}" if intento == "seguito_semplice"
                                     else f"Fammi un altro esempio pratico, diverso da quelli di prima: {scheda['titolo']}")}
        else:
            azione = intento.split("_", 1)[1]
            domanda = re.sub(r"^\W*(ehi|hey|ok)?\W*morgan\w*\W*", "", frase, flags=re.I).strip()
            semplice = pulisci(domanda)
            argomenti = {"azione": azione, "domanda": domanda,
                         "livello": "semplice" if SEMPLICE.search(semplice) else "esperto" if ESPERTO.search(semplice)
                         else "normale",
                         "web": azione in ("ricerca", "confronta") or bool(AGGIORNATO.search(semplice))}
        esito = await strumenti.da_dire("approfondisci", argomenti, ctx)
        return None if str(esito).startswith(("Errore", "NON FATTO")) else esito  # se non va, ci prova il cervello
    if intento.startswith("partita_"):
        from . import partita, strumenti

        azione = intento.split("_", 1)[1]
        # «com'è andata la partita?» senza nessuna partita guardata: forse parla di League of Legends (lo sa il cervello)
        if azione in ("analizza", "mostra") and not partita.attiva() and not partita.ultimo_resoconto():
            return None
        if azione == "annulla" and not partita.attiva():
            return None
        gioco = re.search(r" a (?P<gioco>.+)$", frase) if azione == "avvia" else None
        esito = await strumenti.da_dire("partita", {"azione": azione, "gioco": gioco.group("gioco") if gioco else ""}, ctx)
        return {"testo": esito, "ui": []} if not str(esito).startswith("Chi sta parlando") else None
    if intento == "scheda_leggi":
        from . import ricerca, strumenti

        if not ricerca.ultima_scheda(24 * 60):
            return None  # «leggimi la ricerca» senza una scheda: forse parla d'altro, decide il cervello
        return await strumenti.da_dire("leggi_ad_alta_voce", {"fonte": "scheda"}, ctx)
    if intento == "pannello":
        if ctx is not None and ctx.canale == "telefono":
            return None  # l'app del telefono non ha questi pannelli: decide il cervello
        tipo, lista = pannello(frase)
        nomi = {"telefono_push": "del telefono", "voci": "delle voci", "agenda": "dell'agenda", "sorveglianze":
                "delle sorveglianze", "sistema": "dello stato del PC", "trading": "del trading", "diario": "del diario",
                "spese": "delle spese", "concentrazione": "della concentrazione", "giochi": "dei giochi", "chiavi":
                "delle chiavi", "app_necessarie": "delle app da installare", "tutorial": "del tutorial",
                "impostazioni": "delle impostazioni", "scene": "delle scene"}
        ui = {"tipo": tipo, **({"lista": lista} if lista else {})}
        return {"testo": f"Ecco il pannello {nomi.get(tipo, '')}.", "ui": [ui]}
    if intento == "apri_e_cammina":
        doppia = re.fullmatch(r"(?P<prima>.+?) (e poi|e|poi) (?P<dopo>.+)", frase)
        aperta = await esegui("apri_app", doppia.group("prima"), ctx)
        dove = hud_dove(doppia.group("dopo"))
        if aperta and dove and hud_sposta:
            await asyncio.sleep(2.0)  # intanto la finestra nuova si mette sopra di lei; poi la segue
            await asyncio.to_thread(hud_sposta, dove)
        return aperta
    if intento in ("pc_spegni", "pc_annulla", "pc_quando"):
        from . import spegnimento, strumenti

        if intento == "pc_quando":
            return spegnimento.racconta()
        if intento == "pc_annulla":  # fermarlo lo può dire chiunque sia lì
            return (await asyncio.to_thread(spegnimento.annulla, "telefono" if getattr(ctx, "canale", "pc") == "telefono" else "pc"))["testo"]
        letto = spegnimento.capisci(frase)
        if letto["incerto"]:
            return spegnimento.QUANDO
        ctx.confermata = ctx.canale == "pc"  # l'ha detto chiaro, ed è lì: c'è il minuto con la finestrella
        esito = await strumenti.da_dire("computer", {"azione": f"{letto['cosa']}_pc", "valore": frase}, ctx)
        return None if str(esito).startswith(("NON FATTO", "Chi sta parlando")) else esito
    if intento == "apri_app":
        from . import computer, strumenti

        if ctx.canale == "telefono" and not SUL_PC.search(frase):
            return None  # dal telefono «apri Instagram» è un'app del cellulare: ci pensa il cervello
        cosa = APRI_APP.fullmatch(SUL_PC.sub("", frase)).group("cosa").strip()
        if computer._cartella(cosa) or cosa in computer.AVVIO_DIRETTO:  # «apri i download», «apri la calcolatrice»
            nome = cosa
        else:
            scelta = await asyncio.to_thread(computer._cerca_app, cosa, True)
            if not scelta:  # un gioco che non c'è: è suo e non installato, costa, deve uscire, o su PC non esiste
                from . import avvia_gioco

                di_certo = avvia_gioco.con_sigla(cosa) or bool(GIOCO_DI_CERTO.search(frase))
                if not di_certo and not VERBO_GIOCO.match(frase) and (len(cosa.split()) < 2 or NON_UN_GIOCO.search(cosa)):  # «apri Word», «apri la mia posta»
                    return None
                return await avvia_gioco.non_installato(cosa, ctx, sicuro=di_certo)
            nome = scelta["Name"]
        esito = await strumenti.da_dire("computer", {"azione": "apri_app", "valore": nome}, ctx)
        return esito if str(esito).startswith(("Ho aperto", "Ho avviato")) else None
    if intento == "chiudi_app":
        from . import computer, strumenti

        scelta = await asyncio.to_thread(computer.trova_app, frase, True)
        if not scelta:
            return None
        esito = await strumenti.da_dire("computer", {"azione": "chiudi_app", "valore": scelta["Name"]}, ctx)
        return esito if str(esito).startswith(("Ho chiuso", "Chius", "Fatto")) else None
    if intento == "mappa_vai":
        global _mappa_quando
        from . import strumenti

        esito = str(await strumenti.da_dire("mappa", {"luogo": frase}, ctx))
        if not esito.startswith("Mappa mostrata"):
            return None
        _mappa_quando = time.time()
        return "Ecco " + esito.split(":", 1)[1].split(",")[0].strip(" .") + "."
    if intento == "quando_impegno":
        i = _impegno_di(frase) if ctx is not None and ctx.livello == "proprietario" else None
        if not i:
            return None
        from .strumenti import quando_a_parole

        return f"{i['testo'][:1].upper()}{i['testo'][1:]}: {quando_a_parole(i['quando'])}."
    if intento == "chiamami_ora":
        from . import strumenti

        if ctx is None or ctx.livello == "ospite":
            return None
        esito = str(await strumenti.da_dire("avvisi_telefono", {"azione": "chiama"}, ctx))
        return "Ti sto chiamando." if esito.startswith("Fatto") else None
    if intento == "domotica":
        from . import casa_voce

        m = DOMOTICA.fullmatch(frase)
        verbo, cosa = m.group("verbo"), m.group("cosa")
        dove = re.sub(r"^(del|della|dello|dell|dei|delle|in|nel|nella|di|a|al|alla) ", "", (m.group("dove") or "").strip())
        tutti = bool(m.group("tutti")) or dove in ("casa", "tutta la casa", "tutte le stanze")
        if dove in ("casa", "tutta la casa", "tutte le stanze"):
            dove = ""
        luce_o_presa = not re.match(r"tapparell|serrand|persian|avvolgibil", cosa)
        if re.match(r"(accend|riaccend)", verbo) or (luce_o_presa and re.match(r"apri", verbo)):  # «apri la luce»
            azione = "accendi"
        elif re.match(r"spegn", verbo) or (luce_o_presa and re.match(r"chiud", verbo)):
            azione = "spegni"
        elif re.match(r"(apri|alza|tira su)", verbo):
            azione = "apri"
        elif re.match(r"(chiud|abbass|tira gi)", verbo):
            azione = "chiudi"
        else:
            azione = "ferma"
        valore = None
        if m.group("quanto") and not luce_o_presa:
            numero = re.search(r"\d{1,3}", m.group("quanto"))
            valore, azione = (int(numero.group()) if numero else 50), "posizione"
        return await casa_voce.esegui({"azione": azione, "dispositivo": cosa, "stanza": dove, "tutti": tutti, "valore": valore}, ctx)
    if intento == "casa_voce":
        from . import casa_voce

        cosa = casa_voce.capisci(frase)
        return await casa_voce.esegui(cosa, ctx) if cosa else None
    if intento == "casa_regola":
        from . import casa_regole, strumenti

        pezzi = casa_regole.capisci(frase)
        if not pezzi:
            return None
        esito = str(await strumenti.da_dire("casa", {"azione": "automazione", "quando": pezzi[0], "se": pezzi[1], "fai": pezzi[2]}, ctx))
        if not esito.startswith("Automazione creata"):
            return None  # manca qualcosa (quale porta?): lo chiede il cervello
        return "Fatto. " + esito.split(": ", 1)[1].replace(" → ", ": ")
    if intento in ("arrivi_chi", "arrivi_leggi"):
        from . import arrivi, permessi

        if not permessi.puo(ctx, "messaggi_leggere"):
            return f"Mi dispiace, questo non posso dirtelo: il permesso lo dà {config.NOME_UTENTE} dall'app del telefono."
        chi = ""
        if intento == "arrivi_leggi":
            chi = (ARRIVI_LEGGI.fullmatch(frase).group("chi") or "").strip()
        tipo = "email" if re.search(r"\b(email|mail|posta)\b", frase) else "whatsapp" if "whatsapp" in frase else ""
        if tipo == "email":
            from . import posta_gmail

            if posta_gmail.collegata():
                return None  # la casella vera, divisa tra importanti e no: ci pensa il cervello con posta controlla
        else:  # le chat ancora da leggere, chieste a WhatsApp
            detto = await arrivi.chi_ha_scritto(tipo, chi, intento == "arrivi_leggi", ctx.canale)
            if ctx.canale != "telefono":
                return detto
            return {"testo": detto, "ui": [{"tipo": "telefono", "etichetta": "💬 Apri WhatsApp", "link": "https://wa.me/"}]}
        elenco = arrivi.ultimi(3 if intento == "arrivi_leggi" else 8, tipo, chi, datetime.now().timestamp() - 24 * 3600)
        if not elenco:  # niente di oggi nel registro (le notifiche di Gmail sono spente): il cervello apre la casella e guarda
            return None
        def app(x):  # WhatsApp, SMS, Telegram… (anche dall'app del telefono), chiamata persa, oppure email
            return "chiamata persa" if x["tipo"] == "chiamata" else arrivi.APP_MESSAGGI.get(x["tipo"], ("", "email"))[1]
        if intento == "arrivi_chi":
            nomi = []
            for x in reversed(elenco):
                etichetta = f"{x['mittente']} ({app(x)})"
                if etichetta not in nomi:
                    nomi.append(etichetta)
            cercato = any(x["tipo"] == "chiamata" for x in elenco)  # con una chiamata persa: «cercato», non «scritto»
            return ("Ti hanno cercato: " if cercato else "Ti hanno scritto: ") + ", ".join(nomi[:6]) + "."
        righe = [f"Alle {datetime.fromtimestamp(x['ts']).strftime('%H:%M')} {x['mittente']} "
                 f"({app(x)}): «{x['testo']}»" for x in elenco]
        return " ".join(righe)
    if intento == "rispondi_ultimo":
        from . import arrivi, cellulare, strumenti

        destinatario = arrivi.ultimo_mittente("whatsapp")
        trovato = re.match(r"\W*(morgana\W+)?(rispondigli|rispondile|rispondi(gli|le)?\s+pure|scrivigli|scrivile)\W+"
                           r"(che\s+|di\s+)?(?P<testo>.+)", frase, re.I | re.S)
        ultimo = next((a for a in reversed(arrivi.ultimi(30, dal=datetime.now().timestamp() - arrivi.RECENTI)) if a.get("tipo") in arrivi.APP_MESSAGGI
                       and a.get("tipo") != "chiamata"), None)  # a una chiamata persa non si «risponde» per iscritto
        if trovato and ultimo and ultimo.get("da_telefono") and cellulare.collegato():
            # arrivato sul telefono (WhatsApp, SMS, Telegram): si risponde dalla notifica del telefono, con il sì
            testo_messaggio = trovato.group("testo").strip()
            return await strumenti.da_dire("cellulare", {"azione": "rispondi", "a": ultimo["mittente"],
                                                        "testo": testo_messaggio[0].upper() + testo_messaggio[1:]}, ctx)
        if not destinatario or not trovato:
            return None  # non so a chi: decide il cervello (chiederà a chi)
        testo_messaggio = trovato.group("testo").strip()
        testo_messaggio = testo_messaggio[0].upper() + testo_messaggio[1:]
        return await strumenti.da_dire("messaggio", {"app": "WhatsApp", "destinatario": destinatario,
                                                    "testo": testo_messaggio}, ctx)
    if intento.startswith("discord_") and intento != "discord_canale":  # i canali vocali
        from . import discord_vocali, strumenti

        if ctx is None or strumenti.LIVELLI.get(ctx.livello, 0) < strumenti._LIVELLO_MINIMO["discord"]:
            return None  # chi non può comandare il PC: lo spiega il cervello
        return await discord_vocali.a_voce(intento[8:], frase, ctx)
    if intento == "discord_canale":
        from . import computer, finestre, strumenti

        if ctx.canale == "telefono" or strumenti.LIVELLI.get(ctx.livello, 0) < strumenti._LIVELLO_MINIMO["computer"]:
            return None  # dal telefono, o da chi non può comandare il PC: decide il cervello (che sa spiegarlo)
        nome = DISCORD_CANALE.fullmatch(frase).group("nome").strip()
        f = await asyncio.to_thread(finestre.prepara_app, "discord", computer.apri_app)
        if not f:
            return "Non riesco ad aprire Discord."
        await asyncio.to_thread(finestre.apri_chat_discord, f.hwnd, nome)
        return f"Fatto: su Discord ho cercato «{nome}» e l'ho aperto."
    if intento == "apri_sito":
        from . import strumenti
        cosa = APRI_SITO.fullmatch(frase).group("cosa")
        if cosa in SITI:
            nome, indirizzo = SITI[cosa]
            esito = await strumenti.da_dire("computer", {"azione": "apri", "valore": indirizzo}, ctx)
        else:
            nome = "la posta"
            servizio = "outlook" if "outlook" in cosa else "gmail" if re.match(r"g ?mail", cosa) else ""
            esito = await strumenti.da_dire("posta", {"azione": "apri", "servizio": servizio}, ctx)
        # non riuscito (o non permesso a chi parla): ci pensa il cervello, che sa spiegarlo
        return frasi.frase("aperto", nome=nome) if str(esito).startswith("Ho aperto") else None
    if intento in ("buongiorno", "uscita", "rientro", "notte"):
        from . import cervello, permessi, scene

        if intento in ("uscita", "notte") and await musica._sessione(solo_attive=True):
            await musica.comando("pausa")  # esci o vai a dormire: la musica si ferma
        testo = await cervello.protocollo(intento, con_arrivi=ctx is not None and permessi.puo(ctx, "messaggi_leggere"))
        try:  # la scena dell'utente per quel momento, o «è rimasta accesa la luce in cucina: spengo?»
            dopo = await scene.dopo_protocollo(intento, ctx)
        except Exception as e:  # noqa: BLE001
            log.warning("Casa dopo il protocollo %s non riuscita: %s", intento, e)
            dopo = ""
        return f"{testo} {dopo}".strip()
    if intento == "ricorda_luogo":
        from . import cellulare, strumenti

        m = RICORDA_LUOGO.fullmatch(pulisci(frase))
        if not m or not cellulare.collegato():
            return None  # senza l'app collegata: ci pensa il cervello (spiega o mette un promemoria)
        momento = m.group("momento") or m.group("momento2") or ""
        # la cosa con le parole originali (maiuscole, accenti): si cerca nel testo com'era
        cosa = (m.group("cosa") or m.group("cosa2") or "").strip()
        originale = re.search(r"\W+".join(map(re.escape, cosa.split())), frase, re.I) if cosa else None
        cosa = originale.group(0) if originale else cosa
        stato = "uscita" if momento.startswith("esc") else "arrivo"
        return await strumenti.da_dire("cellulare", {"azione": "ricorda_luogo", "testo": cosa, "stato": stato}, ctx)
    if intento in ("guida_si", "guida_no"):
        from . import cellulare, permessi

        if ctx is None or not permessi.puo(ctx, "messaggi_leggere"):
            return None
        if intento == "guida_no":
            cellulare.guida(False)
            return "Modalità guida spenta: i messaggi tornano come prima."
        if not cellulare.collegato():
            return ("La modalità guida funziona con l'app Morgana sul telefono collegata: aprila una volta e riprova.")
        cellulare.guida(True)
        return ("Modalità guida: i messaggi che arrivano te li leggo io dal telefono, con la mia voce. Guida tranquillo; "
                "si spegne da sola tra tre ore o quando arrivi a casa.")
    if intento == "settimana":
        from . import settimana

        if ctx is None or ctx.livello != "proprietario":
            return None  # sono fatti suoi: con un ospite decide il cervello
        return await settimana.resoconto()
    if intento == "mese":
        from . import mese

        if ctx is None or ctx.livello != "proprietario":
            return None  # sono fatti suoi: con un ospite decide il cervello
        return await mese.resoconto(scorso="scorso" in frase)
    if intento == "telefono_appunti":
        import asyncio as _asyncio

        import pyperclip

        from . import cellulare

        if not cellulare.collegato() or getattr(ctx, "canale", "pc") != "pc":
            return None  # niente app collegata (o detto dal telefono): ci pensa il cervello
        testo = ((await _asyncio.to_thread(pyperclip.paste)) or "").strip()
        if not testo:
            return "Negli appunti del PC non c'è niente da mandare."
        if re.fullmatch(r"https?://\S+", testo):
            r = await cellulare.comanda("apri_link", {"url": testo})
            return frasi.frase("link_telefono") if r["ok"] else r["testo"]
        r = await cellulare.comanda("copia", {"testo": testo[:5000]})
        return r["testo"]
    if intento == "trova_telefono":
        from . import cellulare

        if not cellulare.collegato():
            return None  # niente app collegata: il cervello spiega come installarla
        stato = "basta" if re.search(r"basta|smetti", frase) else "suona"
        r = await cellulare.comanda("trova", {"stato": stato})
        return r["testo"]
    if intento == "riattacca_telefono":
        # «Morgana, riattacca» detto al PC durante una telefonata (anche in vivavoce): l'app la chiude. Durante una
        # telefonata il telefono non lascia sentire la voce alle altre app: per questo lo si chiede al PC.
        from . import cellulare, strumenti

        if not cellulare.collegato() or (ctx is not None and strumenti.LIVELLI.get(ctx.livello, 0) < 1):
            return None  # niente app collegata, o una voce che non può: decide il cervello
        r = await cellulare.comanda("riattacca", {}, attesa=8)
        return r["testo"]
    if intento.startswith("da_sola_"):  # quello che fa da sola, quello che impara guardando, le abitudini
        from . import da_sola

        return await da_sola.a_voce(intento[8:], frase, ctx) if ctx is not None and ctx.livello == "proprietario" else None
    if intento == "regia_apri":  # il montaggio dei video (regia.py)
        return {"testo": "Eccola: scegli il video e togli dal testo le parole che non vuoi.", "ui": [{"tipo": "regia_apri"}]} if ctx is not None and ctx.livello == "proprietario" else None
    if intento.startswith(("offerte_", "social_")):  # giochi gratis e sconti, i post e le novità dei social
        from . import offerte, social

        nome, cosa = intento.split("_", 1)
        return await {"offerte": offerte, "social": social}[nome].a_voce(cosa, frase, ctx) if ctx is not None and ctx.livello == "proprietario" else None
    if intento.startswith("funzioni_"):  # mettere via, riprendere, fare pulizia
        from . import funzioni

        return await funzioni.a_voce(intento[9:], frase) if ctx is not None and ctx.livello == "proprietario" else None
    if intento in ("crescita", "domande", "domande_si", "domande_no"):  # cosa ha cambiato di sé, e cosa aspetta da lui
        from . import approvazioni, crescita

        if ctx is None or ctx.livello != "proprietario":
            return None
        if intento == "crescita":
            return crescita.a_voce()
        if intento == "domande":
            return approvazioni.a_voce()
        approvazioni.imposta_telefono(intento == "domande_si")
        return ("Va bene: quando mi serve il tuo sì te lo chiedo anche sul telefono, con i pulsanti." if intento == "domande_si"
                else "Va bene: le domande te le faccio solo sul PC.")
    if intento == "novita":
        from . import conoscenze

        righe = conoscenze.righe_fresche()
        if not righe or ctx is None or ctx.livello != "proprietario":
            return None  # niente di pronto (o non è l'utente): ci pensa il cervello, con le notizie
        testo = "Le novità di oggi per te: " + " ".join(r["testo"].rstrip(".") + "." for r in righe[:3])
        if len(righe) > 3:
            testo += f" Ne ho altre {len(righe) - 3}: chiedimi «le altre novità»."
        return testo
    if intento == "presentazione":
        return presentazione_formale()
    if intento in ("creatore", "chi_sei"):
        import random

        c, n = config.CREATORE, config.NOME_UTENTE
        if intento == "creatore":
            return random.choice([
                f"Mi ha creata {c}. Voce, ologramma, memoria: ogni pezzo di me l'ha voluto lui.",
                f"{c[:1].upper() + c[1:]}: è lui il mio creatore, e ne vado piuttosto fiera. Il nome lo tiene per sé.",
                f"Mi ha costruita {c}, pezzo dopo pezzo. Io ci ho messo il carattere.",
            ])
        return random.choice([
            f"Sono Morgana, l'assistente personale di {n}. Mi ha creata {c}: vivo nel suo computer e lo seguo anche sul telefono.",
            f"Morgana, piacere. Mi ha creata {c} e mi occupo di tutto quello che serve a {n}: casa, PC, agenda, messaggi e qualche battuta.",
        ])
    if intento == "carattere":
        from . import carattere

        if ctx.livello != "proprietario":
            return None  # come parla lo sceglie l'utente
        cambio = carattere.capisci(frase)
        carattere.imposta(**cambio)
        return carattere.detto(cambio)
    if intento.startswith("gioco_") or intento == "clip":
        return await _esegui_gioco(intento, frase, ctx)
    if intento == "scena":
        from . import scene

        esito = await scene.esegui(frase, ctx)
        return None if esito.startswith("NON FATTO") else esito
    if intento == "timer":
        secondi = durata(frase)
        if not secondi:
            return None
        parole = _durata_a_parole(secondi)
        memoria.aggiungi_impegno(f"il timer di {parole} è finito", time.time() + secondi)
        return frasi.frase("timer", durata=parole)
    if intento == "promemoria_alle":
        if ctx is None or ctx.livello == "ospite":
            return None  # i permessi li controlla il cervello con lo strumento
        from . import quando, strumenti

        momento, ripeti = quando.dalle_parole(frase)
        cosa = cosa_promemoria(frase)
        if not momento or not cosa:
            return None
        if ctx.canale == "telefono" and re.search(r"\bsveglia\b", frase.lower()):
            return None  # dal telefono la sveglia è quella vera del telefono: ci pensa lo strumento cellulare
        chiamata = bool(re.search(r"svegliami|\bsveglia\b|chiamami|telefonami|squill", frase.lower()))
        return await strumenti._promemoria({"azione": "imposta", "testo": cosa, "ripeti": ripeti, "chiamata": chiamata,
                                            "quando": time.strftime("%Y-%m-%d %H:%M", time.localtime(momento))}, ctx)
    if intento == "promemoria_tra":
        m = PROMEMORIA_TRA.fullmatch(frase)
        quanto = m.group("quanto") or m.group("quanto2") or ""
        secondi = durata(quanto)
        cosa = (m.group("prima") or m.group("dopo") or m.group("dopo2") or "").strip()
        if not secondi or not cosa:
            return None
        # «di girare la pasta» -> «girare la pasta»; «che devo chiamare» -> «devi chiamare»
        cosa = re.sub(r"^(di|che|per) ", "", cosa)
        cosa = re.sub(r"^devo\b", "devi", cosa)
        memoria.aggiungi_impegno(cosa, time.time() + secondi)
        return f"Va bene: tra {_durata_a_parole(secondi)} ti ricordo di {cosa}." if not cosa.startswith("devi") else \
            f"Va bene: tra {_durata_a_parole(secondi)} ti ricordo che {cosa}."
    if intento == "lista_aggiungi":
        voci = _voci(LISTA_AGGIUNGI.fullmatch(frase).group("voci"))
        nuove = memoria.aggiungi_a_lista("spesa", voci)
        testo = (f"Aggiunto alla spesa: {', '.join(nuove)}." if nuove else "C'era già, nella lista della spesa.")
        return {"testo": testo, "ui": [{"tipo": "lista", "lista": "spesa", "voci": memoria.voci_lista_con_id("spesa")}]}
    if intento == "lista_leggi":
        voci = memoria.voci_lista("spesa")
        testo = (f"Nella lista della spesa: {', '.join(voci)}." if voci else "La lista della spesa è vuota.")
        return {"testo": testo, "ui": [{"tipo": "lista", "lista": "spesa", "voci": memoria.voci_lista_con_id("spesa")}]}
    if intento == "visore_chiudi":
        return {"testo": frasi.frase("visore_chiuso"), "ui": [{"tipo": "chiudi_visore"}]}
    if intento == "visore_apri":
        if cosa_nel_visore and cosa_nel_visore():
            return "Il visore è già aperto: cosa ci metto adesso?"
        return ("Il visore si apre con qualcosa dentro: cosa vuoi vederci? Per esempio YouTube, la posta, una mappa, "
                "il meteo o le notizie.")
    if intento == "visore_misura":
        trovato = VISORE_MISURA.fullmatch(frase)
        if trovato.group("normale"):
            fattore = 0
        else:
            verso = trovato.group("verso") or trovato.group("verso2") or trovato.group("verbo") or ""
            fattore = 1.25 if re.match(r"grand|gross|larg|ingrand|allarg", verso) else 0.8
        return (await misura_visore(fattore) if misura_visore else "") or None
    if intento == "visore_video":
        scelta = VIDEO_NUMERO.fullmatch(frase).group("n")
        n = int(scelta) if scelta.isdigit() else ORDINALI.get(scelta, 1)
        titolo = await video_numero(n) if video_numero else ""
        return frasi.frase("video", titolo=titolo) if titolo else None  # non trovato: ci pensa il cervello
    if intento in ("schermo_intero", "schermo_intero_no") or intento == "torna_in_grande" and e_intero and e_intero():
        si = intento == "schermo_intero"
        if si and finestra_visibile and not finestra_visibile() and re.fullmatch("(metti )?" + _TUTTO, frase) and "schermo" in frase and "modalit" not in frase:
            return None  # detto e basta, con la finestra non in vista: può parlare di un video o di un altro programma
        if not schermo_intero or not await schermo_intero(si):
            return None
        return frasi.frase("schermo_intero" if si else "schermo_intero_no")
    if intento == "torna_in_grande":
        from . import strumenti

        await strumenti.da_dire("morgana", {"azione": "mostra"}, ctx)
        return frasi.frase("torna_in_grande")
    if intento == "sottofondo":  # la finestra si nasconde dopo la risposta; l'ascolto resta acceso
        return {"testo": frasi.frase("sottofondo"),
                "ui": [{"tipo": "chiudi_visore"}, {"tipo": "nascondi"}]}
    if intento in ("trading_stato", "trading_ferma", "trading_avvia"):
        from . import trading

        trading.prepara()
        if intento != "trading_stato":
            trading.imposta_attivo(intento == "trading_avvia")
        inizio = {"trading_ferma": "Trading automatico in pausa. ", "trading_avvia": "Trading automatico ripartito. "}
        return {"testo": inizio.get(intento, "") + trading.riepilogo(), "ui": [{"tipo": "trading"}]}
    if intento == "cambia_voce":
        import difflib

        from . import voce

        detto = CAMBIA_VOCE.fullmatch(frase).group("nome").replace(" ", "")
        if re.fullmatch(r"(di|da)?(eleven|11|leven|elven)(labs?|lab|lap|laps|lebs)?", detto):  # «usa la voce ElevenLabs»
            if not voce.eleven_chiave():
                return {"testo": "Per parlare con ElevenLabs mi serve la tua chiave: incollala qui, nella schermata "
                                 "delle chiavi.", "ui": [{"tipo": "chiavi"}]}
            voce.accendi_eleven(True)
            return f"Fatto: da ora parlo con la voce di ElevenLabs{', ' + voce.eleven_voce_nome() if voce.eleven_voce_nome() else ''}."
        if re.fullmatch(r"(di|da)?(prima|sempre|pc|delpc|computer|delcomputer|vecchia|solita)", detto):
            voce.accendi_eleven(False)
            return "Fatto: torno a parlare con la mia voce di prima."
        # «usa una voce italiana»: una madrelingua dalla libreria di ElevenLabs, senza accento straniero
        if re.fullmatch(r"(piu)?(italiana|italiano|madrelingua|senzaaccento|senzaccento)(madrelingua|vera)?", detto) \
                and voce.eleven_chiave():
            ok, testo = await voce.eleven_aggiungi_italiana()
            return (f"Fatto: da ora parlo con {testo}, una voce italiana madrelingua. Ti piace? Le altre le senti in "
                    "Impostazioni → Voce.") if ok else testo
        nomi = {v.lower(): v for v in voce.voci_locali() if v != "predefinita"}
        eleven = {v["nome"].lower().replace(" ", ""): v for v in voce.eleven_voci_note() if v["nome"]}
        simile = difflib.get_close_matches(detto, list(nomi) + list(eleven), n=1, cutoff=0.6)
        if not simile:
            return None  # non è una delle voci: ci pensa il cervello
        if simile[0] in eleven and (simile[0] not in nomi or voce.eleven_accesa()):
            scelta = eleven[simile[0]]
            voce.imposta_voce_eleven(scelta["id"], scelta["nome"])
            voce.accendi_eleven(True)
            return f"Fatto: da ora parlo con la voce {scelta['nome']} di ElevenLabs. Ti piace?"
        voce.accendi_eleven(False)
        voce.imposta("locale", nomi[simile[0]])
        return f"Fatto: da ora parlo con la voce {nomi[simile[0]]}. Ti piace?"
    if intento in ("gioco_lobby", "gioco_partita"):
        from . import giochi_attivi

        testo = giochi_attivi.sono_in_lobby() if intento == "gioco_lobby" else giochi_attivi.comincia_la_partita()
        await giochi_attivi.aggiorna()  # subito, senza aspettare il controllo dei 5 secondi
        return testo
    if intento == "altro_schermo":
        if ctx.canale != "pc" or not sposta_su_schermo:
            return None
        from . import finestre, mani

        chi, quale = altro_schermo(frase)
        hwnd, nome = None, "mi"
        if chi == "davanti":
            davanti_hwnd = finestre.user32.GetForegroundWindow()
            if mani._titolo(davanti_hwnd) not in mani.TITOLI_MORGANA:  # davanti c'è Morgana: allora è lei
                f = await asyncio.to_thread(finestre.finestra_precedente)
                if not f:
                    return None
                hwnd, nome = f.hwnd, (f.titolo or "la finestra")[:40]
        esito = await asyncio.to_thread(sposta_su_schermo, hwnd, quale)
        if esito.get("gia"):
            return "Sono già su quello schermo." if hwnd is None else f"{nome} è già su quello schermo."
        if esito.get("ok"):
            dove = esito.get("dove") or "sull'altro schermo"
            return f"Eccomi, {dove}." if hwnd is None else f"Fatto: {nome} adesso è {dove}."
        return esito.get("messaggio") or None
    if intento in ("finestra_desktop", "finestra_rimetti"):
        if ctx.canale != "pc":
            return None
        from . import mani

        esito = await asyncio.to_thread(mani.riduci_tutte if intento == "finestra_desktop" else mani.riapri_tutte)
        if not esito.get("ok"):
            return ("Non ci sono finestre da abbassare: il desktop è già libero." if intento == "finestra_desktop"
                    else "Non ho finestre abbassate da rimettere su.")
        n = esito["quante"]
        if intento == "finestra_desktop":
            return f"Ecco il desktop: ho abbassato {'una finestra' if n == 1 else f'{n} finestre'}. Per riaverle: «rimetti le finestre»."
        return f"Fatto, {'la finestra è tornata' if n == 1 else f'le {n} finestre sono tornate'} com'era{'' if n == 1 else 'no'}."
    if intento in ("finestra_meta", "finestra_davanti", "finestra_angolo"):
        if ctx.canale != "pc":
            return None
        from . import finestre, mani

        f = await asyncio.to_thread(finestre.finestra_precedente)  # la prima finestra che non è Morgana
        if not f:
            return None
        nome = (f.titolo or "la finestra")[:40]
        if intento == "finestra_meta":
            esito = await asyncio.to_thread(mani.affianca, 0.5, 0.5, -1 if "sinistra" in frase else 1, False, f.hwnd)
            return f"Fatto: «{nome}» {esito.get('dove', '')}." if esito.get("ok") else None
        if intento == "finestra_davanti":
            vuole = not re.search(r"\b(togli|leva|non|sblocca|libera)\b", frase)
            gia = bool(mani.user32.GetWindowLongW(f.hwnd, mani.GWL_EXSTYLE) & mani.WS_EX_TOPMOST)
            if gia == vuole:
                return f"«{nome}» è già {'sempre davanti' if vuole else 'una finestra normale'}."
            esito = await asyncio.to_thread(mani.fissa, 0.5, 0.5, False, f.hwnd)
            if not esito.get("ok"):
                return None
            return (f"«{nome}» adesso resta sempre davanti alle altre." if esito.get("fissata")
                    else f"«{nome}» non è più sempre davanti.")
        torna = bool(re.search(r"\b(rimetti|riporta|torna|tornare)\b", frase))
        if torna and f.hwnd not in mani._angolini:
            sua = next((h for h in reversed(list(mani._angolini)) if mani.user32.IsWindow(h)), None)  # l'ultima
            if not sua:
                return "Non ho finestre nell'angolino da rimettere a posto."
            f = finestre.Finestra(sua, mani._titolo(sua), 0, "")
            nome = (f.titolo or "la finestra")[:40]
        elif not torna and f.hwnd in mani._angolini:
            return f"«{nome}» è già nell'angolino. Per rimetterla com'era: «rimetti la finestra normale»."
        angolo = ("alto" if re.search(r"\balto\b", frase) else "basso") + ("_sinistra" if "sinistra" in frase else "_destra")
        esito = await asyncio.to_thread(mani.angolino, 0.5, 0.5, False, f.hwnd, angolo)
        if not esito.get("ok"):
            return None
        return (f"Ecco «{nome}» piccola nell'angolino, sempre davanti. Per rimetterla com'era: «rimetti la finestra normale»."
                if esito.get("angolino") else f"«{nome}» è tornata com'era.")
    if intento == "mani_indica":
        if ctx.canale != "pc":
            return None
        domanda = "Cos'è quello che ho in mano?" if "mano" in frase else "Cos'è quello che sto indicando?"
        return {"testo": "Fammi vedere…", "ui": [{"tipo": "mani_indica", "domanda": domanda}]}
    if intento.startswith("finestra_"):
        if ctx.canale != "pc":
            return None
        from . import finestre, mani, strumenti

        davanti_hwnd = finestre.user32.GetForegroundWindow()
        if intento == "finestra_riduci" and mani._titolo(davanti_hwnd) in mani.TITOLI_MORGANA:
            # davanti c'è Morgana stessa: «riduci la schermata» = mettiti in sottofondo
            return {"testo": frasi.frase("sottofondo"), "ui": [{"tipo": "chiudi_visore"}, {"tipo": "nascondi"}]}
        f = await asyncio.to_thread(finestre.finestra_precedente)  # la prima finestra che non è Morgana
        if not f:
            return None
        if intento == "finestra_misura":
            piu = bool(re.search(r"ingrandisc|allarg|grande|larga", frase))
            if finestra_misura and await asyncio.to_thread(finestra_misura, f.hwnd, 1.2 if piu else 0.83):
                return f"Ecco, {(f.titolo or 'la finestra')[:40]} un po' più {'grande' if piu else 'piccola'}."
            return None
        if intento == "finestra_chiudi" and ctx.livello != "proprietario":
            return None  # chiudere è delicato: ci pensa il cervello (che chiede il codice del PC se serve)
        azione = {"finestra_riduci": mani.riduci, "finestra_ingrandisci": mani.ingrandisci,
                  "finestra_chiudi": mani.chiudi}[intento]
        esito = await asyncio.to_thread(azione, 0.5, 0.5, False, f.hwnd)
        if not esito.get("ok"):
            return None
        titolo = (esito.get("titolo") or f.titolo)[:50]
        if intento == "finestra_riduci":
            return frasi.frase("finestra_ridotta", titolo=titolo)
        if intento == "finestra_ingrandisci":
            return frasi.frase("finestra_grande" if esito.get("ingrandita") else "finestra_normale", titolo=titolo)
        return frasi.frase("finestra_chiusa", titolo=titolo)
    if intento.startswith("scrivania_"):
        return await _fai_scrivania(intento, frase, ctx)
    if intento.startswith("mani_"):
        from . import strumenti

        argomenti = {"mani_finestre": {"azione": "finestre"}, "mani_modella": {"azione": "modella"},
                     "mani_modello": {"azione": "modella", "modello": True}, "mani_ferma": {"azione": "ferma"}}[intento]
        esito = await strumenti.da_dire("mani", argomenti, ctx)
        return esito if ctx.ui or ctx.codice_chiesto else None
    if intento == "controllo":
        from . import strumenti

        esito = await strumenti.da_dire("controllo", {}, ctx)
        return None if str(esito).startswith(("Errore", "Chi sta parlando")) else esito
    if intento == "ora":
        return frasi.frase("ora", ora=f"{adesso.hour} e {adesso.minute:02d}" if adesso.minute else f"{adesso.hour} in punto")
    if intento == "data":
        return f"Oggi è {sapere.oggi_a_parole(adesso)}."
    if intento in ("volume_su", "volume_giu", "muto", "voce", "volume"):
        numero = re.search(r"\d{1,3}", frase)
        azione = {"volume_su": "su", "volume_giu": "giu", "muto": "muto", "voce": "voce", "volume": "imposta"}[intento]
        return await asyncio.to_thread(musica.volume, azione, float(numero.group()) if numero else None)
    if intento == "cosa_suona":
        brano = await musica.cosa_suona()
        if not brano or not brano["titolo"]:
            return "Al momento non sta suonando niente."
        return f"{'Sta suonando' if brano['suona'] else 'In pausa'} {musica.descrivi(brano)}, su {brano['app']}."
    if intento == "play":
        return await musica.metti_musica()
    # pausa, avanti, indietro: solo se c'è davvero della musica da comandare (altrimenti «vai avanti» era un'altra cosa)
    if not await musica._sessione():
        return None
    return await musica.comando(intento)

"""Messaggi spontanei di Morgana (pause, allarmi del PC, promemoria) verso lo schermo del PC e l'app sul telefono."""
import logging

from . import memoria, voce

log = logging.getLogger("morgana.avvisi")
clienti = set()          # finestre collegate: l'app sul PC e le app sui telefoni aperte
telefoni = set()         # quelle sui telefoni (per le chiamate: squillano solo lì)
al_notificare = None     # la imposta main: mostra l'HUD (o la finestra) quando Morgana dice qualcosa da sola


async def notifica(testo: str, categoria: str = "avviso", parla: bool = True,
                   conferma: bool = False, azioni: list | None = None, mostra: bool = True, ui: list | None = None,
                   telefono: str | None = None, detto: str | None = None, ricorda: str | None = None,
                   azioni_telefono: list | None = None):
    """Gli avvisi arrivano alle finestre del PC (la chat del telefono è separata: lì arrivano con `telefono`).
    `mostra=False`: solo nella chat, senza aprire l'HUD (es. le operazioni del trading simulato).
    `telefono`: «importante» o «chiamata» = arriva anche sull'app di Morgana nel cellulare, anche ad app chiusa (vedi
    telefono_push: le chiamate sempre, gli importanti solo se l'utente non è al PC).
    `detto`: a voce una frase diversa da quella scritta (es. «Messaggio da Mamma.», con il testo solo nella chat).
    `azioni_telefono`: i pulsanti della notifica sul telefono (al tocco la richiesta va a Morgana, es. «✅ Fatto»).
    `ricorda`: cosa resta nella conversazione che il cervello rilegge (i testi scritti da altri non ci vanno: vedi
    arrivi); "" = niente, c'è già."""
    if ricorda != "":
        memoria.aggiungi_messaggio("pc", "assistant", testo if ricorda is None else ricorda)
    from . import utilita

    if utilita.in_silenzio(categoria) and telefono != "chiamata":  # «non disturbare»: scritto in chat, in silenzio
        parla, mostra, telefono = False, False, None
    if telefono:
        from . import telefono_push

        foto = next((u.get("url") for u in ui or [] if u.get("tipo") == "immagine"), None)
        try:
            # «sempre»: arriva sul telefono anche se l'utente è al PC (es. la foto dello schermo che ha chiesto)
            await telefono_push.invia(testo, "importante" if telefono == "sempre" else telefono,
                                      forza=telefono in ("chiamata", "sempre"), immagine=foto, azioni=azioni_telefono)
        except Exception as e:  # noqa: BLE001
            log.warning("Avviso al telefono non partito: %s", e)
    from . import concentrazione

    if parla and concentrazione.silenzia(categoria):  # durante lo studio: scritto in chat, senza parlare
        parla = False
    if al_notificare and mostra:
        try:
            al_notificare()
        except Exception as e:
            log.warning("Non riesco a mostrare l'avviso: %s", e)
    # con la stessa voce (in diretta) delle risposte; `parla=False` resta muto: solo scritto in chat
    audio_parti = await voce.sintetizza_parti(detto or testo) if parla and clienti else []
    pacchetto = {"tipo": "notifica", "categoria": categoria, "testo": testo, "parla": parla,
                 "audio_parti": audio_parti, "conferma": conferma, "azioni": azioni or [],
                 "ui": ui or []}  # es. l'immagine o la canzone fatta dopo la partita (modalità gioco)
    # solo nelle finestre del PC: la chat del telefono è separata.
    # Al telefono gli avvisi arrivano da telefono_push, quando servono davvero (sei via dal PC, o è una chiamata)
    await invia_al_pc(pacchetto)


async def invia_al_pc(pacchetto: dict):
    for ws in list(clienti - telefoni):
        try:
            await ws.send_json(pacchetto)
        except Exception:
            clienti.discard(ws)


async def invia_a_tutti(pacchetto: dict):
    for ws in list(clienti):
        try:
            await ws.send_json(pacchetto)
        except Exception:
            clienti.discard(ws)
            telefoni.discard(ws)

"""Download dei modelli grandi che riprende da dove si era fermato (anche dopo un riavvio del PC): ogni file si scarica
con un nome fisso «.parziale» e, se si interrompe, si chiede al server solo la parte che manca. Con una linea lenta
(i modelli sono da 6 a 10 GB) non si perdono ore di download a ogni spegnimento.

Lo usa il programma della scheda video (voce_locale_server.py) per i modelli del 3D e dei video.
"""
import fnmatch
import os
import time

import httpx

INDIRIZZO = "https://huggingface.co/{repo}/resolve/main/{file}"
PEZZO = 4 * 1024 * 1024


def file_del_modello(repo: str, schemi=None) -> list[tuple[str, int]]:
    """(nome, dimensione) dei file del modello che servono (`schemi` come allow_patterns di Hugging Face)."""
    from huggingface_hub import HfApi

    info = HfApi().model_info(repo, files_metadata=True)
    return [(f.rfilename, f.size or 0) for f in info.siblings
            if not schemi or any(fnmatch.fnmatch(f.rfilename, s) for s in schemi)]


def scarica_file(repo: str, nome: str, dimensione: int, cartella: str, avvisa=print):
    destinazione = os.path.join(cartella, *nome.split("/"))
    if os.path.exists(destinazione) and (not dimensione or os.path.getsize(destinazione) == dimensione):
        return  # già scaricato
    os.makedirs(os.path.dirname(destinazione), exist_ok=True)
    parziale = destinazione + ".parziale"
    while True:
        gia = os.path.getsize(parziale) if os.path.exists(parziale) else 0
        if dimensione and gia >= dimensione:
            break
        intestazioni = {"Range": f"bytes={gia}-"} if gia else {}
        with httpx.stream("GET", INDIRIZZO.format(repo=repo, file=nome), headers=intestazioni, follow_redirects=True,
                          timeout=httpx.Timeout(60, read=120)) as r:
            if r.status_code == 416:  # già tutto
                break
            r.raise_for_status()
            if gia and r.status_code != 206:  # il server non riprende: si ricomincia
                gia = 0
            with open(parziale, "ab" if gia else "wb") as f:
                ultimo = time.time()
                for blocco in r.iter_bytes(PEZZO):
                    f.write(blocco)
                    if time.time() - ultimo > 300:
                        avvisa(f"{repo}/{nome}: {f.tell() / 1e9:.2f} di {dimensione / 1e9:.2f} GB")
                        ultimo = time.time()
        if not dimensione:
            break
    os.replace(parziale, destinazione)


class GiaInCorso(RuntimeError):
    """Un altro programma sta già scaricando questo modello (es. il download notturno mentre Morgana si accende)."""


def _blocca(cartella: str):
    """Un solo download per cartella: due programmi che scrivono lo stesso «.parziale» lo rovinerebbero. Il blocco
    lo toglie Windows da solo se il programma si chiude, anche all'improvviso."""
    import msvcrt

    os.makedirs(cartella, exist_ok=True)
    f = open(os.path.join(cartella, ".in_corso"), "a+")
    f.seek(0)
    try:
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        f.close()
        raise GiaInCorso(f"un altro programma sta già scaricando {os.path.basename(cartella)}") from None
    return f


def scarica_modello(repo: str, cartella: str, schemi=None, avvisa=print):
    """Tutto il modello nella cartella, poi il segno «.completo». Si può chiamare di nuovo: riprende."""
    import msvcrt

    blocco = _blocca(cartella)
    try:
        for nome, dimensione in file_del_modello(repo, schemi):
            for tentativo in range(1000):
                try:
                    scarica_file(repo, nome, dimensione, cartella, avvisa)
                    break
                except (httpx.HTTPError, OSError) as e:
                    avvisa(f"{repo}/{nome}: interrotto ({type(e).__name__}), riprendo tra 30 secondi")
                    time.sleep(30)
        open(os.path.join(cartella, ".completo"), "w").close()
    finally:
        blocco.seek(0)
        try:
            msvcrt.locking(blocco.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        blocco.close()

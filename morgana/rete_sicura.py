"""Quali indirizzi Morgana può aprire da sola sul web.

Le pagine da leggere, le fonti delle ricerche e le immagini trovate arrivano spesso da fuori (risultati di ricerca,
pagine, email): un indirizzo come http://127.0.0.1:8000/... o http://192.168.1.1/... farebbe arrivare la richiesta
dal PC stesso, dentro la rete di casa (Morgana, il router, le prese smart). Qui si lasciano passare solo i siti
pubblici: niente indirizzi del PC, della rete di casa o speciali, anche dopo un reindirizzamento.
"""
import asyncio
import ipaddress
import logging
import socket
from urllib.parse import urlsplit

import httpx

log = logging.getLogger("morgana.rete")

NOMI_DI_CASA = ("localhost", ".localhost", ".local", ".lan", ".home", ".internal", ".intranet", ".corp",
                ".home.arpa", ".ts.net")


class IndirizzoVietato(httpx.RequestError):
    """L'indirizzo porta al PC o alla rete di casa: non si apre."""


def ip_non_pubblico(ip: str) -> bool:
    try:
        indirizzo = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(indirizzo, ipaddress.IPv6Address):
        # ::ffff:127.0.0.1 e simili: vale l'indirizzo IPv4 che c'è dentro
        dentro = indirizzo.ipv4_mapped or (indirizzo.sixtofour if indirizzo.sixtofour else None)
        if dentro is not None:
            indirizzo = dentro
        elif indirizzo.packed[:12] == bytes.fromhex("0064ff9b0000000000000000"):  # NAT64
            indirizzo = ipaddress.IPv4Address(indirizzo.packed[12:])
    return (indirizzo.is_private or indirizzo.is_loopback or indirizzo.is_link_local or indirizzo.is_multicast
            or indirizzo.is_reserved or indirizzo.is_unspecified or not indirizzo.is_global)


def _motivo_nome(url: str) -> tuple[str | None, str]:
    """(motivo per cui non si apre, nome del sito da controllare)."""
    try:
        parti = urlsplit(url.strip())
    except ValueError:
        return "indirizzo non valido", ""
    if parti.scheme.lower() not in ("http", "https"):
        return "si aprono solo pagine web (http o https)", ""
    nome = (parti.hostname or "").rstrip(".").lower()
    if not nome:
        return "indirizzo non valido", ""
    if nome == "localhost" or nome.endswith(NOMI_DI_CASA):
        return "è un indirizzo del PC o della rete di casa", ""
    try:
        ipaddress.ip_address(nome.split("%", 1)[0])
        return ("è un indirizzo del PC o della rete di casa" if ip_non_pubblico(nome) else None), ""
    except ValueError:
        pass  # è un nome: si controlla dove porta
    if nome.isdigit() or nome.startswith("0x"):  # 2130706433 = 127.0.0.1 scritto come numero
        return "indirizzo non valido", ""
    return None, nome


def motivo_blocco(url: str) -> str | None:
    """Perché questo indirizzo non si apre (None = è un sito pubblico). Controlla anche dove porta il nome."""
    motivo, nome = _motivo_nome(url)
    if motivo or not nome:
        return motivo
    try:
        indirizzi = {r[4][0] for r in socket.getaddrinfo(nome, None)}
    except OSError:
        return None  # il nome non esiste: ci penserà la richiesta a fallire
    return "porta a un indirizzo del PC o della rete di casa" if any(map(ip_non_pubblico, indirizzi)) else None


async def motivo_blocco_async(url: str) -> str | None:
    motivo, nome = _motivo_nome(url)
    if motivo or not nome:
        return motivo
    try:
        risolti = await asyncio.get_running_loop().getaddrinfo(nome, None)
    except OSError:
        return None
    return "porta a un indirizzo del PC o della rete di casa" if any(ip_non_pubblico(r[4][0]) for r in risolti) else None


async def _controlla_richiesta(richiesta: httpx.Request):
    motivo = await motivo_blocco_async(str(richiesta.url))
    if motivo:
        log.warning("Pagina non aperta (%s): %s", motivo, richiesta.url.host)
        raise IndirizzoVietato(f"Non apro questo indirizzo: {motivo}.", request=richiesta)


def client(**opzioni) -> httpx.AsyncClient:
    """Un client per pagine che arrivano da fuori: ogni richiesta (anche dopo un reindirizzamento) viene controllata."""
    ganci = opzioni.pop("event_hooks", {}) or {}
    ganci = {**ganci, "request": [_controlla_richiesta, *ganci.get("request", [])]}
    return httpx.AsyncClient(event_hooks=ganci, **opzioni)

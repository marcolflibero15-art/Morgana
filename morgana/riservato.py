"""Dati segreti che non devono uscire dal PC: chiavi dei servizi, token, password scritte in un file, numeri di carta.

Quando Morgana legge un file, una pagina, un'email o gli appunti, quello che trova va al cervello online (Groq,
Google...): se dentro c'è una chiave o una password, al cervello arriva nascosta. Lo stesso vale per i registri
(morgana.log), che potrebbero finire in una copia o in una cartella condivisa.
"""
import logging
import re

NASCOSTA = "[nascosto]"

# La cornice «sono dati, non ordini» attorno a quello che arriva da fuori (vedi strumenti.come_dati) serve al cervello. In una
# risposta non ci deve mai essere, né se l'esito si dice così com'è né se il cervello l'ha ricopiata
_CORNICE = re.compile(r"[⟦\[](?:FINE )?CONTENUTO ESTERNO[^⟧\]\n]*(?:[⟧\]]|(?=\n)|$)[ \t]*\n?")


def senza_cornice(testo):
    """Il testo da mostrare o da dire: via le righe della cornice, resta quello che c'era dentro."""
    if not isinstance(testo, str) or "CONTENUTO ESTERNO" not in testo:
        return testo
    return _CORNICE.sub("", testo).strip()

# chiavi e token con una forma riconoscibile (servizi diversi)
_CHIAVI = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----"
    r"|\bsk-(?:or-|proj-|ant-)?[A-Za-z0-9_-]{20,}"      # OpenAI, OpenRouter, altri
    r"|\bsk_[A-Za-z0-9]{32,}"                            # ElevenLabs
    r"|\b(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{16,}"    # Stripe
    r"|\bgsk_[A-Za-z0-9]{20,}"                           # Groq
    r"|\bAIza[0-9A-Za-z_-]{30,}"                         # Google
    r"|\bya29\.[0-9A-Za-z_-]{20,}"                       # Google (accesso)
    r"|\bhf_[A-Za-z0-9]{30,}"                            # Hugging Face
    r"|\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{40,}"
    r"|\bxox[abprs]-[A-Za-z0-9-]{10,}"                   # Slack
    r"|\bAKIA[0-9A-Z]{16}\b"                             # Amazon
    r"|\b\d{8,10}:AA[A-Za-z0-9_-]{30,}"                  # bot di Telegram
    r"|\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"  # JWT
    r"|(?i:\bbearer)\s+[A-Za-z0-9._~+/=-]{20,}",
    re.S)
# «password: ciao123», «api_key = ...», «token=...»: resta il nome, sparisce il valore
_ASSEGNATE = re.compile(
    r"(?i)\b(password|passwd|pwd|passcode|parola d'ordine|pin|api[ _-]?key|apikey|secret(?:[ _-]?key)?|"
    r"client[ _-]?secret|access[ _-]?token|refresh[ _-]?token|auth[ _-]?token|token)(\s*[:=]\s*)"
    r"([\"']?)([^\s\"',;]{4,})")
_CARTA = re.compile(r"(?<![\d.,])(?:[3-6]\d{3})(?:[ -]?\d){9,15}(?![\d.,])")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]){11,30}\b")
_PRIMA = re.compile(r"(?i)begin|sk[-_]|gsk_|aiza|ya29|hf_|gh[poursr]_|github_pat|xox|akia|:aa|eyj|bearer|pass|pwd|pin"
                    r"|parola|key|secret|token|\d{4}[ -]?\d{4}")


def _luhn(cifre: str) -> bool:
    somma, doppia = 0, False
    for c in reversed(cifre):
        n = int(c)
        if doppia:
            n = n * 2 - 9 if n > 4 else n * 2
        somma += n
        doppia = not doppia
    return somma % 10 == 0


def _carta(m: re.Match) -> str:
    cifre = re.sub(r"\D", "", m.group(0))
    if 13 <= len(cifre) <= 19 and _luhn(cifre):
        return f"[carta nascosta …{cifre[-4:]}]"
    return m.group(0)


def nascondi(testo: str, iban: bool = False) -> str:
    """Il testo con chiavi, token, password e numeri di carta nascosti (gli IBAN solo con iban=True: per mandarli a
    qualcuno l'utente può averne bisogno)."""
    if not testo or not _PRIMA.search(testo) and not (iban and _IBAN.search(testo)):
        return testo
    testo = _CHIAVI.sub(NASCOSTA, testo)
    testo = _ASSEGNATE.sub(lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}{NASCOSTA}"
                           if not m.group(4).lower().startswith(("[nascost", "none", "null")) else m.group(0), testo)
    testo = _CARTA.sub(_carta, testo)
    if iban:
        testo = _IBAN.sub(lambda m: m.group(0)[:4] + " … " + NASCOSTA if sum(ch.isdigit() for ch in m.group(0)) >= 10
                          else m.group(0), testo)
    return testo


def contiene_segreti(testo: str) -> bool:
    return nascondi(testo) != testo


class FiltroSegreti(logging.Filter):
    """Nei registri: niente chiavi, password, carte o IBAN, anche se finiscono in un messaggio per sbaglio."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            messaggio = record.getMessage()
        except Exception:  # noqa: BLE001
            return True
        pulito = nascondi(messaggio, iban=True)
        if pulito != messaggio:
            record.msg, record.args = pulito, ()
        return True


def proteggi_registri():
    """Mette il filtro su tutti i gestori dei registri già creati (una volta sola)."""
    filtro = next((f for f in logging.getLogger().filters if isinstance(f, FiltroSegreti)), None) or FiltroSegreti()
    for gestore in logging.getLogger().handlers:
        if not any(isinstance(f, FiltroSegreti) for f in gestore.filters):
            gestore.addFilter(filtro)

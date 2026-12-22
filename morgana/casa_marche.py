"""Le marche della domotica: come si parla con ognuna, sempre dentro casa (mai un indirizzo su internet).

Dirette, senza account e senza abbonamenti, anche con internet spento:
- **Shelly** (tutte le generazioni: interruttori, dimmer, strisce, tapparelle, termovalvole);
- **Tasmota** (relè, dimmer, luci a colori, tapparelle, sensori);
- **WLED** (strisce LED);
- **Yeelight** (se nella sua app è acceso «Controllo LAN»);
- **Philips Hue** (con il suo ponte: si preme una volta il bottone tondo).
Tutto il resto (Tapo, Tuya, IKEA, Bosch, Matter, Zigbee, serrature, climatizzatori…) passa da **Home Assistant**, il
programma gratuito che le unisce: Morgana ci parla con l'indirizzo di casa e un token creato dall'utente.

Ogni dispositivo ha `driver` e, a seconda della marca, `comp` (il pezzo da comandare: switch, light, rgb, cover…),
`canale`, `entita` (Hue e Home Assistant), `sa` (cosa sa fare una luce: luminosita, colore, bianco), `misura` (sensori).
`stato(d)` e `comanda(d, …)` sono uguali per tutte: domotica.py non sa di che marca è una lampadina.
"""
import asyncio
import colorsys
import ipaddress
import json
import logging
import re
import socket
import time
from urllib.parse import quote

import httpx

from . import config, memoria

log = logging.getLogger("morgana.casa")

NOMI = {"shelly": "Shelly", "tasmota": "Tasmota", "wled": "WLED", "yeelight": "Yeelight", "hue": "Philips Hue",
        "homeassistant": "Home Assistant", "prova": "di prova"}
PONTI = ("hue", "homeassistant")  # non sono un dispositivo: ne portano tanti
COLORI = {"rosso": (255, 0, 0), "verde": (0, 255, 0), "blu": (0, 0, 255), "azzurro": (0, 160, 255),
          "celeste": (90, 190, 255), "ciano": (0, 255, 255), "turchese": (0, 220, 180), "giallo": (255, 210, 0),
          "arancione": (255, 110, 0), "ambra": (255, 150, 20), "viola": (140, 0, 255), "lilla": (190, 120, 255),
          "indaco": (75, 0, 200), "rosa": (255, 90, 160), "fucsia": (255, 0, 140), "magenta": (255, 0, 255)}
BIANCHI = {"caldo": 2700, "neutro": 4000, "freddo": 6000}
# i bianchi per le luci che hanno solo rosso, verde e blu
BIANCHI_RGB = {2700: (255, 166, 87), 4000: (255, 209, 163), 6000: (255, 246, 237)}
# cosa misurano i sensori: (icona, unità, come si dice quando scatta, come si dice a riposo)
MISURE = {
    "temperatura": ("🌡️", "°C", "", ""), "umidita": ("💧", "%", "", ""), "potenza": ("⚡", "W", "", ""),
    "luce_ambiente": ("🔆", "lx", "", ""), "co2": ("🫁", "ppm", "", ""),
    "porta": ("🚪", "", "aperta", "chiusa"), "finestra": ("🪟", "", "aperta", "chiusa"),
    "movimento": ("🚶", "", "c'è movimento", "nessun movimento"), "presenza": ("👤", "", "c'è qualcuno", "non c'è nessuno"),
    "fumo": ("🚨", "", "c'è fumo", "niente fumo"), "gas": ("🚨", "", "c'è gas", "niente gas"),
    "monossido": ("🚨", "", "c'è monossido", "niente monossido"), "acqua": ("💦", "", "c'è acqua", "asciutto"),
}
ALLARMI = ("fumo", "gas", "monossido", "acqua")
RISERVATE = ("porta", "finestra", "movimento", "presenza")  # dicono se in casa c'è qualcuno: non a chiunque
_prova: dict[str, dict] = {}  # lo stato dei dispositivi di prova


class NonSiPuo(Exception):
    """Il dispositivo c'è ma questa cosa non la sa fare, o vuole una password: il testo è già per l'utente."""


# --- Indirizzi: solo la rete di casa ---------------------------------------------------------------------------------
def indirizzo_di_casa(testo: str) -> str:
    """«192.168.1.50» o «192.168.1.50:8123» → pulito. Errore se è un indirizzo su internet."""
    t = re.sub(r"^\w+://", "", (testo or "").strip()).split("/")[0]
    host, _, porta = t.partition(":")
    if porta and not (porta.isdigit() and 0 < int(porta) < 65536):
        raise ValueError("indirizzo non valido (es. 192.168.1.50)")
    if host.lower().endswith(".local"):  # es. homeassistant.local: si tiene il numero, che è sempre in casa
        try:
            host = socket.getaddrinfo(host, None, socket.AF_INET)[0][4][0]
        except (OSError, IndexError) as e:
            raise ValueError(f"non trovo «{host}» in casa: scrivi il numero (es. 192.168.1.50)") from e
    try:
        ip = ipaddress.IPv4Address(host)
    except ValueError as e:
        raise ValueError("indirizzo non valido (es. 192.168.1.50)") from e
    if not ip.is_private:
        raise ValueError("l'indirizzo deve essere della rete di casa (es. 192.168.1.50)")
    return f"{ip}:{porta}" if porta else str(ip)


async def _http(metodo: str, url: str, corpo=None, testa: dict | None = None, timeout: float = 2.5):
    # in casa si parla in chiaro (http): caricare i certificati a ogni comando farebbe perdere mezzo secondo per niente
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, verify=url.startswith("https")) as c:
        r = await c.request(metodo, url, json=corpo, headers=testa)
    if r.status_code in (401, 403):
        raise NonSiPuo("è protetto da una password: toglila dalla sua app, oppure collegalo con Home Assistant")
    r.raise_for_status()
    return r.json() if r.content else {}


async def _get(url: str, timeout: float = 2.5) -> dict:
    return await _http("GET", url, timeout=timeout)


def _pct(v, massimo: float = 100) -> int | None:
    try:
        return max(0, min(100, round(float(v) * 100 / massimo)))
    except (TypeError, ValueError):
        return None


def bianco_rgb(kelvin: int) -> tuple[int, int, int]:
    return BIANCHI_RGB[min(BIANCHI_RGB, key=lambda k: abs(k - kelvin))]


# --- I ponti: indirizzo e, per Hue, il nome utente che il ponte dà premendo il bottone ----------------------------------
def ponti() -> dict:
    try:
        d = json.loads(memoria.leggi("domotica_ponti") or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def salva_ponte(tipo: str, indirizzo: str, **altro):
    d = ponti()
    d[tipo] = {"indirizzo": indirizzo, **altro}
    memoria.imposta("domotica_ponti", json.dumps(d, ensure_ascii=False))


def togli_ponte(tipo: str):
    d = ponti()
    d.pop(tipo, None)
    memoria.imposta("domotica_ponti", json.dumps(d, ensure_ascii=False))


# --- Shelly ----------------------------------------------------------------------------------------------------------
_RPC = {"switch": "Switch", "light": "Light", "rgb": "RGB", "rgbw": "RGBW", "cct": "CCT", "cover": "Cover",
        "temperature": "Temperature", "humidity": "Humidity"}


def _comp(d: dict) -> str:
    """Il pezzo da comandare; i dispositivi salvati prima che ci fosse questo campo si capiscono dal tipo."""
    if d.get("comp"):
        return d["comp"]
    nuovo = d.get("gen", 2) >= 2
    return ("cover" if nuovo else "roller") if d["tipo"] == "serranda" else ("switch" if nuovo else "relay")


async def _shelly2(d: dict, metodo: str, **parametri) -> dict:
    q = "&".join(f"{k}={quote(json.dumps(v, separators=(',', ':')), safe='[],-.')}"
                 for k, v in {"id": d.get("canale", 0), **parametri}.items())
    return await _get(f"http://{d['indirizzo']}/rpc/{_RPC[_comp(d)]}.{metodo}?{q}")


async def _stato_shelly(d: dict) -> dict:
    comp, c, base = _comp(d), d.get("canale", 0), f"http://{d['indirizzo']}"
    if d.get("gen", 2) >= 2:
        s = await _shelly2(d, "GetStatus")
        if comp == "cover":
            return {"posizione": s.get("current_pos"), "movimento": s.get("state", ""), "potenza": s.get("apower")}
        if comp == "temperature":
            return {"valore": s.get("tC")}
        if comp == "humidity":
            return {"valore": s.get("rh")}
        esito = {"acceso": bool(s.get("output")), "potenza": s.get("apower")}
        if comp != "switch":
            esito["luminosita"] = _pct(s.get("brightness"))
        if s.get("rgb"):
            esito["rgb"] = list(s["rgb"])
        if s.get("ct"):
            esito["kelvin"] = s["ct"]
        return esito
    if comp == "roller":
        s = await _get(f"{base}/roller/{c}")
        return {"posizione": s.get("current_pos"), "movimento": s.get("state", ""), "potenza": s.get("power")}
    if comp == "thermostat":
        s = await _get(f"{base}/thermostats/{c}")
        obiettivo = (s.get("target_t") or {}).get("value")
        return {"temperatura": (s.get("tmp") or {}).get("value"), "obiettivo": obiettivo,
                "acceso": (obiettivo or 0) > 5, "modo": "caldo"}
    s = await _get(f"{base}/{comp}/{c}")
    esito = {"acceso": bool(s.get("ison")), "potenza": s.get("power")}
    if comp == "color":
        esito |= {"luminosita": _pct(s.get("gain")), "rgb": [s.get("red", 0), s.get("green", 0), s.get("blue", 0)]}
    elif comp in ("light", "white"):
        esito["luminosita"] = _pct(s.get("gain") if s.get("mode") == "color" else s.get("brightness"))
    return esito


async def _comanda_shelly(d: dict, azione: str, valore, rgb, kelvin):
    comp, c, base = _comp(d), d.get("canale", 0), f"http://{d['indirizzo']}"
    if d.get("gen", 2) >= 2:
        if comp == "cover":
            metodo = {"apri": "Open", "chiudi": "Close", "ferma": "Stop", "posizione": "GoToPosition"}[azione]
            return await _shelly2(d, metodo, **({"pos": valore} if azione == "posizione" else {}))
        if d["tipo"] == "varco":  # l'apricancello: un impulso di un secondo, come il telecomando
            return await _shelly2(d, "Set", on=True, toggle_after=1)
        if azione == "alterna":
            return await _shelly2(d, "Toggle")
        if azione in ("accendi", "spegni"):
            return await _shelly2(d, "Set", on=azione == "accendi")
        if azione == "luminosita":
            return await _shelly2(d, "Set", on=True, brightness=valore)
        if comp == "cct" and kelvin:
            return await _shelly2(d, "Set", on=True, ct=kelvin)
        if comp == "rgbw":
            return await _shelly2(d, "Set", on=True, rgb=[0, 0, 0] if kelvin else list(rgb), white=255 if kelvin else 0)
        return await _shelly2(d, "Set", on=True, rgb=list(rgb or bianco_rgb(kelvin)))
    if comp == "roller":
        coda = {"apri": "go=open", "chiudi": "go=close", "ferma": "go=stop",
                "posizione": f"go=to_pos&roller_pos={valore}"}[azione]
        return await _get(f"{base}/roller/{c}?{coda}")
    if comp == "thermostat":
        gradi = valore if azione == "temperatura" else 20 if azione == "accendi" else 5
        return await _get(f"{base}/settings/thermostats/{c}?target_t_enabled=1&target_t={gradi}")
    if d["tipo"] == "varco":
        return await _get(f"{base}/relay/{c}?turn=on&timer=1")
    if azione in ("accendi", "spegni", "alterna"):
        return await _get(f"{base}/{comp}/{c}?turn={ {'accendi': 'on', 'spegni': 'off', 'alterna': 'toggle'}[azione] }")
    if azione == "luminosita":
        return await _get(f"{base}/{comp}/{c}?turn=on&{'gain' if comp == 'color' else 'brightness'}={valore}")
    if kelvin and comp == "light" and "bianco" in (d.get("sa") or []):
        modo = "&mode=white" if "colore" in d["sa"] else ""
        return await _get(f"{base}/light/{c}?turn=on{modo}&temp={max(2700, min(6500, kelvin))}")
    r, g, b = rgb or bianco_rgb(kelvin)
    modo = "&mode=color" if comp == "light" else ""
    return await _get(f"{base}/{comp}/{c}?turn=on{modo}&red={r}&green={g}&blue={b}&white=0")


# --- Tasmota ---------------------------------------------------------------------------------------------------------
async def _tasmota(d: dict, comando: str) -> dict:
    return await _get(f"http://{d['indirizzo']}/cm?cmnd={quote(comando)}")


async def _stato_tasmota(d: dict) -> dict:
    n = d.get("canale", 0) + 1
    if d["tipo"] == "serranda":
        s = await _tasmota(d, f"ShutterPosition{n}")
        return {"posizione": next((v.get("Position") for k, v in s.items() if k.startswith("Shutter")
                                   and isinstance(v, dict)), None)}
    if d["tipo"] == "sensore":
        s = (await _tasmota(d, "Status 10")).get("StatusSNS") or {}
        campo = {"temperatura": "Temperature", "umidita": "Humidity", "potenza": "Power"}.get(d.get("misura"), "")
        return {"valore": next((v[campo] for v in s.values() if isinstance(v, dict) and campo in v), None)}
    if d.get("sa"):
        s = await _tasmota(d, "State")
        esito = {"acceso": str(s.get("POWER") or s.get(f"POWER{n}") or "").upper() == "ON", "luminosita": s.get("Dimmer")}
        try:
            h, sat, v = (int(x) for x in str(s.get("HSBColor") or "").split(","))
            esito["rgb"] = [round(x * 255) for x in colorsys.hsv_to_rgb(h / 360, sat / 100, 1)] if v else None
        except ValueError:
            pass
        return esito
    s = await _tasmota(d, f"Power{n if n > 1 else ''}")
    return {"acceso": str(next(iter(s.values()), "")).upper() == "ON"}


async def _comanda_tasmota(d: dict, azione: str, valore, rgb, kelvin):
    n = d.get("canale", 0) + 1
    if d["tipo"] == "serranda":
        return await _tasmota(d, {"apri": f"ShutterOpen{n}", "chiudi": f"ShutterClose{n}", "ferma": f"ShutterStop{n}",
                                  "posizione": f"ShutterPosition{n} {valore}"}[azione])
    if azione == "luminosita":
        return await _tasmota(d, f"Dimmer {valore}")
    if kelvin and "bianco" in (d.get("sa") or []):
        return await _tasmota(d, f"CT {max(153, min(500, round(1_000_000 / kelvin)))}")
    if azione in ("colore", "bianco"):
        return await _tasmota(d, "Color1 " + ",".join(str(x) for x in (rgb or bianco_rgb(kelvin))))
    return await _tasmota(d, f"Power{n} " + {"accendi": "On", "spegni": "Off", "alterna": "Toggle"}[azione])


# --- WLED ------------------------------------------------------------------------------------------------------------
async def _stato_wled(d: dict) -> dict:
    s = await _get(f"http://{d['indirizzo']}/json/state")
    seg = next((x for x in s.get("seg") or [] if isinstance(x, dict) and x.get("col")), {})
    colore = (seg.get("col") or [None])[0]
    return {"acceso": bool(s.get("on")), "luminosita": _pct(s.get("bri"), 255),
            "rgb": list(colore[:3]) if isinstance(colore, list) else None}


async def _comanda_wled(d: dict, azione: str, valore, rgb, kelvin):
    corpo = {"accendi": {"on": True}, "spegni": {"on": False}, "alterna": {"on": "t"},
             "luminosita": {"on": True, "bri": max(1, round((valore or 0) * 2.55))}}.get(azione)
    if corpo is None:  # colore pieno, senza effetti (fx 0)
        corpo = {"on": True, "seg": {"fx": 0, "col": [list(rgb or bianco_rgb(kelvin))]}}
    return await _http("POST", f"http://{d['indirizzo']}/json/state", corpo)


# --- Yeelight (una riga di testo su una porta di casa) -------------------------------------------------------------------
async def _yeelight(d: dict, *comandi: tuple) -> list:
    host, _, porta = d["indirizzo"].partition(":")
    lettore, scrittore = await asyncio.wait_for(asyncio.open_connection(host, int(porta or 55443)), 2.5)
    try:
        esiti = []
        for i, (metodo, parametri) in enumerate(comandi, 1):
            scrittore.write((json.dumps({"id": i, "method": metodo, "params": parametri}) + "\r\n").encode())
            await scrittore.drain()
            while True:  # in mezzo può mandare le sue notizie («props»): non sono la risposta
                r = json.loads(await asyncio.wait_for(lettore.readline(), 2.5) or b"{}")
                if not r:
                    raise ConnectionError("la lampada ha chiuso il collegamento")
                if r.get("id") == i:
                    break
            if "error" in r:
                raise NonSiPuo("non lo sa fare: " + str((r["error"] or {}).get("message", ""))[:60])
            esiti.append(r.get("result"))
        return esiti
    finally:
        scrittore.close()


async def _stato_yeelight(d: dict) -> dict:
    acceso, lum, ct, rgb, modo = (await _yeelight(d, ("get_prop", ["power", "bright", "ct", "rgb", "color_mode"])))[0]
    esito = {"acceso": acceso == "on", "luminosita": _pct(lum)}
    if str(modo) == "1" and str(rgb).isdigit():
        esito["rgb"] = [int(rgb) >> 16 & 255, int(rgb) >> 8 & 255, int(rgb) & 255]
    elif str(ct).isdigit():
        esito["kelvin"] = int(ct)
    return esito


async def _comanda_yeelight(d: dict, azione: str, valore, rgb, kelvin):
    dolce = ["smooth", 400]
    if azione == "alterna":
        return await _yeelight(d, ("toggle", []))
    if azione in ("accendi", "spegni"):
        return await _yeelight(d, ("set_power", ["on" if azione == "accendi" else "off", *dolce]))
    if azione == "luminosita":
        cosa = ("set_bright", [max(1, valore), *dolce])
    elif kelvin:
        cosa = ("set_ct_abx", [max(2700, min(6500, kelvin)), *dolce])
    else:
        cosa = ("set_rgb", [(rgb[0] << 16) + (rgb[1] << 8) + rgb[2], *dolce])
    return await _yeelight(d, ("set_power", ["on", *dolce]), cosa)  # da spenta non accetta altro


# --- Philips Hue -------------------------------------------------------------------------------------------------------
def _rgb_xy(rgb) -> list[float]:
    r, g, b = ((x / 255) for x in rgb)
    r, g, b = (((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in (r, g, b))
    x, y, z = (0.4124 * r + 0.3576 * g + 0.1805 * b, 0.2126 * r + 0.7152 * g + 0.0722 * b,
               0.0193 * r + 0.1192 * g + 0.9505 * b)
    tot = x + y + z
    return [round(x / tot, 4), round(y / tot, 4)] if tot else [0.3127, 0.329]


def _hue_base() -> str:
    p = ponti().get("hue") or {}
    if not p.get("utente"):
        raise NonSiPuo("il ponte Philips Hue non è più collegato: ricollegalo da 🏠 Casa")
    return f"http://{p['indirizzo']}/api/{p['utente']}"


async def _hue(metodo: str, percorso: str, corpo=None):
    r = await _http(metodo, _hue_base() + percorso, corpo, timeout=4)
    errore = next((x["error"] for x in r if isinstance(x, dict) and x.get("error")), None) if isinstance(r, list) else None
    if errore:
        raise NonSiPuo(f"il ponte Hue risponde: {str(errore.get('description', ''))[:80]}")
    return r


def _stato_da_hue(d: dict, s: dict) -> dict:
    s = s.get("state") or {}
    if d["tipo"] == "sensore":
        if d.get("misura") == "temperatura":
            return {"valore": s["temperature"] / 100 if s.get("temperature") is not None else None}
        return {"attivo": bool(s.get("presence"))}
    esito = {"raggiungibile": bool(s.get("reachable", True)), "acceso": bool(s.get("on"))}
    if s.get("bri") is not None:
        esito["luminosita"] = max(1, _pct(s["bri"], 254) or 0)
    if s.get("colormode") == "ct" and s.get("ct"):
        esito["kelvin"] = round(1_000_000 / s["ct"])
    return esito


async def _stato_hue(d: dict) -> dict:
    return _stato_da_hue(d, await _hue("GET", f"/{'sensors' if d['tipo'] == 'sensore' else 'lights'}/{d['entita']}"))


async def _comanda_hue(d: dict, azione: str, valore, rgb, kelvin):
    if azione == "alterna":
        azione = "spegni" if (await _stato_hue(d)).get("acceso") else "accendi"
    corpo = {"accendi": {"on": True}, "spegni": {"on": False},
             "luminosita": {"on": True, "bri": max(1, round((valore or 0) * 2.54))}}.get(azione)
    if corpo is None and kelvin and "bianco" in (d.get("sa") or []):
        corpo = {"on": True, "ct": max(153, min(500, round(1_000_000 / kelvin)))}
    elif corpo is None:
        corpo = {"on": True, "xy": _rgb_xy(rgb or bianco_rgb(kelvin))}
    return await _hue("PUT", f"/lights/{d['entita']}/state", corpo)


async def collega_hue(indirizzo: str) -> dict:
    """Il ponte dà il permesso solo a chi ha appena premuto il suo bottone: {"ok"} o {"premi": True}."""
    indirizzo = indirizzo_di_casa(indirizzo)
    r = await _http("POST", f"http://{indirizzo}/api", {"devicetype": "morgana#casa"}, timeout=5)
    primo = r[0] if isinstance(r, list) and r else {}
    if primo.get("success", {}).get("username"):
        salva_ponte("hue", indirizzo, utente=primo["success"]["username"])
        return {"ok": True}
    if (primo.get("error") or {}).get("type") == 101:
        return {"premi": True}
    raise NonSiPuo("questo indirizzo non risponde come un ponte Philips Hue")


async def _dispositivi_hue() -> list[dict]:
    p, trovati = ponti()["hue"]["indirizzo"], []
    for ident, x in (await _hue("GET", "/lights")).items():
        s, tipo = x.get("state") or {}, str(x.get("type") or "").lower()
        sa = [k for k, c in (("luminosita", "bri"), ("colore", "xy"), ("bianco", "ct")) if c in s]
        trovati.append({"driver": "hue", "indirizzo": p, "entita": ident, "nome": x.get("name"), "sa": sa,
                        "tipo": "presa" if "plug" in tipo else "luce", "modello": x.get("productname") or "Philips Hue"})
    try:
        for ident, x in (await _hue("GET", "/sensors")).items():
            misura = {"ZLLPresence": "movimento", "ZLLTemperature": "temperatura"}.get(x.get("type"))
            if misura:
                trovati.append({"driver": "hue", "indirizzo": p, "entita": ident, "nome": x.get("name"), "tipo": "sensore",
                                "misura": misura, "modello": "Sensore Philips Hue"})
    except Exception as e:  # noqa: BLE001
        log.info("Sensori Hue non letti: %s", e)
    return trovati


# --- Home Assistant ----------------------------------------------------------------------------------------------------
_HA_BINARI = {"door": "porta", "opening": "porta", "garage_door": "porta", "window": "finestra", "motion": "movimento",
              "occupancy": "presenza", "presence": "presenza", "smoke": "fumo", "gas": "gas",
              "carbon_monoxide": "monossido", "moisture": "acqua"}
_HA_NUMERI = {"temperature": "temperatura", "humidity": "umidita", "power": "potenza", "illuminance": "luce_ambiente",
              "carbon_dioxide": "co2"}
_HA_MODI = {"caldo": "heat", "freddo": "cool", "automatico": "auto", "deumidifica": "dry", "ventola": "fan_only"}


async def _ha(metodo: str, percorso: str, corpo=None):
    p = ponti().get("homeassistant") or {}
    token = config.env("HOMEASSISTANT_TOKEN")
    if not p or not token:
        raise NonSiPuo("Home Assistant non è più collegato: ricollegalo da 🏠 Casa")
    try:
        return await _http(metodo, f"http://{p['indirizzo']}/api/{percorso}", corpo, {"Authorization": f"Bearer {token}"}, 6)
    except NonSiPuo as e:
        raise NonSiPuo("Home Assistant non accetta più il token: creane uno nuovo e ricollegalo da 🏠 Casa") from e


def _numero(v):
    try:
        return round(float(v), 1)
    except (TypeError, ValueError):
        return None


def _stato_da_ha(d: dict, s: dict) -> dict:
    v, a = s.get("state"), s.get("attributes") or {}
    dominio = d["entita"].split(".")[0]
    esito = {"raggiungibile": v not in ("unavailable", "unknown", None)}
    if d["tipo"] == "sensore":
        return esito | ({"attivo": v == "on"} if dominio == "binary_sensor" else
                        {"valore": _numero(v), "unita": str(a.get("unit_of_measurement") or "")[:6]})
    if dominio == "climate":
        return esito | {"acceso": v != "off", "temperatura": a.get("current_temperature"), "obiettivo": a.get("temperature"),
                        "modo": next((k for k, x in _HA_MODI.items() if x == v), ""), "umidita": a.get("current_humidity"),
                        "minimo": a.get("min_temp"), "massimo": a.get("max_temp")}
    if dominio == "cover":
        pos = a.get("current_position")
        return esito | {"posizione": pos if pos is not None else 0 if v == "closed" else 100 if v == "open" else None,
                        "aperto": v != "closed"}
    if dominio == "lock":
        return esito | {"aperto": v not in ("locked", "locking")}
    esito["acceso"] = v == "on"
    if a.get("brightness") is not None:
        esito["luminosita"] = max(1, _pct(a["brightness"], 255) or 0)
    if a.get("color_mode") == "color_temp" and a.get("color_temp_kelvin"):
        esito["kelvin"] = a["color_temp_kelvin"]
    elif a.get("rgb_color"):
        esito["rgb"] = list(a["rgb_color"])[:3]
    return esito


async def _stato_ha(d: dict) -> dict:
    return _stato_da_ha(d, await _ha("GET", f"states/{d['entita']}"))


async def _comanda_ha(d: dict, azione: str, valore, rgb, kelvin):
    dominio, corpo = d["entita"].split(".")[0], {"entity_id": d["entita"]}
    if dominio == "lock":
        servizio = {"apri": "unlock", "chiudi": "lock"}.get(azione)
        if not servizio:
            raise NonSiPuo("una serratura si apre e si chiude soltanto")
    elif dominio == "cover":
        servizio = {"apri": "open_cover", "chiudi": "close_cover", "ferma": "stop_cover", "posizione": "set_cover_position"}[azione]
        if azione == "posizione":
            corpo["position"] = valore
    elif dominio == "climate" and azione == "temperatura":
        servizio, corpo["temperature"] = "set_temperature", valore
    elif dominio == "climate" and azione == "modo":
        servizio, corpo["hvac_mode"] = "set_hvac_mode", _HA_MODI[valore]
    else:
        servizio = "toggle" if azione == "alterna" else "turn_off" if azione == "spegni" else "turn_on"
        if azione == "luminosita":
            corpo["brightness_pct"] = valore
        elif kelvin and "bianco" in (d.get("sa") or []):
            corpo["color_temp_kelvin"] = kelvin
        elif azione in ("colore", "bianco"):
            corpo["rgb_color"] = list(rgb or bianco_rgb(kelvin))
    return await _ha("POST", f"services/{dominio}/{servizio}", corpo)


async def collega_home_assistant(indirizzo: str, token: str) -> dict:
    """Prova indirizzo e token e, se vanno, li tiene: il token con le altre chiavi, mai nella pagina."""
    from . import chiavi

    indirizzo, token = indirizzo_di_casa(indirizzo), chiavi.pulisci(token)
    if ":" not in indirizzo:
        indirizzo += ":8123"
    if not chiavi.sembra_una_chiave(token):
        raise ValueError("il token non sembra completo: ricopialo tutto (è lungo)")
    try:
        r = await _http("GET", f"http://{indirizzo}/api/", testa={"Authorization": f"Bearer {token}"}, timeout=6)
    except NonSiPuo as e:
        raise ValueError("Home Assistant non accetta questo token: creane uno nuovo e ricopialo tutto") from e
    except (httpx.HTTPError, ValueError) as e:
        raise ValueError("a questo indirizzo Home Assistant non risponde: è acceso?") from e
    if "message" not in r:
        raise ValueError("a questo indirizzo non c'è Home Assistant")
    chiavi.salva({"HOMEASSISTANT_TOKEN": token})
    salva_ponte("homeassistant", indirizzo)
    return {"ok": True}


async def _dispositivi_ha() -> list[dict]:
    p, trovati = ponti()["homeassistant"]["indirizzo"], []
    for s in await _ha("GET", "states"):
        entita, a = str(s.get("entity_id") or ""), s.get("attributes") or {}
        dominio, classe = entita.split(".")[0], str(a.get("device_class") or "")
        d = {"driver": "homeassistant", "indirizzo": p, "entita": entita, "nome": a.get("friendly_name") or entita.split(".")[-1],
             "modello": "Home Assistant"}
        if dominio == "light":
            modi = set(a.get("supported_color_modes") or [])
            sa = ["luminosita"] if modi - {"onoff"} else []
            sa += ["colore"] if modi & {"hs", "xy", "rgb", "rgbw", "rgbww"} else []
            d |= {"tipo": "luce", "sa": sa + (["bianco"] if "color_temp" in modi else [])}
        elif dominio in ("switch", "fan"):
            d["tipo"] = "presa"
        elif dominio == "cover":
            d["tipo"] = "varco" if classe in ("garage", "gate", "door") else "serranda"
        elif dominio == "lock":
            d["tipo"] = "varco"
        elif dominio == "climate":
            d |= {"tipo": "clima", "modi": [k for k, x in _HA_MODI.items() if x in (a.get("hvac_modes") or [])]}
        elif dominio == "binary_sensor" and classe in _HA_BINARI:
            d |= {"tipo": "sensore", "misura": _HA_BINARI[classe]}
        elif dominio == "sensor" and classe in _HA_NUMERI:
            d |= {"tipo": "sensore", "misura": _HA_NUMERI[classe]}
        else:
            continue
        d["muto"] = s.get("state") in ("unavailable", "unknown")
        trovati.append(d)
    return trovati


# --- Di prova ----------------------------------------------------------------------------------------------------------
async def _stato_prova(d: dict) -> dict:
    s = _prova.setdefault(d["id"], {"acceso": False, "posizione": 100, "luminosita": 100, "obiettivo": 20.0, "modo": "caldo",
                                    "temperatura": 19.5, "attivo": False, "aperto": False, "valore": 19.5})
    campi = {"luce": ("acceso", "luminosita", "rgb", "kelvin"), "presa": ("acceso",), "serranda": ("posizione",),
             "clima": ("acceso", "temperatura", "obiettivo", "modo"), "varco": ("aperto",)}.get(
        d["tipo"], ("valore",) if MISURE.get(d.get("misura"), ("", ""))[1] else ("attivo",))
    return {k: s.get(k) for k in campi}


async def _comanda_prova(d: dict, azione: str, valore, rgb, kelvin):
    await _stato_prova(d)
    s = _prova[d["id"]]
    if azione in ("accendi", "spegni", "alterna"):
        s["acceso"] = (not s["acceso"]) if azione == "alterna" else azione == "accendi"
    elif azione in ("apri", "chiudi", "posizione"):
        s["posizione"] = 100 if azione == "apri" else 0 if azione == "chiudi" else valore
        s["aperto"] = azione == "apri"
    elif azione == "luminosita":
        s |= {"acceso": True, "luminosita": valore}
    elif azione in ("colore", "bianco"):
        s |= {"acceso": True, "rgb": list(rgb) if rgb else None, "kelvin": kelvin}
    elif azione == "temperatura":
        s |= {"acceso": True, "obiettivo": valore}
    elif azione == "modo":
        s |= {"acceso": True, "modo": valore}
    elif azione == "simula":  # i sensori di prova: si fanno scattare dal pannello, per provare le automazioni
        if MISURE[d["misura"]][1]:
            s["valore"] = valore
        else:
            s["attivo"] = (not s["attivo"]) if valore is None else bool(valore)


_STATI = {"shelly": _stato_shelly, "tasmota": _stato_tasmota, "wled": _stato_wled, "yeelight": _stato_yeelight,
          "hue": _stato_hue, "homeassistant": _stato_ha, "prova": _stato_prova}
_COMANDI = {"shelly": _comanda_shelly, "tasmota": _comanda_tasmota, "wled": _comanda_wled, "yeelight": _comanda_yeelight,
            "hue": _comanda_hue, "homeassistant": _comanda_ha, "prova": _comanda_prova}


_muti: dict[str, float] = {}  # chi non ha risposto da poco: lo si aspetta meno, così il pannello non rallenta per lui


async def stato(d: dict) -> dict:
    ident = str(d.get("id"))
    try:
        attesa = 0.8 if time.time() - _muti.get(ident, 0) < 120 else 6
        s = await asyncio.wait_for(_STATI[d["driver"]](d), attesa)
        _muti.pop(ident, None)
        return {"raggiungibile": True} | {k: v for k, v in s.items() if v is not None}
    except Exception as e:  # noqa: BLE001
        if ident not in _muti:
            log.info("Dispositivo %s non raggiungibile: %s", d.get("nome"), str(e)[:120] or type(e).__name__)
        if not isinstance(e, NonSiPuo):
            _muti[ident] = time.time()
        return {"raggiungibile": False} | ({"perche": str(e)} if isinstance(e, NonSiPuo) else {})


async def stati(elenco: list[dict]) -> list[dict]:
    """Tutti insieme: a Hue e Home Assistant si chiede una volta sola, non una volta per lampadina."""
    comuni: dict = {}

    async def _tutti(nome: str, chiedi):
        try:
            comuni[nome] = await chiedi()
        except Exception as e:  # noqa: BLE001
            log.info("%s non risponde: %s", nome, str(e)[:120] or type(e).__name__)
            comuni[nome] = e

    async def _da_ha():
        return {s.get("entity_id"): s for s in await _ha("GET", "states")}

    serve = {(d["driver"], d["tipo"] == "sensore") for d in elenco}
    await asyncio.gather(*(_tutti(n, f) for n, f, si in (
        ("ha", _da_ha, any(x[0] == "homeassistant" for x in serve)),
        ("luci", lambda: _hue("GET", "/lights"), ("hue", False) in serve),
        ("sensori", lambda: _hue("GET", "/sensors"), ("hue", True) in serve)) if si))

    async def uno(d: dict) -> dict:
        if d["driver"] not in PONTI:
            return await stato(d)
        fonte = comuni["ha" if d["driver"] == "homeassistant" else "sensori" if d["tipo"] == "sensore" else "luci"]
        if isinstance(fonte, Exception) or d["entita"] not in fonte:
            return {"raggiungibile": False} | ({"perche": str(fonte)} if isinstance(fonte, NonSiPuo) else {})
        s = (_stato_da_ha if d["driver"] == "homeassistant" else _stato_da_hue)(d, fonte[d["entita"]])
        return {"raggiungibile": True} | {k: v for k, v in s.items() if v is not None}

    return list(await asyncio.gather(*(uno(d) for d in elenco)))


async def comanda(d: dict, azione: str, valore=None, rgb=None, kelvin: int | None = None):
    await _COMANDI[d["driver"]](d, azione, valore, rgb, kelvin)


# --- Trovarli nella rete di casa (solo quando l'utente lo chiede) ---------------------------------------------------------
async def _porta_aperta(host: str, porta: int, attesa: float = 0.7) -> bool:
    try:
        _, w = await asyncio.wait_for(asyncio.open_connection(host, porta), attesa)
        w.close()
        return True
    except (OSError, asyncio.TimeoutError):
        return False


async def _guarda_shelly(ip: str, info: dict) -> list[dict]:
    gen, modello = int(info.get("gen") or 1), info.get("model") or info.get("type") or "Shelly"
    base = {"driver": "shelly", "indirizzo": ip, "gen": gen, "nome": info.get("name") or ""}
    if gen >= 2:
        s = await _get(f"http://{ip}/rpc/Shelly.GetStatus", 3)
        pezzi = [(k.split(":")[0], int(k.split(":")[1])) for k in s if re.fullmatch(r"\w+:\d+", k)]
        if any(c == "cover" for c, _ in pezzi):
            pezzi = [p for p in pezzi if p[0] != "switch"]
        tipi = {"cover": {"tipo": "serranda"}, "switch": {"tipo": "luce"}, "light": {"tipo": "luce", "sa": ["luminosita"]},
                "rgb": {"tipo": "luce", "sa": ["luminosita", "colore"]}, "rgbw": {"tipo": "luce", "sa": ["luminosita", "colore"]},
                "cct": {"tipo": "luce", "sa": ["luminosita", "bianco"]},
                "temperature": {"tipo": "sensore", "misura": "temperatura"}, "humidity": {"tipo": "sensore", "misura": "umidita"}}
        trovati = [base | tipi[c] | {"comp": c, "canale": n} for c, n in pezzi if c in tipi]
        if re.search(r"plug|^s\dpl|^snpl", modello, re.I):  # una presa si infila nel muro: non è una luce
            trovati = [t | ({"tipo": "presa"} if t["comp"] == "switch" else {}) for t in trovati]
    else:
        s = await _get(f"http://{ip}/settings", 3)
        n = lambda k: max(1, len(s.get(k) or [1]))  # noqa: E731
        if s.get("thermostats"):
            trovati = [base | {"tipo": "clima", "comp": "thermostat", "canale": 0}]
        elif s.get("mode") == "roller":
            trovati = [base | {"tipo": "serranda", "comp": "roller", "canale": k} for k in range(n("rollers"))]
        elif s.get("lights"):
            a_colori, bianca = s.get("mode") == "color" or "red" in s["lights"][0], "temp" in s["lights"][0]
            rgbw2 = str(info.get("type", "")).upper().startswith("SHRGBW2")
            comp = "light" if not rgbw2 else "color" if s.get("mode") == "color" else "white"
            sa = ["luminosita"] + (["colore"] if a_colori and comp != "white" else []) + (["bianco"] if bianca and not rgbw2 else [])
            trovati = [base | {"tipo": "luce", "comp": comp, "canale": k, "sa": sa} for k in range(n("lights"))]
        else:
            tipo = "presa" if str(info.get("type", "")).upper().startswith("SHPLG") else "luce"
            trovati = [base | {"tipo": tipo, "comp": "relay", "canale": k} for k in range(n("relays"))]
    trovati = trovati or [base | {"tipo": "luce", "canale": 0}]
    piu = len(trovati) > 1
    return [t | {"modello": f"Shelly {modello}" + (f" (canale {t['canale'] + 1})" if piu else "")} for t in trovati]


def _guarda_tasmota(ip: str, s: dict) -> list[dict]:
    st, info = s.get("StatusSTS") or {}, s.get("Status") or {}
    nomi = info.get("FriendlyName") if isinstance(info.get("FriendlyName"), list) else []
    base = {"driver": "tasmota", "indirizzo": ip, "modello": "Tasmota", "nome": info.get("DeviceName") or ""}
    trovati = []
    if any(k.startswith("SHT") for k in s.get("StatusSHT") or {}):
        trovati = [base | {"tipo": "serranda", "canale": k} for k in range(len(s["StatusSHT"]))]
    elif "Dimmer" in st:
        sa = ["luminosita"] + (["colore"] if "Color" in st and "HSBColor" in st else []) + (["bianco"] if "CT" in st else [])
        trovati = [base | {"tipo": "luce", "canale": 0, "sa": sa}]
    else:
        rele = sorted(k for k in st if re.fullmatch(r"POWER\d*", k)) or (["POWER"] if not st else [])
        trovati = [base | {"tipo": "presa", "canale": k, "nome": (nomi[k] if k < len(nomi) else "") or base["nome"]}
                   for k in range(len(rele))]
    for v in (s.get("StatusSNS") or {}).values():
        for campo, misura in (("Temperature", "temperatura"), ("Humidity", "umidita"), ("Power", "potenza")):
            if isinstance(v, dict) and isinstance(v.get(campo), (int, float)):
                trovati.append(base | {"tipo": "sensore", "misura": misura, "canale": 0})
    return trovati


async def guarda(host: str, porte: tuple = (80, 8123)) -> list[dict]:
    """Chi risponde a questo indirizzo? Si chiede gentilmente a ogni marca la sua «carta d'identità»."""
    ip, _, porta = host.partition(":")
    aperte = [p for p, si in zip(porte, await asyncio.gather(*(_porta_aperta(ip, p) for p in porte))) if si] \
        if not porta else [int(porta)]
    trovati: list[dict] = []
    if any(p != 8123 for p in aperte):
        for percorso in ("/shelly", "/json/info", "/api/config", "/cm?cmnd=Status%200"):
            try:
                r = await _get(f"http://{host}{percorso}", 1.5)
                if not isinstance(r, dict):
                    continue
                if percorso == "/shelly" and ("gen" in r or "type" in r):
                    trovati = await _guarda_shelly(host, r)
                elif percorso == "/json/info" and r.get("brand") == "WLED":
                    sa = ["luminosita"] + (["colore"] if (r.get("leds") or {}).get("lc", 1) & 1 else [])
                    trovati = [{"driver": "wled", "indirizzo": host, "tipo": "luce", "nome": r.get("name") or "Striscia LED",
                                "modello": "Striscia WLED", "sa": sa}]
                elif percorso == "/api/config" and r.get("bridgeid"):
                    trovati = [{"ponte": "hue", "indirizzo": host, "modello": "Ponte Philips Hue", "nome": r.get("name") or ""}]
                elif percorso.startswith("/cm") and "Status" in r:
                    trovati = _guarda_tasmota(host, r)
            except NonSiPuo:
                if percorso == "/shelly" or percorso.startswith("/cm"):
                    trovati = [{"protetto": True, "indirizzo": host, "modello": "Dispositivo con password"}]
            except Exception:  # noqa: BLE001
                continue
            if trovati:
                break
    if 8123 in aperte or (porta and not trovati):
        try:
            r = await _get(f"http://{ip}:{porta or 8123}/manifest.json", 1.5)
            if "home assistant" in str(r.get("name", "")).lower():
                trovati.append({"ponte": "homeassistant", "indirizzo": f"{ip}:{porta or 8123}", "modello": "Home Assistant", "nome": ""})
        except Exception:  # noqa: BLE001
            pass
    return trovati


async def _cerca_yeelight(attesa: float = 2.0) -> list[dict]:
    """Le Yeelight rispondono a un saluto mandato a tutta la rete di casa."""
    domanda = ("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1982\r\nMAN: \"ssdp:discover\"\r\nST: wifi_bulb\r\n").encode()
    trovati: dict[str, dict] = {}

    class Orecchio(asyncio.DatagramProtocol):
        def datagram_received(self, dati, da):
            testa = dict(re.findall(r"^([\w-]+):[ \t]*(.*?)\r?$", dati.decode("utf-8", "ignore"), re.M))
            m = re.search(r"yeelight://([\d.]+):(\d+)", testa.get("Location", ""))
            if not m or m[1] != da[0]:
                return
            sa = [k for k, c in (("luminosita", "set_bright"), ("colore", "set_rgb"), ("bianco", "set_ct_abx"))
                  if c in testa.get("support", "").split()]
            trovati[m[1]] = {"driver": "yeelight", "indirizzo": m[1] if m[2] == "55443" else f"{m[1]}:{m[2]}", "tipo": "luce",
                             "nome": testa.get("name", ""), "modello": f"Yeelight {testa.get('model', '')}".strip(), "sa": sa}

    try:
        canale, _ = await asyncio.get_running_loop().create_datagram_endpoint(Orecchio, local_addr=("0.0.0.0", 0),
                                                                             family=socket.AF_INET)
        canale.sendto(domanda, ("239.255.255.250", 1982))
        await asyncio.sleep(attesa)
        canale.close()
    except OSError as e:
        log.info("Ricerca Yeelight non riuscita: %s", e)
    return list(trovati.values())


def rete_di_casa() -> ipaddress.IPv4Network | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # nessun pacchetto parte: serve solo a sapere l'indirizzo del PC
            ip = s.getsockname()[0]
        rete = ipaddress.ip_network(f"{ip}/24", strict=False)
        return rete if rete.is_private else None
    except OSError:
        return None


async def cerca(indirizzi: list[str] | None = None) -> list[dict]:
    """Tutti gli indirizzi di casa (da .1 a .254), più le lampade che rispondono al saluto."""
    rete = rete_di_casa()
    if indirizzi is None:
        indirizzi = [str(h) for h in rete.hosts()] if rete else []
        extra = _cerca_yeelight()
    else:
        extra = asyncio.sleep(0, [])
    limite, inizio = asyncio.Semaphore(64), time.time()

    async def uno(h: str):
        async with limite:
            return await guarda(h)

    gruppi = await asyncio.gather(extra, *(uno(h) for h in indirizzi), return_exceptions=True)
    trovati = [t for g in gruppi if isinstance(g, list) for t in g]
    log.info("Ricerca dei dispositivi di casa: %d trovati in %.1f s", len(trovati), time.time() - inizio)
    return trovati


async def dispositivi_del_ponte(tipo: str) -> list[dict]:
    return await (_dispositivi_hue() if tipo == "hue" else _dispositivi_ha())

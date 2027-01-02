"""Servizi gratuiti senza chiave: meteo (Open-Meteo), notizie (Google News), mappe (OpenStreetMap), ricerca web."""
import logging
from datetime import datetime
from urllib.parse import quote_plus

import feedparser
import httpx

log = logging.getLogger("morgana.servizi")
UA = {"User-Agent": "Morgana-AssistentePersonale/1.0 (uso personale)"}

CODICI_METEO = {
    0: ("Sereno", "☀️"), 1: ("Prevalentemente sereno", "🌤️"), 2: ("Parzialmente nuvoloso", "⛅"),
    3: ("Coperto", "☁️"), 45: ("Nebbia", "🌫️"), 48: ("Nebbia con brina", "🌫️"),
    51: ("Pioviggine leggera", "🌦️"), 53: ("Pioviggine", "🌦️"), 55: ("Pioviggine intensa", "🌧️"),
    56: ("Pioviggine gelata", "🌧️"), 57: ("Pioviggine gelata intensa", "🌧️"),
    61: ("Pioggia debole", "🌦️"), 63: ("Pioggia", "🌧️"), 65: ("Pioggia forte", "🌧️"),
    66: ("Pioggia gelata", "🌧️"), 67: ("Pioggia gelata forte", "🌧️"),
    71: ("Neve debole", "🌨️"), 73: ("Neve", "🌨️"), 75: ("Neve forte", "❄️"), 77: ("Granelli di neve", "🌨️"),
    80: ("Rovesci deboli", "🌦️"), 81: ("Rovesci", "🌧️"), 82: ("Rovesci violenti", "⛈️"),
    85: ("Rovesci di neve", "🌨️"), 86: ("Forti rovesci di neve", "❄️"),
    95: ("Temporale", "⛈️"), 96: ("Temporale con grandine", "⛈️"), 99: ("Temporale con forte grandine", "⛈️"),
}
GIORNI = ["Lun", "Mar", "Mer", "Gio", "Ven", "Sab", "Dom"]


# --- Meteo ---------------------------------------------------------------------
async def meteo(citta: str, punto: dict | None = None, lungo: bool = False) -> dict | None:
    """`punto`: {"citta", "lat", "lon"}, dove si trova il telefono (al posto del nome di una città). `lungo`: otto giorni e
    sessanta ore, per «che tempo fa domenica?» e «domani mattina?»."""
    nome = citta.split(",")[0].strip()
    async with httpx.AsyncClient(timeout=15, headers=UA) as c:
        if punto:
            luogo = {"name": punto.get("citta") or nome, "latitude": round(float(punto["lat"]), 2), "longitude": round(float(punto["lon"]), 2)}  # (il punto preciso resta qui: per il tempo basta la zona)
        else:
            g = (await c.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": nome, "count": 1, "language": "it", "format": "json"},
            )).json()
            if not g.get("results"):
                return None
            luogo = g["results"][0]
        f = (await c.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": luogo["latitude"],
                "longitude": luogo["longitude"],
                "current": "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m,is_day",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "hourly": "precipitation_probability,precipitation,weather_code,temperature_2m",
                "forecast_hours": 60 if lungo else 6,
                "timezone": "auto",
                "forecast_days": 8 if lungo else 4,
            },
        )).json()
    attuale, giorni = f["current"], f["daily"]
    ore = f.get("hourly") or {}
    prossime_ore = [{"ora": t[-5:], "data": t[:10], "codice": ore["weather_code"][i], "pioggia": ore["precipitation_probability"][i] or 0,
                     "mm": ore["precipitation"][i] or 0, "temperatura": round(ore["temperature_2m"][i]),
                     "descrizione": CODICI_METEO.get(ore["weather_code"][i], ("Variabile", ""))[0]}
                    for i, t in enumerate(ore.get("time", []))]
    descrizione, icona = CODICI_METEO.get(attuale["weather_code"], ("Variabile", "🌡️"))
    if not attuale.get("is_day") and attuale["weather_code"] in (0, 1):
        icona = "🌙"
    previsioni = []
    for i, data in enumerate(giorni["time"]):
        d, ic = CODICI_METEO.get(giorni["weather_code"][i], ("Variabile", "🌡️"))
        previsioni.append({
            "giorno": "Oggi" if i == 0 else GIORNI[datetime.fromisoformat(data).weekday()],
            "data": data,
            "codice": giorni["weather_code"][i],
            "max": round(giorni["temperature_2m_max"][i]),
            "min": round(giorni["temperature_2m_min"][i]),
            "pioggia": giorni["precipitation_probability_max"][i],
            "descrizione": d,
            "icona": ic,
        })
    return {
        "citta": luogo["name"],
        "paese": luogo.get("country", ""),
        "temperatura": round(attuale["temperature_2m"]),
        "percepita": round(attuale["apparent_temperature"]),
        "umidita": attuale["relative_humidity_2m"],
        "vento": round(attuale["wind_speed_10m"]),
        "descrizione": descrizione,
        "codice": attuale["weather_code"],
        "icona": icona,
        "giorni": previsioni,
        "prossime_ore": prossime_ore,  # le prossime 6 ore: per l'avviso pioggia e «sto uscendo»
    }


def pioggia_in_arrivo(m: dict, ore: int = 3, soglia: int = 55) -> dict | None:
    """La prima delle prossime ore con pioggia probabile, oppure None."""
    for i, h in enumerate((m or {}).get("prossime_ore", [])[:ore]):
        if h["pioggia"] >= soglia or h["mm"] >= 0.5:
            return {**h, "tra_ore": i}
    return None


def meteo_testo(m: dict) -> str:
    righe = [
        f"{m['citta']} ({m['paese']}): {m['descrizione']}, {m['temperatura']}°C (percepiti {m['percepita']}°C), "
        f"umidità {m['umidita']}%, vento {m['vento']} km/h."
    ]
    # «Oggi / Domani / Dopodomani» per esteso: con solo «Mar», di sera il cervello scambiava oggi per domani
    nomi = ["Oggi", "Domani", "Dopodomani"]
    for i, g in enumerate(m["giorni"]):
        giorno = f"{nomi[i]} ({g['giorno']})" if i and i < len(nomi) else nomi[0] if i == 0 else g["giorno"]
        righe.append(f"{giorno}: {g['descrizione']}, min {g['min']}° max {g['max']}°, pioggia {g['pioggia']}%")
    return "\n".join(righe)


# --- Notizie -------------------------------------------------------------------
MONDO = ("mondo", "world", "mondiale", "internazionali", "")


async def notizie(paese: str = "mondo", argomento: str = "") -> dict:
    paese_l = (paese or "mondo").strip().lower()
    base = "hl=it&gl=IT&ceid=IT:it"
    if argomento:
        q = argomento if paese_l in MONDO else f"{argomento} {paese}"
        url = f"https://news.google.com/rss/search?q={quote_plus(q + ' when:2d')}&{base}"
    elif paese_l in MONDO:
        url = f"https://news.google.com/rss/headlines/section/topic/WORLD?{base}"
    elif paese_l in ("italia", "italy", "it"):
        url = f"https://news.google.com/rss?{base}"
    else:
        url = f"https://news.google.com/rss/search?q={quote_plus(paese + ' when:1d')}&{base}"
    async with httpx.AsyncClient(timeout=15, headers=UA, follow_redirects=True) as c:
        r = await c.get(url)
    feed = feedparser.parse(r.content)
    titoli = []
    for voce in feed.entries[:25]:
        titolo, _, fonte = voce.get("title", "").rpartition(" - ")
        titoli.append({"titolo": titolo or voce.get("title", ""), "fonte": fonte, "link": voce.get("link", "")})
    etichetta = "Mondo" if paese_l in MONDO else paese.strip().title()
    if argomento:
        etichetta += f" · {argomento.strip().title()}"
    return {"paese": etichetta, "titoli": titoli}


# --- Mappe ---------------------------------------------------------------------
async def geocodifica(luogo: str) -> dict | None:
    async with httpx.AsyncClient(timeout=15, headers=UA) as c:
        r = await c.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": luogo, "format": "jsonv2", "limit": 1, "accept-language": "it"},
        )
    risultati = r.json()
    if not risultati:
        return None
    x = risultati[0]
    sud, nord, ovest, est = (float(v) for v in x["boundingbox"])
    return {
        "nome": x.get("display_name", luogo),
        "lat": float(x["lat"]),
        "lon": float(x["lon"]),
        "bbox": [ovest, sud, est, nord],
    }


# --- Percorsi (OpenStreetMap, gratuito) -------------------------------------------------
PROFILI = {"auto": "car", "piedi": "foot", "bici": "bike"}


async def percorso(origine: str, destinazione: str, mezzo: str = "auto") -> dict | None:
    """Strada, distanza e tempo tra due luoghi (servizio di percorsi di OpenStreetMap)."""
    a, b = await geocodifica(origine), await geocodifica(destinazione)
    if not a or not b:
        return None
    profilo = PROFILI.get(mezzo, "car")
    coordinate = f"{a['lon']},{a['lat']};{b['lon']},{b['lat']}"
    indirizzi = [f"https://routing.openstreetmap.de/routed-{profilo}/route/v1/driving/{coordinate}"]
    if profilo == "car":
        indirizzi.append(f"https://router.project-osrm.org/route/v1/driving/{coordinate}")
    async with httpx.AsyncClient(timeout=20, headers=UA) as c:
        for url in indirizzi:
            try:
                dati = (await c.get(url, params={"overview": "full", "geometries": "geojson"})).json()
            except Exception as e:
                log.warning("Percorso non calcolato da %s: %s", url, e)
                continue
            if dati.get("code") == "Ok":
                strada = dati["routes"][0]
                punti = strada["geometry"]["coordinates"]
                lon, lat = [p[0] for p in punti], [p[1] for p in punti]
                return {"origine": a["nome"], "destinazione": b["nome"], "mezzo": mezzo,
                        "km": round(strada["distance"] / 1000, 1), "minuti": round(strada["duration"] / 60),
                        "geometria": strada["geometry"], "bbox": [min(lon), min(lat), max(lon), max(lat)],
                        "inizio": [a["lon"], a["lat"]], "fine": [b["lon"], b["lat"]]}
    return None


# --- Ricerca web ---------------------------------------------------------------
async def cerca_web(domanda: str) -> str:
    from . import ricerca

    try:  # più motori di ricerca, uno dopo l'altro: «No results found» di uno solo non ferma più la ricerca
        risultati = await ricerca.cerca(domanda, 6)
    except Exception as e:
        log.warning("Ricerca web fallita: %s", e)
        risultati = []
    if risultati:
        return "\n\n".join(f"{r['titolo']}\n{r['estratto']}\nFonte: {r['url']}" for r in risultati)
    # riserva: i titoli di Google Notizie degli ultimi due giorni (per risultati, fatti di cronaca, uscite)
    try:
        titoli = (await notizie("mondo", domanda[:120])).get("titoli") or []
    except Exception as e:  # noqa: BLE001
        log.info("Anche le notizie non rispondono: %s", e)
        titoli = []
    if titoli:
        log.info("Ricerca web senza risultati: uso i titoli delle notizie (%d)", len(titoli))
        return ("Titoli di notizie recenti trovati per questa ricerca (solo titoli: usa solo quelli che rispondono "
                "davvero alla domanda):\n" + "\n".join(f"- {t['titolo']} ({t['fonte']})" for t in titoli[:10]))
    return (f"{RICERCA_FALLITA} NON inventare: per risultati di partite, notizie, prezzi, orari o altri fatti recenti "
            "di' con semplicità che adesso non riesci a controllare; per cose che non cambiano nel tempo puoi "
            "rispondere con ciò che sai.")


RICERCA_FALLITA = "La ricerca sul web non ha dato risultati."

"""Modelli 3D già fatti di componenti veri, da smontare e studiare: un mazzo di carte nella sua scatola, una lampada, un motore.

Un modello nato da un'immagine è un blocco unico: bello da vedere, ma dentro non c'è niente da separare. Qui l'oggetto si
progetta pezzo per pezzo, in millimetri: ogni componente ha la sua forma, il suo posto, a cosa serve, di che materiale è, come
è fissato e come si toglie. Come farebbe una persona: prima si guardano delle foto vere, poi si disegna, poi si guarda com'è
venuto (ritratto_3d.py) accanto alle foto e si corregge quello che non somiglia. Alla fine è un file che l'ologramma apre con
tutti i nomi e le informazioni già dentro. Le forme stanno in forme_3d.py.
"""
import asyncio
import base64
import json
import logging
import math
import re
import time

import numpy as np

from . import capacita_attrezzi as attrezzi
from . import llm
from .forme_3d import LATI, _gira, _in_fuori, _v, forma, tinta, vivi

log = logging.getLogger("morgana.modello_a_pezzi")
# quelli che vedono le foto e modellano bene. Ognuno ha una ventina di domande gratuite al giorno: prima i veloci, e quando i loro crediti
# sono finiti quelli lenti, che nelle chiacchiere non si usano mai. In fondo il più leggero: modelli semplici, ma guardando le foto
CERVELLI = "gemini2,gemini,gemini3,gemini6,gemini5,gemini7,gemini4"
GIUDICI = "gemini4,gemini3,gemini2,gemini"  # dire quale versione somiglia di più è facile: basta il più svelto
MASSIMO_PEZZI = 44
MASSIMO_TEMPO = 270  # secondi: dopo, il modello migliore fatto fin lì va bene così

FORME = """FORME (dentro "forme", una o più per pezzo; angoli in gradi; ogni forma può avere il suo "colore" e le sue "copie")
{"forma":"scatola","centro":[x,y,z],"misure":[lx,ly,lz],"arrotonda":2,"smusso":0.5,"ruota":[0,0,0]}   arrotonda: gli angoli attorno al lato più sottile; smusso: tutti gli spigoli
{"forma":"scatola_vuota","centro":[x,y,z],"misure":[lx,ly,lz],"spessore":1.5,"arrotonda":3,"aperta":"sopra"}   aperta: sopra, sotto, destra, sinistra, davanti, dietro o ""
{"forma":"cilindro","da":[x,y,z],"a":[x,y,z],"raggio":5,"raggio2":3,"lati":6}   raggio2 solo se finisce più stretto; lati solo se è a facce (un dado, una matita)
{"forma":"tubo","da":[x,y,z],"a":[x,y,z],"raggio":5,"foro":4}   vuoto dentro (anche un anello o una rondella)
{"forma":"tornito","da":[x,y,z],"a":[x,y,z],"profilo":[[r,h],[r,h]],"curva":true,"lati":8,"spessore":2,"aperta":"sopra"}   tutto ciò che è tondo attorno a un asse (bottiglia, tazza, manopola, ruota, lampadina): r = raggio, h = distanza da "da", dal basso in su. "spessore" lo fa VUOTO dentro con pareti così (basta il contorno di fuori; aperta: sopra, sotto, entrambe o ""); senza, è pieno. Non esistono sottrazioni: per svuotare usa spessore. lati se è a facce (la moka è a 8)
{"forma":"solido","da":[x,y,z],"a":[x,y,z],"sezioni":[{"dove":0,"misure":[a,b],"tondo":true},{"dove":0.4,"misure":[a,b],"arrotonda":4,"sposta":[da,db],"gira":10},{"dove":1,"misure":[a,b]}],"spessore":2,"aperta":"fine"}   (spessore e aperta solo se è un guscio vuoto; aperta: inizio, fine, entrambe o "") un corpo che cambia sezione in modo morbido, per le forme ORGANICHE ed ergonomiche: mouse, manico, impugnatura, asciugacapelli, scocca, scarpa. misure = larghezza x e profondità z se l'asse è in piedi; z e altezza y se va lungo x; x e y se va lungo z
{"forma":"sagoma","centro":[x,y,z],"piano":"xy","punti":[[0,0],[10,0],[5,8]],"curva":false,"spessore":3,"gira":0,"buchi":[{"centro":[u,v],"raggio":2,"copie":{"quante":6,"attorno":[0,0]}},{"centro":[u,v],"misure":[4,2],"arrotonda":1}]}   un contorno qualsiasi con uno spessore e i suoi fori; al posto di punti va bene "raggio" oppure "misure":[a,b]+"arrotonda"; punti e fori sono rispetto al centro; piano xy (vista da davanti), xz (da sopra), zy (di lato); curva: passa morbido per i punti
{"forma":"sfera","centro":[x,y,z],"raggio":5,"misure":[lx,ly,lz]}   misure solo se è schiacciata
{"forma":"toro","centro":[x,y,z],"asse":"y","raggio":10,"sezione":2}
{"forma":"ingranaggio","da":[x,y,z],"a":[x,y,z],"raggio":12,"denti":16,"foro":2,"alleggerito":true}
{"forma":"filo","punti":[[x,y,z],[x,y,z],[x,y,z]],"raggio":1,"piatto":[8,3]}   cavi, tubi piegati, manici; piatto = una striscia invece che tondo
{"forma":"molla","da":[x,y,z],"a":[x,y,z],"raggio":4,"spire":8,"filo":0.6}
{"forma":"vite","da":[x,y,z],"a":[x,y,z],"raggio":1.5,"testa":3,"taglio":"croce"}   da = sotto la testa, a = la punta; taglio: croce, esagono, taglio
{"forma":"scritta","testo":"ON","centro":[x,y,z],"guarda":"davanti","altezza":4,"spessore":0.3,"gira":0}   lettere, numeri e simboli (♠ ♥ ♦ ♣ ★ ▲ ● ⚡) in rilievo sulla superficie: marche, tacche, tasti, carte

COPIE (di un pezzo o di una forma): {"quante":4,"passo":[dx,dy,dz]} in fila, {"quante":4,"attorno":[x,y,z],"asse":"y"} in cerchio, oppure {"posti":[[dx,dy,dz],[dx,dy,dz]]} spostamenti dal primo."""

# tre pezzi fatti come si deve: fanno capire quanto particolare ci vuole, molto meglio di cento raccomandazioni
ESEMPI = """ESEMPI di quanto dettaglio ci vuole (di altri oggetti: non copiarli, copia la cura)
- Una lampadina: {"nome":"Lampadina","colore":"#fff6dc","finitura":"luce","forme":[{"forma":"tornito","da":[0,26,0],"a":[0,86,0],"curva":true,"profilo":[[13,0],[14,8],[22,24],[29,38],[28,50],[18,59],[6,62.5]]},{"forma":"tornito","colore":"#c9ced4","da":[0,0,0],"a":[0,26,0],"profilo":[[4,0],[5,2],[12,5],[13,7],[12.2,9],[13,11],[12.2,13],[13,15],[12.2,17],[13,19],[12.2,21],[13.4,23],[13.4,26]]},{"forma":"cilindro","colore":"#2b2b2e","da":[0,-1.5,0],"a":[0,0,0],"raggio":4}]}
- Una manopola: {"nome":"Manopola del volume","colore":"#23252b","finitura":"satinato","forme":[{"forma":"tornito","da":[0,40,20],"a":[0,40,36],"profilo":[[13,0],[13,2],[11.5,3],[11,13],[9.5,15],[0,14.4]]},{"forma":"scatola","centro":[0,51.6,27.5],"misure":[1,1,9],"copie":{"quante":24,"attorno":[0,40,20],"asse":"z"}},{"forma":"scatola","colore":"#f4f4f0","centro":[0,46.5,34.8],"misure":[1.4,6,0.6]}]}
- Il guscio di una radiolina: {"nome":"Guscio davanti","colore":"#d9472b","finitura":"lucido","forme":[{"forma":"scatola_vuota","centro":[0,45,8],"misure":[140,90,24],"spessore":2,"arrotonda":10,"aperta":"dietro"},{"forma":"sagoma","colore":"#c9ced4","centro":[-32,45,20.4],"piano":"xy","raggio":33,"spessore":1,"buchi":[{"raggio":29}]},{"forma":"scatola","colore":"#1e1f24","centro":[-32,45,20.2],"misure":[44,2.2,0.6],"arrotonda":1,"copie":{"posti":[[0,8,0],[0,16,0],[0,-8,0],[0,-16,0]]}},{"forma":"sagoma","colore":"#f2ead8","centro":[36,62,20.3],"piano":"xy","misure":[52,22],"arrotonda":3,"spessore":0.8},{"forma":"scritta","colore":"#1e1f24","testo":"88 · 96 · 104","centro":[36,65,20.8],"guarda":"davanti","altezza":4,"spessore":0.3},{"forma":"scatola","colore":"#d9472b","centro":[30,59,20.9],"misure":[0.8,14,0.4]}]}
"""
PROGETTO = """Sei un bravissimo modellatore 3D: ricostruisci questo oggetto pezzo per pezzo, così fedele che chi lo vede lo riconosce subito, e che si possa smontare per capire com'è fatto.
Oggetto: @OGGETTO@@DETTAGLI@
@FOTO@
MISURE in millimetri, vere (quelle dell'oggetto reale). Assi: x = larghezza (destra +), y = altezza (in su +), z = profondità (davanti +).
L'oggetto poggia su y = 0 ed è centrato in x e z. Il davanti, quello che si riconosce, guarda verso z +. Ogni pezzo sta GIÀ al suo posto, montato.

COME DEVE VENIRE
- Se il nome può voler dire cose diverse, scegli quella più comune in Italia e coerente con la richiesta.
- Prima la SAGOMA e le proporzioni: guarda l'oggetto da davanti, di lato e dall'alto e chiediti com'è davvero il contorno. Se è curvo o ergonomico usa solido, tornito con curva o sagoma con curva: MAI una scatola o un cilindro al posto di una forma che non lo è.
- Poi i PARTICOLARI che lo fanno sembrare vero, in ogni pezzo che si vede: bordi, cornici, scanalature, feritoie, tasti, manopole con la zigrinatura (copie in cerchio), piedini, cerniere, viti, tacche, marchi generici, scritte, disegni di un altro colore. Un pezzo a vista ha quasi sempre da 3 a 10 forme.
- Colori veri, diversi tra i pezzi, e la "finitura" giusta. Ogni forma può avere un colore suo: usalo per bordi, scritte, tasti, disegni.
- Solo l'oggetto: niente imballaggio, pellicola, sigilli, sfondo o accessori che non sono stati chiesti.
- Gli snodi veri sono forcelle e piastre con un perno in mezzo (sagome con i fori), non cubetti; le molle vanno agganciate a tutti e due i capi; niente resta a mezz'aria.

@ESEMPI@
REGOLE
- Da 6 a 24 componenti veri, quelli che una persona troverebbe smontandolo davvero, anche quelli DENTRO (batteria, molla, scheda con i suoi chip, viti).
- Ogni pezzo TOCCA almeno un altro pezzo e NON occupa lo stesso spazio di un altro: quello che contiene qualcosa è vuoto dentro
  (scatola_vuota, tubo, tornito o solido con spessore, sagoma con buchi). Solo viti e perni possono entrare nel pezzo che tengono. Scritte e decorazioni sporgono di 0,2-0,5 mm dalla superficie.
- Lascia una via per smontarli: un contenitore chiuso ha un coperchio che è un altro pezzo.
- I pezzi uguali si scrivono UNA volta, con "copie"; le cose che sono tante e uguali (carte, fogli, monete, mattoncini) si fanno davvero una per una così.
- Nomi italiani, semplici e precisi, al singolare, al massimo 4 parole ("Vite del coperchio"). Testi brevi, in italiano semplice, solo cose vere.
- Per ogni pezzo "esce" (da che parte si sfila: sopra, sotto, destra, sinistra, davanti, dietro) e "dopo" (i nomi dei pezzi da togliere
  prima di lui, anche se non lo coprono: il cavo, la manopola che lo stringe).

""" + FORME + """

Rispondi SOLO con questo JSON:
{"nome":"nome breve","funzione":"che cos'è, in una frase","funzionamento":"come funziona nell'insieme","attrezzi":"quelli per smontarlo","consiglio":"uno, per smontarlo bene","attenzione":"solo se c'è un rischio vero, se no vuoto",
 "pezzi":[{"nome":"","funzione":"a cosa serve","materiale":"1-4 parole","densita":1.2,"colore":"#rrggbb","finitura":"metallo | lucido | satinato | opaco | gomma | legno | vetro | luce","fissaggio":"con che cosa sta attaccato","smontaggio":"come si toglie","funzionamento":"come lavora","attenzione":"","curiosita":"","esce":"sopra","dopo":[],"forme":[],"copie":null}]}"""
CON_FOTO = """Nell'immagine ci sono foto vere trovate online (qualcuna può mostrare altro: ignorala). Copia da lì sagoma, proporzioni, colori e particolari; se ce n'è una smontata, i componenti interni. Non copiare loghi e scritte del sito.
"""
RIVEDI = """Sei un modellatore 3D molto esigente. Hai progettato «@OGGETTO@» (le forme e le regole sono qui sotto) e questo è il risultato.
@IMMAGINI@
Confronta con l'oggetto vero: la sagoma da ogni lato, le proporzioni tra i pezzi, le parti che mancano, quelle fuori posto, che fluttuano o spuntano da dove non dovrebbero, i pezzi troppo semplici (una scatola liscia dove ci vuole una forma vera), i colori.
@PROBLEMI@
Correggi solo i pezzi con un difetto che si vede, al massimo cinque: quelli che vanno già bene non si toccano, e una correzione non deve togliere particolari. Controlla anche che le cose girino dalla parte giusta (ruote, manopole, maniglie). Rispondi SOLO con questo JSON:
{"voto":1-10 (quanto somiglia adesso, 9 = si riconosce subito e ha i particolari giusti),"difetti":["i più evidenti, brevi"],
 "cambia":[i pezzi da rifare, COMPLETI di tutti i campi, con lo stesso nome di adesso],"aggiungi":[pezzi nuovi completi],"togli":["nomi dei pezzi da eliminare"]}

""" + FORME + """

REGOLE: millimetri; x destra, y in su, z davanti; ogni pezzo tocca gli altri senza occuparne lo spazio (vuoto dentro se contiene qualcosa; solo viti e perni entrano nel pezzo che tengono); scritte e decorazioni sporgono di 0,2-0,5 mm.

IL PROGETTO DI ADESSO:
@PROGETTO@"""


# --- Dal progetto ai pezzi -------------------------------------------------------------------------------------------------------------
def _spostamenti(copie) -> list:
    """Dove stanno le copie: [(giro, attorno a, spostamento)], la prima è l'originale."""
    if not isinstance(copie, dict):
        return [None]
    if isinstance(copie.get("posti"), list) and copie["posti"]:
        posti = [_v(x) for x in copie["posti"][:60]]
        return [None] + [(None, None, x) for x in posti if np.linalg.norm(x) > 1e-6]
    quante = int(max(1, min(60, float(copie.get("quante") or 1))))
    if copie.get("attorno") is not None:
        k = {"x": 0, "y": 1, "z": 2}.get(str(copie.get("asse") or "y").lower()[:1], 1)
        return [None] + [(_gira([360 * i / quante if j == k else 0 for j in range(3)]), _v(copie["attorno"]), np.zeros(3)) for i in range(1, quante)]
    passo = _v(copie.get("passo") or [0, 0, 0])
    return [None] + [(None, None, passo * i) for i in range(1, quante)] if np.linalg.norm(passo) > 1e-6 else [None]


def _copie(solidi: list, copie) -> list[list]:
    """L'originale e le sue copie, ognuna con tutti i suoi solidi."""
    tutte = []
    for s in _spostamenti(copie):
        if s is None:
            tutte.append(solidi)
            continue
        R, attorno, via = s
        tutte.append([((v - attorno) @ R.T + attorno if R is not None else v + via, f,
                       (lambda q, d=d, R=R, a=attorno: d((q - a) @ R + a)) if R is not None else (lambda q, d=d, via=via: d(q - via)))
                      for v, f, d in solidi])
    return tutte


def _ripeti(solidi: list, copie) -> list:
    return [x for uno in _copie(solidi, copie) for x in uno] if copie else solidi


def _svuota(forme):
    """Due solidi torniti uguali uno dentro l'altro, nello stesso pezzo: chi li ha scritti voleva un contenitore vuoto."""
    if not isinstance(forme, list):
        return []
    forme = [dict(x) for x in forme if isinstance(x, dict)]
    assi = [(x["da"], x["a"]) for x in forme if x.get("da") and x.get("a") and x["da"] != x["a"]]
    for x in forme:  # «da» uguale ad «a»: l'asse è quello degli altri solidi del pezzo (una ruota col suo perno)
        if x.get("da") and x.get("da") == x.get("a"):
            try:
                verso = _v(assi[0][1]) - _v(assi[0][0]) if assi else np.eye(3)[{"x": 0, "y": 1, "z": 2}.get(str(x.get("asse") or "y").lower()[:1], 1)]
                x["a"] = (_v(x["da"]) + verso / np.linalg.norm(verso)).tolist()
            except (ValueError, TypeError):
                pass
    k = 1
    while k < len(forme):
        a, b = forme[k - 1], forme[k]
        k += 1
        try:
            if a.get("forma") != "tornito" or b.get("forma") != "tornito" or a.get("spessore") or b.get("spessore") or tinta(b.get("colore")) != tinta(a.get("colore")):
                continue
            da, asse = _v(a["da"]), _v(a["a"]) - _v(a["da"])
            asse /= np.linalg.norm(asse)
            altro = _v(b["a"]) - _v(b["da"])
            via = _v(b["da"]) - da
            fuori, dentro = np.array([_v(x, 2) for x in a["profilo"]]), np.array([_v(x, 2) for x in b["profilo"]]) + [0, via @ asse]
            if asse @ altro / np.linalg.norm(altro) < 0.999 or np.linalg.norm(via - asse * (via @ asse)) > 0.01 or np.any(np.diff(fuori[:, 1]) < 0) or np.any(np.diff(dentro[:, 1]) < 0):
                continue
            pareti = np.interp(dentro[:, 1], fuori[:, 1], fuori[:, 0]) - dentro[:, 0]
        except (ValueError, TypeError, KeyError, IndexError):
            continue
        if pareti.min() > 0.2 and pareti.max() < fuori[:, 0].max() * 0.25 and np.ptp(dentro[:, 1]) > np.ptp(fuori[:, 1]) * 0.6:
            a["spessore"] = round(float(np.median(pareti)), 2)
            a["aperta"] = "sopra" if dentro[0, 1] - fuori[0, 1] >= fuori[-1, 1] - dentro[-1, 1] - 0.01 else "sotto"
            k -= 1
            forme.pop(k)
    return forme


def costruisci(progetto: dict) -> tuple[list[dict], list[str]]:
    """(i pezzi pronti: nome, scheda, solidi; quello che non va detto al progettista)."""
    pezzi, problemi, nomi = [], [], {}
    for p in progetto.get("pezzi") if isinstance(progetto.get("pezzi"), list) else []:
        if not isinstance(p, dict):
            continue
        nome = str(p.get("nome") or "Pezzo").strip()[:34]
        p["colore"] = tinta(p.get("colore")) or "#9aa4b2"
        solidi, tinte, p["forme"] = [], [], _svuota(p.get("forme"))
        for x in p.get("forme") if isinstance(p.get("forme"), list) else []:
            try:
                fatti = _ripeti([(v, _in_fuori(v, f), d) for v, f, d in forma(x)], x.get("copie"))
                solidi += fatti
                tinte += [tinta(x.get("colore"))] * len(fatti)
            except (ValueError, TypeError, KeyError, IndexError, AttributeError) as e:
                problemi.append(f"«{nome}»: una forma non è scritta bene ({x.get('forma') if isinstance(x, dict) else x}: {e})")
        if not solidi:
            problemi.append(f"«{nome}» non ha nessuna forma valida")
            continue
        try:
            tutte = _copie(solidi, p.get("copie"))
        except (ValueError, TypeError):
            tutte = [solidi]
        if len(tutte) > 12:  # cinquantadue carte: quattro mazzetti, non cinquantadue pezzi da spostare
            a_gruppo = math.ceil(len(tutte) / 4)
            gruppi = [(f"{nome} {i + 1}-{min(i + a_gruppo, len(tutte))}", [x for t in tutte[i:i + a_gruppo] for x in t], min(a_gruppo, len(tutte) - i))
                      for i in range(0, len(tutte), a_gruppo)]
        else:
            gruppi = []
            for t in tutte:
                nomi[nome] = nomi.get(nome, 0) + 1
                gruppi.append((nome if nomi[nome] == 1 else f"{nome} {nomi[nome]}", t, 1))
        pezzi += [{"nome": n, "dati": p, "solidi": t, "tinte": tinte * (len(t) // max(len(tinte), 1)), "quanti": q} for n, t, q in gruppi]
    if len(pezzi) > MASSIMO_PEZZI:
        problemi.append(f"i pezzi sono {len(pezzi)}: al massimo {MASSIMO_PEZZI}, raggruppa i più piccoli")
        pezzi = pezzi[:MASSIMO_PEZZI]
    return pezzi, problemi


def _sotto_pelle(solidi, sotto: float, quanti: int = 500):
    """Punti sparsi sulla superficie, appena sotto la pelle: dicono se un pezzo sta dentro il materiale di un altro anche quando è
    sottile come un foglio."""
    t = np.vstack([v[f] for v, f, _ in solidi])
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    area = np.linalg.norm(n, axis=1)
    caso = np.random.default_rng(7)
    k = caso.choice(len(t), quanti, p=area / area.sum())
    a, b = caso.random((2, quanti, 1))
    a, b = np.where(a + b > 1, 1 - a, a), np.where(a + b > 1, 1 - b, b)
    return t[k, 0] + a * (t[k, 1] - t[k, 0]) + b * (t[k, 2] - t[k, 0]) - n[k] / area[k][:, None] * sotto


def controlla(pezzi: list[dict], celle: int = 56) -> list[str]:
    """Pezzi che stanno nel vuoto, staccati da tutti, e pezzi che occupano lo stesso posto di un altro."""
    if len(pezzi) < 2:
        return ["c'è un pezzo solo: servono i componenti veri"]
    punti = np.vstack([v for p in pezzi for v, _, _ in p["solidi"]])
    minimo, lati = punti.min(0), np.ptp(punti, axis=0)
    h = float(lati.max()) / celle
    n = np.ceil(lati / h).astype(int) + 5
    origine, pieni = minimo - 2 * h, []
    for p in pezzi:
        g = np.zeros(n, bool)
        for v, _, dentro in p["solidi"]:
            a = np.maximum(np.floor((v.min(0) - origine) / h).astype(int) - 1, 0)
            b = np.minimum(np.ceil((v.max(0) - origine) / h).astype(int) + 2, n)
            assi = [origine[k] + (np.arange(a[k], b[k]) + 0.5) * h for k in range(3)]
            q = np.stack(np.meshgrid(*assi, indexing="ij"), -1).reshape(-1, 3)
            g[a[0]:b[0], a[1]:b[1], a[2]:b[2]] |= dentro(q).reshape(b - a)
            for x in v[:: max(1, len(v) // 200)] if np.ptp(v, axis=0).min() < h * 1.5 else ():  # un foglio più sottile di una casella non sparisce
                g[tuple(np.minimum(((x - origine) / h).astype(int), n - 1))] = True
        pieni.append(g)
    problemi, vicini, pelli = [], {i: set() for i in range(len(pezzi))}, {}
    grossi = []
    for g in pieni:
        d = g.copy()
        for asse in range(3):
            d = d | np.roll(d, 1, asse) | np.roll(d, -1, asse)
        grossi.append(d)
    for i in range(len(pezzi)):
        for j in range(i):
            if (grossi[i] & pieni[j]).any():
                vicini[i].add(j)
                vicini[j].add(i)
                a, b, piccolo = (pezzi[i], pezzi[j], i) if pieni[i].sum() <= pieni[j].sum() else (pezzi[j], pezzi[i], j)
                if piccolo not in pelli:
                    pelli[piccolo] = _sotto_pelle(a["solidi"], h * 0.02)
                # quanta parte della superficie del più piccolo sta dentro il materiale dell'altro
                quota = float(np.any([d(pelli[piccolo]) for _, _, d in b["solidi"]], axis=0).mean())
            else:
                continue
            if quota > 0.56 and not re.search(r"\b(vit[ei]|bullon|pern[oi]|chiod|spin[ae]|rivett|filo|cav[oi]|scritt|etichett|decor|logo|adesiv)", a["nome"], re.I):
                problemi.append(f"«{a['nome']}» sta dentro il materiale di «{b['nome']}» ({100 * quota:.0f}%): svuota «{b['nome']}» o sposta «{a['nome']}»")
    gruppo, visti = [], set()
    for i in range(len(pezzi)):
        if i in visti:
            continue
        coda, insieme = [i], []
        visti.add(i)
        while coda:
            k = coda.pop()
            insieme.append(k)
            for j in vicini[k] - visti:
                visti.add(j)
                coda.append(j)
        gruppo.append(insieme)
    gruppo.sort(key=len, reverse=True)
    for k in range(len(pezzi)):
        pezzi[k]["vola"] = k not in gruppo[0]
    for g in gruppo[1:]:
        problemi.append(f"{', '.join('«' + pezzi[k]['nome'] + '»' for k in g[:4])}: nel vuoto, non tocca il resto")
    return problemi[:12]


def _senza_volanti(pezzi: list[dict]) -> list[dict]:
    """Toglie le copie di minuteria (viti, piedini…) rimaste a mezz'aria, quando le sorelle sono al loro posto."""
    tutti = np.vstack([v for p in pezzi for v, _, _ in p["solidi"]])
    intero = float(np.linalg.norm(np.ptp(tutti, axis=0)))
    grande = lambda p: float(np.linalg.norm(np.ptp(np.vstack([v for v, _, _ in p["solidi"]]), axis=0)))  # noqa: E731
    a_posto = {id(p["dati"]) for p in pezzi if not p.get("vola")}
    return [p for p in pezzi if not (p.get("vola") and id(p["dati"]) in a_posto and grande(p) < 0.15 * intero)]


def _senza_schegge(pezzi: list[dict]) -> int:
    """Toglie dai pezzi le forme piccole che non toccano niente (una colonnina finita fuori dal guscio). Quante ne ha tolte."""
    tutti = [(i, k, s) for i, p in enumerate(pezzi) for k, s in enumerate(p["solidi"])]
    basso, alto = (np.array([f(s[0], axis=0) for _, _, s in tutti]) for f in (np.min, np.max))
    intero = float(np.linalg.norm(alto.max(0) - basso.min(0)))
    aria, via = 0.015 * intero, set()
    for n, (i, k, s) in enumerate(tutti):
        if np.linalg.norm(alto[n] - basso[n]) > 0.12 * intero:
            continue
        accanto = [m for m in np.flatnonzero(np.all((basso <= alto[n] + aria) & (alto >= basso[n] - aria), axis=1)) if m != n]
        punti = np.vstack([_sotto_pelle([s], -aria * q, 60) for q in (0.02, 0.3, 0.65, 1)]) if accanto else None
        # tocca se la sua pelle, un po' allargata, entra in un'altra forma; o se è un'altra a entrare in lei
        if not any(tutti[m][2][2](punti).any() or s[2](tutti[m][2][0]).any() for m in accanto):
            via.add((i, k))
    tolte = 0
    for i, p in enumerate(pezzi):
        resta = [k for k in range(len(p["solidi"])) if (i, k) not in via]
        if resta and len(resta) < len(p["solidi"]):
            tolte += len(p["solidi"]) - len(resta)
            p["solidi"], p["tinte"] = [p["solidi"][k] for k in resta], [p["tinte"][k] for k in resta]
    return tolte


def _leggi(testo: str, serve: str = "pezzi") -> dict | None:
    trovato = re.search(r"\{.*\}", testo or "", re.S)
    if not trovato:
        log.info("Progetto senza JSON (%d caratteri)", len(testo or ""))
        return None
    grezzo, perche = trovato.group(0), ""
    # i soliti inciampi: una virgola di troppo, un commento, un conto lasciato da fare (360/7)
    pulito = re.sub(r"(?<=[\[,:\s])(-?\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)(?=\s*[,\]}])",
                    lambda m: f"{float(m[1]) / float(m[2]):.4f}" if float(m[2]) else m[1], re.sub(r"(?m)(^|[,\[{\]}\"\d])\s*//[^\"\n]*$", r"\1", grezzo))
    for prova in (grezzo, re.sub(r",\s*([}\]])", r"\1", pulito)):
        try:
            d = json.loads(prova)
            return d if isinstance(d, dict) and (isinstance(d.get(serve), list) or serve != "pezzi" and serve in d) else None
        except ValueError as e:
            perche = f"{e}: …{prova[max(getattr(e, 'pos', 0) - 40, 0):getattr(e, 'pos', 0) + 40]!r}"
    log.info("Progetto non leggibile: %s", perche)
    return None


async def _il_primo(nomi: list[str], domanda: list, errori: list, **comuni):
    """La stessa domanda a più cervelli insieme: vale la prima risposta, gli altri si lasciano perdere. None se nessuno risponde."""
    lavori = {asyncio.create_task(llm.chat(domanda, visione=True, solo=n, **comuni)) for n in nomi}
    try:
        while lavori:
            finiti, lavori = await asyncio.wait(lavori, return_when=asyncio.FIRST_COMPLETED)
            for x in finiti:
                if x.exception():  # finito, in pausa o troppo lento
                    errori.append(str(x.exception())[:60])
                elif (x.result()[0].content or "").strip():
                    return x.result()
                else:
                    errori.append(f"{x.result()[1]}: risposta vuota")
    finally:
        for x in lavori:
            x.cancel()
    return None


async def _chiedi(testo: str, immagini: list[bytes], fila: str = CERVELLI, riprovato: bool = False, fine: float = 0, **k):
    """La domanda con le immagini, se c'è un cervello che le vede; se no solo le parole. (risposta, chi, le ha viste)"""
    comuni = {"max_token": 24000, "temperatura": 0.3, "attesa": 100, "ragiona": True, "locale": False, **k}
    if immagini:
        domanda = [{"role": "user", "content": [{"type": "text", "text": testo}] + [
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(x).decode()}} for x in immagini]}]
        errori, ci_sono = [], [n for n in fila.split(",") if n in llm.PROVIDERS]
        lenti = [n for n in ci_sono if llm.PROVIDERS[n].lento]
        lunga = min(max(fine - time.time(), 40), 170) if fine else 170  # i lenti si aspettano finché c'è tempo
        gruppi = [lenti if n in lenti else [n] for n in ci_sono if n not in lenti[1:]]
        for insieme in gruppi:
            risposta = await _il_primo(insieme, domanda, errori, **{**comuni, "attesa": lunga if insieme is lenti else comuni["attesa"]})
            if risposta:
                return risposta[0].content, risposta[1], True
        attesa = min((llm.PROVIDERS[n].pausa_fino - time.time() for n in ci_sono), default=999)
        if attesa < 75 and not riprovato:  # il limite al minuto: è un lavoro in sottofondo, si aspetta il proprio turno
            log.info("Modello a pezzi: aspetto %.0f s chi può guardare le immagini", max(attesa, 1))
            await asyncio.sleep(max(attesa, 1) + 1)
            return await _chiedi(testo, immagini, fila, riprovato=True, fine=fine, **k)
        log.info("Modello a pezzi: nessuno può guardare le immagini (%s)", "; ".join(errori)[:300])
        return "", "", False
    msg, chi = await llm.chat([{"role": "user", "content": testo}], preferisci=CERVELLI, **comuni)
    return msg.content or "", chi, False


async def che_cosa_e(oggetto: str, dettagli: str = "") -> dict:
    """{"tipo": "oggetto" | "figura" | "", "inglese": come cercarlo}. Vuoto se nessuno risponde in fretta."""
    domanda = ("Una persona vuole il modello 3D di: " + oggetto.strip()[:200] + (f"\nHa detto: {dettagli.strip()[:400]}" if dettagli.strip() else "")
               + '\nRispondi solo con questo JSON: {"tipo":"oggetto" se è una cosa costruita dall\'uomo (attrezzo, apparecchio, mobile, veicolo, contenitore, gioco, '
               'strumento, dispositivo), "figura" se è una persona, un personaggio, un animale, una pianta, un cibo, una statua, un teschio o una forma artistica,'
               '"inglese":"nome in inglese per cercarne le foto, 2-5 parole, con marca e modello se li ha detti"}')
    try:
        msg, _ = await llm.chat([{"role": "user", "content": domanda}], max_token=300, temperatura=0, attesa=12, locale=False)
        d = json.loads(re.search(r"\{.*\}", msg.content or "", re.S).group(0))
        tipo = str(d.get("tipo") or "").lower()
        return {"tipo": "figura" if "figur" in tipo else "oggetto" if "ogget" in tipo else "", "inglese": str(d.get("inglese") or "")[:80]}
    except Exception as e:  # noqa: BLE001 - senza risposta si va avanti con quello che si sa
        log.info("Che cos'è «%s»: %s", oggetto[:40], str(e)[:120] or type(e).__name__)
        return {"tipo": "", "inglese": ""}


async def _giudizio(oggetto: str, versioni: list[list[dict]], foto: bytes | None) -> int | None:
    """Quale versione somiglia di più all'oggetto vero (la posizione). Una correzione ogni tanto ne rovina un'altra: prima di consegnare si
    guardano fianco a fianco. None se nessuno può guardare."""
    from . import ritratto_3d

    try:
        fianco = ritratto_3d.jpeg(await asyncio.to_thread(ritratto_3d.confronto, versioni))
        domanda = (("La prima immagine sono foto vere, la seconda" if foto else "L'immagine") + f" mostra {len(versioni)} versioni dello stesso modello 3D di «{oggetto}», una per riga. "
                   "Quale somiglia di più all'oggetto vero, vista da ogni lato? Una versione con qualcosa di assurdo (una lastra o una punta che spunta, un pezzo che vola, "
                   'un buco dove non c\'è) perde sempre contro una che non ce l\'ha. Rispondi solo con questo JSON: {"assurdo":["cosa c\'è di strano nella 1","nella 2"],"migliore":1}')
        risposta, chi, visto = await _chiedi(domanda, [x for x in (foto, fianco) if x], GIUDICI, riprovato=True, max_token=3000, temperatura=0, attesa=35, ragiona=False)
        d = _leggi(risposta, "migliore") if visto else None
        scelta = int(d["migliore"]) - 1 if d else -1
        if 0 <= scelta < len(versioni):
            log.info("Modello a pezzi «%s» (%s): tra %d versioni la migliore è la %d (%s)", oggetto[:50], chi, len(versioni), scelta + 1, str(d.get("assurdo") or "")[:260])
            return scelta
    except Exception as e:  # noqa: BLE001 - senza giudizio decidono voti e conti
        log.info("Giudizio finale non riuscito: %s", str(e)[:120] or type(e).__name__)
    return None


def _applica(progetto: dict, cambi: dict) -> dict | None:
    """Il progetto con le correzioni: pezzi rifatti, aggiunti, tolti. None se non c'è niente da cambiare."""
    nome = lambda p: str(p.get("nome") or "").strip().lower()  # noqa: E731
    buoni = lambda k: [p for p in (cambi.get(k) if isinstance(cambi.get(k), list) else []) if isinstance(p, dict) and nome(p) and p.get("forme")]  # noqa: E731
    rifatti, nuovi = {nome(p): p for p in buoni("cambia")}, buoni("aggiungi")
    via = {str(x).strip().lower() for x in (cambi.get("togli") if isinstance(cambi.get("togli"), list) else [])}
    if not (rifatti or nuovi or via):
        return None
    pezzi, visti = [], set()
    for p in progetto["pezzi"]:
        if not isinstance(p, dict) or nome(p) in via and nome(p) not in rifatti:
            continue
        # le notizie che la correzione non ripete restano quelle di prima
        pezzi.append({**p, **{k: v for k, v in rifatti[nome(p)].items() if v not in (None, "", [])}, "copie": rifatti[nome(p)].get("copie", p.get("copie"))} if nome(p) in rifatti else p)
        visti.add(nome(p))
    pezzi += [p for p in [*rifatti.values(), *nuovi] if nome(p) not in visti and not visti.add(nome(p))]
    return {**progetto, "pezzi": pezzi}


async def _prova(progetto: dict) -> tuple[list[dict], list[str]]:
    pezzi, problemi = await asyncio.to_thread(costruisci, progetto)
    if pezzi:
        problemi = problemi + await asyncio.to_thread(controlla, pezzi)
    return pezzi, problemi


async def progetta(oggetto: str, dettagli: str = "", foto: bytes | None = None) -> tuple[dict, list[dict], bool]:
    """Il progetto, i suoi pezzi costruiti e se qualcuno ha potuto guardarlo. foto: un foglio con le foto vere dell'oggetto. RuntimeError con parole semplici se non viene."""
    from . import ritratto_3d

    inizio, oggetto = time.time(), oggetto.strip()[:300]
    testo = (PROGETTO.replace("@ESEMPI@", ESEMPI).replace("@OGGETTO@", oggetto).replace("@DETTAGLI@", f"\nRichiesta: {dettagli.strip()[:600]}" if dettagli else ""))
    progetto, pezzi, problemi, immagini, fila = None, [], [], [foto] if foto else [], CERVELLI
    for giro in range(3):
        risposta, chi, visto = await _chiedi(testo.replace("@FOTO@", CON_FOTO if immagini else ""), immagini, fila)
        if immagini and not visto:
            immagini = []
            risposta, chi, visto = await _chiedi(testo.replace("@FOTO@", ""), [])
        progetto = _leggi(risposta)
        if progetto is not None:
            pezzi, problemi = await _prova(progetto)
            if len(pezzi) > 1:
                break
        log.info("Modello a pezzi «%s» (%s): risposta non buona", oggetto[:50], chi)
        fila = ",".join([n for n in fila.split(",") if n != chi] or [chi])  # adesso tocca a un altro
        testo = testo.split("\n\nATTENZIONE:")[0] + "\n\nATTENZIONE: la risposta di prima non era un JSON completo. Riscrivilo più corto (meno pezzi, testi più brevi), solo il JSON."
    if progetto is None or len(pezzi) < 2:
        raise RuntimeError("non sono riuscita a progettare i componenti di questo oggetto")
    log.info("Modello a pezzi «%s» (%s%s): %d pezzi, %d cose da sistemare%s", oggetto[:50], chi, ", con le foto" if visto else "", len(pezzi), len(problemi),
             ": " + "; ".join(problemi)[:300] if problemi else "")
    # com'è venuto? si guarda accanto alle foto e si corregge: due volte, tre se c'è ancora qualcosa fuori posto
    guardato_da_qualcuno = visto
    prove = [{"progetto": progetto, "pezzi": pezzi, "problemi": problemi, "voto": None}]
    for giro in range(3):
        if time.time() - inizio > MASSIMO_TEMPO - 60 or giro == 2 and not problemi:
            break
        try:
            ritratto = ritratto_3d.jpeg(await asyncio.to_thread(ritratto_3d.foglio, pezzi))
        except Exception as e:  # noqa: BLE001 - senza foto si corregge lo stesso quello che dicono i conti
            log.info("Foto del modello non riuscita: %s", e)
            ritratto = None
        viste = [x for x in (foto if visto else None, ritratto) if x]
        come = ("La prima immagine sono foto vere dell'oggetto, la seconda" if len(viste) > 1 else "L'immagine") + " è il tuo modello: da cinque lati, smontato, e sotto i pezzi uno per uno."
        domanda = (RIVEDI.replace("@OGGETTO@", oggetto).replace("@IMMAGINI@", come)
                   .replace("@PROBLEMI@", "Dai conti risultano questi problemi, da sistemare per primi:\n" + "\n".join("- " + x for x in problemi) if problemi else "")
                   .replace("@PROGETTO@", json.dumps(progetto, ensure_ascii=False, separators=(",", ":"))))
        risposta, chi, guardato = await _chiedi(domanda, viste, fine=inizio + MASSIMO_TEMPO)
        guardato_da_qualcuno = guardato_da_qualcuno or guardato
        if viste and not guardato:
            if not problemi:
                break
            risposta, chi, _ = await _chiedi(domanda.replace(come, ""), [])
        cambi = _leggi(risposta, "voto")
        if cambi is None:
            break
        try:
            voto = float(cambi.get("voto") or 0)
        except (TypeError, ValueError):
            voto = 0.0
        prove[-1]["voto"] = voto
        if len(prove) > 1 and voto < prove[-2]["voto"]:  # l'ultima correzione ha peggiorato le cose: si torna indietro e ci si ferma
            log.info("Modello a pezzi «%s»: voto %.0f, era meglio prima", oggetto[:50], voto)
            break
        nuovo = _applica(progetto, cambi)
        if nuovo is None:
            log.info("Modello a pezzi «%s»: voto %.0f, va bene così", oggetto[:50], voto)
            break
        pezzi_nuovi, problemi_nuovi = await _prova(nuovo)
        # una correzione che sposta mezzo pezzo di troppo si tiene: il giro dopo la rimette a posto (alla fine si sceglie)
        meglio = len(pezzi_nuovi) > 1 and len(problemi_nuovi) <= len(problemi) + 2
        log.info("Modello a pezzi «%s» (%s): voto %.0f, difetti: %s; correzione %s (%d pezzi, %d cose da sistemare, %.0f s)", oggetto[:50], chi, voto,
                 "; ".join(str(x) for x in (cambi.get("difetti") or [])[:5])[:300], "tenuta" if meglio else "scartata", len(pezzi_nuovi), len(problemi_nuovi), time.time() - inizio)
        if meglio:
            progetto, pezzi, problemi = nuovo, pezzi_nuovi, problemi_nuovi
            prove.append({"progetto": progetto, "pezzi": pezzi, "problemi": problemi, "voto": None})
        if meglio and voto >= 8 and not problemi:
            break
    # la versione che somiglia di più, con meno cose fuori posto (l'ultima, che nessuno ha ancora guardato, vale quanto quella di prima)
    punti = [(p["voto"] if p["voto"] is not None else (prove[i - 1]["voto"] or 0) + 0.4 if i else 0) - 0.7 * len(p["problemi"]) for i, p in enumerate(prove)]
    scelta = prove[max(range(len(prove)), key=lambda i: (punti[i], i))]
    if len(prove) > 1:
        ultime = prove[-3:]
        quale = await _giudizio(oggetto, [p["pezzi"] for p in ultime], foto if visto else None)
        scelta = ultime[quale] if quale is not None else scelta
    progetto, pezzi, problemi = scelta["progetto"], scelta["pezzi"], scelta["problemi"]
    buoni = _senza_volanti(pezzi) if problemi else pezzi
    if len(buoni) < len(pezzi):
        log.info("Modello a pezzi «%s»: tolte %d copie rimaste a mezz'aria", oggetto[:50], len(pezzi) - len(buoni))
        pezzi, problemi = buoni, await asyncio.to_thread(controlla, buoni)
    schegge = await asyncio.to_thread(_senza_schegge, pezzi)
    if schegge:
        log.info("Modello a pezzi «%s»: tolte %d schegge staccate", oggetto[:50], schegge)
    if problemi:
        log.info("Modello a pezzi «%s»: resta da sistemare %s", oggetto[:50], "; ".join(problemi)[:300])
    return progetto, pezzi, guardato_da_qualcuno


def _pelle(p: dict) -> dict:
    """I triangoli di un pezzo pronti per il file: spigoli vivi e, dove serve, un colore per punto."""
    parti = [vivi(v, f) for v, f, _ in p["solidi"]]
    v = np.vstack([x for x, _ in parti])
    f = np.vstack([y + n for (_, y), n in zip(parti, np.cumsum([0] + [len(x) for x, _ in parti]))])
    tinte = p.get("tinte") or []
    if not any(tinte):
        return {"vertici": v, "facce": f}
    base = attrezzi._colore(p["dati"].get("colore"))
    rgb = lambda c: [int(c[k:k + 2], 16) / 255 for k in (1, 3, 5)]  # noqa: E731
    return {"vertici": v, "facce": f, "tinte": np.vstack([np.tile(rgb(t or base), (len(x), 1)) for (x, _), t in zip(parti, tinte)])}


async def crea(oggetto: str, dettagli: str = "", nome_inglese: str = "") -> dict:
    """{"glb": il file, "nome", "funzione", "pezzi": [nomi], "misure_mm"}. Il file porta dentro le schede di tutti i componenti."""
    from . import creativita, modelli_online

    if not nome_inglese:
        nome_inglese = (await che_cosa_e(oggetto, dettagli))["inglese"]
    try:  # le foto vere: senza, si lavora a memoria e l'oggetto viene generico
        foto = await asyncio.wait_for(modelli_online.foglio_foto(nome_inglese or oggetto), 30)
    except Exception as e:  # noqa: BLE001 - senza internet o siti che non rispondono
        log.info("Foto vere non trovate: %s", str(e)[:120] or type(e).__name__)
        foto = None
    progetto, pezzi, guardato = await progetta(oggetto, dettagli, foto)
    pulito = creativita._pulisci_testo
    nome = pulito(progetto.get("nome"), 50) or oggetto.strip()[:50]
    tutto = {"nome": nome, "funzione": pulito(progetto.get("funzione"), 200),
             **{k: creativita._campo(progetto, k, m) for k, m in (("funzionamento", 220), ("attrezzi", 110), ("consiglio", 170), ("attenzione", 140))}}
    pronti = []
    for p in pezzi:
        d = p["dati"]
        scheda = {k: creativita._campo(d, k, m) for k, m in creativita.CAMPI_SCHEDA.items()}
        try:
            densita = float(str(d.get("densita") or 0).replace(",", "."))
        except ValueError:
            densita = 0.0
        scheda["densita"] = round(densita, 2) if 0.02 <= densita <= 22.6 and scheda["materiale"] else 0
        # come esce davvero, per chi lo smonta nell'ologramma: da che parte, e dopo quali altri pezzi
        copie = d.get("copie") if isinstance(d.get("copie"), dict) else {}
        esce = str(d.get("esce") or "").lower().strip()
        in_cerchio = copie.get("attorno") is not None and LATI.get(esce, (3,))[0] != "xyz".find(str(copie.get("asse") or "y").lower()[:1])
        if esce in LATI and not in_cerchio:
            scheda["esce"] = esce
        nomi_tutti = {re.sub(r"\s+\d+(-\d+)?$", "", x["nome"]).lower() for x in pezzi}
        dopo = [str(x).strip().lower()[:34] for x in (d.get("dopo") if isinstance(d.get("dopo"), list) else [])[:12]]
        scheda["dopo"] = [x for x in dopo if x in nomi_tutti and x != str(d.get("nome") or "").strip().lower()[:34]]
        if p["quanti"] > 1:
            scheda["curiosita"] = scheda["curiosita"] or f"Qui sono {p['quanti']} insieme."
        pronti.append({"nome": p["nome"], "funzione": pulito(d.get("funzione"), 200), "colore": d.get("colore"), "scheda": scheda,
                       "finitura": d.get("finitura"), **await asyncio.to_thread(_pelle, p)})
    dati = await asyncio.to_thread(attrezzi.glb, pronti, tutto)
    destinazione = creativita._nome_file(creativita._slug(nome), "glb")
    await asyncio.to_thread(destinazione.write_bytes, dati)
    punti = np.vstack([v for p in pezzi for v, _, _ in p["solidi"]])
    lati = np.ptp(punti, axis=0)
    log.info("Modello a pezzi pronto: %s, %d pezzi, %.0f x %.0f x %.0f mm", destinazione.name, len(pronti), lati[0], lati[2], lati[1])
    return {"glb": destinazione, "nome": nome, "funzione": tutto["funzione"], "pezzi": [p["nome"] for p in pronti],
            "misure_mm": [round(float(x), 1) for x in (lati[0], lati[2], lati[1])],
            "a_memoria": not guardato}

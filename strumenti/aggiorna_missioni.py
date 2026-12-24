#!/usr/bin/env python3
"""Aggiorna data/missioni.json: a quale tipo di missione appartiene ogni satellite attivo.

Le categorie vengono da due fonti vere e pubbliche, mai da supposizioni:
1. i gruppi GP "per scopo" di CelesTrak (stazioni, navigazione, meteo, scienza, militari, comunicazioni, ...);
2. per l'osservazione della Terra, i nomi di costellazioni di cui si sa con certezza il tipo di sensore
   (per esempio SENTINEL-1 è radar, SENTINEL-2 è ottico), e il gruppo "sar" di CelesTrak per il radar.
Un satellite finisce in una sola categoria. Se ricade in più d'una vince la prima di questo elenco:
stazioni > nav > meteo > radar > ottica > eo > scienza > mil > com > tec > altro.
I satelliti che non stanno in nessuna categoria non compaiono nel file: la pagina li mostra come "non classificati".

Uso:   python3 strumenti/aggiorna_missioni.py            (dalla cartella del sito; serve data/active.txt)
       python3 strumenti/aggiorna_missioni.py --in-linea https://utente.github.io/atlante
       python3 strumenti/aggiorna_missioni.py --prova    (scarica e controlla, ma non scrive nulla)
Con --in-linea si parte dal file del sito già pubblicato, se è più recente di quello nella cartella; con --solo-ripresa ci si ferma lì
(quando cambia il sito: le categorie si rifanno al giro di ogni giorno).
Con --cache CARTELLA le risposte di CelesTrak si salvano lì (un file CSV per gruppo) e, se ci sono già, non si scaricano di nuovo:
serve per provare lo strumento senza rete e senza pesare sul server.
Serve solo Python 3, senza librerie aggiuntive.
Esce con 0 se il file è aggiornato o già recente, con 1 se i dati non hanno superato i controlli (il file vecchio resta com'è).

Educazione verso CelesTrak (https://celestrak.org/usage-policy.php): una richiesta per gruppo, in formato CSV e compresso,
con una pausa di un secondo tra l'una e l'altra; i gruppi cambiano ogni 2 ore, quindi con un file più giovane di 2 ore non si scarica nulla.
Alla prima risposta diversa da 200 (rete esclusa) lo strumento si ferma: non riprova e non segue i reindirizzamenti.
Si ferma anche se CelesTrak non risponde per due gruppi di fila o se il giro dura più di --minuti: i gruppi sono quasi quaranta e,
con un'attesa piena per ognuno, il sito resterebbe da pubblicare per ore.
"""
import argparse, csv, datetime, gzip, io, json, pathlib, re, sys, time, urllib.error, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fonti

RADICE = pathlib.Path(__file__).resolve().parent.parent
AGENTE = 'keplario/1.0 (aggiornamento giornaliero delle categorie di missione)'
URL_GRUPPO = 'https://celestrak.org/NORAD/elements/gp.php?GROUP=%s&FORMAT=csv'
PAUSA = 1.0                 # secondi tra una richiesta e l'altra a CelesTrak
ATTESA = 45                 # secondi di silenzio dopo i quali una richiesta si considera persa
MUTI_DI_FILA = 2            # gruppi di fila senza risposta dopo i quali si smette di chiedere
ETA_MINIMA = 2 * 3600       # i gruppi di CelesTrak si aggiornano ogni 2 ore: un file più giovane non si rifà
FONTE = 'CelesTrak, gruppi GP per scopo; ottica e radar dai nomi delle costellazioni'

# Categorie in ordine di priorità: se un satellite ricade in più d'una vince la prima.
PRIORITA = ['stazioni', 'nav', 'meteo', 'radar', 'ottica', 'eo', 'scienza', 'mil', 'com', 'tec', 'altro']
# Ordine delle chiavi nel file (è quello concordato con la pagina)
ORDINE_FILE = ['stazioni', 'com', 'nav', 'meteo', 'ottica', 'radar', 'eo', 'scienza', 'tec', 'mil', 'altro']

# Gruppi GP di CelesTrak che esistono davvero (verificato sull'indice https://celestrak.org/NORAD/elements/ il 2026-12-04).
# Voce: (gruppo, categoria, espressione che il nome del satellite deve soddisfare, oppure None per prenderli tutti).
GRUPPI = [
    ('stations', 'stazioni', None),
    ('gnss', 'nav', None), ('gps-ops', 'nav', None), ('glo-ops', 'nav', None), ('galileo', 'nav', None),
    ('beidou', 'nav', None), ('sbas', 'nav', None),
    ('weather', 'meteo', None),
    # Osservazione della Terra, sensore non specificato: l'eventuale ottica o radar si decide dopo, dai nomi
    ('resource', 'eo', None), ('dmc', 'eo', None), ('planet', 'eo', None), ('spire', 'eo', None),
    # Gruppo di CelesTrak per i radar ad apertura sintetica (SAR): fonte diretta per la categoria radar
    ('sar', 'radar', None),
    ('science', 'scienza', None), ('geodetic', 'scienza', None),
    ('military', 'mil', None),
    ('intelsat', 'com', None), ('ses', 'com', None), ('eutelsat', 'com', None), ('telesat', 'com', None),
    ('starlink', 'com', None), ('oneweb', 'com', None), ('qianfan', 'com', None), ('hulianwang', 'com', None),
    ('kuiper', 'com', None), ('iridium-NEXT', 'com', None), ('orbcomm', 'com', None), ('globalstar', 'com', None),
    ('amateur', 'com', None), ('satnogs', 'com', None), ('x-comm', 'com', None), ('other-comm', 'com', None),
    # Il gruppo tdrss elenca chi usa il sistema TDRSS (anche Hubble, ISS, MMS...), non chi è un satellite di comunicazione:
    # si tengono solo i veri TDRS.
    ('tdrss', 'com', r'^TDRS\b'),
    ('engineering', 'tec', None), ('education', 'tec', None),
    # sarsat elenca anche GPS, Galileo e meteorologici che portano un ricevitore di soccorso: questi vincono per priorità
    ('sarsat', 'altro', None), ('argos', 'altro', None),
    ('radar', 'altro', None),            # in CelesTrak "radar" è "Radar Calibration": sfere e satelliti di taratura dei radar a terra
]
# Gruppi del primo elenco di CelesTrak che non esistono più o non sono mai esistiti (verificato il 2026-12-04, per memoria):
#   noaa, goes, nnss, musson, swarm, gorizont, raduga, molniya, other.   (weather contiene già i meteorologici)
NON_USATI = ['active', 'visual', 'last-30-days', 'analyst', 'cubesat', 'geo', 'fengyun-1c-debris', 'iridium-33-debris', 'cosmos-2251-debris']

# Se più di tanti gruppi non si scaricano, il file nuovo non è affidabile e resta il vecchio.
MAX_MANCANTI = 4
# Soglia minima di satelliti classificati. Il 2026-12-04, con 16 925 satelliti attivi, ne risultano classificati 14 524:
# 11 177 sono Starlink, tutti gli altri gruppi insieme ne danno circa 3 350. Sotto 5 000 manca quindi di sicuro Starlink
# (o altro di grosso) e il file nuovo, senza i dati ripresi dal precedente, non è completo: meglio tenere il vecchio.
# Se esiste un file precedente vale anche il 60 % del suo totale.
MINIMO_CLASSIFICATI = 5000
FRAZIONE_PRECEDENTE = 0.6

# ---------------------------------------------------------------------------------------------------------------------------
# Nomi di costellazioni di cui si conosce con certezza il tipo di sensore. Le espressioni partono dall'inizio del nome,
# così come sta in data/active.txt (per esempio "SENTINEL-1A", "ICEYE-X2", "ARIRANG-5 (KOMPSAT-5)").
# Le famiglie che mescolano ottico e radar (GAOFEN, YAOGAN, HUANJING, TIANHUI, SENTINEL-3, -5P, -6...) non stanno qui: restano "eo".
# ---------------------------------------------------------------------------------------------------------------------------
TABELLA_RADAR = [
    (r'^SENTINEL-1[A-D]\b', 'ESA, Copernicus Sentinel-1, C-SAR'),
    (r'^COSMO-SKYMED \d', 'ASI e Difesa italiana, COSMO-SkyMed, SAR in banda X'),
    (r'^CSG-\d', 'ASI e Difesa italiana, COSMO-SkyMed seconda generazione, SAR in banda X'),
    (r'^ICEYE-', 'ICEYE, SAR in banda X'),
    (r'^CAPELLA-\d', 'Capella Space, SAR in banda X'),
    (r'^UMBRA-\d', 'Umbra, SAR in banda X'),
    (r'^(TERRASAR-X|TANDEM-X)\b', 'DLR e Airbus, SAR in banda X'),
    (r'^PAZ\b', 'Hisdesat, SAR in banda X'),
    (r'^RADARSAT-2\b', 'Agenzia spaziale canadese e MDA, SAR in banda C'),
    (r'^RCM-\d', 'Agenzia spaziale canadese, RADARSAT Constellation, SAR in banda C'),
    (r'^SAOCOM \d', 'CONAE (Argentina), SAR in banda L'),
    (r'^ALOS-[24]\b', 'JAXA, PALSAR-2 e PALSAR-3, SAR in banda L'),
    (r'^NISAR\b', 'NASA e ISRO, SAR in banda L e S'),
    (r'^(ARIRANG-[56] \(KOMPSAT-[56]\)|KOMPSAT-[56])(?![0-9A-Z])', 'KARI (Corea del Sud), KOMPSAT-5 e -6, SAR in banda X'),
    (r'^RISAT-\d', 'ISRO, RISAT, SAR (X per RISAT-2, C per RISAT-1)'),
    (r'^EOS-0?4$', 'ISRO, EOS-04 (RISAT-1A), SAR in banda C'),
    (r'^NOVASAR\b', 'SSTL, NovaSAR, SAR in banda S'),
    (r'^STRIX-', 'Synspective, StriX, SAR in banda X'),
    (r'^QPS-SAR-\d', 'iQPS, QPS-SAR, SAR in banda X'),
    (r'^BIOMASS$', 'ESA, Biomass, SAR in banda P'),
    (r'^SAR-LUPE \d', 'Bundeswehr, SAR-Lupe, SAR in banda X'),
    (r'^DS-SAR\b', 'DSTA e ST Engineering (Singapore), SAR in banda X'),
    (r'^TELEOS-2\b', 'ST Engineering (Singapore), TeLEOS-2, SAR in banda X'),
    (r'^LUDI TANCE.*\(L-SAR', 'CASC (Cina), Ludi Tance, SAR in banda L'),
    (r'^ASNARO-2\b', 'NEC e JAXA, ASNARO-2, SAR in banda X'),
]
TABELLA_OTTICA = [
    (r'^SENTINEL-2[A-D]\b', 'ESA, Copernicus Sentinel-2, MSI multispettrale'),
    (r'^LANDSAT[ -]\d', 'NASA e USGS, Landsat, OLI/ETM+ multispettrale'),
    (r'^WORLDVIEW-\d', 'Maxar, WorldView, pancromatico e multispettrale'),
    (r'^LEGION \d', 'Maxar, WorldView Legion, pancromatico e multispettrale'),
    (r'^GEOEYE[ -]\d', 'Maxar, GeoEye-1, pancromatico e multispettrale'),
    (r'^PLEIADES', 'Airbus e CNES, Pléiades e Pléiades Neo, pancromatico e multispettrale'),
    (r'^SPOT \d', 'Airbus, SPOT 6 e 7, pancromatico e multispettrale'),
    (r'^CO3D \d', 'CNES e Airbus, CO3D, immagini stereo ottiche'),
    (r'^(FLOCK|DOVE)\b', 'Planet, Dove/SuperDove, multispettrale'),
    (r'^SKYSAT-', 'Planet, SkySat, pancromatico e multispettrale'),
    (r'^PELICAN-\d', 'Planet, Pelican, pancromatico e multispettrale'),
    (r'^TANAGER-\d', 'Planet e Carbon Mapper, Tanager, spettrometro iperspettrale'),
    (r'^JILIN', 'Chang Guang Satellite (Cina), Jilin-1, ottico e video'),
    (r'^SUPERVIEW', 'Siwei (Cina), SuperView, pancromatico e multispettrale'),
    (r'^(ARIRANG-[23] \(KOMPSAT-[23]\)|KOMPSAT-(2|3A?|7))(?![0-9A-Z])', 'KARI (Corea del Sud), KOMPSAT-2, -3, -3A e -7, ottico'),
    (r'^CARTOSAT-\d', 'ISRO, Cartosat, pancromatico'),
    (r'^RESOURCESAT-\d', 'ISRO, Resourcesat, LISS multispettrale'),
    (r'^PRISMA\b', 'ASI, PRISMA, iperspettrale'),
    (r'^ENMAP\b', 'DLR, EnMAP, iperspettrale'),
    (r'^DEIMOS', 'Elecnor Deimos, DEIMOS-1 e -2, multispettrale'),
    (r'^CBERS \d', 'CNSA e INPE, CBERS, pancromatico e multispettrale'),
    (r'^ZIYUAN [13]-', 'CRESDA (Cina), Ziyuan-1 e -3, ottico'),
    (r'^NUSAT-\d', 'Satellogic, NewSat, multispettrale e iperspettrale'),
    (r'^EROS ', 'ImageSat International, EROS, pancromatico'),
    (r'^ASNARO$', 'NEC e JAXA, ASNARO-1, pancromatico e multispettrale'),
    (r'^KAZEOSAT \d', 'Kazakhstan Gharysh Sapary, KazEOSat, ottico'),
    (r'^GOKTURK', 'Turchia, Göktürk, ottico'),
    (r'^RASAT\b', 'TÜBİTAK UZAY (Turchia), RASAT, ottico'),
    (r'^DUBAISAT-\d', 'MBRSC (Emirati Arabi Uniti), DubaiSat, ottico'),
    (r'^KHALIFASAT\b', 'MBRSC (Emirati Arabi Uniti), KhalifaSat, ottico'),
    (r'^VNREDSAT', 'Vietnam, VNREDSat-1, ottico'),
    (r'^THEOS\b', 'GISTDA (Thailandia), THEOS e THEOS-2, ottico'),
    (r'^ALSAT-[12]', 'Agenzia spaziale algerina, AlSat-1 e -2, ottico'),
]
_RADAR = [(re.compile(e), c) for e, c in TABELLA_RADAR]
_OTTICA = [(re.compile(e), c) for e, c in TABELLA_OTTICA]
_FILTRI = {g: re.compile(f) for g, _, f in GRUPPI if f}


class ErroreHttp(Exception):
    """CelesTrak ha risposto con un codice diverso da 200: secondo la loro politica d'uso ci si ferma subito."""
    def __init__(self, codice):
        super().__init__('HTTP %s' % codice)
        self.codice = codice


class _SenzaReindirizzamenti(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None                                  # un 301 diventa un errore: la politica di CelesTrak chiede di fermarsi


_APRI_CELESTRAK = urllib.request.build_opener(_SenzaReindirizzamenti)


def scarica(url, tentativi=2):
    """Scarica un testo da CelesTrak: niente reindirizzamenti, un codice diverso da 200 ferma tutto senza riprovare.
    Si riprova solo se la rete stessa non risponde (timeout, DNS)."""
    ultimo, attesa = None, ATTESA
    if fonti.sito_muto(url):                         # non ha risposto agli strumenti di prima: un tentativo solo, breve
        tentativi, attesa = 1, fonti.ATTESA_MUTO
    for n in range(tentativi):
        try:
            rich = urllib.request.Request(url, headers={'User-Agent': AGENTE, 'Accept': 'text/csv,text/plain,*/*', 'Accept-Encoding': 'gzip'})
            with _APRI_CELESTRAK.open(rich, timeout=attesa) as r:
                if r.status != 200:
                    raise ErroreHttp(r.status)
                dati = r.read()
                if (r.headers.get('Content-Encoding') or '').lower() == 'gzip':
                    dati = gzip.decompress(dati)
                fonti.segna(url, False)
                return dati.decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            raise ErroreHttp(e.code) from None
        except ErroreHttp:
            raise
        except Exception as e:                       # rete assente o lenta
            ultimo = e
            if n < tentativi - 1:
                time.sleep(10 * (n + 1))
    fonti.segna(url, True)
    raise ultimo


def decodifica_norad(s):
    """Numero di catalogo da quello del TLE: oltre 99 999 la prima cifra è una lettera (Alpha-5: A=10 ... Z=33, senza I e O)."""
    s = s.strip()
    if s and 'A' <= s[0] <= 'Z':
        c = ord(s[0])
        v = c - 55 - (c > 73) - (c > 79)
        return v * 10000 + int(s[1:])
    return int(s)


def leggi_catalogo(testo):
    """data/active.txt (nome, riga 1, riga 2) -> {numero di catalogo: nome}."""
    righe = testo.replace('\r', '').split('\n')
    cat = {}
    for i, r in enumerate(righe):
        if r.startswith('1 ') and len(r) >= 7 and i > 0 and not righe[i - 1].startswith(('1 ', '2 ')):
            try:
                cat[decodifica_norad(r[2:7])] = righe[i - 1].strip()
            except ValueError:
                continue
    return cat


def leggi_gruppo(testo):
    """CSV GP di CelesTrak -> {numero di catalogo: nome}. Il numero è già un intero, anche oltre 99 999."""
    fuori = {}
    for r in csv.DictReader(io.StringIO(testo)):
        try:
            fuori[int(r['NORAD_CAT_ID'])] = (r.get('OBJECT_NAME') or '').strip()
        except (KeyError, ValueError, TypeError):
            continue
    return fuori


def categoria_da_nome(nome):
    """'radar', 'ottica' o None, secondo le tabelle dei nomi."""
    for rx, _ in _RADAR:
        if rx.match(nome):
            return 'radar'
    for rx, _ in _OTTICA:
        if rx.match(nome):
            return 'ottica'
    return None


def classifica(catalogo, gruppi):
    """catalogo: {norad: nome} dei satelliti attivi; gruppi: {gruppo: {norad: nome}}. Restituisce {norad: categoria}.
    Chi sta in più categorie prende la prima secondo PRIORITA; le tabelle dei nomi valgono per tutti i satelliti attivi,
    ma per priorità non scavalcano mai stazioni, nav e meteo."""
    candidati = {}
    for gruppo, cat, _ in GRUPPI:
        if gruppo not in gruppi:
            continue
        filtro = _FILTRI.get(gruppo)
        for n, nome in gruppi[gruppo].items():
            if n in catalogo and (filtro is None or filtro.match(catalogo[n] or nome)):
                candidati.setdefault(n, set()).add(cat)
    for n, nome in catalogo.items():
        c = categoria_da_nome(nome)
        if c:
            candidati.setdefault(n, set()).add(c)
    return {n: min(cs, key=PRIORITA.index) for n, cs in candidati.items()}


def costruisci(catalogo, gruppi, mancanti, precedente, adesso):
    """Il documento da scrivere. Per i gruppi mancanti si riprendono, dal file precedente, i satelliti che stavano
    nella stessa categoria e che oggi non risultano altrove (e sono ancora nel catalogo)."""
    cat = classifica(catalogo, gruppi)
    riportati = 0
    if precedente:
        da_riportare = {c for g, c, _ in GRUPPI if g in mancanti}
        vecchi = precedente.get('norad', {})
        for c in da_riportare:
            for n in vecchi.get(c, []):
                if n in catalogo and n not in cat:
                    cat[n] = c
                    riportati += 1
    liste = {c: [] for c in ORDINE_FILE}
    for n in sorted(cat):
        liste[cat[n]].append(n)
    doc = {'versione': 1, 'aggiornato': adesso, 'fonte': FONTE, 'gruppi_mancanti': sorted(mancanti), 'norad': {c: liste[c] for c in ORDINE_FILE}}
    return doc, riportati


def controlla(doc, precedente=None):
    """Elenco dei problemi del documento (vuoto se è buono)."""
    problemi = []
    try:
        doc = json.loads(json.dumps(doc))
        if doc.get('versione') != 1 or not isinstance(doc.get('aggiornato'), str):
            problemi.append('intestazione sbagliata')
        norad = doc['norad']
        if sorted(norad) != sorted(ORDINE_FILE):
            problemi.append('categorie sbagliate: %s' % sorted(norad))
        visti, totale = set(), 0
        for c in ORDINE_FILE:
            lista = norad.get(c)
            if not isinstance(lista, list) or any(type(x) is not int or x <= 0 for x in lista) or lista != sorted(lista):
                problemi.append('lista %s non valida' % c)
                continue
            doppi = visti.intersection(lista)
            if doppi or len(set(lista)) != len(lista):
                problemi.append('numeri ripetuti in %s' % c)
            visti.update(lista)
            totale += len(lista)
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        return ['formato non valido (%s)' % e]
    minimo = MINIMO_CLASSIFICATI
    if precedente:
        minimo = max(minimo, int(FRAZIONE_PRECEDENTE * totale_file(precedente)))
    if totale < minimo:
        problemi.append('solo %d satelliti classificati (ne servono almeno %d)' % (totale, minimo))
    if len(doc.get('gruppi_mancanti', [])) > MAX_MANCANTI:
        problemi.append('%d gruppi non scaricati (al massimo %d): %s' % (len(doc['gruppi_mancanti']), MAX_MANCANTI, ', '.join(doc['gruppi_mancanti'])))
    return problemi


def totale_file(doc):
    try:
        return sum(len(v) for v in doc['norad'].values())
    except (KeyError, TypeError, AttributeError):
        return 0


def leggi_file(f):
    try:
        return json.loads(f.read_text(encoding='utf-8'))
    except Exception:
        return None


def scrivi(f, doc):
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')


def riprendi(base, f):
    """Se il sito in linea ha un file valido e più recente di quello locale, lo copia nella cartella."""
    try:
        testo = fonti.in_linea(base, 'data/missioni.json')
        doc = json.loads(testo)
        locale = leggi_file(f)
        if locale and not str(doc.get('aggiornato', '')) > str(locale.get('aggiornato', '')):
            return
        if controlla(doc):
            print('Sito in linea: file delle missioni non valido, lo ignoro')
            return
        scrivi(f, doc)
        print(f'Ripreso dal sito in linea il file del {doc["aggiornato"]} ({totale_file(doc)} satelliti)')
    except Exception as e:
        print(f'Sito in linea: niente da riprendere ({e})')


def e_recente(doc, adesso):
    try:
        t = datetime.datetime.strptime(doc['aggiornato'], '%Y-%m-%dT%H:%M:%SZ')
        return 0 <= (adesso.replace(tzinfo=None) - t).total_seconds() < ETA_MINIMA
    except Exception:
        return False


def scarica_gruppi(cache=None, minuti=8):
    """Scarica ogni gruppo una volta sola. Restituisce ({gruppo: {norad: nome}}, [gruppi non scaricati]).
    Alla prima risposta diversa da 200, dopo due gruppi di fila senza risposta o a tempo scaduto si ferma: i gruppi che mancano
    risultano non scaricati."""
    gruppi, mancanti, fermo, muti = {}, [], False, 0
    scadenza = time.monotonic() + minuti * 60
    nomi = []
    for g, _, _ in GRUPPI:
        if g not in nomi:                           # un gruppo può servire a due categorie: si scarica una volta
            nomi.append(g)
    primo = True
    for g in nomi:
        if not fermo and time.monotonic() > scadenza:
            print(f'{g}: {minuti:g} minuti passati. Mi fermo qui.')
            fermo = True
        if fermo:
            mancanti.append(g)
            continue
        f_cache = (pathlib.Path(cache) / (g + '.csv')) if cache else None
        try:
            if f_cache and f_cache.exists():
                testo = f_cache.read_text(encoding='utf-8')
            else:
                if not primo:
                    time.sleep(PAUSA)
                primo = False
                testo = scarica(URL_GRUPPO % g)
                if f_cache:
                    f_cache.parent.mkdir(parents=True, exist_ok=True)
                    f_cache.write_text(testo, encoding='utf-8')
            membri = leggi_gruppo(testo)
            if not membri:
                raise ValueError('nessun satellite nel file')
            gruppi[g] = membri
            muti = 0
        except ErroreHttp as e:
            print(f'{g}: {e}. Mi fermo qui, come chiede CelesTrak.')
            mancanti.append(g)
            fermo = True
        except Exception as e:
            print(f'{g}: non scaricato ({e})')
            mancanti.append(g)
            muti += 1
            if muti >= MUTI_DI_FILA:
                print('CelesTrak non risponde. Mi fermo qui.')
                fermo = True
    return gruppi, mancanti


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--cartella', default=str(RADICE / 'data'), help='cartella dei dati (predefinita: data/ del sito)')
    ap.add_argument('--in-linea', default='', metavar='INDIRIZZO', help='indirizzo del sito già pubblicato, da cui riprendere il file se più recente')
    ap.add_argument('--solo-ripresa', action='store_true', help='prende solo il file del sito in linea, senza chiedere nulla a CelesTrak')
    ap.add_argument('--minuti', type=float, default=8, help='durata massima dello scaricamento (predefinita: 8)')
    ap.add_argument('--prova', action='store_true', help='scarica e controlla, ma non scrive nulla')
    ap.add_argument('--forza', action='store_true', help='scarica anche se il file è più giovane di 2 ore')
    ap.add_argument('--cache', default='', metavar='CARTELLA', help='salva qui le risposte di CelesTrak e le riusa se già presenti')
    arg = ap.parse_args(argv)
    dati = pathlib.Path(arg.cartella)
    f_out, f_tle = dati / 'missioni.json', dati / 'active.txt'
    if arg.solo_ripresa:
        if arg.in_linea:
            riprendi(arg.in_linea, f_out)
        doc = leggi_file(f_out)
        print(f'Solo ripresa: vale il file del {doc["aggiornato"]}' if doc else 'Solo ripresa: il file delle missioni non c\'è')
        return 0 if doc else 1
    try:
        catalogo = leggi_catalogo(f_tle.read_text(encoding='utf-8'))
    except OSError as e:
        print(f'Manca il catalogo dei satelliti ({e}): prima va eseguito aggiorna_tle.py')
        return 1
    if len(catalogo) < 1000:
        print(f'Il catalogo ha solo {len(catalogo)} satelliti: troppo pochi per classificarli')
        return 1
    if arg.in_linea and not arg.prova:
        riprendi(arg.in_linea, f_out)
    precedente = leggi_file(f_out)
    adesso = datetime.datetime.now(datetime.timezone.utc)
    if precedente and not (arg.forza or arg.prova or arg.cache) and e_recente(precedente, adesso):
        print(f'Il file è del {precedente["aggiornato"]}, più giovane di 2 ore: nessuna richiesta a CelesTrak')
        return 0

    gruppi, mancanti = scarica_gruppi(arg.cache or None, arg.minuti)
    doc, riportati = costruisci(catalogo, gruppi, mancanti, precedente, adesso.strftime('%Y-%m-%dT%H:%M:%SZ'))
    problemi = controlla(doc, precedente)
    if problemi:
        print('File delle missioni scartato: ' + '; '.join(problemi) + '. Il file esistente resta com\'è.')
        return 1
    totale = totale_file(doc)
    if mancanti:
        print(f'Gruppi non scaricati: {", ".join(mancanti)} ({riportati} satelliti ripresi dal file precedente)')
    riassunto = ', '.join(f'{c} {len(doc["norad"][c])}' for c in ORDINE_FILE)
    print(f'{totale} satelliti classificati su {len(catalogo)} attivi ({riassunto})')
    if arg.prova:
        print('--prova: non scrivo nulla.')
        return 0
    scrivi(f_out, doc)
    print(f'Scritto {f_out}')
    return 0


if __name__ == '__main__':
    sys.exit(main())

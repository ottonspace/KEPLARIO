#!/usr/bin/env python3
"""Aggiorna data/probes.json: le orbite delle sonde oltre l'orbita terrestre, da JPL Horizons.

Per ogni sonda chiede a Horizons posizione e velocità (terna ICRF, tempi TDB) e le riduce
alla forma che la pagina sa propagare da sola:

  tipo "fit"  orbiter attorno a Luna, Marte, Giove: elementi medi nel piano equatoriale del corpo,
              con deriva lineare di nodo e pericentro e moto medio con termine quadratico. Attorno a Luna e Marte
              c'è anche il campo "medi": gli stessi elementi a pezzi, uno nuovo ogni volta che l'orbita cambia, da dieci
              giorni fa fin dove arrivano le previsioni di Horizons (al più 90 giorni). La pagina usa questi, con lo scarto
              misurato; il modello unico resta di riserva;
  tipo "kep"  sonde in orbita attorno al Sole: elementi kepleriani a tratti; un tratto nuovo
              comincia quando quello prima si scosta troppo dalle effemeridi (sorvoli, spinta continua).
              Dopo la cattura i tratti sono attorno al corpo che tiene la sonda; per MAVEN (campo "medi"),
              da lì in poi, elementi medi come quelli del tipo "fit", a pezzi: uno nuovo quando l'orbita cambia;
  tipo "L"    veicoli ai punti di Lagrange Sole-Terra: nessun dato, la pagina li disegna sul punto.

Una sonda che Horizons non restituisce (o restituisce con un nome inatteso) conserva i dati
che aveva: il file viene riscritto solo con ciò che è stato verificato.
Le sonde del passato (campo "storica") non si rifanno ogni giorno: solo con --solo, dal primo dato alla fine della missione.

Uso:   python3 strumenti/aggiorna_sonde.py              (dalla cartella del sito)
       python3 strumenti/aggiorna_sonde.py --solo LRO,MRO --prova
       python3 strumenti/aggiorna_sonde.py --in-linea https://utente.github.io/atlante
Con --in-linea i "dati di prima" sono quelli del sito già pubblicato, se più recenti di quelli nella cartella.
Basta Python 3; numpy serve solo agli elementi a pezzi degli orbiter: se manca restano quelli di prima.
Esce con 0 se almeno una sonda è stata aggiornata, con 1 se Horizons non ha dato nulla.
"""
import argparse, bisect, datetime, json, math, pathlib, re, sys, time, urllib.parse, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fonti

RADICE = pathlib.Path(__file__).resolve().parent.parent
API = 'https://ssd.jpl.nasa.gov/api/horizons.api'
AGENTE = 'keplario/1.0 (aggiornamento giornaliero delle sonde)'
D2R, R2D, TAU = math.pi / 180, 180 / math.pi, 2 * math.pi

# Costanti uguali a quelle della pagina (tabella BDEF di index.html): se cambiano lì, vanno cambiate qui.
GM = {'sun': 132712440041.279, 'mercury': 22031.8686, 'venus': 324858.592, 'earth': 398600.4418, 'moon': 4902.800118,
      'mars': 42828.374857, 'jupiter': 126686531.9, 'saturn': 37931206.2, 'uranus': 5793951.3, 'neptune': 6835099.5}
POLO = {'mercury': (281.0103, 61.4155), 'venus': (272.76, 67.16), 'moon': (269.9949, 66.5392), 'mars': (317.681, 52.887),
        'jupiter': (268.057, 64.495), 'saturn': (40.589, 83.537), 'uranus': (257.311, -15.175), 'neptune': (299.36, 43.46)}
CENTRO = {'sun': '500@10', 'mercury': '500@199', 'venus': '500@299', 'earth': '500@399', 'moon': '500@301',
          'mars': '500@499', 'jupiter': '500@599', 'saturn': '500@699', 'uranus': '500@799', 'neptune': '500@899'}
SFERA = {'earth': 9.25e5, 'moon': 6.6e4, 'mercury': 1.1e5, 'venus': 6.2e5, 'mars': 5.8e5, 'jupiter': 4.8e7, 'saturn': 5.5e7}   # sfera d'influenza, km

# Sonde: sigla usata dalla pagina, numero Horizons, tipo, corpo centrale, parola attesa nel nome restituito.
# Per aggiungerne una a mano: una riga qui e la sua scheda in PINFO dentro index.html.
# Quelle lanciate dopo si aggiungono da sole: strumenti/scopri_sonde.py le trova (SATCAT di CelesTrak + elenco di Horizons)
# e le scrive in data/sonde_scoperte.json, che qui sotto si somma a questo elenco con la scheda già pronta.
SONDE_FISSE = [
    dict(id='LRO', cmd='-85', tipo='fit', c='moon', nome=r'Lunar Reconnaissance|LRO'),
    dict(id='CH2', cmd='-152', tipo='fit', c='moon', nome=r'Chandrayaan'),
    dict(id='KPLO', cmd='-155', tipo='fit', c='moon', nome=r'KPLO|Danuri|Korea'),
    dict(id='ARTP1', cmd='-192', tipo='fit', c='moon', nome=r'ARTEMIS|THEMIS'),
    dict(id='ARTP2', cmd='-193', tipo='fit', c='moon', nome=r'ARTEMIS|THEMIS'),
    dict(id='MRO', cmd='-74', tipo='fit', c='mars', nome=r'Mars Reconnaissance|MRO'),
    dict(id='ODY', cmd='-53', tipo='fit', c='mars', nome=r'Odyssey'),
    dict(id='MEX', cmd='-41', tipo='fit', c='mars', nome=r'Mars Express|MEX'),
    dict(id='TGO', cmd='-143', tipo='fit', c='mars', nome=r'Trace Gas|ExoMars|TGO'),
    dict(id='HOPE', cmd='-62', tipo='fit', c='mars', nome=r'Hope|Emirates|EMM|Amal'),
    dict(id='JUNO', cmd='-61', tipo='fit', c='jupiter', nome=r'Juno'),
    dict(id='PSP', cmd='-96', tipo='kep', nome=r'Parker'),
    dict(id='SOLO', cmd='-144', tipo='kep', nome=r'Solar Orbiter|SolO'),
    dict(id='STA', cmd='-234', tipo='kep', nome=r'STEREO'),
    dict(id='JUICE', cmd='-28', tipo='kep', nome=r'JUICE|Jupiter Icy'),
    dict(id='CLIPPER', cmd='-159', tipo='kep', nome=r'Clipper'),
    dict(id='PSYCHE', cmd='-255', tipo='kep', nome=r'Psyche'),
    dict(id='LUCY', cmd='-49', tipo='kep', nome=r'Lucy'),
    dict(id='HERA', cmd='-91', tipo='kep', nome=r'Hera'),
    dict(id='APEX', cmd='-64', tipo='kep', nome=r'OSIRIS|APEX'),
    dict(id='HAY2', cmd='-37', tipo='kep', nome=r'Hayabusa'),
    dict(id='VGR1', cmd='-31', tipo='kep', nome=r'Voyager 1'),
    dict(id='VGR2', cmd='-32', tipo='kep', nome=r'Voyager 2'),
    dict(id='NH', cmd='-98', tipo='kep', nome=r'New Horizons'),
    dict(id='BEPI', cmd='-121', tipo='kep', nome=r'Bepi', cattura='mercury'),   # dopo l'inserimento in orbita i tratti sono attorno a Mercurio
    dict(id='CASSINI', cmd='-82', tipo='kep', nome=r'Cassini', cattura='saturn', storica=True, fine='2017-09-15T10:32'),   # ultimo segnale, dentro l'atmosfera di Saturno
    dict(id='GALILEO', cmd='-77', tipo='kep', nome=r'Galileo', cattura='jupiter', storica=True, fine='2003-09-21T18:57'),  # ingresso nell'atmosfera di Giove
    dict(id='MESSENGER', cmd='-236', tipo='fit', c='mercury', nome=r'MESSENGER', storica=True),
    dict(id='VEX', cmd='-248', tipo='fit', c='venus', nome=r'Venus Express|VEX', storica=True),
    dict(id='ROSETTA', cmd='-226', tipo='kep', nome=r'Rosetta', storica=True, fine='2016-09-30'),
    dict(id='DAWN', cmd='-203', tipo='kep', nome=r'Dawn', storica=True, fine='2018-11-01'),
    dict(id='ULYSSES', cmd='-55', tipo='kep', nome=r'Ulysses', storica=True, fine='2009-07-01'),
    dict(id='PIO10', cmd='-23', tipo='kep', nome=r'Pioneer 10', storica=True, fine='2003-01-24'),
    dict(id='PIO11', cmd='-24', tipo='kep', nome=r'Pioneer 11', storica=True, fine='1995-10-01'),
    dict(id='MARINER2', cmd='-2', tipo='kep', nome=r'Mariner 2', storica=True, fine='1963-01-03'),
    dict(id='PIO6', cmd='-6', tipo='kep', nome=r'Pioneer 6', storica=True, fine='1999-12-30'),
    dict(id='PIO8', cmd='-20', tipo='kep', nome=r'Pioneer 8', storica=True, fine='1996-08-23'),
    dict(id='APOLLO10', cmd='-399101', tipo='kep', nome=r'Apollo 10|Snoopy', storica=True, fine='1969-05-28'),
    dict(id='ICE', cmd='-111', tipo='kep', nome=r'ICE|ISEE-3', storica=True, fine='2014-09-17'),
    dict(id='CLEM', cmd='-40', tipo='kep', nome=r'Clementine', cattura='moon', storica=True, fine='1994-05-03'),
    dict(id='NEAR', cmd='-93', tipo='kep', nome=r'NEAR', storica=True, fine='2001-03-01'),
    dict(id='MPF', cmd='-530', tipo='kep', nome=r'Pathfinder', storica=True, fine='1997-07-04'),
    dict(id='LP', cmd='-25', tipo='kep', nome=r'Lunar Prospector', cattura='moon', storica=True, fine='1999-07-31'),
    dict(id='NOZOMI', cmd='-178', tipo='kep', nome=r'Nozomi', storica=True, fine='2003-12-14'),
    dict(id='DS1', cmd='-30', tipo='kep', nome=r'Deep Space 1', storica=True, fine='2001-12-19'),
    dict(id='STARDUST', cmd='-29', tipo='kep', nome=r'Stardust', storica=True, fine='2011-03-24'),
    dict(id='WMAP', cmd='-165', tipo='L', punto=2, nome=r'WMAP', storica=True, fine='2010-10-01'),
    dict(id='GENESIS', cmd='-47', tipo='L', punto=1, nome=r'Genesis', storica=True, fine='2004-09-08'),
    dict(id='HAYABUSA', cmd='-130', tipo='kep', nome=r'Hayabusa', storica=True, fine='2010-06-13'),
    dict(id='SPIRIT', cmd='-254', tipo='kep', nome=r'Spirit|MER-A', storica=True, fine='2004-01-04'),
    dict(id='OPPORTUNITY', cmd='-253', tipo='kep', nome=r'Opportunity|MER-B', storica=True, fine='2004-01-25'),
    dict(id='SPITZER', cmd='-79', tipo='kep', nome=r'Spitzer', storica=True, fine='2020-01-30'),
    dict(id='EPOXI', cmd='-140', tipo='kep', nome=r'Deep Impact|EPOXI', storica=True, fine='2013-08-09'),
    dict(id='STB', cmd='-235', tipo='kep', nome=r'STEREO-B|BEHIND', storica=True, fine='2018-10-18'),
    dict(id='PHOENIX', cmd='-84', tipo='kep', nome=r'Phoenix', storica=True, fine='2008-05-25'),
    dict(id='OUNA', cmd='-39', tipo='kep', nome=r'Ouna|SELENE|Kaguya', cattura='moon', storica=True, fine='2009-06-29'),
    dict(id='CH1', cmd='-86', tipo='kep', nome=r'Chandrayaan-1', cattura='moon', storica=True, fine='2009-08-29'),
    dict(id='KEPLER', cmd='-227', tipo='kep', nome=r'Kepler', storica=True, fine='2018-11-15'),
    dict(id='HERSCHEL', cmd='-486', tipo='L', punto=2, nome=r'Herschel', storica=True, fine='2013-06-17'),
    dict(id='PLANCK', cmd='-489', tipo='L', punto=2, nome=r'Planck', storica=True, fine='2013-10-23'),
    dict(id='LCROSS', cmd='-18', tipo='kep', nome=r'LCROSS', cattura='moon', storica=True, fine='2009-10-09'),
    dict(id='AKATSUKI', cmd='-5', tipo='kep', nome=r'Planet-C|Akatsuki', cattura='venus', storica=True, fine='2024-05-31'),
    dict(id='GRAILA', cmd='-177', tipo='kep', nome=r'GRAIL-A|Ebb', cattura='moon', storica=True, fine='2012-12-17'),
    dict(id='GRAILB', cmd='-181', tipo='kep', nome=r'GRAIL-B|Flow', cattura='moon', storica=True, fine='2012-12-17'),
    dict(id='MSL', cmd='-76', tipo='kep', nome=r'Mars Science|Curiosity', storica=True, fine='2012-08-06'),
    dict(id='LADEE', cmd='-12', tipo='kep', nome=r'LADEE', cattura='moon', storica=True, fine='2014-04-18'),
    dict(id='MOM', cmd='-3', tipo='kep', nome=r'Mars Orbiter|Mangalyaan|MOM', cattura='mars', storica=True, giri_terra=40, fine='2022-10-02'),   # attorno alla Terra per 25 giorni, prima di partire
    dict(id='MAVEN', cmd='-202', tipo='kep', nome=r'MAVEN', cattura='mars', storica=True, medi=True, fine='2026-03-01'),   # 25 000 giri: niente file del percorso, elementi medi a pezzi
    dict(id='GAIA', cmd='-139479', tipo='L', punto=2, nome=r'Gaia', storica=True, fine='2025-03-27'),
    dict(id='LPF', cmd='-141043', tipo='L', punto=1, nome=r'LISA Pathfinder', storica=True, fine='2017-07-18'),
    dict(id='STARMAN', cmd='-143205', tipo='kep', nome=r'Roadster|Starman', storica=True, fine='2035-01-01'),
    dict(id='INSIGHT', cmd='-189', tipo='kep', nome=r'InSight', storica=True, fine='2018-11-26'),
    dict(id='MARCOA', cmd='-65', tipo='kep', nome=r'MarCO-A', storica=True, fine='2019-01-05'),
    dict(id='TIANWEN1', cmd='-9901491', tipo='kep', nome=r'Tianwen-1', cattura='mars', storica=True, fine='2021-02-11'),
    dict(id='M2020', cmd='-168', tipo='kep', nome=r'Mars2020|Perseverance', storica=True, fine='2021-02-18'),
    dict(id='DART', cmd='-135', tipo='kep', nome=r'DART', storica=True, fine='2022-09-27'),
    dict(id='CAPSTONE', cmd='-1176', tipo='kep', nome=r'CAPSTONE', cattura='moon', storica=True, fine='2026-08-14'),
    dict(id='ARTEMIS1', cmd='-1023', tipo='kep', nome=r'Artemis 1|Orion', cattura='moon', storica=True, fine='2022-12-11'),
    dict(id='ARTEMIS2', cmd='-1024', tipo='kep', c='earth', nome=r'Artemis II\b', storica=True, fine='2026-04-11T00:07'),   # ammaraggio; ritorno libero: la Luna la devia ma non la cattura
    dict(id='CH3', cmd='-158', tipo='kep', nome=r'Chandrayaan-3', cattura='moon', storica=True, fine='2023-08-23'),
    dict(id='SLIM', cmd='-240', tipo='kep', nome=r'SLIM', cattura='moon', storica=True, fine='2024-01-19T15:20'),   # allunaggio
    dict(id='ESCAPADEB', cmd='-9', tipo='kep', nome=r'ESCAPADE-Blue'),
    dict(id='ESCAPADEG', cmd='-10', tipo='kep', nome=r'ESCAPADE-Gold'),
    dict(id='WIND', cmd='-8', tipo='L', punto=1),     # per i punti L il numero Horizons serve alle traiettorie e a non scoprirle due volte
    dict(id='SOHO', cmd='-21', tipo='L', punto=1), dict(id='ACE', cmd='-92', tipo='L', punto=1), dict(id='DSCOVR', cmd='-78', tipo='L', punto=1),
    dict(id='ADITYA', cmd='-156', tipo='L', punto=1), dict(id='JWST', cmd='-170', tipo='L', punto=2), dict(id='EUCLID', cmd='-680', tipo='L', punto=2),
]


# Sonde il cui percorso (data/traiettorie, strumenti/aggiorna_traiettorie.py) non finisce alla cattura: continua attorno al corpo che le tiene fino
# all'ultimo dato della missione. Un modello a elementi non le segue: accensioni e sorvoli delle lune cambiano l'orbita di continuo (Cassini attorno a
# Saturno, Galileo attorno a Giove), il Sole la deforma (Akatsuki, Mangalyaan). Il valore è il raggio (km) entro cui la sonda conta come legata, None =
# la sfera d'influenza. CAPSTONE sta attorno alla Luna su un'orbita quasi rettilinea (NRHO) che arriva a 71 300 km, oltre la sfera d'influenza di
# Laplace: legata lo è lo stesso, l'energia rispetto alla Luna resta negativa per anni. Juno è ancora in volo: il suo percorso arriva fin dove arrivano
# le previsioni di Horizons, e si rifà ogni settimana come quello delle altre missioni in corso.
FINO_ALLA_FINE = {'CAPSTONE': 8.5e4, 'SLIM': None, 'CASSINI': None, 'GALILEO': None, 'AKATSUKI': None, 'MOM': None, 'JUNO': None}


def carica_scoperte(percorso=RADICE / 'data' / 'sonde_scoperte.json'):
    """Sonde trovate da scopri_sonde.py. Una voce rotta o con una sigla già usata si salta: l'elenco fisso non cambia mai."""
    try:
        voci = json.loads(pathlib.Path(percorso).read_text(encoding='utf-8')).get('sonde', [])
    except Exception:
        return []
    usate, cmd_usati, out = {s['id'] for s in SONDE_FISSE}, {s.get('cmd') for s in SONDE_FISSE}, []
    for v in voci:
        try:
            ok = (re.fullmatch(r'[A-Z0-9]{2,12}', v['id']) and re.fullmatch(r'-\d+', v['cmd']) and v['tipo'] in ('L', 'fit', 'kep')
                  and (v['tipo'] != 'L' or v.get('punto') in (1, 2)) and (v['tipo'] != 'fit' or v.get('c') in POLO)
                  and v.get('c', 'sun') in GM and len(v.get('info', [])) == 4)
        except Exception:
            ok = False
        if ok and v['id'] not in usate and v['cmd'] not in cmd_usati:
            re.compile(v['nome'])
            usate.add(v['id'])
            cmd_usati.add(v['cmd'])
            out.append(dict(v, scoperta=True))
    return out


SONDE = SONDE_FISSE + carica_scoperte()

GIORNI_ORBITER, GIORNI_CROCIERA = 90, 180     # quanto in avanti si guarda
CAMPIONI_MAX = 4000                           # campioni per richiesta
TOLL_FIT = 0.05                               # scarto ammesso per un orbiter, in frazioni del semiasse maggiore
SCARTO_MAX = 0.2                              # oltre questo scarto il risultato si butta e restano i dati di prima
TOLL_SOLE, TOLL_PIANETA = 2e-4, 0.02          # scarto ammesso per un tratto kepleriano, in frazioni della distanza
TRATTI_MAX = 60                               # per ciascuna fase (attorno al Sole, attorno al pianeta)
TRATTI_RISERVA = 12                           # attorno al pianeta, se c'è il percorso vero (FINO_ALLA_FINE): valgono solo finché la pagina non l'ha caricato
GIORNI_DIETRO = 10                            # orbiter: gli elementi a pezzi cominciano prima di oggi, perché data/storici/sonde.json si allunga una volta alla settimana
CAMPIONI_OGGI = 12000                         # orbiter, elementi a pezzi: campioni al massimo
GIORNI_MEDI_MAX = 120                         # elementi medi a pezzi (medi_a_pezzi): durata massima di un pezzo...
CAMPIONI_MEDI, CAMPIONI_GIRO = 12, 5          # ...campioni che gli servono almeno, e campioni a ogni giro
RIGHE_MEDI = 20000                            # righe per richiesta


# ---------------------------------------------------------------- Horizons

class FineEffemeridi(Exception):
    """Horizons non ha effemeridi oltre (o prima di) un certo istante."""
    def __init__(self, jd, dopo):
        super().__init__(('dopo' if dopo else 'prima di') + ' JD %.4f' % jd)
        self.jd, self.dopo = jd, dopo


MESI = {m: i + 1 for i, m in enumerate('JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split())}


def jd_di(anno, mese, giorno, ore=0.0):
    a = (14 - mese) // 12
    y, m = anno + 4800 - a, mese + 12 * a - 3
    return giorno + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045 - 0.5 + ore / 24


def fine_missione(sonda):
    """Istante (JD TDB) in cui finisce la missione di una sonda che ha il campo «fine»: l'ora UTC, se c'è («2017-09-15T10:32»), o la fine di quel giorno."""
    giorno, _, ora = sonda['fine'].partition('T')
    a, m, g = (int(x) for x in giorno.split('-'))
    if not ora:
        return jd_di(a, m, g) + 1.0
    return jd_di(a, m, g, int(ora[:2]) + int(ora[3:]) / 60) + 69 / 86400     # TDB − UTC è 69 secondi dal 2017, 64 nel 2003: qui si ragiona a minuti


def data_di(jd):
    """JD -> (anno, mese, giorno, ore, minuti), arrotondato al minuto."""
    z = int(math.floor(jd + 0.5 + 0.5 / 1440))
    f = jd + 0.5 + 0.5 / 1440 - z
    a = z + 32044
    b = (4 * a + 3) // 146097
    c = a - 146097 * b // 4
    d = (4 * c + 3) // 1461
    e = c - 1461 * d // 4
    m = (5 * e + 2) // 153
    minuti = int(f * 1440)
    return 100 * b + d - 4800 + m // 10, m + 3 - 12 * (m // 10), e - (153 * m + 2) // 5 + 1, minuti // 60, minuti % 60


def testo_data(jd):
    return '%04d-%02d-%02d %02d:%02d' % data_di(jd)


def leggi_risposta(testo):
    """Estrae nome del bersaglio e righe (jd, x, y, z, vx, vy, vz) da una risposta di Horizons in formato CSV."""
    if '$$SOE' not in testo:
        m = re.search(r'No ephemeris for target .*? (after|prior to) A\.D\. (\d{4})-([A-Za-z]{3})-(\d{2}) (\d{2}):(\d{2}):(\d{2})', testo)
        if m:
            jd = jd_di(int(m.group(2)), MESI[m.group(3).upper()], int(m.group(4)), int(m.group(5)) + int(m.group(6)) / 60 + int(m.group(7)) / 3600)
            raise FineEffemeridi(jd, m.group(1) == 'after')
        riga = next((r.strip() for r in testo.splitlines() if r.strip() and not r.startswith(('API', '*'))), '')
        raise RuntimeError('risposta senza tabella: ' + riga[:160])
    m = re.search(r'Target body name:\s*(.*?)\s*(\{|$)', testo, re.M)
    nome = m.group(1).strip() if m else ''
    righe = []
    for r in testo.split('$$SOE', 1)[1].split('$$EOE', 1)[0].splitlines():
        p = [x.strip() for x in r.split(',')]
        if len(p) < 8:
            continue
        try:
            righe.append((float(p[0]),) + tuple(float(x) for x in p[2:8]))
        except ValueError:
            continue
    if not righe:
        raise RuntimeError('tabella vuota')
    return nome, righe


def interroga(cmd, centro, jd_inizio, jd_fine, passo_min):
    """Vettori di stato della sonda rispetto al centro di un corpo: km e km/s, assi ICRF, tempi TDB."""
    par = {'format': 'text', 'COMMAND': "'%s'" % cmd, 'OBJ_DATA': 'NO', 'MAKE_EPHEM': 'YES', 'EPHEM_TYPE': 'VECTORS',
           'CENTER': "'%s'" % CENTRO[centro], 'REF_PLANE': 'FRAME', 'REF_SYSTEM': 'ICRF', 'OUT_UNITS': 'KM-S',
           'VEC_TABLE': '2', 'VEC_CORR': 'NONE', 'VEC_LABELS': 'NO', 'CSV_FORMAT': 'YES',
           'START_TIME': "'%s'" % testo_data(jd_inizio), 'STOP_TIME': "'%s'" % testo_data(jd_fine), 'STEP_SIZE': "'%d m'" % passo_min}
    url = API + '?' + urllib.parse.urlencode(par, quote_via=urllib.parse.quote)
    ultimo = None
    for n in range(3):
        try:
            rich = urllib.request.Request(url, headers={'User-Agent': AGENTE})
            with urllib.request.urlopen(rich, timeout=120) as r:
                testo = r.read().decode('utf-8', 'replace')
            time.sleep(0.5)                    # Horizons chiede di non sovrapporre le richieste
            return leggi_risposta(testo)
        except (FineEffemeridi, RuntimeError):
            raise
        except Exception as e:
            ultimo = e
            time.sleep(4 * (n + 1))
    raise RuntimeError('Horizons non raggiungibile: %s' % ultimo)


# Difetti dei dati di SLIM (-240), missione finita: Horizons non li correggerà. Tempi TDB, 69 secondi avanti rispetto a UTC.
# 1. Dalle 23:50 UTC del 25 dicembre 2023 alle 00:00 del 9 gennaio 2024 (lo segnalano le note di Horizons) la sonda risulta a 780 000 km dalla Terra,
#    mentre era già in orbita attorno alla Luna. Il file della JAXA dà la posizione rispetto alla Terra e Horizons la legge come se fosse rispetto alla
#    Luna: tolto lo stato della Luna rispetto alla Terra resta l'orbita vera, la stessa di mezz'ora prima (semiasse maggiore 4 042 km contro 4 044,
#    eccentricità 0,402, stesso piano entro un decimo di grado). Sono previsioni della JAXA del 26 dicembre: il 9 gennaio, con i dati nuovi, la sonda è
#    18 minuti più avanti lungo la stessa orbita (1 790 km).
# 2. In sei finestre di pochi minuti posizione e velocità non sono un moto possibile (fino a 915 000 km dalla Luna il 13 gennaio): dopo, la sonda è di
#    nuovo sull'orbita di prima. Righe da saltare.
LUNA_DI_TROPPO = {'-240': (jd_di(2023, 12, 25, 23 + 51.15 / 60), jd_di(2024, 1, 9, 1.15 / 60))}
RIGHE_SBAGLIATE = {'-240': [(jd_di(*giorno, da), jd_di(*giorno, a)) for giorno, da, a in (
    ((2023, 12, 25), 1 + 13.5 / 60, 1 + 24.5 / 60), ((2023, 12, 26), 15 + 48.5 / 60, 15 + 57.5 / 60), ((2023, 12, 28), 3 + 54.5 / 60, 4 + 4.5 / 60),
    ((2023, 12, 28), 10 + 56.5 / 60, 11 + 4.5 / 60), ((2024, 1, 13), 15 + 53.5 / 60, 16 + 4.5 / 60), ((2024, 1, 16), 18 + 56.5 / 60, 19 + 5.5 / 60))]}


def correggi_righe(cmd, righe, luna):
    """Corregge le righe di Horizons che hanno i difetti noti qui sopra, qualunque sia il centro; le altre restano come sono. luna(righe) dà lo stato della
    Luna rispetto alla Terra, (jd, x, y, z, vx, vy, vz), agli istanti delle righe che le si passano."""
    righe = [r for r in righe if not any(a <= r[0] <= b for a, b in RIGHE_SBAGLIATE.get(cmd, ()))]
    a, b = LUNA_DI_TROPPO.get(cmd, (0, 0))
    dentro = [k for k, r in enumerate(righe) if a <= r[0] <= b]
    if not dentro:
        return righe
    p, u = dentro[0], dentro[-1] + 1
    toglie = {round(m[0] * 1440): m for m in luna(righe[p:u])}
    if any(round(r[0] * 1440) not in toglie for r in righe[p:u]):
        raise RuntimeError('la Luna non è data agli stessi istanti della sonda')
    return righe[:p] + [(r[0],) + tuple(x - y for x, y in zip(r[1:], toglie[round(r[0] * 1440)][1:])) for r in righe[p:u]] + righe[u:]


def campioni(sonda, centro, t0, fine, passo_min):
    """Come interroga, ma si ferma dove finiscono le effemeridi e controlla che il bersaglio sia quello atteso."""
    try:
        nome, righe = interroga(sonda['cmd'], centro, t0, fine, passo_min)
    except FineEffemeridi as e:
        if not e.dopo or e.jd - t0 < 2:
            raise RuntimeError('effemeridi non disponibili per questo periodo (%s)' % e)
        fine = e.jd - 10 / 1440
        nome, righe = interroga(sonda['cmd'], centro, t0, fine, passo_min)
    if not re.search(sonda['nome'], nome, re.I):
        raise RuntimeError('Horizons ha restituito «%s», non la sonda attesa' % nome)
    return correggi_righe(sonda['cmd'], righe, lambda dentro: interroga('301', 'earth', dentro[0][0], max(dentro[-1][0], dentro[0][0] + passo_min / 1440), passo_min)[1])


# ---------------------------------------------------------------- meccanica orbitale (stesse formule della pagina)

def base_corpo(corpo):
    """Terna equatoriale del corpo in componenti ICRF: Z sul polo, X sul nodo con l'equatore celeste. Per la Terra la terna ICRF stessa."""
    if corpo == 'earth':
        return (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)
    ra, de = POLO[corpo][0] * D2R, POLO[corpo][1] * D2R
    Z = (math.cos(de) * math.cos(ra), math.cos(de) * math.sin(ra), math.sin(de))
    l = math.hypot(Z[0], Z[1])
    X = (-Z[1] / l, Z[0] / l, 0.0)
    Y = (Z[1] * X[2] - Z[2] * X[1], Z[2] * X[0] - Z[0] * X[2], Z[0] * X[1] - Z[1] * X[0])
    return X, Y, Z


def in_base(B, v):
    return tuple(B[k][0] * v[0] + B[k][1] * v[1] + B[k][2] * v[2] for k in range(3))


def da_base(B, v):
    return tuple(B[0][j] * v[0] + B[1][j] * v[1] + B[2][j] * v[2] for j in range(3))


def kepler_e(M, e):
    M = M % TAU
    E = M if e < 0.8 else math.pi
    for _ in range(60):
        d = (E - e * math.sin(E) - M) / (1 - e * math.cos(E))
        E -= d
        if abs(d) < 1e-13:
            break
    return E


def kepler_h(M, e):
    H = math.asinh(M / e)
    for _ in range(80):
        d = (e * math.sinh(H) - H - M) / (e * math.cosh(H) - 1)
        H -= d
        if abs(d) < 1e-13:
            break
    return H


def perifocale(q, e, M):
    if e < 1:
        a, E = q / (1 - e), kepler_e(M, e)
        return a * (math.cos(E) - e), a * math.sqrt(1 - e * e) * math.sin(E)
    a, H = q / (e - 1), kepler_h(M, e)
    return a * (e - math.cosh(H)), a * math.sqrt(e * e - 1) * math.sinh(H)


def ruota(x, y, i, O, w):
    cO, sO, cw, sw, ci, si = math.cos(O), math.sin(O), math.cos(w), math.sin(w), math.cos(i), math.sin(i)
    return (x * (cO * cw - sO * sw * ci) - y * (cO * sw + sO * cw * ci),
            x * (sO * cw + cO * sw * ci) + y * (-sO * sw + cO * cw * ci),
            x * sw * si + y * cw * si)


def elementi(r, v, mu):
    """Elementi classici da posizione e velocità; angoli in radianti. Per l'iperbole a è negativo."""
    rm, vm = math.sqrt(sum(x * x for x in r)), math.sqrt(sum(x * x for x in v))
    rv = r[0] * v[0] + r[1] * v[1] + r[2] * v[2]
    h = (r[1] * v[2] - r[2] * v[1], r[2] * v[0] - r[0] * v[2], r[0] * v[1] - r[1] * v[0])
    hm = math.sqrt(sum(x * x for x in h))
    nx, ny = -h[1], h[0]
    nm = math.hypot(nx, ny)
    c1 = vm * vm - mu / rm
    ev = tuple((c1 * r[k] - rv * v[k]) / mu for k in range(3))
    e = math.sqrt(sum(x * x for x in ev))
    a = -mu / (2 * (vm * vm / 2 - mu / rm))
    ac = lambda x: math.acos(max(-1.0, min(1.0, x)))
    i = ac(h[2] / hm)
    O = ac(nx / nm) if nm > 1e-12 * hm else 0.0
    if ny < 0:
        O = TAU - O
    w = ac((nx * ev[0] + ny * ev[1]) / (nm * e)) if nm > 1e-12 * hm and e > 1e-12 else 0.0
    if ev[2] < 0:
        w = TAU - w
    nu = ac((ev[0] * r[0] + ev[1] * r[1] + ev[2] * r[2]) / (e * rm)) if e > 1e-12 else 0.0
    if rv < 0:
        nu = TAU - nu
    if e < 1:
        E = 2 * math.atan2(math.sqrt(1 - e) * math.sin(nu / 2), math.sqrt(1 + e) * math.cos(nu / 2))
        M = E - e * math.sin(E)
    else:
        H = 2 * math.atanh(max(-0.999999999999, min(0.999999999999, math.sqrt((e - 1) / (e + 1)) * math.tan(nu / 2))))
        M = e * math.sinh(H) - H
    return dict(a=a, e=e, i=i, O=O, w=w, nu=nu, M=M, rm=rm)


def energia(riga, mu):
    """Energia per unità di massa rispetto al corpo (km²/s²) dalla riga (jd, x, y, z, vx, vy, vz)."""
    return sum(x * x for x in riga[4:7]) / 2 - mu / math.sqrt(sum(x * x for x in riga[1:4]))


def avvolgi(x):
    """Riporta un angolo in radianti fra -pi e pi."""
    return (x + math.pi) % TAU - math.pi


def posizione_fit(p, jt):
    """Posizione ICRF rispetto al corpo, come la calcola la pagina per il tipo "fit"."""
    tau = jt - p['t0']
    Om, w = (p['om'][0] + p['om'][1] * tau) * D2R, (p['w'][0] + p['w'][1] * tau) * D2R
    u = (p['u'][0] + p['u'][1] * tau + p['u'][2] * tau * tau) * D2R
    x, y = perifocale(p['a'] * (1 - p['e']), p['e'], u - w)
    return da_base(base_corpo(p['c']), ruota(x, y, p['i'] * D2R, Om, w))


def posizione_kep(tratto, jt):
    """Posizione ICRF rispetto al corpo del tratto, come la calcola la pagina per il tipo "kep"."""
    k = tratto['k']
    a = abs(k[0] / (1 - k[1]))
    n = math.sqrt(GM[tratto['c']] / (a * a * a))
    x, y = perifocale(k[0], k[1], n * (jt - k[5]) * 86400)
    return ruota(x, y, k[2] * D2R, k[3] * D2R, k[4] * D2R)


def tratto_per(seg, jt):
    s = seg[0]
    for g in seg:
        if g['frm'] <= jt:
            s = g
        else:
            break
    return s


def cifre(x, n=9):
    return float('%.*g' % (n, x))


# ---------------------------------------------------------------- minimi quadrati (polinomi di grado 1 o 2)

def polinomio(t, y, grado):
    n = grado + 1
    A = [[sum(ti ** (r + c) for ti in t) for c in range(n)] for r in range(n)]
    b = [sum(yi * ti ** r for ti, yi in zip(t, y)) for r in range(n)]
    for i in range(n):                                   # eliminazione di Gauss con scambio di righe
        p = max(range(i, n), key=lambda r: abs(A[r][i]))
        A[i], A[p], b[i], b[p] = A[p], A[i], b[p], b[i]
        for r in range(i + 1, n):
            f = A[r][i] / A[i][i]
            for c in range(i, n):
                A[r][c] -= f * A[i][c]
            b[r] -= f * b[i]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (b[i] - sum(A[i][c] * x[c] for c in range(i + 1, n))) / A[i][i]
    return x


# ---------------------------------------------------------------- orbiter: tipo "fit"

def adatta(corpo, righe, t0):
    """Elementi medi con derive, da campioni (jd, r, v) ICRF rispetto al corpo. Restituisce (voce, scarto massimo / a)."""
    mu, B = GM[corpo], base_corpo(corpo)
    el = [elementi(in_base(B, r[1:4]), in_base(B, r[4:7]), mu) for r in righe]
    if any(not (0 <= x['e'] < 1) for x in el):
        raise RuntimeError('orbita aperta rispetto a ' + corpo)
    t = [r[0] - t0 for r in righe]
    N = len(el)
    a, e, i = sum(x['a'] for x in el) / N, sum(x['e'] for x in el) / N, sum(x['i'] for x in el) / N
    n0 = math.sqrt(mu / a ** 3) * 86400                  # rad al giorno
    Om, u = [el[0]['O']], [el[0]['w'] + el[0]['M']]
    for k in range(1, N):
        Om.append(Om[-1] + avvolgi(el[k]['O'] - Om[-1]))
        previsto = u[-1] + n0 * (t[k] - t[k - 1])       # l'argomento di latitudine medio avanza quasi a velocità costante
        u.append(previsto + avvolgi(el[k]['w'] + el[k]['M'] - previsto))
    # Eccentricità e pericentro: su orbite quasi circolari i valori istantanei oscillano molto lungo ogni giro,
    # quindi si media il vettore eccentricità (e·cos ω, e·sin ω) su circa tre giri prima di ricavarli.
    passo = (t[-1] - t[0]) / (N - 1)
    meta = max(6, int(math.ceil(1.5 * (TAU / n0) / passo)))
    sx, sy = [0.0], [0.0]
    for x in el:
        sx.append(sx[-1] + x['e'] * math.cos(x['w']))
        sy.append(sy[-1] + x['e'] * math.sin(x['w']))
    tw, w, es = [], [], []
    for k in range(N):
        m = min(meta, k, N - 1 - k)
        if m < meta // 2 and N > 4 * meta:
            continue                                     # ai bordi la media copre troppo poco
        mx, my = (sx[k + m + 1] - sx[k - m]) / (2 * m + 1), (sy[k + m + 1] - sy[k - m]) / (2 * m + 1)
        ang = math.atan2(my, mx)
        tw.append(t[k]); es.append(math.hypot(mx, my)); w.append(ang if not w else w[-1] + avvolgi(ang - w[-1]))
    e = sum(es) / len(es)
    cO, cw, cu = polinomio(t, Om, 1), polinomio(tw, w, 1), polinomio(t, u, 2)
    giri = math.floor(cu[0] / TAU)
    voce = dict(c=corpo, type='fit', t0=t0, until=righe[-1][0], a=cifre(a), e=cifre(e), i=cifre(i * R2D),
                om=[cifre((cO[0] % TAU) * R2D), cifre(cO[1] * R2D)], w=[cifre(cw[0] * R2D), cifre(cw[1] * R2D)],
                u=[cifre((cu[0] - giri * TAU) * R2D), cifre(cu[1] * R2D), cifre(cu[2] * R2D)])
    peggio = 0.0
    for r in righe:
        p = posizione_fit(voce, r[0])
        peggio = max(peggio, math.dist(p, r[1:4]) / a)
    return voce, peggio


def pezzi_di_oggi(sonda, corpo, t0, periodo_min, fino=None):
    """Elementi medi a pezzi per i giorni attorno a oggi, come quelli di data/storici/sonde.json (li calcola aggiorna_orbiter.py, che vuole numpy).
    Un modello solo non segue le orbite che cambiano di continuo: il 24 dicembre 2026 ARTEMIS P2, che la Terra tira a ogni giro, stava a 1 900 km dal
    posto vero e il modello non si aggiornava più."""
    import aggiorna_orbiter
    aggiorna_orbiter.carica_librerie()
    fino = fino or t0 + GIORNI_ORBITER
    passo = max(math.ceil((fino - t0 + GIORNI_DIETRO) * 1440 / CAMPIONI_OGGI), min(60, int(periodo_min / 80)))
    medi = aggiorna_orbiter.di_oggi(corpo, campioni(sonda, corpo, t0 - GIORNI_DIETRO, fino, passo))
    aggiorna_orbiter.controlla(sonda['id'], medi)
    return medi


def con_pezzi(voce, nota, sonda, corpo, t0, periodo_min, fino=None):
    """(voce, nota) con gli elementi a pezzi, se si riescono a fare. Dei tratti kepleriani attorno allo stesso corpo ne basta allora uno."""
    try:
        m = pezzi_di_oggi(sonda, corpo, t0, periodo_min, fino)
    except Exception as e:
        return voce, nota + '; elementi a pezzi non rifatti (%s: %s)' % (type(e).__name__, e)
    voce = dict(voce, medi=m)
    if 'seg' in voce:
        voce.update(until=m['a'], seg=[g for k, g in enumerate(voce['seg']) if g['c'] != corpo or not k or voce['seg'][k - 1]['c'] != corpo])
    return voce, nota + '; elementi a pezzi (%d) per %.0f giorni, scarto mediano %d km, 99%% sotto %d km' % (len(m['pezzi']), m['a'] - m['da'], *m['scarto_km'])


def periodo_ora(riga, corpo):
    """Periodo osculante in minuti dallo stato a un istante."""
    a = elementi(riga[1:4], riga[4:7], GM[corpo])['a']
    if not a > 0:
        raise RuntimeError('orbita aperta rispetto a ' + corpo)
    return TAU * math.sqrt(a ** 3 / GM[corpo]) / 60


def orbiter(sonda, t0):
    corpo = sonda['c']
    periodo_min = periodo_ora(campioni(sonda, corpo, t0, t0 + 1 / 24, 30)[0], corpo)
    passo = int(max(5, min(360, periodo_min / 40), math.ceil(GIORNI_ORBITER * 1440 / CAMPIONI_MAX)))
    righe = campioni(sonda, corpo, t0, t0 + GIORNI_ORBITER, passo)
    durata = righe[-1][0] - t0
    # Scarto di fondo: quello che resta su pochi giri, dovuto alle oscillazioni che il modello non descrive.
    breve = min(durata, max(3.0, 3 * periodo_min / 1440))
    _, fondo = adatta(corpo, [r for r in righe if r[0] - t0 <= breve + 1e-9], t0)
    soglia = max(TOLL_FIT, 2 * fondo)
    while True:                                          # se l'orbita cambia troppo, si accorcia la finestra finché il modello la segue
        finestra = [r for r in righe if r[0] - t0 <= durata + 1e-9]
        voce, scarto = adatta(corpo, finestra, t0)
        if scarto <= soglia or durata <= 5:
            break
        durata = max(5.0, durata / 2)
    voce, nota = dict(id=sonda['id'], **voce), 'finestra %.0f giorni, scarto massimo %.1f%% del semiasse' % (durata, 100 * scarto)
    if sonda['id'] not in FINO_ALLA_FINE:                # chi è lì ha il percorso vero (Juno)
        voce, nota = con_pezzi(voce, nota, sonda, corpo, t0, periodo_min)
    if scarto > SCARTO_MAX and 'medi' not in voce:
        raise RuntimeError('il modello non segue le effemeridi (scarto %.0f%% del semiasse)' % (100 * scarto) + nota[nota.find(';'):])
    return voce, nota


# ---------------------------------------------------------------- crociera: tipo "kep"

def kepleriani(riga, corpo):
    """[q, e, i, Ω, ω (gradi, assi ICRF), Tp (JD TDB)] dallo stato a un istante."""
    mu = GM[corpo]
    x = elementi(riga[1:4], riga[4:7], mu)
    n = math.sqrt(mu / abs(x['a']) ** 3) * 86400         # rad al giorno
    M = avvolgi(x['M']) if x['e'] < 1 else x['M']
    return [cifre(x['a'] * (1 - x['e'])), cifre(x['e']), cifre(x['i'] * R2D), cifre(x['O'] * R2D), cifre(x['w'] * R2D), cifre(riga[0] - M / n, 12)]


def spezza(righe, corpo, toll, minimo_km):
    """Divide i campioni in tratti kepleriani: ogni tratto usa gli elementi osculanti al suo istante centrale."""
    tratti, s, N = [], 0, len(righe)
    while s < N - 1:
        e = N - 1
        while True:
            k = kepleriani(righe[(s + e) // 2], corpo)
            tr = dict(frm=righe[s][0], c=corpo, k=k)
            ok = all(math.dist(posizione_kep(tr, r[0]), r[1:4]) <= max(minimo_km, toll * math.sqrt(sum(x * x for x in r[1:4]))) for r in righe[s:e + 1])
            if ok or e <= s + 1:
                break
            e = s + max(1, (e - s) // 2)
        tratti.append(tr)
        s = e
    return tratti


def spezza_entro(righe, corpo, toll, minimo_km, massimo=TRATTI_MAX):
    for _ in range(4):                                   # troppi tratti: si allarga la tolleranza
        tratti = spezza(righe, corpo, toll, minimo_km)
        if len(tratti) <= massimo:
            return tratti
        toll, minimo_km = toll * 3, minimo_km * 3
    # ancora troppi (orbita che cambia di continuo): tratti di uguale durata, ciascuno con gli elementi del suo istante centrale
    N = len(righe)
    lungo = -(-(N - 1) // massimo)
    return [dict(frm=righe[s][0], c=corpo, k=kepleriani(righe[min(N - 1, s + lungo // 2)], corpo)) for s in range(0, N - 1, lungo)]


def medi_a_pezzi(corpo, righe):
    """Elementi medi come quelli del tipo "fit", a pezzi, per un orbiter seguito per anni: le accensioni cambiano l'orbita e un pezzo solo non basta.
    Ogni pezzo è lungo quanto il modello segue le effemeridi entro TOLL_FIT (al più GIORNI_MEDI_MAX). Restituisce i pezzi, ciascuno come lista
    [inizio, a, e, i, Ω, Ω', ω, ω', u, u', u"/2] (km, gradi, giorni, equatore del corpo)."""
    tempi, pezzi, k, giorni = [r[0] for r in righe], [], 0, 30.0

    def prova(g):
        fine = max(bisect.bisect_right(tempi, tempi[k] + g), k + CAMPIONI_MEDI)
        try:
            return (fine,) + adatta(corpo, righe[k:fine], tempi[k])
        except RuntimeError:                             # durante una serie di accensioni l'orbita può aprirsi: il pezzo si accorcia
            return fine, None, 9.0

    while k < len(righe) - CAMPIONI_MEDI:
        fine, voce, scarto = prova(giorni)
        while scarto <= TOLL_FIT and giorni < GIORNI_MEDI_MAX and fine < len(righe):
            lungo = prova(1.5 * giorni)
            if lungo[2] > TOLL_FIT:
                break
            giorni, (fine, voce, scarto) = 1.5 * giorni, lungo
        while scarto > TOLL_FIT and fine > k + CAMPIONI_MEDI:
            giorni /= 1.5
            fine, voce, scarto = prova(giorni)
        if voce is None:
            raise RuntimeError('orbita aperta rispetto a %s il JD %.1f' % (corpo, tempi[k]))
        pezzi.append([round(voce['t0'], 5), round(voce['a'], 2), round(voce['e'], 6), round(voce['i'], 4), round(voce['om'][0], 4), round(voce['om'][1], 6),
                      round(voce['w'][0], 4), round(voce['w'][1], 6), round(voce['u'][0], 4), round(voce['u'][1], 6), round(voce['u'][2], 8)])
        k, giorni = min(fine, len(righe)) - 1, max(giorni, 1.0)
    return pezzi


def posizione_medi(medi, jt):
    """Posizione ICRF rispetto al corpo dagli elementi medi a pezzi, come la calcola la pagina: vale l'ultimo pezzo cominciato (prima di tutti, il primo)."""
    p = next((p for p in reversed(medi['pezzi']) if p[0] <= jt), medi['pezzi'][0])
    return posizione_fit(dict(c=medi['c'], t0=p[0], a=p[1], e=p[2], i=p[3], om=p[4:6], w=p[6:8], u=p[8:11]), jt)


def primo_istante(sonda):
    """Primo istante (JD TDB) che Horizons conosce per una sonda, dal messaggio «No ephemeris ... prior to»."""
    try:
        interroga(sonda['cmd'], 'sun', jd_di(1900, 1, 1), jd_di(1900, 1, 2), 1440)
    except FineEffemeridi as e:
        if not e.dopo:
            return math.ceil(e.jd * 1440) / 1440 + 1 / 1440
    raise RuntimeError('copertura inattesa')


def passo_per(da, a, minimo):
    """Passo in minuti per campionare un periodo: il minimo dato, o quello che sta in CAMPIONI_MAX righe."""
    return int(max(minimo, math.ceil((a - da) * 1440 / CAMPIONI_MAX)))


def quando_legata(sonda, corpo, da, a):
    """(campioni da quando la sonda resta legata al corpo, ultimo istante in cui non lo è ancora): energia negativa entro la sfera d'influenza, o entro il
    raggio di FINO_ALLA_FINE. Nessun campione se non succede; None come istante se è già legata al primo."""
    mu, raggio, libero, passo = GM[corpo], FINO_ALLA_FINE.get(sonda['id']) or SFERA[corpo], None, passo_per(da, a, 30)
    fine = a
    while True:
        righe = campioni(sonda, corpo, da, a, passo)
        k = len(righe)
        while k and math.dist(righe[k - 1][1:4], (0, 0, 0)) < raggio and energia(righe[k - 1], mu) < 0:
            k -= 1
        if 0 < k < len(righe):
            libero = righe[k - 1][0]
        if passo <= 30 or not 0 < k < len(righe):
            break
        da, a, passo = libero, min(fine, righe[k][0] + 0.1), 30          # missioni lunghe: il passo era di ore, l'istante si cerca di nuovo più fitto
    righe = righe[k:]
    if righe and righe[-1][0] < fine - 1:
        righe = campioni(sonda, corpo, righe[0][0], fine, passo_per(righe[0][0], fine, 30))
    return righe, libero


def crociera(sonda, t0, fine=None):
    """Tratti kepleriani da t0 a fine (senza, GIORNI_CROCIERA): attorno al Sole (o alla Terra, per chi va alla Luna o le gira attorno prima di partire) e,
    dopo la cattura, attorno al corpo che tiene la sonda."""
    fine = fine or t0 + GIORNI_CROCIERA
    if sonda.get('c') == 'earth':                        # orbita terrestre alta senza TLE pubblici (per esempio TESS): tratti attorno alla Terra
        righe = campioni(sonda, 'earth', t0, fine, 120)
        tratti = spezza_entro(righe, 'earth', TOLL_PIANETA, 50.0)
        tratti[0]['frm'] = 0
        voce, nota = dict(id=sonda['id'], type='kep', until=righe[-1][0], seg=tratti), '%d tratti attorno alla Terra fino al JD %.1f' % (len(tratti), righe[-1][0])
        return con_pezzi(voce, nota, sonda, 'earth', t0, periodo_ora(righe[0], 'earth'), righe[-1][0])
    pianeta = sonda.get('cattura')
    massimo = TRATTI_RISERVA if sonda['id'] in FINO_ALLA_FINE else TRATTI_MAX
    righe = campioni(sonda, 'sun', t0, fine, passo_per(t0, fine, 360))
    fine = righe[-1][0]
    vicino, libero = quando_legata(sonda, pianeta, t0, fine) if pianeta else ([], None)
    arrivo = vicino[0][0] if len(vicino) >= 2 else fine
    tratti, nota, extra, via = [], '', {}, t0
    if pianeta == 'moon' or sonda.get('giri_terra'):     # attorno alla Terra: chi va alla Luna fino all'arrivo, Mangalyaan finché le resta legata
        a = arrivo if pianeta == 'moon' else t0 + sonda['giri_terra']
        terra = campioni(sonda, 'earth', t0, a, passo_per(t0, a, 30))
        if pianeta != 'moon':
            terra = terra[:2 + max(k for k, r in enumerate(terra) if energia(r, GM['earth']) < 0)]
        tratti, via = spezza_entro(terra, 'earth', TOLL_PIANETA, 50.0, massimo), arrivo if pianeta == 'moon' else terra[-1][0]
    prima = [r for r in righe if via <= r[0] < arrivo or (r[0] == arrivo == fine)]
    if len(prima) >= 2:
        tratti += spezza_entro(prima, 'sun', TOLL_SOLE, 2000.0)
    if len(vicino) >= 2:
        attorno = spezza_entro(vicino, pianeta, TOLL_PIANETA, 50.0, massimo)
        if libero is not None:                           # fino all'istante preciso della cattura vale il percorso di data/traiettorie: poi, subito, il pianeta
            attorno[0]['frm'] = libero
        if sonda.get('medi'):
            mu = GM[pianeta]
            a = sorted(elementi(r[1:4], r[4:7], mu)['a'] for r in vicino)[len(vicino) // 2]
            h = int(TAU * math.sqrt(a ** 3 / mu) / 60 / CAMPIONI_GIRO)
            fitti = []
            while not fitti or fitti[-1][0] < fine - 2 * h / 1440:
                inizio = fitti[-1][0] if fitti else vicino[0][0]
                fitti += campioni(sonda, pianeta, inizio, min(fine, inizio + RIGHE_MEDI * h / 1440), h)[1 if fitti else 0:]
            medi = dict(c=pianeta, pezzi=medi_a_pezzi(pianeta, fitti))
            scarti = sorted(math.dist(posizione_medi(medi, r[0]), r[1:4]) for r in fitti)
            # metà degli istanti e 99 su 100, come li scrive la pagina; il secondo arrotondato in su alla decina, perché fra un campione e l'altro è un po' più grande
            medi['scarto_km'] = [round(scarti[len(scarti) // 2]), 10 * math.ceil(scarti[int(0.99 * len(scarti))] / 10)]
            attorno = attorno[:1]                        # basta un tratto: serve solo a chi non legge gli elementi medi
            extra = dict(medi=medi)
            nota = ', %d pezzi di elementi medi, scarto mediano %d km, 99%% sotto %d km, massimo %.0f km' % ((len(medi['pezzi']),) + tuple(medi['scarto_km']) + (scarti[-1],))
        tratti += attorno
        fine = fitti[-1][0] if extra else vicino[-1][0]
        nota = ', in orbita attorno a %s dal JD %.2f' % (pianeta, arrivo) + nota
    tratti[0]['frm'] = 0
    voce = dict(id=sonda['id'], type='kep', until=fine, seg=tratti, **extra)
    nota = '%d tratt%s fino al JD %.1f%s' % (len(tratti), 'o' if len(tratti) == 1 else 'i', fine, nota)
    if len(vicino) >= 2 and vicino[0][0] < t0 + 1 and not extra and sonda['id'] not in FINO_ALLA_FINE:    # è già lì (BepiColombo): come gli orbiter
        voce, nota = con_pezzi(voce, nota, sonda, pianeta, t0, periodo_ora(vicino[0], pianeta), fine)
    return voce, nota


# ---------------------------------------------------------------- programma

def con_scheda(voce, s):
    """Le sonde scoperte in automatico portano con sé la scheda (la pagina non ne ha una scritta a mano), il numero NORAD, il sito del lancio e il modello 3D, se c'è."""
    if s.get('scoperta'):
        voce = dict(voce, info=s['info'], info_en=s.get('info_en'))
        if s.get('norad'):   # la pagina non la mostra una seconda volta fra i satelliti del catalogo storico
            voce['norad'] = s['norad']
        if s.get('sito'):
            voce['site'] = s['sito']
        if s.get('modello'):
            voce['model'] = s['modello']
    return voce


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--file', default=str(RADICE / 'data' / 'probes.json'), help='file da aggiornare (predefinito: data/probes.json del sito)')
    ap.add_argument('--solo', default='', help='sigle da aggiornare, separate da virgola (predefinito: tutte)')
    ap.add_argument('--prova', action='store_true', help='calcola e stampa, ma non scrive il file')
    ap.add_argument('--in-linea', default='', metavar='INDIRIZZO', help='indirizzo del sito già pubblicato, da cui riprendere i dati se più recenti')
    arg = ap.parse_args()
    percorso = pathlib.Path(arg.file)
    try:
        doc = json.loads(percorso.read_text(encoding='utf-8'))
    except Exception:
        doc = {}
    locali = {p['id']: p for p in doc.get('probes', []) if isinstance(p, dict) and 'id' in p}
    if arg.in_linea:
        try:
            linea = json.loads(fonti.in_linea(arg.in_linea, 'data/probes.json'))
            # Le sonde storiche non si ricalcolano ogni giorno, cambiano solo con una modifica al repository: valgono sempre quelle del repository, anche se
            # la copia in linea ne ha perse (il 10 dicembre 2026 il sito era rimasto con 40 sonde su 89 e Cassini, Apollo 10 e le altre non si trovavano).
            if isinstance(linea.get('probes'), list) and str(linea.get('generated', '')) > str(doc.get('generated', '')):
                doc = linea
                storiche = {s['id'] for s in SONDE if s.get('storica')}
                doc['probes'] = [locali[q['id']] if isinstance(q, dict) and q.get('id') in storiche and q['id'] in locali else q for q in doc['probes']]
                presenti = {q.get('id') for q in doc['probes'] if isinstance(q, dict)}
                doc['probes'] += [q for i, q in locali.items() if i not in presenti]
                if not arg.prova:
                    percorso.write_text(json.dumps(doc, separators=(',', ':')) + '\n', encoding='utf-8')
                print('Riprese dal sito in linea le sonde del', doc['generated'])
        except Exception as e:
            print('Sito in linea: nessun dato delle sonde da riprendere (%s)' % e)
    vecchie = {p['id']: p for p in doc.get('probes', []) if isinstance(p, dict) and 'id' in p}
    solo = {s.strip().upper() for s in arg.solo.split(',') if s.strip()}
    oggi = datetime.datetime.now(datetime.timezone.utc)
    t0 = jd_di(oggi.year, oggi.month, oggi.day)          # mezzanotte di oggi
    nuove, riuscite, fallite, ferme = [], 0, 0, []
    for s in SONDE:
        if s['tipo'] == 'L':
            nuove.append(con_scheda(dict(id=s['id'], type='L', point=s['punto']), s))
            continue
        if s.get('storica') and not (solo and s['id'] in solo):
            if s['id'] in vecchie:
                nuove.append(vecchie[s['id']])
            continue
        if solo and s['id'] not in solo:
            if s['id'] in vecchie:
                nuove.append(vecchie[s['id']])
            continue
        try:
            if s.get('storica') and s['tipo'] == 'kep':      # una missione finita, chiesta con --solo: si rifà tutta, dal primo istante alla fine
                if not s.get('fine'):
                    raise RuntimeError('missione finita senza il campo «fine»: non si sa fin dove arrivare')
                voce, nota = crociera(s, primo_istante(s), fine_missione(s))
            else:
                voce, nota = (orbiter if s['tipo'] == 'fit' else crociera)(s, t0)
                prima = vecchie.get(s['id'], {}).get('medi')
                if 'medi' not in voce and prima:
                    ferme.append(s['id'])
                    if prima.get('a', 0) > t0 + 1:       # quelli di prima valgono ancora
                        voce['medi'] = prima
            nuove.append(con_scheda(voce, s))
            riuscite += 1
            print('%-8s aggiornata: %s' % (s['id'], nota))
        except Exception as e:
            fallite += 1
            ferme.append(s['id'])
            if s['id'] in vecchie:
                nuove.append(con_scheda(vecchie[s['id']], s))
            print('%-8s NON aggiornata (%s): %s' % (s['id'], 'restano i dati di prima' if s['id'] in vecchie else 'nessun dato', e))
    note = {s['id'] for s in SONDE}
    nuove += [p for i, p in vecchie.items() if i not in note]      # voci aggiunte a mano nel file: restano
    print('%d sonde aggiornate, %d non aggiornate.' % (riuscite, fallite))
    if ferme:                                            # GitHub mostra questa riga nel riepilogo del flusso: una sonda ferma si nota subito
        print('::warning::Sonde ferme ai dati di prima: ' + ', '.join(ferme))
    if not riuscite:
        print('Horizons non ha dato nulla di utilizzabile: il file resta come è.')
        return 1
    if arg.prova:
        return 0
    doc = {'generated': '%04d-%02d-%02d' % (oggi.year, oggi.month, oggi.day), 'source': 'JPL Horizons',
           'frame': 'ICRF; type fit: body equator of date, node from ICRF equator; times TDB', 'probes': nuove}
    percorso.write_text(json.dumps(doc, separators=(',', ':')) + '\n', encoding='utf-8')
    print('Scritto', percorso)
    return 0


if __name__ == '__main__':
    sys.exit(main())

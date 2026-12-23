#!/usr/bin/env python3
"""Aggiorna data/gcat.json: catalogo storico completo dei satelliti terrestri dal 1957, con massa e dimensioni vere.

Due fonti:
 1. il SATCAT di CelesTrak (https://celestrak.org/pub/satcat.csv): ogni carico utile lanciato, con date e orbita; per gli oggetti
    ancora in orbita l'orbita è quella di oggi;
 2. il GCAT di Jonathan C. McDowell (General Catalog of Artificial Space Objects, https://planet4589.org/space/gcat, CC BY 4.0):
    massa al lancio e a vuoto, lunghezza, diametro e apertura di ogni veicolo, tipo di missione, nome per esteso, ora del lancio e
    del rientro; per gli oggetti rientrati anche l'orbita di lavoro (il SATCAT dà l'ultima prima della caduta).
Se il GCAT non risponde, le sue colonne si riprendono dal file precedente. Le masse servono alla resistenza dell'aria, alla pressione
della luce e alla vita orbitale: prima del 23 dicembre 2026 erano stime per categoria (250 kg per Fermi, che ne pesa 4303).

Le righe, nell'ordine: [NORAD, sigla COSPAR, nome, giorno del lancio, giorno del rientro (0: in orbita), perigeo km, apogeo km,
inclinazione × 100, tipo di missione, indice dell'operatore, massa al lancio kg, lunghezza × 10, diametro × 10, apertura × 10, forma,
massa a vuoto kg, stime (1: massa, 2: dimensioni), altro nome]; i giorni si contano dal 1° gennaio 1957; le ultime colonne mancano quando
sono vuote. «sonde»: sigla della pagina -> [massa al lancio, a vuoto, lunghezza × 10, diametro × 10, apertura × 10, forma, stime].

Uso:   python3 strumenti/aggiorna_gcat.py [--in-linea INDIRIZZO] [--solo-ripresa] [--forza] [--prova]
       python3 strumenti/aggiorna_gcat.py --cache CARTELLA     (satcat.csv, satcat.tsv e psatcat.tsv già scaricati)
Una volta alla settimana (ETA_MASSIMA_GIORNI). Serve solo Python 3, senza librerie aggiuntive.
"""
import argparse, datetime, json, math, pathlib, re, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fonti

RADICE = pathlib.Path(__file__).resolve().parent.parent
URL_SATCAT = 'https://planet4589.org/space/gcat/tsv/cat/satcat.tsv'
URL_PSATCAT = 'https://planet4589.org/space/gcat/tsv/cat/psatcat.tsv'
ETA_MASSIMA_GIORNI = 7
MU_E = 398600.4418
R_E = 6378.137

EPOCA_1957 = datetime.datetime(1957, 1, 1, tzinfo=datetime.timezone.utc)
MESI = {m: i + 1 for i, m in enumerate('JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split())}

# Nome da mostrare, orbita di lavoro e ora del lancio dei veicoli storici più noti; massa e dimensioni valgono solo se il GCAT non risponde.
# La chiave è la sigla COSPAR (prima era il numero di catalogo, e tre erano sbagliati: NOAA 12 si chiamava «Compton GRO»).
# sigla -> (nome, hp_km, ha_km, inc_deg, l_hhmm, d_hhmm, cat_ix, massa_kg, lung_m, diam_m, span_m, forma)
GCAT_STORICI = {
    '1957-001B': ('Sputnik 1 (PS-1)', 214, 938, 65.10, '1933', None, 8, 84, 0.6, 0.6, 2.9, 'a'),
    '1957-002A': ('Sputnik 2 (PS-2)', 211, 1659, 65.33, '0235', None, 7, 508, 2.0, 1.0, 2.0, 'k'),
    '1958-001A': ('Explorer 1', 358, 2550, 33.24, '0355', None, 7, 14, 2.0, 0.2, 0.2, 'c'),
    '1958-002B': ('Vanguard 1', 650, 3968, 34.25, '1224', None, 8, 2, 0.2, 0.2, 0.9, 'a'),
    '1958-004B': ('Sputnik 3 (Object D)', 217, 1864, 65.18, '0706', None, 7, 1327, 3.6, 1.7, 3.6, 'k'),
    '1961-012A': ('Vostok 1 (Gagarin)', 169, 315, 64.95, '0607', '0755', 0, 4725, 4.4, 2.4, 2.4, 's'),
    '1961-019A': ('Vostok 2 (Titov)', 172, 239, 64.93, '0600', None, 0, 4731, 4.4, 2.4, 2.4, 's'),
    '1962-003A': ('Mercury-Atlas 6 (Friendship 7)', 159, 265, 32.54, '1447', '1943', 0, 1352, 2.9, 1.9, 1.9, 'k'),
    '1971-032A': ('Salyut 1', 255, 275, 51.56, None, None, 0, 18425, 15.8, 4.1, 10.0, 'c'),
    '1973-027A': ('Skylab', 434, 442, 50.04, None, None, 0, 76136, 25.1, 6.6, 27.4, 'b'),
    '1974-104A': ('Salyut 4', 342, 355, 51.60, None, None, 0, 18900, 15.8, 4.1, 16.5, 'b'),
    '1977-097A': ('Salyut 6', 340, 356, 51.64, None, None, 0, 19824, 15.8, 4.1, 17.0, 'b'),
    '1982-033A': ('Salyut 7', 340, 358, 51.64, None, None, 0, 19824, 15.8, 4.1, 17.0, 'b'),
    '1986-017A': ('Mir', 385, 398, 51.65, None, None, 0, 129700, 33.0, 4.2, 31.0, 'b'),
    '1991-027B': ('Compton GRO', 445, 459, 28.46, None, None, 7, 15623, 7.6, 3.8, 21.3, 'b'),
    '2002-009A': ('Envisat', 782, 785, 98.55, None, None, 6, 8211, 10.5, 2.6, 26.0, 'b'),
    '2002-012A': ('GRACE 1', 485, 500, 89.02, None, None, 6, 487, 3.1, 1.9, 1.9, 'b'),
    '2002-012B': ('GRACE 2', 485, 500, 89.02, None, None, 6, 487, 3.1, 1.9, 1.9, 'b'),
    '2009-013A': ('GOCE', 254, 262, 96.70, None, None, 6, 1052, 5.3, 1.0, 2.0, 'c'),
    '2011-053A': ('Tiangong-1', 336, 356, 42.76, None, None, 0, 8506, 10.4, 3.4, 17.0, 'b'),
    '2016-057A': ('Tiangong-2', 380, 393, 42.79, None, None, 0, 8600, 10.4, 3.4, 18.4, 'b'),
}

RE_CAT = [
    (0, re.compile(r'\b(VOSTOK|VOSKHOD|MERCURY|GEMINI|APOLLO|SOYUZ|SALYUT|SKYLAB|MIR|SHUTTLE|STS[- ]\d|SHENZHOU|TIANGONG|ISS|ZARYA|TIANHE|DRAGON|STARLINER|CREW|PROGRESS|ATV|HTV|CYGNUS)\b', re.I)),
    (2, re.compile(r'\b(NAVSTAR|GPS|GLONASS|GSAT0\d|GALILEO|BEIDOU|TRANSIT|PARUS|TSIKADA|NADEZHDA|QZS|IRNSS|NAVIC)\b', re.I)),
    (3, re.compile(r'\b(GOES|METEOSAT|NOAA|METEOR|FENGYUN|FY-|HIMAWARI|GMS|TIROS|NIMBUS|METOP|DMSP|SUOMI|JPSS|ELEKTRO)\b', re.I)),
    (5, re.compile(r'\b(SENTINEL-1|RADARSAT|TERRASAR|TANDEM-X|COSMO-SKYMED|ICEYE|CAPELLA|SAOCOM|PAZ|BIOMASS|NISAR|LACROSSE|ALMAZ|RISAT)\b', re.I)),
    (4, re.compile(r'\b(LANDSAT|SENTINEL-2|SPOT|WORLDVIEW|PLEIADES|IKONOS|GEOEYE|QUICKBIRD|FLOCK|DOVE|SKYSAT|GAOFEN|RESURS|KANOPUS|ALOS|CBERS|KOMPSAT|CARTOSAT)\b', re.I)),
    (6, re.compile(r'\b(SENTINEL-[356]|TERRA|AQUA|AURA|ENVISAT|ERS-|JASON|TOPEX|CRYOSAT|ICESAT|GRACE|GOCE|SMOS|SMAP|OCO|LAGEOS|STARLETTE|AJISAI|SWOT|CLOUDSAT|CALIPSO)\b', re.I)),
    (1, re.compile(r'\b(STARLINK|ONEWEB|IRIDIUM|GLOBALSTAR|ORBCOMM|INTELSAT|EUTELSAT|INMARSAT|SES|TDRS|MOLNIYA|RADUGA|GORIZONT|EKRAN|GONETS|STRELA|TELSTAR|ANIK|ECHOSTAR|DIRECTV|GALAXY|ASTRA|HISPASAT|ARABSAT|TURKSAT|ASIASAT|JCSAT|KUIPER|SYNCOM|EARLY BIRD|RELAY|ECHO )\b', re.I)),
    (9, re.compile(r'\b(USA |NROL|KH-|CORONA|DISCOVERER|KEYHOLE|NOSS|SBIRS|DSP |VELA|SAMOS|MIDAS|FERRET|JUMPSEAT|MERCURY ELINT|MENTOR|ORION ELINT)\b', re.I)),
    (7, re.compile(r'\b(EXPLORER|VANGUARD|SPUTNIK|HST|HUBBLE|CXO|CHANDRA|XMM|SWIFT|FERMI|FGRST|INTEGRAL|NUSTAR|TESS|SDO|HINODE|IRIS|COROT|CHEOPS|SPHEREX|INTERKOSMOS|PROGNOZ|ASTRON|GRANAT|ROSAT|IRAS|COBE|OAO|OSO|OGO|IMP|ISEE|CLUSTER|THEMIS|MMS|COMPTON|GRO|GALEX|UHURU|HEAO|EINSTEIN|EXOSAT|GINGA|ASCA|SUZAKU|IXPE|XRISM)\b', re.I)),
]


def parse_data_gcat(testo):
    """Restituisce (giorni_da_1957, ha_ora) per date GCAT ('1957 Oct  4 1933') o ISO ('1957-10-04')."""
    s = (testo or '').strip().replace('?', '').replace('*', '').strip()
    if not s or s == '-':
        return None, False
    m_iso = re.match(r'^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):?(\d{2}))?', s)
    if m_iso:
        anno, mese, giorno = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        if anno < 1957 or anno > 2100:
            return None, False
        ora = int(m_iso.group(4)) if m_iso.group(4) else 0
        minuto = int(m_iso.group(5)) if m_iso.group(5) else 0
        dt = datetime.datetime(anno, mese, giorno, min(23, ora), min(59, minuto), tzinfo=datetime.timezone.utc)
        return round((dt - EPOCA_1957).total_seconds() / 86400.0, 3), m_iso.group(4) is not None
    m = re.match(r'^(\d{4})(?:\s+([A-Za-z]{3})(?:\s+(\d{1,2})(?:\s+(\d{2})(\d{2})(?::(\d{2}))?)?)?)?', s)
    if not m:
        return None, False
    anno = int(m.group(1))
    if anno < 1957 or anno > 2100:
        return None, False
    mese = MESI.get((m.group(2) or '').upper(), 7)
    giorno = int(m.group(3)) if m.group(3) else (15 if m.group(2) else 1)
    ora = int(m.group(4)) if m.group(4) else 0
    minuto = int(m.group(5)) if m.group(5) else 0
    sec = int(m.group(6)) if m.group(6) else 0
    ha_ora = m.group(4) is not None
    if giorno < 1:
        giorno = 1
    if giorno > 28:
        for d_try in (giorno, 30, 29, 28):
            try:
                dt = datetime.datetime(anno, mese, d_try, min(23, ora), min(59, minuto), min(59, sec), tzinfo=datetime.timezone.utc)
                return round((dt - EPOCA_1957).total_seconds() / 86400.0, 3), ha_ora
            except ValueError:
                continue
    dt = datetime.datetime(anno, mese, giorno, min(23, ora), min(59, minuto), min(59, sec), tzinfo=datetime.timezone.utc)
    return round((dt - EPOCA_1957).total_seconds() / 86400.0, 3), ha_ora


def num_opt(s):
    s = (s or '').strip().replace('?', '').replace('~', '').strip()
    if not s or s == '-':
        return None
    try:
        v = float(s)
        return v if math.isfinite(v) else None
    except ValueError:
        return None


def mappa_categoria_nome(nome):
    s = nome or ''
    for idx, rx in RE_CAT:
        if rx.search(s):
            return idx
    return 11


# Tipi di missione della pagina (MIS): 0 stazioni ed equipaggi, 1 comunicazioni, 2 navigazione, 3 meteorologia, 4 osservazione ottica,
# 5 osservazione radar, 6 osservazione della Terra, 7 scienza, 8 tecnologia e didattica, 9 militari, 10 altri servizi, 11 non classificati.
CATEGORIE = {'SS': 0, 'HSF': 0, 'COM': 1, 'NAV': 2, 'MET': 3, 'MET-RO': 3, 'IMG': 4, 'IMG-R': 5, 'EOSCI': 6, 'GEOD': 6, 'AST': 7, 'SCI': 7, 'BIO': 7, 'PLAN': 7,
             'MGRAV': 7, 'TECH': 8, 'EDU': 8, 'CAL': 8, 'RV': 8, 'SIG': 9, 'EW': 9, 'TARG': 9, 'WEAPON': 9, 'INF': 10, 'MISC': 10}


def mappa_categoria(cat, nome):
    """Tipo di missione dal codice del GCAT («IMG-R», «SIG*», «IMG/SCI», «TECH?»): conta il primo scopo. Senza codice, dal nome."""
    c = re.sub(r'[?*\s]', '', (cat or '').upper()).split('/')[0]
    return CATEGORIE[c] if c in CATEGORIE else mappa_categoria_nome(nome)


def codice_forma(shape):
    s = (shape or '').strip().lower()
    if not s or s == '-':
        return 'b'
    if 'sphere' in s or 'sph' in s:
        return 'a' if 'ant' in s else 's'
    if 'pan' in s or 'box' in s:                       # «Cyl + 2 Pan»: con i pannelli vale il corpo con le ali
        return 'b'
    if 'cone' in s or 'frust' in s:
        return 'k'
    if 'cyl' in s or 'oct' in s or 'hex' in s:
        return 'c'
    return 'b'


def pulisci_nome(ps_name, sat_name, pl_name):
    """Nome per esteso del GCAT: quello del catalogo dei carichi utili, senza le parentesi quadre dei nomi non ufficiali."""
    for n in (ps_name, pl_name, sat_name):
        n = (n or '').strip().strip('[]').strip()
        if n and n != '-':
            return n[:44]
    return ''


def leggi_tsv(testo):
    """Righe di un file TSV del GCAT come dizionari (la testata comincia con #JCAT; le altre righe con # sono commenti)."""
    col, out = None, []
    for riga in testo.splitlines():
        if riga.startswith('#JCAT'):
            col = [x.strip().lstrip('#') for x in riga.split('\t')]
        elif riga.strip() and not riga.startswith('#') and col:
            out.append(dict(zip(col, (x.strip() for x in riga.split('\t')))))
    return out


def leggi_gcat(testo_satcat, testo_psatcat):
    """GCAT -> ({NORAD: voce}, {sigla: voce}) dei carichi utili, con massa (kg), dimensioni (m), forma, tipo, nome, orbita e date."""
    carichi = {r['JCAT']: r for r in leggi_tsv(testo_psatcat)}
    per_norad, per_sigla = {}, {}
    for r in leggi_tsv(testo_satcat):
        if not r.get('Type', '').startswith('P'):
            continue
        c = carichi.get(r['JCAT'], {})
        num = {k: num_opt(r.get(k)) or 0 for k in ('Mass', 'DryMass', 'Length', 'Diameter', 'Span')}
        stima = (1 if '?' in r.get('MassFlag', '') else 0) | (2 if any('?' in r.get(k, '') for k in ('LFlag', 'DFlag', 'SpanFlag')) else 0)
        hp, ha, inc = num_opt(r.get('Perigee')), num_opt(r.get('Apogee')), num_opt(r.get('Inc'))
        v = {'nome': pulisci_nome(c.get('Name'), r.get('Name'), r.get('PLName')), 'cat': c.get('Category', ''), 'massa': max(0, num['Mass']), 'secca': max(0, num['DryMass']),
             'lung': max(0, num['Length']), 'diam': max(0, num['Diameter']), 'span': max(0, num['Span']), 'forma': codice_forma(r.get('Shape')), 'stima': stima,
             'orbita': (min(hp, ha), max(hp, ha), inc) if None not in (hp, ha, inc) and 70 <= min(hp, ha) and max(hp, ha) <= 700000 and 0 <= inc <= 180 else None,
             'inizio': r.get('SDate', ''), 'fine': r.get('DDate', '')}
        n = r.get('Satcat', '')
        if n.isdigit():
            per_norad[int(n)] = v
        if r.get('Piece', '-') != '-':
            per_sigla.setdefault(r['Piece'], v)
    return per_norad, per_sigla


def misure(v):
    """[massa, lunghezza × 10, diametro × 10, apertura × 10, forma, massa a vuoto, stime] di una voce del GCAT."""
    return [int(round(v['massa'])) if v['massa'] >= 0.5 else (1 if v['massa'] > 0 else 0), int(round(v['lung'] * 10)), int(round(v['diam'] * 10)), int(round(v['span'] * 10)), v['forma'],
            int(round(v['secca'])), v['stima']]


def riga_compatta(r):
    """Toglie dal fondo le colonne vuote: massa a vuoto, stime e altro nome mancano per migliaia di oggetti."""
    while len(r) > 15 and not r[-1]:
        r.pop()
    return r


def semplice(s):
    return re.sub(r'[^A-Z0-9]', '', (s or '').upper())


def costruisci(satcat, gcat=None, prima=None, aggiornato=None):
    """Documento di data/gcat.json dalle righe del SATCAT, dal GCAT (se c'è) o, per le sue colonne, dal documento di prima."""
    ops_idx, ops, rows = {}, [], []
    vecchie = {r[0]: r for r in (prima or {}).get('rows', []) if r[0] > 0 and len(r) > 15} if gcat is None else {}
    for r in satcat:
        if (r.get('OBJECT_TYPE') or '').strip() != 'PAY' or (r.get('ORBIT_CENTER') or '').strip() != 'EA':
            continue
        norad_s = (r.get('NORAD_CAT_ID') or '').strip()
        norad = int(norad_s) if norad_s.isdigit() else 0
        nome = (r.get('OBJECT_NAME') or '').strip()[:56]
        if not nome:
            continue
        ld_s, dd_s = (r.get('LAUNCH_DATE') or '').strip(), (r.get('DECAY_DATE') or '').strip()
        hp, ha, inc, per = (num_opt(r.get(k)) for k in ('PERIGEE', 'APOGEE', 'INCLINATION', 'PERIOD'))
        sigla = (r.get('OBJECT_ID') or '').strip()
        g, st = (gcat or {}).get(norad), GCAT_STORICI.get(sigla)
        if g and g['orbita'] and (dd_s or None in (hp, ha, inc)):
            hp, ha, inc = g['orbita']                                                      # rientrato: l'orbita di lavoro, non l'ultima prima della caduta
            per = None
        if hp is None or ha is None or inc is None or inc < 0 or inc > 180 or ha < 85 or ha > 700000:
            continue
        l_ora = d_ora_testo = None
        mis, altro = [0, 0, 0, 0, 'b', 0, 0], ''
        cat_ix = mappa_categoria_nome(nome)
        if st:
            nome, hp, ha, inc, l_ora, d_ora_testo, cat_ix, massa, lung, diam, span, forma = st
            mis = [massa, int(round(lung * 10)), int(round(diam * 10)), int(round(span * 10)), forma, 0, 0]
        else:
            if hp > ha:
                hp, ha = ha, hp
            if hp < 120 and ha >= 140:                                                      # perigeo dell'ultimo giro: dal periodo si risale a quello di prima
                a_t = (MU_E * ((per * 60.0) / (2.0 * math.pi)) ** 2) ** (1.0 / 3.0) if per and per > 86 else 0
                hp = max(135.0, min(ha, 2.0 * (a_t - R_E) - ha)) if a_t > R_E + 135 else min(ha, max(hp, 135.0))
            elif hp < 70:
                continue
        if g:
            cat_ix = cat_ix if st else mappa_categoria(g['cat'], nome)
            if g['massa']:
                mis = misure(g)
            if semplice(g['nome']) not in semplice(nome):
                altro = g['nome']
            if re.match(r'(OBJECT [A-Z]+|TBA\b.*)$', nome) and g['nome']:
                nome, altro = g['nome'], nome
        elif norad in vecchie:                                                              # GCAT muto: restano le sue colonne di prima
            o = vecchie[norad]
            cat_ix = o[8]
            mis = [o[10], o[11], o[12], o[13], o[14], o[15] if len(o) > 15 else 0, o[16] if len(o) > 16 else 0]
            altro = o[17] if len(o) > 17 else ''
        l_day, _ = parse_data_gcat('%s %s:%s' % (ld_s, l_ora[:2], l_ora[2:]) if ld_s and l_ora else ld_s)
        if l_day is None:
            continue
        if g and not l_ora:
            sd, ora = parse_data_gcat(g['inizio'])                                          # il GCAT dà anche l'ora
            if sd is not None and ora and abs(sd - l_day) <= 1.5:
                l_day = sd
        d_day = 0
        if dd_s:
            d_day, d_ora = parse_data_gcat('%s %s:%s' % (dd_s, d_ora_testo[:2], d_ora_testo[2:]) if d_ora_testo else dd_s)
            if g and not d_ora_testo and d_day is not None:
                gd, ora = parse_data_gcat(g['fine'])
                if gd is not None and ora and abs(gd - d_day) <= 1.5:
                    d_day, d_ora = gd, True
            if d_day is None:
                d_day = 0
            elif d_day < l_day or (not d_ora and (d_day - l_day) < 0.04):
                d_day = round(l_day + 0.95, 3)
        op_str = (r.get('OWNER') or '').strip()
        op_ix = ops_idx.setdefault(op_str, len(ops))
        if op_ix == len(ops):
            ops.append(op_str)
        rows.append(riga_compatta([norad, sigla, nome, l_day, d_day, int(round(hp)), int(round(ha)), int(round(inc * 100)), cat_ix, op_ix] + mis + [altro]))
    rows.sort(key=lambda x: (x[3], x[0]))
    return {'v': 2, 'updated': aggiornato or datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d'),
            'source': 'CelesTrak SATCAT + GCAT (J. McDowell, CC BY 4.0)', 'gcat': bool(gcat) or bool((prima or {}).get('gcat')), 'ops': ops, 'rows': rows, 'sonde': (prima or {}).get('sonde', {})}


# Sigle COSPAR delle sonde della pagina (elenco dei corpi di JPL Horizons), con le tre che il GCAT scrive in altro modo:
# Mariner 2 (sigla greca del 1962), Hayabusa2 (Horizons usa 2014-076K) e il modulo lunare di Apollo 10 (Horizons usa 1969-059C, che è di Apollo 11).
SIGLE_SONDE = {
    'LRO': '2009-031A', 'CH2': '2019-042A', 'KPLO': '2022-094A', 'ARTP1': '2007-004B', 'ARTP2': '2007-004C', 'MRO': '2005-029A', 'ODY': '2001-013A',
    'MEX': '2003-022A', 'TGO': '2016-017A', 'HOPE': '2020-047A', 'JUNO': '2011-040A', 'PSP': '2018-065A', 'SOLO': '2020-010A', 'STA': '2006-047A',
    'JUICE': '2023-053A', 'CLIPPER': '2024-182A', 'PSYCHE': '2023-157A', 'LUCY': '2021-093A', 'HERA': '2024-180A', 'APEX': '2016-055A', 'HAY2': '2014-076A',
    'VGR1': '1977-084A', 'VGR2': '1977-076A', 'NH': '2006-001A', 'BEPI': '2018-080A', 'CASSINI': '1997-061A', 'GALILEO': '1989-084B', 'MESSENGER': '2004-030A',
    'VEX': '2005-045A', 'ROSETTA': '2004-006A', 'DAWN': '2007-043A', 'ULYSSES': '1990-090B', 'PIO10': '1972-012A', 'PIO11': '1973-019A', 'MARINER2': '1962 A RHO 1',
    'PIO6': '1965-105A', 'PIO8': '1967-123A', 'APOLLO10': '1969-043C', 'ICE': '1978-079A', 'CLEM': '1994-004A', 'NEAR': '1996-008A', 'MPF': '1996-068A',
    'LP': '1998-001A', 'NOZOMI': '1998-041A', 'DS1': '1998-061A', 'STARDUST': '1999-003A', 'WMAP': '2001-027A', 'GENESIS': '2001-034A', 'HAYABUSA': '2003-019A',
    'SPIRIT': '2003-027A', 'OPPORTUNITY': '2003-032A', 'SPITZER': '2003-038A', 'EPOXI': '2005-001A', 'STB': '2006-047B', 'PHOENIX': '2007-034A', 'OUNA': '2007-039C',
    'CH1': '2008-052A', 'KEPLER': '2009-011A', 'HERSCHEL': '2009-026A', 'PLANCK': '2009-026B', 'LCROSS': '2009-031B', 'AKATSUKI': '2010-020D', 'GRAILA': '2011-046A',
    'GRAILB': '2011-046B', 'MSL': '2011-070A', 'LADEE': '2013-047A', 'MOM': '2013-060A', 'MAVEN': '2013-063A', 'GAIA': '2013-074A', 'LPF': '2015-070A',
    'STARMAN': '2018-017A', 'INSIGHT': '2018-042A', 'MARCOA': '2018-042B', 'TIANWEN1': '2020-049A', 'M2020': '2020-052A', 'DART': '2021-110A', 'CAPSTONE': '2022-070A',
    'ARTEMIS1': '2022-156A', 'ARTEMIS2': '2026-069A', 'CH3': '2023-098A', 'SLIM': '2023-137D', 'ESCAPADEB': '2025-260A', 'ESCAPADEG': '2025-260B', 'WIND': '1994-071A',
    'SOHO': '1995-065A', 'ACE': '1997-045A', 'DSCOVR': '2015-007A', 'ADITYA': '2023-132A', 'JWST': '2021-130A', 'EUCLID': '2023-092A'}


def misure_sonde(per_sigla, scoperte=()):
    """Massa e dimensioni delle sonde: {sigla della pagina: misure}. scoperte: voci di data/sonde_scoperte.json (hanno la loro sigla COSPAR)."""
    sigle = dict(SIGLE_SONDE, **{s['id']: s.get('cospar', '') for s in scoperte})
    out = {}
    for k, piece in sigle.items():
        v = per_sigla.get(piece)
        if v and v['massa']:
            m = misure(v)
            out[k] = [m[0], m[5], m[1], m[2], m[3], m[4], m[6]]
            print('  %-11s %-14s %-28s %6d kg (a vuoto %d), %.1f × %.1f m, apertura %.1f m%s' % (k, piece, v['nome'][:28], m[0], m[5], v['lung'], v['diam'], v['span'], ', stima' if m[6] else ''))
        else:
            print('  %-11s %-14s non trovata nel GCAT' % (k, piece))
    return out


def leggi(percorso):
    try:
        d = json.loads(pathlib.Path(percorso).read_text(encoding='utf-8'))
        return d if isinstance(d.get('rows'), list) and len(d['rows']) > 15000 else {}
    except Exception:
        return {}


def main():
    ap = argparse.ArgumentParser(description='Aggiorna data/gcat.json dal SATCAT di CelesTrak e dal GCAT.')
    ap.add_argument('--file', default=str(RADICE / 'data' / 'gcat.json'))
    ap.add_argument('--cache', default='', help='cartella con satcat.csv, satcat.tsv e psatcat.tsv già scaricati')
    ap.add_argument('--in-linea', default='', metavar='INDIRIZZO', help='sito già pubblicato, da cui riprendere il file se più recente')
    ap.add_argument('--solo-ripresa', action='store_true', help='prende solo il file del sito in linea, senza rifarlo')
    ap.add_argument('--forza', action='store_true')
    ap.add_argument('--prova', action='store_true', help='costruisce e stampa, ma non scrive')
    arg = ap.parse_args()

    out_path, oggi = pathlib.Path(arg.file), datetime.datetime.now(datetime.timezone.utc)
    prima = leggi(out_path)
    if arg.in_linea:
        try:
            testo = fonti.scarica(arg.in_linea.rstrip('/') + '/data/gcat.json', 90)
            linea = json.loads(testo)
            if len(linea.get('rows', [])) > 15000 and (linea.get('v', 1), str(linea.get('updated', ''))) > (prima.get('v', 1), str(prima.get('updated', ''))):
                prima = linea
                if not arg.prova:
                    out_path.write_text(testo, encoding='utf-8')
                print('Ripreso dal sito in linea il catalogo storico del', linea['updated'])
        except Exception as e:
            print('Sito in linea: niente da riprendere (%s)' % str(e)[:100])
    if arg.solo_ripresa:
        return 0
    if prima and not arg.forza and not arg.prova and prima.get('v') == 2 and prima.get('gcat'):
        eta = (oggi - datetime.datetime.strptime(prima['updated'], '%Y-%m-%d').replace(tzinfo=datetime.timezone.utc)).days
        if eta < ETA_MASSIMA_GIORNI:
            print('Catalogo storico del %s (%d giorni, %d oggetti): lo tengo' % (prima['updated'], eta, len(prima['rows'])))
            return 0

    cache = pathlib.Path(arg.cache) if arg.cache else None
    prendi = lambda nome, url: (cache / nome).read_text(encoding='utf-8', errors='replace') if cache and (cache / nome).exists() else fonti.scarica(url, 300)
    satcat = fonti.leggi_satcat((cache / 'satcat.csv').read_text(encoding='utf-8')) if cache and (cache / 'satcat.csv').exists() else fonti.satcat()
    per_norad = per_sigla = None
    try:
        per_norad, per_sigla = leggi_gcat(prendi('satcat.tsv', URL_SATCAT), prendi('psatcat.tsv', URL_PSATCAT))
        if len(per_norad) < 20000:
            raise RuntimeError('solo %d carichi utili' % len(per_norad))
        print('GCAT: %d carichi utili con numero di catalogo' % len(per_norad))
    except Exception as e:
        print('::warning::GCAT non disponibile (%s): masse e dimensioni restano quelle di prima' % str(e)[:120])
        per_norad = per_sigla = None
    doc = costruisci(satcat, per_norad, prima, oggi.strftime('%Y-%m-%d'))
    if per_sigla:
        try:
            scoperte = json.loads((RADICE / 'data' / 'sonde_scoperte.json').read_text(encoding='utf-8')).get('sonde', [])
        except Exception:
            scoperte = []
        doc['sonde'] = dict(prima.get('sonde', {}), **misure_sonde(per_sigla, scoperte))

    n, con = len(doc['rows']), sum(1 for r in doc['rows'] if r[10])
    inorbita = [r for r in doc['rows'] if r[4] == 0]
    if n < 15000 or n < 0.98 * len(prima.get('rows', [])):
        print('Catalogo storico incompleto (%d righe, prima %d): scarto.' % (n, len(prima.get('rows', []))))
        return 1
    payload = json.dumps(doc, separators=(',', ':'), ensure_ascii=False) + '\n'
    print('Catalogo storico: %d carichi utili dal 1957, %d in orbita; massa vera per %d (%d in orbita), %d sonde; %.0f kB' % (
        n, len(inorbita), con, sum(1 for r in inorbita if r[10]), len(doc['sonde']), len(payload.encode('utf-8')) / 1024.0))
    if not arg.prova:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(payload, encoding='utf-8')
        print('Scritto', out_path)
    return 0


if __name__ == '__main__':
    sys.exit(main())

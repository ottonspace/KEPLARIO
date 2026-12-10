#!/usr/bin/env python3
"""Aggiorna data/gcat.json: catalogo storico completo dei satelliti terrestri dal 1957 (SATCAT + parametri storici GCAT).

Fonte primaria veloce: CelesTrak SATCAT completo dal 1957 (https://celestrak.org/pub/satcat.csv), arricchito con i
parametri orbitali operativi e le dimensioni fisiche storiche GCAT (Jonathan C. McDowell, CC BY 4.0) per i veicoli
storici rientrati; supporta anche la lettura diretta dei TSV GCAT (satcat.tsv + psatcat.tsv) se presenti in --cache.

Uso:   python3 strumenti/aggiorna_gcat.py
       python3 strumenti/aggiorna_gcat.py --cache /tmp/gcat --forza
       python3 strumenti/aggiorna_gcat.py --prova
Serve solo Python 3, senza librerie aggiuntive.
"""
import argparse, csv, datetime, io, json, math, pathlib, re, ssl, subprocess, sys, urllib.error, urllib.request

RADICE = pathlib.Path(__file__).resolve().parent.parent
URL_CELESTRAK = 'https://celestrak.org/pub/satcat.csv'
URL_SATCAT = 'https://planet4589.org/space/gcat/tsv/cat/satcat.tsv'
URL_PSATCAT = 'https://planet4589.org/space/gcat/tsv/cat/psatcat.tsv'
AGENTE = 'keplario/1.0 (catalogo storico SATCAT/GCAT)'
ETA_MASSIMA_GIORNI = 7
MU_E = 398600.4418
R_E = 6378.137

EPOCA_1957 = datetime.datetime(1957, 1, 1, tzinfo=datetime.timezone.utc)
MESI = {m: i + 1 for i, m in enumerate('JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split())}
STATI_IN_ORBITA = {'O', 'D', 'OX', 'AO', 'N', 'DS', 'TX', 'C', 'E', 'S'}
STATI_FALLITI = {'F', 'AF', 'U', 'L', 'AL'}

# Parametri operativi GCAT (J. McDowell, CC BY 4.0) per i principali veicoli storici la cui riga SATCAT finale
# riporta l'orbita di decadimento pre-rientro invece dell'orbita operativa.
# norad -> (nome, hp_km, ha_km, inc_deg, l_hhmm, d_hhmm, cat_ix, massa_kg, lung_m, diam_m, span_m, forma)
GCAT_STORICI = {
    2: ('Sputnik 1 (PS-1)', 214, 938, 65.10, '1933', None, 8, 84, 0.6, 0.6, 2.9, 'a'),
    3: ('Sputnik 2 (PS-2)', 211, 1659, 65.33, '0235', None, 7, 508, 2.0, 1.0, 2.0, 'k'),
    4: ('Explorer 1', 358, 2550, 33.24, '0355', None, 7, 14, 2.0, 0.2, 0.2, 'c'),
    5: ('Vanguard 1', 650, 3968, 34.25, '1224', None, 8, 2, 0.2, 0.2, 0.9, 'a'),
    8: ('Sputnik 3 (Object D)', 217, 1864, 65.18, '0706', None, 7, 1327, 3.6, 1.7, 3.6, 'k'),
    103: ('Vostok 1 (Gagarin)', 169, 315, 64.95, '0607', '0755', 0, 4725, 4.4, 2.4, 2.4, 's'),
    168: ('Vostok 2 (Titov)', 172, 239, 64.93, '0600', None, 0, 4731, 4.4, 2.4, 2.4, 's'),
    240: ('Mercury-Atlas 6 (Friendship 7)', 159, 265, 32.54, '1447', '1943', 0, 1352, 2.9, 1.9, 1.9, 'k'),
    5062: ('Salyut 1', 255, 275, 51.56, None, None, 0, 18425, 15.8, 4.1, 10.0, 'c'),
    6633: ('Skylab', 434, 442, 50.04, None, None, 0, 76136, 25.1, 6.6, 27.4, 'b'),
    7491: ('Salyut 4', 342, 355, 51.60, None, None, 0, 18900, 15.8, 4.1, 16.5, 'b'),
    10382: ('Salyut 6', 340, 356, 51.64, None, None, 0, 19824, 15.8, 4.1, 17.0, 'b'),
    13138: ('Salyut 7', 340, 358, 51.64, None, None, 0, 19824, 15.8, 4.1, 17.0, 'b'),
    16609: ('Mir', 385, 398, 51.65, None, None, 0, 129700, 33.0, 4.2, 31.0, 'b'),
    21263: ('Compton GRO', 445, 459, 28.46, None, None, 7, 15623, 7.6, 3.8, 21.3, 'b'),
    27386: ('Envisat', 782, 785, 98.55, None, None, 6, 8211, 10.5, 2.6, 26.0, 'b'),
    27391: ('GRACE 1', 485, 500, 89.02, None, None, 6, 487, 3.1, 1.9, 1.9, 'b'),
    27392: ('GRACE 2', 485, 500, 89.02, None, None, 6, 487, 3.1, 1.9, 1.9, 'b'),
    34602: ('GOCE', 254, 262, 96.70, None, None, 6, 1052, 5.3, 1.0, 2.0, 'c'),
    37820: ('Tiangong-1', 336, 356, 42.76, None, None, 0, 8506, 10.4, 3.4, 17.0, 'b'),
    41765: ('Tiangong-2', 380, 393, 42.79, None, None, 0, 8600, 10.4, 3.4, 18.4, 'b'),
}

NOMI_NOTI = {
    'S00002': 'Sputnik 1 (PS-1)', 'S00003': 'Sputnik 2 (PS-2)', 'S00008': 'Sputnik 3 (Object D)',
    'S00103': 'Vostok 1 (Gagarin)', 'S00168': 'Vostok 2 (Titov)', 'S00240': 'Mercury-Atlas 6 (Friendship 7)',
    'S06633': 'Skylab', 'S16609': 'Mir',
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


def scarica_testo(url, cache_file=None):
    if cache_file is not None and cache_file.exists():
        return cache_file.read_text(encoding='utf-8', errors='replace')
    testo = None
    try:
        rich = urllib.request.Request(url, headers={'User-Agent': AGENTE, 'Accept-Encoding': 'identity'})
        with urllib.request.urlopen(rich, timeout=45) as r:
            testo = r.read().decode('utf-8', 'replace')
    except (ssl.SSLError, urllib.error.URLError, TimeoutError, OSError):
        cmd = 'curl.exe' if sys.platform.startswith('win') else 'curl'
        res = subprocess.run([cmd, '-sSfL', '--compressed', '-A', AGENTE, url], capture_output=True, timeout=180)
        if res.returncode != 0:
            raise RuntimeError('Download fallito (%s): %s' % (url, res.stderr.decode('utf-8', 'replace').strip()))
        testo = res.stdout.decode('utf-8', 'replace')
    if cache_file is not None:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(testo, encoding='utf-8')
    return testo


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


def mappa_categoria(cat, disc, prog, nome):
    c = (cat or '').strip().upper()
    d = (disc or '').strip().upper()
    p = (prog or '').strip()
    if c == 'HSF' or RE_CAT[0][1].search(p) or RE_CAT[0][1].search(nome or ''):
        return 0
    if c.startswith('COM'):
        return 1
    if c.startswith('NAV'):
        return 2
    if c.startswith('MET'):
        return 3
    if 'RADAR' in c or 'SAR' in d or 'RADAR' in d:
        return 5
    if c.startswith('IMG') or 'OPT' in d:
        return 4
    if c in ('EARTH', 'GEOD', 'REM') or 'GEOD' in d or 'ATM' in d:
        return 6
    if c in ('SCI', 'AST', 'BIO', 'SOL', 'PLAN', 'ASTR'):
        return 7
    if c.startswith('TECH') or c.startswith('CAL') or c.startswith('EDU'):
        return 8
    if c in ('SIG', 'EW', 'EARLY', 'MIL', 'TARG', 'ASAT', 'ELINT', 'SIGINT', 'RECON'):
        return 9
    return mappa_categoria_nome(nome)


def codice_forma(shape):
    s = (shape or '').strip().lower()
    if not s or s == '-':
        return 'b'
    if 'sphere' in s or 'sph' in s:
        return 'a' if 'ant' in s else 's'
    if 'cone' in s or 'frust' in s:
        return 'k'
    if 'cyl' in s or 'oct' in s or 'hex' in s:
        return 'c'
    return 'b'


def pulisci_nome(jcat, sat_name, pl_name, ps_name):
    if jcat in NOMI_NOTI:
        return NOMI_NOTI[jcat]
    ps = (ps_name or '').strip()
    if ps.startswith('[') and ps.endswith(']'):
        ps = ps[1:-1].strip()
    sn = (sat_name or '').strip()
    pl = (pl_name or '').strip()
    if ps and ps != '-':
        if ps == 'First Sputnik':
            return 'Sputnik 1 (PS-1)'
        if ps == 'Second Sputnik':
            return 'Sputnik 2 (PS-2)'
        if ps == 'Third Sputnik':
            return 'Sputnik 3'
        return ps[:56]
    if sn and sn != '-':
        return sn[:56]
    if pl and pl != '-':
        return pl[:56]
    return jcat


def costruisci_gcat(testo_satcat, testo_psatcat, aggiornato=None):
    """Costruisce data/gcat.json dai TSV ufficiali GCAT (satcat.tsv + psatcat.tsv)."""
    ps_by = {}
    hdr_ps = None
    for riga in testo_psatcat.splitlines():
        if not riga.strip():
            continue
        if riga.startswith('#JCAT'):
            hdr_ps = [x.strip().lstrip('#') for x in riga.split('\t')]
            continue
        if riga.startswith('#') or hdr_ps is None:
            continue
        c = riga.split('\t')
        if len(c) < 15:
            continue
        jc = c[0].strip()
        if jc:
            ps_by[jc] = (c[2].strip(), c[8].strip(), c[13].strip(), c[16].strip() if len(c) > 16 else '')

    ops_idx, ops, rows, hdr = {}, [], [], None
    for riga in testo_satcat.splitlines():
        if not riga.strip():
            continue
        if riga.startswith('#JCAT'):
            hdr = [x.strip().lstrip('#') for x in riga.split('\t')]
            continue
        if riga.startswith('#') or hdr is None:
            continue
        c = riga.split('\t')
        if len(c) < 38:
            continue
        jcat, tipo, prim, stato = c[0].strip(), c[4].strip(), c[10].strip(), c[12].strip().upper()
        if not tipo.startswith('P') or prim != 'Earth':
            continue
        hp, ha, inc = num_opt(c[33]), num_opt(c[35]), num_opt(c[37])
        if hp is None or ha is None or inc is None or inc < 0 or inc > 180 or ha < 85 or ha > 700000:
            continue
        if hp < 70 and (stato in STATI_FALLITI or hp < -50 or ha < 120):
            continue
        if hp > ha:
            hp, ha = ha, hp
        ld, _ = parse_data_gcat(c[7])
        sd, sd_ora = parse_data_gcat(c[9])
        l_day = sd if (sd is not None and sd_ora and (ld is None or abs(sd - ld) <= 5.0)) else (ld if ld is not None else sd)
        if l_day is None:
            continue
        dd, dd_ora = parse_data_gcat(c[11])
        if dd is None:
            d_day = 0 if (stato in STATI_IN_ORBITA or not stato or stato == '-') else (round(l_day + 1.0, 3) if stato in ('R', 'AR', 'D', 'DS') else 0)
        else:
            d_day = dd
            if d_day < l_day or (not dd_ora and (d_day - l_day) < 0.04):
                d_day = round(l_day + 0.95, 3)
        sat_str = c[1].strip()
        norad = int(sat_str) if sat_str.isdigit() else 0
        piece = c[3].strip()
        ps_name, prog, cat_s, disc_s = ps_by.get(jcat, ('', '', '', ''))
        nome = pulisci_nome(jcat, c[5], c[6], ps_name)
        cat_ix = mappa_categoria(cat_s, disc_s, prog, nome)
        op_str = c[15].strip() or c[14].strip() or ''
        if op_str == '-':
            op_str = ''
        op_ix = ops_idx.setdefault(op_str, len(ops))
        if op_ix == len(ops):
            ops.append(op_str)
        massa, lung, diam, span, forma = num_opt(c[19]), num_opt(c[25]), num_opt(c[27]), num_opt(c[29]), codice_forma(c[31])
        rows.append([
            norad, piece, nome, l_day, d_day, int(round(hp)), int(round(ha)), int(round(inc * 100)),
            cat_ix, op_ix,
            int(round(massa)) if massa and massa > 0 else 0,
            int(round(lung * 10)) if lung and lung > 0 else 0,
            int(round(diam * 10)) if diam and diam > 0 else 0,
            int(round(span * 10)) if span and span > 0 else 0,
            forma,
        ])
    rows.sort(key=lambda r: (r[3], r[0]))
    if aggiornato is None:
        aggiornato = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d')
    return {'v': 1, 'updated': aggiornato, 'source': 'GCAT (J. McDowell, CC BY 4.0)', 'ops': ops, 'rows': rows}


def costruisci_da_satcat_csv(testo_csv, aggiornato=None):
    """Costruisce data/gcat.json dal SATCAT completo CelesTrak (1957-oggi) arricchito con GCAT_STORICI."""
    ops_idx, ops, rows = {}, [], []
    reader = csv.DictReader(io.StringIO(testo_csv))
    for r in reader:
        if (r.get('OBJECT_TYPE') or '').strip() != 'PAY':
            continue
        if (r.get('ORBIT_CENTER') or '').strip() != 'EA':
            continue
        norad_s = (r.get('NORAD_CAT_ID') or '').strip()
        norad = int(norad_s) if norad_s.isdigit() else 0
        piece = (r.get('OBJECT_ID') or '').strip()
        nome = (r.get('OBJECT_NAME') or '').strip()[:56]
        if not nome:
            continue
        ld_s = (r.get('LAUNCH_DATE') or '').strip()
        dd_s = (r.get('DECAY_DATE') or '').strip()
        hp = num_opt(r.get('PERIGEE'))
        ha = num_opt(r.get('APOGEE'))
        inc = num_opt(r.get('INCLINATION'))
        per = num_opt(r.get('PERIOD'))
        if hp is None or ha is None or inc is None or inc < 0 or inc > 180 or ha < 85 or ha > 700000:
            continue

        # Arricchimento GCAT per veicoli storici rientrati
        st = GCAT_STORICI.get(norad)
        l_hhmm = d_hhmm = None
        massa = lung = diam = span = 0
        forma = 'b'
        if st:
            nome, hp, ha, inc, l_hhmm, d_hhmm, cat_ix, massa, lung, diam, span, forma = st
        else:
            if hp > ha:
                hp, ha = ha, hp
            if hp < 120 and ha >= 140:
                if per and per > 86:
                    a_t = (MU_E * ((per * 60.0) / (2.0 * math.pi)) ** 2) ** (1.0 / 3.0)
                    if a_t > R_E + 135:
                        hp = max(135.0, min(ha, 2.0 * (a_t - R_E) - ha))
                    else:
                        hp = min(ha, max(hp, 135.0))
                else:
                    hp = min(ha, max(hp, 135.0))
            elif hp < 70:
                continue
            cat_ix = mappa_categoria_nome(nome)

        l_str = f'{ld_s} {l_hhmm[:2]}:{l_hhmm[2:]}' if (ld_s and l_hhmm) else ld_s
        l_day, _ = parse_data_gcat(l_str)
        if l_day is None:
            continue
        if dd_s:
            d_str = f'{dd_s} {d_hhmm[:2]}:{d_hhmm[2:]}' if d_hhmm else dd_s
            d_day, d_ora = parse_data_gcat(d_str)
            if d_day is None:
                d_day = 0
            elif d_day < l_day or (not d_ora and (d_day - l_day) < 0.04):
                d_day = round(l_day + 0.95, 3)
        else:
            d_day = 0

        op_str = (r.get('OWNER') or '').strip()
        op_ix = ops_idx.setdefault(op_str, len(ops))
        if op_ix == len(ops):
            ops.append(op_str)

        rows.append([
            norad, piece, nome, l_day, d_day, int(round(hp)), int(round(ha)), int(round(inc * 100)),
            cat_ix, op_ix,
            int(round(massa)) if massa else 0,
            int(round(lung * 10)) if lung else 0,
            int(round(diam * 10)) if diam else 0,
            int(round(span * 10)) if span else 0,
            forma,
        ])

    rows.sort(key=lambda x: (x[3], x[0]))
    if aggiornato is None:
        aggiornato = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d')
    return {'v': 1, 'updated': aggiornato, 'source': 'CelesTrak SATCAT + GCAT (J. McDowell, CC BY 4.0)', 'ops': ops, 'rows': rows}


def main():
    ap = argparse.ArgumentParser(description='Aggiorna data/gcat.json dal catalogo storico SATCAT/GCAT.')
    ap.add_argument('--file', default=str(RADICE / 'data' / 'gcat.json'))
    ap.add_argument('--cache', default='')
    ap.add_argument('--in-linea', default='')
    ap.add_argument('--usa-gcat', action='store_true', help='usa direttamente satcat.tsv + psatcat.tsv da planet4589.org')
    ap.add_argument('--forza', action='store_true')
    ap.add_argument('--prova', action='store_true')
    arg = ap.parse_args()

    out_path = pathlib.Path(arg.file)
    oggi = datetime.datetime.now(datetime.timezone.utc)
    if out_path.exists() and not arg.forza and not arg.prova:
        try:
            old = json.loads(out_path.read_text(encoding='utf-8'))
            dt_old = datetime.datetime.strptime(old['updated'], '%Y-%m-%d').replace(tzinfo=datetime.timezone.utc)
            if (oggi - dt_old).days < ETA_MASSIMA_GIORNI and len(old.get('rows', [])) > 15000:
                print('GCAT del %s (< %d giorni, %d oggetti): lo tengo' % (old['updated'], ETA_MASSIMA_GIORNI, len(old['rows'])))
                return 0
        except Exception:
            pass

    cache = pathlib.Path(arg.cache) if arg.cache else None
    if arg.usa_gcat or (cache and (cache / 'satcat.tsv').exists() and (cache / 'psatcat.tsv').exists()):
        sat_txt = scarica_testo(URL_SATCAT, cache / 'satcat.tsv' if cache else None)
        ps_txt = scarica_testo(URL_PSATCAT, cache / 'psatcat.tsv' if cache else None)
        doc = costruisci_gcat(sat_txt, ps_txt, oggi.strftime('%Y-%m-%d'))
    else:
        csv_txt = scarica_testo(URL_CELESTRAK, cache / 'celestrak_satcat.csv' if cache else None)
        doc = costruisci_da_satcat_csv(csv_txt, oggi.strftime('%Y-%m-%d'))

    n = len(doc['rows'])
    if n < 15000:
        print('Catalogo storico incompleto (%d righe): scarto.' % n)
        return 1
    payload = json.dumps(doc, separators=(',', ':'), ensure_ascii=False) + '\n'
    print('Catalogo storico: %d carichi utili terrestri dal 1957 (%.1f KB)' % (n, len(payload.encode('utf-8')) / 1024.0))
    if not arg.prova:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(payload, encoding='utf-8')
        print('Scritto', out_path)
    return 0


if __name__ == '__main__':
    sys.exit(main())

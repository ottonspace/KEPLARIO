#!/usr/bin/env python3
"""Prove di strumenti/aggiorna_spenti.py e strumenti/fonti.py senza rete.   Uso: python3 strumenti/prove/prova_spenti.py

1. Quali satelliti servono: carichi utili in orbita terrestre, non attivi, con elementi pubblici.
2. Piano delle richieste: nomi che rendono, poi lanci, poi singoli a partire dai più vecchi; niente Starlink per tre satelliti.
3. Lettura del CSV di CelesTrak: gli stessi elementi delle righe TLE del catalogo vero.
4. Giro finto: raccolta, unione con gli elementi di prima, età massima, fermata al primo 403.
5. SATCAT condiviso fra gli strumenti: una richiesta sola per giro, copia di riserva se la prima fonte tace.
6. Il file pubblicato, se c'è: righe valide, nessun satellite in comune con gli attivi.
"""
import datetime, json, pathlib, sys, tempfile, urllib.error, urllib.parse

SITO = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SITO / 'strumenti'))
import aggiorna_spenti as P
import aggiorna_tle as T
import fonti

ADESSO = datetime.datetime(2026, 12, 23, 6)


def riga(n, nome, lancio='1990-001A', tipo='PAY', fuori='', centro='EA', stato='', orbita='ORB'):
    return {'OBJECT_NAME': nome, 'OBJECT_ID': lancio, 'NORAD_CAT_ID': str(n), 'OBJECT_TYPE': tipo, 'OPS_STATUS_CODE': '-', 'DECAY_DATE': fuori,
            'ORBIT_CENTER': centro, 'ORBIT_TYPE': orbita, 'DATA_STATUS_CODE': stato}


# ---- 1. quali servono
cat = [riga(27386, 'ENVISAT', '2002-009A'), riga(25544, 'ISS (ZARYA)', '1998-067A'), riga(15071, 'USA 3', '1984-065C', stato='NEA'), riga(7, 'CADUTO', fuori='1970-01-01'),
       riga(8, 'CASSINI', centro='SA'), riga(9, 'SL-8 R/B', tipo='R/B'), riga(10, 'LUNOCHOD', orbita='LAN')]
assert P.da_cercare(cat, {25544}) == {27386: ('ENVISAT', '2002-009')}
print('1. servono solo i carichi utili spenti in orbita terrestre con elementi pubblici: ok')

# ---- 2. piano
cat = [riga(1000 + k, 'COSMOS %d' % (2000 + k), '19%02d-%03dA' % (70 + k % 20, k + 1)) for k in range(400)]
cat += [riga(3000 + k, 'COSMOS 1408 DEB', tipo='DEB') for k in range(1500)]
cat += [riga(6000 + k, 'STARLINK-%d' % k, '2020-%03dA' % (1 + k % 90)) for k in range(5000)]
cat += [riga(20000 + k, nome, '1998-0%02d%s' % (20 + k // 4, 'ABCD'[k % 4])) for k, nome in enumerate(['GEMELLO UNO', 'FRATELLO DUE', 'CUGINO TRE', 'ZIO QUATTRO'])]
cat += [riga(27386, 'ENVISAT', '2002-009A'), riga(27001, 'SOLO SOLETTO', '2001-001A')]
attivi = set(range(6000, 11000)) - {6001, 6002, 6003, 6004}
servono = P.da_cercare(cat, attivi)
assert len(servono) == 400 + 4 + 4 + 2, len(servono)
pi = P.piano(servono, cat, {27386: 40.0}, {6003: 900, 27001: 8211, 27386: 7821})
assert pi[0][:2] == ('SPECIAL', 'GPZ-PLUS') and pi[1] == ('NAME', 'COSMOS', 400), pi[:3]
assert not any(v == 'STARLINK' for _, v, _ in pi) and ('INTDES', '1998-020', 4) in pi, pi
singoli = [v for t, v, _ in pi if t == 'CATNR']
assert singoli == ['27001', '6003', '6001', '6002', '6004', '27386'], singoli       # mai visti prima e dal più pesante, poi quelli già in mano
folla = [riga(30000 + k, 'UNICO%04d' % k, '%d-%03dA' % (1960 + k // 300, 1 + k % 300)) for k in range(700)]
pf = P.piano(P.da_cercare(cat + folla, attivi), cat + folla, {}, {30000 + k: k for k in range(700)})
assert len(pf) == P.MAX_RICHIESTE and pf[-1][0] == 'CATNR' and ('CATNR', '30699', 1) in pf and ('CATNR', '30000', 1) not in pf, (len(pf), pf[-3:])
assert P.piano(servono, cat, {n: 1.0 for n in servono}) == []
print('2. piano: Cosmos con una richiesta, un lancio con un\'altra, i satelliti isolati uno alla volta, niente Starlink intera: ok')

# ---- 3. CSV
vero = (SITO / 'data' / 'active.txt').read_text(encoding='utf-8').split('\n')
terne = [vero[i:i + 3] for i in range(0, 3000, 3)]


def csv_di(terne):
    out = ['OBJECT_NAME,OBJECT_ID,EPOCH,MEAN_MOTION,ECCENTRICITY,INCLINATION,RA_OF_ASC_NODE,ARG_OF_PERICENTER,MEAN_ANOMALY,EPHEMERIS_TYPE,CLASSIFICATION_TYPE,NORAD_CAT_ID,ELEMENT_SET_NO,REV_AT_EPOCH,BSTAR,MEAN_MOTION_DOT,MEAN_MOTION_DDOT']
    esp = lambda s: float(s[0].strip() + '.' + s[1:6].strip() + 'e' + s[6:8]) if s.strip() else 0.0
    for nome, a, b in terne:
        anno = int(a[9:11]) if a[9:11].strip() else 0
        cos = '%d-%s%s' % ((2000 if anno < 57 else 1900) + anno, a[11:14], a[14:17].strip()) if a[9:11].strip() else ''
        out.append(','.join(str(x) for x in ['"%s"' % nome if ',' in nome else nome, cos, T.epoca(a).isoformat(timespec='microseconds'), float(b[52:63]), float('0.' + b[26:33]), float(b[8:16]), float(b[17:25]),
                                             float(b[34:42]), float(b[43:51]), 0, a[7], fonti.da_alfa5(a[2:7]), int(a[64:68]), int(b[63:68]), '%.8g' % esp(a[53:61]), a[33:43].replace(' ', '0'), '%.8g' % esp(a[44:52])]))
    return '\n'.join(out) + '\n'


letti = P.leggi_csv(csv_di(terne))
uguali = 0
for nome, a, b in terne:
    a2, b2 = letti[fonti.da_alfa5(a[2:7])]
    assert b2[:63] == b[:63], (b, b2)
    assert abs((T.epoca(a2) - T.epoca(a)).total_seconds()) < 0.002 and a2[53:61].replace('+0', '-0') == a[53:61].replace('+0', '-0'), (a, a2)
    uguali += a2[:32] == a[:32]
assert len(letti) == len(terne) and uguali > 0.9 * len(terne), (len(letti), uguali)
assert P.leggi_csv('No GP data found') == {}
print('3. dal CSV tornano gli stessi elementi delle righe TLE (%d satelliti): ok' % len(terne))

# ---- 4. giro finto
tle = {}
for k, n in enumerate(sorted(servono)):
    nome, a, b = terne[k % len(terne)]
    ep = '26%012.8f' % (355.5 - (k % 3))
    tle[n] = [servono[n][0], T._con_cifra('1 ' + fonti.alfa5(n) + a[7:18] + ep + a[32:68]), T._con_cifra('2 ' + fonti.alfa5(n) + b[7:68])]
chieste = []


def finta(url):
    q = dict(urllib.parse.parse_qsl(url.split('?')[1]))
    chieste.append(q)
    assert q.pop('FORMAT') == 'csv'
    (tipo, v), = q.items()
    if v == guasto:
        raise urllib.error.HTTPError(url, 403, 'Forbidden', {}, None)
    sat = {'SPECIAL': lambda n: False, 'NAME': lambda n: v in servono[n][0], 'INTDES': lambda n: servono[n][1] == v, 'CATNR': lambda n: str(n) == v}[tipo]
    scelti = [tle[n] for n in tle if sat(n)]
    return csv_di(scelti) if scelti else 'No GP data found'


guasto = None
muto = lambda *a: None
trovati, riuscite, stop = P.raccogli(pi, servono, finta, muto, 0)
assert not stop and riuscite == len(pi) and set(trovati) == set(servono), (stop, len(trovati))
vecchio = {27386: (trovati[27386][0].replace(trovati[27386][0][18:32], '26357.10000000'), trovati[27386][1]), 6001: ('1 06001U 20001A   26100.00000000  .0  0  0 0  9990', 'x'), 5: ('1 00005U 58002B   26355.00000000  .0  0  0 0  9990', 'y')}
u = P.unisci(vecchio, {k: v for k, v in trovati.items() if k != 6001}, servono, ADESSO)
assert u[27386][0][18:32] == '26357.10000000' and 6001 not in u and 5 not in u and len(u) == len(servono) - 1
guasto = '1998-020'
trovati, riuscite, stop = P.raccogli(pi, servono, finta, muto, 0)
assert '403' in stop and len(trovati) == 400 and chieste[-1].get('INTDES') == '1998-020', stop
d, el = P.leggi(json.dumps(P.componi(u, 3, ADESSO)))
assert el == u and d['count'] == len(u) and d['senza_elementi'] == 3
print('4. giro finto: %d satelliti con %d richieste, restano gli elementi più recenti, al 403 ci si ferma: ok' % (len(servono), len(pi)))

# ---- 5. SATCAT condiviso
intero = 'OBJECT_NAME,OBJECT_ID,NORAD_CAT_ID,ORBIT_CENTER\n' + ''.join('S%d,2000-001A,%d,EA\n' % (k, k) for k in range(50001))
with tempfile.TemporaryDirectory() as dd:
    fonti.CARTELLA, url = pathlib.Path(dd), []

    def una(u):
        url.append(u)
        if 'celestrak.org' in u:
            raise urllib.error.HTTPError(u, 503, 'Service Unavailable', {}, None)
        return intero
    assert len(fonti.satcat(una, muto)) == 50001 and len(fonti.satcat(una, muto)) == 50001
    assert len(url) == 2 and 'celestrak.org' in url[0] and 'tle-mirror' in url[1], url
print('5. SATCAT: la copia di riserva se CelesTrak tace, poi si rilegge il file già scaricato: ok')

# ---- 6. file pubblicato
f = SITO / 'data' / 'spenti.json'
if f.exists():
    d, el = P.leggi(f.read_text(encoding='utf-8'))
    if not el:                                                # il file di partenza: lo riempie il primo giro di pubblicazione
        assert d['count'] == 0 and d['updated'] < '2026-12', (d['count'], d['updated'])
        print('6. data/spenti.json: ancora vuoto')
    else:
        assert d['count'] == len(el) > 1500, d['count']
        assert all(T.cifra_ok(a) and T.cifra_ok(b) and a[2:7] == b[2:7] for a, b in el.values())
        comuni = set(el) & fonti.numeri_tle(SITO / 'data' / 'active.txt')
        assert len(comuni) < 0.02 * len(el), len(comuni)      # il catalogo degli attivi può essere più recente di qualche giorno
        print('6. data/spenti.json: %d satelliti, righe valide: ok' % len(el))
print('Tutte le prove dei satelliti spenti sono superate.')

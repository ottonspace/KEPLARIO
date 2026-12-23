#!/usr/bin/env python3
"""Prove di strumenti/aggiorna_luminosi.py senza rete.   Uso: python3 strumenti/prove/prova_luminosi.py

1. Magnitudini: la formula della sfera ridà quella misurata degli stadi Zenit-2 con il 60% di luce riflessa; le misurate restano come sono.
2. Moduli e navette attaccati alle stazioni: nel catalogo vero restano una Stazione internazionale e una Tiangong.
3. Treni: una fila di Starlink bassi è un treno; sparsi lungo l'orbita, o già in quota, no.
4. Giro intero con risposte finte di CelesTrak: stadi scelti, costellazioni fuori, al massimo due richieste; un secondo giro entro 12 ore non chiede niente;
   se CelesTrak non risponde restano stadi e treni di prima, finché i loro elementi sono recenti.
5. Il file pubblicato: righe TLE valide, ordine dal più luminoso, numeri unici.
"""
import datetime, json, math, pathlib, shutil, sys, tempfile

SITO = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SITO / 'strumenti'))
import aggiorna_luminosi as L
import aggiorna_tle as T
import fonti

CATALOGO = L.terne_tle((SITO / 'data' / 'active.txt').read_text(encoding='utf-8'))


def con_cifra(r):
    return r[:68] + str(sum(int(c) if c.isdigit() else c == '-' for c in r[:68]) % 10)


def cambia(l1, l2, numero=None, lancio=None, nodo=None, M=None, moto=None):
    """Una coppia TLE con numero, lancio, nodo, anomalia o moto medio cambiati."""
    if numero:
        l1, l2 = l1[:2] + '%05d' % numero + l1[7:], l2[:2] + '%05d' % numero + l2[7:]
    if lancio:
        l1 = l1[:9] + lancio.ljust(8) + l1[17:]
    if nodo is not None:
        l2 = l2[:17] + '%8.4f' % (nodo % 360) + l2[25:]
    if M is not None:
        l2 = l2[:43] + '%8.4f' % (M % 360) + l2[51:]
    if moto:
        l2 = l2[:52] + '%11.8f' % moto + l2[63:]
    return con_cifra(l1), con_cifra(l2)


def csv_di(terne):
    """Le terne nel CSV dei gruppi GP di CelesTrak."""
    esp = lambda s: float(s[0].strip() + '.' + s[1:6].strip() + 'e' + s[6:8]) if s.strip() else 0.0
    out = ['OBJECT_NAME,OBJECT_ID,EPOCH,MEAN_MOTION,ECCENTRICITY,INCLINATION,RA_OF_ASC_NODE,ARG_OF_PERICENTER,MEAN_ANOMALY,EPHEMERIS_TYPE,CLASSIFICATION_TYPE,NORAD_CAT_ID,ELEMENT_SET_NO,REV_AT_EPOCH,BSTAR,MEAN_MOTION_DOT,MEAN_MOTION_DDOT']
    for nome, a, b in terne:
        anno = int(a[9:11])
        out.append(','.join(str(x) for x in (nome, '%d-%s%s' % ((2000 if anno < 57 else 1900) + anno, a[11:14], a[14:17].strip()), T.epoca(a).isoformat(), b[52:63].strip(), '0.' + b[26:33], b[8:16].strip(), b[17:25].strip(),
                                             b[34:42].strip(), b[43:51].strip(), 0, 'U', fonti.da_alfa5(a[2:7]), 999, b[63:68].strip(), esp(a[53:61]), a[33:43].strip(), esp(a[44:52]))))
    return '\n'.join(out) + '\n'


# ---- 1. magnitudini
zenit = L.magnitudine((math.pi * 11.5 * 3.9 + math.pi * 3.9 ** 2 / 2) / 4, 0.6)
assert abs(zenit - 2.7) < 0.1, zenit
assert L.stadio('SL-16 R/B')[:1] + L.stadio('SL-16 R/B')[2:] == ('Zenit-2', 2.7, 0) and L.stadio('CZ-4C R/B')[1] == 'Long March 4' and L.stadio('CZ-5B R/B')[:2] == ('Lunga Marcia 5B', 'Long March 5B')
# Hubble (cilindro 13,2 × 4,2 m con due ali) ed Envisat (scatola 10 × 4 m, 26 m di apertura): la stima dalle dimensioni sta entro 1,5 magnitudini dalla misura
for misure, vera in (((13.2, 4.2, 12.1, 'b'), 2.2), ((10.0, 4.0, 26.0, 'b'), 3.7)):
    assert abs(L.magnitudine(L.area_satellite(*misure), 0.2) - vera) < 1.5, (misure, vera)
assert L.area_satellite(0, 0, 0, 'b') == 0 and abs(L.area_satellite(2, 2, 2, 's') - 1.5 * math.pi) < 1e-9
print('1. magnitudini: Zenit-2 dalle dimensioni %.2f, misurata 2,7; Hubble ed Envisat entro 1,5: ok' % zenit)

# ---- 2. attraccati
voci = {fonti.da_alfa5(a[2:7]): L.elementi(a, b) for _, a, b in CATALOGO if 380 < L.elementi(a, b)['a'] < 440}
fuori = L.attraccati(voci, (25544, 48274))
nomi = {fonti.da_alfa5(a[2:7]): n for n, a, b in CATALOGO}
assert 25544 not in fuori and 48274 not in fuori and {25575, 26400, 53239, 54216} <= fuori, sorted(nomi[n] for n in fuori)
assert all(not nomi[n].startswith(('STARLINK', 'ISS OBJECT')) for n in fuori), sorted(nomi[n] for n in fuori)
print('2. volano con una stazione e si vedono come una luce sola: %s: ok' % ', '.join(sorted(nomi[n] for n in fuori)))

# ---- 3. treni
modello = max((x for x in CATALOGO if x[0].startswith('STARLINK') and 52 < float(x[2][8:16]) < 54), key=lambda x: T.epoca(x[1]))
adesso, date = T.epoca(modello[1]) + datetime.timedelta(hours=8), {'2026-900': ['2026-12-20', 'AFETR']}


def fila(quanti, passo, moto, primo=80000):
    return [('STARLINK-%d' % (90000 + k),) + cambia(modello[1], modello[2], numero=primo + k, lancio='26900' + chr(65 + k % 24) + ('A' if k > 23 else ''), M=200 - passo * k, moto=moto) for k in range(quanti)]


t = L.treni(fila(28, 0.4, 15.9), date, adesso)
assert len(t) == 1 and t[0][0] == '2026-900' and t[0][2] == '2026-12-20' and len(t[0][4]) == 28, t[:1]
ordine = [float(b[43:51]) for _, b in t[0][4]]
assert ordine == sorted(ordine) or ordine == sorted(ordine, reverse=True)
assert L.treni(fila(28, 12.0, 15.9), date, adesso) == [], 'sparsi lungo l\'orbita'
assert L.treni(fila(28, 0.4, 15.1), date, adesso) == [], 'già in quota'
assert L.treni(fila(28, 0.4, 15.9), date, adesso + datetime.timedelta(days=4)) == [], 'elementi vecchi'
assert len(L.treni(fila(20, 0.4, 15.9) + fila(6, 12.0, 15.9, 80100), date, adesso)[0][4]) in (20, 21, 22), 'fila con qualche satellite sparso'
print('3. un treno di 28 Starlink bassi; niente treno se sono sparsi, già alti o con elementi vecchi: ok')

# ---- 4. giro intero
bassi = [x for x in CATALOGO if 550 < L.elementi(x[1], x[2])['a'] < 900 and not L.FUORI.match(x[0])]
finti = [('SL-16 R/B',) + bassi[0][1:], ('SL-8 R/B',) + bassi[1][1:], ('CZ-4B R/B',) + bassi[2][1:], ('TERRA',) + bassi[3][1:]]
finti = [(n,) + cambia(a, b, numero=70001 + k) for k, (n, a, b) in enumerate(finti)]
chieste = []


def celestrak(url, *a):
    chieste.append(url)
    if 'visual' in url:
        return csv_di(finti)
    if 'last-30-days' in url:
        return csv_di(fila(28, 0.4, 15.9) + finti[:1])
    raise RuntimeError('404')


def spento(url, *a):
    chieste.append(url)
    raise RuntimeError('HTTP 403')


with tempfile.TemporaryDirectory() as d:
    d = pathlib.Path(d)
    for f in ('active.txt', 'spenti.json', 'gcat.json'):
        shutil.copy(SITO / 'data' / f, d / f)
    (d / 'lanci.json').write_text(json.dumps({'l': date}), encoding='utf-8')
    f = d / 'luminosi.json'
    ora = adesso
    assert L.main(['--cartella', str(d)], celestrak, ora) == 0
    p = json.loads(f.read_text(encoding='utf-8'))
    stadi = [v for v in p['sat'] if v[3] == 'r']
    assert len(chieste) == 2 and [v[1] for v in stadi] and {v[1] for v in stadi} == {'Zenit-2', 'Kosmos-3M', 'Lunga Marcia 4'} and len(p['treni']) == 1, (chieste, stadi)
    def altri(doc):
        """numero NORAD -> magnitudine a 1000 km, dal campo «luce»"""
        out = {}
        for m, salti in doc['luce'].items():
            n = 0
            for s in salti:
                n += s
                assert n not in out, n
                out[n] = float(m)
        return out

    luce = altri(p)
    flotte = {fonti.da_alfa5(a[2:7]) for n, a, b in CATALOGO if L.FUORI.match(n)}
    assert len(luce) > 2500 and not set(luce) & (flotte | {v[0] for v in p['sat']}) and max(luce.values()) == L.DEBOLE, len(luce)
    palla, cubo = 5, next(fonti.da_alfa5(a[2:7]) for n, a, b in CATALOGO if n.startswith('FLOCK') and L.elementi(a, b)['hp'] > 300)
    assert luce[palla] == 9 and luce[cubo] >= 8, (luce[palla], luce[cubo])          # Vanguard 1 è una palla di 16 cm, un Flock è lungo 30 cm
    assert not any(L.FUORI.match(v[1]) for v in p['sat']) and {25544, 48274, 20580} <= {v[0] for v in p['sat']} and not {25575, 53239} & {v[0] for v in p['sat']}
    assert L.main(['--cartella', str(d)], celestrak, ora + datetime.timedelta(hours=6)) == 0 and len(chieste) == 2, 'entro 12 ore non si richiede'
    q = json.loads(f.read_text(encoding='utf-8'))
    assert [v for v in q['sat'] if v[3] == 'r'] == stadi and q['treni'] == p['treni'] and q['gruppi'] == p['gruppi']
    assert L.main(['--cartella', str(d)], spento, ora + datetime.timedelta(hours=30)) == 0 and len(chieste) == 3
    q = json.loads(f.read_text(encoding='utf-8'))
    assert len([v for v in q['sat'] if v[3] == 'r']) == 3 and len(q['treni']) == 1 and q['gruppi'] == p['gruppi']
    assert L.main(['--cartella', str(d)], spento, ora + datetime.timedelta(days=5)) == 0
    assert json.loads(f.read_text(encoding='utf-8'))['treni'] == [], 'un treno di cinque giorni fa non è più un treno'
print('4. giro intero: tre stadi e un treno con due richieste, niente entro 12 ore, dati di prima se CelesTrak non risponde; luce stimata di altri %d satelliti: ok' % len(luce))

# ---- 5. il file pubblicato
doc = L.leggi((SITO / 'data' / 'luminosi.json').read_text(encoding='utf-8'))
numeri = [v[0] for v in doc['sat']]
assert 25544 in numeri and len(set(numeri)) == len(numeri) <= L.MAX_SATELLITI
for v in doc['sat'] + [[0, '', '', 't', 4.6, 0] + r for t in doc['treni'] for r in t[4]]:
    assert T.cifra_ok(v[6]) and T.cifra_ok(v[7]) and v[6][2:7] == v[7][2:7] and (not v[0] or fonti.da_alfa5(v[6][2:7]) == v[0]) and -3 < v[4] < 7, v[:6]
assert sum(map(len, doc['luce'].values())) > 2500 and not set(altri(doc)) & set(numeri)
luce = [v[4] + 5 * math.log10(L.elementi(v[6], v[7])['hp'] / 1000) for v in doc['sat']]
assert all(a <= b + 1e-9 for a, b in zip(luce, luce[1:])) and luce[-1] <= L.LIMITE
print('5. file pubblicato: %d satelliti e %d stadi dal più luminoso, %d treni: ok' % (sum(v[3] == 's' for v in doc['sat']), sum(v[3] == 'r' for v in doc['sat']), len(doc['treni'])))

#!/usr/bin/env python3
"""Prepara data/fasce.json, i dati della scheda «Radiazioni» (Laboratorio, Sistemi e missione).

    python3 strumenti/radiazioni/prepara_dati.py [--uscita data/fasce.json] [--cartella dove-scompattare]
    python3 strumenti/radiazioni/prepara_dati.py --prova        rifà il file e controlla che quello pubblicato sia uguale

Dentro ci sono:
  mappe   AE-8 e AP-8, minimo e massimo solare (NASA NSSDC: Vette 1991, Sawyer e Vette 1976), come le distribuisce il pacchetto Python «radbelt»;
  campi   i due campi magnetici con cui quei modelli sono stati costruiti: Jensen e Cain 1960, e GSFC 12/66 portato al 1970 (Cain e altri 1967);
  ige,    elettroni in orbita geostazionaria (IGE-2006) e all'altezza del GPS (MEO-V2), anno per anno del ciclo solare (ONERA e CNES);
  meo
  esp     protoni delle tempeste solari: parametri del modello ESP di Xapsos e altri nella norma ECSS-E-ST-10-04C, tabelle B-7 e B-8;
  dose    dose nel silicio dietro uno spessore di alluminio, per particella: SHIELDOSE-2 di S. M. Seltzer (NIST), con l'attenuazione nucleare.
I campi, IGE, MEO-V2 e SHIELDOSE-2 si leggono da IRBEM-LIB, la libreria dell'ONERA dentro la ruota Linux x86-64 di SpacePy (PyPI): serve Linux.
"""
import argparse, ctypes, hashlib, io, json, math, os, pathlib, sys, tarfile, tempfile, urllib.request, zipfile

import numpy as np

RADICE = pathlib.Path(__file__).resolve().parents[2]
ALTO = 1001                                        # punti di SHIELDOSE-2, solo per la prova
Z = [.04, .05, .07, .1, .14, .2, .28, .4, .55, .75, 1, 1.35, 1.8, 2.4, 3.2, 4.2, 5.5, 7, 9, 11.5, 14.5, 18, 22, 27, 33]   # mm di alluminio
EP = [float('%.4g' % e) for e in np.geomspace(1.2, 400, 100)]                                                            # MeV, protoni
EE = [float('%.4g' % e) for e in np.geomspace(.05, 7, 74)]                                                               # MeV, elettroni
ESP = dict(E=[1, 3, 5, 7, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 70, 80, 90, 100],
           m=[8.877e10, 3.297e10, 1.973e10, 1.371e10, 9.089e9, 5.476e9, 3.707e9, 2.687e9, 2.034e9, 1.589e9, 1.273e9, 1.038e9, 8.602e8, 7.215e8, 6.117e8, 4.518e8, 3.431e8, 2.665e8, 2.109e8],
           v=[.940, 3.038, 5.250, 7.575, 11.239, 17.675, 24.351, 31.126, 37.889, 44.572, 51.130, 57.504, 63.674, 69.642, 75.368, 86.122, 95.852, 104.635, 112.465],
           oltre=[[125, .603], [150, .390], [175, .267], [200, .191], [225, .141], [250, .107], [275, .0823], [300, .0647]])


def scarica(nome, versione, scelta, dove):
    d = json.load(urllib.request.urlopen('https://pypi.org/pypi/%s/%s/json' % (nome, versione), timeout=60))
    f = [u for u in d['urls'] if scelta(u['filename'])]
    if not f:
        sys.exit('nessun file adatto per %s %s' % (nome, versione))
    b = urllib.request.urlopen(f[0]['url'], timeout=300).read()
    if hashlib.sha256(b).hexdigest() != f[0]['digests']['sha256']:
        sys.exit('impronta sbagliata: ' + f[0]['filename'])
    if f[0]['filename'].endswith('.whl'):
        zipfile.ZipFile(io.BytesIO(b)).extractall(dove)
    else:
        tarfile.open(fileobj=io.BytesIO(b)).extractall(dove, filter='data')


def intero(x):
    return ctypes.byref(ctypes.c_int(int(x)))


def reale(x):
    return ctypes.byref(ctypes.c_double(float(x)))


def vettore(a):
    return a.ctypes.data_as(ctypes.POINTER(ctypes.c_double))


def carica(cartella):
    """libreria IRBEM, con le librerie del Fortran che la ruota porta con sé"""
    for nome in ('libquadmath', 'libgfortran'):
        for f in sorted(cartella.glob('spacepy.libs/%s-*' % nome)):
            ctypes.CDLL(str(f), mode=ctypes.RTLD_GLOBAL)
    return ctypes.CDLL(str(next(cartella.glob('spacepy/irbempy/libirbem*.so'))))


def mappa(testo):
    v = [int(r[i:i + 6]) for r in testo.split('\n') for i in range(1, len(r.rstrip()), 6)]      # formato Fortran 1X, 12I6
    h, m = v[:8], v[8:]
    if len(m) != h[7]:
        sys.exit('mappa AE-8/AP-8 letta male: %d numeri invece di %d' % (len(m), h[7]))
    while m and m[-1] == 0:
        m.pop()
    return dict(h=h, m=m)


class Interno(ctypes.Structure):
    _fields_ = [('G', ctypes.c_double * 256), ('n', ctypes.c_int)]


def campo(L, nome):
    """coefficienti di Schmidt g[n-1][m] e h[n-1][m-1], in nT: IRBEM li tiene senza norma e cambiati di segno"""
    L.initize_(); getattr(L, nome)()
    I = Interno.in_dll(L, 'intfield_'); G = np.array(I.G).reshape(16, 16).T; N = I.n - 1
    S = np.zeros((16, 16)); S[0, 0] = 1
    for n in range(1, N + 1):
        S[n, 0] = S[n - 1, 0] * (2 * n - 1) / n
        for m in range(1, n + 1):
            S[n, m] = S[n, m - 1] * math.sqrt((n - m + 1) * (2 if m == 1 else 1) / (n + m))
    return dict(N=N, g=[[round(-G[n, m] / S[n, m], 2) + 0 for m in range(n + 1)] for n in range(1, N + 1)],
                h=[[round(-G[m - 1, n] / S[n, m], 2) + 0 for m in range(1, n + 1)] for n in range(1, N + 1)])


def elettroni(L, nome, modello, anno, durata, energie):
    """flusso integrale omnidirezionale, /cm² s: medio e alto"""
    basso, medio, alto = [], [], []
    for k in range(0, len(energie), 25):
        pezzo = energie[k:k + 25]
        e = np.zeros((50, 2)); e[:len(pezzo), 0] = pezzo; o = [np.zeros(50) for _ in range(3)]
        getattr(L, nome)(intero(anno), intero(durata), intero(modello), intero(3), intero(len(pezzo)), vettore(e), *[vettore(v) for v in o])
        for lista, v in zip((basso, medio, alto), o):
            lista += [4 * math.pi * x if x > 0 else 0. for x in v[:len(pezzo)]]
    return medio, alto


# ---- SHIELDOSE-2: gli stessi passaggi del programma del NIST, energia per energia ----
def scof(X, Y):
    n = len(X); B = np.zeros(n); C = np.zeros(n); D = np.zeros(n); S = 0.
    for j in range(n - 1):
        D[j] = X[j + 1] - X[j]; R = (Y[j + 1] - Y[j]) / D[j]; C[j] = R - S; S = R
    S = R = 0.; C[0] = C[n - 1] = 0
    for j in range(1, n - 1):
        C[j] += R * C[j - 1]; B[j] = (X[j - 1] - X[j + 1]) * 2 - R * S; S = D[j]; R = S / B[j]
    for j in range(n - 2, 0, -1):
        C[j] = (D[j] * C[j + 1] - C[j]) / B[j]
    for j in range(n - 1):
        S = D[j]; R = C[j + 1] - C[j]; D[j] = R / S; C[j] = 3 * C[j]; B[j] = (Y[j + 1] - Y[j]) / S - (C[j] + R) * S
    return B, C, D


def lcof(X, Y):
    B = np.zeros(len(X)); B[:-1] = np.diff(Y) / np.diff(X)
    return B, np.zeros(len(X)), np.zeros(len(X))


def bspol(s, X, Y, c):
    k = len(X) - 2 if s >= X[-1] else 0 if s <= X[0] else int(np.searchsorted(X, s, side='right')) - 1
    q = s - X[k]
    return ((c[2][k] * q + c[1][k]) * q + c[0][k]) * q + Y[k]


class TabP(ctypes.Structure):
    _fields_ = [(n, ctypes.c_double * k) for n, k in (('EP', 133), ('RP', 133), ('TEPN', 30), ('FEPN', 30), ('TP', 49), ('ZRP', 51), ('DALP', 49 * 51), ('DRATP', 49 * 51))]


class TabE(ctypes.Structure):
    _fields_ = [(n, ctypes.c_double * k) for n, k in (('EE', 81), ('RE', 81), ('YE', 81), ('TE', 14), ('AR', 14), ('RS', 14), ('BS', 34), ('ZRE', 51), ('ZS', 37), ('ZB', 47),
                                                      ('DALE', 14 * 34), ('DALB', 14 * 37), ('DRATE', 14 * 51 * 2), ('DRATB', 14 * 47 * 2))]


class Dose:
    """dose in un mezzo spazio di alluminio, rad(Si) per particella/cm² di un flusso uguale da tutte le direzioni"""
    RADCON = 1.6021892e-8

    def __init__(s, L, rivelatore=3, attenua=2):
        tag = ctypes.create_string_buffer(81)
        L.protbas2_(intero(attenua), intero(rivelatore), tag, 81); p = TabP.in_dll(L, 'sd2protab_')
        L.elbrbas2_(intero(rivelatore), tag, 81); e = TabE.in_dll(L, 'sd2elbrtab_')
        A, ln = np.array, np.log
        s.EP, s.RP, s.TP, s.ZRP = ln(A(p.EP)), ln(A(p.RP)), ln(A(p.TP)), A(p.ZRP)
        s.DP, s.QP = ln(A(p.DALP).reshape(51, 49).T), A(p.DRATP).reshape(51, 49).T
        s.cR = scof(s.EP, s.RP); s.cD = [scof(s.TP, s.DP[:, l]) for l in range(51)]; s.cQ = [scof(s.TP, s.QP[:, l]) for l in range(51)]
        s.EE, s.RE, s.YE, s.TE, s.AR, s.RS, s.BS, s.ZRE, s.ZS, s.ZB = ln(A(e.EE)), ln(A(e.RE)), ln(A(e.YE)), ln(A(e.TE)), ln(A(e.AR)), ln(A(e.RS)), A(e.BS), A(e.ZRE), ln(A(e.ZS)), ln(A(e.ZB))
        s.T = [ln(A(e.DALE).reshape(34, 14).T), A(e.DRATE).reshape(2, 51, 14)[0].T, ln(A(e.DALB).reshape(37, 14).T), A(e.DRATB).reshape(2, 47, 14)[0].T]
        s.c = [[lcof(s.TE, t[:, l]) for l in range(t.shape[1])] for t in s.T]
        s.cE = scof(s.EE, s.RE), scof(s.EE, s.YE), scof(s.TE, s.AR), scof(s.TE, s.RS)

    def protoni(s, E, g):
        t = math.log(E); r = math.exp(bspol(t, s.EP, s.RP, s.cR)); d = np.zeros(51)
        for l in range(51):
            k = -1 if t >= s.TP[-1] else 0 if t <= s.TP[0] else None
            d[l] = s.DP[k, l] + math.log(s.QP[k, l]) if k is not None else bspol(t, s.TP, s.DP[:, l], s.cD[l]) + math.log(bspol(t, s.TP, s.QP[:, l], s.cQ[l]))
        c = scof(s.ZRP, d)
        return [math.exp(bspol(z / r, s.ZRP, d, c)) / r * E * s.RADCON / 4 if z / r < s.ZRP[-1] else 0. for z in g]

    def elettroni(s, E, g):
        t = math.log(E); re = math.exp(bspol(t, s.EE, s.RE, s.cE[0])); y = math.exp(bspol(t, s.EE, s.YE, s.cE[1])); ar = math.exp(bspol(t, s.TE, s.AR, s.cE[2])); rs = re * math.exp(bspol(t, s.TE, s.RS, s.cE[3]))
        def riga(k):
            T = s.T[k]
            return np.array([T[-1, l] if t >= s.TE[-1] else T[0, l] if t <= s.TE[0] else bspol(t, s.TE, T[:, l], s.c[k][l]) for l in range(T.shape[1])])
        d, q, b, w = riga(0), np.maximum(riga(1), 0), riga(2), np.maximum(riga(3), 0)
        cd, cq, cb, cw = scof(s.BS, d), scof(s.ZRE, q), lcof(s.ZS, b), lcof(s.ZB, w); el, fr = [], []
        for z in g:
            v = math.exp(bspol(z / rs, s.BS, d, cd)) * ar / rs if z / rs < s.BS[-1] else 0.
            el.append(v * (q[-1] if z / re >= s.ZRE[-1] else max(0., bspol(z / re, s.ZRE, q, cq))) * E * s.RADCON / 4)
            v = math.exp(bspol(math.log(z / re), s.ZS, b, cb)) * y / re; x = math.log(z)
            fr.append(v * (w[-1] if x >= s.ZB[-1] else max(0., bspol(x, s.ZB, w, cw))) * E * s.RADCON / 4)
        return el, fr


def log(x, base):
    """interi: 1000 volte il logaritmo naturale di x diviso la base; 0 vuol dire zero"""
    return max(1, round(1000 * math.log(x / base))) if x > base else 0


def prepara(cartella):
    if not list(cartella.glob('radbelt-0.1.8')):
        scarica('radbelt', '0.1.8', lambda n: n.endswith('.tar.gz'), cartella)
    if not list(cartella.glob('spacepy')):
        scarica('spacepy', '0.8.0', lambda n: n.endswith('.whl') and 'x86_64' in n and 'linux' in n and 'cp31%d' % sys.version_info[1] in n or n.endswith('.whl') and 'manylinux' in n and 'x86_64' in n, cartella)
    L = carica(cartella); aep8 = cartella / 'radbelt-0.1.8' / 'radbelt' / 'extern' / 'aep8'
    out = dict(fonti='AE-8 e AP-8: NASA NSSDC. Campi: Jensen e Cain 1960, GSFC 12/66. IGE-2006 e MEO-V2: ONERA e CNES, da IRBEM-LIB. ESP: ECSS-E-ST-10-04C. Dose: SHIELDOSE-2, NIST. Fatto da strumenti/radiazioni/prepara_dati.py')
    out['mappe'] = {n: mappa((aep8 / (n + '.asc')).read_text()) for n in ('ae8min', 'ae8max', 'ap8min', 'ap8max')}
    out['campi'] = dict(jc=campo(L, 'jensenandcain1960_'), gs=campo(L, 'gsfc1266_'))
    # anni del ciclo da −6 a +4 rispetto al minimo del 1996
    e = [x for x in EE if x <= 5.2] + [5.19]; anni = [elettroni(L, 'fly_in_ige1_', 3, y, 1, e) for y in range(1990, 2001)]
    out['ige'] = dict(E=e, m=[[log(x, .01) for x in a[0]] for a in anni], a=[[log(x, .01) for x in a[1]] for a in anni])
    e = [.28] + [x for x in EE if .29 < x < 2.2] + [2.23]; anni = [elettroni(L, 'fly_in_meo_gnss1_', 2, y, 1, e) for y in range(1990, 2001)]
    out['meo'] = dict(E=e, m=[[log(x, .01) for x in a[0]] for a in anni], a=[[log(x, .01) for x in a[1]] for a in anni])
    out['esp'] = ESP
    D = Dose(L); g = [z * .27 for z in Z]; el = [D.elettroni(E, g) for E in EE]
    out['dose'] = dict(z=Z, ep=EP, ee=EE, base=1e-16, p=[[log(x, 1e-16) for x in D.protoni(E, g)] for E in EP], e=[[log(x, 1e-16) for x in a] for a, b in el], b=[[log(x, 1e-16) for x in b] for a, b in el])
    return json.dumps(out, separators=(',', ':'), ensure_ascii=False) + '\n'


if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('--uscita', default=str(RADICE / 'data' / 'fasce.json')); a.add_argument('--cartella'); a.add_argument('--prova', action='store_true'); o = a.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        testo = prepara(pathlib.Path(o.cartella or tmp))
    if o.prova:
        uguale = pathlib.Path(o.uscita).read_text() == testo
        print('data/fasce.json: ' + ('uguale' if uguale else 'DIVERSO')); sys.exit(0 if uguale else 1)
    pathlib.Path(o.uscita).write_text(testo)
    print('%s: %d kB' % (o.uscita, len(testo) / 1000))

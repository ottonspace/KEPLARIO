#!/usr/bin/env python3
"""Prove di strumenti/aggiorna_traiettorie.py senza rete.   Uso: python3 strumenti/prove/prova_traiettorie.py

1. Decimazione con la cubica di Hermite su un'orbita kepleriana sintetica: tutti i campioni entro la tolleranza, e fuori dai campioni.
2. Impacchettamento base64 (Float64 little-endian) e ritorno.
3. Sorvolo su un'iperbole sintetica: quota e v∞ esatte; un'orbita legata non è un sorvolo.
4. Cattura: l'energia che diventa negativa e resta tale; istante e v∞ d'arrivo.
5. Partenza dalla Terra: v∞ e C3 da una fuga sintetica.
6. Passo base dalla scala di tempo dell'orbita; copertura letta dai messaggi di Horizons.
7. Una sonda intera con un "Horizons" finto: eventi, file valido, ricostruzione dei campioni.
8. Formato del file e dei controlli.
10. Date di arrivo nei punti L1/L2 (tabella LARR della pagina) per tutte le sonde di tipo L.
11. Dati impossibili: salti fra archi di dati, punti sotto la superficie o troppo veloci (togli_impossibili), su casi sintetici e sui
    file del sito; la regola del salto è la stessa nella pagina (rpSeams).
12. Fasi attorno al corpo che tiene in orbita la sonda: già in orbita lunare dal primo dato (Clementine), orbita lunare che esce dalla sfera
    d'influenza (CAPSTONE), orbite attorno alla Terra prima di partire (Mangalyaan, STEREO), accensioni e salti dei dati durante l'orbita (Cassini,
    Mangalyaan); poi la stessa regola su tutti i file del sito, e il modello di data/probes.json attorno allo stesso corpo del percorso.
"""
import json, math, pathlib, sys

SITO = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SITO / 'strumenti'))
import aggiorna_traiettorie as T
import aggiorna_sonde as S

MU_T, MU_M = S.GM['earth'], S.GM['mars']


# ---------------------------------------------------------------- orbite sintetiche
def stato_kepler(q, e, mu, t, i=0.3, O=0.7, w=1.1):
    """Stato (x, y, z, vx, vy, vz) in km e km/s dopo t secondi dal pericentro, orbita di pericentro q ed eccentricità e (ellisse o iperbole)."""
    if e < 1:
        a = q / (1 - e)
        n = math.sqrt(mu / a ** 3)
        E = S.kepler_e(n * t, e)
        r = a * (1 - e * math.cos(E))
        px, py = a * (math.cos(E) - e), a * math.sqrt(1 - e * e) * math.sin(E)
        k = math.sqrt(mu * a) / r
        vx, vy = -k * math.sin(E), k * math.sqrt(1 - e * e) * math.cos(E)
    else:
        a = q / (e - 1)
        n = math.sqrt(mu / a ** 3)
        H = S.kepler_h(n * t, e)
        px, py = a * (e - math.cosh(H)), a * math.sqrt(e * e - 1) * math.sinh(H)
        dH = n / (e * math.cosh(H) - 1)
        vx, vy = -a * math.sinh(H) * dH, a * math.sqrt(e * e - 1) * math.cosh(H) * dH
    p = S.ruota(px, py, i, O, w)
    v = S.ruota(vx, vy, i, O, w)
    return p + v


def righe_kepler(q, e, mu, t0, t1, passo_s, jd_p):
    """Righe (jd, stato) da t0 a t1 secondi dal pericentro, una ogni passo_s secondi; jd_p è l'istante del pericentro."""
    n = int((t1 - t0) / passo_s) + 1
    return [(jd_p + (t0 + k * passo_s) / 86400,) + stato_kepler(q, e, mu, t0 + k * passo_s) for k in range(n)]


def iperbole(rp, vinf, mu):
    e = 1 + rp * vinf * vinf / mu
    return rp, e


# ---------------------------------------------------------------- 1. decimazione
mu = MU_T
q, e = 8000.0, 0.6
righe = righe_kepler(q, e, mu, 0, 5 * 2 * math.pi * math.sqrt((q / (1 - e)) ** 3 / mu), 60, 2460000.5)
toll = [1.0] * len(righe)
tenuti = T.decima(righe, toll)
peggio, peggio_km = T.scarto_massimo(righe, tenuti, toll)
assert tenuti[0] == 0 and tenuti[-1] == len(righe) - 1
assert peggio <= 1.0 and len(tenuti) < len(righe) / 8, (peggio, len(tenuti), len(righe))
# fuori dai campioni: istanti a metà strada, confrontati con la soluzione esatta
peggio_fuori = 0.0
for a, b in zip(tenuti, tenuti[1:]):
    for k in range(a, b):
        t_mezzo = (righe[k][0] + righe[k + 1][0]) / 2
        esatto = stato_kepler(q, e, mu, (t_mezzo - 2460000.5) * 86400)
        h = T.hermite(righe[a], righe[b], t_mezzo)
        peggio_fuori = max(peggio_fuori, math.dist(h[:3], esatto[:3]))
assert peggio_fuori < 3.0, peggio_fuori
# con tolleranza più larga ne bastano meno; con una stretta di più
assert len(T.decima(righe, [50.0] * len(righe))) < len(tenuti) < len(T.decima(righe, [0.01] * len(righe)))
# il primo e l'ultimo punto restano anche con tolleranza enorme
assert T.decima(righe, [1e12] * len(righe)) == [0, len(righe) - 1]
print('1. Decimazione di Hermite: %d campioni -> %d punti, errore sui campioni %.2f km (tolleranza 1), fuori dai campioni %.2f km: ok' % (len(righe), len(tenuti), peggio_km, peggio_fuori))

# ---------------------------------------------------------------- 2. base64
pezzi = [righe[i] for i in tenuti]
assert T.scompatta(T.impacchetta(pezzi)) == pezzi                       # uguali bit per bit
assert len(T.impacchetta(pezzi)) == (len(pezzi) * 7 * 8 + 2) // 3 * 4
strano = [(2460000.5, -1.5e9, 3.25, 0.0, -29.78, 1e-12, 12345.678901234567)]
assert T.scompatta(T.impacchetta(strano)) == strano
import struct
assert struct.unpack('<d', __import__('base64').b64decode(T.impacchetta(strano))[:8])[0] == 2460000.5   # little-endian
print('2. Base64 di Float64 little-endian, andata e ritorno esatta: ok')

# ---------------------------------------------------------------- 3. sorvolo
JD_P = 2459000.0
for rp, vinf in [(RP := T.RAGGIO['earth'] + 559.0, 8.9), (6900.0, 3.0), (T.RAGGIO['jupiter'] + 280000.0, 11.0)]:
    corpo = 'jupiter' if rp > 1e5 else 'earth'
    q_, e_ = iperbole(rp, vinf, S.GM[corpo])
    tau = rp / math.sqrt(vinf ** 2 + 2 * S.GM[corpo] / rp)
    rel = righe_kepler(q_, e_, S.GM[corpo], -40 * tau, 40 * tau, tau / 3, JD_P)
    s = T.sorvolo(rel, corpo)
    assert abs(s['rp'] - rp) < 1e-4 * rp and abs(s['vinf'] - vinf) < 1e-6, (s, rp, vinf)
    assert abs(s['quota'] - (rp - T.RAGGIO[corpo])) < 1e-4 * rp
    assert abs(s['jd'] - JD_P) < 1e-3 / 86400 * tau + 1e-7, (s['jd'] - JD_P) * 86400
print('3a. Sorvolo su iperbole sintetica: quota e v∞ esatte (559 km sulla Terra con 8,9 km/s: v∞ %.6f)' % s['vinf'] if False else '3a. Sorvolo su iperbole sintetica: pericentro, quota, v∞ e istante esatti: ok')
# un'orbita legata non è un sorvolo (energia negativa), un'orbita che si allontana soltanto non ha minimo interno
q_, e_ = 8000.0, 0.5
legata = righe_kepler(q_, e_, MU_T, -20000, 20000, 60, JD_P)
assert T.sorvolo(legata, 'earth')['E'] < 0 and T.sorvolo(legata, 'earth')['vinf'] is None
q_, e_ = iperbole(7000.0, 4.0, MU_T)
solo_uscita = righe_kepler(q_, e_, MU_T, 100, 40000, 60, JD_P)
assert T.sorvolo(solo_uscita, 'earth') is None
print('3b. Orbita legata: energia negativa e nessuna v∞; solo uscita: nessun minimo interno: ok')

# ---------------------------------------------------------------- 4. cattura (con un "Horizons" finto)
class Finto:
    """Fa le veci di Orizzonte: stati calcolati al volo. La sonda arriva a Marte su un'iperbole e al pericentro si lega (ellisse)."""
    richieste = 0

    def __init__(self, jd_p, rp, vinf, e_dopo=0.9, moto_pianeta=(1.0e-3, 2.0e-3, 0.5e-3)):
        self.jd_p, self.rp, self.vinf, self.e_dopo = jd_p, rp, vinf, e_dopo
        self.q_i, self.e_i = iperbole(rp, vinf, MU_M)
        self.V = moto_pianeta                                # km/s, il pianeta si muove di moto uniforme
        self.cache = None

    def rel(self, t_jd):
        s = (t_jd - self.jd_p) * 86400
        return stato_kepler(self.q_i, self.e_i, MU_M, s) if s < 0 else stato_kepler(self.rp, self.e_dopo, MU_M, s)

    def pianeta(self, t_jd):
        s = (t_jd - 2460000.5) * 86400
        return (1.5e8 + self.V[0] * s, 1.0e8 + self.V[1] * s, 0.2e8 + self.V[2] * s) + self.V

    def serie(self, cmd, centro, a, b, passo):
        Finto.richieste += 1
        m0, m1 = T.minuto(a), T.minuto(b)
        righe = []
        for m in range(m0, m1 + 1, int(passo)):
            t = T.jd_da_minuto(m)
            r = self.rel(t)
            if centro in ('sun',):
                P = self.pianeta(t)
                r = tuple(r[i] + P[i] for i in range(6))
            righe.append((t,) + tuple(r))
        return 'Sonda finta', righe

    def lista(self, cmd, centro, minuti):
        return [self.serie(cmd, centro, T.jd_da_minuto(m), T.jd_da_minuto(m), 1)[1][0] for m in minuti]

    def copertura(self, cmd):
        return 'Sonda finta', self.jd_p - 20, self.jd_p + 20


t_p = T.jd_da_minuto(T.minuto(2460100.25))
finto = Finto(t_p, T.RAGGIO['mars'] + 300.0, 2.6)
el = T.Elaborazione(finto, '-74', 'sun', t_p - 20, t_p + 20, {}, log=lambda *a: None)
cat = el.cattura('mars')
assert cat is not None and abs(cat['jd'] - t_p) <= 1.5 / 1440, (cat, t_p)
ev = el.eventi[0]
assert ev['tipo'] == 'cattura' and ev['corpo'] == 'mars' and abs(ev['vinf_kms'] - 2.6) < 1e-3, ev
assert el.t_b == cat['jd'] and abs(cat['rp'] - (T.RAGGIO['mars'] + 300.0)) < 5.0
# una sonda che non si lega mai non ha cattura
sfuggente = Finto(t_p, T.RAGGIO['mars'] + 300.0, 2.6, e_dopo=1.5)
el2 = T.Elaborazione(sfuggente, '-74', 'sun', t_p - 20, t_p + 20, {}, log=lambda *a: None)
assert el2.cattura('mars') is None and not el2.eventi
# fuori dalla sfera d'influenza l'energia negativa non basta
rel = [(0.0 + k, 6e5, 0.0, 0.0, 0.1, 0.0, 0.0) for k in range(10)]
assert T.legata_da(rel, 'mars') is None
rel = [(0.0 + k, 1e4, 0.0, 0.0, 0.1, 0.0, 0.0) for k in range(10)]
assert T.legata_da(rel, 'mars') == 0
print('4. Cattura: energia che diventa negativa e resta tale, istante entro 1,5 minuti, v∞ d\'arrivo 2,600; nessuna cattura se resta iperbolica: ok')

# ---------------------------------------------------------------- 5. partenza
q_, e_ = iperbole(6700.0, 4.0, MU_T)
fuga = righe_kepler(q_, e_, MU_T, 0, 12 * 86400, 1800, JD_P)
pa = T.partenza_terra(fuga)
assert pa and abs(pa['vinf'] - 4.0) < 1e-6 and abs(pa['c3'] - 16.0) < 1e-5 and pa['n'] >= 5 and pa['incertezza'] < 1e-6, pa
assert T.partenza_terra(righe_kepler(8000.0, 0.5, MU_T, 0, 20000, 600, JD_P)) is None       # resta legata alla Terra: nessuna partenza
print('5. Partenza dalla Terra: v∞ %.6f km/s, C3 %.5f km²/s² (attesi 4 e 16), %d campioni fra 1 e 3 sfere: ok' % (pa['vinf'], pa['c3'], pa['n']))

# ---------------------------------------------------------------- 6. passo base e copertura
mu_sole = S.GM['sun']
cerchio = [(2460000.5 + 5 * k,) + stato_kepler(1.5e8, 0.0, mu_sole, 5 * 86400 * k, i=0.0, O=0.0, w=0.0) for k in range(60)]
assert T.passo_base(cerchio, mu_sole) == 1440                                  # orbita a 1 UA: basta un giorno
q_, e_ = 0.05 * 1.496e8, 0.9
vicino = [(2460000.5 + 7 * k,) + stato_kepler(q_, e_, mu_sole, 7 * 86400 * k) for k in range(120)]
p_vicino = T.passo_base(vicino, mu_sole, quantile=0)
assert 30 <= p_vicino <= 120, p_vicino                                         # pericentro a 0,05 UA: ore, non giorni
assert T.passo_base(vicino, mu_sole) >= p_vicino                               # la mediana è meno severa del minimo; il resto lo fa raffina()
# stima dell'errore fra campioni: coincide con l'errore vero di una cubica su campioni quattro volte più radi
fitto = righe_kepler(8000.0, 0.6, MU_T, 0, 20000, 120, 2460000.5)
radi = fitto[::4]
stima = T.stima_griglia(radi)
vero = {k: max(math.dist(T.hermite(radi[k - 1], radi[k], fitto[4 * (k - 1) + j][0])[:3], fitto[4 * (k - 1) + j][1:4]) for j in (1, 2, 3)) for k in range(1, len(radi))}
k_peggio = max(stima, key=stima.get)
assert 0.3 < stima[k_peggio] / max(vero[k_peggio], vero.get(k_peggio + 1, 0)) < 3.0, (stima[k_peggio], vero[k_peggio])
assert T.limita_righe(1, 100) <= 1440 and 100 * 1440 / T.limita_righe(1, 100) <= T.RIGHE_MAX
assert T.limita_righe(60, 10) == 60


class FintoTesto(T.Orizzonte):
    def __init__(self, risposte):
        super().__init__(None, 0)
        self.risposte = list(risposte)

    def testo(self, *a, **k):
        return self.risposte.pop(0)


tab = ('Target body name: Sonda di prova (-99)    {source: x}\n$$SOE\n'
       '2460000.500000000, A.D. 2023-Feb-25 00:00:00.0000, 1.0E+08, 2.0E+08, 3.0E+07, 1.0E+00, 2.0E+00, 3.0E-01,\n'
       '2460000.501388889, A.D. 2023-Feb-25 00:02:00.0000, 1.0E+08, 2.0E+08, 3.0E+07, 1.0E+00, 2.0E+00, 3.0E-01,\n$$EOE\n')
fh = FintoTesto(['No ephemeris for target "Sonda di prova" prior to A.D. 2005-AUG-12 12:42:30.0000 TDB',
                 'No ephemeris for target "Sonda di prova" after A.D. 2027-JAN-18 14:20:00.0000 TDB', tab])
nome, primo, ultimo = fh.copertura('-99')
assert nome.startswith('Sonda di prova') and abs(primo - (S.jd_di(2005, 8, 12, 12 + 44 / 60))) < 1 / 1440 + 1e-9, (primo, S.testo_data(primo))
assert abs(ultimo - (S.jd_di(2027, 1, 18, 14 + 18 / 60))) < 1 / 1440 + 1e-9, S.testo_data(ultimo)
print('6. Passo base (1 UA: 1 giorno; pericentro a 0,05 UA: %d min) e copertura letta dai messaggi di Horizons: ok' % p_vicino)

# ---------------------------------------------------------------- 7. una sonda intera con un Horizons finto
class FintoSonda(Finto):
    """Sorvolo della Terra e poi cattura attorno a Marte, in un'unica sonda; il Sole fa da centro."""
    def __init__(self):
        self.t_terra = T.jd_da_minuto(T.minuto(2460300.0))
        self.t_marte = T.jd_da_minuto(T.minuto(2460500.0))
        self.q_t, self.e_t = iperbole(T.RAGGIO['earth'] + 559.0, 9.0, MU_T)
        self.q_m, self.e_m = iperbole(T.RAGGIO['mars'] + 300.0, 2.6, MU_M)
        self.richieste = 0
        self.log = []

    @staticmethod
    def lineare(t, base, v):
        s = (t - 2460000.5) * 86400
        return tuple(base[i] + v[i] * s for i in range(3)) + tuple(v)

    def corpo(self, nome, t):
        if nome == 'earth':
            return self.lineare(t, (1.4e8, 3.0e7, 1.0e7), (-5.0, 28.0, 3.0))
        if nome == 'mars':
            return self.lineare(t, (2.0e8, -9.0e7, -3.0e7), (8.0, 20.0, 1.0))
        if nome == 'moon':
            return (4.0e5, 0.0, 0.0, 0.0, 1.0, 0.0)           # la Luna è lontana: nessun sorvolo
        return (0, 0, 0, 0, 0, 0)

    def sonda_sole(self, t):
        # in volo fra i due corpi: Terra prima, Marte dopo; la posizione è quella del corpo vicino più lo stato relativo iperbolico
        if t < (self.t_terra + self.t_marte) / 2:
            P, rel = self.corpo('earth', t), stato_kepler(self.q_t, self.e_t, MU_T, (t - self.t_terra) * 86400)
        else:
            s = (t - self.t_marte) * 86400
            P = self.corpo('mars', t)
            rel = stato_kepler(self.q_m, self.e_m if s < 0 else 0.9, MU_M, s)      # la frenata cambia la velocità, non la quota del pericentro
        return tuple(P[i] + rel[i] for i in range(6))

    def serie(self, cmd, centro, a, b, passo):
        self.richieste += 1
        out = []
        for m in range(T.minuto(a), T.minuto(b) + 1, int(passo)):
            t = T.jd_da_minuto(m)
            if centro == 'sun':
                st = self.sonda_sole(t)
            else:
                st = tuple(self.sonda_sole(t)[i] - self.corpo(centro, t)[i] for i in range(6))
            out.append((t,) + st)
        return 'Sonda finta', out

    def copertura(self, cmd):
        return 'Sonda finta (-99)', self.t_terra - 60, self.t_marte + 40


class SoleFinto(FintoSonda):
    pass


fh = FintoSonda()
tabelle = {}
t_ini, t_fin = fh.t_terra - 60, fh.t_marte + 40
for corpo in ('earth', 'mars'):
    righe_t = [(T.jd_da_minuto(m),) + fh.corpo(corpo, T.jd_da_minuto(m)) for m in range(T.minuto(t_ini) - 7200, T.minuto(t_fin) + 7200, 1440)]
    tabelle[corpo] = (righe_t, [r[0] for r in righe_t])
el = T.Elaborazione(fh, '-99', 'sun', t_ini, t_fin, tabelle, log=lambda *a: None)
cat = el.cattura('mars')
assert cat and abs(cat['jd'] - fh.t_marte) < 1.5 / 1440
base = fh.serie('-99', 'sun', el.t_a, el.t_b, 1440)[1]
el.avvicinamento_cattura('mars', cat['rp'], cat['vp'])
el.cerca_sorvoli(base)
righe_f, toll_f = el.assembla(base, 1)
tenuti_f = T.decima(righe_f, toll_f)
peggio, _ = T.scarto_massimo(righe_f, tenuti_f, toll_f)
assert peggio <= 1.0
voli = [x for x in el.eventi if x['tipo'] == 'sorvolo']
assert len(voli) == 1 and voli[0]['corpo'] == 'earth', el.eventi
v = voli[0]
assert abs(v['quota_km'] - 559.0) < 0.5 and abs(v['vinf_kms'] - 9.0) < 1e-3 and abs(v['jd'] - fh.t_terra) < 2 / 1440, v
assert any(x['tipo'] == 'cattura' for x in el.eventi) and righe_f[-1][0] == cat['jd']
# vicino a Terra e Marte i punti sono molto più fitti che in mezzo: la tolleranza segue la distanza dal pianeta
punti_f = [righe_f[i] for i in tenuti_f]
vicino_t = sum(1 for r in punti_f if abs(r[0] - fh.t_terra) < 0.5)
lontano = sum(1 for r in punti_f if 40 < abs(r[0] - fh.t_terra) < 90)
assert vicino_t >= 10 and lontano <= 6, (vicino_t, lontano)
# fasi attorno ai corpi: una per il sorvolo della Terra e una per la cattura a Marte, dentro la copertura della fase principale
bersagli = [(x['corpo'], x['jd'], x['dist_km'], math.sqrt(x['vinf_kms'] ** 2 + 2 * T.GM[x['corpo']] / x['dist_km']), 'sorvolo') for x in voli]
bersagli.append(('mars', cat['jd'], cat['rp'], cat['vp'], 'cattura'))
fasi_c = T.costruisci_fasi_corpo(fh, '-99', bersagli, punti_f[0][0], punti_f[-1][0], log=lambda *a: None)
fasi_d = T.decima_fasi(fasi_c, 1)
assert [x['corpo'] for x in fasi_d] == ['earth', 'mars'], [x['corpo'] for x in fasi_d]
for x in fasi_d:
    assert punti_f[0][0] <= x['punti'][0][0] < x['punti'][-1][0] <= punti_f[-1][0]                    # dentro la copertura principale
    assert x['griglia'] <= 1.0 and len(x['punti']) < len(x['righe']) / 3                                # la griglia basta e la decimazione serve
terra_f, marte_f = fasi_d
d_terra = T.pericentro_fase(terra_f['punti'], v['jd'])
assert abs(d_terra - v['dist_km']) < 0.5 and abs(d_terra - (T.RAGGIO['earth'] + 559.0)) < 0.5, (d_terra, v['dist_km'])      # pericentro esatto
assert abs(marte_f['punti'][-1][0] - cat['jd']) < 1e-9 and marte_f['confronti'][0][3] == 'cattura'                         # la cattura chiude la fase
assert (terra_f['punti'][-1][0] - terra_f['punti'][0][0]) * 86400 * 9.0 < 2 * 0.3 * T.SFERA['earth'] * 1.2             # entro il 30 % della sfera d'influenza
for x, centro_f in ((terra_f, 'earth'), (marte_f, 'mars')):                                                          # fra i punti tenuti la cubica resta vicina al vero
    scarto = 0.0
    for k in range(60):
        t = x['punti'][0][0] + (x['punti'][-1][0] - x['punti'][0][0]) * (k + 0.37) / 60
        i = max(0, min(len(x['punti']) - 2, max(j for j, p in enumerate(x['punti']) if p[0] <= t)))
        veri = fh.serie('-99', centro_f, t, t + 1 / 1440, 1)[1][0]
        scarto = max(scarto, math.dist(T.hermite(x['punti'][i], x['punti'][i + 1], veri[0])[0:3], veri[1:4]))
    assert scarto < 3.0, (centro_f, scarto)
# unione delle finestre dello stesso corpo, finestre che non si toccano restano separate
uni = T.unisci_finestre([dict(corpo='earth', da=10.0, a=12.0, eventi=[(11.0, 7e3, 12.0, 'sorvolo')]), dict(corpo='moon', da=10.5, a=11.0, eventi=[(10.7, 3e3, 1.0, 'sorvolo')]),
                         dict(corpo='earth', da=11.5, a=13.0, eventi=[(12.0, 8e3, 12.0, 'sorvolo')]), dict(corpo='earth', da=20.0, a=21.0, eventi=[(20.5, 7e3, 12.0, 'sorvolo')])])
assert [(u['corpo'], u['da'], u['a'], len(u['eventi'])) for u in uni] == [('earth', 10.0, 13.0, 2), ('moon', 10.5, 11.0, 1), ('earth', 20.0, 21.0, 1)], uni
# ricostruzione dalla forma impacchettata: ogni campione scaricato è riprodotto
doc = T.costruisci_documento('PROVA', 'Sonda finta (-99)', '-99', 'sun', punti_f, el.eventi + [dict(tipo='inizio', jd=righe_f[0][0])], None,
                             __import__('datetime').datetime(2026, 12, 4, 5, 0, 0), fasi_d)
assert T.controlla_documento(doc) == [], T.controlla_documento(doc)
ric = T.scompatta(doc['fasi'][0]['dati'])
peggio_rapporto = 0.0
for k, r in enumerate(righe_f):
    j = max(0, min(len(ric) - 2, [x[0] for x in ric].index(max(x[0] for x in ric if x[0] <= r[0] + 1e-12)) if r[0] <= ric[-1][0] else len(ric) - 2))
    h = T.hermite(ric[j], ric[j + 1], r[0])
    peggio_rapporto = max(peggio_rapporto, math.dist(h[:3], r[1:4]) / toll_f[k])
assert peggio_rapporto <= 1.0 + 1e-9, peggio_rapporto
print('7. Sonda intera con Horizons finto: sorvolo della Terra (quota 559,0 km, v∞ 9,000), cattura a Marte, %d campioni -> %d punti, ricostruzione entro la tolleranza: ok' % (len(righe_f), len(punti_f)))
print('7b. Fasi attorno ai corpi: Terra %d punti (pericentro %.3f km contro %.3f dell\'evento), Marte %d punti fino alla cattura; dentro la copertura principale, finestre unite correttamente: ok'
      % (len(terra_f['punti']), d_terra, v['dist_km'], len(marte_f['punti'])))

# la stessa sonda attraverso elabora, cioè per la strada che fanno le sonde vere: stessi eventi e una fase per il Sole, una per la Terra e una per Marte
doc_e, riep_e = T.elabora(FintoSonda(), dict(id='PROVA', cmd='-99', nome='Sonda finta', tipo='fit', c='mars', scoperta=True),
                          __import__('datetime').datetime(2026, 12, 4, 5, 0, 0), tabelle, log=lambda *a: None)
assert T.controlla_documento(doc_e) == [], T.controlla_documento(doc_e)
assert [x['centro'] for x in doc_e['fasi']] == ['sun', 'earth', 'mars'] and [x['tipo'] for x in doc_e['eventi']] == ['inizio', 'sorvolo', 'cattura'], doc_e['eventi']
# se il file supera comunque la dimensione obiettivo (TESS, dieci anni di orbite), le fasi attorno ai corpi non si allargano: il pericentro deve tornare
kb_max, T.KB_SONDA_MAX = T.KB_SONDA_MAX, 1
try:
    doc_g, riep_g = T.elabora(FintoSonda(), dict(id='PROVA', cmd='-99', nome='Sonda finta', tipo='fit', c='mars', scoperta=True),
                              __import__('datetime').datetime(2026, 12, 4, 5, 0, 0), tabelle, log=lambda *a: None)
finally:
    T.KB_SONDA_MAX = kb_max
assert riep_g['fattore_fasi'] == 1 and doc_g['fasi'] == doc_e['fasi'] and T.controlla_documento(doc_g) == []
print('7c. La stessa sonda attraverso elabora: %d punti attorno al Sole, %d alla Terra, %d a Marte, file valido anche oltre la dimensione obiettivo: ok'
      % tuple(x['n'] for x in doc_e['fasi']))

# ---------------------------------------------------------------- 8. formato e controlli
assert list(doc) == ['versione', 'id', 'nome', 'cmd', 'generato', 'fonte', 'terna', 'tempi', 'fasi', 'eventi', 'partenza', 'oggi']
assert doc['nome'] == 'Sonda finta' and doc['fonte'] == 'JPL Horizons' and doc['terna'] == 'ICRF' and doc['tempi'] == 'TDB'
assert doc['generato'] == '2026-12-04T05:00:00Z' and doc['partenza'] is None
f0 = doc['fasi'][0]
assert list(f0) == ['centro', 'da', 'a', 'n', 'dati'] and f0['centro'] == 'sun' and f0['n'] == len(punti_f)
assert [e['jd'] for e in doc['eventi']] == sorted(e['jd'] for e in doc['eventi'])
for e in doc['eventi']:
    assert e['tipo'] in ('inizio', 'sorvolo', 'cattura')
    if e['tipo'] == 'sorvolo':
        assert {'corpo', 'jd', 'quota_km', 'vinf_kms'} <= set(e)
testo = json.dumps(doc, separators=(',', ':'))
assert json.loads(testo) == doc and '\n' not in testo
doc_p = dict(doc, partenza={'jd': f0['da'], 'vinf_kms': 4.0, 'c3_km2s2': 16.0, 'incertezza_kms': 0.01})
assert T.controlla_documento(doc_p) == []
import copy
def guasto(f):
    d = copy.deepcopy(doc)
    f(d)
    return T.controlla_documento(d)
assert guasto(lambda d: d.update(versione=2))
assert guasto(lambda d: d['fasi'][0].update(n=d['fasi'][0]['n'] + 1))
assert guasto(lambda d: d['fasi'][0].update(da=d['fasi'][0]['da'] + 1))
assert guasto(lambda d: d['eventi'].append(dict(tipo='sorvolo', corpo='earth', jd=f0['da'] - 5, quota_km=500.0, vinf_kms=5.0)))
assert guasto(lambda d: d['eventi'].append(dict(tipo='sorvolo', corpo='earth', jd=f0['da'] + 1, quota_km=-6000.0, vinf_kms=5.0)))   # sotto la superficie
assert guasto(lambda d: d['eventi'].append(dict(tipo='sorvolo', corpo='terra', jd=f0['da'] + 1, quota_km=500.0, vinf_kms=5.0)))
assert guasto(lambda d: d['fasi'][0].update(dati=T.impacchetta(list(reversed(T.scompatta(d['fasi'][0]['dati'])))) ))     # tempi non crescenti
assert guasto(lambda d: d.update(partenza={'jd': 1.0, 'vinf_kms': 4.0, 'c3_km2s2': 99.0}))
assert guasto(lambda d: d.pop('fasi'))
# fasi attorno ai corpi: formato e controlli
assert [x['centro'] for x in doc['fasi']] == ['sun', 'earth', 'mars'] and all(list(x) == ['centro', 'da', 'a', 'n', 'dati'] for x in doc['fasi'])
assert doc['fasi'][1]['da'] >= f0['da'] and doc['fasi'][2]['a'] <= f0['a'] + 1e-9
assert guasto(lambda d: d['fasi'].pop(1))                                                                  # sorvolo senza la sua fase
assert guasto(lambda d: d['fasi'].pop(2))                                                                  # cattura senza la sua fase
assert guasto(lambda d: d['fasi'][1].update(centro='sun'))                                                 # una fase attorno al Sole non è una fase di corpo
assert guasto(lambda d: d['fasi'][1].update(centro='venus'))                                               # il corpo non è quello dell'evento
assert guasto(lambda d: [e.update(dist_km=e['dist_km'] + 200.0) for e in d['eventi'] if e['tipo'] == 'sorvolo'])      # distanza minima diversa da quella della fase
assert guasto(lambda d: d['fasi'][1].update(da=f0['da'] - 5.0))                                           # fuori dalla copertura principale (e da/a non coincidono)
assert [e for e in doc['eventi'] if e['tipo'] == 'sorvolo'][0]['dist_km'] > T.RAGGIO['earth']
print('8. Formato del file (contratto versione 1) e controlli: ok')

# ---------------------------------------------------------------- 9. resilienza riprendi(), copertura per sonda e L1/L2 multi-anno
import datetime, io, tempfile, urllib.error, urllib.request
with tempfile.TemporaryDirectory() as tmp:
    cart = pathlib.Path(tmp)
    # 9a. riprendi() non interrompe il ciclo quando una sonda nuova dà 404
    doc_b = copy.deepcopy(doc)
    doc_b['id'] = 'BBB'
    doc_b['generato'] = '2026-12-08T00:00:00Z'
    class _Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False
    chiamate = []
    def _fake_open(req, timeout=90):
        u = req.full_url if hasattr(req, 'full_url') else str(req)
        chiamate.append(u)
        if u.endswith('indice.json'):
            return _Resp(b'{"versione":1,"sonde":{"BBB":{}}}')
        if u.endswith('AAA.json'):
            raise urllib.error.HTTPError(u, 404, 'Not Found', {}, None)
        if u.endswith('BBB.json'):
            return _Resp(json.dumps(doc_b).encode('utf-8'))
        raise urllib.error.HTTPError(u, 404, 'Not Found', {}, None)
    orig_open = urllib.request.urlopen
    try:
        urllib.request.urlopen = _fake_open
        T.riprendi('https://example.invalid', cart, ['AAA', 'BBB'])
    finally:
        urllib.request.urlopen = orig_open
    assert any(u.endswith('BBB.json') for u in chiamate), 'riprendi ha interrotto il ciclo dopo il 404 su AAA'
    assert (cart / 'BBB.json').exists(), 'BBB.json non scaricato dopo il 404 su AAA'

    # 9b. --solo-ripresa tiene i file del sito in linea e non chiede nulla a Horizons
    doc_r, chiesti = dict(copy.deepcopy(doc), id='LRO', generato='2026-12-08T00:00:00Z'), []
    def _fake_sito(req, timeout=90):
        chiesti.append(req.full_url)
        return _Resp(b'{"versione":1,"sonde":{}}' if req.full_url.endswith('indice.json') else json.dumps(doc_r).encode('utf-8'))
    try:
        urllib.request.urlopen = _fake_sito
        uscita = T.main(['--solo-ripresa', '--in-linea', 'https://example.invalid', '--cartella', str(cart / 'ripresa'), '--solo', 'LRO'])
    finally:
        urllib.request.urlopen = orig_open
    assert uscita == 0 and json.loads((cart / 'ripresa' / 'LRO.json').read_text(encoding='utf-8')) == doc_r, 'ripresa dal sito in linea'
    assert 'LRO' in json.loads((cart / 'ripresa' / 'indice.json').read_text(encoding='utf-8'))['sonde'] and all('example.invalid' in u for u in chiesti), chiesti

    # 9c. un file fatto a missione finita non si rifà; una sonda che gira attorno alla Terra per anni non ha un file (il suo percorso sarebbe un
    # groviglio); quelle di SENZA_FILE non si chiedono nemmeno; l'indice si riscrive anche se Horizons non risponde, perché i file possono venire
    # dal sito in linea
    class _Horizons:
        richieste, scadenza, guasto = 0, None, False
        def __init__(self, *a): self.chieste = []; _Horizons.ultimo = self
        def copertura(self, cmd):
            self.chieste.append(cmd)
            if self.guasto: raise RuntimeError('Horizons non risponde')
            return 'Sonda (spacecraft)', 2458227.0, 2461930.0
    finite = cart / 'finite'; finite.mkdir()
    doc_f = dict(copy.deepcopy(doc), id='FINITA', generato='2020-01-01T00:00:00Z')
    (finite / 'FINITA.json').write_text(json.dumps(doc_f), encoding='utf-8')
    orig_hz, orig_sonde = T.Orizzonte, T.S.SONDE
    try:
        T.Orizzonte, T.S.SONDE = _Horizons, [dict(id='FINITA', cmd='-1', tipo='kep', nome='Sonda', fine='2009-06-29'), dict(id='GIRA', cmd='-2', tipo='kep', nome='Sonda', c='earth'), dict(id='CH1', cmd='-3', tipo='kep', nome='Sonda')]
        for _Horizons.guasto in (False, True):
            (finite / 'indice.json').unlink(missing_ok=True)
            assert T.main(['--cartella', str(finite)]) == 0 and _Horizons.ultimo.chieste == ['-2'], _Horizons.ultimo.chieste
            assert list(json.loads((finite / 'indice.json').read_text(encoding='utf-8'))['sonde']) == ['FINITA'] and not (finite / 'GIRA.json').exists()
    finally:
        T.Orizzonte, T.S.SONDE = orig_hz, orig_sonde
    assert json.loads((finite / 'FINITA.json').read_text(encoding='utf-8')) == doc_f, 'il file della missione finita è cambiato'

    # 9d. documento con due fasi non sovrapposte su centro='earth' (sonde L1/L2 longeve)
    r_l1 = [[2450000.0 + k * 5.0, 1.5e6, 2e5 * math.sin(k * 0.2), 1e5 * math.cos(k * 0.2), 0.1, 0.2, 0.05] for k in range(20)]
    r_l2 = [[2460500.0 + k * 5.0, 1.5e6, 2e5 * math.sin(k * 0.2), 1e5 * math.cos(k * 0.2), 0.1, 0.2, 0.05] for k in range(20)]
    doc_l = T.costruisci_documento('SOHO', 'SOHO', '-21', 'earth', r_l1, [{'tipo': 'inizio', 'jd': r_l1[0][0]}], None,
                                   datetime.datetime(2026, 12, 8, tzinfo=datetime.timezone.utc), (), [r_l2])
    assert T.controlla_documento(doc_l) == [], T.controlla_documento(doc_l)
    (cart / 'SOHO.json').write_text(json.dumps(doc_l), encoding='utf-8')
    ind = T.scrivi_indice(cart, datetime.datetime(2026, 12, 8, tzinfo=datetime.timezone.utc))
    assert abs(ind['SOHO']['a'] - r_l2[-1][0]) < 1e-9, ind['SOHO']
    # due fasi sovrapposte sullo stesso centro devono continuare a fallire
    r_bad = [[2450010.0 + k * 5.0, 1.5e6, 0.0, 0.0, 0.0, 0.1, 0.0] for k in range(5)]
    doc_bad = T.costruisci_documento('SOHO', 'SOHO', '-21', 'earth', r_l1, [{'tipo': 'inizio', 'jd': r_l1[0][0]}], None,
                                     datetime.datetime(2026, 12, 8, tzinfo=datetime.timezone.utc), (), [r_bad])
    assert T.controlla_documento(doc_bad), 'fasi sovrapposte sullo stesso centro devono fallire'
print('9. Resilienza riprendi(), copertura L1/L2 multi-fase e controlli indice: ok')
# 10. Arrivo nei punti L1/L2: ogni sonda di tipo L dell'elenco fisso e di sonde_schede.json ha la data d'inserimento in orbita nella
#     tabella LARR della pagina (la linea verde finisce lì e comincia l'orbita viola); ogni data è nel formato atteso e dopo il lancio.
if True:
    import re
    pagina = (SITO / 'sorgente' / 'pagina-sorgente.html').read_text(encoding='utf-8')
    m = re.search(r'const LARR=\{(.*?)\};', pagina, re.S)
    assert m, 'tabella LARR non trovata nella pagina'
    larr = dict(re.findall(r"([A-Z0-9]+):'([0-9T:-]+)'", m.group(1)))
    formato = re.compile(r'^\d{4}-\d{2}(-\d{2}(T\d{2}:\d{2}(:\d{2})?)?)?$')
    for k, v in larr.items():
        assert formato.match(v), 'data LARR non valida per %s: %s' % (k, v)
    m_no = re.search(r'const LARR_NO=\{(.*?)\};', pagina, re.S)
    senza = set(re.findall(r"([A-Z0-9]+):\[", m_no.group(1))) if m_no else set()
    fisse_l = [x['id'] for x in S.SONDE_FISSE if x['tipo'] == 'L']
    mancano = [k for k in fisse_l if k not in larr and k not in senza]
    assert not mancano, 'sonde L1/L2 senza data di arrivo in LARR: %s' % mancano
    schede = json.loads((SITO / 'strumenti' / 'sonde_schede.json').read_text(encoding='utf-8'))
    for cmd in ('-211', '-43', '-231', '-171'):         # Roman, IMAP, SWFO-L1, Carruthers: le sonde L scoperte da sole
        assert schede[cmd]['id'] in larr, 'manca la data di arrivo di %s' % schede[cmd]['id']
    assert larr['ROMAN'] == '2026-12-08' and larr['JWST'] == '2022-01-24T19:04:57', 'Roman e JWST: date ufficiali'
    assert {'GAIA', 'PLANCK', 'WMAP', 'GENESIS', 'LPF'} <= set(larr) and senza == {'HERSCHEL'}, 'sonde storiche in L1/L2: %s %s' % (sorted(larr), senza)
print('10. Date di arrivo nei punti L1/L2 (tabella LARR della pagina): ok')

# 11. Dati che non sono un moto possibile. Un arco circolare a 400 000 km (0,998 km/s) campionato ogni 10 minuti; un salto di 5000 km
#     fra due archi; tre punti a caso in mezzo (velocità di 100 km/s, come Wind l'11-12 novembre 1994); un punto sotto la superficie.
if True:
    R0, W0 = 4.0e5, math.sqrt(MU_T / 4.0e5) / 4.0e5
    def arco(t, dx=0.0):
        a = W0 * t * 86400
        return [t, R0 * math.cos(a) + dx, R0 * math.sin(a), 0.0, -R0 * W0 * math.sin(a), R0 * W0 * math.cos(a), 0.0]
    pulite = [arco(k / 144) for k in range(40)]
    assert not any(T.salto_nei_dati(a, b) for a, b in zip(pulite, pulite[1:])), 'un arco liscio non ha salti'
    assert T.togli_impossibili(pulite, 'earth') == (pulite, 0)
    # un salto: i due capi restano (sono dati veri, ciascuno coerente con il suo arco), la pagina non li unisce
    salto = pulite[:20] + [arco(k / 144, 5000.0) for k in range(20, 40)]
    assert [T.salto_nei_dati(a, b) for a, b in zip(salto, salto[1:])].count(True) == 1
    assert T.togli_impossibili(salto, 'earth') == (salto, 0)
    # punti a caso fra i due archi: via; resta il salto fra l'ultimo buono e il primo buono
    rumore = salto[:20] + [[salto[19][0] + (j + 1) / 1440, 4.0e5 + 9000 * (-1) ** j, 3e4 * j, 0.0, 100.0, 0.0, 0.0] for j in range(3)] + salto[20:]
    via, n_via = T.togli_impossibili(rumore, 'earth')
    assert n_via == 3 and via == salto, n_via
    # un punto sotto la superficie della Terra
    sotto = pulite[:10] + [[pulite[9][0] + 1 / 2880, 3395.0, 0.0, 0.0, 0.0, 8.0, 0.0]] + pulite[10:]
    assert T.togli_impossibili(sotto, 'earth') == (pulite, 1)
    # lo stesso nelle fasi attorno ai corpi; una fase fatta solo di punti sotto la superficie non resta
    fase = dict(corpo='earth', da=sotto[0][0], a=sotto[-1][0], eventi=[], righe=sotto, toll=[1.0] * len(sotto), griglia=0.0)
    interno = [[k / 144, 3000.0 + k, 0.0, 0.0, 0.0, 8.0, 0.0] for k in range(5)]
    resta = T.decima_fasi([fase, dict(fase, righe=interno, toll=[1.0] * 5)], 1)
    assert len(resta) == 1 and len(resta[0]['punti']) >= 2 and not any(T.punto_impossibile(r, 'earth') for r in resta[0]['punti']), resta
    # attorno al Sole niente controllo della velocità (Juno a Giove va a 71 km/s rispetto al Sole)
    assert not T.punto_impossibile([0, 8.1e8, 0, 0, 71.0, 0, 0], 'sun') and T.punto_impossibile([0, 8.1e4, 0, 0, 71.0, 0, 0], 'earth')
    # i file del sito: nessun punto da togliere, nessun punto sotto la superficie; LPF comincia dopo i dati incoerenti del 3-14 dic 2015
    cartella = SITO / 'data' / 'traiettorie'
    n_file = n_salti = 0
    for f in sorted(cartella.glob('*.json')):
        if f.name == 'indice.json':
            continue
        doc = json.loads(f.read_text(encoding='utf-8'))
        for fase in doc['fasi']:
            righe = T.scompatta(fase['dati'])
            assert T.togli_impossibili(righe, fase['centro'])[1] == 0, '%s: punti impossibili nella fase attorno a %s' % (doc['id'], fase['centro'])
            assert min(T.norma(r[1:4]) for r in righe) >= T.RAGGIO[fase['centro']], '%s: punto sotto la superficie' % doc['id']
            n_salti += sum(T.salto_nei_dati(a, b) for a, b in zip(righe, righe[1:]))
        if doc['id'] == 'LPF':
            assert doc['fasi'][0]['da'] >= S.jd_di(*T.INIZIO_DATI['LPF']) - 1e-6, 'LPF: dati prima del 14 dic 2015'
        n_file += 1
    # la regola della pagina è la stessa
    pagina = (SITO / 'sorgente' / 'pagina-sorgente.html').read_text(encoding='utf-8')
    assert 'Math.hypot(d[b+1]-d[a+1],d[b+2]-d[a+2],d[b+3]-d[a+3])>2*v*dt+50' in pagina, 'regola del salto diversa nella pagina (rpSeams)'
print('11. Dati impossibili: salti lasciati aperti, punti isolati, sotto la superficie o troppo veloci tolti; %d file del sito puliti (%d salti fra archi di dati, non uniti nella pagina): ok' % (n_file, n_salti))

# 12. Ogni fase attorno al corpo che tiene in orbita la sonda.
import bisect, random
import aggiorna_pianeti as P
ADESSO = datetime.datetime(2026, 12, 4, 5, 0, 0)
MU_L = S.GM['moon']


class FintoLuna:
    """Una sonda vicino alla Luna: rel(t) è il suo stato rispetto alla Luna, che gira attorno alla Terra su un cerchio."""
    def __init__(self, t_ini, t_fin, rel):
        self.t_ini, self.t_fin, self.rel = t_ini, t_fin, rel

    @staticmethod
    def luna(t):
        return stato_kepler(384400.0, 0.0, MU_T, (t - 2460000.5) * 86400, i=0.1)

    def stato(self, cmd, centro, t):
        L = self.luna(t) if centro == 'earth' else (0.0,) * 6
        return L if cmd == '301' else tuple(a + b for a, b in zip(self.rel(t), L))

    def serie(self, cmd, centro, a, b, passo):
        return 'Sonda finta', self.lista(cmd, centro, range(T.minuto(a), T.minuto(b) + 1, int(passo)))

    def lista(self, cmd, centro, minuti):
        return [(T.jd_da_minuto(m),) + self.stato(cmd, centro, T.jd_da_minuto(m)) for m in minuti]

    def copertura(self, cmd):
        return 'Sonda finta (-99)', self.t_ini, self.t_fin


def scarto_peggiore(finto, fase, istanti=300):
    """Scarto fra la cubica della fase e il moto esatto, in unità della tolleranza (1 km o un decimillesimo della distanza), agli istanti dati o a caso."""
    caso, righe, peggio = random.Random(12), T.scompatta(fase['dati']), 0.0
    tempi = [r[0] for r in righe]
    for t in [caso.uniform(fase['da'], fase['a']) for _ in range(istanti)] if isinstance(istanti, int) else istanti:
        i = max(0, min(len(righe) - 2, bisect.bisect_right(tempi, t) - 1))
        vero = finto.stato('-99', fase['centro'], t)
        peggio = max(peggio, math.dist(T.hermite(righe[i], righe[i + 1], t)[:3], vero[:3]) / max(1.0, 1e-4 * T.norma(vero[:3])))
    return peggio


# 12a. già in orbita attorno alla Luna dal primo dato: una sola fase, attorno alla Luna, senza viaggio né partenza né cattura
t0 = T.jd_da_minuto(T.minuto(2460100.0))
finta = FintoLuna(t0, t0 + 6, lambda t: stato_kepler(2137.0, 0.55, MU_L, (t - t0) * 86400))
doc_l, riep_l = T.elabora(finta, dict(id='PROVA', cmd='-99', nome='Sonda finta', tipo='fit', c='moon', scoperta=True), ADESSO, {}, log=lambda *a: None)
assert T.controlla_documento(doc_l) == [] and [f['centro'] for f in doc_l['fasi']] == ['moon'] and doc_l['partenza'] is None, doc_l['fasi'][0]['centro']
assert [e['tipo'] for e in doc_l['eventi']] == ['inizio'] and (doc_l['fasi'][0]['da'], doc_l['fasi'][0]['a']) == (t0, T.jd_da_minuto(T.minuto(t0 + 6)))
q_l = scarto_peggiore(finta, doc_l['fasi'][0])
assert q_l < 1.0, q_l

# 12b. orbita lunare molto allungata (3 500 × 71 300 km, come CAPSTONE): a ogni giro esce dalla sfera d'influenza, ma resta legata. Con il raggio di
#      FINO_ALLA_FINE la cattura è al primo arrivo; senza, sarebbe all'ultimo rientro. Il file continua attorno alla Luna fino alla fine della missione
q_n, e_n = 3500.0, (71300.0 - 3500.0) / (71300.0 + 3500.0)
q_i, e_i = iperbole(q_n, 0.2, MU_L)
t_c = T.jd_da_minuto(T.minuto(T.FINE['CAPSTONE'] - 30))
finta = FintoLuna(t_c - 12, t_c + 30, lambda t: stato_kepler(q_i, e_i, MU_L, (t - t_c) * 86400) if t < t_c else stato_kepler(q_n, e_n, MU_L, (t - t_c) * 86400))
_, rel = finta.serie('-99', 'moon', t_c - 12, t_c + 30, 1440)
assert abs(rel[T.legata_da(rel, 'moon', T.FINO_ALLA_FINE['CAPSTONE'])][0] - t_c) <= 1 < rel[T.legata_da(rel, 'moon')][0] - t_c
doc_n, _ = T.elabora(finta, dict(id='CAPSTONE', cmd='-99', nome='Sonda finta', tipo='kep'), ADESSO, {}, log=lambda *a: None)
assert T.controlla_documento(doc_n) == [], T.controlla_documento(doc_n)
terra_n, luna_n, vicino_n = doc_n['fasi']
assert (terra_n['centro'], luna_n['centro'], vicino_n['centro']) == ('earth', 'moon', 'moon') and terra_n['a'] == luna_n['da'] and vicino_n['a'] <= terra_n['a']
assert abs(luna_n['da'] - t_c) < 2 / 1440 and luna_n['a'] == finta.t_fin and [e['tipo'] for e in doc_n['eventi']] == ['inizio', 'cattura'], doc_n['eventi']
q_n = scarto_peggiore(finta, luna_n)
assert q_n < 1.0, q_n
# un buco o una sovrapposizione fra due fasi di seguito non passano il controllo
righe_n = T.scompatta(luna_n['dati'])
for resto in (righe_n[2:], [(r[0] - 0.5,) + tuple(r[1:]) for r in righe_n]):
    d = copy.deepcopy(doc_n)
    d['fasi'] = [terra_n, dict(luna_n, da=resto[0][0], a=resto[-1][0], n=len(resto), dati=T.impacchetta(resto)), vicino_n]
    assert any('sovrapposta o fuori dal percorso' in x for x in T.controlla_documento(d)), T.controlla_documento(d)

# 12b-bis. in orbita per anni: un'accensione (50 m/s) fra due minuti interi e, due giorni dopo, un salto di 12 km dove finisce un arco di dati e ne comincia
#          un altro. La cubica deve stare nella tolleranza a ogni minuto, anche lì accanto, senza riempire il file di punti
t_acc, t_salto = t0 + 2.3 + 0.5 / 1440, t0 + 4.3 + 0.5 / 1440
s_acc = stato_kepler(2137.0, 0.55, MU_L, (t_acc - t0) * 86400)
el_acc = S.elementi(s_acc[:3], [x * (1 + 0.05 / T.norma(s_acc[3:])) for x in s_acc[3:]], MU_L)
giro_acc = el_acc['M'] / math.sqrt(MU_L / el_acc['a'] ** 3)


def con_accensione(t):
    if t < t_acc:
        return stato_kepler(2137.0, 0.55, MU_L, (t - t0) * 86400)
    s = (t - t_acc) * 86400 + giro_acc
    r = stato_kepler(el_acc['a'] * (1 - el_acc['e']), el_acc['e'], MU_L, s, el_acc['i'], el_acc['O'], el_acc['w'])
    return r if t < t_salto else stato_kepler(el_acc['a'] * (1 - el_acc['e']), el_acc['e'], MU_L, s + 12 / T.norma(r[3:]), el_acc['i'], el_acc['O'], el_acc['w'])


finta = FintoLuna(t0, t0 + 6, con_accensione)
fase_a = T.fase_in_orbita(finta, '-99', 'moon', t0, t0 + 6, log=lambda *a: None)
fase_a = dict(centro='moon', da=fase_a['punti'][0][0], a=fase_a['punti'][-1][0], dati=T.impacchetta(fase_a['punti']), n=len(fase_a['punti']))
q_a = scarto_peggiore(finta, fase_a, [T.jd_da_minuto(m) for m in range(T.minuto(t0), T.minuto(t0 + 6) + 1)])
assert q_a < 1.0 and fase_a['n'] < 1.3 * doc_l['fasi'][0]['n'], (q_a, fase_a['n'], doc_l['fasi'][0]['n'])
# l'elenco di istanti: fitto al pericentro, rado all'apocentro, dal primo all'ultimo minuto
_, radi = finta.serie('-99', 'moon', t0, t0 + 2, 60)
istanti = T.istanti_in_orbita(radi, 'moon')
passi = [(b - a, T.norma(finta.rel(T.jd_da_minuto(a))[:3])) for a, b in zip(istanti, istanti[1:-1])]
assert istanti[0] == T.minuto(t0) and istanti[-1] == T.minuto(t0 + 2) and istanti == sorted(set(istanti))
assert max(p for p, r in passi if r < 2300) <= 3 < 10 <= min(p for p, r in passi if r > 7000), passi[:40]
# la richiesta di un elenco: un file di testo con gli istanti uno per uno; se Horizons ne dà altri, errore
class Ascolta(T.Orizzonte):
    def scarica(self, chiave, rich):
        self.corpo = rich.data.decode('utf-8')
        chiesti = [float(x.strip("'")) for x in self.corpo.split('TLIST=')[1].split('!$$EOF')[0].split()]
        righe = ['%.9f, A.D. 2026-Jan-01 00:00:00.0000, 1.0, 2.0, 3.0, 0.1, 0.2, 0.3,' % (jd + self.sposta) for jd in chiesti]
        return 'API VERSION: 1.2\nAPI SOURCE: NASA/JPL Horizons API\nTarget body name: Sonda finta (-99)  {source: prova}\n$$SOE\n%s\n$$EOE\n' % '\n'.join(righe)
ascolta = Ascolta()
ascolta.sposta = 0.0
minuti = [T.minuto(t0), T.minuto(t0) + 7, T.minuto(t0) + 1500]
assert [T.minuto(r[0]) for r in ascolta.lista('-99', 'moon', minuti)] == minuti
assert "COMMAND='-99'" in ascolta.corpo and "CENTER='500@301'" in ascolta.corpo and 'name="format"' in ascolta.corpo and "TLIST_TYPE='JD'" in ascolta.corpo
ascolta.sposta = 1 / 1440
try:
    ascolta.lista('-99', 'moon', minuti)
    raise SystemExit('doveva accorgersi che gli istanti non sono quelli chiesti')
except RuntimeError:
    pass


# 12c. orbite attorno alla Terra e poi la partenza (STEREO, Mangalyaan): prima fase attorno alla Terra, seconda attorno al Sole, partenza al momento giusto
class FintoPartenza(FintoSonda):
    def __init__(self, dopo):
        self.t_via = T.jd_da_minuto(T.minuto(2460320.0))
        self.dopo = dopo

    def sonda_terra(self, t):
        s = (t - self.t_via) * 86400
        return stato_kepler(6700.0, 0.85, MU_T, s) if s < 0 else stato_kepler(*self.dopo, MU_T, s)

    def sonda_sole(self, t):
        return tuple(a + b for a, b in zip(self.corpo('earth', t), self.sonda_terra(t)))

    def copertura(self, cmd):
        return 'Sonda finta (-99)', self.t_via - 20, self.t_via + 90


finta = FintoPartenza(iperbole(6700.0, 3.0, MU_T))
finta.richieste = 0
doc_m, _ = T.elabora(finta, dict(id='STA', cmd='-99', nome='Sonda finta', tipo='kep'), ADESSO, tabelle, log=lambda *a: None)
assert T.controlla_documento(doc_m) == [], T.controlla_documento(doc_m)
terra_m, sole_m = doc_m['fasi']
assert (terra_m['centro'], sole_m['centro']) == ('earth', 'sun') and terra_m['a'] == sole_m['da'] and 0.5 < sole_m['da'] - finta.t_via < 1.5
assert doc_m['eventi'] == [dict(tipo='inizio', jd=round(terra_m['da'], 6))] and terra_m['da'] == finta.t_via - 20
assert abs(doc_m['partenza']['jd'] - finta.t_via) < 1.5 / 1440 and abs(doc_m['partenza']['vinf_kms'] - 3.0) < 1e-3, doc_m['partenza']
# spinta via dalla Luna con l'energia ancora negativa (STEREO): la fase attorno alla Terra finisce all'uscita dalla sfera d'influenza
finta = FintoPartenza((6700.0, 0.992))
finta.richieste = 0
t_fuga, t_esce = T.partenza_dopo_orbite(finta, '-99', finta.t_via - 20, finta.t_via + 90)
assert t_fuga is None and T.norma(finta.sonda_terra(t_esce)[:3]) > T.SFERA['earth'] > T.norma(finta.sonda_terra(t_esce - 1 / 24)[:3]), (t_fuga, t_esce)
# arrivo a un pianeta (Cassini, Galileo, Akatsuki, Mangalyaan): dopo il viaggio attorno al Sole il percorso continua attorno a lui fino alla fine
finta = FintoSonda()
T.FINO_ALLA_FINE['PROVA'], T.CATTURA['PROVA'], T.FINE['PROVA'] = None, 'mars', finta.copertura('')[2]
try:
    doc_p, _ = T.elabora(finta, dict(id='PROVA', cmd='-99', nome='Sonda finta', tipo='kep'), ADESSO, tabelle, log=lambda *a: None)
    assert T.controlla_documento(doc_p) == [], T.controlla_documento(doc_p)
    a_marte = [f for f in doc_p['fasi'] if f['centro'] == 'mars']
    assert [f['centro'] for f in doc_p['fasi'][:2]] == ['sun', 'mars'] and doc_p['fasi'][0]['a'] == doc_p['fasi'][1]['da'] and doc_p['fasi'][1]['a'] == T.jd_da_minuto(T.minuto(T.FINE['PROVA']))
    finta.stato = lambda cmd, centro, t: finta.serie(cmd, centro, t, t, 1)[1][0][1:]
    q_p = scarto_peggiore(finta, doc_p['fasi'][1], [T.jd_da_minuto(m) for m in range(T.minuto(a_marte[0]['da']), T.minuto(a_marte[0]['a']), 11)])
    assert q_p < 1.0, q_p
    # lo stesso file, fermato alla cattura o a metà dell'orbita, non vale più
    for meno in (dict(doc_p, fasi=[doc_p['fasi'][0]] + doc_p['fasi'][2:]), dict(doc_p, fasi=[doc_p['fasi'][0], (lambda f, r: dict(f, a=r[-1][0], n=len(r), dati=T.impacchetta(r)))(
            doc_p['fasi'][1], T.scompatta(doc_p['fasi'][1]['dati'])[:len(T.scompatta(doc_p['fasi'][1]['dati'])) // 2])] + doc_p['fasi'][2:])):
        assert T.controlla_documento(meno) == ['percorso di una versione vecchia dello strumento, da rifare'], T.controlla_documento(meno)
finally:
    for tabella in (T.FINO_ALLA_FINE, T.CATTURA, T.FINE):
        del tabella['PROVA']
print('12a-c. Fasi attorno alla Luna (scarto %.2f e %.2f della tolleranza, %.2f con un\'accensione e un salto) e attorno alla Terra prima della partenza, una di seguito all\'altra: ok' % (q_l, q_n, q_a))

# 12d. I file del sito. Una sonda che fa più di un giro attorno a un pianeta o alla Luna restandogli legata (energia negativa vicino a lui) è in orbita
#      attorno a lui, e la fase deve avere quel centro. Pianeti da data/pianeti (DE440), Luna dalle formule brevi dell'Astronomical Almanac.
#      Fanno eccezione THEMIS-B e C, dieci mesi attorno ai punti L1 e L2 fra Terra e Luna: quei punti girano con la Luna, un giro al mese.
PUNTI_TERRA_LUNA = {'ARTP1', 'ARTP2'}
distanze = {k: (0.98 * a * (1 - e), 1.02 * a * (1 + e)) for k, a, e in (
    ('mercury', 5.791e7, 0.206), ('venus', 1.0821e8, 0.007), ('earth', 1.496e8, 0.017), ('mars', 2.2794e8, 0.093), ('jupiter', 7.7834e8, 0.048),
    ('saturn', 1.4267e9, 0.054), ('uranus', 2.8707e9, 0.047), ('neptune', 4.4984e9, 0.009))}         # distanza dal Sole, km
tratti = {}


def in_equatore(v):
    c, s = math.cos(P.EPS), math.sin(P.EPS)
    return (v[0], v[1] * c - v[2] * s, v[1] * s + v[2] * c)


def stato_pianeta(corpo, jd):
    anno = max(a for a in P.ANNI if P.jd_anno(a) <= jd)
    if (corpo, anno) not in tratti:
        tratti[corpo, anno] = P.tratti_di(json.loads((P.CARTELLA / (P.id_file(corpo, anno) + '.json')).read_text(encoding='utf-8')))
    r, v = P.stato_doc(tratti[corpo, anno], jd)
    return in_equatore(r) + in_equatore(v)


def luna_breve(jd):
    t = (jd - 2451545.0) / 36525
    sn, cs = (lambda a, b: math.sin(math.radians(a + b * t))), (lambda a, b: math.cos(math.radians(a + b * t)))
    lon = math.radians(218.32 + (481267.881 - 1.397) * t + 6.29 * sn(135.0, 477198.87) - 1.27 * sn(259.3, -413335.36) + 0.66 * sn(235.7, 890534.22)
                       + 0.21 * sn(269.9, 954397.74) - 0.19 * sn(357.5, 35999.05) - 0.11 * sn(186.5, 966404.03))
    lat = math.radians(5.13 * sn(93.3, 483202.02) + 0.28 * sn(228.2, 960400.89) - 0.28 * sn(318.3, 6003.15) - 0.17 * sn(217.6, -407332.21))
    par = math.radians(0.9508 + 0.0518 * cs(135.0, 477198.87) + 0.0095 * cs(259.3, -413335.36) + 0.0078 * cs(235.7, 890534.22) + 0.0028 * cs(269.9, 954397.74))
    r = 6378.14 / math.sin(par)
    return in_equatore((r * math.cos(lat) * math.cos(lon), r * math.cos(lat) * math.sin(lon), r * math.sin(lat)))


def stato_luna(jd):
    a, b = luna_breve(jd - 0.02), luna_breve(jd + 0.02)
    return luna_breve(jd) + tuple((y - x) / (0.04 * 86400) for x, y in zip(a, b))


def giri(righe, corpo):
    """Quanti giri di seguito la sonda fa attorno al corpo restando legata a lui."""
    raggio = 1.3 * T.SFERA[corpo]                            # l'orbita di CAPSTONE arriva a 71 300 km dalla Luna, appena fuori dalla sua sfera
    piu_vicino, piu_lontano = (3.5e5, 4.1e5) if corpo == 'moon' else distanze[corpo]
    angolo = massimo = 0.0
    prima = None
    for r in righe:
        rel = None
        if piu_vicino - raggio < T.norma(r[1:4]) < piu_lontano + raggio:
            C = stato_luna(r[0]) if corpo == 'moon' else stato_pianeta(corpo, r[0])
            rel = tuple(r[k + 1] - C[k] for k in range(6))
            if T.norma(rel[:3]) > raggio or T.energia(rel, T.GM[corpo]) >= 0:
                rel = None
        if rel and prima:
            angolo += math.acos(max(-1.0, min(1.0, sum(a * b for a, b in zip(rel[:3], prima[:3])) / T.norma(rel[:3]) / T.norma(prima[:3]))))
            massimo = max(massimo, angolo)
        elif not rel:
            angolo = 0.0
        prima = rel
    return massimo / (2 * math.pi)


sbagliate, piu_giri, n_fasi = [], (0.0, ''), 0
for f in sorted(cartella.glob('*.json')):
    if f.name == 'indice.json':
        continue
    doc = json.loads(f.read_text(encoding='utf-8'))
    for x in doc['fasi']:
        if any(y['centro'] != x['centro'] and y['da'] - 1e-6 <= x['da'] and x['a'] <= y['a'] + 1e-6 and y['a'] - y['da'] > x['a'] - x['da'] for y in doc['fasi']):
            continue                                         # la finestra di un sorvolo, dentro una fase più lunga
        righe, n_fasi = T.scompatta(x['dati']), n_fasi + 1
        if x['centro'] == 'moon':
            if any(T.energia(r[1:7], MU_L) >= 0 for r in righe):
                sbagliate.append('%s: attorno alla Luna senza esserle legata' % doc['id'])
            continue
        for corpo in (['moon'] if x['centro'] == 'earth' else distanze):
            n = giri(righe, corpo)
            if doc['id'] in PUNTI_TERRA_LUNA and corpo == 'moon':
                continue
            if n > 1:
                sbagliate.append('%s: %.1f giri attorno a %s in una fase attorno a %s' % (doc['id'], n, corpo, x['centro']))
            piu_giri = max(piu_giri, (n, doc['id']))
assert not sbagliate, sbagliate
assert giri(T.scompatta(terra_m['dati']), 'moon') == 0 and giri([(r[0],) + tuple(a + b for a, b in zip(r[1:7], stato_luna(r[0]))) for r in righe_n], 'moon') > 3
print('12d. File del sito: %d fasi, ognuna attorno al corpo che tiene la sonda (al massimo %.1f giri attorno a un altro, %s): ok' % (n_fasi, *piu_giri))

# 12e. Un file di prima, con queste sonde sempre attorno al Sole o alla Terra, non passa il controllo: anche se è più recente (il giro di ogni giorno
#      può averlo rifatto prima che cambiasse lo strumento) non prende il posto di quello giusto
with tempfile.TemporaryDirectory() as tmp:
    vecchi = {}
    for sigla, via in (('MOM', 0), ('STA', 0), ('STB', 0), ('CAPSTONE', 1)):
        d = json.loads((cartella / (sigla + '.json')).read_text(encoding='utf-8'))
        (pathlib.Path(tmp) / (sigla + '.json')).write_text(json.dumps(d), encoding='utf-8')
        fase = d['fasi'].pop(via)
        if not via:                                          # senza le orbite attorno alla Terra non restano nemmeno i loro sorvoli della Luna
            d['fasi'], d['eventi'] = [f for f in d['fasi'] if f['da'] >= fase['a']], [e for e in d['eventi'] if e['jd'] >= fase['a']]
        d['generato'] = '2099-01-01T00:00:00Z'
        assert T.controlla_documento(d) == ['percorso di una versione vecchia dello strumento, da rifare'], (sigla, T.controlla_documento(d))
        vecchi[sigla] = d
    def _sito_vecchio(req, timeout=90):
        sigla = req.full_url.split('/')[-1][:-5]
        return _Resp(json.dumps(vecchi.get(sigla, {})).encode('utf-8'))
    try:
        urllib.request.urlopen = _sito_vecchio
        T.riprendi('https://example.invalid', pathlib.Path(tmp), list(vecchi))
    finally:
        urllib.request.urlopen = orig_open
    assert all(json.loads((pathlib.Path(tmp) / (sigla + '.json')).read_text(encoding='utf-8'))['generato'] < '2099' for sigla in vecchi)
print('12e. I file di una versione vecchia dello strumento non prendono il posto di quelli giusti: ok')

# 12f. I file pesanti (oltre TRJ_KB) la pagina li carica solo quando la sonda viene scelta, o quando si va al corpo che la tiene: fino ad allora vale il modello
#      di data/probes.json. Il corpo deve essere lo stesso del percorso, a meno di un giorno dai passaggi dall'uno all'altro, se no la sonda manca
#      dall'elenco del corpo giusto
import re
limite_kb = int(re.search(r'const TRJ_KB=(\d+);', pagina).group(1))
modelli = {p['id']: p for p in json.loads((SITO / 'data' / 'probes.json').read_text(encoding='utf-8'))['probes']}
pesanti = [k for k, x in json.loads((cartella / 'indice.json').read_text(encoding='utf-8'))['sonde'].items() if x['kb'] > limite_kb]
for sigla in pesanti:
    if modelli[sigla]['type'] == 'fit':                      # Juno: il modello è solo l'orbita di oggi; appena la data se ne allontana la pagina carica il percorso (trjPast)
        assert sigla in S.FINO_ALLA_FINE and 'function trjPast()' in pagina, sigla
        continue
    fine = 0.0
    for f in json.loads((cartella / (sigla + '.json')).read_text(encoding='utf-8'))['fasi']:
        if fine and abs(f['da'] - fine) > 1e-6:
            break                                            # finite le fasi del percorso: restano quelle dei sorvoli e delle catture
        fine = f['a']
        tempi = [f['da'] + (f['a'] - f['da']) * (k + 0.5) / 400 for k in range(400)]
        diversi = [S.testo_data(jd) for jd in tempi if f['da'] + 1 < jd < f['a'] - 1 and S.tratto_per(modelli[sigla]['seg'], jd)['c'] != f['centro']]
        assert not diversi, '%s: attorno a %s nel percorso, a un altro corpo nel modello di probes.json, %d istanti dal %s' % (sigla, f['centro'], len(diversi), diversi[0])
assert {'CLEM', 'OUNA', 'CAPSTONE', 'CASSINI', 'AKATSUKI', 'MOM'} <= set(pesanti), pesanti
print('12f. %d file pesanti: il modello usato finché non sono caricati sta attorno allo stesso corpo: ok' % len(pesanti))
print('Tutte le prove passate.')

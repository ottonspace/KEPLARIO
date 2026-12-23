#!/usr/bin/env python3
"""Riferimento indipendente per il propagatore numerico di Keplario.

Stessi modelli fisici, scritti con librerie diverse da quelle della pagina:
  - gravità della Terra EGM2008: pyshtools (SHTOOLS, MakeGravGridPoint), non il codice della pagina;
  - rotazione della Terra: ERFA (IAU 2006/2000A, c2t06a), con UT1 − UTC e moto del polo di data/eop.json
    (gli stessi dati IERS della pagina, interpolati qui da capo: Lagrange a 4 punti su UT1 − TAI, TAI − UTC di ERFA eraDat);
  - effemeridi di Sole, Luna e pianeti: JPL DE421 (jplephem), non Astronomy Engine;
  - assi: equatore ed equinozio medi del 2000 (EME2000), come nella pagina; le grandezze date nel GCRS ci arrivano con la matrice bp06 di ERFA;
  - densità: NRLMSISE-00 di pymsis; integratore: SciPy DOP853 con tolleranze strette e passi abbastanza corti per i termini più fini del
    campo, che si ferma e riparte sui bordi di penombra e ombra (la forza lì ha uno spigolo: passandoci sopra il risultato cambia di decimetri).
La relatività (IERS 2010 eq. 10.12: Schwarzschild, Lense-Thirring, de Sitter), le maree solide e polari (IERS 2010, capitolo 6) e l'ombra conica
sono riscritte qui da capo seguendo le stesse formule pubblicate.

Uso:  python3 rif_propagatore.py casi.json uscita.json [--tabelle tabelle.json]
casi.json:  [{nome, epoca (ISO UTC), y0 [km, km/s, EQJ], durata_s, passo_uscita_s, N, terzi: [...], rel, maree, srp: {CrAm}|null, drag: {CdAm, f107, f107a, ap}|null}]
--tabelle scrive anche le effemeridi DE421 e la rotazione ERFA campionate come le vuole il motore della pagina,
così la stessa propagazione si può rifare nel motore con gli stessi dati d'ingresso (controllo dell'implementazione).
"""
import base64, json, multiprocessing, pathlib, sys
import numpy as np, erfa, pyshtools as pysh
from jplephem.spk import SPK
from scipy.integrate import DOP853
from scipy.optimize import brentq

RADICE = pathlib.Path(__file__).resolve().parent.parent.parent
BSP = sys.argv[sys.argv.index('--bsp') + 1] if '--bsp' in sys.argv else '/tmp/gmat/application/data/planetary_ephem/spk/de421.bsp'
kern = SPK.open(BSP)
GM = dict(sun=132712440041.279, moon=4902.800118, venus=324858.592, mars=42828.374857, jupiter=126686531.9, saturn=37931206.2, mercury=22031.8686)
NAIF = dict(sun=10, mercury=1, venus=2, mars=4, jupiter=5, saturn=6)
AU = 149597870.7; CL = 299792.458; P1AU = 4.54e-6; R_SUN = 695700.0
ATOL = np.array([1e-10] * 3 + [1e-13] * 3)      # km e km/s: nella penombra la radiazione cambia in un minuto e dà in tutto 10⁻⁵ m/s


def campo():
    j = json.load(open(RADICE / 'data/gravita_terra.json'))
    v = np.frombuffer(base64.b64decode(j['dati']), '<f8'); N = j['grado']
    cilm = np.zeros((2, N + 1, N + 1)); i = 0
    for n in range(N + 1):
        for m in range(n + 1):
            cilm[0, n, m] = v[2 * i]; cilm[1, n, m] = v[2 * i + 1]; i += 1
    return cilm, j['gm_km3s2'], j['raggio_km']


CILM, GM_E, R_E = campo()
EOPJ = json.load(open(RADICE / 'data/eop.json'))
EOP_U = np.cumsum(EOPJ['u']) * EOPJ['su']; EOP_X = np.cumsum(EOPJ['x']) * EOPJ['sp']; EOP_Y = np.cumsum(EOPJ['y']) * EOPJ['sp']
AS2R = np.pi / 648000
BIAS = erfa.bp06(2451545.0, 0.0)[0]      # da GCRS a EME2000


def tai_utc(mjd):
    i = int(np.floor(mjd)); y, m, d, _ = erfa.jd2cal(2400000.5, i)
    return erfa.dat(y, m, d, mjd - i)


def eop(jd1, jd2):
    """UT1 − UTC (s), xp, yp (rad) all'istante: Lagrange a 4 punti sui giorni di data/eop.json, su UT1 − TAI (continuo nei secondi intercalari)"""
    mjd = jd1 - 2400000.5 + jd2; d = mjd - EOPJ['mjd0']; i = int(np.floor(d)) - 1; p = d - i
    assert 0 <= i <= len(EOP_U) - 4, 'istante fuori da data/eop.json'
    w = [-(p - 1) * (p - 2) * (p - 3) / 6, p * (p - 2) * (p - 3) / 2, -p * (p - 1) * (p - 3) / 2, p * (p - 1) * (p - 2) / 6]
    ut1tai = sum(w[k] * (EOP_U[i + k] - tai_utc(EOPJ['mjd0'] + i + k)) for k in range(4))
    return (ut1tai + tai_utc(mjd), sum(w[k] * EOP_X[i + k] for k in range(4)) * AS2R, sum(w[k] * EOP_Y[i + k] for k in range(4)) * AS2R)


def tempi(jd1, jd2):
    """TT in due parti: un solo numero in giorni giuliani arrotonda a 40 µs, 0,6 mas di rotazione della Terra"""
    tai1, tai2 = erfa.utctai(jd1, jd2)
    tt1, tt2 = erfa.taitt(tai1, tai2)
    return tt1, tt2


def pos_geo(k, tt1, tt2):
    """posizione geocentrica, km, assi EME2000 (DE421 è in ICRF; TDB ≈ TT)"""
    e = kern[3, 399].compute(tt1, tt2) + kern[0, 3].compute(tt1, tt2)
    if k == 'moon':
        return BIAS @ (kern[3, 301].compute(tt1, tt2) - kern[3, 399].compute(tt1, tt2))
    return BIAS @ (kern[0, 10 if k == 'sun' else NAIF[k]].compute(tt1, tt2) - e)


def c2t(jd1, jd2):
    tt1, tt2 = tempi(jd1, jd2); dut1, xp, yp = eop(jd1, jd2)
    return erfa.c2t06a(tt1, tt2, jd1, jd2 + dut1 / 86400, xp, yp) @ BIAS.T   # UT1 = UTC + (UT1 − UTC); polo con s′; da EME2000


def frazione_luce(r_sc, r_corpo, R, s_sole):
    """frazione del disco solare visibile (ombra conica), scritta da capo: area dell'intersezione di due dischi"""
    d = r_sc - r_corpo; s = s_sole - r_sc
    a = np.arcsin(min(1, R_SUN / np.linalg.norm(s))); b = np.arcsin(min(1, R / np.linalg.norm(d)))
    c = np.arccos(np.clip(np.dot(-d, s) / (np.linalg.norm(d) * np.linalg.norm(s)), -1, 1))
    if c >= a + b: return 1.0
    if c <= abs(a - b):
        return 0.0 if b >= a else 1 - (b / a) ** 2
    x = (c * c + a * a - b * b) / (2 * c); y = np.sqrt(max(0.0, a * a - x * x))
    area = a * a * np.arccos(np.clip(x / a, -1, 1)) + b * b * np.arccos(np.clip((c - x) / b, -1, 1)) - c * y
    return 1 - area / (np.pi * a * a)


def margini(r_sc, r_corpo, R, s_sole):
    """negativi quando il disco del Sole comincia a coprirsi e quando è coperto più che può (radianti)"""
    d = r_sc - r_corpo; s = s_sole - r_sc
    a = np.arcsin(R_SUN / np.linalg.norm(s)); b = np.arcsin(min(1, R / np.linalg.norm(d)))
    c = np.arctan2(np.linalg.norm(np.cross(-d, s)), np.dot(-d, s))
    return c - (a + b), c - abs(a - b)


MAREE = {k: np.array(v, float) for k, v in json.load(open(pathlib.Path(__file__).resolve().parent / 'propagatore/maree_iers2010.json')).items() if k != 'nota'}
LOVE = {2: [0.30190, 0.29830 - 0.00144j, 0.30102 - 0.00130j], 3: [0.093, 0.093, 0.093, 0.094], 4: [-0.00089, -0.00080, -0.00057]}   # tabella 6.3, Terra anelastica


def maree(Rm, jd0, g):
    """ΔC̄nm, ΔS̄nm di grado 2, 3 e 4: maree solide (IERS 2010, eq. 6.6, 6.7 e 6.8) e marea polare solida (§ 6.4, polo secolare del 2018)"""
    tt1, tt2 = tempi(jd0, g); d = np.zeros((5, 5), complex)      # ΔC̄ − i ΔS̄
    for b in ('moon', 'sun'):
        p = Rm @ pos_geo(b, tt1, tt2); r = np.linalg.norm(p); lat = np.arcsin(p[2] / r); lon = np.arctan2(p[1], p[0])
        P = pysh.legendre.PlmBar(3, np.sin(lat))                 # P̄lm normalizzate 4π, indice l(l+1)/2 + m
        for n, ks in LOVE.items():
            q = min(n, 3) if n < 4 else 2                        # il grado 4 nasce da quello 2
            for m, k in enumerate(ks):
                d[n, m] += k / (2 * q + 1) * GM[b] / GM_E * (R_E / r) ** (q + 1) * P[q * (q + 1) // 2 + m] * np.exp(-1j * m * lon)
    dut1, xp, yp = eop(jd0, g); T = ((tt1 - 2451545.0) + tt2) / 36525
    F = np.array([erfa.fal03(T), erfa.falp03(T), erfa.faf03(T), erfa.fad03(T), erfa.faom03(T)]); th = erfa.gmst06(jd0, g + dut1 / 86400, tt1, tt2)
    for m, k in enumerate(('k20', 'k21', 'k22')):
        t = MAREE[k]; s = np.sum((t[:, 5] + 1j * t[:, 6]) * 1e-13 * np.exp(1j * (m * (th + np.pi) - t[:, :5] @ F)))
        d[2, m] += s.real if m == 0 else -1j * s if m == 1 else s
    anni = (jd0 + g - 2451545.0) / 365.25; m1 = xp / AS2R - (0.0550 + 0.001677 * anni); m2 = -(yp / AS2R - (0.3205 + 0.003460 * anni))
    d[2, 1] += -1.333e-9 * ((m1 + 0.0115 * m2) - 1j * (m2 - 0.0115 * m1))
    return d.real, -d.imag


def accel_caso(caso):
    import datetime
    ep = datetime.datetime.fromisoformat(caso['epoca'].replace('Z', '+00:00'))
    jd0 = 2440587.5 + ep.timestamp() / 86400
    N = caso['N']; cil = CILM[:, :N + 1, :N + 1].copy(); cil[0, 0, 0] = 0
    terzi = caso.get('terzi', [])
    if caso.get('drag'):
        import pymsis

    def f(t, y):
        r = y[:3]; v = y[3:]; g = t / 86400; jd = jd0 + g; tt1, tt2 = tempi(jd0, g)
        rn = np.linalg.norm(r); a = -GM_E * r / rn ** 3
        Rm = c2t(jd0, g)
        if N >= 2:
            cl = cil
            if caso.get('maree'):
                cl = cil.copy(); dC, dS = maree(Rm, jd0, g); q = min(N, 4) + 1
                cl[0, :q, :q] += dC[:q, :q]; cl[1, :q, :q] += dS[:q, :q]
            p = Rm @ r; rr = np.linalg.norm(p); lat = np.degrees(np.arcsin(p[2] / rr)); lon = np.degrees(np.arctan2(p[1], p[0]))
            g = pysh.gravmag.MakeGravGridPoint(cl, GM_E * 1e9, R_E * 1e3, rr * 1e3, lat, lon, lmax=N)
            th = np.radians(90 - lat); la = np.radians(lon)
            rh = np.array([np.sin(th) * np.cos(la), np.sin(th) * np.sin(la), np.cos(th)])
            tth = np.array([np.cos(th) * np.cos(la), np.cos(th) * np.sin(la), -np.sin(th)]); ph = np.array([-np.sin(la), np.cos(la), 0])
            a = a + Rm.T @ ((g[0] * rh + g[1] * tth + g[2] * ph) / 1e3)
        for b in terzi:
            s = pos_geo(b, tt1, tt2); d = s - r
            a = a + GM[b] * (d / np.linalg.norm(d) ** 3 - s / np.linalg.norm(s) ** 3)
        if caso.get('rel'):
            v2 = v @ v; a = a + GM_E / (CL ** 2 * rn ** 3) * ((4 * GM_E / rn - v2) * r + 4 * (r @ v) * v)
            Jt = Rm.T @ np.array([0, 0, 980.0]); a = a + 2 * GM_E / (CL ** 2 * rn ** 3) * (3 / rn ** 2 * np.cross(r, v) * (r @ Jt) + np.cross(v, Jt))       # Lense-Thirring, 9,8e8 m²/s
            R = -pos_geo('sun', tt1, tt2); Rp = -(pos_geo('sun', tt1, tt2 + 0.01) - pos_geo('sun', tt1, tt2 - 0.01)) / 1728
            a = a + 3 * np.cross(np.cross(Rp, -GM['sun'] * R / (CL ** 2 * np.linalg.norm(R) ** 3)), v)                                                      # de Sitter
        if caso.get('srp'):
            s = pos_geo('sun', tt1, tt2); lit = frazione_luce(r, np.zeros(3), 6378.137, s)
            lit = min(lit, frazione_luce(r, pos_geo('moon', tt1, tt2), 1737.4, s))
            u = (s - r) / np.linalg.norm(s - r); P = P1AU * (AU / np.linalg.norm(s - r)) ** 2 * lit
            a = a - P * caso['srp']['CrAm'] / 1000 * u
        if caso.get('drag'):
            D = caso['drag']; p = Rm @ r
            lon, lat, h = erfa.gc2gd(1, p * 1000)
            import datetime as dt
            when = np.datetime64(int(round((jd - 2440587.5) * 86400e6)), 'us')
            rho = pymsis.calculate(when, np.degrees(lon), np.degrees(lat), h / 1000, f107s=[D['f107']], f107as=[D['f107a']], aps=[[D['ap']] * 7], version=0).ravel()[0]
            w = np.array([0, 0, 7.2921159e-5]); wz = Rm.T @ w     # asse di rotazione in EME2000
            vr = v - np.cross(wz, r); vm = np.linalg.norm(vr)
            a = a - 0.5 * rho * D['CdAm'] * vm * 1000 * vr
        return np.concatenate([v, a])
    return f, jd0


def tabelle(caso):
    """effemeridi DE421 e rotazione ERFA campionate per il motore della pagina (angolo di UT1 più s′, poi le coordinate del polo)"""
    import datetime
    ep = datetime.datetime.fromisoformat(caso['epoca'].replace('Z', '+00:00')); jd0 = 2440587.5 + ep.timestamp() / 86400
    out = {'terzi': {}, 'pn': None, 'th': None}
    for b in caso.get('terzi', []) + ['sun']:
        h = 10800.0 if b == 'moon' else 86400.0; lo = -3 * 3600 - h; n = int(np.ceil((caso['durata_s'] + 3 * 3600 - lo) / h)) + 4
        d = [list(pos_geo(b, *tempi(jd0, (lo + i * h) / 86400))) for i in range(n)]
        out['terzi'][b] = {'t0': lo, 'h': h, 'n': n, 'm': 3, 'd': sum(d, [])}
    h = 43200.0; lo = -3 * 3600 - h; n = int(np.ceil((caso['durata_s'] + 3 * 3600 - lo) / h)) + 4
    pn = []; th = []; W = 7.2921158553e-5; prev = None
    for i in range(n):
        q = (lo + i * h) / 86400; tt1, tt2 = tempi(jd0, q)
        npb = erfa.pnm06a(tt1, tt2) @ BIAS.T     # EME2000 → vero equatore e equinozio della data
        dut1, xp, yp = eop(jd0, q)
        g = erfa.gst06a(jd0, q + dut1 / 86400, tt1, tt2) + erfa.sp00(tt1, tt2)   # tempo siderale apparente di Greenwich (UT1) più s′
        if prev is not None:
            g += np.round((prev + W * h - g) / (2 * np.pi)) * 2 * np.pi   # svolge l'angolo: avanza di circa W·h
        prev = g
        pn += list(npb.ravel()); th += [g - W * i * h, xp, yp]
    out['pn'] = {'t0': lo, 'h': h, 'n': n, 'm': 9, 'd': pn}; out['th'] = {'t0': lo, 'h': h, 'n': n, 'm': 3, 'd': th, 'lin': [W, 0, 0]}
    return out


def integra(caso, f, jd0, te):
    """DOP853 a tratti: ogni volta che il satellite entra o esce dalla penombra o dall'ombra di Terra o Luna il passo che scavalca il bordo si rifà
    fino al bordo e l'integrazione riparte da lì. Rifarlo serve: dentro un passo con uno spigolo l'uscita densa sbaglia fino a 10⁻⁷ m/s, un centimetro in
    due giorni, e quanto dipende da dove cadono i passi, cioè dagli arrotondamenti del processore."""
    corpi = [('earth', 6378.137), ('moon', 1737.4)] if caso.get('srp') else []

    def bordo(t, y):
        q = tempi(jd0, t / 86400)
        return np.array([m for c, R in corpi for m in margini(y[:3], np.zeros(3) if c == 'earth' else pos_geo('moon', *q), R, pos_geo('sun', *q))])
    t, y, T, Y, n, bordi, fine = 0.0, np.array(caso['y0'], float), [], [], 0, 0, float(caso['durata_s'])
    # passo massimo: metà della lunghezza d'onda dei termini più fini del campo che contano ancora a quella quota, che la stima dell'errore non vede
    r0, v0 = np.linalg.norm(y[:3]), np.linalg.norm(y[3:]); passo = 0.5 * 2 * np.pi * r0 / v0 / min(caso['N'], 18.4 / np.log(r0 / R_E))
    regole = dict(rtol=1e-13, atol=ATOL, max_step=min(600.0, passo) if corpi else passo)
    if te[0] == 0:
        T.append(0.0); Y.append(y)

    def leggi(S):
        q = te[(te > S.t_old + 1e-9) & (te <= S.t + 1e-9)]
        if len(q):
            T.extend(q); Y.extend(S.dense_output()(q).T)
    segni = np.sign(bordo(t, y))
    while t < fine:
        S = DOP853(f, t, y, fine, **regole); inizio = t; t = fine
        while S.status == 'running':
            a, ya = S.t, S.y.copy(); S.step()
            if S.status == 'failed':
                raise RuntimeError('%s: il passo a %.1f s non riesce' % (caso['nome'], a))
            g = bordo(S.t, S.y) if corpi else []; cambiati = [k for k in range(len(g)) if g[k] * segni[k] < 0]
            if not cambiati:
                leggi(S); continue
            D = S.dense_output(); a1 = a + 1e-4 if bordi and a == inizio else a          # appena dopo un bordo il suo margine è zero
            t, k = min((brentq(lambda x: bordo(x, D(x))[k], a1, S.t, xtol=1e-9), k) for k in cambiati)
            Q = DOP853(f, a, ya, t, **regole)
            while Q.status == 'running':
                Q.step(); leggi(Q)
            y = Q.y; n += Q.nfev; segni[k] = -segni[k]; bordi += 1
            break
        n += S.nfev
    return np.array(T), np.array(Y), n, bordi


def uno(caso):
    f, jd0 = accel_caso(caso)
    te = np.arange(0, caso['durata_s'] + 1e-9, caso['passo_uscita_s'])
    T, Y, n, bordi = integra(caso, f, jd0, te)
    assert len(T) == len(te) and np.abs(T - te).max() < 1e-6, (len(T), len(te))
    print('%-28s %6d valutazioni, %d bordi, stato finale %s' % (caso['nome'], n, bordi, np.round(Y[-1, :3], 4)), flush=True)
    return {'t': T.tolist(), 'y': Y.tolist(), 'nfev': int(n)}, tabelle(caso) if '--tabelle' in sys.argv else None


def main():
    casi = json.load(open(sys.argv[1]))
    with multiprocessing.get_context('spawn').Pool(min(4, len(casi))) as p:       # un processo per caso
        fatti = p.map(uno, casi, chunksize=1)
    json.dump({c['nome']: q[0] for c, q in zip(casi, fatti)}, open(sys.argv[2], 'w'))
    if '--tabelle' in sys.argv:
        json.dump({c['nome']: q[1] for c, q in zip(casi, fatti)}, open(sys.argv[sys.argv.index('--tabelle') + 1], 'w'))


if __name__ == '__main__':
    main()

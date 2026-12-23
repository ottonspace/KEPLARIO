#!/usr/bin/env python3
"""Gli stessi casi del propagatore di Keplario rifatti con GMAT (NASA).

GMAT (General Mission Analysis Tool, NASA Goddard) è un programma a parte: questo
script gli prepara i file di ingresso, lo lancia una volta per caso e raccoglie
gli stati in propagatore/gmat.json. Le forze sono le stesse del propagatore del
sito, senza le maree, che GMAT tratta con un modello diverso:

  gravità    EGM2008 fino al grado del caso (data/gravita_terra.json, scritto
             nel formato .cof di GMAT)
  terzi corpi JPL DE421, il file SPICE distribuito con GMAT
  relatività Schwarzschild (più Lense-Thirring e de Sitter, che GMAT aggiunge
             sempre: qualche millimetro al giorno)
  radiazione 4,54e-6 N/m² a 1 UA, ombra conica della Terra e, dove serve, della Luna
  atmosfera  NRLMSISE-00 con F10.7, F10.7A e Ap costanti
  rotazione  IAU 1976/1980 con UT1 − UTC e polo di data/eop.json. GMAT non usa le
             correzioni dψ, dε del suo file: rispetto all'IAU 2006/2000A i suoi
             assi terrestri sono inclinati di 34 millesimi di secondo d'arco (1 m
             in superficie). Gli stessi assi, rifatti con ERFA e campionati come li
             vuole il motore della pagina, finiscono in gmat.json: così il confronto
             si fa sia con gli assi del sito sia con quelli di GMAT

Uso:
  pip install pyerfa numpy
  python3 rif_gmat.py CARTELLA_GMAT [cartella di lavoro]
con CARTELLA_GMAT quella che contiene bin/GmatConsole (GMAT R2026a per Linux,
https://sourceforge.net/projects/gmat/). Dura circa un minuto.
"""
import base64, json, math, os, struct, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import erfa
import numpy as np

QUI = Path(__file__).resolve().parent
SITO = QUI.parents[2]
PROP = QUI.parent / 'propagatore'
AS = math.pi / 648000
TT = 32.184 + 37        # TT − UTC nel 2026, secondi
MJD = 61358             # 14 novembre 2026, epoca di tutti i casi
CORPI = {'sun': 'Sun', 'moon': 'Luna', 'venus': 'Venus', 'mars': 'Mars', 'jupiter': 'Jupiter', 'saturn': 'Saturn'}


def scrivi_gravita(dove):
    d = json.loads((SITO / 'data/gravita_terra.json').read_text())
    n = d['grado']
    v = struct.unpack('<%dd' % ((n + 1) * (n + 2)), base64.b64decode(d['dati']))
    r = ['COMMENT   1', 'EGM2008 di Keplario (data/gravita_terra.json)',
         'POTFIELD%3d%3d  1%21.14E%21.14E%21.14E' % (n, n, d['gm_km3s2'] * 1e9, d['raggio_km'] * 1e3, 1)]
    i = 0
    for l in range(n + 1):
        for m in range(l + 1):
            c, s = v[2 * i], v[2 * i + 1]
            i += 1
            if l >= 2:
                r.append('RECOEF %4d%3d   %21.14E' % (l, m, c) + ('' if m == 0 else '%21.14E' % s))
    dove.write_text('\n'.join(r + ['END', '']))


def eop_sito():
    e = json.loads((SITO / 'data/eop.json').read_text())
    return e['mjd0'], *(np.cumsum(np.array(e[k], float)) * e[s] for k, s in (('u', 'su'), ('x', 'sp'), ('y', 'sp')))


def assi_1980(mjd0, durata):
    """assi terrestri di GMAT (IAU 1976/1980, tempo siderale del 1982 con i termini del 1994,
    parametri IERS interpolati in linea retta) nelle tabelle del motore: precessione-nutazione, poi angolo e polo"""
    g0, u, x, y = eop_sito()
    h, w = 43200.0, 7.2921158553e-5
    lo = -3 * 3600 - h
    n = math.ceil((durata + 3 * 3600 - lo) / h) + 4
    pn, th, prima = [], [], None
    for k in range(n):
        m = mjd0 + (lo + k * h) / 86400
        j1, j2 = 2400000.5, m + TT / 86400
        psi, eps = erfa.nut80(j1, j2)
        i = math.floor(m - g0)
        p = m - g0 - i
        du, xp, yp = (v[i] * (1 - p) + v[i + 1] * p for v in (u, x, y))
        g = erfa.gmst82(j1, m + du / 86400) + erfa.eqeq94(j1, j2)
        if prima is not None:
            g += round((prima + w * h - g) / (2 * math.pi)) * 2 * math.pi
        prima = g
        pn += list((erfa.numat(erfa.obl80(j1, j2), psi, eps) @ erfa.pmat76(j1, j2)).ravel())
        th += [g - w * k * h, xp * AS, yp * AS]
    return {'pn': {'t0': lo, 'h': h, 'n': n, 'm': 9, 'd': pn}, 'th': {'t0': lo, 'h': h, 'n': n, 'm': 3, 'd': th, 'lin': [w, 0, 0]}}


def scrivi_eop(dove, originale):
    """il file del sito nel formato «vecchio» di eopc04 che GMAT sa leggere"""
    testa = []
    for riga in originale.read_text(encoding='latin-1').splitlines():
        if riga.startswith('1962   1   1'):
            break
        testa.append(riga)
    g0, u, x, y = eop_sito()
    r = []
    for i in range(1, len(u) - 1):
        mjd = g0 + i
        if mjd < 61300:
            continue
        a, m, g, _ = erfa.jd2cal(2400000.5, mjd)
        r.append('%4d%4d%4d%7d%11.6f%11.6f%12.7f%12.7f%11.6f%11.6f%11.6f%11.6f%11.7f%11.7f%12.6f%12.6f' % (
            a, m, g, mjd, x[i], y[i], u[i], -(u[i + 1] - u[i - 1]) / 2, *[0] * 8))
    dove.write_text('\n'.join(testa + r) + '\n')


def copione(c, uscita, cof, eop):
    y, terzi = c['y0'], [CORPI[k] for k in c['terzi']]
    s = c.get('srp')
    d = c.get('drag')
    drag = 'fm.Drag = None;' if not d else f"""fm.Drag.AtmosphereModel = NRLMSISE00;
fm.Drag.HistoricWeatherSource = 'ConstantFluxAndGeoMag';
fm.Drag.PredictedWeatherSource = 'ConstantFluxAndGeoMag';
fm.Drag.F107 = {d['f107']};
fm.Drag.F107A = {d['f107a']};
fm.Drag.MagneticIndex = 3;"""
    srp = 'fm.SRP = Off;' if not s else """fm.SRP = On;
fm.SRP.Flux_Pressure = 4.54e-6;
fm.SRP.Nominal_Sun = 149597870.7;
fm.SRP.ExtraShadowBodies = {Luna};"""
    return f"""SolarSystem.EphemerisSource = 'SPICE';
Earth.EopFileName = '{eop}';
Earth.EquatorialRadius = 6378.137;
Earth.Flattening = 0.0033528106647474805;
Create Spacecraft s;
s.DateFormat = UTCGregorian;
s.Epoch = '14 Nov 2026 00:00:00.000';
s.CoordinateSystem = EarthMJ2000Eq;
s.DisplayStateType = Cartesian;
s.X = {y[0]!r};
s.Y = {y[1]!r};
s.Z = {y[2]!r};
s.VX = {y[3]!r};
s.VY = {y[4]!r};
s.VZ = {y[5]!r};
s.DryMass = 1000;
s.Cr = 1;
s.SRPArea = {1000 * s['CrAm'] if s else 1!r};
s.Cd = 2;
s.DragArea = {500 * d['CdAm'] if d else 1!r};
Create ForceModel fm;
fm.CentralBody = Earth;
fm.PrimaryBodies = {{Earth}};
fm.PointMasses = {{{', '.join(terzi)}}};
fm.GravityField.Earth.Degree = {c['N']};
fm.GravityField.Earth.Order = {c['N']};
fm.GravityField.Earth.PotentialFile = '{cof}';
fm.GravityField.Earth.TideModel = 'None';
fm.RelativisticCorrection = {'On' if c['rel'] else 'Off'};
fm.ErrorControl = RSSStep;
{drag}
{srp}
Create Propagator p;
p.FM = fm;
p.Type = PrinceDormand78;
p.InitialStepSize = 10;
p.Accuracy = {1e-10 if d else 1e-13};
p.MinStep = 0;
p.MaxStep = {30 if c['N'] > 20 else 60};
p.MaxStepAttempts = 200;
p.StopIfAccuracyIsViolated = false;
Create ReportFile r;
r.Filename = '{uscita}';
r.Precision = 16;
r.WriteHeaders = false;
r.LeftJustify = On;
r.ZeroFill = On;
r.Delimiter = ' ';
Create Variable i;
BeginMissionSequence;
Report r s.ElapsedSecs s.EarthMJ2000Eq.X s.EarthMJ2000Eq.Y s.EarthMJ2000Eq.Z s.EarthMJ2000Eq.VX s.EarthMJ2000Eq.VY s.EarthMJ2000Eq.VZ s.EarthFixed.X s.EarthFixed.Y s.EarthFixed.Z;
For i = 1:{round(c['durata_s'] / c['passo_uscita_s'])};
   Propagate p(s) {{s.ElapsedSecs = {c['passo_uscita_s']}}};
   Report r s.ElapsedSecs s.EarthMJ2000Eq.X s.EarthMJ2000Eq.Y s.EarthMJ2000Eq.Z s.EarthMJ2000Eq.VX s.EarthMJ2000Eq.VY s.EarthMJ2000Eq.VZ s.EarthFixed.X s.EarthFixed.Y s.EarthFixed.Z;
EndFor;
"""


def main():
    gmat = Path(sys.argv[1]).resolve()
    lav = Path(sys.argv[2] if len(sys.argv) > 2 else 'gmat-lavoro').resolve()
    lav.mkdir(parents=True, exist_ok=True)
    casi = json.loads((PROP / 'casi.json').read_text())
    scrivi_gravita(lav / 'egm2008_sito.cof')
    scrivi_eop(lav / 'eop_sito.txt', gmat / 'data/planetary_coeff/eopc04_08.62-now')

    def corri(c):
        f, u = lav / (c['nome'] + '.script'), lav / (c['nome'] + '.txt')
        u.unlink(missing_ok=True)
        f.write_text(copione(c, u, lav / 'egm2008_sito.cof', lav / 'eop_sito.txt'))
        q = subprocess.run(['./GmatConsole', '--logfile', str(lav / (c['nome'] + '.log')), '--run', str(f)], cwd=gmat / 'bin',
                           capture_output=True, text=True, timeout=600)
        if not u.exists():
            sys.exit(c['nome'] + ': GMAT non ha scritto risultati\n' + q.stdout[-3000:] + q.stderr[-1000:])
        return c, np.loadtxt(u)

    fuori = {}
    with ThreadPoolExecutor(4) as g:
        for c, t in g.map(corri, casi):
            passo = c['passo_uscita_s']
            assert len(t) == round(c['durata_s'] / passo) + 1, c['nome']
            fuori[c['nome']] = {'t': [i * passo for i in range(len(t))], 'y': [[float('%.12g' % v) for v in r[1:7]] for r in t],
                                'terrestre': [float('%.12g' % v) for v in t[0][7:10]]}
            assert c['epoca'] == '2026-11-14T00:00:00Z', c['nome']
            print('%-26s %4d uscite, stato finale %.4f %.4f %.4f' % (c['nome'], len(t), *t[-1][1:4]))
    (PROP / 'gmat.json').write_text(json.dumps({'fonte': 'GMAT R2026a (NASA), JPL DE421, EGM2008 e parametri IERS del sito, senza maree', 'assi': assi_1980(MJD, max(c['durata_s'] for c in casi)), 'casi': fuori},
                                               separators=(',', ':')))


if __name__ == '__main__':
    main()

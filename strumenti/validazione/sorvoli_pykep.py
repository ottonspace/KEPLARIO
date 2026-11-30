"""Verifica indipendente della «Missione con più sorvoli» (Laboratorio, Orbite): il migliore trovato dalla pagina per l'esempio Cassini
(Terra–Venere–Venere–Terra–Giove–Saturno, cattura con r_p = 108 950 km ed e = 0,98) ricalcolato con pykep 3.1:
effemeridi JPL a bassa precisione e Lambert di pykep, sorvolo con spinta al pericentro risolto qui con la bisezione.
Uso: python3 sorvoli_pykep.py   (richiede pykep)"""
import json, sys, math
import numpy as np, pykep as pk
page = {"x": [2450774.8039870383, 175.7272014229186, 415.2312048960745, 52.79331952204971, 1041.4717905982634, 4608.830566074001], "f": 5.307271643987862, "r": [[73736262.27893142, 128031554.824705, 575.836467951132], [69279337.43797745, -83918652.23895618, -5145508.8796640495], [-27257501.133249283, -105138707.76143688, 136648.64632666996], [136218107.41590756, -65464574.01060961, -33.716785529282134], [-342325757.60001147, 705145670.9387193, 4744348.356803445], [-778750142.6280667, -1267778833.6544483, 53036715.124198124]]}   # date (JD e tempi di volo in giorni), costo e posizioni dei pianeti della pagina, km
seq = ['earth', 'venus', 'venus', 'earth', 'jupiter', 'saturn']
MU = {'venus': 324858.59, 'earth': 398600.4418, 'jupiter': 126686534.0, 'saturn': 37931207.0}
R = {'venus': 6051.8, 'earth': 6378.137, 'jupiter': 71492.0, 'saturn': 60268.0}
x = page['x']; jd = [x[0]]
for t in x[1:]: jd.append(jd[-1] + t)
pl = {k: pk.planet(pk.udpla.jpl_lp(k)) for k in set(seq)}
st = []
for k, j in zip(seq, jd):
    ep = pk.epoch(j - 2451544.5, pk.epoch.julian_type.MJD2000)
    r, v = pl[k].eph(ep); st.append((np.array(r) / 1e3, np.array(v) / 1e3))
# posizioni: pykep contro la pagina
dpos = max(np.linalg.norm(st[i][0] - np.array(page['r'][i])) for i in range(len(seq)))
legs = []
for i in range(len(seq) - 1):
    L = pk.lambert_problem(st[i][0] * 1e3, st[i + 1][0] * 1e3, (jd[i + 1] - jd[i]) * 86400, pk.MU_SUN, False, 0)
    legs.append((np.array(L.v0[0]) / 1e3, np.array(L.v1[0]) / 1e3))
out = {'dpos_km': dpos}
vdep = np.linalg.norm(legs[0][0] - st[0][1]); out['v_dep'] = vdep
fb = []
for i in range(1, len(seq) - 1):
    k = seq[i]; mu = MU[k]; vin = legs[i - 1][1] - st[i][1]; vout = legs[i][0] - st[i][1]
    a, b = np.linalg.norm(vin), np.linalg.norm(vout); d = math.acos(np.dot(vin, vout) / a / b)
    f = lambda rp: math.asin(1 / (1 + rp * a * a / mu)) + math.asin(1 / (1 + rp * b * b / mu)) - d
    lo, hi = 1e-6, 1e12
    for _ in range(300):
        m = math.sqrt(lo * hi)
        if f(m) > 0: lo = m
        else: hi = m
    rp = math.sqrt(lo * hi); dv = abs(math.sqrt(b * b + 2 * mu / rp) - math.sqrt(a * a + 2 * mu / rp))
    fb.append({'pl': k, 'vin': a, 'vout': b, 'delta_deg': math.degrees(d), 'rp': rp, 'h': rp - R[k], 'dv': dv})
out['fb'] = fb
va = np.linalg.norm(legs[-1][1] - st[-1][1]); rp, e = 108950.0, 0.98; mu = MU['saturn']
out['v_arr'] = va; out['dv_arr'] = abs(math.sqrt(va * va + 2 * mu / rp) - math.sqrt(mu * (1 + e) / rp))
out['totale'] = out['v_dep'] + sum(f['dv'] for f in out['fb']) + out['dv_arr']
out['totale_pagina'] = page['f']
print(json.dumps(out, indent=1))

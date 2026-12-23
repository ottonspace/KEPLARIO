#!/usr/bin/env python3
"""Prove di strumenti/aggiorna_gcat.py e data/gcat.json senza rete.   Uso: python3 strumenti/prove/prova_gcat.py

1. Date del GCAT.   2. Lettura dei due TSV: solo carichi utili, tipi di missione, forme, stime.
3. Unione con il SATCAT: masse e dimensioni, orbita di lavoro per i rientrati e di oggi per gli altri, ore, altri nomi.
4. GCAT muto: le sue colonne restano quelle del file precedente.   5. Sonde.   6. Il file pubblicato.
"""
import contextlib, io, json, pathlib, sys

SITO = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SITO / 'strumenti'))
import aggiorna_gcat as G

# ---- 1. date
d1, h1 = G.parse_data_gcat('1957 Oct  4 1933')
assert h1 and abs(d1 - (276 + (19 * 60 + 33) / 1440.0)) < 0.002, (d1, h1)
d2, h2 = G.parse_data_gcat('1958 Jan  4?')
assert not h2 and abs(d2 - 368.0) < 0.002, (d2, h2)
d3, h3 = G.parse_data_gcat('1964 Mar')
assert not h3 and d3 > 2500, (d3, h3)
assert G.parse_data_gcat('-') == (None, False)
print('1. date del GCAT: ok')

# ---- 2. TSV
HDR_S = '#JCAT\tSatcat\tLaunch_Tag\tPiece\tType\tName\tPLName\tLDate\tParent\tSDate\tPrimary\tDDate\tStatus\tDest\tOwner\tState\tManufacturer\tBus\tMotor\tMass\tMassFlag\tDryMass\tDryFlag\tTotMass\tTotFlag\tLength\tLFlag\tDiameter\tDFlag\tSpan\tSpanFlag\tShape\tODate\tPerigee\tPF\tApogee\tAF\tInc\tIF\tOpOrbit\tOQUAL\tAltNames'
HDR_P = '#JCAT\tPiece\tName\tLDate\tTLast\tTOp\tTDate\tTF\tProgram\tPlane\tAtt\tMvr\tClass\tCategory\tResult\tControl\tDiscipline\tUNState\tUNReg\tUNPeriod\tUNPerigee\tUNApogee\tUNInc\tDispEpoch\tDispPeri\tDispApo\tDispInc\tComment'


def sat(n, sigla, tipo, nome, inizio, fine, massa, secca, lung, diam, span, forma, hp, ha, inc, stima=''):
    return '\t'.join(['S%05d' % n, '%05d' % n, sigla[:8], sigla, tipo, nome, '-', inizio[:11], '-', inizio, 'Earth', fine, 'R' if fine != '-' else 'O', '-', 'X', 'X', 'X', '-', '-', str(massa), stima,
                      str(secca), '', str(massa), '', str(lung), stima, str(diam), '', str(span), '', forma, inizio[:11], str(hp), '', str(ha), '', str(inc), '', 'LEO', '-', '-'])


def carico(n, nome, cat):
    return '\t'.join(['S%05d' % n, '-', nome, '-', '-', '-', '-', '-', '-', '-', '-', '-', 'C', cat] + ['-'] * 14)


SAT_FX = '\n'.join([HDR_S, '# Updated 2026 Dec 19',
                    sat(1, '1957 ALP 1', 'R2', '8K71PS Stage 2', '1957 Oct  4 1933', '1957 Dec  1', 7790, 7790, 28, 2.6, 28, 'Cyl', 214, 938, 65.1),
                    sat(5, '1958 BET 2', 'P', 'Vanguard I', '1958 Mar 17 1224', '-', 2, 2, 0.2, 0.2, 0.9, 'Sphere + 6 Ant', 654, 3969, 34.25),
                    sat(103, '1961 MU 1', 'P', 'Vostok', '1961 Apr 12 0607', '1961 Apr 12 0755', 4725, 4725, 4.4, 2.4, 2.4, 'Sphere', 169, 315, 64.95),
                    sat(33053, '2008-029A', 'P', 'GLAST', '2008 Jun 11 1720', '-', 4303, 3950, 2.8, 2.5, 15.0, 'Box + 2 Pan', 542, 561, 25.6),
                    sat(41335, '2016-011A', 'P', 'Sentinel-3A', '2016 Feb 16 1857', '-', 1150, 1020, 3.7, 2.2, 13, 'Box + Pan', 800, 803, 98.6, '?'),
                    sat(22000, '1992-030A', 'P', 'Radar spia', '1992 Jun  1 1000', '1999 Mar  3 0412:30', 14500, 0, 13, 4.4, 50, 'Cyl', 660, 672, 68.0),
                    sat(10321, '1977-084A', 'P', 'Voyager 1', '1977 Sep  5 1256', '-', 825, 722, 0.5, 1.8, 53, 'Dec + Ant', 0, 0, 0)])
PS_FX = '\n'.join([HDR_P, carico(5, 'Vanguard I', 'GEOD'), carico(103, 'Vostok 1', 'SS'), carico(33053, 'Fermi Gamma-ray Space Telescope', 'AST'),
                   carico(41335, 'Sentinel-3A', 'EOSCI/MET'), carico(22000, 'ONYX 2', 'IMG-R*'), carico(10321, 'Voyager 1', 'PLAN')])
per_norad, per_sigla = G.leggi_gcat(SAT_FX, PS_FX)
assert set(per_norad) == {5, 103, 33053, 41335, 22000, 10321}, sorted(per_norad)
f = per_norad[33053]
assert (f['massa'], f['secca'], f['lung'], f['diam'], f['span'], f['forma'], f['stima']) == (4303, 3950, 2.8, 2.5, 15.0, 'b', 0), f
assert per_norad[5]['forma'] == 'a' and per_norad[41335]['stima'] == 3 and per_norad[10321]['orbita'] is None
assert [G.mappa_categoria(c, 'X') for c in ('IMG-R*', 'IMG', 'EOSCI/MET', 'SS', 'SIG?', 'PLAN', 'MET-RO')] == [5, 4, 6, 0, 9, 7, 3] and G.mappa_categoria('', 'NAVSTAR 1') == 2
print('2. TSV del GCAT (carichi utili, tipi, forme, stime): ok')


# ---- 3. unione
def riga(n, sigla, nome, lancio, fine, hp, ha, inc, tipo='PAY'):
    return {'OBJECT_NAME': nome, 'OBJECT_ID': sigla, 'NORAD_CAT_ID': str(n), 'OBJECT_TYPE': tipo, 'ORBIT_CENTER': 'EA', 'LAUNCH_DATE': lancio, 'DECAY_DATE': fine, 'PERIOD': '95.5',
            'APOGEE': str(ha), 'PERIGEE': str(hp), 'INCLINATION': str(inc), 'OWNER': 'US'}


CAT = [riga(5, '1958-002B', 'VANGUARD 1', '1958-03-17', '', 648, 3822, 34.25), riga(103, '1961-012A', 'VOSTOK 1', '1961-04-12', '1961-04-12', 169, 315, 64.95),
       riga(33053, '2008-029A', 'FGRST (GLAST)', '2008-06-11', '', 507, 523, 25.58), riga(22000, '1992-030A', 'USA 81', '1992-06-01', '1999-03-03', 110, 115, 67.9),
       riga(70000, '2026-300A', 'NUOVISSIMO', '2026-12-10', '', 500, 510, 97.4), riga(70001, '2026-300B', 'DETRITO', '2026-12-10', '', 500, 510, 97.4, 'DEB')]
doc = G.costruisci(CAT, per_norad, {}, '2026-12-23')
per = {r[0]: r for r in doc['rows']}
assert set(per) == {5, 103, 33053, 22000, 70000} and doc['v'] == 2 and doc['gcat'] is True
fermi = per[33053]
assert fermi[2] == 'FGRST (GLAST)' and fermi[5:9] == [507, 523, 2558, 7] and fermi[10:18] == [4303, 28, 25, 150, 'b', 3950, 0, 'Fermi Gamma-ray Space Telescope'], fermi
assert abs(fermi[3] % 1 - (17 * 60 + 20) / 1440) < 0.001                               # l'ora del lancio dal GCAT
onice = per[22000]
assert onice[5:9] == [660, 672, 6800, 5] and onice[10] == 14500 and abs(onice[4] % 1 - (4 * 60 + 12.5) / 1440) < 0.001 and onice[17] == 'ONYX 2', onice
noaa12, cgro = (G.costruisci([riga(n, c, x, '1991-05-14', '', 800, 820, i)], None, {})['rows'][0] for n, c, x, i in ((21263, '1991-032A', 'NOAA 12', 98.6), (21225, '1991-027B', 'CGRO', 28.5)))
assert noaa12[2] == 'NOAA 12' and noaa12[7] == 9860 and cgro[2] == 'Compton GRO' and cgro[5] == 445                             # la tabella a mano va per sigla, non per numero
assert per[103][2] == 'Vostok 1 (Gagarin)' and per[103][4] > per[103][3] and per[70000][10:] == [0, 0, 0, 0, 'b'], per[70000]
print('3. SATCAT + GCAT: Fermi 4303 kg, orbita di lavoro per i rientrati, ore e altri nomi: ok')

# ---- 4. GCAT muto
senza = {r[0]: r for r in G.costruisci(CAT + [riga(70002, '2026-301A', 'ARRIVATO DOPO', '2026-12-20', '', 500, 510, 53)], None, doc, '2026-12-30')['rows']}
assert senza[33053][10:18] == fermi[10:18] and senza[33053][8] == 7 and senza[70002][10] == 0 and G.costruisci(CAT, None, doc)['gcat'] is True
assert G.costruisci(CAT, None, {})['gcat'] is False
print('4. senza GCAT le masse restano quelle di prima: ok')

# ---- 5. sonde
with contextlib.redirect_stdout(io.StringIO()):
    so = G.misure_sonde(per_sigla, [{'id': 'NUOVA', 'cospar': '2016-011A'}])
assert so == {'VGR1': [825, 722, 5, 18, 530, 'b', 0], 'NUOVA': [1150, 1020, 37, 22, 130, 'b', 3]}, so
import aggiorna_sonde as S
assert {s['id'] for s in S.SONDE_FISSE} <= set(G.SIGLE_SONDE), {s['id'] for s in S.SONDE_FISSE} - set(G.SIGLE_SONDE)
print('5. masse delle sonde per sigla COSPAR, una per ogni sonda della pagina: ok')

# ---- 6. file pubblicato
doc = json.loads((SITO / 'data' / 'gcat.json').read_text(encoding='utf-8'))
rows = doc['rows']
assert doc['v'] in (1, 2) and len(rows) > 15000, len(rows)
by_n = {r[0]: r for r in rows if r[0] > 0}
assert doc['v'] == 1 or by_n[21263][2] == 'NOAA 12'
for nid, kw in [(2, 'Sputnik 1'), (4, 'Explorer'), (5, 'Vanguard'), (103, 'Vostok 1'), (6633, 'Skylab'), (16609, 'Mir')]:
    assert nid in by_n and kw.lower() in by_n[nid][2].lower(), (nid, by_n.get(nid))
for r in rows:
    assert r[5] <= r[6] + 1 and 0 <= r[7] <= 18000 and (r[4] == 0 or r[4] >= r[3]) and 0 <= r[8] <= 11, r
if doc['v'] == 2 and doc['gcat']:
    assert abs(by_n[33053][10] - 4303) < 300, by_n[33053]                                # Fermi
    inorbita = [r for r in rows if r[4] == 0]
    assert sum(1 for r in inorbita if r[10]) > 0.8 * len(inorbita)
    assert len(doc['sonde']) > 70 and 700 < doc['sonde']['VGR1'][0] < 900
print('6. data/gcat.json (versione %d, %d carichi utili): ok' % (doc['v'], len(rows)))
print('Tutte le prove GCAT passate.')

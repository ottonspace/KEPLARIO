#!/usr/bin/env python3
"""Prove di strumenti/aggiorna_gcat.py e data/gcat.json senza rete."""
import json, pathlib, sys

SITO = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SITO / 'strumenti'))
import aggiorna_gcat as G

# 1. Parsing date GCAT
d1, h1 = G.parse_data_gcat('1957 Oct  4 1933')
assert h1 and abs(d1 - (276 + (19 * 60 + 33) / 1440.0)) < 0.002, (d1, h1)
d2, h2 = G.parse_data_gcat('1958 Jan  4?')
assert not h2 and abs(d2 - 368.0) < 0.002, (d2, h2)
d3, h3 = G.parse_data_gcat('1964 Mar')
assert not h3 and d3 > 2500, (d3, h3)
assert G.parse_data_gcat('-') == (None, False)
print('1. Parsing date GCAT: ok')

# 2. Fixture TSV sintetica (Sputnik 1 + Vostok 1 + scarto stadio R2)
HDR_S = '#JCAT\tSatcat\tLaunch_Tag\tPiece\tType\tName\tPLName\tLDate\tParent\tSDate\tPrimary\tDDate\tStatus\tDest\tOwner\tState\tManufacturer\tBus\tMotor\tMass\tMassFlag\tDryMass\tDryFlag\tTotMass\tTotFlag\tLength\tLFlag\tDiameter\tDFlag\tSpan\tSpanFlag\tShape\tODate\tPerigee\tPF\tApogee\tAF\tInc\tIF\tOpOrbit\tOQUAL\tAltNames'
HDR_P = '#JCAT\tPiece\tName\tLDate\tTLast\tTOp\tTDate\tTF\tProgram\tPlane\tAtt\tMvr\tClass\tCategory\tResult\tControl\tDiscipline\tUNState\tUNReg\tUNPeriod\tUNPerigee\tUNApogee\tUNInc\tDispEpoch\tDispPeri\tDispApo\tDispInc\tComment'
SAT_FX = '\n'.join([
    HDR_S,
    'S00001\t00001\t1957 ALP\t1957 ALP 1\tR2\t8K71PS Stage 2\t-\t1957 Oct  4\t-\t1957 Oct  4 1933\tEarth\t1957 Dec  1\tR\t-\tOKB1\tSU\tOKB1\t-\t-\t7790\t\t7790\t\t7800\t\t28.0\t\t2.6\t\t28.0\t\tCyl\t1957 Oct  4\t214\t\t938\t\t65.10\t\tLLEO/I\t-\t-',
    'S00002\t00002\t1957 ALP\t1957 ALP 2\tP\t1-y ISZ\tPS-1\t1957 Oct  4\tS00001\t1957 Oct  4 1933\tEarth\t1958 Jan  4?\tR\t-\tOKB1\tSU\tOKB1\tPS\t-\t84\t\t84\t\t84\t\t0.6\t\t0.6\t\t2.9\t\tSphere + Ant\t1957 Oct  4\t214\t\t938\t\t65.10\t\tLLEO/I\t-\t-',
    'S00103\t00103\t1961 MU 1\t1961 MU 1\tP\tVostok\tVostok 3KA-3\t1961 Apr 12\t-\t1961 Apr 12 0607\tEarth\t1961 Apr 12 0755\tR\t-\tOKB1\tSU\tOKB1\tVostok\t-\t4725\t\t4725\t\t4725\t\t4.4\t\t2.4\t\t2.4\t\tSphere\t1961 Apr 12\t169\t\t315\t\t64.95\t\tLEO/I\t-\t-',
])
PS_FX = '\n'.join([
    HDR_P,
    'S00002\t1957 ALP 2\tFirst Sputnik\t1957 Oct  4\t-\t-\t-\t-\tSputnik\t-\t-\t-\tC\tTECH\tS\t-\tENV\tSU\t-\t-\t227\t947\t65.1\t-\t0\t0\t0\tFirst Earth satellite',
    'S00103\t1961 MU 1\tVostok 1\t1961 Apr 12\t-\t-\t-\t-\tVostok\t-\t-\t-\tC\tHSF\tS\t-\tHSF\tSU\t-\t-\t169\t315\t64.95\t-\t0\t0\t0\tFirst human spaceflight',
])
doc_fx = G.costruisci_gcat(SAT_FX, PS_FX, '2026-12-09')
assert len(doc_fx['rows']) == 2, doc_fx['rows']
sp = doc_fx['rows'][0]
assert sp[0] == 2 and sp[2] == 'Sputnik 1 (PS-1)' and sp[14] == 'a', sp
vo = doc_fx['rows'][1]
assert vo[0] == 103 and vo[8] == 0 and vo[4] > vo[3], vo
print('2. Fixture TSV (Sputnik 1, Vostok 1, esclusione R2): ok')

# 3. Controllo file pubblicato data/gcat.json
p = SITO / 'data' / 'gcat.json'
assert p.exists(), 'Manca data/gcat.json'
doc = json.loads(p.read_text(encoding='utf-8'))
rows = doc['rows']
assert doc['v'] == 1 and len(rows) > 15000, len(rows)
by_n = {r[0]: r for r in rows if r[0] > 0}
for nid, kw in [(2, 'Sputnik 1'), (4, 'Explorer'), (5, 'Vanguard'), (103, 'Vostok 1'), (6633, 'Skylab'), (16609, 'Mir')]:
    assert nid in by_n, f'Manca NORAD {nid}'
    assert kw.lower() in by_n[nid][2].lower(), (nid, by_n[nid][2])
for r in rows:
    assert r[5] <= r[6] + 1, ('hp > ha', r)
    assert 0 <= r[7] <= 18000, ('inc', r)
    assert r[4] == 0 or r[4] >= r[3], ('dDay < lDay', r)
print('3. data/gcat.json (%d carichi utili, Sputnik 1..2026): ok' % len(rows))
print('Tutte le prove GCAT passate.')

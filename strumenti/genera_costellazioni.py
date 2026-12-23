#!/usr/bin/env python3
"""Scrive data/costellazioni.json: linee e nomi delle costellazioni e i nomi delle stelle più brillanti, per la mappa del cielo di «Stasera sopra di te».

Fonte delle costellazioni: d3-celestial di Olaf Frohn (licenza BSD a 3 clausole, https://github.com/ofrohn/d3-celestial), pacchetto npm d3-celestial 0.7.35:
data/constellations.lines.json e data/constellations.json. I nomi italiani sono i suoi, corretti dove serve; in inglese si usano quelli dell'Unione
Astronomica Internazionale. I nomi delle stelle si appoggiano alla stella giusta di data/stars.json, trovata per posizione (J2000) e luminosità.

    npm pack d3-celestial@0.7.35 && tar -xzf d3-celestial-0.7.35.tgz
    python3 strumenti/genera_costellazioni.py package/data

Il file: {"c": [[sigla, nome italiano, nome dell'IAU, importanza 1-3, AR e Dec del nome, [[AR, Dec, AR, Dec, …], …]], …], "s": [[nome italiano, nome inglese, AR, Dec], …]}, gradi.
"""
import json, math, pathlib, sys

RADICE = pathlib.Path(__file__).resolve().parent.parent
ITALIANO = {'Aps': 'Uccello del Paradiso', 'Aql': 'Aquila', 'Ara': 'Altare', 'Boo': 'Boote', 'CVn': 'Cani da Caccia', 'CMa': 'Cane Maggiore', 'CMi': 'Cane Minore',
            'Com': 'Chioma di Berenice', 'CrA': 'Corona Australe', 'CrB': 'Corona Boreale', 'Crv': 'Corvo', 'Cru': 'Croce del Sud', 'Del': 'Delfino', 'Equ': 'Cavallino',
            'Lyr': 'Lira', 'Oph': 'Ofiuco', 'Ori': 'Orione', 'PsA': 'Pesce Australe', 'Pup': 'Poppa', 'Sge': 'Freccia', 'Sgr': 'Sagittario', 'Sco': 'Scorpione',
            'Cas': 'Cassiopea', 'Cae': 'Bulino', 'Eri': 'Eridano', 'Hya': 'Idra', 'Hyi': 'Idra Maschio', 'Vol': 'Pesce Volante', 'LMi': 'Leone Minore',
            'Ser': 'Serpente', 'Tri': 'Triangolo', 'TrA': 'Triangolo Australe', 'UMa': 'Orsa Maggiore', 'UMi': 'Orsa Minore', 'Vel': 'Vele', 'Vul': 'Volpetta'}
# nome italiano, inglese, AR e Dec J2000 in gradi (arrotondate), magnitudine: la stella esatta si prende da stars.json
STELLE = [('Sirio', 'Sirius', 101.29, -16.72, -1.46), ('Canopo', 'Canopus', 95.99, -52.70, -0.72), ('Rigil Kentaurus', 'Rigil Kentaurus', 219.90, -60.84, -0.1),
          ('Arturo', 'Arcturus', 213.92, 19.18, -0.04), ('Vega', 'Vega', 279.23, 38.78, 0.03), ('Capella', 'Capella', 79.17, 46.00, 0.08), ('Rigel', 'Rigel', 78.63, -8.20, 0.12),
          ('Procione', 'Procyon', 114.83, 5.22, 0.38), ('Achernar', 'Achernar', 24.43, -57.24, 0.46), ('Betelgeuse', 'Betelgeuse', 88.79, 7.41, 0.5), ('Hadar', 'Hadar', 210.96, -60.37, 0.61),
          ('Altair', 'Altair', 297.70, 8.87, 0.77), ('Aldebaran', 'Aldebaran', 68.98, 16.51, 0.85), ('Antares', 'Antares', 247.35, -26.43, 0.96), ('Spica', 'Spica', 201.30, -11.16, 0.98),
          ('Polluce', 'Pollux', 116.33, 28.03, 1.14), ('Fomalhaut', 'Fomalhaut', 344.41, -29.62, 1.16), ('Deneb', 'Deneb', 310.36, 45.28, 1.25), ('Acrux', 'Acrux', 186.65, -63.10, 1.0),
          ('Regolo', 'Regulus', 152.09, 11.97, 1.35), ('Castore', 'Castor', 113.65, 31.89, 1.58), ('Polare', 'Polaris', 37.95, 89.26, 2.02), ('Algol', 'Algol', 47.04, 40.96, 2.12)]


def distanza(a1, d1, a2, d2):
    a1, d1, a2, d2 = map(math.radians, (a1, d1, a2, d2))
    return math.degrees(math.acos(max(-1, min(1, math.sin(d1) * math.sin(d2) + math.cos(d1) * math.cos(d2) * math.cos(a1 - a2)))))


def main():
    da = pathlib.Path(sys.argv[1])
    linee = {f['id']: f for f in json.loads((da / 'constellations.lines.json').read_text(encoding='utf-8'))['features']}
    nomi = {}
    for f in json.loads((da / 'constellations.json').read_text(encoding='utf-8'))['features']:
        nomi.setdefault(f['id'], f)                                  # il Serpente è in due parti: vale il primo nome
    ar = lambda x: round(x % 360, 2)
    c = []
    for sigla in sorted(linee):
        p, g = nomi[sigla]['properties'], nomi[sigla]['geometry']['coordinates']
        c.append([sigla, ' '.join((ITALIANO.get(sigla) or p['it']).split()), p['name'].replace(' Caput', ''), int(p['rank']), ar(g[0]), round(g[1], 2),
                  [[v for q in l for v in (ar(q[0]), round(q[1], 2))] for l in linee[sigla]['geometry']['coordinates']]])
    dati = json.loads((RADICE / 'data' / 'stars.json').read_text(encoding='utf-8'))
    stelle = [dati[i:i + 4] for i in range(0, len(dati), 4)]
    s = []
    for it, en, a, d, m in STELLE:
        q = min((x for x in stelle if abs(x[2] - m) < 0.8 and abs(x[1] - d) < 0.5), key=lambda x: distanza(a, d, x[0], x[1]))
        assert distanza(a, d, q[0], q[1]) < 0.1, (it, q)
        s.append([it, en, q[0], q[1]])
    f = RADICE / 'data' / 'costellazioni.json'
    f.write_text(json.dumps({'c': c, 's': s}, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('data/costellazioni.json: %d costellazioni, %d stelle con il nome, %.0f kB' % (len(c), len(s), f.stat().st_size / 1000))


if __name__ == '__main__':
    main()

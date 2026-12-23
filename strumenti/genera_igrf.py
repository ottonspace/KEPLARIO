#!/usr/bin/env python3
"""Scrive data/igrf.json: tutti i coefficienti del campo magnetico terrestre IGRF-14, dal 1900 al 2030, un anno ogni cinque.

Fonte: IGRF-14 (IAGA, novembre 2024), file IGRF14.shc, https://doi.org/10.5281/zenodo.14012302; lo stesso file sta nel pacchetto Python
ppigrf. Fra un'epoca e l'altra i coefficienti cambiano in modo lineare, come prescrive l'IGRF; il 2030 è il 2025 più cinque anni della variazione
prevista. Fino al 1995 il modello arriva al grado 10, dal 2000 al 13.
La pagina ha già in sé il 2025 e il 2030 e carica questo file solo quando l'orologio va prima del 2025.

Uso: python3 strumenti/genera_igrf.py IGRF14.shc          (il modello cambia ogni cinque anni: IGRF-15 è atteso a fine 2029)
Formato: {"anni": [...], "c": [[g10, g11, h11, g20, g21, h21, ...], ...]} in nT, un elenco per epoca, fino all'ultimo grado diverso da zero.
"""
import json, pathlib, sys

RADICE = pathlib.Path(__file__).resolve().parent.parent


def leggi_shc(testo):
    righe = [r for r in testo.splitlines() if r.strip() and not r.startswith('#')]
    anni = [float(x) for x in righe[1].split()]
    c = {}
    for r in righe[2:]:
        p = r.split()
        c[int(p[0]), int(p[1])] = [float(x) for x in p[2:]]
    return anni, c


def componi(anni, c):
    grado = max(n for n, _ in c)
    ordine = [(n, m * s) for n in range(1, grado + 1) for m in range(n + 1) for s in ((1, -1) if m else (1,))]
    out = []
    for k in range(len(anni)):
        v = [c[nm][k] for nm in ordine]
        while v and v[-1] == 0:
            v.pop()
        n = next(n for n in range(1, grado + 1) if n * (n + 2) >= len(v))             # tutto il grado, anche se finisce con uno zero
        out.append([int(x) if x == int(x) else x for x in [c[nm][k] for nm in ordine[:n * (n + 2)]]])
    return {'fonte': 'IGRF-14 (IAGA 2024), doi:10.5281/zenodo.14012302', 'anni': [int(a) for a in anni], 'c': out}


if __name__ == '__main__':
    doc = componi(*leggi_shc(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8')))
    f = RADICE / 'data' / 'igrf.json'
    f.write_text(json.dumps(doc, separators=(',', ':'), ensure_ascii=False) + '\n', encoding='utf-8')
    print('Scritto %s: %d epoche dal %d al %d, da %d a %d coefficienti, %.0f kB' % (f, len(doc['anni']), doc['anni'][0], doc['anni'][-1], len(doc['c'][0]), len(doc['c'][-1]), f.stat().st_size / 1024))

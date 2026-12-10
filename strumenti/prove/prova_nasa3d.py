#!/usr/bin/env python3
"""Prove di strumenti/modelli/controlla_nasa3d.py senza rete: lettura dei titoli, abbinamento ai veicoli, file .glb nelle pagine.
Uso: python3 strumenti/prove/prova_nasa3d.py"""
import json, pathlib, sys

SITO = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SITO / 'strumenti' / 'modelli'))
import controlla_nasa3d as C

errori = 0


def controlla(cond, testo):
    global errori
    print(('ok    ' if cond else 'ERRORE ') + testo)
    errori += 0 if cond else 1


controlla(C.pulisci_titolo('Transiting Exoplanet Survey Satellite (TESS) (B) 3D Model') == ('Transiting Exoplanet Survey Satellite', ['TESS'], 'B'), 'titolo con sigla e variante')
sat = {'MMS 1', 'MMS 2', 'MMS 3', 'MMS 4', 'TERRA', 'GALILEO-FM2'}
sonde = {'WIND': 'Wind', 'ROMAN': 'Nancy Grace Roman', 'GALILEO': 'Galileo', 'VGR1': 'Voyager 1'}
b, _ = C.abbina('Nancy Grace Roman Space Telescope (A) 3D Model', sat, sonde)
controlla(b == ('sonda', 'ROMAN', 'Nancy Grace Roman'), 'Roman abbinato alla sonda scoperta: %s' % (b,))
b, _ = C.abbina('Magnetospheric Multiscale (MMS) (A) 3D Model', sat, sonde)
controlla(b is not None and b[0] == 'sat' and all(__import__('re').search(b[1], n) for n in ('MMS 1', 'MMS 4')), 'MMS: una regola per tutta la famiglia: %s' % (b,))
b, _ = C.abbina('Galileo 3D Model', sat, sonde)
controlla(b == ('sonda', 'GALILEO', 'Galileo'), 'Galileo è la sonda, non i satelliti di navigazione')
b, _ = C.abbina('Voyager Probe (B) 3D Model', sat, sonde)
controlla(b is None, 'nessun abbinamento incerto (Voyager Probe non vuol dire Voyager 1)')
controlla(C.pulisci_titolo('Nancy Grace Roman Space Telescope 3D Model (A)')[::2] == ('Nancy Grace Roman Space Telescope', 'A'), 'variante scritta dopo "3D Model"')
b, _ = C.abbina('Hammer 3D Model', sat | {'HAMMER'}, sonde)
controlla(b is None, 'una parola sola non basta per un satellite (Hammer è un attrezzo)')
html = json.loads((SITO / 'strumenti' / 'prove' / 'dati' / 'nasa3d_voci.json').read_text(encoding='utf-8'))
roman = next(v for v in html if v['slug'] == 'nancy-grace-roman-space-telescope-a')['html']
controlla(C.GLB.findall(roman) == ['https://assets.science.nasa.gov/content/dam/science/cds/3d/resources/model/nancy-grace-roman-space-telescope-(a)/Nancy%20Grace%20Roman%20Space%20Telescope%20(A).glb'],
          'indirizzo del .glb con parentesi e spazi, senza parametri')
stl = next(v for v in html if v['slug'] == 'nancy-grace-roman-space-telescope')['html']
controlla(C.GLB.findall(stl) == [], 'un .stl da stampa non conta come modello')
s, r = C.gia_con_modello()
controlla('JWST' in s and 'TESS' in s and any(x.search('HST') for x in r), 'modelli già scelti a mano letti dalla pagina (%d sonde, %d regole)' % (len(s), len(r)))
print('Tutto bene.' if not errori else '%d errori.' % errori)
sys.exit(1 if errori else 0)

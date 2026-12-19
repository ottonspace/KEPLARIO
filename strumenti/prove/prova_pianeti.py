#!/usr/bin/env python3
"""Prova delle effemeridi JPL dei pianeti nella pagina Orbite e manovre (orbite.html), in un browser vero e senza rete esterna.

La prova interna della pagina (orbite.html?test, lanciata da prova_asteroidi.py) confronta già i file con DE440 e con Horizons.
Qui si guarda la pagina come la usa una persona, con l'indirizzo che contiene i dati:
1. «Tra pianeti» con le finestre di Mars Express: la pagina scarica solo i file della Terra e di Marte del 2000–2050 e il minimo
   del porkchop è 5,6675 km/s (con DE440).
2. Le stesse finestre in inglese: stesso minimo, testi in inglese.
3. «Sorvolo di un pianeta» con la data (Rosetta alla Terra, 4 marzo 2005): velocità e distanza dal Sole della Terra sono quelle di
   JPL Horizons a quell'ora (30,037949 km/s e 0,991585 UA), alle cifre che la pagina mostra.
4. Date fuori dal 1800–2200: la pagina lo dice, segna i campi e non scarica nulla.
5. Un file che non arriva (risposta 404 simulata, in un contesto a parte): la pagina lo dice e non ha errori JavaScript.
Uso: python3 strumenti/prove/prova_pianeti.py CARTELLA_DEL_SITO CARTELLA_DELLE_SCHERMATE
"""
import re, sys, pathlib
from playwright.sync_api import sync_playwright
from comune import ARGOMENTI_CHROMIUM, avvia_server, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1]).resolve(); OUT = pathlib.Path(sys.argv[2]).resolve(); OUT.mkdir(parents=True, exist_ok=True)
PORT, srv = avvia_server(SITO, 8784)
URL = f'http://localhost:{PORT}/'
MEX = '#m=man&mv=ipl&pdep=earth&parr=mars&pd0=2003-04-01&pd1=2003-08-01&pa0=2003-09-01&pa1=2004-03-01&pobj=sum'
ROSETTA = '#m=man&mv=fly&fpl=earth&fvm=eph&fdt=2005-03-04&fvi=3.863&fphi=30&fh=1956'
FUORI = '#m=man&mv=ipl&pdep=earth&parr=mars&pd0=1799-06-01&pd1=1799-08-01&pa0=1800-01-01&pa1=1800-06-01&pobj=sum'
# la riga dei risultati che si cerca: nome (in italiano o in inglese) seguito dal valore
FINITO = "() => PK.done && /Δv totale|Total Δv/.test(document.getElementById('mo1').innerText)"
R = {}


def numero(testo):
    return float(testo.replace('\u202f', '').replace('\u00a0', '').replace(' ', '').replace(',', '.').replace('−', '-'))


def riga(testo, nome):
    """Il primo numero che segue nome nel testo delle tabelle dei risultati."""
    m = re.search(re.escape(nome) + r'[^\d−-]*([−-]?[\d\u202f\u00a0 ]+(?:[.,]\d+)?)', testo)
    assert m, ('riga non trovata', nome, testo[:400])
    return numero(m.group(1))


def pianeti(lista):
    return sorted({u.split('/data/pianeti/')[1] for u in lista if '/data/pianeti/' in u})


try:
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=ARGOMENTI_CHROMIUM)
        err = []
        for lingua, loc in (('it', 'it-IT'), ('en', 'en-US')):
            ctx = contesto(br, URL, viewport={'width': 1440, 'height': 900}, locale=loc)
            # ---- 1 e 2. «Tra pianeti», finestre di Mars Express
            pg = osserva(ctx.new_page(), URL, err)
            chieste = []
            pg.on('request', lambda r: chieste.append(r.url))
            pg.goto(URL + 'orbite.html' + ('?lang=en' if lingua == 'en' else '') + MEX, wait_until='load')
            pg.wait_for_function(FINITO)
            testo = pg.evaluate("document.getElementById('mo1').innerText")
            tot = riga(testo, 'Δv totale' if lingua == 'it' else 'Total Δv')
            R['Mars Express, ' + lingua] = {'Δv totale km/s': tot, 'file': pianeti(chieste)}
            assert abs(tot - 5.6675) <= 5e-4, ('minimo del porkchop', tot)
            assert pianeti(chieste) == ['earth_2000.json', 'mars_2000.json'], ('file dei pianeti scaricati', pianeti(chieste))
            assert ('Partenza' in testo) == (lingua == 'it') and ('Departure' in testo) == (lingua == 'en'), ('lingua dei risultati', testo[:200])
            pg.screenshot(path=str(OUT / ('tra-pianeti-' + lingua + '.png')))
            pg.close()
            ctx.close()

        ctx = contesto(br, URL, viewport={'width': 1440, 'height': 900}, locale='it-IT')
        # ---- 3. sorvolo con la data: la Terra di DE440 contro Horizons
        pg = osserva(ctx.new_page(), URL, err)
        chieste = []
        pg.on('request', lambda r: chieste.append(r.url))
        pg.goto(URL + 'orbite.html' + ROSETTA, wait_until='load')
        pg.wait_for_function("() => /Velocità del pianeta/.test(document.getElementById('mo2').innerText)")
        testo = pg.evaluate("document.getElementById('mo2').innerText")
        v = riga(testo, 'Velocità del pianeta V'); d = riga(testo, 'distanza dal Sole')
        R['Rosetta, Terra il 4 marzo 2005'] = {'V km/s': v, 'distanza UA': d, 'file': pianeti(chieste)}
        assert abs(v - 30.0379) <= 1.5e-4, ('velocità della Terra', v)              # Horizons: 30,037949 km/s
        assert abs(d - 0.9916) <= 1.5e-4, ('distanza della Terra dal Sole', d)     # Horizons: 0,991585 UA
        assert pianeti(chieste) == ['earth_2000.json'], ('file dei pianeti scaricati', pianeti(chieste))
        pg.screenshot(path=str(OUT / 'sorvolo-rosetta.png'))
        pg.close()

        # ---- 4. date fuori dal 1800–2200
        pg = osserva(ctx.new_page(), URL, err)
        chieste = []
        pg.on('request', lambda r: chieste.append(r.url))
        pg.goto(URL + 'orbite.html' + FUORI, wait_until='load')
        pg.wait_for_function("() => /1800 al 31 dicembre 2200/.test(document.getElementById('mmsg').innerText)")
        segnati = pg.evaluate("['pd0', 'pd1', 'pa0', 'pa1'].filter(id => document.getElementById(id).classList.contains('bad'))")
        R['date fuori'] = {'messaggio': pg.evaluate("document.getElementById('mmsg').innerText")[:120], 'campi segnati': segnati, 'file': pianeti(chieste)}
        assert segnati == ['pd0', 'pd1'], ('campi segnati', segnati)
        assert not pianeti(chieste), ('file scaricati con date fuori', pianeti(chieste))
        pg.close()
        ctx.close()

        # ---- 5. un file che non arriva: la pagina lo dice (contesto a parte: qui il 404 è voluto)
        ctx = contesto(br, URL, viewport={'width': 1440, 'height': 900}, locale='it-IT')
        ctx.route('**/data/pianeti/mars_2000.json', lambda r: r.fulfill(status=404, body='non trovato'))
        pg = ctx.new_page()
        eccezioni = []
        pg.on('pageerror', lambda e: eccezioni.append(str(e)[:300]))
        pg.goto(URL + 'orbite.html' + MEX, wait_until='load')
        pg.wait_for_function("() => /non si sono caricate/.test(document.getElementById('mmsg').innerText)")
        R['file che non arriva'] = pg.evaluate("document.getElementById('mmsg').innerText")[:160]
        assert 'Marte' in R['file che non arriva'] and 'HTTP 404' in R['file che non arriva'], R['file che non arriva']
        err.extend('eccezione JavaScript con il file mancante: ' + e for e in eccezioni)
        br.close()
finally:
    ferma_server(srv)
fine(R, err)

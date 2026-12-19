#!/usr/bin/env python3
"""Prova degli asteroidi nella «Missione con più sorvoli» (orbite.html), in un browser vero e senza rete esterna.

1. Prova interna della pagina (orbite.html?test): tutte le prove di selfTest(), comprese quelle degli asteroidi, che leggono
   i file pubblicati in data/asteroidi/ (campioni di Horizons scritti nei file, vettori di Horizons a ore UTC, Galileo).
2. L'esempio di Galileo con le ore vere, aperto come lo aprirebbe una persona (indirizzo con i dati): i numeri della tabella
   contro le velocità relative calcolate dalla traiettoria di Galileo di JPL Horizons (7,989 km/s a Gaspra, 12,383 km/s a Ida).
3. Ogni asteroide dell'indice compare nei menu dei corpi; scelto come sorvolo, il suo file si carica e la pagina dà un risultato.
Uso: python3 strumenti/prove/prova_asteroidi.py CARTELLA_DEL_SITO CARTELLA_DELLE_SCHERMATE
"""
import json, re, sys, pathlib
from playwright.sync_api import sync_playwright
from comune import ARGOMENTI_CHROMIUM, avvia_server, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1]).resolve(); OUT = pathlib.Path(sys.argv[2]).resolve(); OUT.mkdir(parents=True, exist_ok=True)
PORT, srv = avvia_server(SITO, 8783)
URL = f'http://localhost:{PORT}/'
GALILEO = ('#m=man&mv=mga&mgp1=earth&mgp2=a-951&mgp3=earth&mgp4=a-243&mgp5=&mgp6=&mgtm=fix&mgd1=1990-12-08T20:35'
           '&mgd2=1991-10-29T22:37&mgd3=1992-12-08T15:09&mgd4=1993-08-28T16:52&mgh3=200&mgam=none')
R = {}


def numero(testo):
    return float(testo.replace('\u202f', '').replace(' ', '').replace(',', '.').replace('−', '-'))


try:
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=ARGOMENTI_CHROMIUM)
        err = []
        ctx = contesto(br, URL, viewport={'width': 1440, 'height': 900}, locale='it-IT')
        # ---- 1. prova interna della pagina
        pg = osserva(ctx.new_page(), URL, err)
        righe = []
        pg.on('console', lambda m: righe.append(m.text) if m.text.startswith('selfTest') else None)
        pg.goto(URL + 'orbite.html?test', wait_until='load')
        for _ in range(240):                                  # fino a 2 minuti: le prove degli asteroidi aspettano i file
            if any(re.search(r'ALL OK|SOME CHECKS FAILED', r) for r in righe):
                break
            pg.wait_for_timeout(500)
        fallite = [r for r in righe if ' FAIL ' in r or r.startswith('selfTest FAIL')]
        R['prova interna'] = {'righe': len(righe), 'esito': next((r for r in righe if re.search(r'ALL OK|SOME CHECKS FAILED', r)), 'nessun esito'),
                              'fallite': fallite[:10], 'asteroidi': [r[9:160] for r in righe if re.search(r'asteroid|143506|Galileo|Gaspra|Ida|Ceres|TT − UTC|ΔT', r)]}
        assert any('ALL OK' in r for r in righe) and not fallite, R['prova interna']
        pg.close()

        # ---- 2. Galileo con le ore vere: tabella degli incontri
        pg = osserva(ctx.new_page(), URL, err)
        pg.goto(URL + 'orbite.html' + GALILEO, wait_until='load')
        pg.wait_for_function("document.getElementById('mgtab') && /Gaspra/.test(document.getElementById('mgtab').innerText) && /Ida/.test(document.getElementById('mgtab').innerText)")
        tab = pg.evaluate("""[...document.querySelectorAll('#mgtab table')].pop().innerText""")
        riga = {r.split('\t')[0].strip(): [c.strip() for c in r.split('\t')] for r in tab.split('\n') if '\t' in r}
        gas = next(v for k, v in riga.items() if 'Gaspra' in k); ida = next(v for k, v in riga.items() if 'Ida' in k)
        ter = next(v for k, v in riga.items() if k.startswith('Terra · sorvolo'))
        R['Galileo'] = {'Gaspra': gas, 'Terra': ter, 'Ida': ida}
        vi_gaspra, dv_gaspra, v_ida, quota_terra = numero(gas[2]), numero(gas[7]), numero(ida[2]), numero(ter[6])
        assert abs(vi_gaspra - 7.989) <= 0.01, ('v∞ a Gaspra', vi_gaspra)          # traiettoria JPL: 7,989 km/s
        assert 0 <= dv_gaspra <= 0.03, ('spinta a Gaspra', dv_gaspra)             # i due archi quasi si raccordano da soli
        assert abs(v_ida - 12.383) <= 0.01, ('v∞ a Ida', v_ida)                    # traiettoria JPL: 12,383 km/s
        assert 200 <= quota_terra <= 320, ('quota al secondo passaggio dalla Terra', quota_terra)   # la sonda passò a 302 km
        pg.screenshot(path=str(OUT / 'galileo.png'))
        pg.close()

        # ---- 3. ogni asteroide dell'indice: nel menu, scelto come sorvolo tra Terra e Marte, si carica e dà un risultato
        indice = json.loads((SITO / 'data' / 'asteroidi' / 'indice.json').read_text(encoding='utf-8'))['asteroidi']
        pg = osserva(ctx.new_page(), URL, err)
        pg.goto(URL + 'orbite.html#m=man&mv=mga&mgp1=earth&mgp2=a-143506&mgp3=mars&mgp4=&mgp5=&mgp6=&mgtm=fix'
                '&mgd1=2030-01-01T00:00&mgd2=2031-01-01T00:00&mgd3=2032-01-01T00:00&mgam=none', wait_until='load')
        menu = pg.evaluate("[...document.querySelectorAll('#mgp2 optgroup[data-ast] option')].map(o => o.value)")
        mancano = [i for i in indice if 'a-' + i not in menu]
        assert not mancano, ('asteroidi dell\'indice che mancano nel menu', mancano)
        risultati = {}
        # la pagina ricalcola 160 ms dopo la scelta (K.live) e poi scarica il file: fino ad allora resta il risultato
        # dell'asteroide di prima, quindi si aspetta la riga «<nome> · sorvolo 1» o un messaggio che nomina proprio questo asteroide
        for i in indice:
            pg.select_option('#mgp2', 'a-' + i)
            risultati[i] = pg.wait_for_function("""k => {
                const nome = mgName(k), tab = document.getElementById('mgtab').innerText, msg = document.getElementById('mmsg').innerText;
                if (/Carico le effemeridi|Loading the JPL/.test(msg)) return false;
                if (tab.includes(nome + ' · ') && /sorvolo 1|flyby 1/.test(tab)) return 'tabella';
                return msg.includes(nome) ? msg.slice(0, 120) : false;
            }""", arg='a-' + i).json_value()
        R['asteroidi nel menu'] = len(menu)
        R['asteroidi provati come sorvolo'] = risultati
        senza = {k: v for k, v in risultati.items() if v != 'tabella'}
        assert not senza, ('asteroidi senza risultato', senza)
        pg.screenshot(path=str(OUT / 'menu.png'))
        br.close()
finally:
    ferma_server(srv)
fine(R, err)

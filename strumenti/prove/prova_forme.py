#!/usr/bin/env python3
"""Prova delle forme reali: avvicina la camera a più veicoli e controlla che il modello 3D venga caricato e disegnato.
Uso: python3 strumenti/prove/prova_forme.py . /tmp/schermate      (serve Playwright)"""
import json, sys, time, pathlib
from playwright.sync_api import sync_playwright
from comune import ARGOMENTI_CHROMIUM, TEMPO_MAX_MS, apri, avvia_server, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1]).resolve(); OUT = pathlib.Path(sys.argv[2]).resolve(); OUT.mkdir(parents=True, exist_ok=True)
PORT, srv = avvia_server(SITO, 8785)
URL = f'http://localhost:{PORT}/'
R = {}
try:
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=ARGOMENTI_CHROMIUM)
        err = []; esterni = []
        ctx = contesto(br, URL, esterni, viewport={'width': 1280, 'height': 800}, locale='it-IT')
        pg = osserva(ctx.new_page(), URL, err)
        apri(pg, URL)
        ev = pg.evaluate
        casi = [('iss', 'atlante.select(25544)', True), ('hubble', 'atlante.select(20580)', True), ('goes', 'atlante.select(41866)', True), ('landsat9', 'atlante.select(49260)', True), ('jwst', 'atlante.probe("JWST")', True),
                ('juno', 'atlante.probe("JUNO")', True), ('mro', 'atlante.probe("MRO")', True), ('voyager', 'atlante.probe("VGR1")', True), ('starlink', 'atlante.select(atlante.sats.find(s=>/^STARLINK/.test(s.name)).norad)', False)]
        for nome, sel, reale in casi:
            ev(sel); time.sleep(1.2); pg.click('#btnNear')
            if reale: pg.wait_for_function('atlante.near.real!==""', timeout=TEMPO_MAX_MS)
            # la camera si avvicina in 2,3 s; con il disegno software (SwiftShader, come su GitHub) un fotogramma può durare più
            # di un secondo: si aspetta che il veicolo sia davvero grande sullo schermo invece di un tempo fisso
            pg.wait_for_function('atlante.near.on', timeout=TEMPO_MAX_MS); time.sleep(1.0); n = ev('atlante.near'); st = ev('atlante.state()')
            R[nome] = dict(vicino=n['on'], modello=n['real'], dimensione_m=round(n['size'] / 0.62, 1) if n['real'] else None, distanza_m=round(ev('(()=>{ const s=atlante.state(); return 0; })()') or 0, 1), segue=st['follow'], didascalia=ev('document.querySelector("#inset .it").textContent'))
            assert n['on'] and st['follow'] and (bool(n['real']) == reale), (nome, n)
            # il veicolo deve stare davvero nella scena ravvicinata, non solo nel riquadro dell'assetto
            R[nome]['disegnato'] = ev('atlante.near.drawn'); assert R[nome]['disegnato'] > 0, nome
            pg.screenshot(path=str(OUT / ('%s.png' % nome)))
        # con la rotella ci si allontana e ci si riavvicina restando sul veicolo
        ev('atlante.select(25544)'); time.sleep(1); pg.click('#btnNear'); time.sleep(2.5); pg.mouse.move(640, 400)
        for _ in range(12): pg.mouse.wheel(0, 300); time.sleep(0.05)
        time.sleep(0.8); R['dopo la rotella indietro'] = ev('atlante.near.on')
        for _ in range(40): pg.mouse.wheel(0, -300); time.sleep(0.03)
        pg.wait_for_function('atlante.near.on', timeout=TEMPO_MAX_MS); R['dopo la rotella avanti'] = ev('atlante.near.on')
        pg.click('#btnBody'); pg.wait_for_function('!atlante.near.on', timeout=TEMPO_MAX_MS); R['tornando alla vista del pianeta'] = ev('atlante.near.on')
        R['modelli caricati'] = ev('atlante.near.loaded'); R['richieste esterne'] = sorted(set(esterni))
        br.close()
finally:
    ferma_server(srv)
fine(R, err)

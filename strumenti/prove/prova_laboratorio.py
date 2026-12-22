#!/usr/bin/env python3
"""Prova del Laboratorio in un browser reale: ogni scheda delle sei pagine, sul computer (1440 × 900) e sul telefono (390 × 844).
Esce con errore se c'è un errore JavaScript, se una pagina scorre di lato, se sul telefono la vista non resta in cima mentre si
scorrono i dati, se la riga in fondo non mostra il risultato principale o se un comando è più basso di 44 px.
Controlla anche che Cielo e Laboratorio abbiano lo stesso stile: angoli vivi, le stesse grandezze di testo e la stessa barra in alto."""
import pathlib, sys
from playwright.sync_api import sync_playwright
from comune import ARGOMENTI_CHROMIUM, TEMPO_MAX_MS, apri, avvia_server, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1]).resolve()
OUT = pathlib.Path(sys.argv[2]).resolve(); OUT.mkdir(parents=True, exist_ok=True)
PORT, srv = avvia_server(SITO, 8785)
URL = f'http://localhost:{PORT}/'
PAGINE = ('orbite', 'assetto', 'propulsione', 'strutture', 'comunicazioni', 'sistemi')
SENZA_VISTA = {('sistemi', 'bud')}      # i bilanci sono tabelle: niente vista da tenere ferma
GRANDEZZE = [12, 13, 15, 19, 26]        # px, uguali nel Cielo e nel Laboratorio (kit.css e pagina-sorgente.html)

# elementi visibili con testo proprio e grandezza fuori dalla scala, o con gli angoli tondi (i pallini delle legende sono tondi apposta);
# non contano le scritte dentro i disegni, gli indici in alto e in basso e il titolo dell'ingresso
STILE = '''G=>{const o={testo:{},angoli:[]};for(const e of document.querySelectorAll('body *')){
  if(!e.getClientRects().length||e.closest('svg,sub,sup,#about')||e.matches('option,optgroup,script,style')) continue;
  const s=getComputedStyle(e); if(s.visibility==='hidden') continue;
  const chi=e.tagName.toLowerCase()+(e.id?'#'+e.id:'')+(typeof e.className==='string'&&e.className?'.'+e.className.split(' ')[0]:'');
  if([...e.childNodes].some(n=>n.nodeType===3&&n.data.trim())||e.matches('input:not([type=range]):not([type=checkbox]):not([type=radio]),select')){
    const f=parseFloat(s.fontSize); if(!G.some(g=>Math.abs(g-f)<0.05)) (o.testo[f]=o.testo[f]||[]).push(chi); }
  if(parseFloat(s.borderTopLeftRadius)>0&&!e.matches('.dot,input')) o.angoli.push(chi+' '+s.borderTopLeftRadius); }
  for(const k in o.testo) o.testo[k]=[...new Set(o.testo[k])].slice(0,6); o.angoli=[...new Set(o.angoli)].slice(0,6); return o; }'''
DI_LATO = 'document.documentElement.scrollWidth-innerWidth'
BASSI = '''[...document.querySelectorAll('.kb a,.kb button,.kb-dock button,main button,main select:not([multiple]),main summary,main input:not([type=range]):not([type=checkbox]):not([type=radio]):not([type=file])')]
  .filter(e=>e.offsetWidth>0&&!e.closest('[hidden],td')).map(e=>[(e.id||e.textContent).trim().slice(0,30),e.getBoundingClientRect().height]).filter(x=>x[1]<43.5)'''
FERMA = '''()=>{const l=[...document.querySelectorAll('.kb-live')].find(e=>e.getClientRects().length); if(!l) return null; const r=l.getBoundingClientRect();
  return {vista:l.id||l.tagName.toLowerCase(),alto:Math.round(r.top),altezza:Math.round(r.height),riga:(document.querySelector('.kb-dock:not([hidden]) .k b')||{}).textContent||''}; }'''
# scorre fino a metà dei dati della scheda aperta: la vista deve restare in cima alla finestra
SCORRI = '''()=>{const l=[...document.querySelectorAll('.lab')].find(e=>e.firstElementChild.getClientRects().length||e.getClientRects().length), f=l.querySelector('.kb-live');
  const y=l.getBoundingClientRect().top+scrollY; scrollTo({top:y+Math.min(420,l.getBoundingClientRect().height-(f?f.offsetHeight:0)-40),behavior:'instant'}); }'''


def schede(page):
    return page.evaluate('[...document.querySelectorAll(".seg [data-m]")].map(b=>b.dataset.m)')


def apri_scheda(page, m):
    page.evaluate('m=>document.querySelector(`.seg [data-m="${m}"]`).click()', m)
    page.wait_for_function('m=>document.querySelector(`.seg [data-m="${m}"]`).getAttribute("aria-selected")==="true"', arg=m, timeout=TEMPO_MAX_MS)
    page.wait_for_timeout(400)


esito, errori, problemi, esterni = {}, [], [], []
try:
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=ARGOMENTI_CHROMIUM)
        pc = contesto(br, URL, esterni, viewport={'width': 1440, 'height': 900}, locale='it-IT', service_workers='block')
        tel = contesto(br, URL, esterni, viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, locale='it-IT', service_workers='block')
        barre = {}
        for nome in PAGINE:
            page = osserva(pc.new_page(), URL, problemi)
            page.goto(URL + nome + '.html', wait_until='load', timeout=TEMPO_MAX_MS)
            barre[nome] = page.evaluate('(b=>{const s=getComputedStyle(b);return [s.backgroundColor,s.borderBottomColor,Math.round(b.getBoundingClientRect().height)]})(document.querySelector(".kb"))')
            for m in schede(page):
                apri_scheda(page, m)
                if page.evaluate(DI_LATO) > 0: errori.append(f'{nome}/{m}: sul computer la pagina scorre di lato')
                s = page.evaluate(STILE, GRANDEZZE)
                if s['testo'] or s['angoli']: errori.append(f'{nome}/{m}: stile diverso da quello comune {s}')
            page.close()
            page = osserva(tel.new_page(), URL, problemi)
            page.goto(URL + nome + '.html', wait_until='load', timeout=TEMPO_MAX_MS)
            for m in schede(page):
                apri_scheda(page, m)
                if page.evaluate(DI_LATO) > 0: errori.append(f'{nome}/{m}: sul telefono la pagina scorre di lato')
                bassi = page.evaluate(BASSI)
                if bassi: errori.append(f'{nome}/{m}: comandi troppo piccoli sul telefono {bassi[:5]}')
                if m == 'info' or (nome, m) in SENZA_VISTA: continue
                try:
                    page.wait_for_function('(' + FERMA + ')()', timeout=20000)
                    page.evaluate(SCORRI)
                    page.wait_for_function('(f=>f&&f.alto===0&&f.riga)((' + FERMA + ')())', timeout=20000)
                except Exception:
                    errori.append(f'{nome}/{m}: sul telefono la vista non resta in cima, o in fondo manca il risultato: {page.evaluate(FERMA)}'); break
                esito[f'{nome}/{m}'] = page.evaluate(FERMA)
                page.screenshot(path=str(OUT / f'telefono-{nome}-{m}.png'))
                page.evaluate('scrollTo({top:0,behavior:"instant"})')
            page.close()
        # il Cielo con una scheda aperta: stessa scala di testi, stessi angoli, stessa barra
        page = osserva(pc.new_page(), URL, problemi); apri(page, URL)
        page.evaluate('atlante.select(25544)'); page.wait_for_selector('#btnNear')
        s = page.evaluate(STILE, GRANDEZZE); esito['cielo'] = s
        if s['testo'] or s['angoli']: errori.append(f'Cielo: stile diverso da quello comune {s}')
        barre['cielo'] = page.evaluate('(b=>{const s=getComputedStyle(b);return [s.backgroundColor,s.borderBottomColor,Math.round(b.getBoundingClientRect().height)]})(document.querySelector(".top"))')
        esito['barre'] = barre
        if len({str(b) for b in barre.values()}) > 1: errori.append(f'la barra in alto non è uguale nelle due parti del sito: {barre}')
        br.close()
finally:
    ferma_server(srv)
esito['errori'] = errori
fine(esito, problemi + errori)

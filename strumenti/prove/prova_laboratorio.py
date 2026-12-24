#!/usr/bin/env python3
"""Prova del Laboratorio in un browser reale: ogni scheda di ogni pagina, sul computer (1440 × 900) e sul telefono (390 × 844).
Esce con errore se c'è un errore JavaScript, se una pagina scorre di lato, se sul telefono la vista non resta in cima mentre si
scorrono i dati, se la riga in fondo non mostra il risultato principale, se un comando è più basso di 44 px o se nell'app installata su
iPhone la cima verrebbe sfocata. Sui telefoni (390, 360 e 320 px
di larghezza, in italiano e in inglese) controlla che nessun numero, nome o voce di menu sia tagliato.
Controlla anche che Cielo e Laboratorio abbiano lo stesso stile: angoli vivi, le stesse grandezze di testo e la stessa barra in alto.
Uso: python3 prova_laboratorio.py <cartella del sito> <cartella delle schermate> [schede | testi-it | testi-en: solo quella parte]"""
import pathlib, sys
from playwright.sync_api import sync_playwright
from comune import ARGOMENTI_CHROMIUM, TEMPO_MAX_MS, apri, avvia_server, cima_ferma, contesto, ferma_server, fine, osserva

SITO = pathlib.Path(sys.argv[1]).resolve()
OUT = pathlib.Path(sys.argv[2]).resolve(); OUT.mkdir(parents=True, exist_ok=True)
PARTE = sys.argv[3] if len(sys.argv) > 3 else ''
PORT, srv = avvia_server(SITO, 8785)
URL = f'http://localhost:{PORT}/'
PAGINE = sorted(p.stem for p in (SITO / 'sorgente' / 'laboratorio').glob('[a-z]*.html'))   # tutte quelle che hanno una sorgente
SENZA_VISTA = {('sistemi', 'bud'), ('laboratorio', ''), ('stasera', ''), ('domande', '')}      # i bilanci sono tabelle e l'elenco degli strumenti non ha schede: niente vista da tenere ferma
GRANDEZZE = [12, 13, 15, 19, 26]        # px, uguali nel Cielo e nel Laboratorio (kit.css e pagina-sorgente.html)

# elementi visibili con testo proprio e grandezza fuori dalla scala, o con gli angoli tondi (sono tondi apposta i pallini delle legende e
# quelli accanto ai nomi dei pianeti, che nel Cielo si vedono solo quando un pianeta è nell'inquadratura); non contano le scritte dentro i
# disegni, gli indici in alto e in basso e il titolo dell'ingresso
STILE = '''G=>{const o={testo:{},angoli:[]};for(const e of document.querySelectorAll('body *')){
  if(!e.getClientRects().length||e.closest('svg,sub,sup,#about')||e.matches('option,optgroup,script,style')) continue;
  const s=getComputedStyle(e); if(s.visibility==='hidden') continue;
  const chi=e.tagName.toLowerCase()+(e.id?'#'+e.id:'')+(typeof e.className==='string'&&e.className?'.'+e.className.split(' ')[0]:'');
  if([...e.childNodes].some(n=>n.nodeType===3&&n.data.trim())||e.matches('input:not([type=range]):not([type=checkbox]):not([type=radio]),select')){
    const f=parseFloat(s.fontSize); if(!G.some(g=>Math.abs(g-f)<0.05)) (o.testo[f]=o.testo[f]||[]).push(chi); }
  if(parseFloat(s.borderTopLeftRadius)>0&&!e.matches('.dot,.blab i,input')) o.angoli.push(chi+' '+s.borderTopLeftRadius); }
  for(const k in o.testo) o.testo[k]=[...new Set(o.testo[k])].slice(0,6); o.angoli=[...new Set(o.angoli)].slice(0,6); return o; }'''
# testi che non entrano nel loro spazio: campi (valore o esempio), voci scelte nei menu, nomi che finiscono con i puntini, tabelle più larghe del riquadro
TAGLIATI = '''()=>{const v=e=>e.getClientRects().length>0,q=document.createElement('canvas').getContext('2d'),L=(e,t)=>{const s=getComputedStyle(e);q.font=s.fontWeight+' '+s.fontSize+' '+s.fontFamily;
    return q.measureText(t).width-(e.offsetWidth-['borderLeftWidth','borderRightWidth','paddingLeft','paddingRight'].reduce((n,k)=>n+parseFloat(s[k]),0))}, chi=(e,t)=>(e.id||e.name||e.className||e.tagName)+' «'+t.trim().slice(0,30)+'»', o=[];
  for(const e of document.querySelectorAll('main input:not([type=range]):not([type=checkbox]):not([type=radio]):not([type=date]):not([type=file])')){const t=e.value||e.placeholder;if(v(e)&&L(e,t)>1)o.push(chi(e,t))}
  for(const e of document.querySelectorAll('main textarea'))if(v(e)&&e.scrollHeight>e.clientHeight+1)o.push(chi(e,e.value));
  for(const e of document.querySelectorAll('main select')){const t=(e.selectedOptions[0]||{}).text||'';if(v(e)&&L(e,t)>-16)o.push(chi(e,t))}
  for(const e of document.querySelectorAll('main *,.kb-dock *,.kb *'))if(v(e)&&!e.closest('svg,.cap,.kb-nav,.seg,.vh')&&!e.matches('input,select,textarea,canvas')&&e.clientWidth>0&&/hidden|clip/.test(getComputedStyle(e).overflowX)
    &&(e.scrollWidth>e.clientWidth+1||e.closest('.kb-dock')&&e.scrollHeight>e.clientHeight+3))o.push(chi(e,e.textContent));
  for(const e of document.querySelectorAll('main table'))if(v(e)&&e.getBoundingClientRect().right>e.parentElement.getBoundingClientRect().right+1&&!/auto|scroll/.test(getComputedStyle(e.parentElement).overflowX))o.push(chi(e,e.textContent));
  return o.slice(0,6)}'''
DI_LATO = 'document.documentElement.scrollWidth-innerWidth'
BASSI = '''[...document.querySelectorAll('.kb a,.kb button,.kb-dock button,main button,main select:not([multiple]),main summary,main input:not([type=range]):not([type=checkbox]):not([type=radio]):not([type=file])')]
  .filter(e=>e.offsetWidth>0&&!e.closest('[hidden],td')).map(e=>[(e.id||e.textContent).trim().slice(0,30),e.getBoundingClientRect().height]).filter(x=>x[1]<43.5)'''
FERMA = '''()=>{const l=[...document.querySelectorAll('.kb-live')].find(e=>e.getClientRects().length); if(!l) return null; const r=l.getBoundingClientRect();
  return {vista:l.id||l.tagName.toLowerCase(),alto:Math.round(r.top),altezza:Math.round(r.height),riga:(document.querySelector('.kb-dock:not([hidden]) .k b')||{}).textContent||''}; }'''
# scorre fino a metà dei dati della scheda aperta: la vista deve restare in cima alla finestra
SCORRI = '''()=>{const l=[...document.querySelectorAll('.lab')].find(e=>e.firstElementChild.getClientRects().length||e.getClientRects().length), f=l.querySelector('.kb-live');
  const y=l.getBoundingClientRect().top+scrollY; scrollTo({top:y+Math.min(420,l.getBoundingClientRect().height-(f?f.offsetHeight:0)-40),behavior:'instant'}); }'''


def schede(page):
    return page.evaluate('[...document.querySelectorAll(".seg [data-m]")].map(b=>b.dataset.m)') or ['']   # '' = la pagina intera, senza schede


def apri_scheda(page, m):
    if not m:
        return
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
        for nome in PAGINE if PARTE in ('', 'schede') else ():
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
                cima = cima_ferma(page)
                if cima: errori.append(f'{nome}/{m}: su iPhone la cima dell\'app verrebbe sfocata ({cima})')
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
                # i tasti sopra le viste rispondono al dito: OrbitControls, che gira la scena, ferma il tocco e il clic può non arrivare
                page.evaluate("window.__clic||(window.__clic=[],document.addEventListener('click',e=>__clic.push(e.target.closest('button')),true));scrollTo(0,0)")
                for b in page.query_selector_all('.view .tl button'):
                    if not b.is_visible() or b.is_disabled(): continue
                    page.evaluate('__clic.length=0')
                    b.tap(); page.wait_for_timeout(60)
                    if not page.evaluate('b=>__clic.includes(b)', b): errori.append(f'{nome}/{m}: il tasto «{b.evaluate("b=>b.id||b.textContent.trim()")}» sopra la vista non risponde al dito')
                page.evaluate('scrollTo({top:0,behavior:"instant"})')
            page.close()
        # testi tagliati: gli stessi controlli su telefoni sempre più stretti, nelle due lingue; la pagina si apre una volta e si restringe
        for lingua in [k for k in ('it', 'en') if PARTE in ('', 'testi-' + k)]:
            ctx = contesto(br, URL, esterni, viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, locale='en-GB' if lingua == 'en' else 'it-IT', service_workers='block')
            for nome in PAGINE:
                page = osserva(ctx.new_page(), URL, problemi)
                page.goto(URL + nome + '.html' + ('?lang=en' if lingua == 'en' else ''), wait_until='load', timeout=TEMPO_MAX_MS)
                page.evaluate('document.fonts.ready.then(()=>1)')
                for larghezza, altezza in ((390, 844), (360, 640), (320, 568)):
                    page.set_viewport_size({'width': larghezza, 'height': altezza})
                    for m in schede(page):
                        apri_scheda(page, m)
                        t = page.evaluate(TAGLIATI)
                        if t: errori.append(f'{nome}/{m} a {larghezza} px, {lingua}: testi tagliati {t}')
                        if page.evaluate(DI_LATO) > 0: errori.append(f'{nome}/{m} a {larghezza} px, {lingua}: la pagina scorre di lato')
                page.close()
            ctx.close()
        if PARTE in ('', 'schede'):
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

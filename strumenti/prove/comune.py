"""Parti comuni delle prove nel browser (Playwright): server locale, rete bloccata, apertura della pagina, pannello delle missioni.

Le prove importano questo file: `from comune import ...` (stanno nella stessa cartella).

- avvia_server: usa il server già in ascolto sulla porta, se c'è (variabile d'ambiente KEPLARIO_PORTA per scegliere la porta),
  altrimenti ne avvia uno dalla cartella del sito.
- contesto: un contesto del browser che lascia passare solo il sito locale. Ogni altra richiesta, CelesTrak compreso, è bloccata:
  le prove non devono dipendere da servizi esterni (e CelesTrak chiede di non scaricare più di una volta ogni due ore).
- apri: apre la pagina con #cielo-it o #cielo-en, che salta la schermata di presentazione (quella che copre i pulsanti) e aspetta
  catalogo e sonde. Tempo massimo di due minuti: il primo caricamento su una macchina occupata è lento.
- nuova_missione: apre una missione nuova come farebbe il pulsante «Nuova missione» del pannello Laboratorio.
- osserva / fine: annotano ciò che va storto nella pagina (eccezioni JavaScript, errori in console, file del sito mancanti) e alla
  fine fanno uscire la prova con errore se c'è qualcosa. Così il flusso «Verifica» su GitHub diventa rosso anche quando i numeri
  controllati dalla prova tornano ma la pagina ha un errore.
"""
import json, os, pathlib, socket, subprocess, sys, time

ARGOMENTI_CHROMIUM = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']
TEMPO_MAX_MS = 120000
PRONTO = 'window.atlante && atlante.state().N>0 && atlante.state().P>0'


def porta_in_ascolto(porta):
    s = socket.socket()
    try:
        return s.connect_ex(('127.0.0.1', porta)) == 0
    finally:
        s.close()


def avvia_server(sito, porta_predefinita):
    """(porta, processo). Il processo è None se sulla porta c'era già un server (allora tocca a chi l'ha avviato fermarlo)."""
    porta = int(os.environ.get('KEPLARIO_PORTA') or porta_predefinita)
    if porta_in_ascolto(porta):
        return porta, None
    proc = subprocess.Popen([sys.executable, '-m', 'http.server', str(porta), '--bind', '127.0.0.1'], cwd=str(sito),
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        if porta_in_ascolto(porta):
            break
        time.sleep(0.2)
    return porta, proc


def ferma_server(proc):
    if proc is not None:
        proc.terminate()


def contesto(browser, url_base, esterni=None, **opzioni):
    """Contesto del browser con la sola rete locale. esterni: lista in cui si annotano gli indirizzi bloccati."""
    ctx = browser.new_context(**opzioni)

    def instrada(route):
        u = route.request.url
        if u.startswith(url_base):
            route.continue_()
        else:
            if esterni is not None:
                esterni.append(u)
            route.abort()
    ctx.route('**/*', instrada)
    ctx.route('**/celestrak.org/**', lambda r: r.abort())
    ctx.route('**/celestrak.com/**', lambda r: r.abort())
    ctx.set_default_timeout(TEMPO_MAX_MS)
    return ctx


def apri(page, url_base, lingua='it', attesa_sonde=True):
    """Apre la pagina senza la schermata di presentazione e aspetta che catalogo e sonde siano caricati."""
    page.goto(url_base + '#cielo-' + lingua, wait_until='load', timeout=TEMPO_MAX_MS)
    page.wait_for_function(PRONTO if attesa_sonde else 'window.atlante && atlante.state().N>0', timeout=TEMPO_MAX_MS)


def nuova_missione(page):
    """Crea una missione nuova come una persona: apre il pannello Missioni con il pulsante in alto (se non è già aperto) e preme
    «Nuova missione». Sul computer il pannello chiuso resta nella pagina sotto la scheda dell'oggetto scelto, che intercetterebbe il
    clic. Se nella pagina nessun controllo apre quel pannello, si chiama la stessa funzione del pulsante (atlante.newDesign) e si
    annota nel risultato."""
    if page.is_visible('#btnMis') and page.get_attribute('#btnMis', 'aria-pressed') != 'true':
        page.click('#btnMis')
        page.wait_for_timeout(500)
    if page.is_visible('#btnNewDes'):
        page.click('#btnNewDes')
        return 'pulsante'
    page.evaluate('atlante.newDesign(null)')
    return 'funzione'


def osserva(page, url_base, problemi):
    """Annota in problemi (una lista) ciò che va storto nella pagina:
    - le eccezioni JavaScript non gestite;
    - gli errori scritti in console, tranne «Failed to load resource» per un indirizzo esterno: quelle richieste le blocca
      apposta contesto() (CelesTrak compreso), e la pagina deve continuare a funzionare senza;
    - i file del sito che rispondono con un errore HTTP (404 e simili) o che non arrivano. Non conta net::ERR_ABORTED: è una
      richiesta interrotta dal browser stesso, per esempio quando la pagina viene ricaricata.
    Le richieste del service worker non passano di qui: le controlla prova_sito con la copia locale."""
    def console(m):
        if m.type != 'error':
            return
        dove = (m.location or {}).get('url') or ''
        if m.text.startswith('Failed to load resource') and dove and not dove.startswith(url_base):
            return
        problemi.append('console: ' + m.text[:300] + (' [' + dove + ']' if dove else ''))

    def risposta(r):
        if r.status >= 400 and r.url.startswith(url_base):
            problemi.append('HTTP %d: %s' % (r.status, r.url))

    def fallita(r):
        if r.url.startswith(url_base) and r.failure != 'net::ERR_ABORTED':
            problemi.append('richiesta non riuscita: %s (%s)' % (r.url, r.failure))
    page.on('console', console)
    page.on('pageerror', lambda e: problemi.append('eccezione JavaScript: ' + str(e)[:300]))
    page.on('response', risposta)
    page.on('requestfailed', fallita)
    return page


def fine(risultato, problemi):
    """Stampa il risultato della prova (JSON) e, se la pagina ha avuto problemi, li elenca ed esce con codice 1."""
    risultato['problemi nella pagina'] = problemi[:20]
    print(json.dumps(risultato, indent=1, ensure_ascii=False))
    if problemi:
        print('\nLa pagina ha avuto %d problemi:' % len(problemi), file=sys.stderr)
        for p in problemi[:20]:
            print('  ' + p, file=sys.stderr)
        sys.exit(1)

"""Parti comuni delle prove nel browser (Playwright): server locale, rete bloccata, apertura della pagina, pannello delle missioni.

Le prove importano questo file: `from comune import ...` (stanno nella stessa cartella).

- avvia_server: usa il server già in ascolto sulla porta, se c'è (variabile d'ambiente KEPLARIO_PORTA per scegliere la porta),
  altrimenti ne avvia uno dalla cartella del sito.
- contesto: un contesto del browser che lascia passare solo il sito locale. Ogni altra richiesta, CelesTrak compreso, è bloccata:
  le prove non devono dipendere da servizi esterni (e CelesTrak chiede di non scaricare più di una volta ogni due ore).
- apri: apre la pagina con #cielo-it o #cielo-en, che salta la schermata di presentazione (quella che copre i pulsanti) e aspetta
  catalogo e sonde. Tempo massimo di due minuti: il primo caricamento su una macchina occupata è lento.
- nuova_missione: apre una missione nuova come farebbe il pulsante «Nuova missione» del pannello Laboratorio.
"""
import os, pathlib, socket, subprocess, sys, time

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
    """Crea una missione nuova. Con il pannello Laboratorio visibile si preme il suo pulsante; se nella pagina nessun controllo apre
    quel pannello, si chiama la stessa funzione del pulsante (atlante.newDesign) e si annota nel risultato."""
    if page.is_visible('#btnNewDes'):
        page.click('#btnNewDes')
        return 'pulsante'
    page.evaluate('atlante.newDesign(null)')
    return 'funzione'

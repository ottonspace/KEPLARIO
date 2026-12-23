#!/usr/bin/env python3
"""Aggiorna data/traiettorie/: la traiettoria reale di ogni sonda, dal lancio all'ultima data che JPL Horizons conosce.

Per ogni sonda di aggiorna_sonde.py chiede a Horizons posizione e velocità (terna ICRF, tempi TDB), le riduce ai
soli punti che servono per ricostruirle con una cubica di Hermite (posizioni e velocità) e le salva in un file
data/traiettorie/<SIGLA>.json, più un indice data/traiettorie/indice.json. Dai dati calcola anche gli eventi:
sorvoli planetari (data, quota, velocità all'infinito), cattura in orbita, partenza dalla Terra (v∞ e C3).
Niente è scritto a mano: ogni evento esce dai campioni di Horizons.

Fasi del file:
  sonde interplanetarie  attorno al Sole, dal primo istante noto alla cattura (orbiter) o all'ultima data (le altre);
  orbiter lunari         attorno alla Terra, dal primo istante alla cattura da parte della Luna;
  punti di Lagrange      attorno alla Terra, dal primo istante a un anno dopo.
Quando un altro corpo tiene in orbita la sonda, la fase è attorno a lui, una di seguito all'altra: Clementine e Ouna (nei dati sono già in
orbita lunare) attorno alla Luna, Mangalyaan e le due STEREO prima alla Terra e poi al Sole. Per le sonde di FINO_ALLA_FINE il percorso non si
ferma alla cattura: CAPSTONE e SLIM continuano attorno alla Luna, Cassini a Saturno, Galileo a Giove, Akatsuki a Venere, Mangalyaan a Marte,
fino alla fine della missione.
Dopo il campo "oggi" (giorno giuliano della generazione) i punti sono previsioni di Horizons, non misure.
Dopo la fase principale, il file ha una fase breve attorno a ogni corpo di ogni sorvolo e di ogni cattura: posizioni e velocità rispetto
al centro del corpo (Horizons CENTER='500@399' e simili), stessa terna ICRF e stessi tempi TDB. Dura finché la distanza sta sotto il 30 %
della sfera d'influenza del corpo (almeno due volte il pericentro, fino alla sfera intera), al più 10 giorni per parte; per la cattura
finisce con il file. La tolleranza è un centomillesimo della distanza dal corpo, mai meno di 0,5 km: i pericentri restano esatti.
La fase principale non cambia (la pagina usa quella del corpo con priorità e raccorda ai bordi).

Metodo, in breve:
 1. copertura: primo e ultimo istante che Horizons ha per la sonda (la risposta "No ephemeris ... prior to / after" lo dice);
 2. campionamento a passo uniforme, scelto dalla scala di tempo mediana dell'orbita (passo_base); dove la cubica fra due campioni
    vicini sbaglierebbe più della tolleranza (errore stimato con stima_griglia) si infittisce a passo un ottavo, fino a 4 volte (raffina);
 3. vicino ai pianeti i campioni si infittiscono (da pochi minuti a qualche ora, secondo la quota) in finestre attorno
    all'incontro, scaricate anche rispetto al pianeta: la quota e la v∞ escono da lì;
 4. si tengono solo i punti necessari: la cubica deve restare dentro la tolleranza su tutti i campioni scaricati.
    La tolleranza è un millesimo della distanza dal pianeta vicino (così un'iperbole di sorvolo si vede bene anche da vicino)
    e un centomillesimo della distanza dal centro della fase altrove (TOLL_PIANETA, TOLL_CENTRO); se il file supera i 200 KB
    la tolleranza si allarga (2, 4, 8 volte) finché non ci sta.
 5. mentre la sonda gira attorno alla Luna, alla Terra o al suo pianeta (fase_in_orbita) gli istanti si chiedono a Horizons uno per uno, fitti al
    pericentro e radi all'apocentro, e si dimezzano gli intervalli dove la sonda è deviata (accensioni, lune). La tolleranza è un decimillesimo
    della distanza, mai meno di 1 km, e il file pesa quel che pesa: sono missioni finite, si scarica solo se serve.

Uso:   python3 strumenti/aggiorna_traiettorie.py              (dalla cartella del sito)
       python3 strumenti/aggiorna_traiettorie.py --solo BEPI,VGR1 --prova
       python3 strumenti/aggiorna_traiettorie.py --in-linea https://utente.github.io/atlante
Con --in-linea si riprendono i file del sito già pubblicato se più recenti di quelli nella cartella; con --solo-ripresa ci si ferma lì,
senza chiedere nulla a Horizons (lo fa il flusso di pubblicazione quando cambia solo il sito: così la modifica è in linea in pochi minuti).
Un file più giovane di 7 giorni non si rifà (la storia non cambia, solo la parte prevista), e nemmeno quello di una missione già
finita quando è stato fatto, salvo --forza.
Con --cache CARTELLA le risposte di Horizons si salvano lì e, se ci sono già, non si scaricano di nuovo.
Il file nuovo sostituisce il vecchio solo se supera i controlli (formato, ricostruzione dei campioni, eventi plausibili).
Serve solo Python 3, senza librerie aggiuntive. Esce con 0 se almeno un file è valido o recente, con 1 se non ne risulta nessuno.
"""
import argparse, base64, bisect, datetime, hashlib, json, math, pathlib, re, struct, sys, time, urllib.parse, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import aggiorna_sonde as S

RADICE = pathlib.Path(__file__).resolve().parent.parent
AGENTE = 'keplario/1.0 (aggiornamento settimanale delle traiettorie)'
API = S.API
API_FILE = API.replace('horizons.api', 'horizons_file.api')
GM, CENTRO = S.GM, S.CENTRO

# Raggi medi in km, gli stessi della tabella BDEF della pagina (sorgente/pagina-sorgente.html): se cambiano lì, vanno cambiati qui.
RAGGIO = {'sun': 695700.0, 'mercury': 2439.7, 'venus': 6051.8, 'earth': 6378.137, 'moon': 1737.4, 'mars': 3396.19,
          'jupiter': 71492.0, 'saturn': 60268.0, 'uranus': 25559.0, 'neptune': 24764.0}
# Sfera d'influenza (Laplace, a·(m/M)^(2/5)), in km. Per la Luna è rispetto alla Terra.
SFERA = {'mercury': 1.12e5, 'venus': 6.16e5, 'earth': 9.25e5, 'moon': 6.6e4, 'mars': 5.77e5, 'jupiter': 4.82e7,
         'saturn': 5.46e7, 'uranus': 5.18e7, 'neptune': 8.68e7}
PIANETI = ['mercury', 'venus', 'earth', 'mars', 'jupiter', 'saturn', 'uranus', 'neptune']
ID_CORPO = {'mercury': '199', 'venus': '299', 'earth': '399', 'moon': '301', 'mars': '499', 'jupiter': '599',
            'saturn': '699', 'uranus': '799', 'neptune': '899'}
# Passo (minuti) della tabella dei pianeti: da 1/15 a 1/10 circa della scala di tempo orbitale, basta per vedere quando una sonda si avvicina.
PASSO_TABELLA = {'mercury': 1440, 'venus': 2880, 'earth': 2880, 'mars': 5760, 'jupiter': 14400, 'saturn': 28800, 'uranus': 43200, 'neptune': 86400}

# Punti di Lagrange: numeri Horizons verificati sul nome restituito (sigla, numero, parola attesa nel nome).
PUNTI_L_FISSI = {'WIND': ('-8', r'Wind'), 'SOHO': ('-21', r'SOHO'), 'ACE': ('-92', r'ACE|Advanced Composition'), 'DSCOVR': ('-78', r'DSCOVR'),
           'ADITYA': ('-156', r'Aditya'), 'JWST': ('-170', r'James Webb|JWST'), 'EUCLID': ('-680', r'Euclid')}
# Le sonde scoperte in automatico (aggiorna_sonde.carica_scoperte) e quelle storiche in L1/L2 (Gaia, Planck, Herschel, WMAP, Genesis,
# LISA Pathfinder) portano il loro numero Horizons e il nome atteso nell'elenco delle sonde.
PUNTI_L = dict(PUNTI_L_FISSI, **{s['id']: (s['cmd'], s['nome']) for s in S.SONDE if s['tipo'] == 'L' and s.get('nome') and s['id'] not in PUNTI_L_FISSI})
# Sonde che finiscono in orbita attorno a un corpo (la fase termina alla cattura): sigla -> corpo.
CATTURA = {'LRO': 'moon', 'CH2': 'moon', 'KPLO': 'moon', 'ARTP1': 'moon', 'ARTP2': 'moon', 'MRO': 'mars', 'ODY': 'mars', 'MEX': 'mars',
           'TGO': 'mars', 'HOPE': 'mars', 'JUNO': 'jupiter', 'BEPI': 'mercury', 'CLIPPER': 'jupiter', 'JUICE': 'jupiter',
           'CASSINI': 'saturn', 'GALILEO': 'jupiter', 'MESSENGER': 'mercury', 'VEX': 'venus',
           'CLEM': 'moon', 'LP': 'moon', 'OUNA': 'moon', 'CH1': 'moon', 'LCROSS': 'moon', 'GRAILA': 'moon', 'GRAILB': 'moon',
           'LADEE': 'moon', 'CAPSTONE': 'moon', 'ARTEMIS1': 'moon', 'CH3': 'moon', 'SLIM': 'moon',
           'AKATSUKI': 'venus', 'MOM': 'mars', 'MAVEN': 'mars', 'TIANWEN1': 'mars',
           'MPF': 'mars', 'SPIRIT': 'mars', 'OPPORTUNITY': 'mars', 'PHOENIX': 'mars', 'MSL': 'mars', 'INSIGHT': 'mars', 'M2020': 'mars'}

INIZIO_VICINO_LUNA = {'ARTP1', 'ARTP2'}     # fase che parte dal trasferimento alla Luna, non dal lancio del 2007
ETA_MASSIMA_GIORNI = 7          # un file più giovane non si rifà
GIORNI_L = 365.25               # durata della fase per i punti di Lagrange
# Sonde L1/L2 pluridecennali il cui viaggio verso il punto dura più del primo anno: la prima fase arriva fino all'inserimento più un mese
# (la linea verde della pagina finisce all'inserimento, data in LARR della pagina; dopo, l'orbita viola comincia dai dati veri).
# Wind: doppi sorvoli lunari, orbita halo provvisoria attorno a L1, orbite a petalo, orbita prograda distante, visita a L2 e
# ultimo sorvolo lunare a fine giugno 2004, che la porta in L1 per sempre (Horizons -8, note della sonda).
FINE_VIAGGIO_L = {'WIND': (2004, 7, 31)}
# Sonde i cui primi giorni nei dati di Horizons non sono un moto possibile: la fase comincia dopo (anno, mese, giorno, ora TDB).
# LPF (-141043, file ESA lpf_20160413): dal 3 al 14 dicembre 2015 (orbita bassa e accensioni di innalzamento dell'apogeo) posizioni e
# velocità del file non sono coerenti fra loro (a passi di 10 minuti lo spostamento si discosta da quello dato dalle velocità fino a
# migliaia di km) e l'8 dicembre la posizione è a 3.395 km dal centro della Terra, sotto la superficie. Dal 14 dicembre alle 15 TDB
# i passi di 10 minuti tornano coerenti entro 1 km.
INIZIO_DATI = {'LPF': (2015, 12, 14, 15.0)}
FINO_ALLA_FINE = S.FINO_ALLA_FINE   # sonde il cui file non finisce alla cattura: continua attorno al corpo che le tiene, fino alla fine della missione
FINE = {s['id']: S.fine_missione(s) for s in S.SONDE if s['id'] in FINO_ALLA_FINE and s.get('fine')}      # senza: missione ancora in corso (Juno), fino a oggi almeno
# Sonde interplanetarie che prima di partire girano per settimane attorno alla Terra: la prima fase è attorno alla Terra. Mangalyaan (MOM):
# lancio il 5 novembre 2013, sei accensioni per alzare l'apogeo, partenza per Marte il 30 novembre. STEREO-A e B: lancio il 26 ottobre 2006,
# orbite che arrivano alla Luna, poi un suo sorvolo le spinge via: la prima il 15 dicembre, la seconda il 21 gennaio 2007.
ORBITE_TERRESTRI = {'MOM', 'STA', 'STB'}
GIORNI_ORBITE_TERRESTRI = 120.0 # entro quanti giorni dal primo dato si cerca la partenza di quelle sonde
# Velocità oltre la quale un punto di una fase attorno a un pianeta o alla Luna non è un moto possibile: quella di fuga più
# un eccesso iperbolico di 50 km/s (le sonde reali restano sotto i 20 km/s). Le fasi attorno al Sole non hanno questo controllo:
# vicino a un pianeta la velocità eliocentrica supera di molto quella di fuga dal Sole a quella distanza (Giove, Juno).
V_INF_MAX = 50.0
K_PASSO = 6                     # il passo base è la scala di tempo dell'orbita divisa per K_PASSO (errore della cubica ~ (1/K)^4/384, cioè 6e-6 della distanza)
RIGHE_MAX = 60000               # righe scaricabili al massimo per una sonda a passo base
RIGHE_RICHIESTA = 20000         # righe al massimo in una risposta di Horizons
ISTANTI_RICHIESTA = 10000       # istanti al massimo in un elenco (oltre, Horizons rifiuta: «more than 10000 discrete times»)
SCALA_PASSI = [1, 2, 5, 10, 15, 30, 60, 120, 180, 360, 720, 1440]       # passi base ammessi, in minuti
TOLL_CENTRO = 1e-5              # tolleranza: frazione della distanza dal centro della fase (1 UA -> 1500 km)
TOLL_PIANETA = 1e-3             # tolleranza: frazione della distanza dal pianeta vicino
TOLL_MIN_KM = 1.0               # tolleranza minima assoluta, in km
KB_MAX = 200                    # dimensione obiettivo di un file, in KB; se serve si allarga la tolleranza
FATTORI_TOLL = [1, 2, 4, 8]

# Fasi attorno ai corpi (una per ogni sorvolo e cattura): posizioni e velocità rispetto al centro del corpo, nella stessa terna.
FRAZIONE_SOI = 0.3              # la fase dura finché la distanza dal corpo sta sotto questa frazione della sfera d'influenza...
GIORNI_FASE_MAX = 10.0          # ...ma al più 10 giorni prima e 10 dopo l'evento (per la cattura, solo prima: finisce con il file)
TOLL_FASE_REL = 1e-5            # tolleranza della fase: un centomillesimo della distanza dal corpo...
TOLL_FASE_MIN_KM = 0.5          # ...e mai meno di 0,5 km, così i pericentri restano esatti
RIGHE_BASE_FASE = 2000          # righe della griglia uniforme di una fase; attorno al pericentro c'è una finestra più fitta
TOLL_PERICENTRO_KM = 3.0        # scarto ammesso fra la distanza minima di una fase e quella dell'evento (o un decimillesimo, se più grande)
KB_SONDA_MAX = 250             # dimensione obiettivo del file intero di una sonda con le sue fasi, in KB

# Fasi intere attorno al corpo che tiene in orbita la sonda (fase_in_orbita)
PASSI_ORBITA = 12               # campioni per scala di tempo dell'orbita, sqrt(r³/μ): un centinaio a giro, tre per ogni punto che si tiene
GIRI_ORBITA = 12                # quante volte al massimo si dimezzano gli intervalli dove la sonda è deviata (ogni giro una richiesta o poco più)
TOLL_ORBITA = 1e-4              # tolleranza: un decimillesimo della distanza dal corpo, mai meno di TOLL_MIN_KM

# Sonde senza file. Chandrayaan-1 ha smesso di trasmettere nel 2009 e i dati di Horizons cominciano nel 2016, quando il radar l'ha ritrovata:
# 126 000 punti (9 MB) che la pagina non mostra mai, perché una sonda si vede fino alla fine della missione.
SENZA_FILE = {'CH1'}


# ---------------------------------------------------------------- tempo

def minuto(jd):
    """Chiave intera di un istante: minuti da JD 0. Le epoche di Horizons cadono sui minuti interi."""
    return int(round(jd * 1440))


def jd_da_minuto(m):
    return m / 1440.0


def iso_utc(adesso):
    return adesso.strftime('%Y-%m-%dT%H:%M:%SZ')


# ---------------------------------------------------------------- Horizons con cache

class Orizzonte:
    """Richieste a Horizons, una alla volta, con pausa e risposte salvate in cache (se data una cartella)."""
    def __init__(self, cache=None, pausa=1.0):
        self.cache = pathlib.Path(cache) if cache else None
        self.pausa = pausa
        self.ultima = 0.0
        self.richieste = 0
        self.memo = {}
        self.scadenza = None                                # istante (time.monotonic) oltre il quale non si chiede più nulla

    def testo(self, cmd, centro, jd_inizio, jd_fine, passo_min):
        par = {'format': 'text', 'COMMAND': "'%s'" % cmd, 'OBJ_DATA': 'NO', 'MAKE_EPHEM': 'YES', 'EPHEM_TYPE': 'VECTORS',
               'CENTER': "'%s'" % CENTRO[centro], 'REF_PLANE': 'FRAME', 'REF_SYSTEM': 'ICRF', 'OUT_UNITS': 'KM-S',
               'VEC_TABLE': '2', 'VEC_CORR': 'NONE', 'VEC_LABELS': 'NO', 'CSV_FORMAT': 'YES',
               'START_TIME': "'%s'" % S.testo_data(jd_inizio), 'STOP_TIME': "'%s'" % S.testo_data(jd_fine), 'STEP_SIZE': "'%d m'" % passo_min}
        url = API + '?' + urllib.parse.urlencode(par, quote_via=urllib.parse.quote)
        return self.scarica(url, urllib.request.Request(url, headers={'User-Agent': AGENTE}))

    def testo_lista(self, cmd, centro, istanti):
        """Come testo, ma per un elenco di istanti (JD TDB) qualsiasi, al più ISTANTI_RICHIESTA: la richiesta è un piccolo file di testo (File API)."""
        righe = ['!$$SOF', "COMMAND='%s'" % cmd, "OBJ_DATA='NO'", "MAKE_EPHEM='YES'", "EPHEM_TYPE='VECTORS'", "CENTER='%s'" % CENTRO[centro], "REF_PLANE='FRAME'",
                 "REF_SYSTEM='ICRF'", "OUT_UNITS='KM-S'", "VEC_TABLE='2'", "VEC_CORR='NONE'", "VEC_LABELS='NO'", "CSV_FORMAT='YES'", "TLIST_TYPE='JD'", 'TLIST=']
        righe += ["'%.9f'" % jd for jd in istanti] + ['!$$EOF', '']
        confine = 'confine-' + hashlib.sha1('\n'.join(righe).encode()).hexdigest()
        pezzi = [('format"', 'text'), ('input"; filename="richiesta.txt"', '\n'.join(righe))]
        corpo = ''.join('--%s\r\nContent-Disposition: form-data; name="%s\r\n\r\n%s\r\n' % (confine, a, b) for a, b in pezzi) + '--%s--\r\n' % confine
        return self.scarica(confine, urllib.request.Request(API_FILE, data=corpo.encode(), headers={
            'User-Agent': AGENTE, 'Content-Type': 'multipart/form-data; boundary=' + confine}))

    def scarica(self, chiave, rich):
        """La risposta a una richiesta, dalla memoria, dalla cartella o da Horizons, con pausa e nuovi tentativi."""
        f = self.cache / (hashlib.sha1(chiave.encode()).hexdigest()[:20] + '.txt') if self.cache else None
        if chiave in self.memo:
            return self.memo[chiave]
        if f is not None and f.exists():
            return f.read_text(encoding='utf-8')
        if self.scadenza is not None and time.monotonic() > self.scadenza:
            raise RuntimeError('tempo a disposizione finito, si riprende al prossimo giro')
        ultimo = None
        for n in range(4):
            attesa = self.pausa - (time.time() - self.ultima)
            if attesa > 0:
                time.sleep(attesa)
            try:
                with urllib.request.urlopen(rich, timeout=180) as r:
                    testo = r.read().decode('utf-8', 'replace')
                self.ultima = time.time()
                self.richieste += 1
                if len(testo) < 300000:                     # le finestre fitte si chiedono due volte (ricerca e descrizione): la seconda è gratis
                    self.memo[chiave] = testo
                if f is not None and ('$$SOE' in testo or 'No ephemeris' in testo):
                    self.cache.mkdir(parents=True, exist_ok=True)
                    f.write_text(testo, encoding='utf-8')
                return testo
            except Exception as e:
                ultimo = e
                self.ultima = time.time()
                time.sleep(5 * (n + 1))
        raise RuntimeError('Horizons non raggiungibile: %s' % ultimo)

    def tabella(self, cmd, centro, jd_inizio, jd_fine, passo_min):
        """(nome, righe) di una sola richiesta."""
        return S.leggi_risposta(self.testo(cmd, centro, jd_inizio, jd_fine, passo_min))

    def serie(self, cmd, centro, jd_inizio, jd_fine, passo_min):
        """(nome, righe) fra due istanti a passo uniforme, in più richieste se servono. Le righe sono (jd, x, y, z, vx, vy, vz)."""
        m0, m1 = minuto(jd_inizio), minuto(jd_fine)
        passo_min = int(passo_min)
        n_tot = (m1 - m0) // passo_min + 1
        righe, nome, i = [], '', 0
        while i < n_tot:
            k = min(RIGHE_RICHIESTA, n_tot - i)
            a, b = m0 + i * passo_min, m0 + (i + k - 1) * passo_min
            if k == 1:
                b = a + 1                                   # Horizons vuole due istanti: il secondo si scarta
            nome, r = self.tabella(cmd, centro, jd_da_minuto(a), jd_da_minuto(b), passo_min if k > 1 else 1)
            righe += [x for x in r if minuto(x[0]) <= m0 + (n_tot - 1) * passo_min and (not righe or minuto(x[0]) > minuto(righe[-1][0]))]
            i += k
        return nome, S.correggi_righe(cmd, righe, lambda dentro: self.lista('301', 'earth', [minuto(r[0]) for r in dentro]))

    def lista(self, cmd, centro, minuti):
        """Righe (jd, x, y, z, vx, vy, vz) agli istanti dati, minuti interi in ordine crescente, in più richieste se servono."""
        righe = []
        for i in range(0, len(minuti), ISTANTI_RICHIESTA):
            chiesti = minuti[i:i + ISTANTI_RICHIESTA]
            r = S.leggi_risposta(self.testo_lista(cmd, centro, [jd_da_minuto(m) for m in chiesti]))[1]
            if [minuto(x[0]) for x in r] != list(chiesti):
                raise RuntimeError('Horizons non ha dato gli istanti chiesti')
            righe += r
        return S.correggi_righe(cmd, righe, lambda dentro: self.lista('301', 'earth', [minuto(r[0]) for r in dentro]))

    def copertura(self, cmd):
        """(nome, primo istante, ultimo istante) in JD, dai messaggi "No ephemeris ... prior to / after" di Horizons."""
        t = self.testo(cmd, 'sun', S.jd_di(1900, 1, 1), S.jd_di(1900, 1, 2), 1440)
        try:
            nome, r = S.leggi_risposta(t)
            raise RuntimeError('Horizons ha dati nel 1900 per %s: copertura inattesa' % cmd)
        except S.FineEffemeridi as e:
            if e.dopo:
                raise RuntimeError('copertura inattesa per %s' % cmd)
            primo = math.ceil(e.jd * 1440) / 1440 + 1 / 1440
        t = self.testo(cmd, 'sun', primo, S.jd_di(2400, 1, 1), 1000 * 1440)
        try:
            nome, r = S.leggi_risposta(t)
            ultimo = r[-1][0]
        except S.FineEffemeridi as e:
            if not e.dopo:
                raise RuntimeError('copertura inattesa per %s' % cmd)
            ultimo = math.floor(e.jd * 1440) / 1440 - 2 / 1440
            nome = None
        if nome is None:                                    # il nome sta nella risposta con dati
            nome, _ = self.tabella(cmd, 'sun', primo, primo + 2 / 1440, 1)
        return nome, primo, ultimo


# ---------------------------------------------------------------- interpolazione di Hermite

def hermite(a, b, t):
    """Stato (x, y, z, vx, vy, vz) all'istante t (JD) fra le righe a e b, con la cubica che passa per posizioni e velocità."""
    dt = (b[0] - a[0]) * 86400.0
    s = (t - a[0]) / (b[0] - a[0])
    s2 = s * s
    s3 = s2 * s
    h00, h10, h01, h11 = 2 * s3 - 3 * s2 + 1, s3 - 2 * s2 + s, -2 * s3 + 3 * s2, s3 - s2
    d00, d10, d01, d11 = 6 * s2 - 6 * s, 3 * s2 - 4 * s + 1, -6 * s2 + 6 * s, 3 * s2 - 2 * s
    out = []
    for i in (1, 2, 3):
        out.append(h00 * a[i] + h10 * dt * a[i + 3] + h01 * b[i] + h11 * dt * b[i + 3])
    for i in (1, 2, 3):
        out.append((d00 * a[i] + d01 * b[i]) / dt + d10 * a[i + 3] + d11 * b[i + 3])
    return tuple(out)


def stato_in(righe, tempi, t):
    """Stato alla data t da una lista di righe ordinate (con la lista dei loro tempi)."""
    k = bisect.bisect_right(tempi, t) - 1
    k = max(0, min(len(righe) - 2, k))
    return hermite(righe[k], righe[k + 1], t)


def decima(righe, toll):
    """Indici dei punti da tenere: la cubica di Hermite fra due punti tenuti consecutivi deve riprodurre ogni campione intermedio
    entro la sua tolleranza (toll[k], in km). Cerca il tratto più lungo possibile da ogni punto di partenza."""
    n = len(righe)
    if n <= 2:
        return list(range(n))

    def ok(i, j):
        a, b = righe[i], righe[j]
        for k in range(i + 1, j):
            r = righe[k]
            p = hermite(a, b, r[0])
            if math.sqrt((p[0] - r[1]) ** 2 + (p[1] - r[2]) ** 2 + (p[2] - r[3]) ** 2) > toll[k]:
                return False
        return True

    tenuti, i = [0], 0
    while i < n - 1:
        lo, hi = i + 1, None                                # il tratto fra due punti vicini è sempre buono: non ha punti in mezzo
        passo = 2
        while True:                                         # raddoppia finché regge
            cand = min(n - 1, i + passo)
            if cand <= lo:
                break
            if ok(i, cand):
                lo = cand
                if cand == n - 1:
                    break
                passo *= 2
            else:
                hi = cand
                break
        if hi is not None:                                  # ricerca binaria fra l'ultimo buono e il primo cattivo
            while hi - lo > 1:
                m = (lo + hi) // 2
                if ok(i, m):
                    lo = m
                else:
                    hi = m
        tenuti.append(lo)
        i = lo
    return tenuti


def scarto_massimo(righe, tenuti, toll):
    """Peggior rapporto fra l'errore della cubica e la tolleranza su tutti i campioni scaricati, e l'errore massimo in km."""
    peggio, peggio_km = 0.0, 0.0
    for a, b in zip(tenuti, tenuti[1:]):
        ra, rb = righe[a], righe[b]
        for k in range(a + 1, b):
            r = righe[k]
            p = hermite(ra, rb, r[0])
            e = math.sqrt((p[0] - r[1]) ** 2 + (p[1] - r[2]) ** 2 + (p[2] - r[3]) ** 2)
            peggio = max(peggio, e / toll[k])
            peggio_km = max(peggio_km, e)
    return peggio, peggio_km


def stima_griglia(righe):
    """Stima l'errore che la cubica fa fra due campioni vicini. Per ogni campione con vicini equidistanti si ricostruisce la curva
    senza di lui (cubica fra il precedente e il successivo) e si misura lo scarto; dimezzando il passo l'errore di una cubica scende
    di circa 16 volte, quindi scarto/16 stima l'errore fra campioni del passo vero. Confrontata con effemeridi a passo quattro volte
    più fitto (PSP al perielio) la stima coincide con l'errore vero entro il 15 %.
    Restituisce {indice: errore stimato in km}."""
    out = {}
    for k in range(1, len(righe) - 1):
        dt1, dt2 = righe[k][0] - righe[k - 1][0], righe[k + 1][0] - righe[k][0]
        if abs(dt1 - dt2) > 0.02 * dt1:
            continue
        p = hermite(righe[k - 1], righe[k + 1], righe[k][0])
        out[k] = math.sqrt((p[0] - righe[k][1]) ** 2 + (p[1] - righe[k][2]) ** 2 + (p[2] - righe[k][3]) ** 2) / 16.0
    return out


def impacchetta(righe):
    """Righe (jd, x, y, z, vx, vy, vz) -> testo base64 di un Float64Array little-endian."""
    piatto = [x for r in righe for x in r]
    return base64.b64encode(struct.pack('<%dd' % len(piatto), *piatto)).decode('ascii')


def scompatta(testo):
    """Il contrario di impacchetta: lista di righe di 7 numeri."""
    dati = base64.b64decode(testo)
    v = struct.unpack('<%dd' % (len(dati) // 8), dati)
    return [tuple(v[i:i + 7]) for i in range(0, len(v), 7)]


# ---------------------------------------------------------------- scala di tempo e passo base

def passo_base(righe_indagine, mu, salta_prima=0.0, quantile=0.5):
    """Passo uniforme (minuti) per scaricare una fase. righe_indagine: campioni radi della fase rispetto al suo centro.
    Per ogni intervallo si stima la distanza minima raggiunta (il pericentro dell'orbita osculante se cade nell'intervallo,
    altrimenti la più piccola fra le distanze agli estremi), ne segue la scala di tempo sqrt(r³/μ) e il passo base è la scala mediana
    (quantile 0,5) divisa per K_PASSO, portata alla misura della SCALA_PASSI che sta sotto. I tratti più stretti li infittisce raffina().
    salta_prima: giorni iniziali da ignorare (la partenza ha una sua finestra fitta)."""
    t0 = righe_indagine[0][0]
    taus = []
    for a, b in zip(righe_indagine, righe_indagine[1:]):
        if a[0] < t0 + salta_prima:
            continue
        ra, rb = math.sqrt(a[1] ** 2 + a[2] ** 2 + a[3] ** 2), math.sqrt(b[1] ** 2 + b[2] ** 2 + b[3] ** 2)
        rmin = min(ra, rb)
        try:
            el = S.elementi(a[1:4], a[4:7], mu)
            n = math.sqrt(mu / abs(el['a']) ** 3)
            dt = (b[0] - a[0]) * 86400
            if el['e'] < 1:
                M = S.avvolgi(el['M'])
                if (-M % S.TAU) / n < dt or S.TAU / n < dt:
                    rmin = min(rmin, el['a'] * (1 - el['e']))
            elif el['M'] < 0 and -el['M'] / n < dt:
                rmin = min(rmin, el['a'] * (1 - el['e']))
        except (ValueError, ZeroDivisionError):
            pass
        taus.append(math.sqrt(max(rmin, 1.0) ** 3 / mu))
    if not taus:
        return SCALA_PASSI[-1]
    taus.sort()
    migliore = taus[int(quantile * (len(taus) - 1))]        # la mediana: i tratti più stretti (pericentri, orbite di raccolta) li infittisce raffina()
    grezzo = migliore / K_PASSO / 60.0
    scelto = SCALA_PASSI[0]
    for p in SCALA_PASSI:
        if p <= grezzo:
            scelto = p
    return scelto


def limita_righe(passo, durata_giorni):
    """Alza il passo (sempre su valori della scala, poi in multipli di 1440) finché le righe non superano RIGHE_MAX."""
    while durata_giorni * 1440 / passo > RIGHE_MAX:
        piu = [p for p in SCALA_PASSI if p > passo]
        passo = piu[0] if piu else passo * 2
    return passo


# ---------------------------------------------------------------- fisica degli incontri

def prodotto(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def norma(a):
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def energia(stato, mu):
    """Energia specifica (km²/s²) a due corpi."""
    return prodotto(stato[3:6], stato[3:6]) / 2 - mu / norma(stato[0:3])


def minimo_distanza(rel):
    """Avvicinamento minimo da righe rispetto a un corpo (r e v rispetto al suo centro). Cerca il passaggio da r·v<0 a r·v>=0 e
    lo precisa con la cubica di Hermite. Restituisce (jd, stato) oppure None se non c'è un minimo interno."""
    f = [r[1] * r[4] + r[2] * r[5] + r[3] * r[6] for r in rel]
    miglior = None
    for k in range(len(rel) - 1):
        if f[k] < 0 <= f[k + 1]:
            a, b = rel[k], rel[k + 1]
            lo, hi = a[0], b[0]
            for _ in range(70):
                m = (lo + hi) / 2
                s = hermite(a, b, m)
                if s[0] * s[3] + s[1] * s[4] + s[2] * s[5] < 0:
                    lo = m
                else:
                    hi = m
            t = (lo + hi) / 2
            s = hermite(a, b, t)
            d = norma(s[0:3])
            if miglior is None or d < miglior[2]:
                miglior = (t, s, d)
    return None if miglior is None else (miglior[0], miglior[1])


def sorvolo(rel, corpo):
    """Dati di un sorvolo da righe rispetto al corpo. Restituisce un dizionario o None (nessun minimo interno)."""
    m = minimo_distanza(rel)
    if m is None:
        return None
    t, s = m
    rp, vp = norma(s[0:3]), norma(s[3:6])
    E = energia(s, GM[corpo])
    return dict(jd=t, rp=rp, vp=vp, E=E, quota=rp - RAGGIO[corpo], vinf=math.sqrt(2 * E) if E > 0 else None)


def legata_da(rel, corpo, soglia=None):
    """Indice del primo campione da cui la sonda resta legata al corpo (energia negativa dentro la sfera d'influenza, o entro la soglia
    data) fino all'ultimo, oppure None."""
    mu, soglia = GM[corpo], soglia or SFERA[corpo]
    k = len(rel)
    for j in reversed(range(len(rel))):
        r = rel[j]
        if energia(r[1:7], mu) < 0 and norma(r[1:4]) < soglia:
            k = j
        else:
            break
    return k if len(rel) - k >= 3 else None


def partenza_terra(geo):
    """Partenza dalla Terra da righe geocentriche: media di v∞ sui campioni fra 1 e 3 raggi d'influenza della Terra.
    Restituisce dict(vinf, c3, n, incertezza) o None se non ci sono campioni o l'orbita resta legata alla Terra."""
    mu = GM['earth']
    vs = []
    for r in geo:
        d = norma(r[1:4])
        if SFERA['earth'] <= d <= 3 * SFERA['earth']:
            vs.append(energia(r[1:7], mu))
    if not vs or sum(vs) / len(vs) <= 0:
        return None
    v = [math.sqrt(2 * e) for e in vs if e > 0]
    media = sum(v) / len(v)
    return dict(vinf=media, c3=media * media, n=len(v), incertezza=max(v) - min(v))


def previsto_passaggio(r, corpo, rel_pos, rel_vel):
    """Istante (JD) in cui l'orbita osculante rispetto al corpo passa al pericentro, più vicino all'istante r[0]; oppure r[0]."""
    try:
        el = S.elementi(rel_pos, rel_vel, GM[corpo])
        n = math.sqrt(GM[corpo] / abs(el['a']) ** 3)
        M = S.avvolgi(el['M']) if el['e'] < 1 else el['M']
        t = r[0] - M / n / 86400
        return t if abs(t - r[0]) <= 2 else r[0]
    except (ValueError, ZeroDivisionError):
        return r[0]


# ---------------------------------------------------------------- elaborazione di una sonda

class Elaborazione:
    """I dati di una fase (centro 'sun' o 'earth') e gli eventi che se ne ricavano. Ogni numero esce da una riga di Horizons."""
    t_cattura = None
    corpo_cattura = None
    d_terra = None
    gia_in_orbita = False                                   # vero se cattura() trova la sonda legata al corpo già dal primo campione
    salti = 0

    def __init__(self, hz, cmd, centro, t_a, t_b, tabelle, log=print):
        self.hz, self.cmd, self.centro = hz, cmd, centro
        self.t_a, self.t_b = t_a, t_b
        self.tabelle = tabelle                              # corpo -> (righe, tempi) nel sistema del centro della fase
        self.finestre = []                                  # (minuto iniziale, minuto finale, passo, righe della fase)
        self.dist = {}                                      # minuto -> distanza esatta (km) dal corpo vicino, dalle finestre
        self.dtab = {}                                      # minuto -> distanza dalle tabelle
        self.eventi = []
        self.partenza = None
        self.log = log

    def limita(self, a, b):
        return max(a, self.t_a), min(b, self.t_b)

    def rel(self, corpo, a, b, passo):
        """Righe rispetto al corpo, a passo fisso, dentro i limiti della fase."""
        a, b = self.limita(a, b)
        if b - a < 2 * passo / 1440:
            return []
        return self.hz.serie(self.cmd, corpo, a, b, passo)[1]

    def finestra(self, corpo, a, b, passo):
        """Come rel, ma registra la finestra: le sue righe sostituiranno quelle più rade della fase."""
        a, b = self.limita(a, b)
        if b - a < 2 * passo / 1440:
            return []
        rel = self.hz.serie(self.cmd, corpo, a, b, passo)[1]
        fase = rel if corpo == self.centro else self.hz.serie(self.cmd, self.centro, a, b, passo)[1]
        self.finestre.append((minuto(fase[0][0]), minuto(fase[-1][0]), passo, fase))
        if corpo != self.centro:
            for r in rel:
                k = minuto(r[0])
                d = norma(r[1:4])
                if d < self.dist.get(k, 1e30):
                    self.dist[k] = d
        return rel

    # -- incontri
    def incontro(self, corpo, t0, escludi=None):
        """Cerca un sorvolo del corpo intorno a t0 (±1,5 giorni, passo 10 minuti) e lo descrive con una finestra fitta
        (passo di circa un quarto del tempo rp/vp). Restituisce il dizionario del sorvolo o None. Un incontro con energia
        negativa (orbita legata) o con pericentro oltre la sfera d'influenza non è un sorvolo."""
        rel = self.rel(corpo, t0 - 1.5, t0 + 1.5, 10)
        if len(rel) < 5:
            return None
        s = sorvolo(rel, corpo)
        if not s or s['E'] <= 0 or s['rp'] > SFERA[corpo]:
            return None
        if escludi is not None and abs(s['jd'] - escludi) < 1:
            return None
        self.finestra(corpo, t0 - 1.5, t0 + 1.5, 10)
        h_f = int(max(1, min(60, round(s['rp'] / s['vp'] / 4 / 60))))
        if h_f < 10:
            larg = min(1.5, 300 * h_f / 1440)
            fine = self.finestra(corpo, s['jd'] - larg, s['jd'] + larg, h_f)
            s2 = sorvolo(fine, corpo) if fine else None
            if s2 and s2['E'] > 0:
                s = s2
        s['corpo'] = corpo
        s['passo_fitto'] = h_f
        self.eventi.append(dict(tipo='sorvolo', corpo=corpo, jd=round(s['jd'], 6), quota_km=round(s['quota'], 1),
                                vinf_kms=round(s['vinf'], 4), dist_km=round(s['rp'], 1)))
        self.log('    sorvolo %-8s %s  quota %.0f km  vinf %.3f km/s' % (corpo, S.testo_data(s['jd']), s['quota'], s['vinf']))
        return s

    def distanze_tabella(self, righe):
        """Per ogni riga, la distanza minima dai corpi delle tabelle, e la lista dei minimi locali sotto 3 raggi d'influenza:
        (corpo, istante previsto del pericentro, istante del campione)."""
        dmin = [1e30] * len(righe)
        cand = []
        for corpo, (tab, tempi) in self.tabelle.items():
            d, rel = [], []
            for r in righe:
                R = stato_in(tab, tempi, r[0])
                rp = (r[1] - R[0], r[2] - R[1], r[3] - R[2])
                rv = (r[4] - R[3], r[5] - R[4], r[6] - R[5])
                dd = norma(rp)
                d.append(dd)
                rel.append((rp, rv))
                if dd < dmin[len(d) - 1]:
                    dmin[len(d) - 1] = dd
            soglia = 3 * SFERA[corpo]
            if corpo == 'earth':
                self.d_terra = [(r[0], dd) for r, dd in zip(righe, d)]
            for k in range(1, len(righe) - 1):
                if d[k] < soglia and d[k] < d[k - 1] and d[k] <= d[k + 1]:
                    cand.append((corpo, previsto_passaggio(righe[k], corpo, rel[k][0], rel[k][1]), righe[k][0]))
        for k, r in enumerate(righe):
            self.dtab[minuto(r[0])] = dmin[k]
        return cand

    def episodi_terra(self):
        """Intervalli (JD) in cui la sonda sta a meno di 3 sfere d'influenza dalla Terra, dalle righe già esaminate."""
        out, ini, ult = [], None, None
        for t, d in (self.d_terra or []):
            if d < 3 * SFERA['earth']:
                ini = t if ini is None else ini
                ult = t
            elif ini is not None:
                out.append((ini, ult))
                ini = None
        if ini is not None:
            out.append((ini, ult))
        return out

    def cerca_sorvoli(self, righe):
        """Sorvoli di tutti i corpi delle tabelle lungo le righe della fase; per la fase attorno al Sole anche quelli della Luna."""
        fatti = []
        for corpo, tp, tk in sorted(self.distanze_tabella(righe), key=lambda c: c[2]):
            if any(c == corpo and abs(tp - t) < 2.5 for c, t in fatti):
                continue
            escludi = self.t_cattura if self.t_cattura and corpo == self.corpo_cattura else None
            s = self.incontro(corpo, tp, escludi=escludi)
            if s is None and abs(tp - tk) > 0.3:
                s = self.incontro(corpo, tk, escludi=escludi)
            fatti.append((corpo, s['jd'] if s is not None else tp))
        if self.centro == 'sun':                                        # vicino alla Terra può esserci anche la Luna: la si cerca a finestre di 3 giorni
            for ini, fin in self.episodi_terra():
                t0 = ini + 1.5
                while t0 < fin + 1.5:
                    if not any(c == 'moon' and abs(t0 - t) < 1.5 for c, t in fatti):
                        luna = self.incontro('moon', t0)
                        if luna:
                            fatti.append(('moon', luna['jd']))
                    t0 += 3.0
        return fatti

    def raffina(self, base, fattore=1, giri=4, richieste_max=80):
        """Infittisce dove la cubica fra due campioni vicini sbaglia più della tolleranza (errore stimato con stima_griglia):
        scarica a passo un ottavo gli intervalli segnalati e ripete, al massimo `giri` volte. Restituisce il rapporto
        peggiore rimasto fra errore stimato e tolleranza."""
        usate = 0
        for giro in range(giri + 1):
            righe, toll = self.assembla(base, fattore)
            stime = stima_griglia(righe)
            # Dove il passo è già di un minuto e la cubica sbaglia ancora, non è la griglia: sono i punti in cui Horizons unisce due
            # segmenti del suo file di traiettoria (salto di posizione, sull'ordine di migliaia di km per DSCOVR, decine di migliaia per PSP).
            # Si riportano nel registro e non contano nel rapporto.
            salti = [k for k, e in stime.items() if e > toll[k] and (righe[k + 1][0] - righe[k][0]) * 1440 < 1.5]
            segnalati = [k for k, e in stime.items() if e > toll[k] and k not in salti]
            peggio = max([e / toll[k] for k, e in stime.items() if k not in salti] or [0.0])
            if not segnalati or giro == giri:
                for k in salti[:3]:
                    self.log('    discontinuità nei dati di Horizons a %s (a passo di un minuto)' % S.testo_data(righe[k][0]))
                if peggio > 1:
                    k = max((i for i in stime if i not in salti), key=lambda i: stime[i] / toll[i])
                    self.log('    resta un rapporto %.1f a %s (passo %.1f min, errore stimato %.0f km, tolleranza %.0f km)' % (
                        peggio, S.testo_data(righe[k][0]), (righe[k + 1][0] - righe[k][0]) * 1440, stime[k], toll[k]))
                self.salti = len(salti)
                return peggio
            interv = []
            for k in segnalati:
                passo = int(round((righe[k + 1][0] - righe[k][0]) * 1440))
                if passo >= 2:
                    dt = righe[k][0] - righe[k - 1][0]
                    a, b = righe[k - 1][0] - dt, righe[k + 1][0] + dt
                    if interv and a <= interv[-1][1] + 2 * dt:
                        interv[-1][1] = b
                        interv[-1][2] = min(interv[-1][2], max(1, passo // 8))
                    else:
                        interv.append([a, b, max(1, passo // 8)])
            if interv and usate + len(interv) > richieste_max:
                self.log('    raffinamento rinunciato: %d intervalli da infittire (%s ... %s), rapporto %.1f' % (
                    len(interv), S.testo_data(interv[0][0]), S.testo_data(interv[-1][1]), peggio))
            if not interv or usate + len(interv) > richieste_max:
                return peggio
            self.log('    raffinamento %d: %d intervalli' % (giro + 1, len(interv)))
            for a, b, passo in interv:
                self.finestra(self.centro, a, b, passo)
            usate += len(interv)
        return peggio

    # -- cattura
    def cattura(self, corpo, soglia=None):
        """Cattura da parte del corpo: istante dopo il quale l'energia a due corpi resta negativa dentro la sfera d'influenza (o entro la
        soglia data) fino all'ultimo campione. Si individua su campioni giornalieri e si precisa a passo di un minuto. Accorcia la fase alla
        cattura. Restituisce dict(jd, rp, vp) o None."""
        _, rel = self.hz.serie(self.cmd, corpo, self.t_a, self.t_b, 1440)
        k = legata_da(rel, corpo, soglia)
        self.gia_in_orbita = k == 0
        if k is None or k == 0:
            return None
        a, b = rel[k - 1][0], rel[k][0]
        passo = max(1, -(-(minuto(b) - minuto(a)) // 1440))
        _, fine = self.hz.serie(self.cmd, corpo, a, b, passo)
        mu, soglia = GM[corpo], soglia or SFERA[corpo]
        j = len(fine) - 1
        while j > 0 and energia(fine[j - 1][1:7], mu) < 0 and norma(fine[j - 1][1:4]) < soglia:
            j -= 1
        t_c = fine[j][0]
        prima = [r for r in fine if r[0] <= t_c - 3 / 24] or fine[:1]
        E = energia(prima[-1][1:7], mu)
        self.t_b, self.t_cattura, self.corpo_cattura = t_c, t_c, corpo
        self.eventi.append(dict(tipo='cattura', corpo=corpo, jd=round(t_c, 6), vinf_kms=round(math.sqrt(2 * E), 4) if E > 0 else None))
        self.log('    cattura %-8s %s  vinf %s km/s' % (corpo, S.testo_data(t_c), '%.3f' % math.sqrt(2 * E) if E > 0 else 'n.d.'))
        return dict(jd=t_c, rp=norma(fine[j][1:4]), vp=norma(fine[j][4:7]))

    def avvicinamento_cattura(self, corpo, rp, vp):
        """Finestre fitte dell'ultimo giorno e mezzo prima della cattura (la fase finisce lì)."""
        t_c = self.t_cattura
        self.finestra(corpo, t_c - 1.5, t_c, 10)
        h_f = int(max(1, min(60, round(rp / vp / 4 / 60))))
        if h_f < 10:
            self.finestra(corpo, t_c - min(1.5, 300 * h_f / 1440), t_c, h_f)

    # -- partenza
    def finestra_partenza(self, primo):
        """Finestre fitte nei primi giorni (se la sonda parte da vicino alla Terra) e partenza dalla Terra (v∞, C3)."""
        if self.centro == 'sun':
            tab, tempi = self.tabelle['earth']
            R = stato_in(tab, tempi, primo[0])
            d0 = math.dist(primo[1:4], R[0:3])
        else:
            d0 = norma(primo[1:4])
        if d0 > 3 * SFERA['earth']:
            return
        rel = self.finestra('earth', self.t_a, self.t_a + 10, 30)
        self.finestra('earth', self.t_a, self.t_a + 1.5, 5)
        self.partenza = partenza_terra(rel)

    # -- assemblaggio
    def assembla(self, base, fattore):
        """Righe finali (le finestre sostituiscono le righe più rade) e tolleranza di ciascuna."""
        righe = {minuto(r[0]): r for r in base if r[0] <= self.t_b + 1e-9}
        for a, b, passo, fase in sorted(self.finestre, key=lambda w: -w[2]):
            for k in [k for k in righe if a <= k <= b]:
                del righe[k]
            for r in fase:
                righe[minuto(r[0])] = r
        chiavi = sorted(righe)
        out = [righe[k] for k in chiavi]
        mancanti = [r for r in out if minuto(r[0]) not in self.dist and minuto(r[0]) not in self.dtab]
        if mancanti and self.tabelle:
            self.distanze_tabella(mancanti)
        toll = []
        for k, r in zip(chiavi, out):
            d = self.dist.get(k, self.dtab.get(k, 1e30))
            toll.append(max(TOLL_MIN_KM, fattore * min(TOLL_CENTRO * norma(r[1:4]), TOLL_PIANETA * d)))
        return out, toll


# ---------------------------------------------------------------- documento

def salto_nei_dati(a, b):
    """Vero se fra due punti (jd, x, y, z, vx, vy, vz) la posizione salta: lo spostamento supera il doppio della velocità
    più alta dei due punti per il tempo trascorso, più 50 km. Nessun moto reale lo fa (la corda è più corta dell'arco, e in un
    intervallo la velocità non raddoppia); succede dove Horizons passa da un arco di determinazione orbitale al successivo.
    La pagina usa la stessa regola (rpSeam) e lì non unisce i due punti con una linea."""
    dt = (b[0] - a[0]) * 86400.0
    v = max(norma(a[4:7]), norma(b[4:7]))
    return norma([b[i] - a[i] for i in (1, 2, 3)]) > 2.0 * v * dt + 50.0


def punto_impossibile(r, centro):
    """Vero se il punto sta sotto la superficie del centro, o (fasi attorno a un pianeta o alla Luna) se va più veloce della
    velocità di fuga più V_INF_MAX."""
    d = norma(r[1:4])
    if d < RAGGIO[centro]:
        return True
    return centro != 'sun' and norma(r[4:7]) > math.sqrt(2.0 * GM[centro] / d + V_INF_MAX ** 2)


def togli_impossibili(righe, centro):
    """Toglie i punti che non sono un moto possibile: quelli di punto_impossibile e quelli isolati fra due salti, finché non ne
    restano. Fra i punti rimasti la pagina interpola come altrove; restituisce (righe, tolti)."""
    righe = list(righe)
    tolti = 0
    while len(righe) >= 3:
        n = len(righe)
        salti = [salto_nei_dati(righe[k], righe[k + 1]) for k in range(n - 1)]
        tieni = [not punto_impossibile(righe[k], centro) and not (0 < k < n - 1 and salti[k - 1] and salti[k]) for k in range(n)]
        if all(tieni):
            break
        tolti += tieni.count(False)
        righe = [r for r, t in zip(righe, tieni) if t]
    return righe, tolti


def pulisci_documento(doc):
    """Applica INIZIO_DATI e togli_impossibili a un documento già scritto (opzione --pulisci): nessuna richiesta a Horizons.
    Restituisce il numero di punti tolti; il documento passa poi da controlla_documento come gli altri."""
    tolti = 0
    t0 = S.jd_di(*INIZIO_DATI[doc['id']]) if doc['id'] in INIZIO_DATI else None
    fasi = []
    for f in doc['fasi']:
        righe = scompatta(f['dati'])
        if t0 is not None:
            n0 = len(righe)
            righe = [r for r in righe if r[0] >= t0]
            tolti += n0 - len(righe)
        righe, t = togli_impossibili(righe, f['centro'])
        tolti += t
        if len(righe) >= 2:
            fasi.append(dict(f, da=righe[0][0], a=righe[-1][0], n=len(righe), dati=impacchetta(righe)))
    if tolti:
        doc['fasi'] = fasi
        da, a = fasi[0]['da'], max(f['a'] for f in fasi)
        doc['eventi'] = [dict(e, jd=round(da, 6)) if e['tipo'] == 'inizio' else e for e in doc['eventi']
                         if 'jd' not in e or e['tipo'] == 'inizio' or da - 1e-6 <= e['jd'] <= a + 1e-6]
        if doc.get('partenza') and abs(doc['partenza']['jd'] - da) > 1e-6:
            doc['partenza'] = None
    return tolti


def jd_adesso(adesso):
    return S.jd_di(adesso.year, adesso.month, adesso.day, adesso.hour + adesso.minute / 60 + adesso.second / 3600)


def costruisci_documento(sigla, nome, cmd, centro, righe, eventi, partenza, adesso, fasi_corpo=(), fasi_extra=(), attorno=()):
    """Il dizionario da scrivere (contratto: versione 1). La prima fase è quella principale (attorno al Sole, o alla Terra per gli orbiter
    lunari e i punti di Lagrange); possono seguire eventuali fasi non sovrapposte sullo stesso centro (sonde L1/L2 longeve) e poi le fasi
    attorno ai corpi dei sorvoli e delle catture, in ordine di tempo: fasi_corpo è una lista di dict(corpo, punti). Le fasi intere
    attorno a un altro corpo (attorno, stesso formato) stanno con la principale, in ordine di tempo: una comincia dove finisce l'altra."""
    nome = re.sub(r'\s*\(-?\d+\)\s*$', '', nome).strip()          # Horizons aggiunge il numero fra parentesi
    ev = sorted(eventi, key=lambda e: (e.get('jd', e.get('da', 0)), e['tipo']))
    fasi = [{'centro': c, 'da': rr[0][0], 'a': rr[-1][0], 'n': len(rr), 'dati': impacchetta(rr)}
            for c, rr in sorted([(centro, righe)] + [(f['corpo'], f['punti']) for f in attorno], key=lambda x: x[1][0][0])]
    for rr in fasi_extra:
        if len(rr) >= 2:
            fasi.append({'centro': centro, 'da': rr[0][0], 'a': rr[-1][0], 'n': len(rr), 'dati': impacchetta(rr)})
    for f in sorted(fasi_corpo, key=lambda f: f['punti'][0][0]):
        fasi.append({'centro': f['corpo'], 'da': f['punti'][0][0], 'a': f['punti'][-1][0], 'n': len(f['punti']), 'dati': impacchetta(f['punti'])})
    return {'versione': 1, 'id': sigla, 'nome': nome, 'cmd': cmd, 'generato': iso_utc(adesso), 'fonte': 'JPL Horizons',
            'terna': 'ICRF', 'tempi': 'TDB',
            'fasi': fasi,
            'eventi': ev,
            'partenza': None if partenza is None else {'jd': partenza.get('jd', righe[0][0]), 'vinf_kms': round(partenza['vinf'], 4), 'c3_km2s2': round(partenza['c3'], 3),
                                                      'incertezza_kms': round(partenza['incertezza'], 4)},
            'oggi': round(jd_adesso(adesso), 6)}


def controlla_documento(doc):
    """Elenco dei problemi di un documento (vuoto se è buono)."""
    p = []
    try:
        if doc.get('versione') != 1 or doc.get('terna') != 'ICRF' or doc.get('tempi') != 'TDB':
            p.append('intestazione sbagliata')
        for k in ('id', 'nome', 'cmd', 'generato', 'fonte'):
            if not isinstance(doc.get(k), str) or not doc[k]:
                p.append('manca %s' % k)
        if not isinstance(doc.get('oggi'), (int, float)):
            p.append('manca oggi')
        fasi = doc['fasi']
        if not fasi:
            p.append('nessuna fase')
        punti_fasi = []
        percorso = []                                       # (centro, da, a) delle fasi che fanno il percorso, in ordine di tempo
        for n_fase, f in enumerate(fasi):
            if f['centro'] not in RAGGIO:
                p.append('centro sconosciuto')
            righe = scompatta(f['dati'])
            punti_fasi.append(righe)
            if len(righe) != f['n'] or len(righe) < 2:
                p.append('numero di punti sbagliato')
                continue
            if any(not all(math.isfinite(x) for x in r) for r in righe):
                p.append('numeri non finiti')
            if any(b[0] <= a[0] for a, b in zip(righe, righe[1:])):
                p.append('tempi non crescenti')
            if abs(righe[0][0] - f['da']) > 1e-9 or abs(righe[-1][0] - f['a']) > 1e-9:
                p.append('da/a non coincidono con i punti')
            c_ult, _, fine = percorso[-1] if percorso else (None, 0.0, 0.0)
            if not n_fase:
                percorso.append((f['centro'], f['da'], f['a']))
            elif f['centro'] != c_ult and abs(f['da'] - fine) < 1e-6:
                percorso.append((f['centro'], f['da'], f['a']))        # un altro corpo tiene la sonda: il percorso continua attorno a lui
            elif f['centro'] == c_ult and c_ult != 'sun' and f['da'] > fine + 1e-6:
                percorso.append((f['centro'], f['da'], f['a']))        # estensione operativa non sovrapposta (sonde L1/L2 longeve)
            elif f['centro'] == 'sun' or not any(c != f['centro'] and da - 1e-6 <= f['da'] and f['a'] <= a + 1e-6 for c, da, a in percorso):
                p.append('fase attorno a %s sovrapposta o fuori dal percorso' % f['centro'])
        # Un file che per queste sonde comincia attorno al Sole, o si ferma alla cattura o più di un giorno prima della fine della missione, è di una
        # versione vecchia dello strumento: non vale, così non prende il posto di quello giusto quando si riprendono i file del sito in linea, e si
        # rifà al primo giro.
        centri, ultimo, sigla = [c for c, _, _ in percorso], max([a for _, _, a in percorso] or [0.0]), doc.get('id')
        if (sigla in ORBITE_TERRESTRI and centri[:2] != ['earth', 'sun']) or (
                sigla in FINO_ALLA_FINE and (centri[-1:] != [CATTURA[sigla]] or ultimo < FINE.get(sigla, doc['oggi']) - 1)):
            p.append('percorso di una versione vecchia dello strumento, da rifare')
        for ev in doc['eventi']:
            if 'jd' in ev and not any(da - 1e-6 <= ev['jd'] <= a + 1e-6 for _, da, a in percorso):
                p.append('evento %s fuori dal percorso' % ev['tipo'])
        for ev in doc['eventi']:
            if ev['tipo'] == 'sorvolo':
                if ev['corpo'] not in RAGGIO or not (ev['quota_km'] > -0.1 * RAGGIO[ev['corpo']]) or not (0 < ev['vinf_kms'] < 100):
                    p.append('sorvolo non plausibile: %s' % ev)
            elif ev['tipo'] == 'cattura':
                if ev['corpo'] not in RAGGIO or (ev['vinf_kms'] is not None and not (0 < ev['vinf_kms'] < 100)):
                    p.append('cattura non plausibile: %s' % ev)
            if ev['tipo'] in ('sorvolo', 'cattura'):
                # ogni sorvolo e ogni cattura ha la sua fase attorno al corpo; per il sorvolo la distanza minima della fase coincide con quella dell'evento
                giuste = [righe for f, righe in zip(fasi[1:], punti_fasi[1:])
                          if f['centro'] == ev['corpo'] and f['da'] - 1e-6 <= ev['jd'] <= f['a'] + 2e-3]
                if not giuste:
                    p.append('manca la fase attorno a %s per l\'evento %s' % (ev.get('corpo'), ev['tipo']))
                elif ev['tipo'] == 'sorvolo':
                    dmin = pericentro_fase(giuste[0], ev['jd'])
                    if dmin is None or abs(dmin - ev['dist_km']) > max(TOLL_PERICENTRO_KM, 1e-4 * ev['dist_km']):
                        p.append('distanza minima della fase attorno a %s (%s) diversa da quella dell\'evento (%.1f km)' % (
                            ev['corpo'], 'n.d.' if dmin is None else '%.1f km' % dmin, ev['dist_km']))
        pa = doc.get('partenza')
        if pa is not None and not (0 < pa['vinf_kms'] < 100 and abs(pa['c3_km2s2'] - pa['vinf_kms'] ** 2) < 0.01 * pa['vinf_kms'] ** 2 + 0.01):
            p.append('partenza non plausibile')
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        p.append('formato non valido (%s)' % e)
    return p


# ---------------------------------------------------------------- fasi attorno ai corpi

def istante_distanza(a, b, soglia):
    """Istante fra le righe a e b in cui la distanza dal centro passa per la soglia (bisezione sulla cubica di Hermite)."""
    lo, hi = a[0], b[0]
    sotto = norma(a[1:4]) < soglia
    for _ in range(60):
        m = (lo + hi) / 2
        if (norma(hermite(a, b, m)[0:3]) < soglia) == sotto:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2


def finestra_fase(hz, cmd, corpo, t_ev, cov_a, cov_b, rp, cattura=False):
    """(inizio, fine) in JD della fase attorno al corpo per un evento all'istante t_ev. La fase comprende il tratto continuo, attorno
    all'evento, in cui la sonda sta sotto la soglia: FRAZIONE_SOI della sfera d'influenza, ma almeno due volte il pericentro (fino alla
    sfera intera) perché anche i sorvoli lontani abbiano un tratto; al più GIORNI_FASE_MAX per parte. Dentro la copertura [cov_a, cov_b]
    della fase principale. Per la cattura finisce all'istante della cattura (dove finisce il file). Restituisce None se mancano dati."""
    soglia = min(SFERA[corpo], max(FRAZIONE_SOI * SFERA[corpo], 2 * rp))
    if cattura:                                       # la cattura può avvenire al bordo della sfera (THEMIS attorno alla Luna): la soglia la comprende
        soglia = max(soglia, 1.05 * rp)
    a0 = jd_da_minuto(minuto(max(cov_a, t_ev - GIORNI_FASE_MAX)))
    b0 = jd_da_minuto(minuto(t_ev if cattura else min(cov_b, t_ev + GIORNI_FASE_MAX)))
    passo = 30 if corpo == 'moon' else 60
    passo = max(1, min(passo, int((b0 - a0) * 1440 / 6)))
    rel = hz.serie(cmd, corpo, a0, b0, passo)[1]
    if len(rel) < 4:
        return None
    d = [norma(r[1:4]) for r in rel]
    vicini = [k for k in range(len(rel)) if abs(rel[k][0] - t_ev) <= 1.0] or [min(range(len(rel)), key=lambda k: abs(rel[k][0] - t_ev))]
    k0 = min(vicini, key=lambda k: d[k])
    if d[k0] >= soglia:
        return None
    i = j = k0
    while i > 0 and d[i - 1] < soglia:
        i -= 1
    while j < len(rel) - 1 and d[j + 1] < soglia:
        j += 1
    t_in = rel[0][0] if i == 0 else istante_distanza(rel[i - 1], rel[i], soglia)
    t_out = rel[-1][0] if j == len(rel) - 1 else istante_distanza(rel[j], rel[j + 1], soglia)
    t_in = max(cov_a, jd_da_minuto(math.ceil(t_in * 1440)))
    t_out = min(cov_b, jd_da_minuto(math.floor(t_out * 1440)))
    if cattura:
        t_out = min(cov_b, jd_da_minuto(minuto(t_ev)))
    return (t_in, t_out) if t_out - t_in > 4 / 1440 else None


def unisci_finestre(finestre):
    """Unisce le finestre dello stesso corpo che si sovrappongono. finestre: lista di dict(corpo, da, a, eventi=[(tp, rp, vp, tipo)]).
    Restituisce la lista unita, in ordine di tempo."""
    out = []
    for f in sorted(finestre, key=lambda f: (f['corpo'], f['da'])):
        if out and out[-1]['corpo'] == f['corpo'] and f['da'] <= out[-1]['a']:
            out[-1]['a'] = max(out[-1]['a'], f['a'])
            out[-1]['eventi'] += f['eventi']
        else:
            out.append(dict(f, eventi=list(f['eventi'])))
    return sorted(out, key=lambda f: f['da'])


def intervalli_fase(righe, segnalati):
    """Intervalli [inizio, fine, passo] da infittire attorno ai campioni segnalati (campione prima e dopo compresi), uniti se vicini."""
    out = []
    for k in segnalati:
        passo = int(round((righe[k + 1][0] - righe[k][0]) * 1440))
        if passo < 2:
            continue
        dt = righe[k][0] - righe[k - 1][0]
        a, b = righe[k - 1][0] - dt, righe[k + 1][0] + dt
        if out and a <= out[-1][1] + 2 * dt:
            out[-1][1] = b
            out[-1][2] = min(out[-1][2], max(1, passo // 8))
        else:
            out.append([a, b, max(1, passo // 8)])
    return out


def campiona_fase(hz, cmd, corpo, t_in, t_out, eventi, log=print, richieste_max=40):
    """Campioni (righe rispetto al corpo) di una fase attorno a un corpo, e la loro tolleranza in km.
    Griglia uniforme da RIGHE_BASE_FASE righe, con una finestra a passo fitto (un sesto del tempo rp/vp, almeno un minuto) attorno
    a ogni evento; dove la cubica fra due campioni vicini sbaglierebbe più della tolleranza si infittisce ancora (fino a 4 giri)."""
    t_in, t_out = jd_da_minuto(minuto(t_in)), jd_da_minuto(minuto(t_out))
    span = (t_out - t_in) * 1440
    hb = max(1, math.ceil(span / RIGHE_BASE_FASE))
    righe = {minuto(r[0]): r for r in hz.serie(cmd, corpo, t_in, t_out, hb)[1]}
    if max(righe) < minuto(t_out):                       # la griglia uniforme può finire prima della fine della fase: si aggiunge l'ultimo istante
        for r in hz.serie(cmd, corpo, t_out, t_out, 1)[1]:
            righe[minuto(r[0])] = r

    def infittisci(a, b, passo):
        a, b = max(a, t_in), min(b, t_out)
        if (b - a) * 1440 < 2 * passo:
            return
        rr = hz.serie(cmd, corpo, jd_da_minuto(minuto(a)), jd_da_minuto(minuto(b)), passo)[1]
        if len(rr) < 2:
            return
        for k in [k for k in righe if minuto(rr[0][0]) <= k <= minuto(rr[-1][0])]:
            del righe[k]
        for r in rr:
            righe[minuto(r[0])] = r

    for tp, rp, vp, tipo in eventi:
        tau = rp / vp
        h_f = max(1, int(tau / 6 / 60))
        if h_f < hb:
            larg = min(span / 2880, 40 * tau / 86400)
            infittisci(tp - larg, tp if tipo == 'cattura' else tp + larg, h_f)
    usate = 0
    for giro in range(5):
        rr = [righe[k] for k in sorted(righe)]
        toll = [max(TOLL_FASE_MIN_KM, TOLL_FASE_REL * norma(r[1:4])) for r in rr]
        stime = stima_griglia(rr)
        segn = [k for k, e in stime.items() if e > toll[k]]
        interv = intervalli_fase(rr, segn)
        if not interv or giro == 4 or usate + len(interv) > richieste_max:
            peggio = max([e / toll[k] for k, e in stime.items() if (rr[k + 1][0] - rr[k][0]) * 1440 >= 1.5] or [0.0])   # a un minuto: salti di Horizons, non griglia
            return rr, toll, peggio
        for a, b, passo in interv:
            infittisci(a, b, passo)
        usate += len(interv)
    return rr, toll, 0.0


def pericentro_fase(punti, t):
    """Distanza minima dal centro vicino all'istante t, ricostruita dai punti tenuti con la cubica di Hermite, o None."""
    k = min(range(len(punti)), key=lambda i: abs(punti[i][0] - t))
    m = minimo_distanza(punti[max(0, k - 2):k + 3])
    return None if m is None else norma(m[1][0:3])


def costruisci_fasi_corpo(hz, cmd, bersagli, cov_a, cov_b, log=print):
    """Fasi attorno ai corpi per gli eventi di una sonda. bersagli: lista di (corpo, jd, rp km, vp km/s, tipo 'sorvolo' o 'cattura').
    Restituisce la lista di dict(corpo, da, a, eventi, righe, toll) con i campioni già scaricati (la decimazione si fa dopo)."""
    finestre = []
    for corpo, tp, rp, vp, tipo in bersagli:
        if corpo not in SFERA:
            continue
        w = finestra_fase(hz, cmd, corpo, tp, cov_a, cov_b, rp, cattura=(tipo == 'cattura'))
        if w is None:
            log('    nessuna fase attorno a %s per l\'evento del %s' % (corpo, S.testo_data(tp)))
            continue
        finestre.append(dict(corpo=corpo, da=w[0], a=w[1], eventi=[(tp, rp, vp, tipo)]))
    fasi = []
    for f in unisci_finestre(finestre):
        righe, toll, peggio = campiona_fase(hz, cmd, f['corpo'], f['da'], f['a'], f['eventi'], log)
        fasi.append(dict(f, righe=righe, toll=toll, griglia=peggio))
    return fasi


def decima_fasi(fasi, fattore):
    """Punti tenuti di ogni fase con la tolleranza moltiplicata per `fattore`, senza quelli che non sono un moto possibile. Aggiunge a ogni
    fase 'punti', 'kb' e 'confronti' (per ogni evento: istante, distanza dall'evento in km, distanza ricavata dai punti della fase in km o
    None). Una fase a cui restano meno di due punti non c'è."""
    out = []
    for f in fasi:
        toll = [fattore * t for t in f['toll']]
        tenuti = decima(f['righe'], toll)
        peggio, _ = scarto_massimo(f['righe'], tenuti, toll)
        if peggio > 1 + 1e-9:
            raise RuntimeError('la fase attorno a %s supera la tolleranza (%.3f)' % (f['corpo'], peggio))
        punti, _ = togli_impossibili([f['righe'][i] for i in tenuti], f['corpo'])
        if len(punti) < 2:
            continue
        confronti = [(tp, rp, pericentro_fase(punti, tp) if tipo == 'sorvolo' else None, tipo) for tp, rp, vp, tipo in f['eventi']]
        out.append(dict(f, punti=punti, kb=len(impacchetta(punti)) / 1024, confronti=confronti))
    return out


def istanti_in_orbita(righe, corpo):
    """Istanti (minuti interi) lungo l'orbita, a passo proporzionale alla scala di tempo locale sqrt(r³/μ): fitti al pericentro, radi all'apocentro.
    righe: campioni radi della fase; fra l'uno e il successivo la distanza dal corpo è quella dell'orbita osculante."""
    mu, out, t, fine = GM[corpo], [], righe[0][0], righe[-1][0]
    k, el, n = -1, None, 0.0
    while t < fine:
        while k < 0 or (k < len(righe) - 2 and righe[k + 1][0] <= t):
            k, el = k + 1, None
        if el is None:
            el = S.elementi(righe[k][1:4], righe[k][4:7], mu)
            n = math.sqrt(mu / abs(el['a']) ** 3) * 86400

        def scala(jd):
            M = el['M'] + n * (jd - righe[k][0])
            r = el['a'] * (1 - el['e'] * math.cos(S.kepler_e(M, el['e'])) if el['e'] < 1 else 1 - el['e'] * math.cosh(S.kepler_h(M, el['e'])))
            return math.sqrt(max(r, RAGGIO[corpo]) ** 3 / mu) / 86400

        out.append(minuto(t))
        h = scala(t) / PASSI_ORBITA
        t += max(1 / 1440, min(h, scala(t + h) / PASSI_ORBITA))          # verso il pericentro la scala cala: vale la più corta fra i due estremi del passo
    return sorted(set(out + [minuto(fine)]))


def scarti_fra_campioni(righe, corpo):
    """Per ogni intervallo [k, k+1] fra campioni vicini, quanto la cubica può sbagliare lì in mezzo (km). Due misure, vale la più grande:
    - quanto si sbaglierebbe se i due campioni mancassero: lo scarto fra loro e la cubica che unisce k−1 e k+2. Togliendone uno solo una spinta che cade
      a metà dell'intervallo non si vedrebbe: in quel punto la cubica torna giusta per caso;
    - quanto lo spostamento da k a k+1 si discosta da quello che danno le velocità ai due estremi e l'attrazione del corpo (trapezi con la correzione di
      Eulero e Maclaurin). Dove Horizons unisce due archi di dati la posizione salta, anche di decine di km, e la prima misura ne vede un quarto."""
    mu, out = GM[corpo], []
    for a, b in zip(righe, righe[1:]):
        h, qa, qb = (b[0] - a[0]) * 86400, mu / norma(a[1:4]) ** 3, mu / norma(b[1:4]) ** 3
        out.append(norma([b[j] - a[j] - h / 2 * (a[j + 3] + b[j + 3]) + h * h / 12 * (qa * a[j] - qb * b[j]) for j in (1, 2, 3)]))
    for k in range(1, len(righe) - 2):
        for r in (righe[k], righe[k + 1]):
            p = hermite(righe[k - 1], righe[k + 2], r[0])
            out[k] = max(out[k], math.dist(p[:3], r[1:4]))
    return out


def fase_in_orbita(hz, cmd, corpo, t_a, t_b, log=print):
    """Una fase intera attorno al corpo che tiene in orbita la sonda, da t_a a t_b. Si chiede a Horizons un elenco di istanti che segue l'orbita
    (istanti_in_orbita); dove la sonda è deviata (accensioni, sorvoli di una luna) i campioni non bastano, e si dimezzano gli intervalli finché basta;
    poi si tengono solo i punti che servono. Restituisce dict(corpo, punti, kb, passo, righe, scarto_km, griglia)."""
    _, sv = hz.serie(cmd, corpo, t_a, t_b, max(1, math.ceil((t_b - t_a) * 1440 / (RIGHE_RICHIESTA - 1))))
    if minuto(sv[-1][0]) < minuto(t_b):                     # la fase finisce proprio a t_b: lì comincia la successiva
        sv += hz.lista(cmd, corpo, [minuto(t_b)])
    righe = {minuto(r[0]): r for r in hz.lista(cmd, corpo, istanti_in_orbita(sv, corpo))}
    for giro in range(GIRI_ORBITA + 1):
        rr = [righe[m] for m in sorted(righe)]
        # Tre quarti della tolleranza sui campioni: fra due punti tenuti la cubica sbaglia di più a metà strada, e dove lì non cade un campione lo
        # scarto vero supera quello misurato fino a un quarto (l'errore va come t²(1−t)²: con due campioni in mezzo, 16/81 invece di 1/4 al quadrato).
        toll = [0.75 * max(TOLL_MIN_KM, TOLL_ORBITA * norma(r[1:4])) for r in rr]
        larghi = [(e / min(toll[k], toll[k + 1]), minuto(rr[k][0]), minuto(rr[k + 1][0])) for k, e in enumerate(scarti_fra_campioni(rr, corpo))]
        nuovi = [(a + b) // 2 for e, a, b in larghi if e > 1 and b - a > 1]
        if not nuovi or giro == GIRI_ORBITA:
            break
        righe.update((minuto(r[0]), r) for r in hz.lista(cmd, corpo, nuovi))
    tenuti = decima(rr, toll)
    _, peggio_km = scarto_massimo(rr, tenuti, toll)
    punti, n_via = togli_impossibili([rr[i] for i in tenuti], corpo)
    if n_via:
        log('    tolti %d punti che non sono un moto possibile' % n_via)
    kb = len(impacchetta(punti)) / 1024
    log('    in orbita attorno a %s %s -> %s  %d campioni in %d giri, %d punti, %.0f KB, scarto massimo %.1f km' % (
        corpo, S.testo_data(punti[0][0]), S.testo_data(punti[-1][0]), len(rr), giro + 1, len(punti), kb, peggio_km))
    return dict(corpo=corpo, punti=punti, kb=kb, passo=0, righe=len(rr), scarto_km=peggio_km, griglia=max([e for e, a, b in larghi if b - a > 1] or [0.0]))


def partenza_dopo_orbite(hz, cmd, t_a, t_b):
    """Per le sonde di ORBITE_TERRESTRI: (istante da cui l'energia rispetto alla Terra resta positiva, istante in cui finisce la fase attorno
    alla Terra). La fase finisce fuori da FRAZIONE_SOI della sfera d'influenza, con l'energia positiva (Mangalyaan, un giorno dopo la
    partenza): la pagina disegna la Terra con uno scarto fino a mille km rispetto al Sole, che più vicino si vedrebbe. Le STEREO le ha spinte
    via la Luna e l'energia diventa positiva solo a due milioni di km: la fase finisce all'uscita dalla sfera e il primo istante è None."""
    _, ore = hz.serie(cmd, 'earth', t_a, min(t_b, t_a + GIORNI_ORBITE_TERRESTRI), 60)
    mu, sfera = GM['earth'], SFERA['earth']
    k_l = max(k for k in range(len(ore)) if energia(ore[k][1:7], mu) <= 0)
    k_f = next(k for k in range(len(ore)) if norma(ore[k][1:4]) > (sfera if k <= k_l else FRAZIONE_SOI * sfera))
    if k_l >= k_f:
        return None, ore[k_f][0]
    _, minuti = hz.serie(cmd, 'earth', ore[k_l][0], ore[k_l + 1][0], 1)
    j = max(k for k in range(len(minuti)) if energia(minuti[k][1:7], mu) <= 0)
    return minuti[min(j + 1, len(minuti) - 1)][0], ore[k_f][0]


def tabella_luna(hz, t_a, t_b):
    """La Luna rispetto alla Terra, per capire quando una sonda in fase attorno alla Terra le si avvicina."""
    _, luna = hz.serie('301', 'earth', t_a, t_b, 360 if t_b - t_a > 3 else 30)
    return {'moon': (luna, [r[0] for r in luna])}


def elabora(hz, s, adesso, tabelle, log=print):
    """Traiettoria di una sonda di aggiorna_sonde.SONDE. Restituisce (documento, riepilogo) oppure solleva un errore."""
    sigla = s['id']
    cmd, atteso = (s['cmd'], s['nome']) if s['tipo'] != 'L' else PUNTI_L[sigla]
    nome, cov_a, cov_b = hz.copertura(cmd)
    if not re.search(atteso, nome, re.I):
        raise RuntimeError('Horizons ha restituito «%s», non la sonda attesa' % nome)
    corpo_c = CATTURA.get(sigla) or (s['c'] if s.get('scoperta') and s['tipo'] == 'fit' else None)
    centro = 'earth' if s['tipo'] == 'L' or corpo_c == 'moon' or s.get('c') == 'earth' else 'sun'
    t_a = jd_da_minuto(minuto(cov_a))
    if sigla in INIZIO_DATI:
        t_a = max(t_a, jd_da_minuto(minuto(S.jd_di(*INIZIO_DATI[sigla]))))
    t_b_cov = jd_da_minuto(minuto(cov_b))
    if s.get('fine') and S.fine_missione(s) > t_a + 0.5:
        t_b_cov = min(t_b_cov, jd_da_minuto(minuto(S.fine_missione(s))))
    t_b = t_b_cov
    finestra_L_recente = None
    if s['tipo'] == 'L':
        # Sonde L1/L2: se la copertura dura al massimo 12 anni (JWST, Euclid, DSCOVR, Aditya-L1, Roman) la teniamo tutta in una fase,
        # così nessun anno resta senza dati veri (circa 100 punti l'anno, meno di 100 KB); le missioni finite (con una data di fine:
        # Gaia, WMAP, ...) si tengono intere comunque. Per le missioni pluridecennali ancora attive (SOHO, ACE, Wind) teniamo il
        # primo anno (o tutto il viaggio fino all'inserimento, FINE_VIAGGIO_L) + una seconda fase operativa recente fino a cov_b:
        # fra le due la pagina segna la sonda nel punto stesso.
        if t_b_cov - t_a > 12 * GIORNI_L and not s.get('fine'):
            fv = FINE_VIAGGIO_L.get(sigla)
            t_b = min(t_b_cov, max(t_a + GIORNI_L, S.jd_di(*fv) if fv else 0))
            t2_a = jd_da_minuto(minuto(max(t_b + 1.0, jd_adesso(adesso) - 400.0)))
            if t_b_cov - t2_a > 2.0:
                finestra_L_recente = (t2_a, t_b_cov)
    log('  %s: copertura %s -> %s' % (nome, S.testo_data(t_a), S.testo_data(t_b)))
    if sigla in INIZIO_VICINO_LUNA:
        # THEMIS B e C girano due anni attorno alla Terra (orbite di circa un giorno) prima del trasferimento alla Luna: la fase
        # comincia cinque giorni prima del primo avvicinamento a meno di 2 sfere d'influenza lunari
        _, rl = hz.serie(cmd, 'moon', t_a, t_b, 1440)
        k = next((i for i, r in enumerate(rl) if norma(r[1:4]) < 2 * SFERA['moon']), None)
        if k is not None:
            t_a = max(t_a, jd_da_minuto(minuto(rl[k][0] - 5)))
            log('    la fase comincia al primo avvicinamento alla Luna: %s' % S.testo_data(t_a))
    attorno, t_fuga, voli = [], None, []                    # fasi intere attorno ad altri corpi, prima o dopo quella principale
    if sigla in ORBITE_TERRESTRI:
        t_fuga, t_esce = partenza_dopo_orbite(hz, cmd, t_a, t_b)
        log('    orbite attorno alla Terra fino al %s' % S.testo_data(t_fuga or t_esce))
        attorno.append(fase_in_orbita(hz, cmd, 'earth', t_a, t_esce, log))
        el = Elaborazione(hz, cmd, 'earth', t_a, t_esce, tabella_luna(hz, t_a, t_esce), log)
        el.cerca_sorvoli(attorno[0]['punti'])
        t_a, voli = t_esce, el.eventi                       # i sorvoli della Luna durante quelle orbite (STEREO)
    el = Elaborazione(hz, cmd, centro, t_a, t_b, tabelle, log)
    cat = el.cattura(corpo_c, FINO_ALLA_FINE.get(sigla)) if corpo_c else None
    if el.gia_in_orbita:                                    # nessun viaggio nei dati: una sola fase, attorno al corpo che la tiene
        x = fase_in_orbita(hz, cmd, corpo_c, t_a, t_b, log)
        ev = [dict(tipo='inizio', jd=round(x['punti'][0][0], 6))]
        doc = costruisci_documento(sigla, nome, cmd, corpo_c, x['punti'], ev, None, adesso)
        return doc, dict(passo=x['passo'], righe=x['righe'], punti=len(x['punti']), kb=x['kb'], fattore=1, scarto_km=x['scarto_km'],
                         griglia=x['griglia'], partenza=None, eventi=ev, fasi=[], fattore_fasi=1)
    if corpo_c and cat is None:
        log('    nessuna cattura da parte di %s nei dati: la fase arriva all\'ultima data' % corpo_c)
    span = el.t_b - el.t_a
    if centro == 'earth':
        el.tabelle = tabella_luna(hz, el.t_a, el.t_b)
    # passo base dalla scala di tempo dell'orbita
    p_sv = max(1, math.ceil(span * 1440 / 400))
    _, sv = hz.serie(cmd, centro, el.t_a, el.t_b, p_sv)
    passo = limita_righe(passo_base(sv, GM[centro], 5.0 if centro == 'earth' else 0.0), span)
    _, base = hz.serie(cmd, centro, el.t_a, el.t_b, passo)
    if minuto(base[-1][0]) < minuto(el.t_b) - 1 and cat is None:
        _, coda = hz.serie(cmd, centro, el.t_b - 1 / 1440, el.t_b, 1)
        base.append(coda[-1])
    log('    passo base %d min, %d righe' % (passo, len(base)))
    el.finestra_partenza(base[0])
    if cat:
        el.avvicinamento_cattura(corpo_c, cat['rp'], cat['vp'])
    el.cerca_sorvoli(base)
    rapporto = el.raffina(base, richieste_max=max(80, int(span / 15)))   # fasi lunghe con molti pericentri (Wind 1994-2004): più richieste
    # punti da tenere
    for f in FATTORI_TOLL:
        righe, toll = el.assembla(base, f)
        tenuti = decima(righe, toll)
        punti = [righe[i] for i in tenuti]
        kb = len(impacchetta(punti)) / 1024
        if kb <= KB_MAX:
            break
    peggio, peggio_km = scarto_massimo(righe, tenuti, toll)
    if peggio > 1 + 1e-9:
        raise RuntimeError('la ricostruzione supera la tolleranza (%.3f)' % peggio)
    punti, n_via = togli_impossibili(punti, centro)
    if n_via:
        log('    tolti %d punti che non sono un moto possibile (sotto la superficie, troppo veloci o isolati fra due salti)' % n_via)
    inizio = attorno[0]['punti'][0][0] if attorno else punti[0][0]
    el.eventi += voli + [dict(tipo='inizio', jd=round(inizio, 6))]
    # fasi attorno ai corpi, una per ogni sorvolo e cattura
    bersagli = []
    for e in el.eventi:
        if e['tipo'] == 'sorvolo':
            bersagli.append((e['corpo'], e['jd'], e['dist_km'], math.sqrt(e['vinf_kms'] ** 2 + 2 * GM[e['corpo']] / e['dist_km']), 'sorvolo'))
        elif e['tipo'] == 'cattura' and cat:
            bersagli.append((e['corpo'], e['jd'], cat['rp'], cat['vp'], 'cattura'))
    fasi_c = costruisci_fasi_corpo(hz, cmd, bersagli, inizio, punti[-1][0], log)
    fattore_c = 1
    for fattore_c in FATTORI_TOLL:
        fasi_d = decima_fasi(fasi_c, fattore_c)
        if kb + sum(x['kb'] for x in fasi_d) <= KB_SONDA_MAX:
            break
    else:                                                  # pesa la fase principale (TESS): le altre restano alla tolleranza piena, se no i pericentri non tornano
        fattore_c = 1
        fasi_d = decima_fasi(fasi_c, fattore_c)
    for x in fasi_d:
        for tp, rp, dmin, tipo in x['confronti']:
            log('    fase %-8s %s -> %s  %d punti  %.1f KB  %s' % (x['corpo'], S.testo_data(x['da']), S.testo_data(x['a']), len(x['punti']), x['kb'],
                'cattura' if tipo == 'cattura' else 'pericentro %.2f km (evento %.2f km, scarto %+.2f)' % (dmin, rp, dmin - rp) if dmin is not None else 'pericentro n.d.'))
    fasi_extra = []
    if finestra_L_recente is not None:
        t2_a, t2_b = finestra_L_recente
        span2 = t2_b - t2_a
        p_sv2 = max(1, math.ceil(span2 * 1440 / 400))
        _, sv2 = hz.serie(cmd, centro, t2_a, t2_b, p_sv2)
        passo2 = limita_righe(passo_base(sv2, GM[centro], 5.0), span2)
        _, base2 = hz.serie(cmd, centro, t2_a, t2_b, passo2)
        if minuto(base2[-1][0]) < minuto(t2_b) - 1:
            _, coda2 = hz.serie(cmd, centro, t2_b - 1 / 1440, t2_b, 1)
            base2.append(coda2[-1])
        el2 = Elaborazione(hz, cmd, centro, t2_a, t2_b, {}, log)
        for f2 in FATTORI_TOLL:
            r2, toll2 = el2.assembla(base2, f2)
            ten2 = decima(r2, toll2)
            punti2 = [r2[i] for i in ten2]
            if len(impacchetta(punti2)) / 1024 <= KB_MAX:
                break
        fasi_extra.append(togli_impossibili(punti2, centro)[0])
        log('    fase recente L %s -> %s  %d punti' % (S.testo_data(punti2[0][0]), S.testo_data(punti2[-1][0]), len(punti2)))
    if cat and sigla in FINO_ALLA_FINE:                     # comincia dove finisce quella attorno alla Terra
        attorno.append(fase_in_orbita(hz, cmd, corpo_c, punti[-1][0], t_b, log))
    if t_fuga and el.partenza:
        el.partenza['jd'] = t_fuga
    doc = costruisci_documento(sigla, nome, cmd, centro, punti, el.eventi, el.partenza, adesso, fasi_d, fasi_extra, attorno)
    riep = dict(passo=passo, righe=len(righe), punti=len(punti), kb=kb, fattore=f, scarto_km=peggio_km, griglia=rapporto,
                partenza=el.partenza, eventi=el.eventi, fasi=fasi_d, fattore_fasi=fattore_c)
    return doc, riep


def tabelle_pianeti(hz, t_a, t_b, log=print):
    """Posizioni eliocentriche dei pianeti sull'intervallo, a passo grosso (bastano per vedere quando una sonda si avvicina)."""
    out = {}
    for corpo in PIANETI:
        _, righe = hz.serie(ID_CORPO[corpo], 'sun', t_a, t_b, PASSO_TABELLA[corpo])
        out[corpo] = (righe, [r[0] for r in righe])
    return out


# ---------------------------------------------------------------- programma

def leggi_file(f):
    try:
        return json.loads(f.read_text(encoding='utf-8'))
    except Exception:
        return None


def eta_giorni(doc, adesso):
    try:
        t = datetime.datetime.strptime(doc['generato'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc)
        return (adesso - t).total_seconds() / 86400
    except Exception:
        return 1e9


def scrivi_indice(cartella, adesso):
    sonde = {}
    for f in sorted(cartella.glob('*.json')):
        if f.name == 'indice.json':
            continue
        d = leggi_file(f)
        if d and not controlla_documento(d):
            sonde[d['id']] = {'da': d['fasi'][0]['da'], 'a': max(x['a'] for x in d['fasi']), 'kb': round(f.stat().st_size / 1024, 1)}
    (cartella / 'indice.json').write_text(json.dumps({'versione': 1, 'generato': iso_utc(adesso), 'sonde': sonde}, separators=(',', ':')) + '\n', encoding='utf-8')
    return sonde


def riprendi(base, cartella, ids):
    """Copia nella cartella i file del sito in linea più recenti di quelli locali (e validi)."""
    base_url = base.rstrip('/') + '/data/traiettorie/'
    try:
        rich_ind = urllib.request.Request(base_url + 'indice.json', headers={'User-Agent': AGENTE})
        with urllib.request.urlopen(rich_ind, timeout=90) as r:
            json.loads(r.read().decode('utf-8'))
    except Exception as e:
        print('Sito in linea: indice traiettorie non disponibile (%s)' % e)
        return
    for i in ids:
        try:
            rich = urllib.request.Request(base_url + '%s.json' % i, headers={'User-Agent': AGENTE})
            with urllib.request.urlopen(rich, timeout=90) as r:
                doc = json.loads(r.read().decode('utf-8'))
            locale = leggi_file(cartella / (i + '.json'))
            if (locale and str(doc.get('generato', '')) <= str(locale.get('generato', ''))) or controlla_documento(doc) or doc.get('id') != i:
                continue
            cartella.mkdir(parents=True, exist_ok=True)
            (cartella / (i + '.json')).write_text(json.dumps(doc, separators=(',', ':'), ensure_ascii=False) + '\n', encoding='utf-8')
            print('Ripresa dal sito in linea la traiettoria %s del %s' % (i, doc['generato']))
        except Exception as e:
            print('Sito in linea: nessuna traiettoria %s da riprendere (%s)' % (i, e))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--cartella', default=str(RADICE / 'data' / 'traiettorie'), help='cartella dei file (predefinita: data/traiettorie/ del sito)')
    ap.add_argument('--solo', default='', help='sigle da aggiornare, separate da virgola (predefinito: tutte)')
    ap.add_argument('--prova', action='store_true', help='calcola e stampa, ma non scrive nulla')
    ap.add_argument('--forza', action='store_true', help='rifà anche i file più giovani di 7 giorni')
    ap.add_argument('--in-linea', default='', metavar='INDIRIZZO', help='indirizzo del sito già pubblicato, da cui riprendere i file se più recenti')
    ap.add_argument('--solo-ripresa', action='store_true', help='con --in-linea: tiene i file del sito già pubblicato e non chiede nulla a Horizons')
    ap.add_argument('--cache', default='', metavar='CARTELLA', help='salva qui le risposte di Horizons e le riusa se già presenti')
    ap.add_argument('--minuti', type=float, default=0, help='tempo massimo: oltre, non comincia altre sonde (0 = senza limite)')
    ap.add_argument('--pulisci', action='store_true', help='toglie dai file esistenti i punti che non sono un moto possibile, senza chiedere nulla a Horizons')
    arg = ap.parse_args(argv)
    if arg.pulisci:
        cartella = pathlib.Path(arg.cartella)
        solo = {x.strip().upper() for x in arg.solo.split(',') if x.strip()}
        for f in sorted(cartella.glob('*.json')):
            d = leggi_file(f)
            if f.name == 'indice.json' or not d or (solo and d.get('id') not in solo):
                continue
            n = pulisci_documento(d)
            if n:
                problemi = controlla_documento(d)
                if problemi:
                    print('%-8s %d punti da togliere, ma il file non sarebbe valido: %s' % (d['id'], n, '; '.join(problemi)))
                    continue
                print('%-8s tolti %d punti' % (d['id'], n))
                if not arg.prova:
                    f.write_text(json.dumps(d, separators=(',', ':'), ensure_ascii=False) + '\n', encoding='utf-8')
        if not arg.prova:
            scrivi_indice(cartella, datetime.datetime.now(datetime.timezone.utc))
        return 0
    inizio = time.monotonic()
    cartella = pathlib.Path(arg.cartella)
    solo = {x.strip().upper() for x in arg.solo.split(',') if x.strip()}
    sonde = [s for s in S.SONDE if (not solo or s['id'] in solo) and s['id'] not in SENZA_FILE]
    adesso = datetime.datetime.now(datetime.timezone.utc)
    if arg.in_linea and not arg.prova:
        riprendi(arg.in_linea, cartella, [s['id'] for s in sonde])
    if arg.solo_ripresa:
        ind = scrivi_indice(cartella, adesso) if cartella.exists() else {}
        print('Nessuna richiesta a Horizons. Indice: %d sonde, %.0f KB in tutto' % (len(ind), sum(v['kb'] for v in ind.values())))
        return 0 if ind else 1
    da_fare = []
    for s in sonde:
        d = leggi_file(cartella / (s['id'] + '.json'))
        finita = bool(d and s.get('fine')) and str(d.get('generato', ''))[:10] > s['fine']       # file fatto a missione finita: i dati non cambiano più
        if d and not controlla_documento(d) and (finita or eta_giorni(d, adesso) < ETA_MASSIMA_GIORNI) and not arg.forza and not arg.prova:
            print('%-8s %s: lo tengo' % (s['id'], 'file completo, missione finita' if finita else 'file di %.1f giorni fa' % eta_giorni(d, adesso)))
        else:
            da_fare.append(s)
    # prima le sonde appena scoperte, poi quelle senza file, poi le altre dalla più vecchia:
    # se il tempo finisce, il lavoro fatto resta e il giro dopo riparte da dove si era fermato
    da_fare.sort(key=lambda s: (not s.get('scoperta'), -eta_giorni(leggi_file(cartella / (s['id'] + '.json')) or {}, adesso)))
    hz = Orizzonte(arg.cache or None)
    if arg.minuti:
        hz.scadenza = inizio + arg.minuti * 60             # anche una sonda lunga si ferma qui: il passo del flusso non scade più
    riuscite, fallite, validi = 0, 0, len(sonde) - len(da_fare)
    if arg.minuti:
        # solo per sapere che date copre, ogni sonda costa tre richieste: si comincia da quelle che ci stanno, al più due al minuto
        quante = max(1, int(arg.minuti * 2))
        if len(da_fare) > quante:
            print('Al prossimo giro: ' + ' '.join(s['id'] for s in da_fare[quante:]))
            da_fare = da_fare[:quante]
    if da_fare:
        cop = {}
        for s in da_fare:
            try:
                nm_c, ca_c, cb_c = hz.copertura(s['cmd'] if s['tipo'] != 'L' else PUNTI_L[s['id']][0])
                if s.get('fine'):
                    cb_c = min(cb_c, S.fine_missione(s))
                if s['tipo'] != 'L' and s.get('c') == 'earth' and s['id'] not in CATTURA and cb_c - ca_c > GIORNI_L:
                    # TESS: il percorso disegnato sarebbe un groviglio di centinaia di orbite quasi uguali; la pagina usa gli elementi di probes.json
                    print('%s\n  nessun file: gira attorno alla Terra per più di un anno' % s['id'])
                    continue
                cop[s['id']] = (nm_c, ca_c, cb_c)
            except Exception as e:
                fallite += 1
                print('%s\n  NON aggiornata (copertura Horizons fallita: %s)' % (s['id'], e))
        tabelle = None
        try:
            if cop:
                tabelle = tabelle_pianeti(hz, min(c[1] for c in cop.values()) - 5, max(c[2] for c in cop.values()) + 5)
        except Exception as e:
            print('Horizons non ha dato le tabelle dei pianeti (%s): i file esistenti restano come sono.' % e)
        for s in da_fare:
            if s['id'] not in cop or not tabelle:
                continue
            if arg.minuti and time.monotonic() - inizio > arg.minuti * 60:
                print('%s\n  rimandata al prossimo giro: superati i %.0f minuti' % (s['id'], arg.minuti), flush=True)
                continue
            print('%s' % s['id'], flush=True)
            try:
                doc, riep = elabora(hz, s, adesso, tabelle)
                problemi = controlla_documento(doc)
                if problemi:
                    raise RuntimeError('; '.join(problemi))
                kb = len(json.dumps(doc, separators=(',', ':'))) / 1024
                print('  %d punti, %.1f KB, passo base %d min, scarto massimo %.2f km, griglia %.2f della tolleranza' % (riep['punti'], kb, riep['passo'], riep['scarto_km'], riep['griglia']))
                riuscite += 1
                if not arg.prova:
                    cartella.mkdir(parents=True, exist_ok=True)
                    (cartella / (s['id'] + '.json')).write_text(json.dumps(doc, separators=(',', ':'), ensure_ascii=False) + '\n', encoding='utf-8')
                    scrivi_indice(cartella, adesso)              # subito: se il passo viene interrotto, questa sonda resta
            except Exception as e:
                fallite += 1
                print('  NON aggiornata (%s): %s' % ('resta il file di prima' if (cartella / (s['id'] + '.json')).exists() else 'nessun file', e))
    print('%d traiettorie aggiornate, %d non aggiornate, %d già recenti. Richieste a Horizons: %d.' % (riuscite, fallite, validi, hz.richieste))
    if not arg.prova and cartella.exists() and (riuscite or validi):
        ind = scrivi_indice(cartella, adesso)
        print('Indice: %d sonde, %.0f KB in tutto' % (len(ind), sum(v['kb'] for v in ind.values())))
    return 0 if (riuscite or validi) else 1


if __name__ == '__main__':
    sys.exit(main())

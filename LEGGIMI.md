# Keplario: sito autonomo e app installabile

Keplario, il planetario delle orbite (in inglese *the orbit planetarium*): il nome unisce Keplero e «planetario».
Fino al 15 novembre 2026 il progetto si chiamava Atlante Orbitale.

Questa cartella è il sito completo. Non dipende da altri servizi per funzionare:
librerie, caratteri, texture e dati sono tutti qui dentro. È un sito statico, quindi va bene
qualsiasi hosting; le istruzioni qui sotto usano GitHub Pages perché è gratuito e sa anche
aggiornare i dati da solo ogni giorno.

## Provarlo sul tuo computer

Serve Python 3. Dal terminale, dentro questa cartella:

```
python3 -m http.server 8000
```

poi apri `http://localhost:8000` nel browser. Aprire `index.html` con un doppio clic non basta:
il browser blocca la lettura dei file di dati se la pagina non arriva da un server.

## Pubblicarlo su GitHub Pages

1. Crea un repository su GitHub (per esempio `keplario`). Con un account gratuito deve essere pubblico.
2. Carica **il contenuto** di questa cartella nel ramo `main`, compresa la cartella nascosta `.github`.
3. Nel repository apri **Settings → Pages** e alla voce **Source** scegli **GitHub Actions**.
4. Apri la scheda **Actions**, scegli «Aggiorna i dati e pubblica il sito» e premi **Run workflow**.
5. Dopo un paio di minuti il sito è all'indirizzo `https://TUO-NOME.github.io/keplario/` (in inglese `…/keplario/en/`).

Da quel momento il flusso riparte da solo ogni giorno alle 04:23 UTC e a ogni modifica che carichi.

## Nome del repository

**Il repository si chiama `KEPLARIO` e resta così**: il sito è già nei motori di ricerca a questo indirizzo (GitHub Pages distingue le maiuscole) e `SITO` in `strumenti/costruisci_sito.py` è `https://ottonspace.github.io/KEPLARIO/`. Rinominarlo farebbe perdere l'indirizzo indicizzato. Il resto di questa sezione vale solo se un giorno cambierai nome.

### Come cambiare nome al repository

Il repository esistente si rinomina senza perdere nulla: **Settings → General → Repository name** → `keplario` → **Rename**.
GitHub reindirizza da solo il vecchio indirizzo del repository, ma **non** quello del sito: dopo il cambio il sito è a
`https://ottonspace.github.io/KEPLARIO/` e il vecchio `…/ATLANTE-ORBITALE/` smette di funzionare. Poiché il sito non era ancora
nei motori di ricerca, conviene farlo adesso. Poi riavvia il flusso (Actions → «Aggiorna i dati e pubblica il sito» → Run workflow).
Se preferisci tenere il vecchio nome del repository, rimetti il vecchio indirizzo nella variabile `SITO` di `strumenti/costruisci_sito.py`.

## Italiano e inglese

La pagina si apre in inglese per chi ha il browser in un'altra lingua e in italiano per chi lo ha in italiano; il pulsante EN/IT
in alto cambia lingua e la ricorda. Per i motori di ricerca ci sono due indirizzi, `…/keplario/` (italiano) e `…/keplario/en/`
(inglese, stessa pagina con titolo e descrizione in inglese), collegati fra loro e tutti e due nella `sitemap.xml`; anche
`?lang=en` alla fine dell'indirizzo apre la versione inglese.

## Farlo trovare su Google e Bing

Un sito nuovo non compare subito nelle ricerche: i motori lo trovano seguendo i link da altri siti, e senza
nessun link possono passare settimane. Per accelerare (gratis, una volta sola):

1. **Google Search Console** (https://search.google.com/search-console): «Aggiungi proprietà» → tipo **Prefisso URL** →
   `https://ottonspace.github.io/KEPLARIO/`. Come verifica scegli **File HTML**: scarica il file che ti dà
   (si chiama `google` seguito da lettere e numeri, `.html`), caricalo nella cartella principale del repository e aspetta
   che il flusso «Aggiorna i dati e pubblica il sito» finisca (scheda Actions); poi torna su Search Console e premi **Verifica**.
   Verificato il sito, apri **Sitemap** e invia `sitemap.xml`; poi in **Controllo URL** incolla l'indirizzo del sito
   e premi **Richiedi indicizzazione**.
2. **Bing Webmaster Tools** (https://www.bing.com/webmasters): «Importa da Google Search Console», così non serve rifare la verifica.
   Bing fornisce i risultati anche a DuckDuckGo, Yahoo ed Ecosia.
3. Metti il link al sito dove capita: profilo GitHub (campo «Website» del repository), LinkedIn, forum, pagina del corso.
   Ogni link da un sito già noto aiuta.

Il sito ha già quello che serve ai motori: titolo e descrizione, indirizzo canonico, `sitemap.xml`, dati strutturati
schema.org (WebApplication) e un'immagine di anteprima (`icone/anteprima.jpg`) per i link condivisi.
L'indirizzo del sito è scritto in `strumenti/costruisci_sito.py` (variabile `SITO`): se cambia, aggiornalo lì e riconverti.
Un dominio tutto tuo (per esempio `keplario.com` o `keplario.it`, una decina di euro all'anno; controlla che sia libero) si collega a GitHub Pages da
**Settings → Pages → Custom domain** e rende il nome più facile da ricordare, ma non è necessario per comparire nelle ricerche.

## Installarlo come applicazione

Il sito pubblicato (o `localhost`) si installa come un'app, con la sua icona e la sua finestra:

- **Computer, Chrome o Edge:** pulsante **Installa** nella striscia in alto dell'app, oppure l'icona di installazione nella barra dell'indirizzo.
- **Android, Chrome:** pulsante **Installa**, oppure menu ⋮ → «Aggiungi a schermata Home».
- **iPhone e iPad, Safari:** Condividi → «Aggiungi alla schermata Home». L'aspetto della striscia con l'ora e la batteria iOS lo legge
  solo in questo momento: se l'icona è di prima del 22 dicembre 2026 e la barra in alto si vede sfocata, toglila, apri il sito in una scheda
  nuova e aggiungila di nuovo. Le missioni salvate nell'app stanno con quell'icona: prima di toglierla
  salvale in un file (Missioni → «Salva in un file») e poi riaprilo.
- **Mac, Safari:** File → «Aggiungi al Dock».

Dopo la prima apertura l'app parte anche senza rete, con gli ultimi dati scaricati. Le missioni
che progetti restano salvate nel browser del dispositivo su cui le hai create.

## Come si aggiornano i dati

| Dato | File | Fonte | Chi lo aggiorna |
| --- | --- | --- | --- |
| Satelliti terrestri | `data/active.txt`, `data/meta.json` | CelesTrak, con una copia su GitHub come riserva (i satelliti con numero da 100 000 in su, che la copia non ha, restano quelli del catalogo precedente) | `strumenti/aggiorna_tle.py`, ogni giorno |
| Data e sito reali dei lanci | `data/lanci.json` | catalogo SATCAT di CelesTrak | `strumenti/aggiorna_tle.py`, ogni giorno |
| Catalogo storico dal 1957, masse e misure di satelliti e sonde | `data/gcat.json` | SATCAT di CelesTrak e GCAT di J. McDowell | `strumenti/aggiorna_gcat.py`, ogni settimana |
| Elementi orbitali dei satelliti spenti | `data/spenti.json` | CelesTrak, per nome, per lancio o per numero, poche richieste al giorno: gli elementi si raccolgono a poco a poco | `strumenti/aggiorna_spenti.py`, ogni giorno |
| Satelliti e stadi di razzo visibili a occhio nudo, treni di Starlink | `data/luminosi.json` | i due cataloghi qui sopra, i gruppi «visual» e «last-30-days» di CelesTrak, le misure di GCAT, le magnitudini misurate di Heavens-Above e A. Mallama; con la luce stimata di tutti gli altri, per «Che cos'era?» | `strumenti/aggiorna_luminosi.py`, ogni giorno |
| Attività solare e geomagnetica | `data/meteo_spaziale.json` | CelesTrak («Space Weather Data», ultimi cinque anni e previsioni, uniti ai giorni già raccolti) | `strumenti/aggiorna_meteo_spaziale.py`, ogni giorno |
| Tipo di missione dei satelliti | `data/missioni.json` | gruppi GP di CelesTrak, più i nomi delle costellazioni | `strumenti/aggiorna_missioni.py`, ogni giorno |
| Sonde oltre l'orbita terrestre; per chi gira attorno a Luna, Marte, Mercurio e, molto in alto, alla Terra (TESS) elementi medi a pezzi, da dieci giorni fa alla fine delle previsioni | `data/probes.json` | JPL Horizons | `strumenti/aggiorna_sonde.py`, ogni giorno (gli elementi a pezzi vogliono numpy); quelle del passato solo a mano, con `--solo` |
| Traiettorie reali delle sonde | `data/traiettorie/<SIGLA>.json`, `data/traiettorie/indice.json` | JPL Horizons | `strumenti/aggiorna_traiettorie.py`, un file si rifà dopo 7 giorni, al giro di ogni giorno, finché la missione è in corso; quando cambia solo il sito restano i file già in linea |
| Orbite degli anni passati: un'ottantina di satelliti (ISS, Mir, Hubble, Tiangong, geostazionari storici) | `data/storici/<NORAD>.json`, `data/storici/indice.json` | JPL Horizons, che le ricava dai TLE pubblicati allora | `strumenti/aggiorna_storici.py`, ogni settimana si aggiungono gli ultimi giorni |
| Orbite degli anni passati: sonde attorno a Luna, Mercurio, Venere, Marte e, molto in alto, alla Terra (TESS) | `data/storici/sonde.json` | JPL Horizons | `strumenti/aggiorna_orbiter.py`, ogni settimana si aggiungono gli ultimi giorni |
| Spinta vera dei motori elettrici (Dawn, Deep Space 1, Hayabusa 2, BepiColombo, Psyche), giorno per giorno | `data/spinta.json` | posizioni e velocità di JPL Horizons, meno la gravità | `strumenti/aggiorna_spinta.py`, una missione in corso si rifà ogni 14 giorni |
| Fasce di radiazione (Sistemi e missione): mappe AE-8 e AP-8, i loro campi magnetici, IGE-2006, MEO-V2, tempeste solari, dose dietro l'alluminio | `data/fasce.json` | NASA, ONERA, NIST e norma ECSS-E-ST-10-04C, attraverso i pacchetti Python radbelt e SpacePy | `strumenti/radiazioni/prepara_dati.py`, a mano: i modelli non cambiano |
| Attività solare dal 1° ottobre 1957 al 1999 | `data/meteo_passato.json` | CelesTrak («Space Weather Data») | fisso (`strumenti/aggiorna_meteo_spaziale.py --passato`) |
| Campo magnetico terrestre dal 1900 | `data/igrf.json` | IGRF-14 | fisso (`strumenti/genera_igrf.py`), fino alla prossima edizione |
| Orientamento della Terra (UT1 − UTC, polo) | `data/eop.json` | IERS: serie C04 (Osservatorio di Parigi) e Bollettino A (USNO) | `strumenti/aggiorna_eop.py`, ogni giorno |
| Asteroidi del laboratorio (sorvoli multipli) | `data/asteroidi/<ID>.json`, `data/asteroidi/indice.json` | JPL Horizons | `strumenti/aggiorna_asteroidi.py`, un file si rifà quando JPL pubblica una soluzione nuova dell'orbita (controllo settimanale) |
| Pianeti del laboratorio (Tra pianeti, sorvoli) | `data/pianeti/<pianeta>_<anno>.json`, `data/pianeti/indice.json` | JPL DE440 | `strumenti/aggiorna_pianeti.py`, a mano: DE440 non cambia |
| Schemi di costellazione con meno satelliti (Comunicazioni) | dentro `sorgente/laboratorio/comunicazioni.html`, costante `WT` | calcolo nostro, `strumenti/walker/schemi.c` | `strumenti/walker/tabella.py`, a mano: circa tre ore, non cambia |
| Pianeti e lune del Cielo | calcolati nella pagina | Astronomy Engine | niente da aggiornare |
| Stelle, texture | `data/stars.json`, `tex/` | fissi | niente da aggiornare |
| Figure delle costellazioni | `data/costellazioni.json` | d3-celestial di O. Frohn | fisso (`strumenti/genera_costellazioni.py`) |
| Città con il fuso orario | `data/citta.txt` | GeoNames | fisso (`strumenti/citta/genera_citta.py`) |

Un file nuovo sostituisce quello vecchio solo se supera i controlli (formato, cifre di controllo
dei TLE, nome della sonda restituito da Horizons, scarto del modello dalle effemeridi). Se una
fonte non risponde, il sito resta con i dati di prima. Se il catalogo pubblicato ha più di 36 ore,
la pagina chiede i TLE direttamente a CelesTrak dal browser di chi la apre.

Ogni strumento parte dai file già in linea, più freschi di quelli del repository (che si salvano il lunedì). Se il server del sito
dà un errore passeggero riprova per circa un minuto: `in_linea` in `strumenti/fonti.py`. Quando cambia il sito, e non al giro di ogni
giorno, il catalogo dei satelliti in linea resta com'è se viene da CelesTrak e ha meno di sei ore (`aggiorna_tle.py --ore 6`). Un sito
che non risponde a uno strumento, gli altri dello stesso giro lo aspettano solo 15 secondi.

Gli strumenti si possono lanciare anche a mano, dalla cartella del sito:

```
python3 strumenti/aggiorna_tle.py
python3 strumenti/prove/prova_catalogo.py      # prova senza rete
python3 strumenti/prove/prova_fonti.py         # prova senza rete: la ripresa dei file dal sito in linea
python3 strumenti/aggiorna_missioni.py         # serve data/active.txt; con --prova non scrive nulla
python3 strumenti/aggiorna_gcat.py             # catalogo storico, masse e misure; rifà il file se ha più di una settimana, o con --forza
python3 strumenti/aggiorna_spenti.py           # elementi dei satelliti spenti; con --prova stampa il piano delle richieste e non scrive
python3 strumenti/aggiorna_luminosi.py         # satelliti visibili a occhio nudo, dopo i tre qui sopra; con --prova non scrive
python3 strumenti/prove/prova_gcat.py          # prove senza rete degli strumenti qui sopra e dell'attività solare
python3 strumenti/prove/prova_spenti.py
python3 strumenti/prove/prova_luminosi.py
python3 strumenti/prove/prova_meteo.py
python3 strumenti/aggiorna_sonde.py            # tutte le sonde, circa due minuti
python3 strumenti/aggiorna_sonde.py --solo MRO,JUNO --prova
python3 strumenti/prove/prova_missioni.py      # prova senza rete
python3 strumenti/aggiorna_traiettorie.py --solo BEPI,VGR1 --prova    # una sonda, senza scrivere
python3 strumenti/aggiorna_traiettorie.py --forza --cache tmp/horizons  # tutte, salvando le risposte
python3 strumenti/prove/prova_traiettorie.py   # prova senza rete
python3 strumenti/aggiorna_storici.py --solo 25544,16609   # orbite passate di un satellite (servono numpy, sgp4 e pyerfa); --prova controlla senza rete
python3 strumenti/aggiorna_orbiter.py --solo MRO           # orbite passate di una sonda (serve numpy); --prova controlla senza rete
python3 strumenti/aggiorna_spinta.py --solo PSYCHE         # spinta misurata di una sonda con motori elettrici (serve numpy); --prova controlla senza rete
python3 strumenti/aggiorna_eop.py              # UT1 − UTC e polo dall'IERS; con --prova controlla il file senza rete
python3 strumenti/aggiorna_asteroidi.py --solo 143506 --forza   # un asteroide, rifatto da capo
python3 strumenti/aggiorna_asteroidi.py --prova  # prova senza rete: adattamento e controllo dei file in data/asteroidi/
python3 strumenti/aggiorna_pianeti.py --bsp de440.bsp   # rifà i 64 file dei pianeti (senza --bsp scarica DE440, 114 MB)
python3 strumenti/aggiorna_pianeti.py --verifica --bsp de440.bsp   # ricontrolla i file contro DE440 in istanti nuovi
python3 strumenti/aggiorna_pianeti.py --horizons 80   # confronta i file con JPL Horizons in 80 istanti per pianeta
python3 strumenti/aggiorna_pianeti.py --prova    # prova senza rete: adattamento e controllo dei file in data/pianeti/
python3 strumenti/walker/tabella.py --prova 25    # ricalcola uno schema ogni 25 della tabella delle costellazioni (serve un compilatore C)
python3 strumenti/radiazioni/prepara_dati.py       # rifà data/fasce.json scaricando radbelt e SpacePy da PyPI (Linux x86-64, serve numpy); --prova controlla che sia uguale
```

Dei satelliti che non lavorano più CelesTrak non tiene un elenco: `strumenti/aggiorna_spenti.py` li ricava dal SATCAT (carichi utili ancora in
orbita, non attivi, con elementi pubblici) e ne chiede gli elementi un gruppo alla volta. Finché non arrivano, o se elementi pubblici non ce ne sono, la
pagina mostra il satellite con un punto più scuro e dice che la posizione è indicativa: quota, velocità e inclinazione sono quelle del catalogo, il punto
lungo l'orbita no, quindi niente latitudine, longitudine e passaggi. Lo stesso vale per ogni satellite quando la data è troppo lontana dall'epoca dei suoi
elementi: oltre 45 giorni se vola sotto i 500 km, 90 sotto i 700, 180 sotto i 1 000, un anno più in alto (il perché, con le misure, in `VALIDAZIONE.md` § 32).

Per un'ottantina di satelliti il passato c'è: JPL Horizons ne conserva le posizioni di tutta la vita, ricavate dai TLE di allora, e
`strumenti/aggiorna_storici.py` le trasforma di nuovo in elementi per SGP4, un gruppo per ogni tratto di giorni in cui bastano. La pagina li scarica solo
quando la data va indietro. Per le sonde attorno alla Luna e ai pianeti, e per TESS, `strumenti/aggiorna_orbiter.py` fa lo stesso con elementi medi; quelle
trovate da `scopri_sonde.py` che girano attorno a un corpo ci entrano da sole.

Le sonde nuove si aggiungono da sole: ogni giorno `strumenti/scopri_sonde.py` incrocia il SATCAT di CelesTrak (ogni oggetto
lanciato, con stato e centro dell'orbita) con l'elenco dei veicoli di JPL Horizons, e ogni carico utile operativo fuori
dall'orbita terrestre, o in orbita alta senza TLE pubblici come TESS, diventa una sonda del sito con la sua scheda
(`data/sonde_scoperte.json`). Il tipo (punto L1 o L2, orbita attorno alla Luna o a un pianeta, attorno al Sole o alla Terra)
si decide dalla posizione vera di oggi. Una riga di descrizione scritta a mano, facoltativa, va in `strumenti/sonde_schede.json`.
Il riepilogo del flusso su GitHub elenca anche gli oggetti attivi che Horizons non segue e che quindi non si possono mostrare.

Per aggiungere a mano una sonda (per esempio una storica): una riga nella tabella `SONDE_FISSE` di `strumenti/aggiorna_sonde.py`
(sigla, numero Horizons, tipo) e la sua scheda nella tabella `PINFO` della pagina.
Se finisce in orbita attorno a un corpo, anche una riga in `CATTURA` di `strumenti/aggiorna_traiettorie.py`; se prima di partire
gira per settimane attorno alla Terra, la sigla in `ORBITE_TERRESTRI`. Se la missione è finita, il campo `fine` (un giorno, o un'ora UTC precisa) e la sigla in
`FINO_ALLA_FINE`, così il percorso vero continua attorno al corpo d'arrivo fino all'ultimo giorno; poi `aggiorna_sonde.py --solo SIGLA` e
`aggiorna_traiettorie.py --solo SIGLA --forza`.

### Asteroidi del laboratorio

Nella pagina Orbite e manovre, «Missione con più sorvoli», un asteroide può essere partenza, sorvolo o arrivo. Il browser non può
chiedere le posizioni a JPL Horizons (il servizio non accetta richieste da altri siti), quindi le prepara `strumenti/aggiorna_asteroidi.py`
per ogni asteroide di `strumenti/asteroidi.json`: posizione e velocità rispetto al centro del Sole, eclittica e equinozio J2000, tempo TDB,
dal 1° gennaio 1950 al 1° gennaio 2100, ridotte a polinomi di Chebyshev di grado 14 a tratti (128 giorni, più corti vicino al Sole e ai
pianeti, fino a 22,5 minuti). Ogni file porta la soluzione JPL usata, massa e raggio se JPL li dà, gli elementi dell'orbita, l'errore massimo
misurato su una griglia di verifica mai usata per adattare (circa 0,1 km al massimo) e quattro campioni di Horizons per il controllo nella pagina.

Per aggiungere asteroidi: scheda Actions su GitHub, flusso «Aggiorna i dati e pubblica il sito», «Run workflow», campo «asteroidi»
(numeri o designazioni separati da virgole, per esempio `101955, 2024 YR4`). Il flusso li cerca in Horizons, li aggiunge all'elenco, prepara
i file e salva tutto nel repository. Da qui: `python3 strumenti/aggiorna_asteroidi.py --aggiungi "2024 YR4"`. Un nome scritto meglio di quello
di Horizons si mette nell'elenco come `{"id": "2867", "nome": "Šteins"}`. Nella pagina, `AST_LIST` di `sorgente/laboratorio/orbite.html` è
l'elenco di partenza per i menu; gli asteroidi aggiunti dopo arrivano dall'indice.

### Pianeti del laboratorio

Nella pagina Orbite e manovre («Tra pianeti», «Sorvolo di un pianeta» con la data, «Missione con più sorvoli») posizioni e velocità dei
pianeti vengono dalle effemeridi JPL DE440. `strumenti/aggiorna_pianeti.py` le legge dal file di JPL (de440.bsp, con controllo dello
sha256) e le riduce a polinomi di Chebyshev a tratti: rispetto al centro del Sole, eclittica e equinozio J2000, tempo TDB, un file per
pianeta ogni 50 anni dal 1800 al 2200 (`mercury_1800.json` … `neptune_2150.json`), con 2 giorni di margine per parte. Per Mercurio,
Venere e Terra il punto è il centro del pianeta, da Marte a Nettuno il baricentro del sistema con le lune (DE440 dà quelli). Ogni file porta
l'errore massimo misurato su istanti mai usati per adattare (al massimo 6,21 m) e 20 campioni di DE440 per il controllo nella pagina.
La pagina scarica solo i file che servono e converte le sue date UTC in TDB come Horizons (dettagli e misure in VALIDAZIONE.md, § 29).
DE440 non cambia, quindi i file si rifanno solo per cambiare formato o intervallo. `--delta-t` ricava da Horizons la tabella di ΔT
prima del 1962 che sta nella pagina (`DT_SMH`).

### Traiettorie reali

Ogni file `data/traiettorie/<SIGLA>.json` contiene la traiettoria vera di una sonda dal primo istante che
Horizons conosce fino all'ultimo (previsioni comprese: i punti dopo il campo `oggi` non sono misure).
Terna ICRF, tempi TDB, unità km e km/s. Le fasi sono attorno al Sole per le sonde interplanetarie, attorno alla Terra
per gli orbiter lunari (fino alla cattura da parte della Luna) e per i punti di Lagrange (un anno).
Se un altro corpo tiene in orbita la sonda, la fase è attorno a lui, una di seguito all'altra: Clementine e Ouna (nei dati sono già in orbita
lunare) attorno alla Luna, Mangalyaan e le due STEREO prima alla Terra e poi al Sole. Il percorso di sei missioni finite (`FINO_ALLA_FINE`) continua dopo
l'arrivo, fino all'ultimo giorno: CAPSTONE e SLIM attorno alla Luna, Cassini a Saturno, Galileo a Giove, Akatsuki a Venere, Mangalyaan a Marte. La prova 12
di `prova_traiettorie.py` lo controlla su tutti i file: nessuna sonda può fare più di un giro attorno a un corpo che non è il centro della fase.
Chandrayaan-1 non ha un file (`SENZA_FILE`): i dati di Horizons cominciano sette anni dopo la fine della missione. Il file di MAVEN finisce all'arrivo:
i suoi 25 000 giri attorno a Marte sono in `data/probes.json` come elementi medi a pezzi (campo `medi`).
I dati di SLIM in Horizons hanno due difetti, corretti da `correggi_righe` di `aggiorna_sonde.py` (VALIDAZIONE.md, § 30).
I punti sono un Float64Array little-endian in base64, sette numeri per punto: `jd, x, y, z, vx, vy, vz`.
Fra due punti si ricostruisce la curva con una cubica di Hermite (posizioni e velocità).
Gli eventi (sorvolo con data, quota e velocità all'infinito, cattura, partenza dalla Terra con C3) escono dai campioni
di Horizons, non sono scritti a mano; il sorvolo porta anche `dist_km`, la partenza `incertezza_kms`.
Quota = distanza dal centro meno il raggio medio del corpo. La tolleranza di ricostruzione è un millesimo della
distanza dal pianeta vicino (un centomillesimo di quella dal centro della fase altrove), così i sorvoli restano precisi; mentre la sonda gira
attorno a un corpo è un decimillesimo della distanza. Mai meno di 1 km.
Un file è sostituito solo se ha formato valido e la ricostruzione resta nella tolleranza su ogni campione scaricato.
A volte Horizons ha un salto di posizione dove unisce due segmenti del suo file (migliaia di km per DSCOVR,
decine di migliaia per Parker Solar Probe, nel 2025): i file lo riportano com'è e lo script lo scrive nel registro.

**Fasi attorno ai corpi.** Dopo le fasi del percorso, il file ha una fase breve per ogni sorvolo e ogni cattura,
con lo stesso formato: `{centro, da, a, n, dati}`, dove `centro` è `earth`, `moon`, `venus`, `mercury`, `mars`, `jupiter`, `saturn`,
`uranus` o `neptune`. Posizioni e velocità sono rispetto al centro del corpo (Horizons `CENTER='500@399'` e simili), nella stessa terna ICRF
e con gli stessi tempi TDB. La fase sta sempre dentro una fase del percorso, e si ordinano per `da`. La pagina può usarla con la
priorità su quella e raccordarsi ai bordi.
- Durata: finché la distanza dal corpo resta sotto il 30 % della sua sfera d'influenza (almeno il doppio del pericentro, fino alla sfera
  intera, perché anche i sorvoli lontani abbiano un tratto), al più 10 giorni prima e 10 dopo l'evento. Sorvoli dello stesso corpo
  che si sovrappongono stanno in una sola fase. Per la cattura la fase finisce all'istante della cattura, dove finisce il file, e può
  sforare di poco la soglia se la cattura avviene al bordo della sfera (THEMIS attorno alla Luna).
- Tolleranza: un centomillesimo della distanza dal corpo, mai meno di 0,5 km. La distanza minima ricostruita dai punti coincide con
  `dist_km` dell'evento entro 0,5 km nei sorvoli vicini (al massimo 20 km, su 2,3 milioni di km, per New Horizons a Giove).
- Peso: da 0,1 a 13 KB per sonda (Solar Orbiter, BepiColombo e Voyager 2 i più pesanti). Il file di una sonda resta attorno ai 250 KB o sotto (Wind, 259 KB;
  Parker Solar Probe, 186 KB), tranne quelli delle missioni finite che hanno girato per mesi o anni attorno a un corpo: Clementine 366 KB, CAPSTONE 553,
  Cassini 665, Akatsuki 800, Mangalyaan 2,6 MB, Ouna 5 MB. I file oltre 300 KB la pagina li carica solo quando la sonda viene scelta, o quando si va al
  corpo che la tiene in orbita.
- Controlli: un file senza la fase di un suo sorvolo o di una sua cattura, o con una distanza minima diversa da quella dell'evento
  (più di 3 km o un decimillesimo), non è valido e viene rifatto.

### Tipo di missione

`data/missioni.json` dice a quale tipo di missione appartiene ogni satellite attivo, così la pagina può filtrarli.
Le categorie sono: stazioni (`stazioni`), comunicazioni (`com`), navigazione (`nav`), meteo (`meteo`),
osservazione ottica (`ottica`), radar (`radar`), osservazione della Terra senza sensore noto (`eo`),
scienza (`scienza`), tecnologia e istruzione (`tec`), militari (`mil`) e altro (`altro`).
Ogni satellite sta in una sola categoria. Se potrebbe stare in più d'una, vince la prima di questa lista:
stazioni, nav, meteo, radar, ottica, eo, scienza, mil, com, tec, altro. I satelliti che non rientrano in nessuna
non sono nel file: la pagina li mostra come «non classificati».

Da dove vengono i dati:

- **Gruppi di CelesTrak.** CelesTrak tiene elenchi di satelliti per scopo (`stations`, `gnss`, `weather`, `military`,
  `starlink`, `science` e altri). Lo strumento scarica una volta ogni gruppo e lo assegna a una categoria,
  secondo la tabella `GRUPPI` in `strumenti/aggiorna_missioni.py`. Il gruppo `tdrss` elenca chi usa il sistema TDRSS,
  quindi si tengono solo i satelliti TDRS. Il gruppo `sarsat` vale solo `altro`: se un satellite GPS o meteo porta un
  ricevitore di soccorso, resta GPS o meteo.
- **Ottica e radar.** CelesTrak non dice che sensore ha un satellite per osservare la Terra. Lo strumento lo ricava dal
  nome, solo per le costellazioni di cui il sensore è noto con certezza: per esempio `SENTINEL-1` è radar (SAR),
  `SENTINEL-2` è ottico. Le tabelle sono `TABELLA_RADAR` e `TABELLA_OTTICA`; ogni riga ha un commento con operatore e
  sensore. Contano anche i satelliti che non stanno in nessun gruppo, ma non tolgono mai un satellite da stazioni,
  navigazione o meteo. Le famiglie che mescolano i due tipi (GAOFEN, YAOGAN, SENTINEL-3, SENTINEL-6 e simili) restano in `eo`.
  Per aggiungere una costellazione: una riga in una delle due tabelle, e solo se sai che sensore porta.

Se un gruppo non si scarica, il file si scrive lo stesso: i satelliti di quel gruppo restano nella categoria che avevano
e il gruppo compare in `gruppi_mancanti`. Se i gruppi che mancano sono più di quattro, o i satelliti classificati sono troppo pochi,
il file vecchio resta com'è. Lo strumento rispetta la politica d'uso di CelesTrak: una richiesta per gruppo, una pausa di un secondo
tra l'una e l'altra, nessuna richiesta se il file ha meno di due ore, e uno stop alla prima risposta diversa da 200.

## Filtri dei satelliti nel Cielo

Nella colonna sinistra, accanto a Regime orbitale e Famiglia, ci sono due filtri.

- **Missione:** caselle a scelta multipla (stazioni e voli con equipaggio, comunicazioni, navigazione, meteorologia, osservazione
  ottica, radar (SAR), altra osservazione della Terra, scienza e geodesia, tecnologia e didattica, militari, altri servizi, non
  classificati), ciascuna con il numero di satelliti. Vengono da `data/missioni.json` (vedi «Tipo di missione»); se il file manca,
  il tipo si ricava dalla famiglia.
- **Elementi orbitali:** intervalli «da/a» per inclinazione, eccentricità, semiasse, quota di perigeo e di apogeo, periodo, Ω, ω,
  velocità adesso e anno di lancio, con istogramma e cursori (sopra una barra compaiono l'intervallo e il numero di satelliti),
  più «Solo eliosincrone».

I filtri si combinano (devono valere tutti), il satellite scelto resta sempre visibile, e «In vista X / N» con «Azzera filtri»
compaiono quando un filtro è attivo. Elementi medi del TLE (SGP4) nella terna TEME; Ω e ω all'istante simulato con la deriva
secolare dovuta a J2; velocità dall'ultimo stato SGP4. Per Ω e ω un «da» maggiore di «a» è un intervallo che passa per 0°.
Eliosincrona vuol dire precessione del nodo entro ±0,05 °/giorno da 0,9856 °/giorno. I filtri non vengono salvati.

## Percorsi reali delle sonde nel Cielo

Per le sonde con un file in `data/traiettorie/` (vedi «Traiettorie reali») il Cielo mostra il percorso vero.

- La sonda sta dove era, o dove sarà secondo la traiettoria pianificata; prima del lancio non compare. Fuori dalle date del file
  torna il modello semplificato di `data/probes.json`.
- Nel 3D il percorso è continuo fino all'istante simulato e tratteggiato dopo. Partenza, sorvoli e «Catturata da…» sono etichette
  che portano l'orologio a quel momento. Nel riquadro Vista si sceglie il percorso della sonda scelta o di tutte.
- Attorno al corpo che tiene in orbita la sonda si disegna solo l'ultimo giro: ne fa centinaia o migliaia, uno sopra l'altro.
- All'apertura si caricano i file fino a 300 KB (`TRJ_KB`, circa 2,7 MB in tutto). Gli altri si caricano quando si sceglie la loro sonda o si va
  al corpo che la teneva in orbita in quella data; se la posizione vera è diversa da quella approssimata, la vista si riaggiusta in volo.
- «Catturata da…» è l'istante in cui l'energia rispetto al corpo diventa negativa: l'accensione di inserimento può cadere
  qualche giorno dopo (BepiColombo: 19 novembre 2026 dalle effemeridi, 21 novembre per l'ESA).
- Scheda Traiettoria → Percorso: i numeri veri, il confronto con il trasferimento ideale di Hohmann (linea grigia tratteggiata),
  la vista dall'alto animata e «Perché non il trasferimento ideale». I testi stanno in `data/sonde_storie.json`, con le fonti:
  ogni numero lì dentro è stato controllato su una pagina aperta. Se correggi un testo, tieni la fonte.
- I tempi dei file (TDB) diventano UTC con i secondi intercalari dal 1972.
- I pianeti disegnati sono quelli di Astronomy Engine (VSOP87), che si scostano da JPL da 400 a 1300 km per Terra e Venere e di
  circa 26 000 km per Giove. Per questo, dentro le fasi attorno ai corpi, la sonda è disegnata come «pianeta disegnato + vettore
  relativo di Horizons»: la quota ai sorvoli coincide con quella del file entro 0,3 km (Juno, Lucy, BepiColombo, Solar Orbiter,
  Hayabusa2, Voyager 1). La correzione sfuma nel primo e nell'ultimo 10 % della fase, senza salti. Senza fasi la pagina funziona lo stesso.
- Il service worker tratta `data/traiettorie/*.json`, `indice.json` e `sonde_storie.json` come dati variabili (prima la rete,
  copia locale se manca) e li copia all'installazione (circa 2,7 MB; i file oltre 300 KB la prima volta che servono).

Il pulsante «Missioni» nella barra in alto apre il pannello con le tue missioni e le finestre di lancio. Le missioni stanno nel browser del
dispositivo; per portarle altrove ci sono due strade, e tutte e due tengono orbita, epoca, scopo, requisiti e veicolo:

- **Link** (nella scheda di una missione): un indirizzo `#des-…` che la riapre su un altro dispositivo.
- **Salva in un file** e **Apri un file** (nel pannello, o trascinando il file sulla vista 3D): tutte le missioni in un file JSON con le unità di
  misura nei nomi dei campi. All'apertura si aggiungono a quelle che ci sono, senza raddoppiarle; quelle con valori impossibili si saltano e la pagina lo dice.

## Forme reali dei veicoli

Avvicinando la camera a un veicolo (pulsante **Vicino**, oppure **Segui** e poi la rotella) si vede il suo modello 3D.
I modelli in `modelli/` vengono dalla raccolta pubblica NASA 3D Resources e coprono 33 veicoli: ISS, Hubble, James Webb,
Terra, Aqua, Aura, Landsat 8 e 9, Suomi NPP e NOAA-20, GOES, TDRS, Chandra, Fermi, GPM, ICESat-2, OCO-2, Sentinel-6,
GRACE-FO, SDO, THEMIS, Juno, MRO, LRO, Mars Odyssey, Parker Solar Probe, Voyager, OSIRIS-REx, SOHO, ACE, DSCOVR, STEREO
e altri. Gli altri satelliti restano con la forma schematica a parallelepipedo e due ali.

Per aggiungere un modello: scarica il file `.glb`, aggiungi una riga a `strumenti/modelli/elenco.json` (nome del file,
dimensione massima reale in metri, numero di triangoli da tenere) e lancia

```
cd strumenti/modelli
npm install @gltf-transform/core @gltf-transform/extensions @gltf-transform/functions meshoptimizer draco3d sharp
node prepara.mjs CARTELLA-DEI-GLB ../../modelli elenco.json
```

poi collega il modello al satellite nella tabella `REAL_SAT` (o `REAL_PROBE`) della pagina.

Ogni lunedì il flusso **Modelli 3D dalla NASA** (`.github/workflows/modelli-3d.yml`, strumento `strumenti/modelli/controlla_nasa3d.py`)
legge la raccolta NASA 3D Resources, e per ogni modello `.glb` nuovo o aggiornato che appartiene con certezza a un satellite o a
una sonda del sito lo prepara, calcola la tabella delle superfici e lo collega da solo attraverso `modelli/indice.json`.
Restano fuori, e il riepilogo del flusso lo dice, i file senza colori (STL da stampa), i nomi che vanno bene per più veicoli
e i modelli la cui scala non è in metri. Lo strumento porta il modello
in metri e lo orienta con il lato più lungo sull'asse z del corpo, dove stanno le ali; quale faccia guardi la Terra non
si ricava dal file, quindi può non coincidere con l'assetto di volo reale.

## Modificare l'app

Il codice dell'app è uno solo: `sorgente/pagina-sorgente.html`, la stessa pagina pubblicata come
anteprima incorporata. `index.html` si ricava da quella e non va modificato a mano.

```
python3 strumenti/costruisci_sito.py sorgente/pagina-sorgente.html
```

Lo strumento aggiunge la testata del sito e punta le librerie alle copie in `vendor/`.
Dopo una modifica alla pagina: salva la pagina aggiornata in `sorgente/`, lancia il comando
qui sopra e carica il risultato su GitHub; il flusso ripubblica il sito.

Prove automatiche, da lanciare dopo aver toccato gli strumenti o la pagina:

```
python3 strumenti/prove/prova_sonde.py                 # formule e strumento delle sonde, senza rete
python3 strumenti/prove/prova_sito.py . /tmp/schermate # il sito in un browser, con e senza rete (serve Playwright)
python3 strumenti/prove/prova_migliorie.py . /tmp/schermate # pagina Percorso, controllo PD e B-dot, margini ADCS (serve Playwright)
python3 strumenti/prove/prova_disturbi.py . /tmp/schermate  # disturbi ricalcolati a parte, IGRF, ombra, lancio reale (servono anche numpy e ppigrf)
python3 strumenti/prove/prova_passato.py . /tmp/schermate   # orbite di allora contro JPL Horizons, attività solare e campo magnetico del passato, Artemis II (servono anche numpy, sgp4 e ppigrf)
python3 strumenti/prove/prova_forme.py . /tmp/schermate     # forme reali: camera vicina a più veicoli (serve Playwright)
python3 strumenti/prove/prova_elementi.py                   # elementi orbitali, posizione a terra e rotazione della Terra (UT1, polo) contro python-sgp4 e un calcolo da capo (servono Playwright e sgp4)
python3 strumenti/prove/prova_laboratorio.py . /tmp/schermate # ogni scheda del Laboratorio su computer e telefono, stile comune (serve Playwright)
python3 strumenti/prove/prova_stasera.py . /tmp/schermate   # passaggi visibili contro un calcolo indipendente, mappa del cielo, bussola, telefono (servono Playwright, numpy, sgp4 e ppigrf)
python3 strumenti/prove/prova_lagrange.py . /tmp/schermate   # tre corpi: punti, orbite halo, sonde vere e traiettorie contro un calcolo indipendente (servono Playwright e numpy)
python3 strumenti/prove/prova_lancio.py . /tmp/schermate     # salita di otto razzi contro un secondo calcolo, Apollo 11, manuali e carichi dichiarati (serve Playwright)
python3 strumenti/prove/prova_volo.py . /tmp/schermate       # avvicinamento alla Stazione e rientro contro un calcolo indipendente e contro i voli veri (servono Playwright e numpy)
python3 strumenti/prove/prova_osservazioni.py . /tmp/schermate # orbite ricavate da misure fatte con un calcolo indipendente, incertezze, riconoscimento, Cerere (servono Playwright, numpy e sgp4)
python3 strumenti/prove/prova_costellazioni.py . /tmp/schermate # costellazioni vere contro python-sgp4, tabella degli schemi rifatta punto per punto, PDOP, telefono (servono Playwright, numpy e sgp4)
python3 strumenti/prove/prova_radiazioni.py . /tmp/schermate  # fasce e dose contro IRBEM e SHIELDOSE-2 originali, tempeste solari contro la norma europea, telefono (servono Playwright e numpy, Linux x86-64)
python3 strumenti/prove/prova_verifica.py . /tmp/schermate    # «Controlla il tuo risultato»: passaggi uguali ai risultati, errori tipici riconosciuti, telefono (serve Playwright)
python3 strumenti/prove/prova_domande.py . /tmp/schermate     # «Domande vere»: ogni numero delle risposte rifatto da capo, ogni collegamento apre lo strumento che dà quella causa (serve Playwright)
python3 strumenti/prove/prova_schede.py . /tmp/schermate     # ogni sonda e un campione di satelliti in ogni scheda, dal 1969 a fra tre anni, in due lingue; orbiter di oggi (serve Playwright)
python3 strumenti/prove/prova_spinta.py . /tmp/schermate     # spirale con il motore elettrico e spinta vera delle sonde contro un calcolo indipendente e contro i percorsi di JPL (serve Playwright)
python3 strumenti/prove/prova_tasti.py                      # tasti della scheda e del Laboratorio premuti con il dito e con il mouse (serve Playwright)
node strumenti/prove/prova_motore.js                        # motore di calcolo: gravità, orbite, vita orbitale, Lambert, ADCS (serve solo Node)
```

Il flusso **Verifica dei modelli** (`.github/workflows/verifica.yml`) esegue `prova_motore.js` a ogni modifica e ogni lunedì,
e in più ricalcola il riferimento indipendente in Python (SHTOOLS, ERFA, effemeridi JPL DE421, SciPy) per confrontarlo con
il motore della pagina. Il motore si confronta anche con **Orekit** e con **GMAT** della NASA, sugli stessi cinque casi: i loro risultati sono già in
`strumenti/validazione/propagatore/` (`orekit.json`, `gmat.json`) e la prova li legge, quindi non serve installarli. Per rifarli, solo quando cambiano i casi o le
forze: `strumenti/validazione/orekit/Confronto.java` (Java 21) e `strumenti/validazione/gmat/rif_gmat.py`, con le istruzioni in cima a ciascun file.
Nello stesso flusso, in parallelo, le prove nel browser qui sopra aprono il sito in Chromium:
falliscono anche quando la pagina ha un errore JavaScript, quando un file del sito manca o quando senza rete manca qualcosa
(`osserva` e `fine` in `strumenti/prove/comune.py`); se qualcosa non va, il flusso conserva le schermate per 14 giorni.
Il flusso **Prova su iPhone** (`.github/workflows/iphone.yml`, da avviare a mano nella scheda Actions, circa venti minuti; parte da solo
sulle richieste che cambiano la prova) installa il sito sulla schermata Home di un iPhone simulato, lo tocca come una persona e controlla
che riempia lo schermo, che ogni tocco arrivi al comando giusto e che la zona dell'ora prenda il colore della barra in alto (se no, da
iOS 27, la cima della pagina è sfocata): serve perché l'app installata su iOS si comporta in modo diverso da Safari e da Chromium. Il
registro del flusso contiene le schermate. Usa iOS 26.5: con iOS 27.2 le macchine di GitHub, a dicembre 2026, si bloccano prima di finire.
Anche il flusso di pubblicazione esegue `prova_motore.js`: se una prova non passa, il sito non viene
ripubblicato e resta in linea l'ultima versione verificata. I risultati dei confronti sono in `VALIDAZIONE.md`.

## Strumenti di ingegneria

Nella scheda Ingegneria ci sono anche **Progetto orbita** (angolo β per un anno, traccia a terra che si ripete con J₂, orbita congelata con J₂ e J₃), **Sensori** (accecamento di star tracker e sensori d'orizzonte da Sole, Terra e Luna, con mappa del cielo in assi corpo) e, nella pagina ADCS, **saturazione delle ruote e scarico magnetico** su un giorno; nella pagina Termica i casi caldo e freddo dell'anno.


La scheda **Ingegneria** di ogni satellite, sonda o progetto raccoglie:

- **Propagatore**: integrazione numerica dell'orbita (Dormand–Prince 8(5,3)) con gravità in armoniche sferiche (EGM2008 fino a 120×120,
  GRGM900C per la Luna, GMM-2B per Marte, MGNP180U per Venere), terzi corpi, radiazione solare sulla forma vera, luce e calore del pianeta,
  resistenza NRLMSISE-00, relatività e maree solide; risultati in CSV e nei formati CCSDS OEM e OPM.
- **Manovre**: trasferimenti di Lambert verso un altro oggetto, finestre interplanetarie (C₃), mantenimento dell'orbita (resistenza,
  geostazionaria nord-sud ed est-ovest), fine vita (abbassamento del pericentro con la vita residua numerica, orbita cimitero IADC).
- **ADCS**: simulazione ad anello chiuso con quattro ruote di reazione, magnetotorquer, sensori con rumore e filtro MEKF; quaternioni in AEM.
- **Potenza**, **Termica**, **Collegamenti** (stazioni ESTRACK, DSN, NEN e italiane, bilancio di collegamento e Doppler) e, per i satelliti,
  **Congiunzioni** con il resto del catalogo.

I calcoli lunghi girano in un Web Worker, così la vista resta fluida anche sul telefono. Il motore è un blocco a sé nella pagina
(`<script id="motore">`): non tocca il DOM e si prova anche fuori dal browser. La pagina Evoluzione usa per la vita orbitale lo stesso
motore (metodo numerico a inviluppo); il vecchio metodo a elementi medi resta come opzione rapida.

## Laboratorio

Il sito ha due posti. Il **Cielo** (`index.html`) mostra i satelliti veri. Il **Laboratorio** sono le pagine di calcolo,
una per materia, che partono dai numeri che hai oppure da un satellite reale del catalogo, più l'elenco di tutti gli strumenti e la pagina della sera:

| pagina | materia |
|---|---|
| `laboratorio.html` | Che cosa vuoi calcolare? (tutti gli strumenti per nome, anche quelli del Cielo, con la ricerca in italiano e in inglese) |
| `orbite.html` | Orbite e manovre (forma dell'orbita e traccia a terra con J2, traccia che si ripete; Hohmann, bi-ellittica, cambio di piano, fasatura, fuga; impulso in un punto, orbite che si incrociano, linea degli apsidi comune, cambio di piano combinato; spirale con un motore elettrico, quanto hanno spinto le sonde vere; Lambert, tra due orbite, tra pianeti con partenza e arrivo; sorvolo di un pianeta; missione con più sorvoli; tempo e riferimenti) |
| `assetto.html` | Assetto e controllo (rotazione libera con gli ellissoidi della polodia, stabilità a gradiente di gravità e di rotazione, coppie di disturbo, determinazione dell'assetto (TRIAD, q-method, QUEST, SVD, prova statistica), dimensionamento di ruote, magnetotorquer e propulsori, configurazioni di ruote e CMG (inviluppo del momento, pseudo-inversa, guasti, superfici singolari), propulsori on/off (trigger di Schmitt, PWPF, ciclo limite), controllo in anello chiuso (B-dot, manovra, puntamento con PD, poli o LQR, scarico delle ruote, analisi statistica), despin con yo-yo, smorzamento della nutazione, quaternioni, 12 sequenze di Eulero, Gibbs e Rodrigues modificati) |
| `propulsione.html` | Propulsione e lanciatori (equazione del razzo, stadi, ugello) |
| `strutture.html` | Strutture e materiali (carichi del lancio, frequenze proprie, instabilità, materiali) |
| `comunicazioni.html` | Comunicazioni e navigazione (bilancio del collegamento; copertura di un satellite; costellazioni: Galileo, GPS, GLONASS, BeiDou, Iridium, Globalstar, OneWeb, Starlink e Amazon Leo con i satelliti veri di oggi o con il loro schema, quanta Terra coprono e dove resta il buco più lungo, quanti satelliti servono da una quota; GNSS) |
| `sistemi.html` | Sistemi e missione (pannelli e batterie, termica, bilanci di massa, Δv e potenza; radiazioni: le fasce di Van Allen in 3D, quante particelle incontra un'orbita o un satellite vero, la dose dietro l'alluminio in tutta la missione, lo spessore che serve) |
| `lagrange.html` | Tre corpi e punti di Lagrange (i cinque punti e le zone vietate secondo l'energia, orbite halo e di Lissajous accanto al percorso vero delle sonde, vie d'arrivo gratuite, ritorno libero dalla Luna, orbita retrograda lontana, Troiani e ferri di cavallo) |
| `volo.html` | Dal lancio al rientro (la salita di otto razzi veri o di uno tuo: tappe, propellente, carico più grande, dove ricadono gli stadi; dalla prima orbita all'attracco con la Stazione, il moto relativo, le spinte fra due punti; il rientro di una capsula con decelerazione, calore, corridoio e punto di atterraggio) |
| `osservazioni.html` | Dalle osservazioni all'orbita (da poche direzioni misurate con radar, telescopio o a occhio, anche scritte a mano, a tutta l'orbita con le sue incertezze e il suo TLE; quale satellite era quello che hai visto passare; Cerere ritrovata con il metodo di Gauss e le misure di Piazzi) |
| `stasera.html` | Stasera sopra di te (scelta la città, i satelliti visibili a occhio nudo in ognuna delle prossime sette notti: orario, da dove a dove, altezza, luminosità, mappa del cielo con il percorso, che si legge come una bussola: in alto la direzione da guardare, est a destra; treni di Starlink, promemoria nel calendario, mappa che gira con il telefono) |
| `domande.html` | Domande vere, con i numeri (34 dubbi di chi fa un conto che non torna: risposta breve, che cosa vuol dire il numero sbagliato, strumento già pronto con quei dati) |

Nell'app ci si arriva dal bottone **Laboratorio** in alto, dalla scheda di un satellite (bottone «Laboratorio»: la pagina
parte dalla sua orbita, con `?sat=NUMERO` nell'indirizzo) e dall'ingresso. `calcolatore.html` rimanda a `orbite.html`.

Le pagine si scrivono in `sorgente/laboratorio/` e si pubblicano con

```
python3 strumenti/costruisci_laboratorio.py            # tutte
python3 strumenti/costruisci_laboratorio.py orbite     # una sola
```

che mette dentro ogni pagina lo stile e le funzioni comuni (`kit.css`, `kit.js`): così ogni pagina è un file solo e il
flusso di GitHub la pubblica senza cartelle nuove. Le regole per scriverne una nuova (aspetto, testi, fisica, prove) sono in
`sorgente/laboratorio/LEGGIMI-laboratorio.md`; `_modello.html` è un esempio completo e non va caricato. Ogni pagina ha una
prova interna: aprila con `?test` nell'indirizzo e guarda la console del browser.

## File CCSDS

Trascina un file sulla vista 3D (o caricalo dal pannello Dati):

- **OEM** (effemeride, KVN o XML): diventa un oggetto da guardare, con l'orbita disegnata dai suoi stati; terne EME2000, ICRF, GCRF, TEME, TOD, ITRF (per la Terra), tempi UTC, TAI, TT, TDB, GPS; interpolazione di Hermite o di Lagrange come indicato nel file. Se è un satellite del catalogo (stesso designatore, numero o nome), la pagina Fonte mostra la differenza con SGP4.
- **AEM** (assetto, versione 1 e 2, quaternioni o angoli di Eulero della versione 2): si applica all'oggetto scelto; pulsante «AEM» nella pagina Assetto.
- **OPM** (uno stato): diventa una missione del progettista.
- **OMM** (elementi medi, KVN, XML, JSON o CSV come li dà CelesTrak): sostituisce il catalogo, anche con numeri oltre 99 999.

Gli oggetti importati restano finché la pagina è aperta.

## Cosa c'è nella cartella

```
index.html              la pagina del sito (generata)
laboratorio.html, orbite.html, …  l'elenco degli strumenti e le pagine del laboratorio (generate da sorgente/laboratorio/)
stasera.html            i satelliti che si vedono a occhio nudo dalla tua città (generata da sorgente/laboratorio/)
domande.html            le domande con risposta e strumento già pronto (generata da sorgente/laboratorio/)
en/index.html           la stessa pagina in inglese, per i motori di ricerca (generata)
manifest.webmanifest    nome, icone e colori dell'app installata
sw.js                   tiene una copia del sito sul dispositivo per l'uso senza rete
data/                   satelliti, lanci, sonde, stelle, attività solare, campi di gravità, campo crostale di Marte, luoghi (citta.txt)
tex/                    texture di Terra, Luna, Sole e pianeti (Solar System Scope, CC BY 4.0); CREDITI.txt
modelli/                forme reali: modelli 3D dei veicoli (NASA 3D Resources), già in metri e negli assi dell'app; CREDITI.txt
vendor/                 three.js r128, satellite.js 5.0.0, Astronomy Engine 2.1.19
fonts/                  carattere B612
icone/                  marchio, icone dell'app e immagine di copertina (copertina.svg → anteprima.jpg)
LICENSE                 licenza MIT del codice dell'app
sorgente/               la pagina sorgente dell'app e, in laboratorio/, quelle del laboratorio
sitemap.xml             l'elenco delle pagine per i motori di ricerca (generato dalla conversione)
strumenti/              aggiornamento dei dati, conversione della pagina, prove
.github/workflows/      aggiornamento giornaliero e pubblicazione su GitHub Pages
LICENZE.txt             fonti, crediti e licenze di tutto ciò che il sito contiene (librerie, carattere, texture, modelli, dati)
```

## Licenze e crediti

Il sito è pronto da pubblicare sul piano legale: ogni componente ha la sua fonte e la sua licenza, annotate in questa cartella.

| Cosa | Licenza | Dove |
| --- | --- | --- |
| Codice dell'app (pagina, service worker, strumenti, icone e copertina, anelli di Saturno) | MIT, Copyright (c) 2026 Davide Ottoni | `LICENSE` |
| three.js, satellite.js, Astronomy Engine | MIT | `LICENZE.txt` sezioni 2 e 11, intestazioni dentro `vendor/` |
| Carattere B612 | SIL Open Font License 1.1 | `fonts/OFL.txt`, `LICENZE.txt` sezioni 3 e 12 |
| Texture dei pianeti | CC BY 4.0, Solar System Scope (attribuzione obbligatoria) | `tex/CREDITI.txt`, `LICENZE.txt` sezioni 4 e 13 |
| Modelli 3D dei veicoli | NASA 3D Resources: di norma senza diritto d'autore negli USA; insegne NASA escluse | `modelli/CREDITI.txt`, `LICENZE.txt` sezione 5 |
| TLE e lanci, effemeridi, stelle, campo IGRF, campi di gravità | dati pubblici, con la fonte da citare | `LICENZE.txt` sezione 6 |
| Luoghi della pagina Passaggi (`data/citta.txt`) | GeoNames, CC BY 4.0 (attribuzione obbligatoria) | `LICENZE.txt` sezioni 6 e 13 |

La pagina cita le fonti nel pannello **Dati** e rimanda a `LICENZE.txt`; il flusso di pubblicazione copia `LICENSE` e
`LICENZE.txt` nel sito, perché le licenze devono accompagnare i file distribuiti. Se cambi il tuo nome come titolare o la licenza del
codice, correggi `LICENSE`, la sezione 1 e la sezione 10 di `LICENZE.txt` e la riga iniziale di `strumenti/costruisci_sito.py`.

Quando aggiungi qualcosa (un modello, una texture, una libreria, una nuova fonte dati): annota fonte, autore, licenza e modifiche
in `LICENZE.txt` e nel `CREDITI.txt` della cartella, **prima** di pubblicare. Non aggiungere materiale di cui non conosci la licenza.
Le texture si rigenerano o si sostituiscono solo con file la cui licenza permette la ridistribuzione; gli anelli di Saturno si
ricreano con `python3 strumenti/genera_anelli.py tex/ring.png`, il marchio, le icone e la copertina con
`python3 strumenti/grafica/disegna_marchio.py`, l'elenco dei luoghi con `python3 strumenti/citta/genera_citta.py`.

Il sito è uno strumento didattico: posizioni e orbite non vanno usate per operazioni di volo (avviso in `LICENZE.txt`, sezione 9).
Ricorda che con un account GitHub gratuito il repository di GitHub Pages è pubblico: il codice sarà visibile a tutti, con la licenza MIT.

## Scheda di presentazione (testo per i motori di ricerca)
In `sorgente/pagina-sorgente.html` il blocco `<section id="about">` contiene il testo che Google legge e che i nuovi visitatori vedono alla prima apertura (italiano e inglese, ciascuno tra i marcatori `<!--L:it-->…<!--/L-->` e `<!--L:en-->…<!--/L-->`). Per cambiarlo si modifica lì e si rigenera con `python3 strumenti/costruisci_sito.py sorgente/pagina-sorgente.html`: `index.html` tiene il blocco italiano, `en/index.html` quello inglese. I visitatori che tornano e i link a una scena (`#sat-…`, `#sonda-…`) non vedono la scheda; il pulsante **Info** la riapre. Da tastiera: frecce per ruotare la vista, + e − per lo zoom, spazio per la pausa.

## Visita guidata e pieghe della colonna
La visita guidata (pulsante nella scheda di presentazione) è nella costante `TOUR` della pagina sorgente: sei tappe, ciascuna con una scena (`go`) e il testo in italiano e inglese. Per aggiungere una tappa si aggiunge un elemento alla lista e si aggiorna il numero nelle due scritte «6 tappe» / «6 stops» della scheda. Le sezioni «Regime orbitale», «Famiglia» e «Vista» della colonna sinistra sono ripiegate di base; la scelta di ciascun visitatore si ricorda (`keplario-pieghe`).

## Luce dei pianeti
Pianeti e lune sono illuminati in luce lineare come la Terra (funzione `linLit`): le texture sRGB sono decodificate prima della luce e ricodificate alla fine, e il termine ambiente è ridotto a quasi zero, perché nello spazio la parte non illuminata è davvero scura. Il terminatore della Luna ora corrisponde alla fase vera.


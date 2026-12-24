# Laboratorio di Keplario: come si fa una pagina

Keplario ha due posti:

- **Cielo** (`index.html`, `en/index.html`): i satelliti veri, in 3D, in tempo reale.
- **Laboratorio**: l'elenco di tutti gli strumenti con la ricerca (`laboratorio.html`, «Che cosa vuoi calcolare?») e una pagina di calcolo per
  materia. Ognuna parte dai numeri dell'utente oppure da un satellite reale.
- **Stasera sopra di te** (`stasera.html`): i satelliti che si vedono a occhio nudo da un luogo. È costruita con lo stesso kit, ma non è una materia:
  non sta in `SUBJ`, non ha schede e la sua barra porta solo a Cielo e Laboratorio (`K.init('stasera', {nav: false})`).
- **Domande vere, con i numeri** (`domande.html`): i dubbi di chi fa un conto che non torna. Come Stasera, non è una materia. Ogni domanda è un `<details class="dom" id="…">`
  con risposta breve, tabella «se ti viene… vuol dire…» e collegamento allo strumento con i dati già dentro. I numeri della tabella sono collegamenti: `vq=riquadro.grandezza&vx=numero`.
  Una domanda nuova va anche in `prova_domande.py`: i suoi numeri in `numeri()`, rifatti da capo, e la causa che lo strumento deve nominare in `CAUSE`.

| file | materia (it / en) |
|---|---|
| `laboratorio.html` | Che cosa vuoi calcolare? / What do you want to work out? |
| `orbite.html` | Orbite e manovre / Orbits and manoeuvres |
| `assetto.html` | Assetto e controllo / Attitude and control |
| `propulsione.html` | Propulsione e lanciatori / Propulsion and launchers |
| `strutture.html` | Strutture e materiali / Structures and materials |
| `comunicazioni.html` | Comunicazioni e navigazione / Communications and navigation |
| `sistemi.html` | Sistemi e missione / Systems and mission |
| `lagrange.html` | Tre corpi e punti di Lagrange / Three bodies and Lagrange points |
| `volo.html` | Dal lancio al rientro / From launch to re-entry |
| `osservazioni.html` | Dalle osservazioni all'orbita / From observations to the orbit |
| `stasera.html` | Stasera sopra di te / Tonight above you |
| `domande.html` | Domande vere, con i numeri / Real questions, with the numbers |

## File

- Sorgente di una pagina: `sorgente/laboratorio/<nome>.html`, con i segnaposto `<!--KIT:CSS-->` nel `<head>` e `<!--KIT:JS-->` prima dello script della pagina.
- Stile e funzioni comuni: `sorgente/laboratorio/kit.css` e `kit.js` (oggetto globale `K`, documentato in cima a `kit.js`). **Non modificarli**: se ti serve una funzione in più, scrivila nello script della tua pagina e segnalala nel resoconto finale.
- Pagina pubblicata: `python3 strumenti/costruisci_laboratorio.py <nome>` scrive `<nome>.html` nella radice con kit dentro.
- Una pagina nuova, oltre alla sorgente: una riga in `SUBJ` di `kit.js` (nome corto per la barra e nome intero, nelle due lingue), le sue voci in `laboratorio.html`,
  il nome in `FISSI` di `sw.js` e in `LABS` della pagina dell'app (in fondo: `ING_LAB` conta sulla posizione). Sitemap, pubblicazione e prove la trovano da sole.
- Esempio completo e funzionante: `sorgente/laboratorio/_modello.html` (orbita circolare). Parti da lì.
- Librerie disponibili in `vendor/`: `three.min.js` (r128), `OrbitControls.js`, `GLTFLoader.js`, `satellite.min.js`. Texture della Terra in `tex/` (usale con `K.earth`). Modelli NASA in `modelli/` (iss, hubble, jwst, juno .glb). Nessuna libreria da internet.

## Come deve funzionare una pagina

1. **Dai quello che sai, il resto lo ricava la pagina.** Niente bottone «Calcola»: si ricalcola a ogni modifica (`K.live`). I campi lasciati vuoti mostrano in verde il valore ricavato (`K.der`). Se l'utente dà dati in più che non tornano, il campo in conflitto si colora d'ambra (`K.bad`) e un messaggio dice quali numeri non tornano e quanto dovrebbero valere.
2. **Schede di modo** (`.seg`, `K.tabs`) per le parti diverse della materia, più una scheda finale «Come funziona» / «How it works» con formule, ipotesi, limiti e fonti (libri e norme: Curtis, Vallado, Wertz-Larson SMAD, Sutton, ECSS, NASA SP-8007…).
3. **Una vista che si capisce al volo** per ogni modo: 3D con `K.scene3` + `K.earth` quando c'è la Terra (Terra realistica, mai una sfera blu), oppure un disegno 2D in SVG/canvas fatto bene. Le cose si muovono solo se il movimento spiega qualcosa (un'orbita percorsa, un modo di vibrare, il propellente che finisce). Se WebGL manca (`K.has3D()`), la pagina funziona lo stesso.
   Sul telefono la vista **resta ferma in cima** mentre cambi i dati, e una riga in fondo mostra il risultato con classe `key`: lo fa `kit.js` da solo (`liveView`), con la prima `.view`, `.wf` o `.chart` della colonna di destra. Per sceglierne un'altra metti `data-live` sull'elemento, per escluderne una `data-live="no"`. La vista ferma è alta circa 300 px: il disegno si adatta a `clientHeight` e, se ha bottoni o legenda, prende i margini da `K.room(vista)`.
4. **Risultati** con `K.rows`: etichetta, valore, unità, nota facoltativa (da cosa è ricavato). Il risultato principale con classe `key`. Grafici con `K.chart` (assi con unità, legenda se più serie, lettura al passaggio del puntatore).
   **Controlla il tuo risultato** (`verifica.js`, il costruttore lo aggiunge alle pagine che chiamano `K.verifica(`): sotto i risultati chi usa la pagina scrive il numero
   che gli è venuto e vede se torna, quale errore dà proprio quel numero, e i passaggi con i suoi dati. Una riga di `K.rows` che comincia con `'@v_p'` ha i passaggi della
   grandezza `v_p`; le altre si possono controllare lo stesso, senza passaggi. Le formule si scrivono una volta sola come testo (`'v_p = sqrt(mu*(2/r_p - 1/a))'`, angoli in
   gradi): passaggi, valore giusto ed errori tipici vengono tutti da lì. Un tasto con `data-vk="ID"` accanto a «Compila un esempio» porta al riquadro.
   In `selfTest` chiama `K.verifica.prova(ck, riquadro, nome)` per ogni esempio: controlla che i passaggi diano il numero scritto nei risultati.
   Altre cose del motore: `K.verifica.catena(F, regole)` sceglie da sola i passi quando i dati possono essere diversi; `K.verifica.FX.nome = {f, scrivi}` aggiunge una funzione che si
   risolve per tentativi; `varianti: [{id, e, it, en}]` nel foglio dice le altre scelte possibili (`'@ + mu*(1 - mu)'`, dove `@` è la formula giusta); `alt` in un simbolo dice i fattori
   sbagliati di un dato; una riga con `'@'` da solo non ha passaggi. Un `<div class="pnl" data-vkinfo></div>` vuoto in «Come funziona» prende la spiegazione comune.
   Il principio: la pagina nomina un errore solo se rifacendo il conto con quell'errore viene proprio quel numero. I casi stanno in `prova_verifica.py`, scheda per scheda.
5. **Compila un esempio** (dati realistici di un caso vero) e **Svuota**. I dati restano nell'indirizzo (`K.keep` + `K.save`) così il calcolo si può condividere.
   Un indirizzo che dice solo quale scheda aprire (`#m=man`, con `&vai=ID` per arrivare a un riquadro) mostra gli esempi: `K.keep(…).vuoto` è vero.
   Ogni strumento ha la sua voce in `laboratorio.html`, con le parole con cui lo si può cercare in `data-k`; la prova interna di quella pagina controlla la ricerca.
6. **Satellite reale** (`K.sat`) dove l'orbita conta: compila i campi con gli elementi del TLE. Funziona anche con `?sat=25544` nell'indirizzo (arriva dalla scheda di un satellite nel Cielo; un satellite spento si cerca in `data/spenti.json`) e con `?orb=a,e,i,Ω,ω,ν&c=corpo&ep=istante&nm=nome` (arriva da una sonda, o da un satellite nel passato). Se la pagina sa lavorare attorno ad altri corpi li dà come terzo argomento, come `orbite.html`; se no un'orbita attorno a Giove o al Sole non riempie i campi e la pagina dice perché.
7. **Prova interna**: una funzione `selfTest()` nello script confronta 2–4 casi con valori noti dei libri (tolleranza scritta) e scrive l'esito in console con `console.info('selfTest', …)`. Va chiamata solo con `?test` nell'indirizzo.

## Aspetto

- **Cielo e Laboratorio hanno lo stesso stile**: una regola che cambia qui cambia anche in `sorgente/pagina-sorgente.html`, e viceversa.
- Colori (variabili in `kit.css`): fondo nero, pannelli `--pn`, linee sottili `--ln`. **Ciano** `--cy` = cose che si toccano e prima serie dei grafici. **Verde** `--gr` = valori calcolati, mai una categoria. **Viola chiaro** `--vi` e **ghiaccio** `--ic` = seconda e terza serie. **Ambra** `--am` solo per avvisi. **Mai** rosso, magenta, giallo come decorazione, mai sfondi bianchi, mai sfumature, bagliori o ombre colorate.
- Carattere: B612 per tutto (anche i numeri). Testo in minuscolo normale: **niente MAIUSCOLE** su etichette o bottoni, niente spaziatura larga tra le lettere, niente etichette sopra i titoli.
- Cinque grandezze di testo: 12 px note e unità, 13 dati, etichette e comandi, 15 titoli dei pannelli e testi da leggere, 19 numeri principali e nomi, 26 titolo della pagina. Fanno eccezione solo le scritte dentro i disegni.
- Angoli vivi (`--r:0`), niente pillole. Bottoni `.btn` neri con bordo sottile e testo ciano; scelto o acceso (`aria-pressed`, `aria-selected`) = testo bianco con una riga ciano sotto. Il bottone pieno `.btn.pri` al massimo uno per pagina.
- Barra in alto uguale nei due posti: Keplario a sinistra, comandi come testo a destra, la lingua per ultima.
- Una cosa memorabile per pagina (la vista), tutto il resto quieto.
- Deve funzionare bene a 390 px di larghezza (telefono) e a 1440 px. Sul telefono tutto quello che si tocca è alto almeno 44 px.

## Scrittura

- Italiano come base, inglese con `data-en="…"` sullo stesso elemento (anche `data-en-aria-label`, `data-en-placeholder`, `data-en-content` per la descrizione). Nei testi creati da script: `K.t('italiano', 'English')`.
- Frasi corte, verbi semplici, si parla all'utente con il «tu». Dire cosa fa una cosa, non venderla.
- Vietati: «cruciale», «fondamentale», «nel panorama», «immergiamoci», «sbloccare», «rivoluzionario», «potente», «intuitivo», punti esclamativi, frasi motivazionali, riassunti finali.
- Niente università, corsi, esami o semestri: è uno strumento per chiunque.
- Messaggi d'errore: dicono cosa non va e come si sistema, con i numeri. Mai scuse.
- Numeri con `K.fmt` / `K.sig` (virgola in italiano, punto in inglese, spazio per le migliaia). Unità SI, gradi per gli angoli.

## Fisica

- Formule esatte e standard, niente stime inventate. Se un modello è semplificato, la scheda «Come funziona» lo dice (es. «Terra sferica», «ombra cilindrica»).
- Costanti in `K`: `MU` 398600.4418 km³/s², `RE` 6378.137 km, `J2`, `G0` 9.80665 m/s², `OMEGA_E`.
- Controlla sempre i casi limite (divisioni per zero, radici di numeri negativi, valori fuori dominio): mai `NaN` a schermo, al suo posto un messaggio.

## Head della pagina (SEO)

`<title>` sotto i 60 caratteri, `<meta name="description">` sotto i 155, `<link rel="canonical" href="https://ottonspace.github.io/KEPLARIO/<nome>.html">`, JSON-LD `WebApplication` come nel modello, un solo `<h1>`.

## Provare

Dalla cartella del repository:

```
python3 strumenti/costruisci_laboratorio.py <nome>
python3 strumenti/prove/prova_laboratorio.py . <cartella delle immagini>
```
La prova apre ogni scheda di ogni pagina sul computer e sul telefono (serve Playwright) e si ferma se c'è un errore JavaScript, se una pagina scorre di lato, se sul telefono la vista non resta in cima o un comando è più basso di 44 px, se compaiono angoli tondi o grandezze di testo diverse da quelle del Cielo. Guarda anche le immagini e correggi quello che non va (testi tagliati, sovrapposizioni, campi troppo stretti, viste vuote). Ogni pagina ha poi le sue prove dei calcoli: aprila con `?test` nell'indirizzo e leggi la console.

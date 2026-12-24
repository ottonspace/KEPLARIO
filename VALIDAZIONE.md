# Keplario: verifica dei modelli

Questo file raccoglie i confronti fatti fra i calcoli della pagina e strumenti indipendenti, con i numeri ottenuti. Gli script sono in `strumenti/validazione/`. I calcoli della pagina sono stati eseguiti nel browser (Chromium) sulla pagina stessa, con un aggancio di prova che espone le funzioni interne (`window.__dbg`); i dati d'ingresso dei confronti con Basilisk escono dalla pagina, così i due programmi lavorano sugli stessi numeri.

Verifica del 14 novembre 2026, sulla versione con atmosfera NRLMSISE-00, forme vere, evoluzione orbitale e passaggi; aggiornata lo stesso giorno con gli strumenti di ingegneria (propagatore numerico, manovre, ADCS ad anello chiuso, potenza, termica, collegamenti, congiunzioni, messaggi CCSDS). Le prove del motore di calcolo si rifanno da sole a ogni modifica: `strumenti/prove/prova_motore.js` e il flusso GitHub «Verifica dei modelli» (`.github/workflows/verifica.yml`), che ricalcola anche il riferimento indipendente in Python.

## In breve

| Cosa | Riferimento | Scarto massimo |
|---|---|---|
| Orbita bassa per 1 giorno con J₂, J₃, J₄ | Basilisk 2.12, RK4 a 1 s | 0,14 m in posizione, 0,15 mm/s in velocità |
| Coppia da gradiente di gravità, inerzia piena | Basilisk `GravityGradientEffector` | 7·10⁻¹⁶ (relativo) |
| Forza e coppia di resistenza su facce piane | Basilisk `FacetDragDynamicEffector` | 2·10⁻¹⁵ |
| Forza e coppia di radiazione su facce piane | Basilisk `FacetSRPDynamicEffector` | 9·10⁻¹¹ |
| Densità NRLMSISE-00 (300 casi a caso) | pymsis 0.13 (versione 00) | 5,2·10⁻⁵ |
| Densità nella pagina, dalla posizione TEME | pymsis 0.13 | 4,0·10⁻⁵ |
| Accelerazione zonale J₂–J₄ | gradiente numerico del potenziale | 3·10⁻⁹ |
| Superfici esposte dei modelli 3D | tracciamento di raggi con Embree (trimesh) | forze < 1 %, centro di pressione entro 3 cm |
| Evoluzione mediata delle orbite | integrazione diretta (Cowell) con le stesse forze | vedi tabella sotto |
| Passaggi visibili da Roma | Skyfield 1.55 | 0,5 s sugli orari, 0,003° sull'elevazione, visibilità 21 su 21 |
| Gravità in armoniche sferiche (EGM2008 120×120, GRGM900C, GMM-2B, MGNP180U) | SHTOOLS 4.14 (pyshtools) | 7·10⁻¹⁵ (relativo) |
| Propagatore numerico, 5 orbite da 1 a 3 giorni, stessi dati d'ingresso | riferimento indipendente in Python (SHTOOLS, ERFA, DE421, SciPy DOP853) | da 0,04 mm a 0,42 m |
| Propagatore numerico con le effemeridi della pagina | stesso riferimento con DE421 ed ERFA | da 0,16 a 1,06 m |
| Vita orbitale con il metodo a inviluppo, 4 casi da 7 giorni a 3 anni | integrazione diretta (Cowell) giro per giro | da 0,03 % a 0,22 % sulla data di rientro |
| Problema di Lambert (Izzo), 1 722 casi casuali | propagazione a due corpi dell'arco trovato | 1,7 mm all'arrivo |
| Lambert, esempio 5.2 di Curtis | soluzione pubblicata | 5·10⁻⁵ km/s |
| Simulazione ADCS senza coppie esterne | conservazione del momento angolare | 8·10⁻¹⁵ (relativo) |
| Filtro MEKF, un'orbita con disturbi | coerenza statistica (errori entro 3σ) | 99,9 % (atteso 99,7 %) |
| Fattori di vista lastra–pianeta | formule analitiche | esatto al nadir, 0,19 % di lato |
| Messaggi OEM e OPM | lettura con la libreria `beyond` 0.9 | letti senza errori, stato identico |
| Radiazione sulla ISS con le proprietà ottiche per materiale (celle, retro delle ali, radiatori) | rasterizzazione esatta classe per classe nella posa dei giunti (`prova_ottica.mjs`) | 2,9 % luce del Sole, 1,1 % luce e calore della Terra |
| Elementi orbitali mostrati, osculanti e medi SGP4 (ISS, GOES 16, POLAR), nel browser a ogni modifica | python-sgp4 2.27 (`prova_elementi.py`) | 0,5 unità dell'ultima cifra mostrata (l'arrotondamento) |
| Rotazione della Terra con UT1 − UTC e moto del polo (IERS), 9 istanti dal 1962 al 2023 | pyerfa 2.0.1.5 (`c2t06a`, IAU 2006/2000A) | 0,013 mas sulla rotazione dovuta ai parametri; 82 mas sulla matrice intera (nutazione di Astronomy Engine) |
| Tempo siderale e posizione ITRS nella pagina, 8 istanti dal 1961 a oltre la fine dei dati | calcolo da capo in Python (`prova_elementi.py`) | 2·10⁻⁶″ e 0,08 mm |

Le verifiche precedenti (campi magnetici in armoniche sferiche contro un calcolo indipendente in Python, scarto ≤ 10⁻⁹; disco di corrente contro il pacchetto `con2020`, 10⁻¹⁴; tensore del gradiente di gravità con J₂ e terzi corpi contro le differenze finite, 10⁻¹⁰) restano valide.

## 1. Confronto con Basilisk

[Basilisk](https://hanspeterschaub.info/basilisk/) è il simulatore di dinamica spaziale dell'AVS Lab (University of Colorado), usato in missioni reali. Script: `basilisk_confronto.py` (Basilisk), `casi_pagina.js` (pagina), `confronta_basilisk.py` (confronto). Ingressi in `casi_basilisk.json`, uscite in `uscita_basilisk.json`, scarti in `risultati_basilisk.json`.

**Orbita.** Orbita circolare a 420 km inclinata di 51,6°, un giorno. Basilisk usa il suo modello in armoniche sferiche con i soli coefficienti zonali C̄₂₀, C̄₃₀, C̄₄₀ ricavati dagli stessi J₂, J₃, J₄ (EGM2008) e il suo integratore RK4 a 1 s; la pagina usa `zonalAcc` e `evoCowell` (RK4, 1 s). Dopo 24 ore le posizioni differiscono di 0,14 m: l'accelerazione e l'integrazione coincidono.

**Gradiente di gravità.** Tre posizioni (orbita bassa sull'asse x, orbita bassa generica, geostazionaria) e tre assetti generici, inerzia con termini fuori diagonale. Le coppie coincidono alla precisione di macchina. Nella pagina il tensore Γ comprende anche J₂ e le maree di Sole e Luna; qui il confronto è fatto con la sola massa puntiforme, come in Basilisk.

**Facce piane.** Il veicolo schematico della pagina (classe «Minisatellite»: parallelepipedo e due ali, 10 facce con i loro centri rispetto al baricentro) in tre assetti, con tre direzioni del moto e del Sole. Resistenza: forza e coppia coincidono alla precisione di macchina. Radiazione: coincidono a 10⁻¹⁰, dopo aver diviso per la pressione solare di ciascun programma (Basilisk usa 1 368 W/m² a 1 AU, la pagina 1 361 W/m²: la differenza dello 0,5 % è solo nella costante).

## 2. Atmosfera terrestre NRLMSISE-00

La pagina contiene una traduzione in JavaScript della versione in C di NRLMSISE-00 di D. Brodowski. Confronto con `pymsis` 0.13 (codice Fortran ufficiale, versione 00, Ap giornaliero): 300 casi a caso fra 0 e 1 000 km, tutte le latitudini, longitudini, ore e stagioni, F10.7 fra 65 e 300 e Ap fra 0 e 200. Scarto massimo sulla densità totale 5,2·10⁻⁵, nessun valore non numerico (`msis_pymsis.py`). Il caso di prova della distribuzione C (giorno 172, 29 000 s, 400 km, 60° N, 70° O) dà le densità e le temperature pubblicate cifra per cifra.

Nella pagina la densità parte dalla posizione in TEME: latitudine, longitudine e quota geodetiche WGS-84, ora solare locale, indici del giorno dal file `data/meteo_spaziale.json`. Su 60 punti a caso fra il 2000 e il 2026 lo scarto rispetto a pymsis con gli stessi indici è 4,0·10⁻⁵.

Indici: F10.7 del giorno precedente, media di 81 giorni centrata e Ap giornaliero dai file CelesTrak (misure NRCan e GFZ, previsioni NOAA/SWPC). Oltre le previsioni mensili si usa un ciclo solare medio di 11 anni con F10.7 fra 70 e 190. Questa è la fonte d'errore più grande per la vita orbitale: fra minimo e massimo del ciclo la densità a 400 km cambia di un fattore 5–10.

## 3. Superfici esposte e autoschermatura

Per ogni modello 3D lo script `strumenti/modelli/superfici.mjs` rasterizza la forma lungo 25 × 48 direzioni con un buffer di profondità (768 × 768 punti per direzione, un punto a caso dentro ogni pixel per non avere errori sistematici sui bordi allineati alla griglia). Controlli:

- un cubo di 2 m con una piastra di 1 m² davanti a una faccia: area proiettata 4,002 m² contro 4 m² esatti, ombra della piastra corretta;
- ISS, Hubble e GOES contro il tracciamento di raggi indipendente con Embree (`raggi_superfici.py`, 640 000 raggi per direzione) in cinque direzioni fuori griglia: area proiettata entro lo 0,8 %, forza di radiazione entro l'1 %; coppie entro il 3 % per Hubble e GOES; per la ISS, quasi simmetrica, la coppia è un piccolo residuo di bracci grandi e lo scarto va letto come spostamento del centro di pressione: al più 3 cm su 109 m (lo stesso tracciamento di raggi, ripetuto con più raggi, oscilla di quasi altrettanto).

**Pannelli che seguono il Sole (ISS).** Il modello è diviso nelle parti che ruotano (`strumenti/modelli/giunti_iss.mjs`): la parte fissa, i due giunti SARJ (traliccio esterno, asse z) e gli otto BGA (un'ala ciascuno, asse y); con i giunti a zero il file disegna la stessa forma di prima (69 349 triangoli, più 140 nati dal taglio della trave centrale sul piano dei SARJ), e la sua tabella intera coincide con la vecchia entro 0,03 m². `superfici.mjs` fa una tabella per la parte fissa (25 × 48 direzioni), una per ogni parte mobile nei suoi assi (13 × 24) e cinque tabelle di correzione per l'ombra di una parte sull'altra, che la somma delle parti perde: sono esatte (modello intero nella posa meno la somma) nella direzione del Sole, del flusso lungo la traccia inclinato di −3°, 0° e +3° e del nadir, in funzione della direzione del Sole. Con il Sole lungo ŝ (assi corpo) i SARJ girano di α = atan2(ŝ<sub>y</sub>, ŝ<sub>x</sub>) e i BGA di −asin ŝ<sub>z</sub>, come nel modo «autotrack» della stazione. Contro il modello intero rasterizzato nella posa (`strumenti/modelli/prova_giunti.mjs`, β da 0° a 74°, otto posizioni lungo il giro, 336 casi), scarto peggiore della forza:

| caso | somma delle parti | con le correzioni d'ombra |
|---|---|---|
| luce del Sole | 33,9 % | 2,9 % |
| flusso lungo la traccia | 13,5 % | 1,5 % |
| flusso inclinato fino a 4° (vento dell'atmosfera, errore di puntamento) | 13,9 % | 2,3 % |
| luce e calore del pianeta dal nadir | 8,3 % | 1,0 % |

Nella pagina la somma con le correzioni coincide con quella dello script entro 5·10⁻¹⁵ (150 casi fuori griglia). Per l'evoluzione orbitale le aree si mediano lungo il giro e sulla distribuzione di β (nodo e longitudine del Sole uniformi): per la ISS a 51,6° l'area lungo la traccia sale da 544 m² (ali ferme di taglio) a 1 534 m², la forza di radiazione efficace da 1 821 a 3 602 m².

**Ali di Fermi (22 dic 2026).** Nel modello del sito i due fogli sottili di ogni ala avevano larghi vuoti: li apriva la riduzione dei triangoli, che nel file NASA sono lunghi e stretti. `strumenti/modelli/ripara_ali_fermi.mjs` li ricostruisce sulle loro misure con una griglia regolare e tiene solo i quattro fori quadrati che ogni pannello ha davvero. Di fronte alle ali la superficie esposta passa da 20,8 a 23,8 m², in media su tutte le direzioni da 12,6 a 14,2 m². Le sagome degli altri 32 modelli, confrontate con i file NASA lungo i tre assi, coincidono almeno al 99 % (GPM visto di taglio al 97,6 %, per lo spessore dei pannelli).

Limite noto: radiatori e antenne della ISS, e i pannelli degli altri veicoli, restano nella posizione del file NASA; per questi l'evoluzione orbitale propone come area di resistenza la media su tutte le direzioni.

## 4. Evoluzione orbitale mediata contro integrazione diretta

L'evoluzione a lungo termine integra gli elementi equinoziali medi con le equazioni di Gauss mediate su un giro (quadratura numerica con la perturbazione completa in ogni punto). Il controllo è l'integrazione diretta delle equazioni del moto (Cowell, RK4) con esattamente le stesse accelerazioni; dalla traiettoria diretta si ricavano gli elementi medi con una media mobile di un periodo (`evoluzione_cowell.py`).

| Caso | Durata | Grandezza | Diretta | Mediata |
|---|---|---|---|---|
| Orbita bassa 420 km, 51,6°, drag MSIS (C<sub>D</sub>A/m = 0,033 m²/kg) | 30 giorni | Δa | −8,62 km | −8,26 km |
| | | e finale | 0,00160 | 0,00158 |
| | | ΔΩ | −148,34° | −148,12° |
| Molniya, e = 0,72, 63,4°, Sole e Luna | 60 giorni | Δe | +0,00350 | +0,00348 |
| | | Δi | +0,0327° | +0,0326° |
| | | ΔΩ | −7,86° | −7,91° |
| Luna, 100 km polare, Terra e Sole | 60 giorni | Δe | +0,00041 | +0,00039 |
| | | Δi | +0,0902° | +0,0898° |
| | | Δω | −39,68° | −39,68° |
| Geostazionaria con pressione di radiazione alta | 180 giorni | Δe | +0,00679 | +0,00679 |
| | | Δi | +0,4224° | +0,4228° |
| Marte 300 km polare, drag | 30 giorni | Δa | −0,56 km | −0,62 km |
| | | ΔΩ | +17,47° | +17,68° |
| Giove, a = 5 milioni di km, e = 0,1, 20°: Sole e satelliti galileiani come anelli | 300 giorni | Δe | −0,00111 | −0,00113 |
| | | Δi | +0,0277° | +0,0277° |
| | | ΔΩ | −0,260° | −0,261° |
| Giove, a = 200 000 km, dentro l'orbita di Io: J₂, satelliti fermi nel giro | 20 giorni | ΔΩ | −29,13° | −28,90° |
| | | Δω | +46,24° | +45,89° |

Nella prima e nell'ultima riga la propagazione mediata parte dagli elementi medi ricavati dalla traiettoria diretta. Il decadimento per resistenza differisce del 4 % in orbita terrestre bassa e del 12 % su Marte: la media al primo ordine non vede le oscillazioni di corto periodo della quota, che con un'atmosfera esponenziale contano un poco. Le derive di nodo, apsidi, inclinazione ed eccentricità da gravità, terzi corpi e radiazione coincidono entro l'1 %. Attorno a Giove i satelliti galileiani più veloci del veicolo sono sostituiti dal loro anello di massa mediato sull'orbita (doppia media), quelli più lenti restano fermi durante il giro come il Sole; l'integrazione diretta li tiene sempre nella posizione vera. La doppia media non vale vicino alle risonanze con i satelliti (periodi in rapporto semplice).

Esempio: la ISS senza manovre (TLE del 7 dicembre 2026, partenza l'11 dicembre alle 12 UTC, circa 420 km, 420 t, C<sub>D</sub> = 2,2, ali che seguono il Sole). Con l'area media su tutte le direzioni (1 806 m²) rientra dopo 3,49 anni, il 7 giugno 2030 (metodo numerico della sezione 7; metodo rapido: 3,61 anni); con l'area lungo la traccia nell'assetto nominale, mediata lungo il giro e su β (1 534 m²), dopo 4,45 anni (metodo rapido: 4,59). Con le ali ferme di taglio rispetto al flusso, come nelle versioni precedenti (544 m²), la durata superava i 9 anni. Il valore reale dipende soprattutto dall'attività solare.

## 5. Passaggi visibili

Confronto con Skyfield 1.55 (`passaggi_skyfield.py`) per la ISS e per Hubble, da Roma (41,9° N, 12,5° E, 50 m), elevazione minima 10°, tre giorni dal 14 novembre 2026, stessi TLE. Tutti i 21 passaggi coincidono: inizio e fine entro 0,46 s, istante del massimo entro 0,15 s, elevazione massima entro 0,003°. La visibilità a occhio nudo (satellite illuminato con il Sole almeno 6° sotto l'orizzonte), calcolata da Skyfield con le effemeridi DE421 ogni 10 s, coincide in 21 casi su 21.

Dal 23 dicembre 2026 «a occhio nudo» chiede anche che la magnitudine stimata non superi 6, il limite dell'occhio sotto un cielo buio: prima la pagina
chiamava visibili anche passaggi di magnitudine 9 e oltre. La magnitudine è quella di una sfera diffusa con albedo 0,2 e la sezione media del veicolo:
serve a distinguere la ISS da un CubeSat, non è una previsione fotometrica.


## 6. Propagatore numerico

Il propagatore della scheda Ingegneria integra le equazioni del moto di Cowell in assi J2000 con Dormand–Prince 8(5,3) (coefficienti come in SciPy) e uscite per interpolazione di Hermite di quinto grado. Il motore di calcolo è un blocco di codice separato (`<script id="motore">`) che gira in un Web Worker o, se il browser non lo permette, sulla pagina a piccoli passi.

**Gravità.** Coefficienti completamente normalizzati: EGM2008 (NGA) fino a 120, GRGM900C (GRAIL) fino a 100, GMM-2B (Marte) fino a 80, MGNP180U (Venere) fino a 70, nei file `data/gravita_*.json` (`strumenti/gravita/converti_campi.py`). Ricorrenza di Legendre per colonne su P̄/cos φ, senza singolarità ai poli. Confronto con `MakeGravGridPoint` di SHTOOLS su 40 punti a caso dei quattro corpi e gradi fra 8 e 120: scarto massimo 7·10⁻¹⁵ relativo. Vicino ai poli (oltre 89,99°) è SHTOOLS a perdere cifre (divisione per sin θ); la pagina resta continua fino al polo.

**Orbite.** Gli stessi cinque casi (`strumenti/validazione/propagatore/casi.json`, partenza 14 novembre 2026) sono calcolati anche da tre programmi che non hanno niente in comune con la pagina, se non i coefficienti di EGM2008 e i parametri IERS di `data/eop.json`:

- **Orekit 14.0**, la libreria di CS GROUP (`orekit/Confronto.java`): tutti i modelli sono i suoi, compresi rotazione IERS 2010, effemeridi JPL DE440 e maree;
- **GMAT R2026a**, il programma della NASA (`gmat/rif_gmat.py`): senza maree, che tratta con un altro modello, e con gli assi terrestri del 1980 (sezione 37);
- un riferimento scritto da capo in Python (`rif_propagatore.py`): gravità con SHTOOLS, rotazione IAU 2006/2000A con ERFA (`c2t06a`), effemeridi JPL DE421 con `jplephem`, densità con `pymsis`, integratore DOP853 di SciPy con tolleranza 10⁻¹³, che ai bordi dell'ombra si ferma, rifà il passo fino al bordo e riparte; relatività, maree e ombra conica riscritte dalle formule pubblicate.

| Caso | Durata | Orekit | GMAT | Python | Con Sole e Luna della pagina |
|---|---|---|---|---|---|
| Orbita bassa 400 km, 51,6°, EGM2008 70×70, Sole, Luna, relatività, maree | 1 giorno | 0,1 mm | 2,7 mm | 0,2 mm | 7,6 mm |
| Orbita bassa 400 km, EGM2008 120×120, Sole, Luna, Venere, Marte, Giove, Saturno, relatività, maree | 1 giorno | 0,05 mm | 2,6 mm | 0,04 mm | 4,8 mm |
| Orbita bassa 300 km eliosincrona, 20×20, resistenza NRLMSISE-00 e radiazione con ombra | 1 giorno | 3,4 cm | 1,4 mm | 0,42 m | 0,42 m |
| GPS, 26 560 km, 12×12, Sole, Luna, Giove, relatività, maree, radiazione con ombra | 2 giorni | 0,4 mm | 0,5 mm | 0,4 mm | 0,21 m |
| Geostazionaria, 8×8, Sole, Luna, relatività, radiazione | 3 giorni | 0,7 mm | 1,0 mm | 0,7 mm | 1,05 m |

Sono gli scarti massimi di posizione. Nelle prime tre colonne il motore della pagina riceve le effemeridi JPL e la rotazione ERFA campionate dal riferimento, così resta solo la differenza fra i programmi. Per GMAT conta lo scarto di traverso: lungo la traccia ci sono fino a 5 µs di ritardo (3,7 cm in orbita bassa), perché GMAT conta il tempo a passi di qualche microsecondo, come avverte il suo manuale. Nel caso con resistenza lo scarto del Python è tutto di `pymsis`, che lavora in precisione semplice (5·10⁻⁵ sulla densità, su un decadimento di circa 150 km lungo la traccia in un giorno). L'ultima colonna è la pagina com'è, contro il riferimento in Python: il Sole e la Luna di Astronomy Engine distano da DE421 circa 600 km e 12 km, e in orbita alta questo pesa più di tutto il resto.

`prova_motore.js` ripete i confronti a ogni modifica con i risultati salvati nel repository, quindi senza Java, GMAT o Python.

**Stato iniziale dei satelliti.** SGP4 dà la posizione in TEME; la pagina la porta al vero equatore della data con l'equazione degli equinozi (tempo siderale apparente meno quello medio) e poi a J2000 con precessione e nutazione. L'incertezza del TLE (da centinaia di metri a qualche chilometro) resta: per la ISS il propagatore numerico e SGP4 si allontanano di circa 5 km in 6 ore, che è la differenza fra i due modelli, non un errore del calcolo.

## 7. Vita orbitale con il metodo a inviluppo

Nella pagina Evoluzione il metodo numerico (predefinito) segue l'orbita un giro alla volta con il modello completo e salta molti giri insieme sulla sequenza dei passaggi al nodo ascendente (envelope following, Petzold 1981). La pendenza della sequenza è la differenza centrale fra un giro in avanti e uno all'indietro, presi a un quarto di giorno di distanza perché gli effetti legati alla rotazione terrestre (termini in longitudine dell'atmosfera) si compensino; negli ultimi 40 km i giri sono seguiti uno per uno fino alla caduta a 120 km.

Confronto con l'integrazione diretta di tutti i giri, stesso modello (EGM2008 zonale fino al grado 8, Sole, Luna, radiazione, NRLMSISE-00 con gli indici di `data/meteo_spaziale.json`), orbite circolari a 51,6° dal 14 novembre 2026 (`strumenti/validazione/propagatore/inviluppo_vs_cowell.json`):

| Quota iniziale | C<sub>D</sub>A/m | Cowell | Inviluppo | Scarto | Tempo (Cowell → inviluppo) |
|---|---|---|---|---|---|
| 260 km | 0,022 m²/kg | 7,07 giorni | 7,08 giorni | +0,16 % | 4,5 s → 0,7 s |
| 330 km | 0,022 m²/kg | 44,43 giorni | 44,46 giorni | +0,06 % | 25 s → 2,3 s |
| 400 km | 0,040 m²/kg | 117,64 giorni | 117,68 giorni | +0,03 % | 59 s → 4,9 s |
| 415 km (come la ISS) | 0,0084 m²/kg | 1 125,9 giorni | 1 128,4 giorni | +0,22 % | 541 s → 43 s |

Il metodo a elementi medi della sezione 4 resta disponibile come «rapido»: sbaglia il decadimento del 4–12 % perché non vede le oscillazioni di corto periodo della quota. Due errori trovati e corretti durante questa verifica: la differenza in avanti (un giro solo) dava la pendenza mezzo giro più tardi, con l'1,7 % di rientro anticipato; con la stessa fase della rotazione terrestre a ogni passo l'atmosfera veniva campionata sempre alla stessa longitudine (aliasing). Le prove sono in `strumenti/prove/prova_motore.js`.

## 8. Manovre

**Lambert.** Algoritmo di Izzo (2015), zero o più giri, rami destro e sinistro. Su 1 722 casi casuali (0 e 1 giro, prograde e retrograde) l'arco trovato, propagato con le variabili universali, arriva entro 1,7 mm dal punto richiesto. Esempio 5.2 di Curtis (r₁ = 5 000, 10 000, 2 100 km; r₂ = −14 600, 2 500, 7 000 km; 1 ora): v₁ entro 5·10⁻⁵ km/s dal valore pubblicato. La propagazione a variabili universali usa l'iterazione di Laguerre–Conway: con Newton, per orbite quasi radiali (pericentro di 90 km e semiasse di 12 000 km) non convergeva.

**Finestre interplanetarie.** C₃ da Lambert eliocentrico fra le posizioni vere dei pianeti (Astronomy Engine). Per Marte il minimo della griglia di questa verifica cade alla fine di novembre 2028 con C₃ = 9,0 km²/s², durata 312 giorni, iniezione da 300 km di 3,61 km/s.

**Mantenimento.** In orbita geostazionaria la deriva dell'inclinazione viene dalla pendenza media su un anno di propagazione numerica: per GOES-16 0,92°/anno, dentro l'intervallo noto 0,75–0,95°/anno (massimo quando il nodo dell'orbita lunare è vicino all'equinozio di primavera, come nel 2024–2026). Su 30 giorni la stima saliva a 1,2°/anno per il termine semestrale del Sole: per questo si usa l'anno intero. Lo scarico della resistenza in orbita bassa è l'integrale della decelerazione su un giro con NRLMSISE-00.

## 9. Simulazione ADCS ad anello chiuso

Corpo rigido con quattro ruote a piramide (54,74°), magnetotorquer, giroscopio con rumore d'angolo e di velocità, sensore stellare, magnetometro e filtro MEKF (Lefferts, Markley e Shuster 1982; Markley e Crassidis 2014). Prove su un'orbita bassa sintetica con gravità, campo dipolare e radiazione:

- senza coppie esterne, con una manovra di 3°: il momento angolare totale nello spazio (corpo più ruote) resta costante a 8·10⁻¹⁵;
- con i disturbi, sensore stellare da 10″ a 1 Hz e giroscopio σ<sub>v</sub> = 3,2·10⁻⁷ rad/√s, σ<sub>u</sub> = 3,2·10⁻¹⁰ rad/s^1,5 (i valori dell'esempio di Markley e Crassidis): errore di stima 1,3″, deviazione standard del filtro 0,9″ per asse, 99,9 % degli errori entro 3σ; puntamento vero 1,8″ RMS nella seconda metà dell'orbita;
- un errore di segno nella legge di scarico (m = k (B × h) invece di m = k (h × B)/|B|²) faceva crescere il momento delle ruote invece di scaricarlo: corretto, ora il momento resta vicino a zero.

## 10. Potenza, termica, collegamenti

**Termica.** I flussi di albedo e infrarosso si integrano sull'angolo solido del disco del pianeta visto dalla faccia (F = (1/π)∫cos θ dΩ), con ogni raggio portato fino alla superficie per l'altezza del Sole e la temperatura locale. Fattore di vista di una lastra rivolta al nadir: uguale a (R/r)² alla precisione di macchina; lastra perpendicolare al nadir: scarto 0,19 % dalla formula analitica, da 1,05 a 4 raggi. Una prima versione, che integrava sulla calotta del pianeta, sbagliava del 2–3 % in orbita bassa.

**Collegamenti.** Il bilancio coincide con il calcolo a mano: a 1 000 km in banda X (8,45 GHz) perdita nello spazio libero 170,98 dB, antenna di 11 m con efficienza 0,6 57,55 dBi, C/N₀ 106,36 dB·Hz con 10 W e 6 dBi a bordo. Le stazioni ESTRACK, DSN, NEN e italiane hanno coordinate arrotondate a circa 100 m.

**Potenza.** Ombra e penombra coniche come nella pagina Disturbi, distanza vera dal Sole; dimensionamento con il metodo di SMAD (P<sub>sa</sub> = (P<sub>e</sub>T<sub>e</sub>/X<sub>e</sub> + P<sub>d</sub>T<sub>d</sub>/X<sub>d</sub>)/T<sub>d</sub>).

## 11. Congiunzioni e formati

**Congiunzioni.** SGP4 per tutti gli oggetti con la fascia di quote compatibile, distanza ogni 20 s, minimo esatto con la sezione aurea. Per la ISS: 1 039 oggetti esaminati in 6,5 s (6,2 milioni di posizioni). I moduli della ISS (catalogati come oggetti separati, sempre a distanza zero) sono riconosciuti ed esclusi. Non si calcola una probabilità di collisione: i TLE non hanno covarianza.

**CCSDS.** OEM 2.0 (efemeridi), OPM 2.0 (stato e parametri del veicolo) e AEM 1.0 (quaternioni della simulazione ADCS), in KVN, assi EME2000. OEM e OPM esportati dalla pagina sono letti dalla libreria indipendente `beyond` 0.9 senza errori e con lo stesso stato.

## 12. Computer e smartphone

Tutti i calcoli lunghi (propagazione, vita orbitale, simulazione ADCS, congiunzioni) girano in un Web Worker: in Chrome con lo schermo di un iPhone 13 emulato (390 × 844, tocco) il codice della pagina occupa il 4 % del tempo anche durante un calcolo; il resto è il disegno della scena. Sui dispositivi lenti la risoluzione scende a passi (supersampling spento, poi fino a 0,6 della densità dello schermo) finché un fotogramma non dura meno di 30 ms. Safari e iPhone veri non si possono provare in questo ambiente: WebKit non era scaricabile.

## 13. Limiti

- Gli elementi TLE e SGP4 hanno errori di qualche chilometro dopo pochi giorni dall'epoca; i passaggi si spostano di conseguenza.
- L'evoluzione orbitale non modella manovre, le lune di Saturno, Urano e Nettuno, variazioni d'assetto nel tempo; il metodo rapido a elementi medi non vede nemmeno risonanze e armoniche tesserali.
- Il propagatore trascura le maree oceaniche, la pressione di radiazione terrestre come sorgente estesa e le accelerazioni da manovre non pianificate. La Luna usa l'orientamento IAU con coefficienti GRGM900C riferiti agli assi principali (0,02° di differenza).
- La simulazione ADCS non modella vibrazioni, flessibilità, ritardi di calcolo e quantizzazione dei sensori; le ruote sono ideali entro i limiti di coppia e momento.
- Il modello termico ha un nodo per faccia e uno interno: serve per un primo dimensionamento, non sostituisce un modello termico dettagliato.
- Le atmosfere di Venere, Marte e dei giganti sono profili medi senza dipendenza dall'ora e dal ciclo solare.
- La magnitudine dei passaggi è una stima da sfera diffusa, utile per confronti relativi.
- Keplario è uno strumento didattico: non va usato per operazioni di volo.

## 14. Elementi orbitali della pagina Orbita (14 nov 2026)

Prova: `strumenti/prove/prova_elementi.py` (pagina vera in Chromium, istante fisso, confronto con python-sgp4 2.27).

| Satellite | Orbita | Osculanti: scarto massimo | Medi SGP4: scarto massimo |
|---|---|---|---|
| ISS (25544) | bassa | a 0,05 km, angoli 1·10⁻⁴° | a 0,005 km, angoli 2·10⁻⁴° |
| GOES 16 (41866) | geostazionaria, risonanza a 1 giorno | a 0,02 km | a 0,04 km, angoli 2·10⁻⁴° |
| POLAR (23802) | molto ellittica, spazio profondo | a 0,015 km | a 0,007 km, e 5·10⁻⁷ |
| MERIDIAN 7 (40296) | Molniya, risonanza a 12 ore | a 0,02 km | a 0,05 km, angoli 5·10⁻⁴° |
| YAOGAN-29 (41038) | eliosincrona quasi circolare | a 0,002 km | a 0,04 km |

Gli scarti sono quelli dell'arrotondamento a video. Errori trovati e corretti:

- **Elementi medi fermi all'epoca del TLE.** Prima si mostravano Ω, ω, M, a ed e del TLE senza portarli all'istante simulato: con un TLE di un giorno e mezzo il nodo della ISS era sbagliato di 13,8°, l'argomento del pericentro di 10°, l'anomalia di 47°; per POLAR le quote di 22 km. Ora sono gli elementi medi di SGP4 all'istante simulato (`sgp4Mean`: parte secolare e resistenza di SGP4, termini secolari e risonanze dello spazio profondo, come in satellite.js).
- **Punti di Lagrange.** La velocità era calcolata per differenze finite con tempi arrotondati al millisecondo: gli elementi oscillavano di decine di migliaia di km fra un fotogramma e l'altro e il propagatore numerico partiva con un errore di velocità fino a 1,5 m/s. Ora posizione e velocità sono analitiche, sulla retta Sole–baricentro Terra-Luna. Anche lo stato usato da assetto e disturbi delle sonde usa la velocità analitica del modello, non più le differenze finite.
- **Stato → elementi nel progetto di missione.** Con orbite equatoriali o circolari nodo e pericentro non sono definiti e venivano posti a 0, perdendo la posizione lungo l'orbita. Ora l'angolo va nell'argomento di latitudine o nella longitudine vera: andata e ritorno stato → elementi → stato con scarto relativo massimo 1,4·10⁻¹⁰ su 2 000 stati a caso.
- **Angoli a 360°.** Un angolo di 359,9999° appariva come 360,000; ora è 0,000.
- **Missione dall'orbita di un satellite.** Prima usava gli elementi osculanti, con un periodo sbagliato fino a qualche decimo di minuto per le orbite basse; ora usa gli elementi medi SGP4 dell'istante simulato, coerenti con il modello del progetto (kepleriano con J2 secolare).

Pagina Stato (quota geodetica, latitudine, longitudine, velocità, raggio, angolo di volo): uguale a un calcolo indipendente (python-sgp4, GMST IAU 1982, WGS84) a tutte le cifre mostrate per gli stessi quattro tipi di orbita.

## 15. Simulazione animata del percorso (14 nov 2026)

- **Finestre di lancio** (Strumenti): il viaggio della casella scelta (all'inizio il minimo di C₃; tocca un'altra casella per cambiarlo) visto dal polo nord dell'eclittica. Pianeti sulle orbite vere delle effemeridi, sonda sull'arco di Lambert propagato con il problema dei due corpi (stesse posizione e velocità iniziali dei numeri mostrati: l'arco parte dal pianeta di partenza e arriva su quello di arrivo).
- **Percorso** (satelliti, sonde e missioni): ogni tratto (parcheggio, trasferimento, orbita finale) è una conica percorsa con la legge oraria di Keplero, con le stesse ipotesi dei numeri della pagina (manovre impulsive; per la Luna Hohmann fino alla sua distanza; per i pianeti orbite circolari e complanari e partenza alla prossima finestra). Per i satelliti il percorso parte dall'orbita media SGP4.
- Etichette delle date nella mappa delle finestre: giorno e mese se le partenze coprono fino a 200 giorni, mese e anno intero altrimenti (prima «nov 26» voleva dire novembre 2026 ma si leggeva come 26 novembre).

## 16. Progetto orbita: angolo β, traccia ripetuta, orbita congelata (15 nov 2026)

- **β nel prossimo anno** (Ingegneria › Progetto orbita): dal modello dell'oggetto giorno per giorno (con la regressione del nodo) e dalla direzione vera del Sole. Contro un calcolo indipendente (python-sgp4 e posizione del Sole dell'Astronomical Almanac, precisione 0,01°) su 61 giorni: scarto massimo 0,011° per ISS, YAOGAN-29 (eliosincrona) e MERIDIAN 7 (Molniya). Prova: `strumenti/validazione/angolo_beta.py`.
- **Traccia che si ripete**: k giri nodali in d giorni nodali con J₂ al primo ordine (moto medio, rotazione del pericentro, regressione del nodo), bisezione sul semiasse. Contro le missioni reali: Landsat 8 (233 giri in 16 giorni, eliosincrona) a = 7 077,72 km e i = 98,186°, come i valori nominali (7 077,7 km, 98,2°); Sentinel-2 (143/10) quota media 786,1 km (nominale 786 km); TOPEX/Poseidon (127/10, i = 66,04°) a = 7 714,40 km (nominale 7 714,43 km); SWOT (292/21, i = 77,6°) quota 890,5 km (nominale circa 891 km).
- **Orbita congelata** e = −(J₃/2J₂)(R/a) sin i con ω = 90° o 270°, J₂ e J₃ dai campi di gravità. Contro un'integrazione numerica indipendente (Cowell con J₂ e J₃, SciPy): il vettore eccentricità medio su ogni giro ruota attorno al punto fisso; il centro trovato coincide con la formula entro lo 0,2 % (Terra 800 km, i = 98,6°: 0,001026 contro 0,001028 con ω = 90°; Marte 400 km, i = 92°: 0,007176 contro 0,007190 con ω = 270°). Prova: `strumenti/validazione/orbita_congelata.py`. Nello scriverla ho trovato e corretto un errore di segno nel termine J₃ della prova stessa, non della pagina.
- **Termica, casi caldo e freddo**: i giorni del prossimo anno con |β| massimo e minimo; per la ISS 74,3° (nessuna eclisse) e 0,1° (eclisse di 36 min), come atteso per un'orbita a 51,6°.

## 17. Accecamento dei sensori (15 nov 2026)

- Bordo della Terra (ellissoide WGS84 allargato dello spessore dell'orizzonte) trovato per 180 azimut con bisezione; contro un calcolo a forza bruta (oltre 4 milioni di raggi per caso, NumPy) su cinque geometrie da LEO a GEO e tre spessori: scarto massimo 0,005° sull'angolo fra asse del sensore e bordo. Prova: `strumenti/validazione/bordo_ellissoide.py`.
- Verifica fisica: per uno star tracker lungo la normale all'orbita di un satellite eliosincrono a 620 km il bordo della Terra (più 100 km) è a 23,4° dall'asse, quindi con un'esclusione di 25° dalla Terra illuminata è accecato per tutta la parte di giro in cui il bordo vicino è al Sole, come trovato (79 min su 97).

## 18. Saturazione delle ruote e scarico magnetico (15 nov 2026)

- Momento secolare e ciclico su un giorno, nella stessa terna e con le stesse coppie della pagina Missione › ADCS: per una missione di prova a 700 km il secolare per orbita è 0,0172 N·m·s mediato sul giorno contro 0,0207 sul primo giro (la differenza è la parte ciclica giornaliera del campo magnetico, che su un giro solo sembra secolare).
- Capacità di scarico in una direzione u con dipolo limitato per asse: max u·(m × B) = m<sub>max</sub> Σ|(B × u)<sub>i</sub>| (massimo di una funzione lineare sul cubo dei dipoli, ai vertici), mediata sul giorno; direzione peggiore cercata su 600 direzioni.
- Ruote: piramide a 54,74° e distribuzione a norma minima W⁺ = Wᵀ(WWᵀ)⁻¹, la stessa della simulazione ad anello chiuso.

## 19. Importazione CCSDS (15 nov 2026)

Prova: `strumenti/validazione/importazione_ccsds.py` (file scritti da Python con python-sgp4 ed ERFA, indipendenti dalla pagina).

| Caso | Risultato |
|---|---|
| OEM EME2000, ISS, 360 stati a 60 s, Hermite grado 5, 40 istanti fuori griglia | 0,29 m |
| OEM a due corpi (velocità derivata esatta della posizione), Hermite grado 5 | 0,17 mm di posizione, 9 µm/s di velocità |
| OEM EME2000, Lagrange grado 7 | 2 mm |
| OEM TEME (stessi stati) | 2,3 m |
| OEM ITRF2014 (stessi stati, dalla terra fissa) | 1,9 m |
| AEM 1.0 quaternioni FIRST A2B, FIRST B2A; AEM 2.0 quaternioni; AEM 2.0 angoli di Eulero ZYX | 0° (alla precisione di macchina) |
| OMM → righe TLE ricostruite → SGP4, due giorni | 0 m (righe identiche a quelle di partenza) |
| OEM costruito dal TLE vero della ISS, confronto con SGP4 nella pagina Fonte | 2 m lungo la traccia |

Lo scarto Hermite sull'OEM da SGP4 viene dai dati: la velocità di SGP4 non è esattamente la derivata della sua posizione (circa 1 cm/s), mentre l'interpolazione di Hermite le usa entrambe. Con dati coerenti (caso a due corpi) l'errore è di decimi di millimetro. TEME e ITRF: 2 m fra le conversioni della pagina (Astronomy Engine) e quelle di ERFA (IAU 2000B); per ITRF non sono applicati UT1 − UTC e moto del polo.

OMM con numero di catalogo oltre 99 999: righe in forma Alpha-5 (fino a 339 999), lette anche da python-sgp4. L'aggiornamento giornaliero (`strumenti/aggiorna_tle.py`) ora scarica prima gli OMM in JSON da CelesTrak e li converte allo stesso modo (righe identiche a quelle della pagina); se non risponde, ripiega sui TLE, tiene dal catalogo precedente i numeri da 100 000 in su (con elementi di non più di 30 giorni) e, di ogni satellite, gli elementi con l'epoca più recente. Il 22 dicembre 2026 CelesTrak non ha risposto e il ripiego ha pubblicato per una ventina di minuti 1204 satelliti in meno: il caso è ora in `strumenti/prove/prova_catalogo.py`.


## 20. Laboratorio: manovre, traccia a terra, tempo, sorvoli, stabilità (30 nov 2026)

Ogni pagina ha la sua prova interna (`?test` nell'indirizzo, esito nella console). Valori principali:

| Prova | Riferimento | Risultato |
|---|---|---|
| Impulso in un punto, esempio 6.8 di Curtis | e = 0,80883, r_p = 6 771,1 km, apsidi −22,05° | 0,808835; 6 771,11 km; −22,047° |
| Orbite che si incrociano, esempio 6.7 di Curtis | Δv = 1,503 km/s, ϕ = 91,28° | 1,50284 km/s; 91,285° |
| Linea degli apsidi comune, esempio 6.6 di Curtis | Δv = 0,9896 km/s | 0,98958 km/s |
| Cambio di piano combinato, esempi 6.11–6.12 di Curtis | Δi alla prima accensione 2,1751°, totale 4,2207 km/s | 2,17508°; 4,22068 km/s |
| Inclinazione e nodo insieme, trigonometria sferica | metodo vettoriale, 200 casi casuali | scarto massimo 9·10⁻¹⁵ |
| Traccia che si ripete, TOPEX/Poseidon 127 giri in 10 giorni nodali (AVISO) | a = 7 714,428 km, periodo nodale 6 745,72 s | 7 714,396 km; 6 745,715 s |
| Traccia che si ripete, Landsat 8 e Sentinel-2A | semiasse medio dal TLE (Brouwer) | entro 0,01 km |
| Tempo siderale, esempio 3-5 di Vallado | 152,578787810° | 152,5787878° |
| Azimut ed elevazione, esempio 13.b di Meeus | 248,0337°, 15,1249° | entro 0,002° (Meeus usa il tempo siderale apparente) |
| Equazione del tempo, esempio 28.a di Meeus | 13 min 42,6 s | 13,70 min |
| Partenza Terra–Marte da 300 km | Δv = 3,590 km/s, β = 29,18° | 3,5901 km/s; 29,176° |
| Cattura a Marte con e = 0,5 e pericentro ottimo | r_p = 4 066 km, Δv = 1,325 km/s | 4 065,8 km; 1,3250 km/s |
| Sorvoli reali della Terra: NEAR, Cassini, Rosetta | deviazioni 66,9°, 19,7°, 99,3° | 66,89°, 19,66°, 99,31° |
| Stabilità a gradiente di gravità, frequenze di librazione | autovalori calcolati con numpy | entro 10⁻⁷ |
| Curva di DeBra-Delp sulla diagonale | (3√5 − 7)/2 | coincide |
| 12 sequenze di Eulero, angoli 3-1-3 e 1-2-3 | scipy | entro 10⁻⁵° |
| Despin con yo-yo, rilascio tangenziale e radiale | simulazione con le equazioni di Lagrange | entro 10⁻³ s sui tempi |
| Anello di fluido (smorzatore di nutazione) | simulazione non lineare | 0,8 % sulla costante di tempo |

La formula del rilascio radiale dello yo-yo viene dalla conservazione di momento angolare ed energia (il meccanismo è quello descritto da Bush, NASA 1967) ed è controllata con la simulazione, non con un valore pubblicato. Le velocità e le quote dei sorvoli reali usate come casi di prova sono da ricontrollare sulle fonti primarie.

## 21. Laboratorio: determinazione, propulsori on/off, ruote e CMG (30 nov 2026)

| Prova | Riferimento | Risultato |
|---|---|---|
| Autovalori (Jacobi) e valori singolari | numpy | scarto 4·10⁻¹⁵ |
| TRIAD, metodo q, QUEST, SVD senza rumore | assetto vero, anche a 180° | entro 1,4·10⁻¹⁵ rad |
| Metodo q, QUEST e SVD con rumore | tra loro | entro 1,4·10⁻¹³ |
| Prova statistica, 6 000 estrazioni | covarianza di Shuster e Oh (1981) | RMS/√tr P = 1,007 (ottimo), 1,006 (TRIAD) |
| Ciclo limite con banda morta e isteresi | simulazione nella pagina | scarto 1,4·10⁻⁸; 1,9·10⁻⁸ con disturbo costante |
| PWPF, tempo acceso | formule del modulatore | entro 2·10⁻⁴ |
| Piramide di 4 ruote a 54,74°: massimo lungo gli assi, sfera inscritta, pseudo-inversa, lungo (1,1,1) | numpy | 2,309401; 1,632993; 4/3; 2 h_max |
| Configurazione 3+1 | numpy | 1,577350; 1,414214; 2,732051 h_max |
| Piramide senza una ruota | numpy | 1,154701; 0,816497; 1,914854 h_max |
| Piramide di 4 CMG, inviluppo esterno lungo x e z | Margulies e Aubrun (1978), numpy | 3,154701 e 3,265986 h |

Le espressioni chiuse del ciclo limite (ampiezza, periodo, consumo) sono ricavate nel piano delle fasi e controllate con la simulazione; Sidi (cap. 7) e Wie sono citati per il metodo. I parametri della legge a pseudo-inversa robusta dei CMG sono scelte d'esempio, non valori di un libro.

## 22. Laboratorio: missione con più sorvoli, controllo in anello chiuso (30 nov 2026)

| Prova | Riferimento | Risultato |
|---|---|---|
| GTOP «Cassini1» (ESA), vettore delle decisioni pubblicato, con le effemeridi e le costanti di GTOP | 4,9307 km/s | 4,93073 km/s (ricontrollato in Python integrando gli archi) |
| Stesso vettore con le effemeridi di Standish della pagina | — | 6,74 km/s: il tratto Venere–Venere dura quasi due anni di Venere (Δθ = 359,99°) ed è molto sensibile alle effemeridi; la ricerca con quelle della pagina trova 5,307 km/s (con DE440, dal 19 dic 2026: 6,69 e 5,304 km/s, § 29) |
| Missione con due soli pianeti | «Tra pianeti» | scarto sotto 10⁻⁹ |
| Mariner 10, date e ore NASA | quota al sorvolo di Venere 5 768 km | 5 741 km, con 3 m/s di spinta (con DE440: 5 739 km e 5,0 m/s, § 29) |
| Equazione di Riccati (Newton–Kleinman) | scipy.linalg.solve_continuous_are | residuo 3,9·10⁻¹⁶, scarto sul guadagno 1,6·10⁻¹⁴ |
| Assegnazione dei poli | poli chiesti | scarto 1,5·10⁻⁹ |
| Momento totale corpo + ruote senza coppie esterne | conservazione | deriva 4,7·10⁻¹³ |
| B-dot | energia di rotazione per orbita | 7,3·10⁻³ → 1,1·10⁻³ → 1,3·10⁻⁵ J |
| Librazione in beccheggio ad anello aperto | n√(3K_P) | 6 333,63 s contro 6 333,51 s |
| Manovra a velocità limitata, tratto dal 10 al 90 % | 0,8 θ/ω_max = 72,000 s | 72,003 s |

I dati delle ruote e dei magnetotorquer dell'esempio del controllo in anello chiuso (RW-0.06, MT5-2) sono stati poi controllati sulle schede tecniche: vedi § 23.

## 23. Verifica indipendente del terzo giro e controlli sulle fonti (1 dic 2026)

Fatta con programmi scritti a parte, in `strumenti/validazione/`, senza riusare il codice delle pagine.

| Prova | Riferimento | Risultato |
|---|---|---|
| Missione con più sorvoli, migliore trovato per l'esempio Cassini (`sorvoli_pykep.py`) | pykep 3.1: effemeridi JPL a bassa precisione, Lambert di pykep; sorvolo con spinta risolto a parte | posizioni dei pianeti uguali entro 3·10⁻⁵ km; v∞, deviazioni, pericentri e Δv uguali a tutte le cifre mostrate; totale 5,3072716 km/s contro 5,3072716 |
| Controllo in anello chiuso, poli dell'esempio (`anello_chiuso_poli.py`) | modello linearizzato in LVLH di Wie, cap. 6, con i guadagni mostrati dalla pagina | −0,07036 ± 0,07179j, −0,07000 ± 0,07142j, −0,06964 ± 0,07106j: uguali |
| Propulsori on/off, ciclo limite senza disturbo (`ciclo_limite.py`) | simulazione con solve_ivp ed eventi, partendo sul ciclo della formula | θ_max 0,480009° contro 0,480011°, ω_c 0,0020000 °/s uguale, periodo 960,0436 s uguale. Partendo da 3° si arriva allo stesso ciclo dopo 8 197 accensioni (46 giorni): ogni accensione riduce la distanza solo del fattore 0,99782 |
| Propulsori on/off, ciclo da un lato solo con 5·10⁻³ N·m | stessa simulazione | θ_max 0,250143° contro 0,250353°, ritorno 0,215369° contro 0,215093°, periodo 14,1037 s uguale |
| Yo-yo, rilascio radiale (`yoyo_radiale.py`) | equazioni di Lagrange della rotazione del cavo integrate fino al cavo radiale; stato di partenza dalle sole conservazioni | ω finale uguale alla formula della pagina a 10 cifre in tre casi; fine dello srotolamento uguale alla formula tangenziale |
| Ruota RW-0.06 dell'esempio | scheda tecnica Rocket Lab v3.0 | ±0,06 N·m·s nominali (0,18 di picco), ±20 mN·m: come nella pagina |
| Magnetotorquer MT5-2 | tabella dei modelli ZARM Technik | 5 A·m² lineari: come nella pagina |
| Polo geomagnetico | coefficienti IGRF-14 per il 2025.0 (NOAA) | 80,79° N, 72,76° O: la pagina usa 80,8° N, 72,8° O |
| Mariner 10 a Venere | NASA, 5 768 km il 5 febbraio 1974 | come nella pagina |
| Sorvoli della Terra di NEAR, Cassini e Rosetta | Anderson e altri, 2008; Anderson, Campbell e Nieto, 2007, tabella 2 | v∞ 6,851, 16,01 e 3,863 km/s come nella pagina. Le quote 539 e 1 956 km sono quelle del 2008; la tabella del 2007 dà le quote sopra la sfera di riferimento del campo di gravità (532,485, 1 171,505, 1 954,303 km) e le eccentricità: con quelle la pagina ritrova e entro 3·10⁻⁴ (prova interna aggiunta). Per Rosetta la tabella del 2007 riporta 99,396° di deviazione ma 2 arcsin(1/e) con la sua stessa e dà 99,32° |

Ritocchi della scheda «Tempo e riferimenti»: nella sfera celeste i nomi dei punti, gli angoli e i lati del triangolo non si sovrappongono più (ogni scritta si sposta se tocca un'altra; archi e scritte si rimpiccioliscono quando l'oggetto è vicino allo zenit o al polo, e quando non c'è posto l'angolo resta solo nella tabella); sul telefono la sfera viene subito dopo i dati, il periodo sinodico in fondo. Prova interna di Orbite: 207 righe, tutte ok; zero errori JavaScript a 1440 e 390 px e in inglese.

## 24. Proprietà ottiche per materiale (11 dic 2026)

**Cosa cambia.** Prima tutto il veicolo aveva la riflettività della scheda Veicolo. Per la ISS il modello distingue ora tre classi di superfici, dai materiali del file NASA: celle solari (lato `ISS_SolarBlanket` rivolto come le celle), retro delle ali (l'altro lato) e radiatori (`ISS_Radiator`). Valori e fonti sono nel commento della tabella `OTTICA` nella pagina: celle α = ε = 0,81 con riflessione speculare (mediana dei 21 pannelli al silicio di Henninger, NASA RP-1121), retro in Kapton α 0,90 e ρs 0,10 (metadati dei satelliti Galileo, GSC Europa), radiatori in vernice Z-93P α 0,16 ed ε 0,91 con riflessione diffusa (Dever e altri, NASA TM-1998-208500). Le altre superfici tengono la ρs della scheda Veicolo con ρd = 0,1. Per la luce del Sole e l'albedo valgono i coefficienti solari, per l'infrarosso del pianeta quelli infrarossi (α = ε).

**Come si calcola.** `superfici.mjs` salva in `iss_ott.json` (1,0 MB, scaricato solo quando si sceglie la ISS) gli stessi 16 momenti di `iss_sup.json` ristretti a ogni classe, per la parte fissa, le parti mobili e le correzioni d'ombra. La pagina pesa i momenti, W = c<sub>u</sub>·T + Σ<sub>k</sub> (c<sub>k</sub> − c<sub>u</sub>)·C<sub>k</sub>, con c = (1 − ρs) su A e R₀, ρd su N₁ e Q₁, ρs su N₂ e Q₂, e poi usa le stesse formule di prima. Il peso si applica in coppie e forze della pagina Disturbi, bilancio ADCS lungo l'orbita, simulazione dell'assetto e propagatore numerico (tutti e due nel worker) ed evoluzione orbitale.

**Prova.** `strumenti/modelli/prova_ottica.mjs` rasterizza il modello intero nella posa dei giunti (768 × 768 punti per direzione) e somma la forza superficie per superficie con le proprietà della sua classe; la confronta con la somma della pagina (parti, correzioni d'ombra e pesi), con ρs = 0,3 sulle superfici senza classe, β da 0° a 74°, otto posizioni lungo il giro. La prova controlla anche che la tabella `OTTICA` della pagina sia uguale alla sua copia.

| caso | scarto peggiore pagina contro esatto | forza esatta / forza di prima |
|---|---|---|
| luce del Sole | 2,90 % (β 74°, θ 145°) | 0,895 in media (da 0,885 a 0,909) |
| luce riflessa dalla Terra (nadir) | 1,05 % | 0,999 (da 0,867 a 1,051) |
| infrarosso della Terra | 1,06 % | 0,986 (da 0,861 a 1,037) |

Nella pagina, ISS l'11 dicembre 2026 alle 12 UTC: forza di radiazione solare 0,01114 N (prima 0,01411), coppia 0,01054 N·m (prima 0,01660), forza da albedo e infrarosso 0,00505 N (prima 0,00551). Area efficace per la radiazione nell'evoluzione orbitale: 2 899 m² con l'assetto nadir (prima 3 602), 2 862 m² mediata su tutte le direzioni (prima 3 557). Propagatore numerico di 6 ore e simulazione ADCS con le classi: valori finiti, nessun errore.

**Termica.** Le proprietà α ed ε della pagina Termica sono ora valori misurati con fonte: Henninger, NASA RP-1121 (1984), per MLI (strato esterno in Kapton alluminato da 1 mil, 0,38 e 0,67), vernice bianca Z-93 (0,17 e 0,92), vernice nera Chemglaze Z306 (0,96 e 0,91), radiatore in Teflon argentato da 5 mil (0,08 e 0,81), alluminio lucidato (0,16 e 0,03) e celle al silicio (mediana, 0,81 e 0,81); celle a tripla giunzione dal foglio dati Spectrolab XTJ Prime del 28 luglio 2016 (0,88 e 0,85). Prima erano numeri tondi senza fonte (per esempio MLI 0,40 e 0,62, celle 0,91 e 0,85). Il retro delle ali si sceglie fra gli stessi rivestimenti (prima α 0,2 per l'albedo ed ε 0,88 fissi). Dalla luce diretta assorbita dalle celle si toglie la potenza elettrica che lascia l'ala, η × fattore di riempimento × perdite inerenti della pagina Potenza (0,30 × 0,85 × 0,77 = 19,6 % con i valori di partenza). Esempio, NOAA 20 con la forma di partenza: temperatura massima delle ali da 70,2 °C a 48,6 °C, 730 W medi verso i carichi. La potenza dissipata all'interno, l'area dei pannelli, i carichi e la batteria tornano ai valori del veicolo quando si sceglie un altro oggetto (prima restavano quelli dell'oggetto precedente: dopo la ISS un satellite piccolo riceveva 210 kW).


## 25. Ombre nella vista ravvicinata (11 dic 2026)

Nella vista ravvicinata il modello fa ombra su sé stesso con la luce del Sole nella sua direzione vera (raggi paralleli, come nelle tabelle delle superfici): una mappa di profondità di 2 048 × 2 048 punti adattata alla sfera che contiene il modello nella posa dei giunti (6–9 cm per punto sulla ISS). Si accende quando il modello occupa almeno il 12 % dell'altezza della vista e il Sole non è nascosto. I modelli disegnano le due facce di ogni triangolo (ali e radiatori sono un foglio solo): lo spostamento lungo la normale che evita l'autoombra è rivolto sempre verso il Sole, anche quando la faccia illuminata è il retro.

Controllo indipendente con raggi tracciati verso il Sole (`THREE.Raycaster` sul modello nella posa, ISS l'11 dicembre alle 12 e alle 12:40 UTC, campioni sul lato di ogni triangolo rivolto al Sole): i radiatori risultano in ombra per 84 campioni su 96 e 73 su 80, coperti dal segmento russo, dal traliccio e dagli altri pannelli; nella vista sono scuri negli stessi punti. In eclisse le ombre sono spente e l'immagine è identica a prima.

## 26. Prove nel browser nel flusso di GitHub (11 dic 2026)

Il flusso **Verifica dei modelli** apre il sito in Chromium a ogni modifica e ogni lunedì, con la rete esterna bloccata
(`prova_sito`, `prova_elementi`, `prova_forme`, `prova_migliorie`, `prova_disturbi`). Prima queste prove si lanciavano solo a mano
e annotavano gli errori della pagina senza fallire. Ora ogni prova fallisce anche per:

- un'eccezione JavaScript o un errore in console (tranne il caricamento di CelesTrak, che le prove bloccano apposta);
- un file del sito che risponde con un errore HTTP o non arriva;
- in `prova_elementi`, un elemento mostrato che si scosta dal calcolo con python-sgp4 di più di una unità dell'ultima cifra
  (osculanti e medi SGP4, ISS, GOES 16 e POLAR: oggi lo scarto più grande è 0,5 unità, cioè l'arrotondamento);
- in `prova_sito`, una richiesta a un sito esterno, un dato dell'avvio che manca nella copia locale, la pagina che scorre di lato.

Dal 22 dicembre 2026 c'è anche `prova_laboratorio`: apre ogni scheda delle sei pagine del Laboratorio sul computer e sul telefono e
fallisce se la vista non resta in cima mentre si scorrono i dati, se un comando è più basso di 44 px o se Cielo e Laboratorio non hanno
lo stesso stile. `prova_sito` controlla che il satellite dell'ingresso sia alla luce del Sole, con SGP4 di Python e un'ombra cilindrica
ricalcolati a parte, ogni 10 minuti per 24 ore.

Dal 22 dicembre 2026 `prova_tasti` preme uno per uno i tasti della scheda di un satellite e quelli del Laboratorio, con il dito e con il
mouse, su quattro telefoni e sul computer. Fallisce se mentre premi non è acceso quel tasto e solo quello, se il tocco arriva a un altro,
se dopo il tocco qualcosa si sposta di più di 1 px, se è accesa una vista diversa da quella in cui è la camera, o se un tasto diverso da
«Laboratorio» porta fuori dal Cielo. Ha trovato due difetti, corretti lo stesso giorno: la conferma di «Link» mandava a capo la riga e
spostava la scheda di 44 px per due secondi, e nel Laboratorio il filo che segnala altre schede le spostava di 2 px. Preme i tasti
anche a 1,5 px da ogni bordo: mentre premi il tasto si stringe del 5 %, ma la zona che risponde deve restare quella intera.

Errore trovato al primo giro: dopo la prima visita, senza rete mancavano il catalogo storico (`data/gcat.json`) e l'elenco
dei modelli 3D (`modelli/indice.json`). Il service worker li copiava solo quando la pagina li chiedeva di nuovo, cioè alla
seconda apertura con la rete. Ora si copiano all'installazione insieme agli altri dati che cambiano (prima la rete, la copia
se la rete manca).

## 27. Rotazione della Terra con UT1 − UTC e moto del polo (11 dic 2026)

La Terra della pagina girava con il tempo siderale di UTC e il polo fermo. Ora usa i parametri di orientamento dell'IERS, in
`data/eop.json` (un valore al giorno dal 1° gennaio 1962, poi la previsione del Bollettino A per un anno). Il flusso di pubblicazione lo
riscrive ogni giorno con `strumenti/aggiorna_eop.py`:

- fino a poche settimane fa la serie di riferimento EOP 20 C04 (Osservatorio di Parigi), dopo il Bollettino A (USNO, `finals2000A`).
  Le colonne del Bollettino B dei file `finals` non si usano: per gli anni '70 sono la vecchia serie del BIH, con il polo anche 30 mas
  lontano dalla C04;
- prima di scrivere controlla |UT1 − UTC| < 0,95 s dal 1972, |x|, |y| < 1,5″, UT1 − TAI che non salta più di 5 ms in un giorno e
  nessun giorno mancante; se un controllo non passa, il file resta com'era.

Nella pagina e nel motore: UT1 − TAI interpolato con Lagrange a 4 punti (non salta con i secondi intercalari), polo
r(ITRS) = R1(−y<sub>p</sub>) R2(−x<sub>p</sub>) R3(s′) r(TIRS) come in ERFA `pom00`, s′ = −47 µas · T. Prima del 1962 restano UT1 = UTC e
polo fermo; dopo l'ultimo giorno del file restano gli ultimi valori. Il tempo siderale di UT1 entra in posizione a terra, traccia,
passaggi, campo magnetico, densità, mappa 2D, lanci, rotazione della Terra disegnata e propagatore; il moto del polo in latitudine,
longitudine, angoli di vista dalle stazioni, propagatore e passaggio fra ITRF e J2000 dei messaggi CCSDS.

**Correzione trovata durante il lavoro.** Astronomy Engine calcola TT dal tempo civile con una formula di ΔT estrapolata
(Espenak e Meeus): 75,05 s nel 2026, mentre TT − UTC vero è 69,184 s. Sole, Luna, pianeti e precessione–nutazione erano presi
5,9 s avanti. Ora la pagina gli passa TT − UTC esatto (32,184 s + TAI − UTC, la stessa tabella di ERFA `eraDat`, anche per gli
anni '60); prima del 1960 resta la formula.

**Confronti** (`strumenti/validazione/rif_rotazione_terra.py` e `prova_motore.js`, sezione 7; `prova_elementi.py` nel browser):

| Cosa | Riferimento | Scarto |
|---|---|---|
| TT − UTC il 1° gennaio 2026 e il 27 agosto 1962 | 69,184 s e 32,184 + 2,1131796 s (eraDat) | 6·10⁻⁸ s |
| UT1 − UTC e polo interpolati, 9 istanti dal 1962 al 2023 (anche attorno ai secondi intercalari del 1972 e del 2016) | calcolo a parte in Python | 7·10⁻⁹ µs, 9·10⁻⁹ µas |
| Rotazione dovuta ai soli parametri (fino a 9,6″) | ERFA `c2t06a` con e senza parametri | 0,013 mas |
| Matrice intera dagli assi J2000 all'ITRS | ERFA `c2t06a` (IAU 2006/2000A) | 0,13 mas (82 mas fino al 22 dicembre 2026, vedi la sezione 37) |
| Tempo siderale e posizione ITRS nella pagina, 8 istanti dal 1961 a oltre la fine del file | GMST 1982 e polo calcolati da capo | 2,3·10⁻⁶″, 0,08 mm |
| Latitudine, longitudine e quota della pagina Stato (ISS, GOES 16, POLAR) | python-sgp4 + rotazione qui sopra + WGS 84 | entro l'ultima cifra mostrata |

L'effetto dei parametri su un punto a 6 800 km dal centro va da 22 a 293 m negli istanti provati; su un'orbita bassa propagata per un
giorno sposta la posizione da 2,3 a 3,1 m (GPS in due giorni 0,2 m, geostazionaria in tre 5 mm). Il riferimento del propagatore ora usa gli stessi dati, così i
confronti della sezione 6 restano alla pari: con i parametri nel riferimento e non nel motore, lo scarto saliva fino a 2,8 m.

Il limite rimasto, i soli 5 termini di nutazione di Astronomy Engine (fino a 0,08″, circa 2,5 m sulla superficie), è tolto dal 23 dicembre 2026: sezione 37.

## 28. Asteroidi nella missione con più sorvoli (19 dic 2026)

Nella «Missione con più sorvoli» un asteroide può essere partenza, sorvolo o arrivo. Le posizioni sono di JPL Horizons, preparate da
`strumenti/aggiorna_asteroidi.py` (vedi il LEGGIMI) come polinomi di Chebyshev di grado 14 a tratti, dal 1950 al 2100.

**Adattamento.** Ogni tratto si adatta ai minimi quadrati su campioni giornalieri (almeno 60 per tratto) e si controlla su una griglia
sfalsata ogni 3,7 giorni; se sbaglia più di 0,1 km si divide a metà. Ai tratti corti si danno campioni più fitti, chiesti tutti insieme
con un elenco di istanti (Horizons ne accetta fino a 10 000 per richiesta; prima, una richiesta per tratto: Phaethon chiedeva 15 minuti,
ora uno). La verifica finale usa una terza griglia, ogni 9,1 giorni più 24 istanti in ogni tratto sotto i 64 giorni, mai usata per adattare.
Il passaggio da Horizons a istanti chiesti per elenco è stato controllato: stessi vettori, al millimetro, degli istanti chiesti con passo fisso.

| Asteroidi (elenco di partenza, 30) | Tratti | Errore massimo di verifica |
|---|---|---|
| Fascia principale e troiani (Ceres, Vesta, 143506, Gaspra, Ida, Eurybates…) | 428 | 0,083 km, 0,63 mm/s |
| Eros, Torifune, Kamoʻoalewa | 433–659 | 0,088–0,096 km |
| Vicini alla Terra (Toutatis, Itokawa, Ryugu, Didymos, Bennu, 1998 KY26) | 508–626 | 0,083–0,100 km |
| Apophis (passaggio a 38 000 km dalla Terra nel 2029: tratti fino a 3 ore) | 687 | 0,089 km, 5,5 mm/s |
| Phaethon (perielio a 0,14 UA) | 1 359 | 0,0997 km, 10 mm/s |

Prova sintetica senza rete (`--prova`): un'orbita di Kepler con l'oscillazione del Sole (0,009 km) e un passaggio ravvicinato che cambia
la velocità di 0,5 km/s in circa un'ora (0,045 km, tratti fino a 6 ore).

**Tempo.** La pagina conta in UTC, Horizons in TDB: TDB = UTC + (TT − UTC) + (TDB − TT), con TT − UTC dai secondi intercalari, dal 1960
al 1972 dalla tabella di TAI − UTC dell'IERS (gli stessi valori di ERFA `eraDat` per il 1° gennaio 1961 e 1965 e il 1° febbraio 1968) e
prima del 1960 da ΔT di Espenak e Meeus; TDB − TT con la formula a due termini dell'Astronomical Almanac. Confronto con Horizons
chiesto in UT: dal 1962 in poi TT − UTC coincide (35,724 s il 1° gennaio 1965, 69,186 s con TDB − TT nel 2032). Prima del 1962
Horizons usa un UT1 storico che si scosta dalle tabelle di ΔT fino a 0,64 s (1955–1956), cioè fino a circa 10 km sulla posizione di
un asteroide della fascia principale: è scritto fra i limiti della pagina. (Superato il 19 dic 2026: ora la pagina converte come Horizons,
con lo stesso ΔT prima del 1962 e TDB − TT a 7 termini; vedi § 29.)

**Confronti nella pagina** (`selfTest`, anche nel flusso Verifica con `strumenti/prove/prova_asteroidi.py`):

| Cosa | Riferimento | Scarto |
|---|---|---|
| Campioni di Horizons scritti nei file di 143506, Gaspra e Ida | Horizons | 0,069 km |
| 143506 il 13 aprile 2032 alle 05:30 UTC (data in UTC, conversione della pagina) | Horizons, ore UT | 0,022 km, 0,15 mm/s |
| 143506 il 1° gennaio 1965 alle 00:00 UTC (tabella di TAI − UTC) | Horizons, ore UT | 0,036 km |
| Galileo, Terra–Gaspra–Terra–Ida con le ore dei massimi avvicinamenti (traiettoria della sonda −77 in Horizons): v∞ a Gaspra | velocità relativa di Galileo e Gaspra, 7,989 km/s | 7,991 km/s |
| Stesso caso: spinta chiesta a Gaspra | sorvolo senza spinta | 0,020 km/s |
| Stesso caso: v∞ a Ida | velocità relativa di Galileo e Ida, 12,383 km/s | 12,381 km/s |
| Stesso caso: quota al secondo passaggio dalla Terra | 302 km nella traiettoria JPL | 232 km (effemeridi di Standish per la Terra; con DE440 229 km, § 29) |

Lucy fra i troiani (dal secondo passaggio dalla Terra a Orus, traiettoria prevista di Horizons): le velocità d'arrivo della pagina
tornano con quelle relative di Horizons entro 0,003 km/s a Donaldjohanson, Polymele e Leucus e entro 0,012 km/s a Orus; a Eurybates
v∞⁺ coincide (5,791 km/s) mentre v∞⁻ è 5,664 km/s: fra Donaldjohanson e Eurybates la sonda accende il motore, e il modello mette
quella spinta nel sorvolo. Per questo l'esempio dice che le spinte chieste (da 0,06 a 0,26 km/s) comprendono le manovre fra gli incontri.

**Sorvolo di un asteroide.** Senza massa (JPL non la dà per 20 dei 30 asteroidi) Δv = |v∞⁺ − v∞⁻|. Con la massa: sorvolo con spinta al
pericentro se r<sub>p</sub> resta sopra il minimo (0,1 raggi di quota); altrimenti la gravità gira v∞ di δ<sub>g</sub> = 2 arcsin(1/(1 + r<sub>min</sub> v<sub>min</sub>²/μ))
alla velocità più bassa delle due e il motore fa il resto, prima o dopo il passaggio. È una manovra che si può volare, quindi la spinta
minima vera non è più grande. Prove: Δv = √31 km/s per 5 → 6 km/s e δ = 60°; Cerere a 100 km di quota e 5 km/s gira v∞ di 0,5017°; nessuna
spinta per metà di quella svolta; Δv continuo dove la gravità smette di bastare.

## 29. Pianeti con le effemeridi JPL DE440 (19 dic 2026)

In «Tra pianeti», nel «Sorvolo di un pianeta» con la data e nella «Missione con più sorvoli» posizioni e velocità dei pianeti venivano
dagli elementi kepleriani approssimati di Standish (tabella 1, 1800–2050, qualche primo d'arco; per la Terra il baricentro Terra–Luna).
Ora vengono da JPL DE440 (Park e altri 2021, AJ 161, 105), preparate da `strumenti/aggiorna_pianeti.py` come polinomi di Chebyshev a
tratti: un file per pianeta ogni 50 anni dal 1800 al 2200 (`data/pianeti/`, 64 file, 7,3 MB; la pagina scarica solo quelli che servono,
da 28 a 131 kB compressi l'uno). Gli elementi di Standish restano per il semiasse medio (sfera d'influenza) e per le orbite disegnate.

**Punti.** DE440 dà il centro di Mercurio, Venere e Terra e il baricentro dei sistemi di Marte, Giove, Saturno, Urano e Nettuno. Distanza
baricentro–centro misurata con Horizons (2020–2026): Marte meno di 1 m, Giove fino a 220 km (2,33 m/s), Saturno 312 km (1,43 m/s), Urano
45 km, Nettuno 74 km. La Terra di Standish era il baricentro Terra–Luna, fino a 4 941 km e 13,4 m/s dal centro della Terra.

**DE440 e Horizons.** Horizons usa DE441: a 10 epoche dal 1800 al 2200, in TDB, i pianeti coincidono con DE440 entro 1 cm e la Terra
entro 0,49 m (1800); velocità entro 0,001 mm/s.

**Adattamento.** Tratti uniformi allineati all'inizio di DE440 (JD 2287184,5): 32 giorni per Mercurio e Terra, 128 per gli altri; grado da
22 a 24. Minimi quadrati sui 3(N + 1) nodi di Chebyshev di ogni tratto; coefficienti interi in unità di 10⁻⁴ km. I tempi vanno a jplephem in
due parti (`compute_and_differentiate(jd, jd2)`): un giorno giuliano in un solo numero si arrotonda a circa 40 µs, cioè fino a 2 m per
Mercurio. Ogni file copre il suo mezzo secolo con 2 giorni di margine per parte. Verifica: 40 istanti sfalsati e i due estremi di ogni
tratto, mai usati per adattare; tolleranza 10 m.

| Pianeta | Tratto, grado | Verifica scritta nei file | `--verifica`: 3 200 istanti nuovi contro DE440 | `--horizons 80` (DE441, TDB) |
|---|---|---|---|---|
| Mercurio | 32 d, 22 | 1,59 m, 0,50 mm/s | 1,5 m | 0,9 m |
| Venere | 128 d, 24 | 6,21 m, 0,24 mm/s | 4,9–5,3 m | 3,0 m |
| Terra | 32 d, 23 | 4,86 m, 1,24 mm/s | 4,2–5,0 m | 4,4 m |
| Marte | 128 d, 23 | 3,67 m, 0,17 mm/s | 3,7 m | 2,9 m |
| Giove | 128 d, 22 | 5,12 m, 0,21 mm/s | 5,0 m | 4,5 m |
| Saturno | 128 d, 22 | 5,16 m, 0,21 mm/s | 5,0 m | 4,8 m |
| Urano | 128 d, 22 | 5,16 m, 0,21 mm/s | 5,1–5,2 m | 4,2 m |
| Nettuno | 128 d, 22 | 5,15 m, 0,21 mm/s | 5,1 m | 4,4 m |

Con Horizons le velocità coincidono entro 0,12 mm/s. Prova senza rete (`--prova`): un'orbita di Kepler con l'oscillazione della Luna,
adattata e controllata come i file veri (1,1·10⁻⁶ km, 1,3·10⁻⁴ mm/s), e il controllo di tutti i file pubblicati (indice, campioni,
continuità ai confini fra i file). Nel flusso Verifica girano a ogni modifica `--prova` e `--verifica` contro DE440 scaricato da JPL
(istanti nuovi a ogni giro).

**Tempo.** La pagina conta in UTC, JPL in TDB. La pagina converte come Horizons (manuale di Horizons, «Time scales»): dal 1962
TDB − UTC = (TAI − UTC) + 32,184 s + (TDB − TT); prima «UT» è UT1 e TDB − UT1 = ΔT dalla curva di Stephenson, Morrison e Hohenkerk
(2016) con l'aggiunta del 2020 (Morrison e altri 2021), senza il termine periodico TDB − TT.
- ΔT: chiesto a Horizons ogni 5 giorni e al 1° gennaio di ogni anno dal 1800 al 1962 (`--delta-t`). È una curva a pezzi cubici con i nodi
  al 1° gennaio del 1800, 1810, …, 1850, 1855, …, 1950, 1953, 1956 e 1959, con salti di circa 1 ms in alcuni nodi; la pagina ha gli stessi
  29 pezzi, a 0,96 µs al massimo dai valori di Horizons. Prima la pagina usava ΔT di Espenak e Meeus, fino a 0,64 s diverso (§ 28).
- Passaggio: Horizons conta in UT1 fino al 19 gennaio 1962 alle 12 h (JD 2437684,0); dalle 12 alle 24 tiene TAI − UTC al valore delle
  0 h del 20, il primo giorno della sua tabella, e la pagina fa lo stesso.
- TDB − TT: serie a 7 termini della USNO Circular 179 (eq. 2.6), entro 8 µs da Horizons dal 1962 al 2030 (la formula a 2 termini usata
  prima per gli asteroidi: 35 µs). 8 µs per i 59 km/s di Mercurio fanno 0,5 m.
- Dopo l'ultimo secondo intercalare (37 s dal 2017) la differenza resta costante, come in Horizons.

**Confronti nella pagina** (`selfTestPl` in `selfTest`; nel flusso Verifica con `strumenti/prove/prova_asteroidi.py`):

| Cosa | Riferimento | Scarto |
|---|---|---|
| TDB − UT1 a 6 istanti dal 1800 al 1962 | Horizons, «TDB-UT» | 1,0 µs al massimo |
| TDB − UTC a 7 istanti dal 1962 al 2200, compreso il 19 gennaio 1962 alle 18 h | Horizons, «TDB-UT» | 2,7 µs al massimo |
| Campioni di DE440 scritti in 18 file | DE440 | 4,4 m al massimo |
| 11 posizioni a ore UT dal 1805 al 2200, almeno una per pianeta | Horizons, ore UT | 2,3 m al massimo (Marte, 30 dicembre 2200), velocità 0,025 mm/s |
| Terra il 1° gennaio 2000 dal file del 1950 e da quello del 2000 | stessa DE440 | sotto 1 mm |

**Esempi rimisurati con DE440** (prima con Standish → ora):

| Caso | Riferimento | Prima → ora |
|---|---|---|
| Mars Express 2003, minimo del porkchop (finestre dell'esempio) | — | 5,6696 → 5,6675 km/s (partenza 6 giugno 08:17, arrivo 27 dicembre 17:04 UTC) |
| GTOP Cassini1, vettore pubblicato con le effemeridi della pagina | 4,9307 km/s con quelle di GTOP | 6,74 → 6,69 km/s (5,86 più 0,83 di penalità; Δθ Venere–Venere 359,98°); GTOP si scosta da DE440 di 0,47–0,48° sulla longitudine della Terra e 0,77–0,78° su quella di Venere |
| Ricerca nelle finestre di Cassini1 | — | 5,307 → 5,304 km/s |
| Mariner 10, quota a Venere | NASA: 5 768 km | 5 741 → 5 739 km, spinta 5,0 m/s |
| Galileo, Terra–Gaspra–Terra–Ida: v∞ a Gaspra, spinta a Gaspra, v∞ a Ida | traiettoria JPL: 7,989 e 12,383 km/s | 7,991, 0,020 e 12,381 km/s, invariati |
| Galileo: quota al secondo passaggio dalla Terra | traiettoria JPL: 302 km | 232 → 229 km |
| Lucy: v∞ d'arrivo a Donaldjohanson | Horizons: 13,3946 km/s | 13,3955 km/s |
| Rosetta alla Terra, 4 marzo 2005, 00:00 UTC: velocità e distanza della Terra (`prova_pianeti.py`) | Horizons: 30,037949 km/s, 0,991585 UA | 30,0379 km/s, 0,9916 UA (le cifre che la pagina mostra) |

`strumenti/prove/prova_pianeti.py` apre la pagina come una persona (indirizzo con i dati): Mars Express in italiano e in inglese (scarica
solo `earth_2000` e `mars_2000`), il sorvolo di Rosetta con la data, date fuori dal 1800–2200 (messaggio, campi segnati, nessun file
scaricato) e un file che non arriva (risposta 404 simulata: messaggio, nessun errore JavaScript).

## 30. Sonde del passato attorno al corpo che le tiene in orbita (22 dic 2026)

Cambiando data, alcune sonde comparivano in orbita attorno al corpo sbagliato: Clementine, Ouna e CAPSTONE attorno alla Terra anche
quando giravano attorno alla Luna; Mangalyaan e le due STEREO attorno al Sole prima di lasciare la Terra; Cassini, Galileo, Akatsuki, Mangalyaan
e MAVEN attorno al Sole dopo l'arrivo al loro pianeta. Ora il percorso (`data/traiettorie`) continua attorno al corpo che tiene la sonda, fino alla
fine della missione. Dove i file non arrivano vale il modello di `data/probes.json`, che ha lo stesso corpo.

**Percorsi contro JPL Horizons**, 9 000 minuti interi a caso per fase, mai usati per scegliere i punti (la pagina dichiara uno scarto sotto
1 km o un decimillesimo della distanza dal corpo):

| Sonda, corpo, periodo | Giri | Scarto mediano | 99 su 100 sotto | Peggiore, rispetto al limite |
|---|---|---|---|---|
| Cassini, Saturno, 1 lug 2004 – 15 set 2017 | 293 | 35 km | 244 km | 0,80 |
| Galileo, Giove, 8 dic 1995 – 21 set 2003 | 35 | 173 km | 1 599 km | 0,82 |
| Akatsuki, Venere, 7 dic 2015 – 31 mag 2024 | 282 | 6,3 km | 24,7 km | 0,81 |
| Mangalyaan, Marte, 24 set 2014 – 2 ott 2022 | 1 065 | 1,2 km | 4,9 km | 0,82 |
| Mangalyaan, Terra, 5 nov – 1 dic 2013 | 19 | 2,0 km | 12,7 km | 0,83 |
| CAPSTONE, Luna, 11 nov 2022 – 14 ago 2026 | 201 | 1,0 km | 2,5 km | 0,84 |
| SLIM, Luna, 23 dic 2023 – 19 gen 2024 | 124 | 0,3 km | 2,1 km | 0,78 |
| Clementine, Luna, 19 feb – 3 mag 1994 | 348 | 0,3 km | 0,7 km | 0,77 |
| Ouna, satellite di Kaguya, Luna, 12 ott 2007 – 29 giu 2009 | 5 852 | 0,2 km | 0,8 km | 0,91 |
| STEREO-A, Terra, 26 ott – 24 dic 2006 | 5 | 11,5 km | 47 km | 0,75 |
| STEREO-B, Terra, 26 ott 2006 – 4 feb 2007 | 5 | 16,6 km | 63 km | 0,75 |

I campioni seguono l'orbita (un centinaio a giro, chiesti a Horizons uno per uno) e gli intervalli si dimezzano finché la cubica fra k − 1 e k + 2
azzecca i due campioni in mezzo e lo spostamento fra due campioni torna con le loro velocità. Il secondo controllo serve dove Horizons unisce due
archi di dati e la posizione salta (Mangalyaan: 16 km in un minuto il 21 settembre 2020): senza, 12 istanti su 45 000 erano fuori dal limite, fino al
doppio.

**MAVEN**: 25 000 giri attorno a Marte, troppi per un file del percorso. In `data/probes.json` ha elementi medi a pezzi (177 pezzi, uno nuovo quando
l'orbita cambia; precessione lineare di nodo e pericentro). In 36 000 istanti a caso dal 2014 al 2026: scarto mediano 22 km, sotto 160 km in 99 su 100,
al massimo 323 km. Solo durante le accensioni di settembre e ottobre 2014 sale, per qualche ora, fino a 12 000 km. La scheda della sonda lo dice.

**SLIM**: i dati di Horizons (−240) hanno due difetti. Dalle 23:50 UTC del 25 dicembre 2023 alle 00:00 del 9 gennaio 2024 la posizione è rispetto alla
Terra ma dichiarata rispetto alla Luna (lo dicono anche le note di Horizons): tolto lo stato della Luna l'orbita continua quella di mezz'ora prima
(semiasse 4 042 km contro 4 044, stesso piano entro 0,1°). In sei finestre di pochi minuti la sonda esce dall'orbita e ci rientra, fino a 915 000 km di
distanza: righe tolte. Le accensioni che si leggono nei dati corretti cadono dove le dà la JAXA: ingresso in orbita lunare il 25 dicembre alle 07:51 UTC
(16:51 in Giappone, comunicato del 25 dicembre 2023), orbita di 600 km il 14 gennaio alle 08:32 (comunicato del 15 gennaio 2024).

**Fine delle missioni**: Cassini fino all'ultimo segnale (15 settembre 2017, 10:32 UTC), Galileo fino all'ingresso nell'atmosfera di Giove (21 settembre 2003,
18:57 UTC), SLIM fino all'allunaggio. Dopo quegli istanti le posizioni di Horizons non sono un moto reale.

Prove: sezione 12 di `prova_traiettorie.py` (ogni file del sito ha la fase attorno al corpo giusto; accensioni e salti finti), sezione 5 di
`prova_sonde.py`, blocco 10 di `prova_migliorie.py` (corpo e distanza mostrati nella scheda contro quelli di Horizons).

## 31. Satelliti spenti, masse e ricerca (23 dic 2026)

Circa 3 500 satelliti ancora in orbita non sono nell'elenco dei satelliti attivi di CelesTrak: la pagina li metteva sulla loro orbita (quota e
inclinazione del catalogo) ma in un punto qualsiasi, e lo mostrava come vero. Ora:

- quelli con elementi pubblici li prendono da `data/spenti.json` (CelesTrak) e si muovono con SGP4 come gli altri: posizione uguale a quella di python-sgp4
  entro 10 m, in ogni giro di `prova_satelliti.py`;
- per gli altri, e per ogni satellite a più di 365 giorni dall'epoca dei suoi elementi, la pagina dichiara la posizione indicativa: intervalli di quota e
  velocità dall'orbita del catalogo, niente latitudine, longitudine, illuminazione e passaggi, punto più scuro nel Cielo.

**Masse e misure** di satelliti e sonde vengono dal GCAT di J. McDowell (prima erano una stima per categoria: 250 kg per Fermi, che ne pesa 4 303, e 1 000 kg
per ogni sonda). Un satellite spento, o alto più di 2 000 km, conta con la massa a vuoto: il propellente è stato usato quasi tutto. Il modello resta un parallelepipedo con
due ali piane; la larghezza delle ali non è nel GCAT ed è stimata (un terzo della lunghezza). Le sonde senza ali solari (Voyager, Cassini, New Horizons e le
altre con un generatore a radioisotopi o con le celle sul corpo) non le hanno più.

**Quota**: una sola in tutta la pagina, quella sull'ellissoide WGS-84. Prima le pagine Disturbi e Veicolo la misuravano dal raggio equatoriale: per la ISS a
51,6° di latitudine 13 km in meno.

**Ricerca**: 38 parole di prova in italiano e in inglese (nomi, soprannomi, trattini, numeri romani, NORAD, COSPAR), ognuna con l'oggetto giusto al primo posto.

Prove: `prova_satelliti.py` nel browser, `prova_gcat.py` e `prova_spenti.py` senza rete.

## 32. Il passato: orbite di allora, attività solare, campo magnetico, Artemis II (23 dic 2026)

Gli elementi orbitali pubblicati oggi descrivono i giorni vicini. Portando la data indietro la pagina continuava a usarli, e il satellite si vedeva sull'orbita
giusta ma in un punto a caso. Quanto a lungo valgono si misura con le serie di elementi di Mir e di Hubble, propagando ogni gruppo oltre i suoi giorni e
confrontandolo con quello buono (scarto mediano, in km):

| Giorni | 3 | 7 | 14 | 30 | 45 | 60 | 90 | 180 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mir, 350–400 km | meno di 1 | 60 | 459 | 2 834 | 5 953 | 7 588 | 9 588 | 9 522 |
| Hubble, 540–610 km | meno di 1 | meno di 1 | 10 | 131 | 281 | 563 | 1 532 | 7 152 |

Verso i 9 000 km il satellite può essere ovunque lungo l'orbita. Per questo la pagina ora dichiara indicativa la posizione oltre 45 giorni dagli elementi per
chi ha il perigeo sotto i 500 km, 90 sotto i 700, 180 sotto i 1 000 e 365 più in alto (prima: 365 per tutti).

**Satelliti con le orbite di allora.** JPL Horizons conserva le posizioni di 105 satelliti spesso per tutta la loro vita, ricavate dai TLE pubblicati
giorno per giorno. `strumenti/aggiorna_storici.py` le riporta in elementi per SGP4: campioni ogni 0,72 giri (ogni 4 ore per chi impiega più di 30 ore a fare un giro), terna TEME (precessione IAU 1976, nutazione IAU
1980), minimi quadrati su tratti lunghi finché ogni campione resta entro 8 km o mezzo millesimo della distanza. Scarti da Horizons in circa 6 000 istanti a
caso per satellite, che non sono serviti a trovare gli elementi:

| Satellite | Periodo | Gruppi | Mediana | 99 su 100 |
| --- | --- | --- | --- | --- |
| ISS | nov 1998 – dic 2026 | 1 422 | 1,7 km | 7,4 km |
| Mir | feb 1986 – mar 2001 | 1 358 | 1,8 km | 8,0 km |
| Hubble | apr 1990 – dic 2026 | 430 | 2,2 km | 6,7 km |
| Tiangong-1 | set 2011 – apr 2018 | 362 | 1,9 km | 7,6 km |
| Tiangong | apr 2021 – dic 2026 | 403 | 1,6 km | 7,5 km |
| LAGEOS-1 | giu 1976 – dic 2026 | 408 | 1,0 km | 4,5 km |
| LCS-1 | mag 1965 – dic 2026 | 408 | 1,7 km | 6,5 km |
| Terra | dic 1999 – dic 2026 | 327 | 1,2 km | 6,5 km |
| Aqua | mag 2002 – dic 2026 | 352 | 1,2 km | 6,6 km |
| Aura | lug 2004 – dic 2026 | 311 | 1,2 km | 6,6 km |
| NuSTAR | giu 2012 – dic 2026 | 205 | 2,3 km | 7,0 km |
| SMAP | gen 2015 – dic 2026 | 139 | 1,3 km | 5,7 km |
| NISAR | lug 2025 – dic 2026 | 17 | 1,2 km | 4,6 km |
| Jason-3 | gen 2016 – dic 2026 | 108 | 1,9 km | 6,7 km |
| GOES-1 | mar 1978 – dic 2026 | 606 | 5,5 km | 30 km |
| GOES-16 | dic 2016 – dic 2026 | 223 | 8,1 km | 27 km |
| GPS (NAVSTAR 68) | mag 2013 – dic 2026 | 70 | 3,5 km | 12,2 km |
| Chandra | ago 1999 – dic 2026 | 3 946 | 11,4 km | 42 km |
| XMM-Newton | dic 1999 – dic 2026 | 2 842 | 8,8 km | 40 km |
| INTEGRAL | ott 2002 – dic 2026 | 3 299 | 11,1 km | 56 km |
| MMS-3 | mar 2015 – dic 2026 | 1 880 | 12,2 km | 72 km |
| altri 84 satelliti | dal 1965 a oggi | | da 0,9 a 16 km, in genere 6 | da 4 a 103 km, in genere 25 |

I massimi, da decine di km a qualche migliaio, cadono dove Horizons passa da un TLE al successivo e i due non vanno d'accordo. Dove cinque campioni di fila non stanno
su nessuna orbita il file dichiara un buco e la pagina la posizione indicativa: per Mir sono 58 giorni, quasi tutti fra giugno e agosto 1986. Questi elementi non
sono i TLE originali e la pagina lo scrive.

**Sonde attorno alla Luna e ai pianeti.** `strumenti/aggiorna_orbiter.py` riassume gli anni passati in orbita in elementi medi a pezzi (semiasse, eccentricità e
inclinazione costanti, nodo e pericentro lineari, argomento di latitudine quadratico), ogni campione entro il 2 % della distanza dal centro del corpo:

| Sonda | Attorno a | Periodo | Pezzi | Mediana | 99 su 100 |
| --- | --- | --- | --- | --- | --- |
| MRO | Marte | mar 2006 – dic 2026 | 179 | 12 km | 160 km |
| Mars Odyssey | Marte | ott 2001 – dic 2026 | 142 | 16 km | 65 km |
| Mars Express | Marte | gen 2004 – dic 2026 | 172 | 11 km | 75 km |
| Trace Gas Orbiter | Marte | ott 2016 – dic 2026 | 141 | 12 km | 375 km |
| Hope | Marte | feb 2021 – dic 2026 | 18 | 35 km | 335 km |
| LRO | Luna | giu 2009 – dic 2026 | 690 | 14 km | 35 km |
| Chandrayaan-2 | Luna | ago 2019 – dic 2026 | 291 | 14 km | 35 km |
| Danuri | Luna | dic 2022 – dic 2026 | 129 | 15 km | 35 km |
| GRAIL A | Luna | feb 2012 – dic 2012 | 40 | 14 km | 35 km |
| GRAIL B | Luna | feb 2012 – dic 2012 | 39 | 14 km | 35 km |
| LADEE | Luna | ott 2013 – apr 2014 | 38 | 9 km | 35 km |
| Lunar Prospector | Luna | gen 1998 – gen 1998 | 3 | 5 km | 20 km |
| ARTEMIS P1 | Luna | giu 2011 – dic 2026 | 1 193 | 154 km | 735 km |
| ARTEMIS P2 | Luna | lug 2011 – dic 2026 | 1 548 | 264 km | 1 110 km |
| Venus Express | Venere | apr 2006 – nov 2014 | 63 | 56 km | 955 km |
| MESSENGER | Mercurio | mar 2011 – apr 2015 | 51 | 25 km | 110 km |

Il grosso dello scarto sono le oscillazioni di breve periodo dovute allo schiacciamento (circa 9 km per un'orbita bassa di Marte) e, alla Luna, le
concentrazioni di massa: gli elementi medi non le contengono. Prima, per queste date, valeva l'orbita di oggi portata indietro, e il punto era a caso.
**Juno** ha invece il percorso intero, come Cassini e Galileo: 4 830 punti attorno a Giove dal 5 luglio 2016 al settembre 2028 (dopo oggi sono previsioni),
entro un decimillesimo della distanza.

**Attività solare.** F10.7 e Ap misurati dal 1° ottobre 1957 (15 432 giorni in `data/meteo_passato.json`) invece di un valore medio. La differenza conta: con gli
indici veri, il 13 marzo 1989 (Ap 246, F10.7 240) l'aria a 400 km è molto più densa che in un giorno medio.

**Campo magnetico.** I coefficienti IGRF-14 di ogni quinquennio dal 1900, interpolati, uguali alla libreria ppigrf entro 1 parte su 100 000. Prima il campo del
passato si ricavava dalla variazione di oggi estesa all'indietro: nel 1961 sbagliava del 5 % (errore quadratico medio).

**Artemis II.** Percorso vero da Horizons (−1024), dalla separazione dallo stadio superiore al rientro: il 6 aprile 2026 alle 23:01 UTC la pagina dà 8 282 km dal
centro della Luna e 413 132 dal centro della Terra; JPL scrive 8 282 e, alle 23:05, il massimo di 413 146.

Prove: `prova_passato.py` nel browser (dieci posizioni di satelliti e otto di sonde scritte nella prova, prese da Horizons), `aggiorna_storici.py --prova` e
`aggiorna_orbiter.py --prova` senza rete.

## 33. Stasera sopra di te: i passaggi visibili a occhio nudo (23 dic 2026)

`stasera.html` calcola nel browser i passaggi con SGP4, il Sole e la Luna con Astronomy Engine, l'ombra della Terra come cono di piena luce e penombra
sull'ellissoide WGS-84. Un satellite si vede quando sta sopra 10°, è illuminato e il Sole è almeno 6° sotto l'orizzonte.

`prova_stasera.py` rifà tutto da capo in Python, senza una riga in comune con la pagina (python-sgp4, Sole con le formule di Meeus, cono d'ombra calcolato
sui raggi), per ogni satellite dell'elenco e da quattro luoghi, emisfero sud e notte polare compresi. In una notte di dicembre 32 passaggi: nessuno manca,
nessuno è in più.

| | Scarto massimo |
| --- | --- |
| Orari di inizio, massimo e fine | 0,6 s |
| Direzione e altezza | meno di 0,001° |
| Magnitudine | 0,04 |
| Inizio e fine del buio (Sole a −6°) | 0,007° sull'altezza del Sole |
| Posto delle stelle sulla mappa (Sirio, Polare) | 0,002° |
| Stesso passaggio nella scheda Passaggi del Cielo | 0,3 s, 0,06 magnitudini |
| Dal nord magnetico al nord vero (otto posti, contro la libreria ppigrf) | 0,001° |

**Come è girata la mappa.** Si legge come una bussola: in cima la direzione verso cui si guarda, a destra quello che sta a destra. È il cielo riflesso in uno
specchio posato a terra, quindi le costellazioni sono specchiate rispetto a una carta celeste stampata, che ha l'est a sinistra perché si tiene sopra la testa.
La bussola del telefono segna il nord magnetico (WebKit passa `magneticHeading`): la pagina aggiunge la declinazione del luogo e del giorno, da IGRF-14
(a Roma 4,1° a est nel dicembre 2026). Resta l'errore del sensore, di parecchi gradi vicino ai metalli.

**Magnitudine.** Il riferimento è a 1 000 km con il Sole di lato (fase 90°); da lì la pagina la porta alla distanza e alla fase del passaggio con la legge
di una sfera diffondente e toglie l'assorbimento dell'aria. Il riferimento è misurato per la Stazione spaziale (−1,8), Tiangong (0,0), Hubble (2,2), Envisat (3,7) e
gli stadi Zenit-2 (2,7), da Heavens-Above; per i BlueBird (3,8 i primi cinque, 2,5 i seguenti) e per gli Starlink appena lanciati (4,6 sotto i 357 km), da
Mallama e altri (arXiv 2505.05820 e 2405.12007). Per tutti gli altri è stimato dalle dimensioni: una sfera con la stessa area media che riflette il 20 % della luce, o il
60 % se è uno stadio di razzo (il valore che ridà i 2,7 misurati degli Zenit-2). Con lo stesso metodo Hubble ed Envisat tornano entro 1,5 magnitudini dalle
misure, quindi la pagina scrive che la luminosità è una stima. I lampi di un pannello che riflette il Sole come uno specchio non si prevedono.

**Quanto valgono gli orari.** La tabella confronta due calcoli con gli stessi elementi. Contro il cielo vero conta l'età degli elementi: con le misure del § 32,
a 350–400 km di quota lo scarto mediano è di 60 km dopo sette giorni, cioè 8 secondi, e di un minuto dopo due settimane; a 550 km poco più di un secondo dopo due
settimane. Una manovra fatta nel frattempo può contare di più. Per questo la pagina si ferma a sette notti.

Prove: `prova_stasera.py` nel browser, `prova_luminosi.py` senza rete.

## 34. Tre corpi e punti di Lagrange (23 dic 2026)

`lagrange.html` usa il problema dei tre corpi ristretto circolare: due corpi su cerchi esatti e una sonda senza massa, integrata con Dormand-Prince 5(4) e
tolleranza 10⁻¹¹. Masse e distanze da JPL. Con il Sole, «Terra» è il baricentro di Terra e Luna; per l'orbita di partenza conta il GM della sola Terra.

| Che cosa | Pagina | Pubblicato |
| --- | --- | --- |
| L1, L2, L3 Terra-Luna, distanze dal baricentro | 0,836915, 1,155682, −1,005063 | uguali (Szebehely; Koon e altri) |
| Costanti della soluzione di Richardson per ISEE-3 (c₂, λ, k, s₁, l₁…) | 4,06107, 2,08645, 3,22927, −0,82466, −15,9656 | uguali alla quinta cifra (Richardson 1980) |
| Mezzo periodo di tre orbite halo con μ = 0,04 | 1,30018, 1,21125, 0,97864 | entro 3·10⁻⁵ (Howell 1984, tabella I) |
| Orbita halo quasi rettilinea 9:2 di Gateway: distanza minima dalla Luna con periodo 6,56 giorni | 3 250 km | 3 200–3 400 km (NASA) |

**Contro le sonde vere.** Alla pagina si dà solo l'ampiezza fuori dal piano (per le Lissajous anche quella nel piano). Il resto viene dal calcolo e si confronta con
il percorso di JPL Horizons, girato in assi che seguono il Sole, o la Luna, vero giorno per giorno.

| Sonda | Periodo vero e calcolato, giorni | Di lato, mila km |
| --- | --- | --- |
| SOHO (L1) | 180,3 e 177,9 | 669 e 669 |
| James Webb (L2) | 181,5 e 180,0 | 806 e 753 |
| CAPSTONE (Luna) | 6,55 e 6,56 | 18 e 16 |
| ACE (L1, Lissajous) | 175,8 e 184,2 nel piano e fuori; calcolati 175,1 e 181,3 | si danno |

Lo scarto che resta è quello che al modello manca: l'orbita della Terra non è un cerchio, ci sono la Luna e la pressione della luce, e le sonde si correggono la rotta.

**Prove.** La costante di Jacobi cambia meno di 10⁻¹⁰ lungo il ritorno libero e l'orbita retrograda. Le famiglie di orbite sono chiuse entro 5 km su 670 000. Con
`?test` la pagina controlla da sola i valori della prima tabella. Un passaggio aperto dice che l'energia basta, non che il percorso esiste in poco tempo: la pagina lo scrive.

## 35. Avvicinamento alla Stazione e rientro (23 dic 2026)

`volo.html` ha due calcoli.

**Avvicinamento.** Le due orbite d'attesa e la Stazione sono cerchi attorno alla Terra, con la sola gravità di un corpo; gli ultimi chilometri usano le formule di Clohessy e
Wiltshire. Le accensioni sono istantanee. Alla nave si danno solo la quota d'inserimento, l'angolo che la separa dalla Stazione e l'attracco.

| Crew-5 (5–6 ottobre 2022) | Pagina | Piano di volo o volo vero |
| --- | --- | --- |
| Distanza a cui parte l'accensione d'arrivo | 7,3 km | 7,5 km |
| Da lì a 400 m sotto la Stazione | 46 min | 45 min |
| Dal lancio all'attracco (la pagina più 9 minuti di salita) | 29 h 0 min | 29 h 1 min |

Soyuz MS-17 (14 ottobre 2020): 3 h 2 min contro 3 h 3 min, con lo stesso criterio.

**Rientro.** Tre equazioni del moto attorno alla Terra vera (WGS-84, J₂, aria che gira con lei), atmosfera standard 1976, coefficienti aerodinamici costanti. Calore nel punto
più esposto: Sutton e Graves per l'aria che scorre, Tauber e Sutton per la luce dell'aria rovente. Con la guida, la portanza tiene la decelerazione scelta.

| Volo | Che cosa | Pagina | Misurato |
| --- | --- | --- | --- |
| Soyuz MS-05 | dalla frenata a terra | 54,7 min (con mezza accensione) | 53 min 29 s |
| Soyuz MS-05 | decelerazione massima | 3,7 g | 4,1 g |
| Soyuz in caduta balistica | decelerazione massima | 8,4 g | 8–9 g |
| Apollo 11 | decelerazione massima | 6,3 g | 6,56 g |
| Apollo 11 | dall'ingresso all'ammaraggio | 15 min | 15 min e mezzo |
| Artemis II | decelerazione massima | 3,8 g | fino a 3,9 g |
| Stardust | decelerazione massima | 31,9 g | 32,9 g |
| Stardust | dall'ingresso al paracadute | 138 s | 137,9 s |
| Shuttle | decelerazione massima, temperatura | 1,5 g, 1 496 °C | meno di 2 g, 1 477 °C |

**Dove sbaglia.** Il calore di Stardust esce più basso dei calcoli fluidodinamici della NASA: 810 W/cm² contro 942–1 200, e 23 kJ/cm² in tutto contro 36: le formule valgono per un
gas in equilibrio e uno scudo che non si consuma. La distanza percorsa da Apollo 11 è 2 250 km contro 2 770: quella guida lo faceva risalire per allungare la strada, questa no. La
pagina lo scrive.

**Prove.** `prova_volo.py` rifà tutto da capo in Python, senza una riga in comune: Clohessy e Wiltshire contro l'esponenziale della matrice (10⁻⁷ m), ogni tappa senza motori con due
corpi in assi fermi (21 m su 7 km dove la pagina usa le formule semplificate, meno di 20 cm altrove), il rientro in coordinate sferiche che girano con la Terra e con un'atmosfera integrata
dall'equilibrio idrostatico (stessa decelerazione al centesimo di g, punto d'atterraggio entro 100 m). Con `?test` la pagina controlla da sola i voli della tabella.

## 36. Spinta elettrica (23 dic 2026)

Nella pagina Orbite e manovre ci sono due manovre con la spinta continua.

**Spirale con un motore elettrico.** È la soluzione di Edelbaum fra due orbite circolari, con la legge di guida di Kechichian: la spinta è sempre tangente o inclinata fuori dal
piano dell'angolo che costa meno, e cambia lato a metà di ogni mezzo giro. Durata e giri si ottengono integrando la massa che cala; con «il motore si spegne in ombra» si toglie da
ogni giro la parte in cui la Terra copre il Sole. Subito dopo la pagina rifà la stessa manovra giro per giro, con gli elementi equinoziali modificati, e scrive dove si arriva davvero.

| Caso | Pagina | Riferimento |
| --- | --- | --- |
| Da 7 000 a 42 166 km con 28,5° di piano: Δv | 5,78378 km/s | 5,78378 (Kechichian 1997) |
| Lo stesso, a 3,5·10⁻⁷ km/s²: durata, primo angolo della spinta | 191,2626 giorni, 21,98° | 191,26295 giorni, 21,98° |
| Dawn attorno a Cerere, da 1 470 a 385 km in 45 giorni: giri | 117 | 118 (NASA) |
| Starlink V2 Mini, 170 mN, 2 500 s, 4,2 kW: rendimento | 49,6 % | 50 % (SpaceX) |

**Quanto hanno spinto le sonde vere.** Horizons non dà la spinta. `aggiorna_spinta.py` parte ogni giorno dalla posizione e dalla velocità di JPL, va avanti di un giorno con la sola
gravità (Sole, pianeti, Luna, Vesta e Cerere) e guarda quanta velocità manca: quella l'ha messa il motore. La pagina la moltiplica per la massa, che cala con lo xeno consumato.

| Sonda | Pagina | Pubblicato |
| --- | --- | --- |
| Deep Space 1: Δv in tutto | 4,24 km/s | 4,3 km/s (NASA) |
| Dawn: Δv fino a Vesta | 6,72 km/s | 6,7 km/s (NASA) |
| Dawn: spinta più forte | 91,4 mN | 91 mN (NASA) |
| Hayabusa 2: Δv fra gennaio e giugno 2018 | 392 m/s | 393 m/s (JAXA) |
| Hayabusa 2: spinta più forte | 30,2 mN | 30 mN (JAXA) |
| BepiColombo: spinta più forte | 253 mN | 250 mN (ESA) |
| Psyche: spinta più forte | 236 mN | fino a 250 mN (JPL) |

La prova più severa rifà il viaggio al contrario di come è nato il file: da un punto della traiettoria di JPL si va avanti con la gravità e con la spinta misurata, e si guarda dove si
arriva.

| Sonda | Giorni | Scarto da JPL con la spinta | Senza la spinta |
| --- | --- | --- | --- |
| Dawn, dal settembre 2009 | 74 | 250 km | 1 520 000 km |
| Dawn, dal febbraio 2014 | 145 | 600 km | 4 010 000 km |
| Psyche, dal novembre 2024 | 48 | 570 km | 484 000 km |
| Hayabusa 2, dal gennaio 2018 | 62 | 90 km | 270 000 km |
| BepiColombo, dall'agosto 2023 | 24 | 60 km | 126 000 km |
| Deep Space 1, dall'agosto 2000 | 45 | 180 km | 558 000 km |

Questa prova ha corretto un errore del file: gli assi (avanti, di lato, fuori dal piano) erano quelli di mezzanotte, e vicino a Mercurio in mezza giornata girano di qualche grado. Con
gli assi di mezzogiorno lo scarto di BepiColombo è sceso da 2 400 a 60 km.

**Dove sbaglia.** La spirale vale finché l'orbita resta quasi circolare: se i giri sono pochi la pagina avvisa, e con il motore spento in ombra l'eccentricità cresce (0,036 scendendo da
1 200 a 600 km). L'ombra è quella di un Sole che sta nel piano dell'orbita, il caso peggiore. Nelle sonde la pressione della luce e le piccole correzioni restano nel conto come un fondo sotto 1 µm/s²
(i motori ne danno da 15 a 150). Dove JPL unisce due ricostruzioni il percorso salta (39 000 km il 7 marzo 2018 per Hayabusa 2, 9 000 km il 21 agosto 2000 per Deep Space 1): lì il
giorno prende il valore dei vicini oppure resta spento. Vicino a un pianeta la spinta non si misura.

**Prove.** `prova_spinta.py` integra la spirale in assi fermi con un'altra formula per l'angolo della spinta (semiasse entro 50 m, giri entro lo 0,3 %, propellente entro 60 g), controlla che
il Δv stia fra Hohmann e la spirale ad angolo fisso, i dati del motore ricavati l'uno dall'altro, gli avvisi, 120 combinazioni a caso e la tabella qui sopra. `aggiorna_spinta.py --prova`
ritrova senza rete una spinta nota messa su una sonda finta (entro 0,02 µm/s² su 60) e toglie salti e giorni impossibili. Con `?test` la pagina controlla i numeri pubblicati.

## 37. Nutazione intera, bordi dell'ombra, maree e relatività complete, confronti con Orekit e GMAT (23 dic 2026)

**Nutazione.** Astronomy Engine usa i 5 termini più grandi della nutazione. Il motore ora ne ha 206, tutti quelli della serie IAU 2000A sopra 0,01 mas
(165 lunisolari e 41 planetari, coefficienti da ERFA), con le correzioni dell'IAU 2006, e i termini complementari dell'equazione degli equinozi.
La funzione `Motore.nutation(A)` li mette al posto dei valori di Astronomy Engine, così li usa tutto il sito: posizioni a terra, passaggi, mappa, propagatore, stelle.

| Cosa | Riferimento | Prima | Adesso |
|---|---|---|---|
| Nutazione, 60 istanti dal 1957 al 2060 | ERFA `nut00a` | 95 mas | 0,14 mas |
| Termini complementari | ERFA `eect00` | assenti (fino a 2,6 mas) | 0,003 mas |
| Matrice da J2000 all'ITRS | ERFA `c2t06a` | 82 mas (2,5 m al suolo) | 0,13 mas (4 mm) |

Restano fuori gli scarti osservati del polo celeste, circa 0,3 mas (1 cm).

**ICRF e J2000.** Gli assi della pagina attorno alla Terra sono l'equatore e l'equinozio medi del 2000 (EME2000), che dall'ICRF distano 23 mas: 4,7 m a 42 000 km. Prima i file CCSDS
in ICRF o GCRF erano letti come J2000; ora passano per la matrice dell'IAU 2006 (uguale a `bp06` di ERFA entro 6·10⁻¹⁵). I file esportati attorno agli altri corpi dichiarano ICRF,
la terna in cui l'IAU dà i loro poli. `importazione_ccsds.py`: la stessa effemeride scritta in EME2000, GCRF, TEME e ITRF torna in tutti e quattro i casi entro 0,3–0,5 m, il limite dell'interpolazione
sulla velocità di SGP4.

**Bordi dell'ombra.** La radiazione solare si spegne in una decina di secondi (orbita bassa) o un paio di minuti (GPS), e la forza ha uno spigolo all'ingresso e all'uscita della penombra e dell'ombra.
Un integratore di ordine 8 che ci passa sopra perde precisione, e quanto ne perde dipende da dove cadono i suoi passi. Ora il motore cerca l'istante di ogni bordo sull'uscita densa,
rifà il passo fino a lì e riparte. Lo stesso per l'inizio e la fine delle accensioni e per i cambi di attività solare ogni 6 ore. Quanto cambia il risultato fra la tolleranza indicata e 10⁻¹³:

| Caso | Tolleranza | Prima | Adesso |
|---|---|---|---|
| GPS, 2 giorni | 10⁻¹¹ | 1,21 m | 1,3 cm |
| GPS, 2 giorni | 10⁻⁹ | 24 m | 0,43 m |
| Orbita bassa con resistenza e radiazione, 1 giorno | 10⁻¹¹ | 0,33 m | 1,9 cm |

**Passo con i campi di grado alto.** A 400 km i termini di grado 70–120 si ripetono ogni minuto, e la stima dell'errore di un passo lungo non li vede. Con tolleranza 10⁻¹¹ un giorno a 70×70 finiva a 2,9 m
dal risultato giusto, a 120×120 a 7 m; con 10⁻⁹ a 810 m e 331 m. Ora il passo non supera sette decimi della lunghezza d'onda del grado più alto che a quella quota conta ancora: gli stessi casi stanno sotto il millimetro
con 10⁻¹¹, in circa il doppio del tempo (0,7 s per un giorno a 70×70 con Node).

**Maree.** Prima c'era solo la risposta di grado 2 alla Luna e al Sole. Ora il motore segue tutto il capitolo 6.2 delle convenzioni IERS 2010: gradi 2 e 3 e il grado 4 che ne nasce (tabella 6.3), i 71 termini che correggono
la risposta secondo la frequenza (tabelle 6.5a, b, c) e la marea polare solida attorno al polo secolare. In un giorno a 400 km correzioni in frequenza e marea polare spostano la posizione di 0,7 e 1,4 m nei due casi della sezione 6, su un GPS in due giorni di 6 cm (tutte le maree insieme: 6 m, 33 m e 0,65 m).
I coefficienti istantanei tornano con quelli di Orekit entro 5·10⁻¹⁴, quando i più grandi valgono 5·10⁻⁹. Le maree degli oceani, circa un decimo di quelle solide, restano fuori.

**Relatività.** Al termine di Schwarzschild si aggiungono attorno alla Terra il trascinamento dovuto alla sua rotazione (Lense-Thirring, 9,8·10⁸ m²/s) e quello geodetico del moto attorno al Sole (de Sitter): 2 cm al giorno a 400 km,
4 cm in due giorni su un GPS, 12 cm in tre giorni in orbita geostazionaria.

**Orekit e GMAT.** I risultati sono nella sezione 6. Dove i programmi seguono convenzioni diverse, `prova_motore.js` porta la pagina sulla loro prima di confrontare:

- GMAT orienta la Terra con la teoria del 1976/1980 e non usa le correzioni dψ, dε del suo file: i suoi assi terrestri sono inclinati di 34 mas rispetto all'IAU 2006/2000A. Rifatti con ERFA tornano con quelli che GMAT stampa entro 0,001 mas.
  Con gli assi della pagina invece dei suoi, lo scarto in orbita bassa sale a 10–13 cm in un giorno: è l'errore di GMAT su questa parte, non del sito;
- il termine di de Sitter si confronta con GMAT e non con Orekit: `DeSitterRelativity` della versione 14.0 prende la velocità della Terra negli assi dell'equatore solare e la moltiplica per quella del satellite in EME2000
  (1,7 cm in tre giorni in orbita geostazionaria);
- la marea polare di Orekit è attorno al polo medio delle convenzioni del 2010, quella della pagina attorno al polo secolare adottato dall'IERS nel 2018 (0,3 m in un giorno a 400 km).

Per rifare i confronti: `orekit/Confronto.java` (Java 21, le istruzioni sono in cima al file, 15 secondi), `gmat/rif_gmat.py` (6 secondi), `rif_propagatore.py` (due minuti).

## 38. La salita di un razzo (23 dic 2026)

La scheda «Lancio» di `volo.html` porta in orbita otto razzi, da terra all'ultimo spegnimento, o un razzo con i numeri cambiati a mano.

**Come calcola.** Equazioni del moto in assi fermi, Terra WGS-84 con J₂ e aria che gira con lei, atmosfera standard 1976, spinta che cresce quando la pressione cala, resistenza tipica di un razzo lungo e
dritto secondo il numero di Mach. Il razzo sale in verticale, si piega, segue il vento finché l'aria conta e poi la legge tan θ = a + b·t. La pagina cerca a, b e l'azimut perché il volo finisca alla quota,
in piano e con la velocità dell'orbita chiesta, e la piega iniziale che lascia più propellente, senza superare 78 kPa per grado fra pressione dinamica e angolo contro il vento (il limite usato da Federici e altri, 2019).

**Un secondo calcolo.** `prova_lancio.py` rifà i voli in Python senza una riga in comune: assi che girano con la Terra, forza centrifuga e di Coriolis, gravità dal potenziale, atmosfera scritta a strati.
Alla pagina chiede solo la rotta. Differenze all'arrivo in orbita, pagina meno prova; tutte le tappe cadono entro 0,12 s.

| Razzo | Quota | Velocità di salita | Propellente avanzato |
|---|---|---|---|
| Falcon 9, il primo stadio torna | −38 m | −0,13 m/s | −1,7 kg |
| Falcon 9, il primo stadio non torna | −58 m | −0,20 m/s | −1,3 kg |
| Soyuz-2.1b | −2 m | −0,003 m/s | 0,02 kg |
| Ariane 62 | 253 m | 0,22 m/s | −0,2 kg |
| Ariane 64 | 52 m | 0,27 m/s | 0,4 kg |
| Vega-C | 258 m | 0,30 m/s | −0,5 kg |
| SLS | 8 m | −0,38 m/s | −14 kg |
| Saturn V | −15 m | −0,02 m/s | 0,8 kg |

**Apollo 11.** Alla pagina si danno le masse, le spinte e i consumi misurati il 16 luglio 1969 (NASA SP-4029 e il rapporto sul volo AS-506), il carico e l'orbita. Tempi, quote e punti di caduta escono dal calcolo.

| Che cosa | Pagina | Volo vero |
|---|---|---|
| Velocità del suono | 64,4 s | 66,3 s |
| Pressione dell'aria più alta | 33,4 kPa | 35,2 kPa |
| Il primo stadio si spegne | 161,3 s, a 65,4 km | 161,6 s, a 66,1 km |
| Il secondo stadio si spegne | 548,1 s, a 185,9 km | 548,2 s, a 187,3 km |
| In orbita | 699,2 s | 699,3 s |
| Propellente rimasto nel terzo stadio | 75,3 t | 75,7 t |
| Il primo stadio cade a | 657 km, 528 s dopo il lancio | 661 km, 544 s |
| Il secondo stadio cade a | 4 542 km, 1 222 s | 4 393 km, 1 214 s |

**Soyuz e Vega-C contro i loro manuali.** Soyuz: i razzi di fianco si spengono a 118,0 s (118), lo stadio centrale a 284,7 s (288), l'ultimo a 549,2 s (559), accelerazione massima 4,5 g (4,3).
Vega-C: i tre stadi a propellente solido finiscono a 141,7, 244,5 e 414,7 s (142, 245, 417), a 70,8, 136 e 185 km (60, 121, 190).

**Il carico più grande** è quello con cui il serbatoio si svuota proprio all'arrivo. Diviso per il carico dichiarato dà:

| Razzo e orbita | Pagina / dichiarato |
|---|---|
| Falcon 9 a 200 km, il primo stadio torna o non torna | 1,04 |
| Falcon 9 verso l'orbita geostazionaria | 1,06 |
| Soyuz-2.1b a 200 km | 0,94 |
| Ariane 62 e 64 a 500 km sui poli | 1,19 e 1,18 |
| Ariane 64 verso l'orbita geostazionaria | 1,07 |
| Vega-C a 500 km sui poli | 1,24 |
| Saturn V a 185 km | 1,02 |

**Dove sbaglia.** La salita è la migliore sulla carta: motori al massimo a parte il limite di accelerazione, nessuna riserva, niente vento, nessuna deviazione per far cadere gli stadi dove non abita nessuno.
Per questo i carichi escono più grandi, soprattutto verso i poli, dove Ariane e Vega fanno una curva e l'ultimo stadio tiene il propellente per la discesa. Le 23 t che il Falcon 9 tiene per l'atterraggio sono una stima.

**Prove.** Oltre al secondo calcolo, `prova_lancio.py` ricava l'orbita dallo stato finale, controlla che con pieghe diverse avanzi meno propellente e che il carico più grande non dipenda da quello di partenza,
e usa la pagina da telefono e in inglese. Con `?test` la pagina rifà Apollo 11, controlla che i metri al secondo tornino (velocità guadagnata = Δv meno gravità, aria e sterzate, entro 0,05 m/s) e che con passi quattro volte più corti il risultato resti lo stesso entro 60 m.

## 39. Dalle osservazioni all'orbita (23 dic 2026)

`osservazioni.html` fa la strada al contrario: dalle direzioni in cui si vede un satellite ricava la sua orbita, dice quale satellite del catalogo può essere una luce vista passare, e rifà il conto con cui Gauss ritrovò Cerere.

**Come calcola.** La prima orbita viene dal minimo indispensabile: tre direzioni con il metodo di Gauss (equazione di ottavo grado, poi migliorata con i coefficienti di Lagrange esatti), tre posizioni con Gibbs o, se sono
vicine, con Herrick e Gibbs, due posizioni con Lambert. Con misure grossolane si provano anche molte coppie di distanze. Poi i minimi quadrati (Gauss e Newton con lo smorzamento di Levenberg e Marquardt) spostano gli elementi medi di
SGP4 finché gli scarti, divisi per l'errore dello strumento, sono i più piccoli possibili, un passaggio alla volta. Il posto sta sull'ellissoide WGS-84 e gira con UT1 e il polo misurati dallo IERS; con telescopio e occhio il satellite
è dov'era quando la luce è partita. Le direzioni riferite alle stelle passano da J2000 agli assi di SGP4 con precessione, nutazione, equazione degli equinozi e aberrazione annua. L'aria (B*) si ricava solo da mezza giornata di misure in su: prima vale il
valore tipico del catalogo a quella quota, con la sua incertezza (2·10⁻⁴ ± 3·10⁻⁴ sotto i 500 km, 0,7·10⁻⁴ ± 1,2·10⁻⁴ fino a 1000 km).

**Contro i libri.**

| Esempio | Pagina | Libro |
|---|---|---|
| Curtis 5.11 e 5.12, Gauss: posizione, km | 5 662,7; 6 539,0; 3 268,8 | 5 662,1; 6 538,0; 3 269,0 |
| velocità, km/s | −3,8848; 5,1254; −2,2446 | −3,8856; 5,1214; −2,2433 |
| a, e, i, nodo, perigeo, anomalia | 10 012 km; 0,1011; 30,01°; 269,98°; 90,2°; 44,8° | 10 000 km; 0,1; 30°; 270°; 90°; 45° |
| Curtis 5.1, Gibbs, km/s | −6,2174; −4,0122; 1,5990 | gli stessi |
| Vallado 7-4, Herrick e Gibbs, km/s | −6,441557; 3,777560; −1,720568 | gli stessi |
| Curtis 5.2, Lambert, km/s | −5,9925; 1,9254; 3,2456 | gli stessi |
| Vallado 2-4, Keplero, km | −4 219,753; 4 363,029; −3 958,767 | gli stessi |

**Un secondo calcolo.** `prova_osservazioni.py` fa le misure in Python (python-sgp4, posto sulla Terra che gira e tempo della luce scritti da capo, errori a caso), le scrive nella pagina come farebbe una persona e rifà i minimi quadrati con
NumPy, in altre variabili. Le due orbite coincidono entro 3 m in tutti i casi, le incertezze entro lo 0,1%. Errori alla fine delle misure, in su, lungo il percorso e di lato:

| Satellite e posto | Misure | Errore vero, km | Previsto (1 σ), km |
|---|---|---|---|
| Stazione spaziale, Roma, radar | 1 passaggio, 12 | 0,055; 0,008; 0,023 | 0,234; 0,129; 0,185 |
| Stazione spaziale, Roma, telescopio | 3 passaggi, 24 | 0,008; 0,018; 0,012 | 0,023; 0,302; 0,024 |
| Hubble, Nairobi, radar | 2 passaggi, 20 | 0,053; 0,029; 0,002 | 0,116; 0,058; 0,088 |
| Sentinel-2A, Tromsø, telescopio | 2 passaggi, 20 | 0,033; 0,010; 0,007 | 0,021; 0,011; 0,018 |
| Sentinel-2A, Sydney, occhio | 2 passaggi, 40 | 4,8; 15,3; 1,6 | 6,4; 6,7; 6,2 |
| Galileo 24, Sydney, telescopio | 2 passaggi, 24 | 0,36; 0,26; 0,10 | 0,25; 0,29; 0,19 |
| Meridian 7 (e = 0,66), Roma, telescopio | 2 passaggi, 24 | 0,27; 0,48; 0,02 | 0,39; 0,40; 0,32 |
| Astra 1P, Roma, radar | 2 notti, 16 | 0,24; 1,10; 2,03 | 0,83; 4,78; 7,17 |
| Astra 1P, Nairobi, telescopio | 2 notti, 20 | 0,68; 0,55; 0,78 | 0,79; 0,57; 0,34 |

Il TLE che la pagina scrive, letto da python-sgp4, riporta il satellite nello stesso posto: entro 50 m in orbita bassa, entro 300 m in alto (sono le cifre che il formato consente). La strada dalle stelle (J2000) agli assi di SGP4, rifatta con la
precessione IAU 1976 e i termini principali della nutazione, differisce al massimo di 0,1″.

**Quanto vale il ±.** Satelliti attivi scelti a caso, posti a caso, errori a caso: 398 orbite cercate, 398 trovate. L'errore vero sta entro una volta quello dichiarato il 72% delle volte, entro due il 96%, entro tre il 99,5% (con errori gaussiani: 68, 95 e 99,7).

**Misure che non tornano.** Un orologio che sbaglia di un quarto di secondo, con l'errore dichiarato, dà scarti normali; senza, la pagina avverte che le misure non stanno su nessuna orbita. Con una cifra copiata male in una riga la pagina dice quale
riga è e la lascia fuori. Se il satellite accende i motori fra un passaggio e l'altro (3 km più in alto) tiene i passaggi che vanno d'accordo e lo dice.

**Che cos'era?** Il conto cerca fra tutti i satelliti del catalogo quelli che nei minuti attorno all'ora passavano vicino ai due punti detti. Ogni differenza conta per quanto sbaglia di solito un testimone (9° per le direzioni, il margine scelto per l'ora),
e i satelliti luminosi contano di più, perché si notano di più. La luminosità viene dalle misure pubblicate o dalle dimensioni vere (3 919 satelliti fuori dall'elenco dei più luminosi: un cubo di 10 cm non può essere il punto che hai visto); per le grandi
costellazioni è la media misurata, riportata a 1000 km: Starlink 7,2 (6,4 sotto i 400 km), OneWeb 7,1, Kuiper 6,9, Qianfan 5,2, Guowang 4,2 (Mallama e altri, arXiv 2507.00107 e 2601.07708). Con 208 passaggi veri, visibili a occhio nudo e raccontati male (errori
medi di 8° nelle direzioni e di un minuto nell'ora), fra 19 489 satelliti quello giusto è il primo 88 volte su 100 e fra i primi tre 97. Su 160 di questi si è guardato anche che cosa dice la pagina: con «Quasi di sicuro» era lui 99 volte su 100, con
«Probabilmente» 95, con «Forse» 62.

**Cerere.** Le 19 misure di Piazzi sono quelle stampate nella *Monatliche Correspondenz* di settembre 1801. Dal posto apparente si tolgono nutazione, aberrazione e precessione, e Piazzi sta a Palermo, non al centro della Terra.

| | Tre misure (1 e 21 gennaio, 11 febbraio) | Tutte e 19 | JPL Horizons |
|---|---|---|---|
| Semiasse, UA | 2,754 | 2,788 | 2,766 |
| Eccentricità | 0,079 | 0,093 | 0,081 |
| Inclinazione | 10,60° | 10,59° | 10,63° |
| Nodo ascendente | 83,68° | 83,66° | 83,63° |
| Quanto manca Cerere il 7 dicembre 1801 | 0,21° | 0,96° | |
| Quanto manca Cerere il 31 dicembre 1801 | 0,28° | 1,15° | |

Le tre misure danno un punto più giusto di tutte e 19: in parte è un caso, perché il 31 dicembre altre tre misure altrettanto lontane fra loro sbagliano da 0,3° a 1,1°. Con tre vicine (1, 10 e 21 gennaio) si sbaglia di 4,7°. Le misure di Piazzi hanno errori di
circa 4″ (3,6″ in media rispetto all'orbita trovata; contro la posizione di JPL fino a 10″ in ascensione retta e 8″ in declinazione). Gauss non pubblicò questi numeri: rifinì il conto più volte, qui si rifà il suo metodo.

**Dove sbaglia.** La rifrazione dell'aria (5′ a 10° di altezza) va tolta prima dalle misure di azimut e altezza; con ascensione retta e declinazione non serve. Gli strumenti simulati sbagliano a caso, quelli veri anche sempre nello stesso verso. SGP4 è giusto
entro circa un chilometro: con misure al metro su molti giorni gli scarti sono del modello. Per riconoscere un satellite servono elementi di quei giorni: la pagina ha solo quelli di oggi, e avverte se sono passati più di dieci giorni.

## 40. Le costellazioni (23 dic 2026)

La scheda «Costellazione» di `comunicazioni.html` fa girare i satelliti veri di nove costellazioni, oppure lo schema con cui sono nate o uno scritto a mano, e conta per un giorno quanti se ne vedono da ogni punto della Terra, dove resta il
buco più lungo e com'è la geometria per chi deve calcolare la propria posizione. La seconda parte dice quanti satelliti servono, da una quota, perché non resti nessun buco.

**Come calcola.** I satelliti veri partono dagli elementi medi del catalogo, con le derive secolari e le oscillazioni di J₂, J₃ e J₄ scritte come in SGP4 e la variazione del moto medio del TLE; mancano la resistenza dell'aria con il coefficiente B* e,
in orbita media e alta, l'attrazione del Sole e della Luna. Quelli di uno schema hanno orbite circolari con le derive di J₂. Contano solo i satelliti alla quota di lavoro: chi sta salendo, scendendo o è di riserva più in basso resta fuori, e la pagina dice
quanti sono. Il suolo sta sull'ellissoide WGS-84. La copertura si conta ogni minuto su una griglia di 1° (2° con centinaia di satelliti, 3° con migliaia), pesata con la superficie vera di ogni fascia; il buco più lungo si cerca fra 60° sud e 60° nord e poi
se ne trovano l'inizio e la fine al secondo.

| Posizione rispetto a SGP4, 24 ore, km | Mediana | 95% | Massimo |
|---|---|---|---|
| Galileo | 24 | 35 | 53 |
| GPS | 14 | 28 | 30 |
| GLONASS | 13 | 16 | 17 |
| BeiDou | 14 | 55 | 77 |
| Iridium | 0,1 | 0,2 | 0,2 |
| OneWeb | 0,1 | 0,2 | 5 |
| Starlink | 1,5 | 2,7 | |
| Amazon Leo | 1,2 | 2,0 | 13 |

Venti chilometri a 23.000 km di quota sono cinque centesimi di grado nel cielo. Un solo satellite di Starlink sbaglia di migliaia di chilometri, perché il suo TLE dice che stava scendendo a forza di motori.

**Un secondo calcolo.** `prova_costellazioni.py` rifà tutto con NumPy e python-sgp4, senza usare niente della pagina.

| Che cosa | Pagina | Secondo calcolo |
|---|---|---|
| Galileo, 30 satelliti in servizio: Terra che ne vede almeno quattro sopra 5° | 100 % | 100 % |
| Globalstar, 24 satelliti: Terra che ne vede uno sopra 10° | 91,0 % | 91,0 % |
| Iridium, 67 satelliti: Terra che ne vede uno sopra 8,2° | 100 % | 100 % |
| Satelliti in vista in media, a nove latitudini | | entro 0,003 |
| Minuti del giorno in cui da Roma il conto è diverso | | meno di venti su 1.441 per Galileo, nessuno per Globalstar e Iridium |
| PDOP del GPS in più di cento casi | | entro lo 0,15 % |
| Schema 6/3/1 a 50° e 1.200 km, uno sopra 10° | 23,31 % | 23,29 % |
| Schema 12/4/2 a 70° e 1.400 km, uno sopra 5° | 59,01 % | 58,97 % |
| Schema 24/3/1 a 56° e 23.222 km, quattro sopra 5° | 100 % | 100 % |

**Quanti satelliti servono.** In uno schema di Walker T/P/F contano solo tre numeri interi e l'inclinazione. Il raggio R è la distanza, vista dal centro della Terra, fra il punto messo peggio e il suo satellite più vicino nel momento peggiore
(o il secondo, o il quarto): la costellazione non ha buchi se ogni satellite vede una zona di raggio almeno R. `strumenti/walker/schemi.c` lo cerca per tutti i T fino a 240 e per un centinaio di T più grandi (fino a 1000), con al massimo 60 piani, tutti gli F e
tutte le inclinazioni. Il punto e il momento peggiori si cercano insieme: il massimo di tante distanze ha spigoli, dove una discesa normale si ferma troppo presto, quindi il conto usa un massimo smussato che diventa via via più netto. Per non
farsi sfuggire il posto peggiore ogni raggio è il più grande che esce partendo da tre griglie diverse: la seconda e la terza ne hanno corretti 9 su 7.163, al massimo di 0,04°. La tabella della pagina ha 5.514 schemi.

| Schema (Ballard 1980) | Pagina | Pubblicato |
|---|---|---|
| 5/5/1 | 69,16° | 69,15° |
| 6/6/4 | 66,42° | 66,42° |
| 7/7/5 | 60,26° | 60,26° |
| 8/8/6 | 56,52° | 56,52° |
| 9/9/7 | 54,81° | 54,81° |
| 10/10/7 | 51,54° | 51,53° |
| 11/11/4 | 47,61° | 47,62° |
| 12/3/1 | 47,90° | 47,90° |
| 13/13/5 | 43,77° | 43,76° |
| 14/7/4 | 41,96° | 41,96° |
| 15/3/1 | 42,13° | 42,13° |

Le «stelle» polari di Walker (1970): 6 satelliti in 2 piani 66,73° (pubblicato 66,7°), 24 in 4 piani 33,57° (33,5°). Sotto il limite di Fejes Tóth, che vale per qualsiasi disposizione, la pagina risponde che è impossibile: per 4, 6 e 12 punti il limite coincide
con tetraedro, ottaedro e icosaedro (70,53°, 54,74°, 37,38°).

**Iridium.** A 780 km con 8,2° di elevazione minima la ricerca, che di Iridium non sa niente, trova 66 satelliti in 6 piani polari da 11: è la costellazione vera. Ogni satellite vede 19,93° e la stella ne chiede 19,91.

**Distanze fra i satelliti.** Uno schema con lo sfasamento sbagliato fa passare i satelliti uno accanto all'altro agli incroci. La distanza più piccola della pagina coincide con quella calcolata qui per tutto un giro, e con i valori pubblicati (arXiv 2109.13994): 61,8 km
per 22 × 72 a 550 km e 53°, 55,9 km per 36 × 36 a 610 km e 42°.

**Dove sbaglia.** Conta come «in vista» ogni satellite sopra l'elevazione minima: per Starlink non basta, perché ogni satellite serve solo alcune zone alla volta, e montagne e palazzi non ci sono. Le elevazioni minime sono quelle dichiarate dagli
operatori, quando ci sono, e si possono cambiare. Gli schemi con meno satelliti sono i migliori fra quelli regolari di Walker e le stelle polari: disposizioni irregolari, come quella vera del GPS, possono fare un po' meglio con gli stessi satelliti.

## 41. Le fasce di radiazione e la dose (23 dic 2026)

La scheda «Radiazioni» di `sistemi.html` calcola quante particelle incontra un'orbita, o un satellite vero, e la dose che arriva all'elettronica dietro uno spessore di alluminio in tutta la missione.

**Come calcola.** In ogni punto dell'orbita segue la linea del campo magnetico fino a dove una particella torna indietro, integra lungo la linea e ricava il guscio L di McIlwain con la formula di Hilton. Con L e B/B₀ legge i flussi nelle mappe
AE-8 e AP-8 della NASA, usando i campi con cui furono costruite: Jensen e Cain 1960, e GSFC 12/66 portato al 1970 per AP-8 al massimo solare. La media prende 2.160 punti sulle orbite circolari (latitudine e longitudine) e 6.000 su quelle allungate (posizione sull'orbita, longitudine
e giro del perigeo insieme). In orbita geostazionaria e all'altezza del GPS gli elettroni vengono da IGE-2006 e MEO-V2; per le tempeste solari c'è il modello ESP, contato oltre L = 5: sono le regole della norma ECSS-E-ST-10-04C. La dose è quella al centro di una sfera piena, con le tabelle
di SHIELDOSE-2. I dati stanno in `data/fasce.json`; `strumenti/radiazioni/prepara_dati.py` li rifà dalle fonti e il flusso Verifica controlla ogni volta che siano identici.

**Un secondo calcolo.** `prova_radiazioni.py` rifà tutto con IRBEM-LIB, la libreria dell'ONERA, e con il programma SHIELDOSE-2 originale, seguendo 16.000 punti per orbita.

| Che cosa | Differenza |
|---|---|
| Campo magnetico in 120 punti a caso, fra 1,03 e 5 raggi terrestri | meno di due parti su un milione |
| Guscio L negli stessi punti | metà dei punti entro 0,12 %, al massimo 0,28 % |
| Elettroni di IGE-2006 e MEO-V2 in un ciclo solare, cinque energie | entro 0,6 % |
| Protoni delle tempeste solari, tabella I-3 della norma | entro 0,1 % |

La differenza su L viene dai passi più larghi di IRBEM: con passi otto volte più fitti il valore della pagina cambia al massimo dello 0,006 %. Conta solo dove il flusso cresce in fretta, come per Hubble, che sfiora la fascia degli elettroni.

| Orbita, un anno | Elettroni > 1 MeV, /cm² s | Protoni > 10 MeV, /cm² s | Dose dietro 1, 3, 6, 10 mm, krad | Differenza della dose |
|---|---|---|---|---|
| Stazione spaziale, 420 km e 51,6° | 1.030 (+1,8 %) | 23,7 (+1,0 %) | 2,11 · 0,399 · 0,101 · 0,0671 | da +1,0 a +1,9 % |
| Hubble, 525 km e 28,5° | 79 (+5,0 %) | 59,1 (+0,8 %) | 0,536 · 0,266 · 0,214 · 0,189 | da +1,0 a +2,6 % |
| Eliosincrona, 800 km | 5.840 (+0,3 %) | 178 (+0,1 %) | 12,8 · 2,24 · 0,694 · 0,504 | da −0,1 a +1,4 % |
| GPS, 20.180 km e 55° | 1,35 · 10⁶ (−0,2 %) | nessuno | 2.550 · 297 · 16,3 · 0,98 | da −0,4 a +0,5 % |
| Trasferimento verso la geostazionaria | 1,24 · 10⁶ (−0,2 %) | 1,35 · 10⁴ (−0,5 %) | 2.820 · 280 · 22,2 · 5,23 | da −0,9 a +0,4 % |
| Molniya | 1,90 · 10⁵ (−0,2 %) | 1,01 · 10⁴ (−0,6 %) | 538 · 57,6 · 6,65 · 2,15 | da −2,1 a +0,2 % |

Fra parentesi e nell'ultima colonna la differenza dal secondo calcolo, sulle stesse energie: IRBEM si ferma ai protoni di 300 MeV, la pagina legge la mappa AP-8 fino a 400, e dietro 10 mm questo aggiunge dal 3 al 6 %.

**Valori di confronto.** La NASA indica come tipiche, dietro uno schermo normale, da 0,1 a 1 krad all'anno per le orbite basse poco inclinate e da 1 a 10 per quelle molto inclinate (Preferred Reliability Practice PD-1258). La pagina, dietro 3 mm e nel caso prudente, dà 0,3 krad
all'anno a Hubble, 0,5 alla Stazione spaziale e 3,3 a un satellite eliosincrono a 800 km.

**Dove sbaglia.** I modelli stessi valgono entro un fattore 2, e di più a 400 km o sulle orbite basse vicino all'equatore, dove AE-8 e AP-8 danno troppo poco. L'elettronica vera non sta al centro di una sfera: conta anche dove si trova nel satellite. Mancano i raggi cosmici, i guasti di una
singola particella, la carica interna e il danno alle celle solari. La posizione dell'anomalia del Sud Atlantico, nel disegno e nel grafico del giorno, è spostata di 0,3° all'anno verso ovest rispetto all'epoca delle mappe; la dose media non cambia.

## 42. Gli orbiter di oggi, e ogni scheda in ogni epoca (24 dic 2026)

Gli orbiter di Luna e Marte avevano, per i giorni attorno a oggi, un solo gruppo di elementi medi, rifatto ogni giorno. Basta per un'orbita bassa. Non basta per i
due ARTEMIS, che si allontanano fino a 19 400 km dal centro della Luna: la Terra ne cambia l'orbita a ogni giro. Il 24 dicembre 2026 il modello di ARTEMIS P2 sbagliava fino al
22 % del semiasse nei suoi cinque giorni, sopra il limite del 20 %, e l'aggiornamento è stato rifiutato: da lì in poi il punto si sarebbe allontanato ogni giorno di più.

Ora `aggiorna_sonde.py` scrive in `data/probes.json` gli stessi elementi a pezzi che la pagina usa per gli anni passati (§ 32), più fitti: da dieci giorni fa fin dove
arrivano le previsioni di Horizons, al più 90 giorni, uno nuovo ogni volta che lo scarto supera 20 km o lo 0,5 % della distanza dal centro del corpo.

**Contro JPL Horizons**, circa 1 500 minuti a caso fra il 24 dicembre 2026 e il 7 gennaio 2027 (MRO fino al 4 gennaio, dove finiscono le previsioni). «Prima» è il modello unico in
linea la mattina del 24 dicembre; scarti in km:

| Sonda | Attorno a | Prima: mediana e massimo | Ora: mediana, 99 su 100, massimo | Pezzi |
| --- | --- | --- | --- | --- |
| ARTEMIS P1 | Luna | 764 e 12 662 | 7, 22, 27 | 33 |
| ARTEMIS P2 | Luna | 3 404 e 21 006 | 6, 25, 35 | 37 |
| LRO | Luna | 25 e 88 | 3, 9, 10 | 34 |
| Chandrayaan-2 | Luna | 26 e 68 | 3, 9, 10 | 17 |
| Danuri | Luna | 27 e 66 | 3, 8, 11 | 44 |
| MRO | Marte | 10 e 26 | 8, 17, 20 | 4 |
| Mars Express | Marte | 28 e 152 | 4, 18, 20 | 27 |
| Trace Gas Orbiter | Marte | 8 e 18 | 7, 16, 18 | 1 |
| Hope | Marte | 60 e 95 | 10, 18, 21 | 5 |

Il grosso di quel che resta sono le oscillazioni di breve periodo di un'orbita bassa. La scheda scrive lo scarto di ogni sonda, misurato ogni giorno sui campioni che
l'adattamento non ha visto; oltre l'ultimo pezzo avverte che la posizione è indicativa. Se un giorno i pezzi non si possono rifare, restano quelli di prima.

**Ogni scheda in ogni epoca.** La scheda «Fonte» di MAVEN si fermava con un errore in ogni data dal 2014 al 2026: cercava la fine degli elementi in un campo che MAVEN non
ha. Per cercarne altri simili, 96 sonde e 138 satelliti sono stati aperti in dodici schede a ventotto date, dal 1958 al 2046: 78 624 aperture, e l'unico errore era quello.
Ora `prova_schede.py` ripete un giro più piccolo a ogni modifica, in italiano e in inglese.

Prove: `prova_schede.py` nel browser (la pagina mette ogni orbiter dove dicono gli elementi, entro 0,05 km), `prova_sonde.py` (stesse formule in Python e in JavaScript),
`aggiorna_orbiter.py --prova` (un'orbita lunare integrata con l'attrazione della Terra: il modello unico sbaglia di 3 144 km in cinque giorni, i pezzi di 35).

## 43. BepiColombo e TESS, da quando sono in orbita (24 dic 2026)

Confrontando con JPL Horizons tutte le quaranta sonde in volo ne restavano due che la pagina metteva nel posto giusto solo da oggi in avanti. BepiColombo è arrivata a
Mercurio il 21 novembre 2026: il file del suo viaggio finisce due giorni prima, gli elementi di oggi cominciavano oggi, e in mezzo il punto era ricavato all'indietro da
un'orbita che intanto le manovre avevano cambiato più volte. TESS gira attorno alla Terra dal 2018 in 13,7 giorni, tanto in alto che la Luna ne cambia l'orbita di continuo. Più di
trenta giorni indietro la scheda diceva «posizione indicativa»; nell'ultimo mese non diceva niente.

Ora hanno anche loro gli elementi medi a pezzi: per i giorni attorno a oggi (§ 42) e, in `data/storici/sonde.json`, da quando sono in orbita (§ 32). Per BepiColombo cominciano
dove finisce il file del viaggio, così non resta un buco.

**Contro JPL Horizons**, in minuti a caso, chiedendo la posizione alla pagina; scarti in km:

| Sonda e periodo | Istanti | Prima: mediana, 99 su 100, massimo | Ora: mediana, 99 su 100, massimo |
| --- | --- | --- | --- |
| BepiColombo, 19 novembre – 4 dicembre 2026 | 298 | 27 486, 96 211, 105 511 | 18, 145, 197 |
| BepiColombo, 4 – 14 dicembre | 197 | 9 212, 18 892, 19 559 | 4, 15, 19 |
| BepiColombo, 14 – 24 dicembre | 202 | 24, 134, 141 | 3, 11, 15 |
| BepiColombo, fino al 4 aprile 2027 | 300 | 4, 45, 47 | 4, 18, 40 |
| TESS, 19 aprile 2018 – 14 dicembre 2026 | 1 276 | 292 526, 684 145, 737 774 | 166, 647, 820 |
| TESS, 14 – 24 dicembre 2026 | 87 | 7 792, 14 070, 14 070 | 8, 24, 24 |
| TESS, fino al 22 giugno 2027 | 399 | 327, 3 656, 5 146 | 7, 28, 31 |

In quei minuti TESS stava fra 66 000 e 453 000 km dal centro della Terra: lo scarto mediano è di 6,5 decimillesimi della distanza. Il passato è diviso in 351 gruppi, uno ogni
nove giorni.

**Due buchi, dichiarati nella scheda.** Il 17 maggio 2018, per mezza giornata, TESS passò accanto alla Luna, e un'orbita attorno alla Terra non la descrive. Dal 12 novembre 2026
alle 13:02 al 16 novembre alle 13:01 (TDB) Horizons ripete per quattro giorni la stessa posizione e poi salta di 400 478 km: lì i dati mancano, e la pagina prolunga i gruppi che
stanno ai due lati. La tabella non conta quei quattro giorni.

**La pubblicazione non aspetta più CelesTrak.** Lo stesso giorno CelesTrak non rispondeva, e la pubblicazione di una modifica al sito è durata un quarto d'ora invece di tre minuti: ogni strumento
è un programma a sé e ognuno lo aspettava per conto suo. Ora chi non risponde a uno strumento viene aspettato solo 15 secondi dagli altri, e quando cambia il sito un catalogo di
CelesTrak che ha meno di sei ore resta quello che è: nessuna richiesta.

Prove: `prova_passato.py` (cinque posizioni di Horizons scritte nella prova, fra il 2019 e il 2026), `prova_schede.py`, `prova_sonde.py`, `prova_fonti.py`, `prova_catalogo.py`.

## 44. La scheda «Lancio reale» e gli Starlink di terza generazione (24 dic 2026)

Aprendo la scheda del percorso di ogni sonda e di un satellite per ogni sito di lancio sono usciti quattro errori. Per dodici sonde (Insight, DART, MarCO-A, Clementine, Hayabusa, Nozomi, Akatsuki,
SLIM, Ouna, Tianwen-1, CAPSTONE, Venus Express) la sigla del sito era scritta male: la scheda mostrava la sigla e la ricostruzione partiva da Kourou. Le sei scoperte da sole
non avevano una scheda del lancio. I satelliti partiti da Andøya e da Starbase, da cui si è arrivati in orbita per la prima volta nel 2026, avevano una sigla che la pagina non conosceva. E alla voce
«Stessa sigla» il numero dei satelliti «oggi attivi» contava anche quelli spenti e rientrati.

| Controllo sulla pagina | Prima | Ora |
| --- | --- | --- |
| Sonde il cui percorso non parte dal sito vero, su 96 | 18 | 0 |
| Satelliti attivi con un sito sconosciuto alla pagina | 58 | 0 |
| Lanci con il numero dei compagni attivi sbagliato, su 1 979 | 531 | 0 |
| Starlink portati in orbita da Starship che risultavano su Falcon 9 | 52 | 0 |

Le sonde trovate da `scopri_sonde.py` portano ora il sito di lancio del SATCAT. Il numero dei compagni si controlla con le righe di `data/active.txt`, contate a parte.

**Starlink V3.** Vola solo su Starship, dal 28 settembre 2026, e i suoi satelliti hanno i numeri dal 40000 in su. La pagina li trattava come i V2 Mini. Le misure vengono da Mallama, Cole, McNaught e Harrington,
[*The Brightness of Starlink Version 3 Satellites*](https://arxiv.org/abs/2612.15623), 10 dicembre 2026; la massa non è pubblica e 2 000 kg è una stima, come dice la scheda.

| Starlink V3 | Prima (come V2 Mini) | Ora | Fonte |
| --- | --- | --- | --- |
| Corpo e due ali | 4,1 × 2,7 m; 13 × 4 m | 6,4 × 2,7 m; 20,2 × 6,4 m | corpo 6,4 × 2,7 m, ali 20,2 × 6,36 m |
| Superficie in tutto | 115 m² | 276 m² | 274 m² |
| Magnitudine media a 1 000 km | 7,15 | 6,42 | 6,42 ± 0,05 su 118 misure |

Prove: `prova_sonde.py` (sigle dei siti), `prova_scoperta.py`, `prova_schede.py` (percorso di ogni sonda dal sito vero, compagni di lancio di 39 lanci).

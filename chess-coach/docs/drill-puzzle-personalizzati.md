# Drill e Puzzle: analisi e progetto di personalizzazione

Aggiornamento: 24 settembre 2026. Questo documento descrive la prima implementazione locale e le estensioni progettate. Integra `progetto.md`; dove differiscono, lo stato eseguibile e questo documento prevalgono sulle precedenti proposte.

## Cosa fa il progetto originale

L'analisi riguarda il frontend ufficiale Maia al commit `a6e52f5c811ee18863cb2f0e81f2433a5b9905de`, non un backend privato ricostruito per supposizione.

| Funzione | Comportamento osservabile nei sorgenti | Conseguenza per SparringMate |
|---|---|---|
| Play | Maia propone mosse umane condizionate dal livello | Sparring con distribuzione Maia e controllo di legalità separato |
| Analyze | Previsioni Maia affiancate a valutazioni Stockfish | Separare plausibilità umana e qualità scacchistica |
| Drill | Aperture, finali e posizioni personalizzate, sequenze ripetibili, limite di mosse e revisione | Allenare una sequenza di decisioni e un piano, non soltanto una risposta |
| Puzzle | Posizione da risolvere, tentativi, rinuncia, rating e analisi successiva | Registrare primo tentativo, aiuti e ripetizioni come eventi diversi |

La pagina `/drills` rimanda alle aperture. Il controller costruisce sessioni da sequenze PGN o posizioni, supporta ripetizioni, risposte Maia e revisione Stockfish. Il codice originale presenta statistiche di precisione e perdita di valutazione: non dimostrano da sole un apprendimento trasferibile.

La pagina Puzzle usa il primo tentativo per correttezza e rating; consente ulteriori tentativi. L'API del frontend richiede un puzzle con contesto di partita e valutazioni e registra le mosse tentate e la rinuncia. L'elenco delle mosse corrette arriva dal server. La soglia esatta del backend originale non è pubblicata in questi sorgenti e non viene attribuita a Maia per supposizione.

Fonti primarie:

- [Controller Drill](https://github.com/CSSLab/maia-platform-frontend/blob/a6e52f5c811ee18863cb2f0e81f2433a5b9905de/src/hooks/useOpeningDrillController/useOpeningDrillController.ts)
- [Tipi aperture, finali e sessioni](https://github.com/CSSLab/maia-platform-frontend/blob/a6e52f5c811ee18863cb2f0e81f2433a5b9905de/src/types/openings.ts)
- [Pagina Puzzle](https://github.com/CSSLab/maia-platform-frontend/blob/a6e52f5c811ee18863cb2f0e81f2433a5b9905de/src/pages/puzzles.tsx)
- [API training](https://github.com/CSSLab/maia-platform-frontend/blob/a6e52f5c811ee18863cb2f0e81f2433a5b9905de/src/api/train.ts)
- [Paper Chessformer](https://arxiv.org/abs/2605.19091) e [Maia3](https://github.com/CSSLab/maia3)

Maia3 è basato su Transformer/Chessformer. Il riferimento iniziale a una CNN riguarda le precedenti generazioni. L'app usa direttamente `maia3_simplified.onnx` distribuito dal sito e il relativo runtime JavaScript/WASM: non richiede addestramento né conversioni Python.

## Flusso personalizzato

1. Gioca con Maia oppure importa una tua partita PGN, indicando il colore.
2. Stockfish confronta le tue mosse con alternative, sempre dalla prospettiva del giocatore che decide.
3. Le tre decisioni più critiche sopra soglia diventano esercizi personali con posizione, storia precedente e provenienza.
4. Risolvi la decisione come Puzzle oppure riparti dalla stessa posizione come Drill contro Maia.
5. Conserva separatamente primo tentativo, aiuti, tentativi successivi e ripassi programmati.
6. Il piano giornaliero propone ripasso, pratica contro Maia e revisione. Le future verifiche su posizioni nuove misureranno il trasferimento.

## Implementato in questa versione

### Drill

- Catalogo: nove famiglie di aperture con 92 linee e il finale re e torre contro re. Dall'11 novembre 2026 le aperture hanno anche il ripasso delle mosse di teoria (`backend/opening_lines.py`, vedi [aperture.md](aperture.md#drill-delle-aperture-e-ripasso-delle-linee)). I vecchi drill `italiana`, `siciliana`, `caro-kann` e `gambetto-donna` restano avviabili per identificativo (piani del tutor), ma non compaiono più nel catalogo.
- Posizioni personali ricavate dagli esercizi creati nelle revisioni. Il colore coincide con chi doveva decidere nella partita originale.
- **Converti il vantaggio**: partite contro Maia vincenti e non vinte, rigiocate fino in fondo (`convert:<id partita>`, vedi [converti-vantaggio.md](converti-vantaggio.md)).
- **Fine della teoria**: fino a tre drill dall'ultima posizione di teoria della partita più recente di un'apertura del tuo repertorio, prima quelle da curare e poi le più giocate; colore e mosse precedenti sono quelli della tua partita (`opening:<id partita>`, vedi `docs/aperture.md`).
- Il catalogo si apre sempre per primo, con le Aperture in cima, poi le posizioni critiche e i finali; un drill o un ripasso in corso si riprende da **Riprendi il drill** o **Riprendi il ripasso**.
- Livello Maia, colore dove applicabile e durata da 3 a 20 decisioni del giocatore (10 predefinite, come su Maia Chess) o senza limite (`target` 0).
- Conservazione della storia precedente alla posizione, utile per ricostruzione, arrocco, en passant e ripetizioni.
- Risposte campionate dalla distribuzione Maia sulle mosse legali, senza sostituzione silenziosa con un altro motore.
- Fine al numero previsto di decisioni o al termine della partita; l'ultima decisione può chiudere il drill prima della risposta del bot. Al traguardo il drill si può prolungare senza limite o chiudere con la valutazione; **Termina e valuta** lo chiude anche prima (`POST /api/games/{id}/drill/target`). Alla chiusura l'analisi Stockfish parte da sola e la pagina mostra la **Valutazione del drill** (vedi [aperture.md](aperture.md#la-valutazione-del-drill)).
- Revisione Stockfish delle sole decisioni effettivamente giocate nel drill: la sequenza preparata non contribuisce ai risultati.
- Motivazione delle proposte: provenienza da un errore personale oppure presenza della sequenza iniziale nelle partite libere/importate. Il repertorio lo giudicano regole fisse su partite e analisi Stockfish (`docs/aperture.md`), non il tutor.

### Puzzle

- Generazione dalle posizioni critiche delle proprie partite, senza soluzione nell'elenco iniziale degli esercizi.
- Nuova valutazione della mossa scelta: accettate alternative che perdono meno di 70 centesimi di pedone rispetto alla migliore mossa di Stockfish, a budget limitato (`PUZZLE_TOLERANCE_CP` in `backend/mistakes.py`). È una regola del prototipo, non quella dichiarata del sito Maia.
- Nessuna soluzione mostrata automaticamente dopo un errore; sono possibili altri tentativi, indizio generale e richiesta esplicita della soluzione.
- Sessione persistente e versione del tentativo per evitare doppie registrazioni.
- Primo tentativo senza aiuti distinto da tentativi successivi, sessioni assistite e pratica anticipata.
- Ripasso dopo 4 ore, 1, 3, 7, 14, 30, 90 e 180 giorni in base ai successi indipendenti consecutivi (`INTERVAL_HOURS` in `backend/training_schedule.py`). Errori o aiuti nella prima prova azzerano la serie e la nuova verifica indipendente attende quattro ore. La pratica anticipata non aumenta la serie né rinvia il ripasso.
- Un puzzle per posizione (`store_exercise` in `backend/main.py`, chiave EPD senza contatori): lo stesso errore in un'altra partita riporta in scadenza il puzzle esistente e azzera la serie, invece di crearne una copia; le occorrenze stanno in `exercise_sources`.
- Dopo 3 successi indipendenti di fila (`MASTERED_STREAK`) il puzzle è imparato (`retired = 'mastered'`) ed esce dalla rotazione finché l'errore non si ripete in partita.
- Nascono puzzle solo dalle decisioni `puzzle_worthy`: errore da 1,80 (`ERROR_CP`) o matto mancato. A ogni avvio `retire_obsolete_exercises` ritira (`retired = 'obsolete'`) i puzzle le cui occorrenze, rigiudicate da `load_analysis` con la regola attuale, non lo sono più.
- **Solo puzzle che si capiscono** (`backend/clarity.py`, dal 21 novembre 2026). Una posizione diventa puzzle solo se, entro 3 mosse di chi risolve (`PLIES = 6` semimosse, più le catture che seguono subito, così il conto non si ferma a metà di uno scambio), la soluzione fa concretamente meglio della mossa più forte che il puzzle rifiuterebbe. Concretamente significa:
  - un matto in 3 al massimo;
  - almeno 2 pedoni di materiale in più (`LOSS`: un pezzo per un pedone è un pezzo perso).

  Se la soluzione vince materiale, deve vincerne almeno 3 pedoni (`GAIN`: un pezzo, oppure la qualità e un pedone). Altrimenti il puzzle è chiaro solo come difesa, cioè quando la mossa sbagliata perde almeno 2 pedoni o subisce un matto.

  Un matto più lento non salva la mossa rifiutata: se c'è un matto in 1, il puzzle è trovarlo.
  Nel tentativo, però, una mossa rifiutata che dà comunque matto non è presentata come confutata: la risposta porta `slowerMate` (le mosse del suo matto) e il pannello dice che c'è un matto più rapido, con la variante intera fino al matto nel riquadro «Idea già provata» (dal 9 dicembre 2026; prima il riquadro tagliava la linea a 4 semimosse e chiamava «confutazione» il matto in 4 di 34.h7 nel puzzle #78-34B). Allo stesso modo, dal 13 dicembre 2026, una mossa rifiutata che non dà matto ma resta vinta (almeno +6,00, la franchigia) mentre c'era un matto porta `missedMate` (le mosse del matto mancato): il pannello dice «vince anche questa, ma qui c'è un matto in N» e il riquadro «Idea già provata» intitola la linea «Come continua…», non «La risposta che la confuta». Puzzle #33-22B: 22.Nxe7 restava a +10 contro 22.Nxd6#, e la linea «confutata» finiva a +10,05. Fa eccezione la mossa la cui prima risposta prende un pezzo gratis (Qg8+ Kxg8, Rd2 …Qxe6): resta una mossa sbagliata anche se Stockfish vede ancora la vittoria (`stubborn.gives_away`).

  Per trovare la mossa rifiutata, Stockfish (150.000 nodi a mossa, `NODES`) confronta in una sola ricerca MultiPV la soluzione con le 4 alternative più forti (`CANDIDATES = 5` in tutto). Se le accetta tutte (criterio di `mistakes.accepted`), la mossa sbagliata da confrontare è quella della partita. Se nemmeno quella perde in modo concreto, il puzzle non nasce.

  Il verdetto ha un `kind` tra `mate`, `material` (la soluzione vince materiale) e `defence` (la soluzione salva soltanto ciò che la mossa sbagliata perde), oppure `unclear`. È salvato in `exercises.clarity` come JSON, con le due linee e `v` (`VERSION`).

  `analyze_game` giudica le posizioni prima della transazione di scrittura e salva solo quelle chiare. All'avvio `judge_puzzle_clarity`, sul worker delle analisi, giudica una volta sola i puzzle in rotazione senza un verdetto della versione corrente e ritira quelli non chiari (`retired = 'unclear'`). Restano nello storico e si aprono ancora dal codice.

  Sui 189 puzzle attivi in produzione il 21 novembre 2026 ne restavano 80 nella prova (82 al primo avvio in produzione, per i casi al limite): 33 matti, 22 con guadagno di materiale e 25 difese. Il #47-15B resta (Qxg7 vince la torre h8); il #46-16B e il #40-10B escono. Le ricerche a nodi limitati non sono deterministiche: un caso al limite può cambiare verdetto fra due ricerche, ma quello salvato non viene rifatto.
- **Le mosse sbagliate sono quelle che giocheresti** (`clarity.tried`, regola versione 2, dal 21 novembre 2026). Con Maia disponibile, i tentativi da confrontare con la soluzione non sono più la mossa rifiutata più forte per Stockfish, ma la tua mossa della partita e le mosse che Maia, al tuo punteggio dei Problemi, dà almeno al 10% (`TRY_SHARE`, al massimo `TRIES` = 4). Ognuna è valutata (150.000 nodi) e classificata:
  - `accepted`: buona quanto la soluzione;
  - `stands`: rifiutata da Stockfish solo in profondità, quindi accettata anche nel puzzle (vedi sotto);
  - `falls`: concretamente peggiore entro tre mosse (`clarity.kind`: matto, oppure la soluzione vince almeno `GAIN` pedoni, oppure il tentativo perde almeno `LOSS` pedoni che la soluzione salva).

  La posizione diventa puzzle se almeno un tentativo cade: c'è una trappola concreta in cui un giocatore del tuo livello entra. Il tipo (`mate`, `material`, `defence`) viene dal primo tentativo che cade, a partire dalla mossa della partita. I tentativi sono salvati in `exercises.clarity.tries`. Senza Maia resta la regola della versione 1 (`clarity.strongest`).

  All'avvio `judge_puzzle_clarity` rigiudica una volta sola i puzzle attivi e quelli usciti come `unclear`: chi passa la regola nuova torna in rotazione. Sui 189 puzzle di produzione la prova in locale (Maia a 1145) ne tiene 118 (33 matti, 25 materiale, 60 difese) contro gli 80 della versione 1: ne tornano 43, quasi tutti difese in cui la mossa della partita perde materiale entro tre mosse, e ne escono 5, in cui la mossa della partita sbaglia solo in profondità e nessun tentativo tipico cade. Il #40-10B torna (Bg2 e O-O-O perdono il cavallo inchiodato), il #46-16B resta fuori.
- **Regola 3: le tue abitudini e la soluzione degli indizi** (`clarity.tried` con `solution` e `habits`, `VERSION` 3, dal 22 novembre 2026). Il riesame dei dati di produzione del 22 novembre (529 tentativi su 301 puzzle) ha mostrato due difetti.
  - **Soluzione:** in 15 puzzle attivi il motivo era stato verificato su una mossa diversa da quella spiegata dagli indizi (#40-11B: O-O-O invece di f4; #65-23B: Kc2 invece di Re3). Ora il giudizio parte dalla soluzione salvata (`exercises.solution.move`, altrimenti `best_move`; alla creazione la migliore dell'analisi), purché Stockfish la accetti contro la sua prima scelta e non sia un matto più lento di quello che trova.
  - **Abitudini:** 59 errori su 300 ripetevano una mossa già confutata in una sessione precedente. Le mosse sbagliate giocate in almeno `HABIT_SESSIONS` = 2 sessioni sulla stessa posizione (`main.judge_exercise`, da `puzzle_history.wrong_moves`) diventano tentativi con `habit: true`, valutati prima di quelli di Maia. Una che cade è la trappola del puzzle; una che regge (`clarity.holds`, lo stesso criterio di `stands`) è accettata anche al tentativo; una rifiutata che entro tre mosse non perde nulla di concreto è `hidden` e rende il puzzle `unclear` con `reason: 'habit'`: il puzzle non può mostrarti perché la tua mossa abituale è sbagliata. Quando un tentativo ripete una mossa di una sessione precedente (`repeated`), `judge_later` rigiudica il puzzle sul worker delle analisi.

  All'avvio, come per le versioni precedenti, `judge_puzzle_clarity` rigiudica una volta i puzzle attivi e quelli `unclear`.
- **Il primo indizio dopo il secondo errore** (dal 22 novembre 2026). Nei dati di produzione 209 secondi tentativi su 270 arrivavano entro 20 secondi dal primo errore e solo il 21% era giusto: si provava a caso. Dal secondo tentativo sbagliato di una sessione senza indizi l'interfaccia chiede da sola il primo indizio (`AUTO_HINT_AFTER` in `App.tsx`, la stessa chiamata di **Chiedi un indizio**) e lo introduce con la nota `.puzzle-auto-hint`. I tentativi successivi sono con aiuto; il primo tentativo, l'unico che conta per i ripassi, è già registrato. Nella nota **Idea già provata** la confutazione è aperta subito.
- **Tentativi che reggono** (`clarity.stands`, dal 21 novembre 2026). Un tentativo che `mistakes.judge` rifiuta è comunque accettato se, entro lo stesso orizzonte (`PLIES` semimosse più le catture che seguono), il tentativo non cade (`clarity.kind`) e non regala almeno `LOSS` pedoni che la soluzione tiene (`clarity.loses`: basta che la soluzione stia almeno un pedone meglio, perché può essere un pedone sotto all'orizzonte e riprenderlo subito dopo, come e4 dxe4 … Nxe4 nel #90-9B), e se resta vincente (almeno `WINNING` = +2,00 sulla scala limitata) o perde meno di `CLOSE` = 1,50 contro la migliore. Vale anche nella pratica libera. La risposta di `/attempts` ha `alternative` (la mossa di Stockfish) e il pannello mostra «Regge: entro tre mosse non perde nulla. Stockfish preferiva …». Caso d'origine: puzzle #90-9B (9.e4 contro …Nxf2, la forchetta delle torri). Be3 (+3,00 contro +6,26) difende f2 come e4 e veniva rifiutata; f3 e Bh3 restano sbagliate perché perdono la qualità.
- `listed_exercises` mette in lista i puzzle mai tentati solo entro `new_puzzle_quota` (limite delle nuove posizioni meno i puzzle tentati per la prima volta oggi, nel fuso del piano; `CHESS_COACH_NEW_PUZZLE_LIMIT` lo sostituisce nelle prove), i più costosi per primi; `GET /api/profile` riporta `newWaiting`. Dal 22 novembre 2026 anche i ripassi hanno un tetto: fra i puzzle già tentati e scaduti ne offre al massimo `review_puzzle_quota` al giorno (`training_schedule.REVIEW_LIMIT` = 15, `CHESS_COACH_REVIEW_LIMIT` lo sostituisce, meno i puzzle già tentati prima di oggi e ritentati oggi), nell'ordine della lista: prima i mai mostrati, poi quelli visti meno di recente. Un puzzle aperto oggi resta in lista. Gli altri sono contati in `reviewsPostponed` del profilo e la lista lo dice. Il 22 novembre in produzione tutti i 110 puzzle attivi erano scaduti, alcuni dal 18 ottobre. Ogni puzzle ha una `phase` (`opening`, `middlegame`, `endgame`) per i filtri dell'interfaccia.
- Le sessioni aperte vengono riprese per impedire che una ricarica azzeri il primo tentativo.
- A puzzle chiuso, **Gioca da qui** avvia una partita contro Maia dalla posizione del puzzle; prima della chiusura non è disponibile, per non anticipare il tentativo.
- Dopo una mossa corretta compare anche **Continua da qui contro Maia**: la partita parte dalla posizione sulla scacchiera, dopo la tua mossa, e risponde subito Maia. Non compare se la mossa chiude la partita (per esempio un matto).
- A puzzle chiuso, **↺ Riprova da capo** riporta la scacchiera alla posizione iniziale per rigiocarla: `POST /api/exercises/{id}/practice` applica lo stesso criterio del tentativo senza registrare nulla (né tentativi né ripassi) e risponde 409 finché la sessione è aperta.

### Profilo e piano

SQLite conserva partite, revisioni, posizioni, sessioni Drill, sessioni Puzzle e tentativi. Il profilo mostra frequenza dei temi negli esercizi, scadenze e successi indipendenti. Il piano attuale è una struttura di 25 minuti con quantità di ripassi adattata ai dati, non ancora un ottimizzatore pedagogico.

I temi automatici sono intenzionalmente limitati: calcolo/mosse candidate e minacce di matto. Non è implementato un classificatore affidabile di inchiodature, strutture pedonali o errori strategici.

## Estensione del tutor: progetto successivo

### Evidenze e competenze

Introdurre `decision_events`, `skill_evidence`, `skill_state`, `training_items`, `training_sessions`, `plans` e `transfer_checks`. Ogni evidenza deve contenere giocatore, colore, posizione e storia, origine, tema e confidenza del classificatore, difficoltà, tempo impiegato, aiuti, risultato, versione dei motori e budget di analisi.

Una frequenza elevata di errori può dipendere dalle opportunità: dividere gli errori per occasioni reali dello stesso tema e stratificare per difficoltà e fase. Separare partite libere, Drill già conosciuti, Puzzle nuovi e ripassi. Evitare di contare più volte la stessa posizione o posizioni quasi identiche della stessa partita.

Per ogni competenza mantenere una distribuzione di incertezza, non soltanto un punteggio. Iniziare con un modello beta-binomiale documentato, poi stimare difficoltà e abilità con un modello calibrato su dati sufficienti. Il rating inserito in Maia descrive un gruppo di giocatori: non è la probabilità individuale di risolvere un esercizio.

### Selezione motivata degli esercizi

Selezionare prima i ripassi scaduti, poi una combinazione di temi prioritari e posizioni nuove. Proposta da validare: 50% ripasso, 30% trasferimento su posizioni non viste, 20% repertorio/tecnica scelta dal giocatore. Consentire all'utente di cambiare obiettivo e tempo disponibile.

Priorità iniziale: impatto scacchistico × frequenza normalizzata × rilevanza per il repertorio × necessità di ripasso. Penalizzare duplicati e ripetizioni recenti; valorizzare informazione nuova quando l'incertezza è alta. Questi pesi sono una scelta da sperimentare, non un risultato del paper Maia.

### Drill avanzati

- Repertorio importato da PGN e distribuzione reale delle aperture del giocatore.
- Obiettivi verificabili: sviluppo, sicurezza del re, conservazione del vantaggio, piano di finale. Verificatori espliciti per obiettivo; Stockfish da solo non certifica la comprensione del piano.
- Maia come avversario plausibile e Stockfish come verifica. Per posizioni a pochi pezzi, integrazione opzionale Syzygy per risultati esatti.
- Progressione guidata, poi condizioni variate: cambio di risposta Maia, posizione simile ma nuova, colore o ordine di mosse quando sensato.
- Confronto a distanza con la prima sessione, stessa difficoltà e condizioni di aiuto comparabili.

### Puzzle avanzati

- Generatore di varianti tattiche a più mosse con albero di risposte verificate, non semplice confronto della prima mossa.
- Filtrare posizioni instabili aumentando profondità/budget e verificando alternative equivalenti. Registrare esiti incerti senza penalizzare il giocatore.
- Catalogo esterno con licenza e provenienza verificate per il primo utilizzo e i test su posizioni mai viste.
- Indizi progressivi: tema → pezzi coinvolti → mossa candidata → soluzione. Ogni livello è un aiuto distinto.
- Misurare tempo, sicurezza dichiarata e qualità della spiegazione separatamente dal risultato scacchistico.

### Tutor conversazionale opzionale

Un modello linguistico può spiegare solo fatti e varianti forniti dai verificatori. Non deve inventare motivi tattici o giudicare legalità. Aggiornamento: la revisione guidata DeepSeek è ora disponibile su richiesta; dettagli in `tutor-deepseek.md`. Il piano base rimane deterministico e le ipotesi del tutor non aggiornano automaticamente le competenze. Il piano futuro deve permettere spiegazioni correggibili e mostrare da quale partita arriva ogni suggerimento.

## Criteri di accettazione delle estensioni

| Area | Verifica richiesta |
|---|---|
| Scacchi | Legalità, orientamento nero, promozioni, en passant, arrocco, matto/stallo e storia conservata |
| Personalizzazione | Proposte diverse su profili diversi, spiegabili con evidenze reali |
| Puzzle | Alternative equivalenti accettate; aiuti e retry non trasformati in successi indipendenti |
| Drill | Solo decisioni nuove valutate; obiettivi e numero di decisioni rispettati |
| Apprendimento | Miglioramento su posizioni nuove e a distanza, con incertezza e difficoltà controllate |
| Persistenza | Ripresa dopo ricarica, niente duplicati, dati esportabili |
| Motori | Identità, versione, budget e asset verificabili; niente fallback nascosti |

## Limiti attuali

Applicazione personale locale senza account, sincronizzazione cloud o multiplayer. I job di analisi in corso vanno riavviati dopo il riavvio del server. Le analisi finite e i dati del giocatore persistono. Il modello browser usa i canali dei pezzi; il motore delle regole applica separatamente i vincoli di legalità. Le analisi a budget finito non sono dimostrazioni matematiche e la soglia in centesimi di pedone è una prima approssimazione.

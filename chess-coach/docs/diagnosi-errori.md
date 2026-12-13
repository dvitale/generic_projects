# Diagnosi prima della soluzione

Data: 18 ottobre 2026. Descrive la diagnosi che compare quando chiedi la soluzione in **Problemi** e **Blunder prevention**, come viene classificata e dove si leggono i risultati.

**Puzzle, dal 13 dicembre 2026:** il questionario non c'è più. Le domande (valutazione, minaccia, candidata scartata, ostacolo) non aiutavano a vedere la mossa mancata. **Mostra soluzione** chiude subito il puzzle e, sotto la variante di riferimento, il riquadro **Perché funziona** dà il tipo di soluzione con la stessa spiegazione e lo stesso consiglio della diagnosi (`SolutionNote` in `web/src/FailureDiagnosis.tsx`; il server la manda nella risposta di `POST /api/exercises/{id}/reveal`, campo `solution`). Le diagnosi dei Puzzle già salvate restano in Progressi; l'API `/api/diagnoses` accetta ancora `kind: "puzzle"`.

## Perché

"Non ho trovato la mossa" può avere cause diverse: la mossa buona non era fra le candidate, oppure l'avevi vista e scartata per un calcolo sbagliato, oppure davi la posizione per persa, o temevi una minaccia che non c'era. Rispondere a tre domande prima di vedere la soluzione permette di separare questi casi e di seguirli nel tempo.

## Il flusso

Il pulsante **Mostra soluzione** (in Blunder prevention **Mostra una mossa sicura**) apre il riquadro **Cosa vedevi?** al posto della soluzione:

1. **Come valuti la posizione?** Le cinque fasce di *Valuta la posizione* (forte svantaggio … forte vantaggio), quanto sei sicuro e, se è la tua impressione, **Mi sembra già persa**.
2. **Quale minaccia temi?** Si indica muovendo un pezzo dell'avversario su una scacchiera dedicata (la stessa posizione con il tratto all'avversario), oppure **Non vedo minacce**. Sotto scacco la domanda non compare.
3. **Quale mossa avevi considerato e scartato?** Facoltativa: si muove sulla scacchiera e si sceglie il motivo (materiale, matto o attacco, calcolo incompleto, inconcludente, altro). Le mosse già provate e respinte nella sessione contano da sole fra le candidate: il riquadro le elenca, la domanda diventa **Quale altra mossa…?** e la scacchiera offre solo le mosse non ancora provate. Il server le legge dai tentativi salvati (nei Problemi, quelli della mossa in corso).

4. **Cosa ti bloccava?** Facoltativa: candidate inconcludenti (niente scacchi, catture o minacce utili), candidate finite (le hai provate tutte e nessuna funziona, dal 19 novembre 2026), nessun piano, varianti troppo difficili da calcolare, timore delle risposte avversarie. Serve soprattutto nelle posizioni di vantaggio, dove la difficoltà non è la paura ma il non trovare nulla che concluda.

**Confronta e mostra la soluzione** salva la diagnosi e poi mostra la soluzione come prima. **Salta: mostra subito** mostra la soluzione senza diagnosi, ed è sempre disponibile, anche se il server non risponde. **Torna alla posizione** chiude il riquadro e permette di continuare a cercare.

La diagnosi non cambia rating, successi indipendenti né calendario dei ripassi: arriva quando l'esercizio è già fallito o assistito. Una sola diagnosi per sessione; le richieste ripetute restituiscono quella salvata.

## Classificazione

Decide Stockfish con regole fisse, non l'LLM. Il server ricostruisce la posizione dalla sessione aperta (non accetta una FEN dal browser) e analizza a 150.000 nodi per ricerca. Ci sono due assi.

**Ricerca**, sempre una delle due:

| Categoria | Regola |
|---|---|
| Soluzione non vista | Nessuna candidata, oppure la candidata non soddisfa il criterio della modalità. Le mosse provate e respinte compaiono nella spiegazione («Hai provato Qg8+, che non risolve…») ma non cambiano la categoria |
| Vista ma scartata | La candidata soddisfa il criterio della modalità: l'avevi trovata e l'hai respinta |

Il criterio è quello della modalità: nei Problemi la mossa della soluzione o qualsiasi matto; nei Puzzle una perdita inferiore a 0,70 rispetto alla migliore, con la franchigia di ±6,00 e senza mancare un matto in 1–2 (vedi [Giudizio delle mosse](giudizio-mosse.md)); in Blunder prevention una mossa diversa da quella della partita che perda meno di 20 punti di punteggio atteso rispetto alla migliore, senza matto contro (vedi [Blunder prevention](blunder-prevention.md)).

**Lettura della posizione**, una o più:

| Categoria | Regola |
|---|---|
| Troppo pessimista | La tua fascia è almeno due gradini sotto quella di Stockfish, oppure la davi per persa con valutazione ≥ −1,00 |
| Troppo ottimista | La tua fascia è almeno due gradini sopra |
| Minaccia non vista | Dando la mossa all'avversario (mossa nulla), la sua risposta migliore toglie almeno 2,00 e lascia al massimo +1,00, e la minaccia indicata non è concreta |
| Minaccia fantasma | La minaccia indicata, giocata dopo la mossa nulla, non toglie almeno 1,50 |
| Lettura corretta | Nessuno dei casi precedenti: il punto debole è il calcolo della sequenza |

**Tipo di soluzione**, dal 27 ottobre 2026 (`rule_version` 2): descrive la prima mossa della variante di Stockfish, la soluzione di riferimento. Le regole sono controllate nell'ordine della tabella, con un'eccezione: dal 19 novembre 2026 (`SOLUTION_RULES` 2), se la minaccia dell'avversario toglie almeno 3,00 o è un matto (`URGENT_CP`), la profilassi viene prima della mossa tranquilla con una minaccia, e la soluzione è marcata come urgente (`urgent`). Nei puzzle 96-22B (f3 contro …Qg2#) e 2-9B (…Qxh2#) la soluzione era classificata come mossa tranquilla o come miglioramento, e il primo indizio spingeva ad attaccare.

| Tipo | Regola |
|---|---|
| Soluzione forzante | La mossa dà scacco, cattura o promuove |
| Mossa tranquilla con una minaccia | Altrimenti: se dopo la mossa il giocatore potesse muovere di nuovo (mossa nulla dell'avversario), la sua migliore continuazione è uno scacco, una cattura o una promozione e guadagna almeno 1,50, oppure accorcia il matto. È la minaccia che l'avversario deve parare |
| Profilassi | Altrimenti: la minaccia dell'avversario (la sua mossa migliore con una mossa libera) toglieva almeno 1,50, e giocata dopo la soluzione ne recupera almeno 1,50. Se dopo la soluzione la minaccia non è più legale (linea chiusa, attaccante catturato) conta come fermata, con la valutazione della soluzione stessa: prima la regola la saltava e la soluzione finiva fra i miglioramenti. La spiegazione aggiunge il perché sulla scacchiera quando la soluzione si mette sulla linea di un alfiere, una torre o una donna avversari (`diagnosis.blocked`, campo `blocked`): «c5 chiude la linea dell’alfiere in a7, che non arriva più a d4, e3 e f2, accanto al tuo re» (puzzle 16-25B). Si sceglie il pezzo che perde più case accanto al tuo re o occupate dai tuoi pezzi; le diagnosi già salvate lo ricevono in lettura |
| Contrattacco | Dal 22 novembre 2026 (`SOLUTION_RULES` 3): è una profilassi in cui la minaccia resta legale dopo la soluzione, e la risposta di Stockfish non riprende sulla casa della presa ma dà scacco o cattura altrove (`diagnosis.answer`, campo `reply`). Puzzle 89-14B: il pedone d4 attacca alfiere e3 e cavallo c3; Qf3 li lascia in presa, ma a …dxe3 segue Qxc6+ con la torre a8 dietro. Prima l'indizio diceva «Profilassi» e nominava solo …dxe3, così sembrava che bastasse salvare l'alfiere |
| Miglioramento posizionale | Nessuno dei casi precedenti. La spiegazione riporta il pezzo mosso, la variazione della portata dei pezzi, colonne aperte e case centrali, e se nella variante il guadagno concreto (prima cattura, scacco o promozione del giocatore) arriva entro otto semimosse |

**Forchetta nella minaccia** (`diagnosis.fork`, campo `fork`, dal 22 novembre 2026): per la profilassi e il contrattacco si guarda se il pezzo della minaccia attacca insieme due o più tuoi pezzi che valgono almeno un pezzo leggero (re compreso), già ora (il pedone d4 del puzzle 89-14B) o dopo la sua mossa (…Nxf2 contro le torri d1 e h1 nel 90-9B). Indizio e spiegazione lo dicono: «Il pedone in d4 attacca insieme il cavallo in c3 e l’alfiere in e3: spostandone uno, perdi l’altro». La profilassi urgente (matto o almeno 3,00) ha ora il titolo **Difesa**.

Le soluzioni già salvate di tipo tranquilla con minaccia, miglioramento o profilassi, classificate con regole precedenti, sono ricalcolate alla prima lettura (indizio, soluzione, analisi delle lacune); motivo, mossa che tenta e candidate restano.

Il risultato mostra un riquadro **La soluzione: …** con la spiegazione e il modo di cercare quel tipo di mossa. Se avevi risposto «candidate inconcludenti» o «nessun piano» e la soluzione è tranquilla, il riquadro lo collega alla tua risposta: cercavi mosse dirette, ma servivano un'altra domanda. Con una lettura corretta e una soluzione non forzante, il consiglio non rimanda più al calcolo delle sequenze ma al tipo di mossa. Le diagnosi della versione 1 non hanno il tipo di soluzione e restano come erano.

Le fasce sono quelle di *Valuta la posizione*: equilibrio fra −1 e +1, forte vantaggio o svantaggio da ±3. Sotto il risultato, **Da dove vengono i punti** scompone il punteggio di Stockfish in materiale attuale, materiale alla fine della variante, punteggio atteso e resto (`backend/points.py`, campo `points` della diagnosi). Quando la posizione è un matto forzato, qualunque minaccia che lo cancella risulta concreta, anche se il risultato resta favorevole: per esempio, nel problema 007mr la spinta a3 del Bianco apre la casa a2 e smonta il matto sulla traversa.

## Indizi dei Puzzle

Nei Puzzle delle tue partite **Chiedi un indizio** non ripete più il metodo generale («cerca scacchi, catture e minacce»), che chi chiede aiuto ha già applicato. Usa la stessa classificazione della soluzione (`diagnosis.solution_of`, `diagnosis.hints`) e la rivela a scala:

1. **Tipo di mossa:** forzante, dicendo se è uno scacco, una cattura o una promozione e invitando a ricalcolare la risposta che sembrava sufficiente; mossa tranquilla con una minaccia («se potessi muovere due volte di fila, che cosa giocheresti?»); contrattacco («Difendere non basta: cerca una minaccia più forte della sua, uno scacco o un attacco a un pezzo più importante. Se poi il Nero prende, la tua risposta vale più della sua presa»); profilassi, con l'idea dell'avversario già scritta (o la forchetta che minaccia, quando c'è): «Se toccasse al Nero, Stockfish giocherebbe 25… f5 26. Qd3 Kh7 27. Qc3 Qh4. Cerca la mossa che rende quell’idea meno efficace» (prime cinque semimosse della sua linea con una mossa libera; prima l'idea compariva solo nell'ultimo indizio e il primo restava generico). Se la minaccia è urgente, l'indizio la mette davanti a tutto: «Prima di cercare la tua mossa, guarda quella del Nero: minaccia matto. Se toccasse al Nero, Stockfish giocherebbe 22… Qh1#. Cerca la mossa che lo impedisce»; miglioramento di un pezzo.
2. **Motivo**, quando si riconosce (`diagnosis.motif`): il nome del motivo tattico, come nei Problemi. La soluzione è la risposta all'ultima mossa dell'avversario, quindi la stessa verifica delle spiegazioni degli errori (`explain.refutation`: forchetta, inchiodatura, infilata, attacco di scoperta, pezzo intrappolato, pezzo in presa o lasciato senza difesa) legge la linea della soluzione dal lato dell'avversario. Serve che la linea vinca almeno 2 punti di materiale; il motivo diventa un tema Lichess (`fork`, `pin`, `skewer`, `discoveredAttack`, `trappedPiece`, `hangingPiece`) e resta in `exercises.solution` (campo `motif`). Senza mossa precedente o senza un motivo verificato il livello manca.
3. **La mossa che tenta** (`diagnosis.tempting`): Maia, al livello del tuo rating Problemi (fra 600 e 2600), propone le sue tre mosse più probabili; la prima che non è la soluzione, che sceglierebbe almeno il 10% dei giocatori e che perde almeno 10 punti di punteggio atteso secondo Stockfish (60.000 nodi, soglia d'errore del paper Queen) diventa l'indizio: «La mossa che viene più naturale è Qg8+: al tuo livello la sceglierebbe circa un giocatore su 3. Non funziona…». Il perché viene da `explain.py` solo con i motivi che non nominano la soluzione (pezzo in presa, forchetta, inchiodatura…); altrimenti confronta l'esito a parole («con la mossa giusta sei in forte vantaggio, dopo Qg8+ la posizione è in equilibrio»), cita la prima risposta e aggiunge una **nota sul materiale** (`diagnosis.material_note`). La nota confronta il materiale alla fine della linea sbagliata con quello di ora e con quello alla fine della linea della soluzione. Quando i due bilanci coincidono lo dice: «Non è una questione di materiale: la differenza è nella posizione, cioè nell'attività dei pezzi e nei pedoni deboli». Dal 21 novembre 2026 la mossa scelta e la soluzione sono ricercate di nuovo con 240.000 nodi, e le linee sono allungate ad almeno 10 semimosse (`Evaluator.extend`). Nel puzzle #46-16B la linea salvata era «Qxb7 a5»: una sola risposta tranquilla, e nemmeno la migliore. Le mosse che tentano salvate prima (senza `v: 2`) si rifanno al primo indizio richiesto. Lo stesso allungamento vale per la confutazione di ogni tentativo sbagliato nei Puzzle, mostrata e salvata in `training_mistakes`. **Mostra** riproduce in una finestra la sola linea confutata, mai quella della soluzione. Senza Maia, o senza una mossa che risponda ai criteri, il livello manca. Il risultato resta in `exercises.solution` (campo `tempting`).
4. **Mosse candidate** (`diagnosis.candidates`, idea 4 del paper Queen): «La soluzione è una di queste mosse: Kf7, Qg7 o Qg8+. Per ognuna cerca la risposta più forte dell'avversario: le altre 2 non reggono.» Le mosse sbagliate vengono, in quest'ordine, dalla mossa che tenta, dalle quattro migliori di Stockfish e dalle sei più probabili di Maia al tuo livello (almeno il 2%); ciascuna deve perdere almeno 10 punti di punteggio atteso rispetto alla soluzione, misurati nella stessa ricerca (`Evaluator.rank`), così una sola mossa funziona. Ne bastano una o due; sono in ordine alfabetico, perché la posizione nell'elenco non dica nulla. Senza mosse sbagliate da proporre (per esempio quando quasi tutto vince) il livello manca. Il risultato resta in `exercises.solution` (campo `candidates`).
5. **Dove guardare:** il pezzo che muove, evidenziato sulla scacchiera; per la profilassi anche il pezzo avversario da frenare, quando la soluzione ne chiude la linea («Il pezzo avversario da frenare è l’alfiere in a7»).

Dopo l'ultimo livello il pulsante si disattiva: resta la mossa da provare o la soluzione. Qualsiasi indizio rende l'esercizio assistito, come prima. La classificazione si calcola una volta per esercizio (`exercises.solution`, con l'indicatore di finale) e resta anche nella sessione (`puzzle_sessions.solution`) quando chiedi un indizio o la soluzione. Alimenta le lacune ricorrenti e i percorsi di studio: vedi [`lacune-studio.md`](lacune-studio.md). Se la posizione non ha una soluzione classificabile resta l'indizio generale. Ogni tentativo registra l'ultimo indizio visto, e Progressi mostra dopo quale indizio il tentativo successivo è ancora sbagliato: vedi [`lacune-studio.md`](lacune-studio.md#indizi-che-non-bastano-ed-errori-che-ripeti).

## Dati

Tabella SQLite `failure_diagnoses`, una riga per sessione (`UNIQUE(kind, session_id)`): modalità, esercizio, FEN, risposte grezze (`answer`), prove del motore (`evidence`), categoria di ricerca, categorie di lettura, temi Lichess (solo Problemi) e `rule_version`. Le risposte grezze permettono di riclassificare lo storico quando cambiano le regole. Fa parte del backup SQLite e non viene inviata a servizi esterni.

API locali:

- `POST /api/diagnoses/context`: posizione, mosse legali del giocatore e dell'avversario (con SAN) e l'eventuale diagnosi già salvata. Richiede la sessione aperta.
- `POST /api/diagnoses`: salva e classifica. Risponde 409 se la sessione è già chiusa e 422 se una mossa non è legale.
- `GET /api/diagnoses/summary`: riepilogo per Progressi.

## Monitoraggio

**Progressi → Diagnosi degli errori** mostra:

- la frequenza di ogni categoria nelle ultime 30 diagnosi, confrontata con le 30 precedenti;
- fra le soluzioni non viste delle ultime 30 diagnosi, quante erano forzanti, tranquille con minaccia, profilassi o miglioramenti;
- la categoria più frequente, con un'indicazione su cosa allenare;
- la calibrazione: per ogni livello di sicurezza, quante volte la fascia indicata coincideva con quella di Stockfish;
- per i Problemi, i temi Lichess con almeno tre diagnosi, divisi fra soluzione non vista, scartata e lettura errata.

## Limiti

- Le risposte arrivano dopo l'errore e possono essere razionalizzate.
- Con meno di 20–30 diagnosi le percentuali oscillano molto.
- La mossa nulla misura cosa farebbe l'avversario con una mossa in più. È un'approssimazione: in alcune posizioni (zugzwang, scacco) la domanda non ha senso o non viene posta.
- Stockfish lavora a budget limitato; le soglie sono convenzioni didattiche, non verità.
- Il tipo di soluzione riguarda la prima scelta di Stockfish: nei Puzzle anche altre mosse sono accettate, e una di esse potrebbe essere di tipo diverso. La mossa nulla dà un tempo in più, che vale qualcosa in ogni posizione: per questo una minaccia conta solo se è una mossa forzante con un guadagno chiaro.

## Verifiche

```bash
.venv/bin/python -m pytest tests/test_diagnosis.py -q
cd web && npm run build && npx playwright test tests/problems.spec.ts tests/puzzle-flow.spec.ts
```

I test backend coprono il tipo di soluzione su quattro posizioni (Rd8# forzante, Qd4 che minaccia Qxg7#, la casa di fuga h3 contro …Ra1+, un arrocco in apertura), la candidata vista e scartata, il pessimismo, la minaccia concreta (…Ra6+ che infilza re e donna in Blunder prevention) e quella fantasma, la diagnosi unica per sessione, il rifiuto di sessioni chiuse e le mosse già provate nelle tre modalità. I test browser compilano la diagnosi in un Problema e controllano il riepilogo; nei Puzzle verificano che **Mostra soluzione** non apra domande e che **Perché funziona** spieghi la soluzione (anche il contrattacco del #89-14B).

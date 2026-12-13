# Puzzle ostinato

Stato: **realizzato** il 21 novembre 2026 (`backend/stubborn.py`, `GET /api/exercises/{id}/stubborn`,
`web/src/StubbornPuzzle.tsx`). Le tre domande aperte della proposta hanno avuto risposta: soglie confermate, riquadro
anche durante il puzzle, richiamo 1-3-7 giorni al posto della scadenza normale.

## Il problema

Alcuni puzzle si sbagliano molte volte, anche dopo aver visto la soluzione. Mostrare di nuovo la soluzione non aiuta:
dice *che cosa* giocare, non *contro che cosa* gioca quella mossa né perché le altre idee non bastano. Il giocatore
ricorda la mossa per qualche giorno, ma non capisce la posizione.

Due casi reali:

- **#96-22B** (19 novembre 2026): 5 delle 6 mosse sbagliate permettevano …Dg2#, un matto sulla grande diagonale da una
  batteria con l'alfiere in a8. Le mosse erano diverse, la confutazione era sempre la stessa.
- **#40-10B** (21 novembre 2026), 14 tentativi, 9 mosse sbagliate diverse. Posizione
  `rnbqr1k1/ppp2ppp/8/b2pN3/3P4/2P3P1/PP1BQP1P/R3KB1R w KQ - 1 10`, soluzione **10.b4**.
  - Il Ce5 è inchiodato sulla colonna e dalla Te8 (dietro ci sono De2 e Re1), e il Nero minaccia …f6.
  - Sette mosse (Ag2, f4, f3, De3, Df3, Af4, Dh5) perdono il cavallo per …f6 (da −3 a −5,5).
  - Cc6 (giocata due volte) perde la Donna per …Txe2+.
  - **Ae3** è l'idea giusta (l'alfiere si mette fra il cavallo e la Donna), giocata nell'ordine sbagliato. Se l'alfiere
    lascia d2, il pedone c3 resta inchiodato dall'Aa5 al Re, e 10…c5 vince d4 (−1,35).
  - 10.b4 caccia l'alfiere dalla diagonale **con una minaccia**: se 10…f6, 11.bxa5. Dopo 10…Ab6 11.Ae3 il cavallo è
    libero (circa −0,3).

Nei due casi il giocatore non prova cinquanta idee diverse: ripete la stessa svista in tante forme. Nel secondo, in più,
la soluzione è una **mossa preparatoria**, che rende possibile l'idea che il giocatore aveva già trovato.

## Quando si attiva

Un puzzle diventa **ostinato** quando ha almeno **3 tentativi sbagliati in una sessione**, oppure almeno **4 mosse
sbagliate diverse** in totale. I tentativi sono quelli di `training_mistakes` (`kind = 'puzzle'`). Le soglie sono
indicative, come le altre del Piano indizi: vanno verificate sui dati reali.

## Cosa mostra

Un riquadro **«Perché questo puzzle ti blocca»**, sotto l'esito del puzzle. Nella sessione compare dopo il primo
tentativo, così la prima risposta resta indipendente e conta per il ripasso. **Durante** il puzzle mostra solo la parte 1
(i gruppi: cosa difendere, non come). **A puzzle chiuso** (risolto o con la soluzione mostrata) aggiunge le parti 2 e 3.
Ogni parte compare solo se la regola trova qualcosa.

### 1. Le tue mosse, raggruppate per quello che ti costano

Le mosse sbagliate si raggruppano per **la stessa punizione**, non per la prima mossa della risposta. Nel #40-10B,
dopo Dh5 la confutazione comincia con …g6, ma il punto è sempre …f6 e …fxe5.

Regola, sulla linea di confutazione già salvata in `training_mistakes.evidence.actual.pv` (non servono nuove ricerche):

- **matto:** se la confutazione arriva al matto dell'avversario, la chiave è la casa del matto (…Dg2#). Un matto
  del giocatore nella linea non conta;
- **materiale:** altrimenti, la chiave è la prima cattura di un pezzo (non di un pedone) da parte dell'avversario nelle
  prime 10 semimosse, esclusa la ripresa dopo una cattura del giocatore sulla stessa casa: pezzo catturato e casa (il
  cavallo in e5, la Donna in e2). La **leva** è la prima mossa avversaria dopo la quale un suo pezzo attacca quella casa
  (…f6);
- **più lento:** una mossa che porta ancora al matto, solo più tardi, va nel gruppo «vince ancora, ma più lentamente»,
  senza leggere come perdite le catture lungo la linea;
- **vinta:** dal 13 dicembre 2026 una mossa che non dà matto ma resta a +6,00 o più (la franchigia) va nel gruppo «vince
  ancora, ma lascia sfuggire il matto», con la linea come continuazione e non come confutazione, a meno che la prima
  risposta prenda un pezzo gratis (Ng7+ Bxg7 resta «perde il cavallo in g7»). Puzzle #33-22B: Nxe7 e Nxh6 erano «confutate»
  con linee finite a +10. Se il gruppo più grande è questo, la nota sotto il riquadro dice «Le mosse più provate vincono
  comunque, ma qui c’è un matto» (con il gruppo precedente: «un matto più rapido») invece di «rendere innocua la
  risposta più frequente». La prima risposta che prende un pezzo gratis è riconosciuta da `stubborn.gives_away`, la
  stessa regola del pannello del tentativo;
- **resto:** le altre mosse restano a sé, con la prima risposta. Una linea troppo corta che si ferma alla stessa leva
  di un gruppo con perdita nota (Df3 …f6) entra in quel gruppo.

Testo, per esempio: «6 delle tue 9 mosse sbagliate perdono il cavallo in e5 per …f6: Bg2, f3, Qe3, Bf4, f4, Qf3. Il
cavallo in e5 è inchiodato dalla torre in e8 contro la donna in e2.» L'inchiodatura si riconosce nella posizione del
puzzle: un pezzo a lungo raggio avversario sulla stessa linea e, dall'altra parte, un pezzo di valore maggiore o il re.
Ogni gruppo ha **Mostra** per una confutazione rappresentativa. Le mosse sono in notazione inglese, come nel resto
dell'app. Le confutazioni vengono da `training_mistakes`; per i tentativi più vecchi, senza linea salvata, Stockfish
la calcola alla prima apertura.

### 2. Idea giusta, ordine sbagliato

Una tua mossa sbagliata M è un'**idea giusta nell'ordine sbagliato** se, dopo la soluzione e la risposta migliore
dell'avversario, M è accettata da `mistakes.accepted` e perde al massimo 0,30 rispetto alla migliore. Serve una ricerca per ogni mossa
sbagliata diversa: si fa una volta sola e si salva.

Allora si spiega **perché M subito non va**, con regole fisse sulla confutazione di M:

- **inchiodatura scoperta:** dopo M, un tuo pezzo resta inchiodato da un pezzo avversario X (`is_pinned`
  vero dopo M e falso prima). La soluzione attacca o allontana X;
- **pezzo che cade:** la confutazione di M cattura un pezzo che, dopo la soluzione, è difeso o non è più attaccabile;
- **resto:** solo la confutazione, senza un motivo con nome.

Testo, per esempio: «Ae3 è l'idea giusta: libera il cavallo. Giocata subito, però, lascia il pedone c3 inchiodato
dall'Aa5 al Re, e 10…c5 vince d4. b4 caccia prima l'alfiere; dopo 10…Ab6, 11.Ae3 funziona.»

### 3. La soluzione minaccia qualcosa

La regola vale se la soluzione crea una minaccia: con la mossa passata dall'avversario, il guadagno è di almeno 1,50.
Vale anche se la punizione del gruppo principale, giocata comunque dopo la soluzione, ti fa recuperare materiale.

Testo, per esempio: «b4 non difende il cavallo: attacca l'alfiere. Se il Nero gioca comunque …f6, 11.bxa5 recupera il
pezzo. Prima di difenderti, chiediti se puoi creare una minaccia che tolga il tempo all'avversario.»

## Allenamento

- **Richiamo ravvicinato:** dopo ogni successo indipendente un puzzle ostinato torna dopo 1, 3 e 7 giorni
  (`stubborn.HOURS`), al posto degli intervalli normali (4 ore, 1 giorno, 3 giorni…). Al terzo successo di fila è
  imparato ed esce dalla rotazione, come gli altri. Un errore lo riporta subito in lista, con la verifica indipendente
  dopo 4 ore. Con un'idea già provata resta il limite di un giorno.
- **Prima del tentativo:** al ritorno non compare nessun suggerimento. Il riquadro ricompare dopo il primo tentativo.
- **Fase successiva, fuori da questa scheda:** posizioni simili per il motivo del gruppo principale. Si useranno i
  problemi Lichess con il tema `pin`, `defensiveMove` o `intermezzo`, e le lacune di `docs/lacune-studio.md`.

## Dati e costi

- Il raggruppamento usa le confutazioni già salvate: non costa ricerche Stockfish.
- «Idea giusta, ordine sbagliato» e la minaccia della soluzione costano poche ricerche per puzzle (una per mossa
  sbagliata diversa, più una con la mossa passata). Si calcolano alla prima apertura del riquadro e si salvano
  nella tabella `stubborn_puzzles(exercise_id, moves, version, data)`. Si ricalcolano quando arriva
  una nuova mossa sbagliata diversa o quando cambia `stubborn.VERSION` (2 dal 13 dicembre 2026, con il gruppo
  «vinta»: la minaccia della soluzione dipende dal primo gruppo).
- Le classificazioni le decide Stockfish con le regole fisse qui sopra. Il tutor DeepSeek può riformulare il testo,
  ma non decide gruppi né motivi.
- Le perdite si misurano con `review_loss` e `missed_mate`, mai con la differenza grezza dei centesimi.

## Prove

- pytest con il #40-10B ricostruito: gruppo «cavallo in e5» con le 7 mosse e gruppo «Donna in e2» con Cc6. Ae3 va
  riconosciuta come idea giusta nell'ordine sbagliato, con l'inchiodatura di c3, e b4 come mossa che minaccia l'alfiere.
- pytest con una posizione tipo #96-22B: gruppo per matto sulla stessa casa.
- pytest: sotto le soglie il riquadro non compare.
- pytest: il codice del puzzle in più grafie; codice inesistente (404) o non valido (422).
- Playwright (`web/tests/puzzle-stubborn.spec.ts`): apertura dal codice, riquadro assente prima del primo tentativo,
  gruppi dopo un errore, letture complete dopo **Mostra soluzione**, messaggio per un codice inesistente.

## Aprire un puzzle dal codice

Sopra l'elenco «Da ripassare», il campo **Codice del puzzle** apre qualunque puzzle, anche non in scadenza o imparato:
si scrive `#46-16B`, `PUZZLE #46-16b` o `46-16B` (`GET /api/exercises/code/{codice}`). Un doppione accorpato porta
al puzzle vivo della stessa posizione.

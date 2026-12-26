# Errori giocati di getto ed errori restituiti da Maia

Dal 26 dicembre 2026. Due misure di ciò che il risultato di una partita non mostra, ricavate da dati che l'app
salvava già: il tempo attivo di ogni mossa (`games.move_times`) e l'analisi delle mosse di entrambi i lati.
Codice in `backend/habits.py`; interfaccia in `web/src/HabitsProgress.tsx` (Progressi) e `web/src/DecisionQuality.tsx`
(Rivedi → Decisioni). Nessuna tabella nuova e nessuna analisi in più.

L'idea viene da Lichess Insights (`modules/insight` di lila): lì il tempo di mossa è una dimensione con cui
incrociare ogni misura, e «luck» è la quota dei propri errori a cui l'avversario risponde con un errore.
Le soglie invece sono quelle di SparringMate, non quelle di Lichess: vedi [Giudizio delle mosse](giudizio-mosse.md).

## Quali errori contano

- **Errore alla tua portata**: perde almeno 1,80 con la franchigia di ±6,00, e il danno si vede subito
  (`backend/reach.py`). È la stessa categoria di Rivedi; gli errori difficili restano fuori.
- **Matto mancato** in 1–2 mosse: conta solo per il tempo. Per gli errori restituiti no, perché chi manca un matto
  di solito resta vinto e non c'è niente da restituire.

Come nel resto dei Progressi, sono escluse le mosse obbligate, quelle giocate dopo un suggerimento e la sequenza
iniziale dei drill.

## Errori giocati di getto

Una mossa è **di getto** se il tempo attivo registrato è sotto i 3 secondi (`QUICK_SECONDS`).

- **In Rivedi → Decisioni**: ogni mossa segnalata riporta il tempo («di getto, in 2 s», «in 14 s»), quando è stato
  registrato. Se fra errori alla portata e matti mancati ce ne sono di giocati di getto, una riga dice quanti.
- **In Progressi**: quanti errori alla portata e matti mancati sono arrivati in meno di 3 secondi, e una tabella
  per fascia di tempo (meno di 3 s, 3–10 s, 10–30 s, oltre 30 s) con decisioni, errori ed errori ogni 100
  decisioni. Si leggono le ultime 30 partite che hanno almeno una decisione con il tempo (`RECENT`), di qualunque
  tipo: partite libere, serie, drill e PGN importati con `%emt`.

Il tempo è quello di `move_times[ply].emt`: si registra in Gioca e nei Drill, e si legge dai PGN importati che lo
riportano. Un PGN con il solo orologio (`%clk`) non ha tempi di mossa.

### Limiti

- Le mosse rapide sono in gran parte mosse facili (teoria, ricatture): la prima fascia ha quindi pochi errori ogni
  100 decisioni. Di quella riga conta il numero di errori, non il tasso.
- Un errore di getto è una mossa non guardata. La misura non dice perché, né che pensare più a lungo l'avrebbe
  evitato.
- Sotto i 20 casi (`FEW`) una riga porta la nota «pochi casi».

## Errori restituiti da Maia

Un tuo errore alla portata è **restituito** quando la mossa successiva dell'avversario è a sua volta un errore:
perde almeno 1,80 con la stessa franchigia (`review_loss`). In una posizione già decisa la risposta non restituisce
nulla: da +12 a +7 la perdita è 0.

- **In Rivedi → Decisioni**: «A 2 su 3 tuoi errori alla portata l'avversario ha risposto con un errore suo». Vale
  per qualunque avversario; compare solo se almeno un errore è stato restituito.
- **In Progressi**: una riga per livello di Maia, con partite, tuoi errori alla portata, errori restituiti e quota.

Nel conteggio per livello entrano le partite contro Maia giocate nell'app (libere e serie) e quelle importate da
Maia online (avversario «Maia 1100» nel PGN), tutte le volte che l'analisi comprende le mosse dell'avversario.
Restano fuori i drill, le partite contro Stockfish e il motore sperimentale, che non ha un livello calibrato. Il
livello è quello con cui la partita è finita: se lo cambi durante la partita, vale il nuovo. Un errore senza risposta
analizzata (ultima mossa della partita, o analisi vecchia delle sole tue mosse) non entra nel conteggio.

### Limiti

- «Restituito» non significa annullato: Maia può rendere solo una parte di quello che hai perso.
- I livelli alti hanno poche partite: sotto i 20 errori la riga porta la nota «pochi casi».
- La misura descrive l'avversario quanto te: dice quanto il risultato a quel livello nasconde gli errori, non
  quanto giochi bene.

## Prove

`tests/test_habits.py` e `web/tests/habits.spec.ts`.

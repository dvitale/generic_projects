# Il piano di oggi e le sezioni

Dal 22 dicembre 2026. Codice: `backend/daily.py`, `backend/training_schedule.py`, `web/src/Today.tsx`, `web/src/TrainingPlan.tsx`.

## Perché

Nei 46 giorni di utilizzo in produzione il piano era stato aperto 13 volte su 46: l'app si apre su Gioca, dove del piano non c'era traccia. Mancavano le partite serie e gli esercizi sui punti deboli, e i puzzle nuovi si accumulavano (127 mai provati) più in fretta di quanto se ne risolvessero.

## Tre passi

La riga **Oggi** sta in cima a **Gioca** (non durante una partita) e ad **Allenamento**. Ogni passo apre il suo esercizio. Il primo passo da fare è evidenziato; quelli completi hanno solo la spunta. **Partita seria** porta al riquadro da usare, il motivo dell'errore o la nuova partita, anche se sei già in Gioca.

1. **Ripassi:** 5 al giorno, modificabili in **Organizza la settimana** (1–30). Il passo è completo anche quando la coda è vuota.
2. **Partita seria:** completa se è vinta, se non contiene errori rilevanti, o dopo aver indicato il motivo dell'errore decisivo. Vedi [partita-seria.md](partita-seria.md).
3. **Punto debole**, a rotazione, un giorno ciascuno: 5 posizioni di [È sicura?](e-sicura.md), 5 di [Cosa è cambiato?](cosa-e-cambiato.md), una di [Converti il vantaggio](converti-vantaggio.md), anche non riuscita. Senza posizioni da convertire tocca a «È sicura?».

## Che cosa entra nei ripassi

- Al massimo **2 posizioni nuove** al giorno (`PLAN_NEW`), o meno se il limite impostato è più basso: una per tipo (Puzzle, Blunder prevention), poi i posti avanzati.
- Fra i puzzle nuovi, solo quelli costati almeno **3 pedoni** (`PLAN_LOSS`), dal più costoso. Gli altri restano nella lista di Puzzle, che segue il limite impostato. Un puzzle già provato si ripassa sempre.
- Le posizioni nuove nate da un **errore difficile** ([giudizio-mosse.md](giudizio-mosse.md)) vengono dopo tutte le altre, nel piano e nella lista di Puzzle. Nessuna viene cancellata, e quelle già provate si ripassano come prima (colonna `hard` di `exercises` e `prevention_positions`, ricalcolata a ogni avvio).
- La colonna `training_settings.reviews` si aggiunge da sola all'avvio; `minutes` non è più usata.

## Le sezioni

Nel menu restano Allenamento, Gioca, Rivedi, Puzzle, Cosa è cambiato?, È sicura?, Blunder prevention, Drill, Progressi e Partite. Problemi, Mossa per mossa, Studio, Valuta la posizione e Visualizza sono nel gruppo **Altri esercizi**, chiuso finché non lo apri o non sei in una di quelle sezioni. Funzioni, dati e collegamenti dalle altre pagine non cambiano. «Trova un'alternativa» («Qui mi sento bloccato») è stata tolta il 23 dicembre 2026: in due mesi quattro momenti segnati e nessuna mossa provata. Le tabelle `stuck_episodes` e `stuck_attempts` restano nei database esistenti, inutilizzate. Sul telefono il gruppo è dentro **Altro**.

Il «Piano di 25 minuti» di Progressi non c'è più: era un testo fisso.

## API

- `GET /api/today`: i tre passi con `done`, `target`, `complete`; per i ripassi `next`, per la partita seria `state` (`todo`, `running`, `analyzing`, `cause`, `done`).

## Verifiche

```bash
.venv/bin/python -m pytest tests/test_daily.py tests/test_training_schedule.py -q
cd web && npm run build && npx playwright test tests/pressure.spec.ts tests/serious.spec.ts tests/training-plan.spec.ts
```

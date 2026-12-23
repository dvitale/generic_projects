# Partita seria

In **Gioca**, scelta **Tipo di partita: Libera | Seria**, dal 22 dicembre 2026. Codice: `backend/serious.py`, `web/src/SeriousGame.tsx`.

## Perché

Con la barra, i suggerimenti e l'annullamento, il risultato di una partita non dice quanto giochi bene da solo, né se il livello di Maia è giusto. La partita seria misura questo: una partita intera, senza aiuti, sempre contro lo stesso avversario.

## Regole

- Maia dalla posizione iniziale, sempre con la scelta **Bilanciata**; livello fissato per tutta la partita.
- Finché dura non ci sono barra di valutazione, **Suggerisci mossa**, **Perché è un blunder**, **Gioca da qui**, indicazioni sulla teoria, collegamento a Lichess e Rivedi. Il server rifiuta le stesse richieste (409): suggerimento, valutazione, blunder, analisi.
- **Annulla** e **Ricomincia** non ci sono, neanche a partita finita: le mosse restano quelle giocate.
- Maia non propone di abbandonare: il vantaggio va convertito.
- Una sola partita seria aperta alla volta. Per iniziarne un'altra bisogna finirla o abbandonarla, così una partita persa non sparisce dai risultati. Si può sempre giocare una partita libera nel frattempo.
- Alla fine parte l'analisi automatica e si apre tutto, come nelle altre partite.

## Livello proposto

Gradini: 600, 800, 1100, 1400, 1700, 2000, 2300. Si parte da 800. Vittoria 1 punto, patta mezzo.

- **7 punti nelle ultime 10** partite a quel livello: si sale. Bastano 7 vittorie di fila.
- **7 punti di Maia nelle ultime 10:** si scende.
- Dopo ogni cambio il conto riparte. Se scegli tu un altro livello, il conto riparte da quello.

La proposta si ricalcola ogni volta dalle partite salvate (`propose`), quindi non c'è uno stato da correggere. Le partite abbandonate prima che abbiano mosso entrambi non contano.

## L'errore decisivo

Dopo una partita non vinta, quando l'analisi è pronta, Gioca mostra la mossa che ha ceduto di più fra gli errori alla tua portata e i matti mancati; un errore difficile (vedi [giudizio-mosse.md](giudizio-mosse.md)) solo se non ce ne sono altri. Fino al 23 dicembre 2026 un errore alla portata commesso a posizione già persa veniva scartato: nella #297 il pannello indicava 9. Bxf6, un cambio alla pari, invece di 18. Rae1, che lascia la donna in presa. La mossa compare con la risposta di Maia e le valutazioni. Finché manca il motivo, in Gioca con **Seria** selezionata la scacchiera mostra la tua mossa sbagliata e, con la freccia, la risposta; dopo la scelta torna alla posizione iniziale. Indichi con un clic il motivo; non serve rigiocarla. Il motivo più recente sceglie la domanda mostrata prima della partita successiva:

| Motivo | Prima di ogni mossa |
|---|---|
| Non ho visto la minaccia | Che cosa fa la sua ultima mossa? |
| Ho calcolato male | Dopo la mia mossa, quali scacchi e catture ha? |
| Non avevo visto l'alternativa migliore | Ho uno scacco o una cattura migliore? |
| Non sapevo cosa fare | Quale mio pezzo lavora di meno? |

## Statistiche

Sotto la tabella compare anche il numero di errori puniti su un pezzo che l'ultima mossa di Maia aveva appena messo sotto pressione (`overlooked`, vedi [cosa-e-cambiato.md](cosa-e-cambiato.md)).

Il pannello mostra, per livello, vinte, patte, perse e gli errori alla tua portata a partita (matti mancati compresi, errori difficili esclusi) nelle partite analizzate. In **Progressi**, «Partite serie» è un gruppo a parte: non entra più in «Partite».

## API

- `POST /api/games` con `{"serious": true, "elo": 800, "color": "w"}`: 409 se ce n'è già una aperta, 422 con un altro motore o un'altra posizione iniziale.
- `GET /api/serious`: livello proposto, punti, partita aperta, ultima partita con l'errore decisivo (`fen` dopo la mossa, `move`, `replyMove`, `mark`, `color` per la scacchiera), regola, risultati per livello.
- `POST /api/games/{id}/cause` con `{"cause": "threat" | "calculation" | "alternative" | "plan"}`: salva il motivo e restituisce il riepilogo.
- Colonne `games.serious` e `games.serious_cause`, aggiunte da sole all'avvio.

## Limiti

- Dieci partite sono poche: il gradino è una guida, non una misura della forza.
- Il blocco riguarda la partita: Studio, Puzzle e le altre sezioni restano aperti e nessuno impedisce di copiare la posizione altrove.

## Verifiche

```bash
.venv/bin/python -m pytest tests/test_serious.py -q
cd web && npm run build && npx playwright test tests/serious.spec.ts
```

# Converti il vantaggio

Scheda di **Drill**, dal 22 dicembre 2026. Codice: `backend/conversion.py`, `web/src/Conversions.tsx`.

## Perché

Su 216 partite analizzate contro Maia (produzione, 22 dicembre 2026) 29 sconfitte su 41 passavano da una posizione di almeno +3, e altre 6 partite con quel vantaggio sono finite patte. Il difetto più costoso è tenere il vantaggio, più che ottenerlo.

## Quali posizioni

- Partite con sorgente `maia`, concluse, analizzate e non vinte. Restano fuori quelle in corso, i Drill e i PGN con altra sorgente.
- La posizione è quella dell'**ultima** decisione autonoma in cui la mossa migliore valeva almeno +3,00 per te, o un matto (`WON_CP`). Le mosse obbligate e quelle giocate dopo un suggerimento non contano.
- Prima le posizioni da convertire, poi quelle già convertite; in ogni gruppo le partite più recenti.

## Come si gioca e che cosa conta

Il livello di Maia è quello della partita e non c'è limite di mosse: le impostazioni del catalogo non si applicano. Dove Maia si offrirebbe di abbandonare in Gioca (`resign_rule`), qui la partita finisce subito come vinta.

| Esito | Regola |
|---|---|
| `won` | Vittoria senza suggerimenti né annullamenti: la posizione è convertita |
| `assisted` | Vittoria con un suggerimento o un annullamento: non basta per convertirla |
| `missed` | Patta, sconfitta o drill chiuso prima con **Termina e valuta** |
| `active` | In corso: non conta come prova |

Dopo **Termina e valuta**, un clic su una decisione critica mostra sotto [perché è un errore](spiegazione-errori.md), con la variante da scorrere. **Rivedi nel dettaglio** apre in Rivedi il tentativo, non la partita di partenza.

## API

- `GET /api/conversions`: `items`, `total`, `converted`.
- `POST /api/drills/convert:<id partita>/start`: avvia; 404 se la partita non ha un vantaggio da convertire.
- `drill.conversion` nella vista della partita: l'esito.

## Tempi

Dal 23 dicembre 2026 ogni partita si legge una volta sola, finché non cambia (`backend/game_cache.py`; esito in `main.played_result`, apertura in `openings.classify`, linee in `opening_lines.met`). La pagina parte insieme a `/api/profile`, `/api/drills`, `/api/games` e `/api/opening-lines`, che prima rileggevano tutte le analisi e la rallentavano: con 272 partite l'elenco compariva dopo oltre 3 secondi, ora in meno di uno. La memoria sta nel processo e si riempie da sola a ogni riavvio (`warm_lists`, non nelle prove). Una nuova lettura che scorre tutte le partite deve passare da lì.

## Limiti

- La valutazione viene dall'analisi a budget limitato della partita: vicino a +3 può essere imprecisa.
- Le posizioni convertite non tornano ancora in ripasso. Una posizione è il terzo passo del [piano di oggi](piano-di-oggi.md), un giorno su tre.

## Verifiche

```bash
.venv/bin/python -m pytest tests/test_conversion.py -q
cd web && npm run build && npx playwright test tests/conversion.spec.ts
```

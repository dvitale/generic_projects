# È sicura?

Sezione **È sicura?** (`?section=safety`), dal 22 dicembre 2026. Codice: `backend/safety.py`, `web/src/SafetyCheck.tsx`.

## Perché

Nelle 216 partite contro Maia analizzate in produzione (22 dicembre 2026) il 64% dei blunder era punito subito da una cattura o da uno scacco. Blunder prevention avverte già che c'è un pericolo; in partita nessuno lo fa. Qui le mosse buone sono mescolate a quelle cattive: bisogna controllare ogni volta.

## Come funziona

1. Vedi la posizione e la mossa, con una freccia, e rispondi **Sì, è sicura** o **No, c'è una punizione**.
2. Con «No» la mossa viene giocata e tu muovi per l'avversario. **Ci ripenso** torna alla domanda.
3. Vedi il verdetto, le valutazioni e, per i blunder, la spiegazione, l'alternativa e la variante di Rivedi.

Per una mossa sicura, se la risposta è una cattura, una frase fa i conti (`explain.sound`, campo `why`): nella #165 «Nxe7 ha già preso un alfiere, quindi 11… Qxe7 non cattura il cavallo gratis: è un cambio alla pari e dopo non perdi altro». La regola è la stessa delle mosse pericolose: un cambio alla pari è sicuro se dopo non resta un altro pezzo da perdere (#125, 11. Qe3).

La domanda non dice da quale partita viene e il server non manda il verdetto prima della risposta.

## Quali mosse

Decisioni tue dalla quinta mossa in poi (prima sono quasi tutte buone e la risposta si indovinerebbe), non obbligate, da partite analizzate (`maia`, `drill`, `pgn`), in posizioni non già perse:

- **pericolosa:** è un blunder con la regola di Blunder prevention (almeno 20 punti di punteggio atteso, o un matto concesso) la risposta di Stockfish è una cattura o uno scacco, e nella variante perdi materiale a cambi finiti o prendi matto (`safety.loses`);
- **sicura:** perde meno di 5 punti, nessun materiale nella variante, e lascia all'avversario almeno una cattura o uno scacco legale;
- tutto il resto (imprecisioni, blunder puniti da una mossa tranquilla, cambi alla pari che perdono solo un'occasione o la posizione) non viene proposto. L'ultimo caso è escluso dal 23 dicembre 2026: erano 52 delle 168 mosse pericolose, e «non è sicura» contraddiceva il conto dei pezzi (#108, 9. Bxc6+).

Le due specie hanno la stessa probabilità a ogni domanda. Prima di proporla, la mossa è ricontrollata con la ricerca profonda di Blunder prevention. Precedenza: risposte sbagliate da almeno un giorno, posizioni mai viste, poi quelle viste meno di recente. Una domanda aperta e non risposta viene riproposta.

## Esiti

| Esito | Significato | Giusto |
|---|---|---|
| `punished` | Pericolosa, e la risposta giocata la punisce: è quella di Stockfish o mantiene il blunder | sì |
| `sensed` | Pericolosa, ma la risposta giocata non basta | no |
| `missed` | Pericolosa, giudicata sicura | no |
| `trusted` | Sicura, giudicata sicura | sì |
| `false_alarm` | Sicura, giudicata pericolosa | no |

Il riepilogo riguarda le ultime 30 risposte e tiene separate pericolose e sicure: rispondere sempre «No» non lo migliora.

## API

- `POST /api/safety/next`: domanda; 409 se mancano partite analizzate adatte.
- `POST /api/safety/{id}/answer` con `{"safe": true}` o `{"safe": false, "reply": "c6e5"}`. 422 se la risposta manca o non è legale, 409 se la domanda ha già una risposta.
- `GET /api/safety/summary`.

## Limiti

- In partita le mosse pericolose sono molto più rare della metà: l'esercizio allena il controllo, non la frequenza.
- Le posizioni sono tue e alcune si possono ricordare. Cinque domande sono il terzo passo del [piano di oggi](piano-di-oggi.md), un giorno su tre.

## Verifiche

```bash
.venv/bin/python -m pytest tests/test_safety.py -q
cd web && npm run build && npx playwright test tests/safety.spec.ts
```

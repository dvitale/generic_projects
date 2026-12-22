# Cosa è cambiato?

Sezione **Cosa è cambiato?** (`?section=pressure`), dal 22 dicembre 2026. Codice: `backend/pressure.py`, `web/src/Pressure.tsx`.

## Perché

Partita seria #268: dopo 10… Rg8 la torre stava dietro la donna in g7, entrambe puntate su g2. Il giocatore non se n'è accorto, ha giocato 11. Nf5 togliendo il cavallo che difendeva g2 e ha preso matto con 11… Qxg2#. Rigiocare la posizione non serve: la risposta era già chiara. Va allenato lo sguardo all'ultima mossa dell'avversario.

Nelle partite contro Maia analizzate in produzione (22 dicembre 2026) i blunder puniti subito da una cattura o da uno scacco sono 134:

| Che cosa è successo | Blunder |
|---|---|
| Il pezzo appena mosso dal giocatore è finito in presa | 52 |
| La punizione cade su un pezzo che l'ultima mossa di Maia aveva appena messo sotto pressione | 24 |
| Cade su un pezzo già attaccato da prima | 21 |
| È uno scacco su una casa vuota | 18 |
| Il giocatore era sotto scacco | 13 |
| Altro | 6 |

Questo esercizio riguarda i 24 (18%). Il gruppo più grande, i 52, è il tema di [È sicura?](e-sicura.md).

## Come funziona

1. Vedi la posizione dopo l'ultima mossa dell'avversario, evidenziata.
2. Tocchi i tuoi pezzi che ora hanno **un attaccante in più** e premi **Conferma**, oppure rispondi **Niente**.
3. Vedi le frecce dai nuovi attaccanti. Se in partita quella pressione ti è costata un blunder, vedi anche la mossa giocata e la punizione.

La domanda non dice da quale partita viene e il server non manda la risposta prima.

## Che cosa conta come nuovo attaccante

Decide la geometria, non Stockfish (`new_targets`):

- un pezzo avversario che prima della mossa non attaccava quel tuo pezzo e ora sì: quello mosso, o uno a cui la mossa ha aperto una linea;
- anche da dietro un altro suo pezzo della stessa linea (batteria): torre dietro la donna, donna dietro l'alfiere;
- lo stesso pezzo che attacca lo stesso bersaglio da un'altra casa **non** è nuovo;
- il re non è un bersaglio, e le posizioni sotto scacco sono escluse: lo scacco si vede da solo.

Un pezzo sotto pressione può essere ben difeso. Serve a sapere quale difensore non si può spostare, non a trovare una minaccia immediata: dopo 10… Rg8 Maia non minacciava ancora nulla.

## Quali posizioni

Tue decisioni dalla quinta mossa in poi, non obbligate, da partite analizzate (`maia`, `drill`, `pgn`), con al massimo 3 bersagli. Metà delle volte non è cambiato niente. Nell'altra metà si alternano a caso posizioni che ti sono costate un blunder (`costly`) e altre (`some`). Precedenza come in «È sicura?»: risposte sbagliate da almeno un giorno, mai viste, meno recenti.

## Esiti

| Esito | Significato | Giusto |
|---|---|---|
| `seen` | Scelti tutti i bersagli e nessun altro pezzo | sì |
| `partial` | Almeno un bersaglio, ma incompleto o con pezzi in più | no |
| `missed` | Nessun bersaglio | no |
| `calm` | Niente era cambiato, e hai detto «Niente» | sì |
| `false_alarm` | Niente era cambiato, ma hai scelto un pezzo | no |

## API

- `POST /api/pressure/next`: domanda; 409 se mancano partite analizzate.
- `POST /api/pressure/{id}/answer` con `{"squares": ["g2"]}`, lista vuota per «Niente». 422 se una casa non contiene un tuo pezzo, 409 se la domanda ha già una risposta.
- `GET /api/pressure/summary`.

## Limiti

- Notare la pressione nell'esercizio non garantisce di notarla in partita. Per verificarlo, la [partita seria](partita-seria.md) conta gli errori di questo tipo.
- I pedoni avanzati che attaccano un tuo pezzo contano come gli altri attaccanti, anche quando non pesano.

## Verifiche

```bash
.venv/bin/python -m pytest tests/test_pressure.py -q
cd web && npm run build && npx playwright test tests/pressure.spec.ts
```

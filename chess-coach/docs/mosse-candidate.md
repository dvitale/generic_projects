# Mosse candidate prima del tentativo

**Tolta dall'interfaccia il 13 dicembre 2026.** L'utente ha verificato che annotare le candidate non faceva vedere le mosse che non vedeva: il puzzle chiede direttamente la mossa. Sono stati rimossi `web/src/PuzzleCandidates.tsx`, la freccia arancione e `puzzle-candidates.spec.ts`. Restano il backend (`backend/candidates.py`, le API sotto) e **Progressi → Mosse candidate**, che riassume le letture già salvate. Il resto della scheda descrive la funzione com'era.

Data: 22 novembre 2026. Descrive la richiesta delle mosse candidate nei **Puzzle**, la lettura che segue la fine del puzzle e il riepilogo in Progressi. Codice: `backend/candidates.py`, interfaccia `web/src/PuzzleCandidates.tsx` e `web/src/CandidatesProgress.tsx`.

## Perché

Chiedere solo «qual è la mossa migliore?» allena a indovinare. Un allenatore chiede prima *quali mosse stai considerando e che cosa deve fare ciascuna*. La diagnosi di **Mostra soluzione** ([diagnosi-errori.md](diagnosi-errori.md)) fa la stessa domanda, ma dopo il fallimento, quando la risposta può essere razionalizzata. Annotate prima del tentativo, le candidate mostrano la ricerca vera: la mossa giusta c'era ed è mancato il confronto, oppure la ricerca ha lasciato fuori un tipo di mossa.

## Il flusso

1. All'apertura di un puzzle, prima del primo tentativo e prima degli indizi, compare **Prima di muovere: le tue candidate**. Le mosse fatte sulla scacchiera non vengono giocate: diventano candidate, da una a tre, con una freccia arancione.
2. Per ogni candidata scegli che cosa deve fare: **Attacca o minaccia**, **Difende**, **Cattura o cambia**, **Migliora un pezzo**.
3. **Ho le mie candidate: ora gioco** le salva (`POST /api/exercises/{id}/candidates`); da lì la scacchiera accetta i tentativi come sempre, e le frecce restano finché il puzzle è aperto. **Salta per questo puzzle** passa subito ai tentativi.
4. A puzzle chiuso (risolto o soluzione mostrata) il riquadro **Le tue candidate** dice quali funzionavano e quali no, con la risposta che le confuta, e una frase sulla ricerca.

La richiesta è attiva di default. La casella **Chiedimi le candidate prima di ogni puzzle** la spegne o la riaccende; la scelta resta nel browser (`localStorage`, chiave `sparringmate.puzzleCandidates`). Le candidate non cambiano ripassi, rating né successi indipendenti: il tentativo che conta resta la prima mossa giocata.

## La lettura

Ogni candidata è giudicata con la regola dei tentativi (`judge_try` in `backend/main.py`: perdita sotto 0,70 con la franchigia e il Matto mancato, oppure «regge entro tre mosse»). Una candidata già giocata nella sessione tiene il giudizio che ha avuto. La lettura si calcola una volta per sessione e resta in `puzzle_candidates.reading`.

| Esito | Regola | Che cosa dice |
|---|---|---|
| Trovata e scelta | La prima mossa giocata è una candidata che funziona | Il metodo ha funzionato |
| Trovata ma non scelta | Una candidata funzionava, ma la prima mossa giocata era un'altra (o hai chiesto la soluzione) | La mossa c'era: è mancato il confronto delle risposte |
| Assente dalle candidate | Nessuna candidata funzionava | La soluzione e il tipo di mossa lasciato fuori |

Per l'esito «assente», la frase dipende dal tipo di soluzione (`diagnosis.solution_of`) e dalle intenzioni dichiarate:

- **forzante:** se nessuna candidata è uno scacco, una cattura o una promozione, lo dice («comincia sempre da lì»); altrimenti invita a elencare tutti gli scacchi e tutte le catture;
- **profilassi:** se nessuna candidata era marcata **Difende**, nomina la minaccia dell'avversario;
- **contrattacco:** se tutte le candidate erano difese, dice che difendere non bastava;
- **mossa tranquilla con una minaccia:** se nessuna candidata **Attacca o minaccia**, ripropone la domanda «se potessi muovere due volte di fila…»;
- **miglioramento:** il pezzo meno attivo.

Se la prima mossa giocata non era fra le candidate, una nota lo segnala.

## Progressi

**Progressi → Mosse candidate** riassume le ultime 30 letture: quante volte la mossa giusta era fra le candidate ed è stata scelta, quante volte c'era ma non è stata scelta, quante volte mancava, e nei puzzle con soluzione forzante quante volte la lista conteneva uno scacco o una cattura (`GET /api/candidates/summary`).

## API

- `POST /api/exercises/{id}/candidates` con `{"session_id", "moves": [{"move": "g6g7", "intent": "attack"}]}`: da 1 a 3 mosse legali e distinte. 409 dopo il primo tentativo, dopo un indizio o se le candidate ci sono già; 422 per mossa o intenzione non valide.
- `GET /api/exercises/{id}/candidates?session_id=…`: `saved` e, finché il puzzle è aperto, solo le mosse; a puzzle chiuso anche `moves[].ok`, `moves[].reply`, `outcome`, `text`, `notes`, `solution`, `kind`.
- `GET /api/candidates/summary`.

## Limiti

- L'intenzione è dichiarata, non verificata: «Difende» su una mossa che non difende nulla non viene corretto.
- Il tipo di soluzione riguarda la prima scelta di Stockfish; una candidata accettata può essere di un altro tipo.
- Le letture non entrano ancora nelle **Lacune ricorrenti**.

## Verifiche

```bash
.venv/bin/python -m pytest tests/test_candidates.py -q
```

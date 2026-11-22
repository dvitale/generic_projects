# Taccuino

Data: 22 novembre 2026. **Studio → Taccuino** è un blocco note per quello che decidi di ricordare: una **data**, una **frase da ricordare** e un **esempio descrittivo**, scritti da te. Codice: `backend/notes.py`, interfaccia `web/src/study/Notes.tsx` e `web/src/study/NoteForm.tsx`.

## Perché

Rating e ripassi dicono *quanto* risolvi, non *che cosa* hai imparato. Una regola scritta con parole proprie, legata a un esempio concreto, si ricorda e si porta in partita meglio di un punteggio. Il Taccuino non genera nulla: né Stockfish né il tutor scrivono le note.

## Come si usa

- **Dallo Studio:** **Nuova nota** con data (oggi, modificabile), frase (da 3 a 300 caratteri) ed esempio (fino a 2000 caratteri, a capo compresi).
- **Da un puzzle chiuso:** sotto la variante di riferimento, **✎ Annota nel taccuino** apre lo stesso modulo con l'esempio che comincia con «Puzzle #codice:». La nota conserva la posizione del puzzle e mostra una piccola scacchiera e **Apri il puzzle #codice**.
- L'elenco è in ordine di data, dalla più recente; **Cerca** filtra per frase, esempio o codice. Ogni nota si **modifica** o si **elimina** (con conferma).

Il **Quaderno**, nella scheda accanto, resta diverso: raccoglie da solo gli errori delle partite per tema.

## Dati e API

Tabella `notebook_notes` (`day`, `phrase`, `example`, `fen`, `exercise_id`, `created_at`, `updated_at`), parte del backup SQLite, mai inviata a servizi esterni.

- `GET /api/notes`: le note, con il codice del puzzle quando c'è.
- `POST /api/notes` con `{"day": "2026-11-22", "phrase", "example", "fen"?, "exerciseId"?}`: crea. 422 per data non ISO, frase vuota o FEN non valida.
- `POST /api/notes/{id}`: modifica (stesso corpo). `POST /api/notes/{id}/delete`: elimina. 404 se la nota non c'è.

## Verifiche

```bash
.venv/bin/python -m pytest tests/test_candidates.py -q
cd web && npm run build && npx playwright test tests/puzzle-candidates.spec.ts
```

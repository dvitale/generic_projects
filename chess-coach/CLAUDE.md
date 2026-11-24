# SparringMate — istruzioni di progetto

Allenamento scacchistico personale: backend FastAPI + SQLite (`backend/`), interfaccia React/TypeScript con Vite (`web/src`), Stockfish via python-chess, Maia (ONNX) sul server (`backend/maia.py`, `POST /api/maia/predict`). Il repository git parte da `/opt/generic_projects`: questa cartella è una sua sottocartella. Il manuale è `README.md`; le schede tecniche per area stanno in `docs/`.

## Comandi

```bash
make start | status | restart | stop | logs   # servizio locale su http://localhost:8033
make build                                    # ricompila l'interfaccia (web/dist)
.venv/bin/python -m pytest tests -q           # prove backend
cd web && npm run build && npx playwright test [tests/<file>.spec.ts]
make deploy                                   # pubblica su https://sparringmate.u-s.it
make puzzles PER_BAND=3000                    # importa i problemi Lichess
make experimental                             # servizio del motore sperimentale (porta 8044, solo PC)
```

- Le prove Playwright avviano da sole un server sulla porta 8011, con dati temporanei e `CHESS_COACH_DISABLE_AUTH=1`, `CHESS_COACH_DISABLE_LLM=1` `CHESS_COACH_NEW_PUZZLE_LIMIT=1000` e `CHESS_COACH_REVIEW_LIMIT=1000` (senza limite giornaliero ai puzzle nuovi e ai ripassi in lista; lo stesso fa il fixture `client` di pytest) e `CHESS_COACH_DISABLE_PREPARE=1` (niente preparazione in background di Blunder prevention; per pytest la imposta `tests/conftest.py`), e usano `/usr/bin/chromium`. Prima va fatto `npm run build`: il server di prova serve `web/dist`.
- `tests/test_static_cache.py` viene saltato se l'interfaccia non è compilata.
- Variabili d'ambiente: `CHESS_COACH_DATA` (cartella dei dati), `STOCKFISH_PATH`, `SPARRINGMATE_USER`/`SPARRINGMATE_PASSWORD` (login, anche da `.env`), `DEEPSEEK_API_KEY`/`DEEPSEEK_MODEL` (tutor), `SPARRINGMATE_EXPERIMENTAL_ENGINE` (URL del motore sperimentale, anche da `.env`; senza, il selettore in Gioca non compare), `SPARRINGMATE_ALTERNATIVE_THRESHOLDS` (JSON con le soglie di «Trova un’alternativa», vedi `docs/trova-alternativa.md`), `MAIA_MODEL_PATH`/`MAIA_THREADS` (Maia sul server, vedi `docs/maia-server.md`).
- `scripts/calibrate_accuracy_rating.py` rigenera `web/src/data/accuracy-rating.json` (tabella della Prestazione stimata) da un archivio mensile Lichess, in streaming: circa 12 minuti per le 150.000 partite predefinite, poi `make build`. Vedi `docs/elo-partita.md`.
- `scripts/build_openings.py` rigenera `backend/data/openings.tsv` (nomi e teoria delle aperture) dal catalogo Lichess, a un commit fissato. Vedi `docs/aperture.md`.
- `scripts/build_lessons.py` verifica `backend/data/logical_chess.json` (lezioni «Mossa per mossa») e vi riscrive l’analisi Stockfish, anche delle partite di «Segui la partita» (`walks`; `--only-walks` per rifare solo quelle, `--walk <id>` per una sola partita, circa un quarto d'ora ciascuna): va rieseguito dopo ogni modifica alle lezioni. Nuove posizioni dal libro: bozza con `scripts/extract_book_games.py` (richiede PyMuPDF; le mosse che l’OCR non legge si correggono con un JSON come terzo argomento), poi confronto con i diagrammi. Vedi `docs/lezioni-libro.md`.
- Nella suite Playwright la richiesta delle mosse candidate nei Puzzle parte spenta (`storageState` in `web/playwright.config.ts`): una prova che le vuole toglie la chiave `sparringmate.puzzleCandidates` e ricarica la pagina, come `puzzle-candidates.spec.ts`. Le prove condividono un solo database: una prova nuova non deve riusare la posizione di un'altra.
- La suite Playwright avvia anche `tests/fixtures/fake_policy_service.py` sulla porta 8012, al posto del motore sperimentale.

## Produzione

- `make deploy` esegue `scripts/deploy.sh`: compila, sincronizza con rsync su `root@sparringmate.u-s.it:/opt/sparringmate`, riavvia e controlla la salute. Dettagli in `deploy/SERVER.md`.
- Il server a volte va in timeout su SSH: l'utente può lanciare `make deploy` dal proprio terminale.
- **Il database di produzione si può sempre leggere** (dati in `/opt/sparringmate/data`, in sola lettura: `sqlite3 -readonly`); **non modificarlo senza un'autorizzazione esplicita dell'utente**.
- Le migrazioni dello schema (`ALTER TABLE ... ADD COLUMN` quando la colonna manca) si applicano da sole all'avvio del servizio.
- Le pagine HTML sono servite con `Cache-Control: no-cache`; i file in `/assets/` hanno un hash nel nome e sono immutabili. Se dopo un deploy l'interfaccia sembra vecchia, controlla prima questi header.

## Trappole note

- Nella suite Playwright completa, `evaluation-chart.spec.ts`, `refutation.spec.ts`, `puzzle-flow.spec.ts`, `training-plan.spec.ts`, `undo-rating.spec.ts` e `pgn-export.spec.ts` a volte falliscono, ma passano se eseguiti da soli.
- `experiments/` (ricerca locale: in git solo il codice; dati, pesi e `.venv`, diversi GB, sono esclusi dal suo `.gitignore`) è esclusa dalla sincronizzazione principale: `make deploy` ne copia a parte, con un filtro a inclusione, solo codice, `best.pt` accettati e ledger, e sul server gira come `sparringmate-experimental.service` con un `.venv` solo CPU. Se `make deploy` resta fermo su «Sincronizzo», cerca nuove cartelle pesanti non escluse in `scripts/deploy.sh`.
- `docs/training-guide.html` si genera da `docs/training-guide.md` con `pwsh -File scripts/build_training_guide.ps1`. Se pwsh non è installato, l'HTML va aggiornato a mano con lo stesso contenuto.
- Nelle prove, `exercises` e `prevention_positions` hanno `UNIQUE(game_id, ply)`: per creare più esercizi della stessa partita servono ply diversi.
- Il modello Maia sta in `models/maia3/` (fuori da git, scaricato da `scripts/download_assets.py`, copiato da `make deploy`): l'interfaccia non lo scarica più.
- Maia sul server (`backend/maia.py`): onnxruntime 1.23+ va in crash su questo modello con `ORT_ENABLE_ALL`. Resta `ORT_ENABLE_EXTENDED` e `onnxruntime==1.22.1` in `requirements.lock`; prima di aggiornarlo esegui `tests/test_maia.py`.
- I problemi Lichess importati sono un campione ordinato per ID: gli ID iniziano tutti per "0".
- Le valutazioni e le classificazioni didattiche (diagnosi, Blunder prevention, Puzzle) le decide Stockfish con regole fisse; il tutor DeepSeek interpreta soltanto.
- Per giudicare una mossa contro la migliore usa sempre `review_loss`/`missed_mate` (`backend/engine.py`) e `mistakes.accepted`, mai la differenza grezza dei centesimi: c'è la franchigia di ±600 e il «Matto mancato». Vedi `docs/giudizio-mosse.md`.

## Convenzioni

- Codice compatto, nello stile dei file vicini; commenti in inglese, testi dell'interfaccia e documentazione in italiano.
- Ogni funzione nuova ha prove backend (pytest) e, quando tocca l'interfaccia, una prova Playwright.
- Aggiorna `README.md` e la scheda in `docs/` dell'area modificata nello stesso commit.

"""Candidate moves before the first try of a puzzle: the player lists one to three moves with what each is meant to do,
then plays. Once the puzzle is closed, fixed rules compare the list with the solution: was a working move among the
candidates, was it the one played, and if none worked, which kind of move the search left out (docs/mosse-candidate.md).
Stockfish judges each candidate with the same rule as a try; nothing here is decided by the tutor."""
import json

import chess
from fastapi import HTTPException
from pydantic import BaseModel, Field

INTENTS = {'attack': 'attacca o minaccia', 'defend': 'difende', 'trade': 'cattura o cambia', 'improve': 'migliora un pezzo'}
MAX_CANDIDATES = 3
# Readings are cached per session; a new rule version recomputes them.
VERSION = 1
SUMMARY_SESSIONS = 30
FORCING_NAMES = {'check': 'uno scacco', 'capture': 'una cattura', 'promotion': 'una promozione'}


class Candidate(BaseModel):
    move: str = Field(min_length=4, max_length=5)
    intent: str


class CandidatesInput(BaseModel):
    session_id: str
    moves: list[Candidate] = Field(min_length=1, max_length=MAX_CANDIDATES)


def init_schema(con):
    con.execute('''CREATE TABLE IF NOT EXISTS puzzle_candidates(
      session_id TEXT PRIMARY KEY, exercise_id TEXT NOT NULL, moves TEXT NOT NULL, created_at TEXT NOT NULL, reading TEXT)''')


def forcing(board, move):
    return board.gives_check(move) or board.is_capture(move) or bool(move.promotion)


def read(board, candidates, first, found, solution_san):
    """The reading of a closed puzzle's candidates. candidates: [{move, san, intent, ok}] in the player's order;
    first: the first try of the session (a uci move, or 'reveal'); found: diagnosis.solution_of, or None."""
    working = [c for c in candidates if c['ok']]
    listed = {c['move'] for c in candidates}
    first_san = board.san(chess.Move.from_uci(first)) if first and first != 'reveal' else None
    notes = []
    if first_san and first not in listed:
        notes.append(f'Hai giocato {first_san}, che non era fra le candidate: se all’ultimo ti viene in mente una mossa '
                     'nuova, aggiungila alla lista e confrontala con le altre prima di giocarla.')
    if working and first in {c['move'] for c in working}:
        return {'outcome': 'chosen', 'notes': notes,
                'text': f'Fra le tue candidate c’era una mossa che funziona, {working[0]["san"] if working[0]["move"] == first else first_san}, '
                        'e l’hai scelta: il metodo ha funzionato.'}
    if working:
        played = f'hai giocato prima {first_san}' if first_san else 'hai chiesto la soluzione senza provarla'
        return {'outcome': 'listed', 'notes': notes,
                'text': f'Avevi già trovato {working[0]["san"]} fra le candidate, ma {played}. La mossa giusta c’era: è mancato '
                        'il confronto. Per ogni candidata cerca la risposta più forte dell’avversario, poi scegli.'}
    text = f'Nessuna delle tue candidate funzionava: la soluzione era {solution_san}.'
    kind = found.get('kind') if found else None
    intents = {c['intent'] for c in candidates}
    threat = ((found or {}).get('stopped') or {}).get('san')
    if kind == 'forcing':
        what = ' e '.join(FORCING_NAMES[f] for f in found.get('forcing', []) if f in FORCING_NAMES) or 'una mossa forzante'
        if not any(forcing(board, chess.Move.from_uci(c['move'])) for c in candidates):
            text += f' Era {what}, e fra le tue candidate non c’era nessuno scacco né cattura: comincia sempre da lì.'
        else:
            text += f' Era {what}: avevi mosse forzanti fra le candidate, ma non questa. Elenca tutti gli scacchi e tutte le catture, non solo il primo che vedi.'
    elif kind == 'prophylaxis':
        threat_text = f' l’avversario minacciava {threat}' if threat else ' l’avversario aveva una minaccia'
        if 'defend' not in intents:
            text += f' Serviva difendere:{threat_text}, e nessuna tua candidata difendeva. Prima di cercare la tua mossa, chiediti che cosa vuole fare lui.'
        else:
            text += f' Avevi pensato a difendere, ma non nel modo giusto:{threat_text}, e {solution_san} lo impedisce.'
    elif kind == 'counterattack':
        against = f' di {threat}' if threat else ''
        if intents == {'defend'}:
            text += f' Hai cercato solo difese: qui difendere non bastava, serviva una minaccia più forte{against}.'
        else:
            text += f' Serviva un contrattacco: una minaccia più forte{against}, che l’avversario deve parare prima di eseguire la sua.'
    elif kind == 'quiet_threat':
        follow = (found.get('threat') or {}).get('san')
        prepares = f', che prepara {follow}' if follow else ''
        if 'attack' not in intents:
            text += f' Era una mossa tranquilla con una minaccia{prepares}, e nessuna candidata creava una minaccia. Chiediti: se potessi muovere due volte di fila, che cosa giocherei?'
        else:
            text += f' Era una mossa tranquilla con una minaccia{prepares}: le tue minacce erano più deboli o si paravano facilmente.'
    elif kind == 'improvement':
        text += ' Era il miglioramento di un pezzo: cerca il pezzo meno attivo e una casa migliore, dopo aver controllato le minacce.'
    return {'outcome': 'missing', 'notes': notes, 'text': text}


def summary(rows):
    """Progress over the last readings: how often a working move was listed, chosen, or missing, and whether the list
    held a check or a capture when the solution was one."""
    readings = [json.loads(r['reading']) for r in rows if r['reading']][:SUMMARY_SESSIONS]
    count = lambda outcome: sum(r['outcome'] == outcome for r in readings)
    forcing_rows = [r for r in readings if r.get('kind') == 'forcing']
    return {'sessions': len(readings), 'chosen': count('chosen'), 'listed': count('listed'), 'missing': count('missing'),
            'forcingSolutions': len(forcing_rows), 'forcingListed': sum(r.get('forcingListed', False) for r in forcing_rows),
            'window': SUMMARY_SESSIONS}


def install(app, database, find_exercise, board_of, judge, solution_by_id, now):
    @app.post('/api/exercises/{exercise_id}/candidates')
    def save(exercise_id: str, body: CandidatesInput):
        with database() as con:
            row = find_exercise(con, exercise_id)
            board = board_of(row)
            moves = []
            for c in body.moves:
                if c.intent not in INTENTS:
                    raise HTTPException(422, 'Intenzione non valida')
                try:
                    move = chess.Move.from_uci(c.move)
                except ValueError:
                    raise HTTPException(422, 'Mossa non legale') from None
                if move not in board.legal_moves:
                    raise HTTPException(422, 'Mossa non legale')
                if c.move in {m['move'] for m in moves}:
                    raise HTTPException(422, 'Ogni candidata compare una volta sola')
                moves.append({'move': c.move, 'san': board.san(move), 'intent': c.intent})
            con.execute('BEGIN IMMEDIATE')
            session = con.execute('SELECT * FROM puzzle_sessions WHERE id=? AND exercise_id=?', (body.session_id, exercise_id)).fetchone()
            if session is None:
                raise HTTPException(404, 'Sessione non trovata')
            # Only before the first try and before any hint: afterwards the list would not show the player's own search.
            if session['status'] != 'active' or session['guesses'] or session['hints']:
                raise HTTPException(409, 'Le candidate si annotano prima del primo tentativo e prima degli indizi')
            if con.execute('SELECT 1 FROM puzzle_candidates WHERE session_id=?', (body.session_id,)).fetchone():
                raise HTTPException(409, 'Candidate già annotate per questa sessione')
            con.execute('INSERT INTO puzzle_candidates(session_id,exercise_id,moves,created_at) VALUES(?,?,?,?)',
                        (body.session_id, exercise_id, json.dumps(moves), now()))
        return {'saved': True, 'moves': moves}

    @app.get('/api/exercises/{exercise_id}/candidates')
    def view(exercise_id: str, session_id: str):
        with database() as con:
            row = dict(find_exercise(con, exercise_id))
            stored = con.execute('SELECT * FROM puzzle_candidates WHERE session_id=? AND exercise_id=?', (session_id, exercise_id)).fetchone()
            session = con.execute('SELECT status FROM puzzle_sessions WHERE id=?', (session_id,)).fetchone()
            tries = [dict(r) for r in con.execute("SELECT move,success FROM attempts WHERE session_id=? ORDER BY id", (session_id,))]
        if stored is None:
            return {'saved': False}
        moves = json.loads(stored['moves'])
        if session is None or session['status'] == 'active':
            return {'saved': True, 'moves': moves}
        if stored['reading']:
            cached = json.loads(stored['reading'])
            if cached.get('v') == VERSION:
                return {'saved': True, **cached}
        board = board_of(row)
        tried = {t['move']: bool(t['success']) for t in tries}
        judged = []
        for c in moves:
            move = chess.Move.from_uci(c['move'])
            # A candidate already tried keeps the verdict it got; the others are judged now, with the same rule.
            ok, refutation = (True, None) if tried.get(c['move']) else judge(exercise_id, board, move)
            ok = tried.get(c['move'], ok)
            judged.append({**c, 'ok': ok, 'reply': (refutation or {}).get('san', [])[1:3] if not ok else []})
        found = solution_by_id(exercise_id)
        solution_san = found['san'] if found else board.san(chess.Move.from_uci(row['best_move']))
        first = tries[0]['move'] if tries else None
        reading = read(board, judged, first, found, solution_san)
        out = {'v': VERSION, 'moves': judged, **reading, 'solution': solution_san, 'kind': found.get('kind') if found else None,
               'forcingListed': any(forcing(board, chess.Move.from_uci(c['move'])) for c in moves)}
        with database() as con:
            con.execute('UPDATE puzzle_candidates SET reading=? WHERE session_id=?', (json.dumps(out), session_id))
        return {'saved': True, **out}

    @app.get('/api/candidates/summary')
    def progress():
        with database() as con:
            rows = con.execute('SELECT reading FROM puzzle_candidates WHERE reading IS NOT NULL ORDER BY created_at DESC LIMIT ?',
                               (SUMMARY_SESSIONS,)).fetchall()
        return summary(rows)

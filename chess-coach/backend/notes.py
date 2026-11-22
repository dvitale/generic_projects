"""Taccuino: the player's own notes on what a position taught, with a date, one sentence and a descriptive example,
optionally tied to a puzzle and its position (docs/taccuino.md). Nothing here is generated: the player writes it."""
from datetime import date

import chess
from fastapi import HTTPException
from pydantic import BaseModel, Field


class NoteInput(BaseModel):
    day: str = Field(min_length=10, max_length=10)
    phrase: str = Field(min_length=3, max_length=300)
    example: str = Field(default='', max_length=2000)
    fen: str | None = None
    exerciseId: str | None = None


def init_schema(con):
    con.execute('''CREATE TABLE IF NOT EXISTS notebook_notes(
      id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL, phrase TEXT NOT NULL, example TEXT NOT NULL DEFAULT '',
      fen TEXT, exercise_id TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)''')


def view(row, codes):
    return {'id': row['id'], 'day': row['day'], 'phrase': row['phrase'], 'example': row['example'], 'fen': row['fen'],
            'exerciseId': row['exercise_id'], 'code': codes.get(row['exercise_id']), 'createdAt': row['created_at'],
            'updatedAt': row['updated_at']}


def checked(body):
    try:
        date.fromisoformat(body.day)
    except ValueError:
        raise HTTPException(422, 'Data non valida') from None
    fen = None
    if body.fen:
        try:
            fen = chess.Board(body.fen).fen()
        except ValueError:
            raise HTTPException(422, 'Posizione non valida') from None
    phrase = body.phrase.strip()
    if len(phrase) < 3:
        raise HTTPException(422, 'Scrivi la frase da ricordare')
    return body.day, phrase, body.example.strip(), fen, body.exerciseId or None


def install(app, database, now, puzzle_code):
    def listed(con, where='', args=()):
        rows = con.execute(f'SELECT * FROM notebook_notes {where} ORDER BY day DESC, id DESC', args).fetchall()
        codes = {r['exercise_id']: puzzle_code(con, r['exercise_id']) for r in rows if r['exercise_id']}
        return [view(r, codes) for r in rows]

    @app.get('/api/notes')
    def notes():
        with database() as con:
            return {'notes': listed(con)}

    @app.post('/api/notes')
    def create(body: NoteInput):
        values = checked(body)
        with database() as con:
            cursor = con.execute('INSERT INTO notebook_notes(day,phrase,example,fen,exercise_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?)',
                                 (*values, now(), now()))
            return listed(con, 'WHERE id=?', (cursor.lastrowid,))[0]

    @app.post('/api/notes/{note_id}')
    def update(note_id: int, body: NoteInput):
        day, phrase, example, fen, exercise = checked(body)
        with database() as con:
            if con.execute('UPDATE notebook_notes SET day=?,phrase=?,example=?,fen=?,exercise_id=?,updated_at=? WHERE id=?',
                           (day, phrase, example, fen, exercise, now(), note_id)).rowcount == 0:
                raise HTTPException(404, 'Nota non trovata')
            return listed(con, 'WHERE id=?', (note_id,))[0]

    @app.post('/api/notes/{note_id}/delete')
    def delete(note_id: int):
        with database() as con:
            if con.execute('DELETE FROM notebook_notes WHERE id=?', (note_id,)).rowcount == 0:
                raise HTTPException(404, 'Nota non trovata')
        return {'deleted': note_id}

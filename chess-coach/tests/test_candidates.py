import chess

from test_coach import client, seed_exercise
from backend import candidates


def session(client):
    return client.post('/api/exercises/ex/sessions').json()['id']


def guess(client, s, move, version):
    return client.post('/api/exercises/ex/attempts', json={'session_id': s, 'move': move, 'version': version}).json()


def note(client, s, moves):
    return client.post('/api/exercises/ex/candidates', json={'session_id': s, 'moves': [{'move': m, 'intent': i} for m, i in moves]})


def test_candidates_are_saved_only_before_the_first_try_and_read_once_the_puzzle_is_closed(client):
    seed_exercise()
    s = session(client)
    assert note(client, s, [('g6g8', 'nonsense')]).status_code == 422
    assert note(client, s, [('a1a2', 'attack')]).status_code == 422
    assert note(client, s, [('g6g8', 'attack'), ('g6g8', 'defend')]).status_code == 422
    saved = note(client, s, [('g6g8', 'attack'), ('g6g7', 'attack')])
    assert saved.status_code == 200 and [m['san'] for m in saved.json()['moves']] == ['Qg8+', 'Qg7#']
    assert note(client, s, [('g6g7', 'attack')]).status_code == 409
    # Before the end nothing is judged: the reading would give the solution away.
    open_view = client.get('/api/exercises/ex/candidates', params={'session_id': s}).json()
    assert open_view['saved'] and 'outcome' not in open_view and 'ok' not in open_view['moves'][0]
    assert not guess(client, s, 'g6g8', 0)['success']
    assert guess(client, s, 'g6g7', 1)['success']
    reading = client.get('/api/exercises/ex/candidates', params={'session_id': s}).json()
    assert reading['outcome'] == 'listed' and 'Qg7#' in reading['text'] and 'Qg8+' in reading['text']
    assert [m['ok'] for m in reading['moves']] == [False, True]
    assert reading['moves'][0]['reply'][0] == 'Kxg8'
    # A later try in a new session cannot add candidates after a hint.
    s2 = session(client)
    client.post('/api/exercises/ex/hint', json={'session_id': s2})
    assert note(client, s2, [('g6g7', 'attack')]).status_code == 409
    summary = client.get('/api/candidates/summary').json()
    assert (summary['sessions'], summary['listed'], summary['chosen']) == (1, 1, 0)


def test_a_working_candidate_played_first_is_chosen(client):
    seed_exercise()
    s = session(client)
    note(client, s, [('g6g7', 'attack')])
    assert guess(client, s, 'g6g7', 0)['success']
    reading = client.get('/api/exercises/ex/candidates', params={'session_id': s}).json()
    assert reading['outcome'] == 'chosen' and reading['notes'] == []


def test_the_reading_names_the_kind_of_move_the_list_left_out():
    board = chess.Board('7k/8/5KQ1/8/8/8/8/8 w - - 0 1')
    quiet = [{'move': 'f6e6', 'san': 'Ke6', 'intent': 'improve', 'ok': False}]
    forcing = candidates.read(board, quiet, 'f6e6', {'kind': 'forcing', 'forcing': ['check']}, 'Qg7#')
    assert forcing['outcome'] == 'missing' and 'nessuno scacco né cattura' in forcing['text'] and 'uno scacco' in forcing['text']
    defence = candidates.read(board, quiet, 'reveal', {'kind': 'prophylaxis', 'stopped': {'san': 'Ra1+'}}, 'Kg5')
    assert 'nessuna tua candidata difendeva' in defence['text'] and 'Ra1+' in defence['text']
    only = [{**quiet[0], 'intent': 'defend'}]
    counter = candidates.read(board, only, 'f6e6', {'kind': 'counterattack', 'stopped': {'san': 'Ra1+'}}, 'Qe8+')
    assert 'Hai cercato solo difese' in counter['text']
    calm = candidates.read(board, quiet, 'f6e6', {'kind': 'quiet_threat', 'threat': {'san': 'Qg7#'}}, 'Kf7')
    assert 'muovere due volte di fila' in calm['text'] and 'prepara Qg7#' in calm['text']
    # A move played outside the list is pointed out.
    outside = candidates.read(board, quiet, 'g6g8', {'kind': 'forcing', 'forcing': ['check']}, 'Qg7#')
    assert outside['notes'] and 'Qg8+' in outside['notes'][0]


def test_notes_have_a_date_a_sentence_and_an_example_and_can_point_to_a_puzzle(client):
    seed_exercise()
    assert client.post('/api/notes', json={'day': '22-11-2026', 'phrase': 'Controlla gli scacchi'}).status_code == 422
    assert client.post('/api/notes', json={'day': '2026-11-22', 'phrase': '  '}).status_code == 422
    assert client.post('/api/notes', json={'day': '2026-11-22', 'phrase': 'Frase', 'fen': 'non una fen'}).status_code == 422
    first = client.post('/api/notes', json={'day': '2026-11-20', 'phrase': 'Prima gli scacchi', 'example': 'Qg7# chiude.'}).json()
    second = client.post('/api/notes', json={'day': '2026-11-22', 'phrase': 'Il re avversario ha case di fuga?',
                                             'example': 'Qg8+ Kxg8: la donna era indifesa.', 'fen': '7k/8/5KQ1/8/8/8/8/8 w - - 0 1',
                                             'exerciseId': 'ex'}).json()
    assert second['code'] and second['fen'].startswith('7k/8/5KQ1')
    listed = client.get('/api/notes').json()['notes']
    assert [n['id'] for n in listed] == [second['id'], first['id']]
    changed = client.post(f"/api/notes/{first['id']}", json={'day': '2026-11-23', 'phrase': 'Prima gli scacchi, poi le catture'}).json()
    assert changed['phrase'].endswith('le catture') and changed['example'] == ''
    assert client.get('/api/notes').json()['notes'][0]['id'] == first['id']
    assert client.post(f"/api/notes/{first['id']}/delete").json() == {'deleted': first['id']}
    assert client.post(f"/api/notes/{first['id']}/delete").status_code == 404
    assert client.post('/api/notes/999', json={'day': '2026-11-23', 'phrase': 'Nulla'}).status_code == 404

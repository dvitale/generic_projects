import json
import time
import chess
import pytest
from fastapi.testclient import TestClient
from backend import main
from backend.engine import evaluator


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'DB_PATH', tmp_path / 'coach.sqlite3')
    # Tests create many puzzles: no daily release limit unless a test sets one.
    monkeypatch.setenv('CHESS_COACH_NEW_PUZZLE_LIMIT', '1000')
    monkeypatch.setenv('CHESS_COACH_REVIEW_LIMIT', '1000')
    with TestClient(main.app) as c:
        yield c


def test_game_legality_versions_and_persistence(client):
    g = client.post('/api/games', json={}).json()
    path = '/api/games/' + g['id'] + '/moves'
    assert client.post(path, json={'move':'e2e5','version':0,'actor':'human'}).status_code == 422
    assert client.post(path, json={'move':'e2e4','version':0,'actor':'maia'}).status_code == 409
    assert client.post(path, json={'move':'e2e4','version':0,'actor':'human'}).json()['version'] == 1
    assert client.post(path, json={'move':'e2e4','version':0,'actor':'human'}).status_code == 409
    assert client.get('/api/games/' + g['id']).json()['moves'] == ['e2e4']
    assert client.post('/api/games', json={}, headers={'origin':'https://example.com'}).status_code == 403
    # A reverse proxy keeps the public host: same-origin writes from that host are accepted.
    assert client.post('/api/games', json={}, headers={'origin':'https://coach.example.com','host':'coach.example.com'}).status_code == 200
    assert client.post('/api/games', json={}, headers={'origin':'https://evil.example.com','host':'coach.example.com'}).status_code == 403


def test_special_moves_and_black_scores(client):
    positions = [
        ('4k3/P7/8/8/8/8/8/4K3 w - - 0 1', 'a7a8n'),
        ('r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1', 'e1g1'),
        ('4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1', 'e5d6'),
    ]
    for fen, move in positions:
        g = client.post('/api/games', json={'fen':fen}).json()
        assert client.post(f"/api/games/{g['id']}/moves", json={'move':move,'version':0,'actor':'human'}).status_code == 200
    board = chess.Board('4k3/8/8/8/8/3q4/8/4K3 b - - 0 1')
    assert board.is_valid()
    evaluation = evaluator.evaluate(board, nodes=10000)
    assert evaluation['perspective'] == 'b' and evaluation['cp'] > 500


def seed_exercise():
    # White can mate with Qg7; Qg8+ lets the king capture the queen.
    fen = '7k/8/5KQ1/8/8/8/8/8 w - - 0 1'
    with main.database() as con:
        con.execute('INSERT INTO games(id,initial_fen,moves,player_color,elo,title,created_at,analysis,analysis_version,source) VALUES(?,?,?,?,?,?,?,?,?,?)', ('seed',fen,'[]','w',1500,'Test',main.now(),None,None,'pgn'))
        con.execute('INSERT INTO exercises(id,game_id,ply,initial_fen,history,theme,best_move,loss,due_at) VALUES(?,?,?,?,?,?,?,?,?)',
                    ('ex','seed',0,fen,'[]','Riconoscere il matto','g6g7',1000,main.now()))
    return 'ex'


def test_puzzle_first_attempt_retry_hint_and_early_practice(client):
    ex = seed_exercise()
    path = '/api/exercises/' + ex
    assert 'best_move' not in client.get('/api/exercises').json()[0]
    s = client.post(path + '/sessions').json()
    assert client.post(path + '/sessions').json()['id'] == s['id']
    bad = client.post(path + '/attempts', json={'move':'g6g8','session_id':s['id'],'version':0})
    assert bad.status_code == 200, bad.text
    assert not bad.json()['success'] and bad.json()['best'] is None
    assert client.post(path + '/attempts', json={'move':'g6g7','session_id':s['id'],'version':0}).status_code == 409
    good = client.post(path + '/attempts', json={'move':'g6g7','session_id':s['id'],'version':1}).json()
    assert good['success'] and good['closed']
    p = client.get('/api/profile').json()
    assert p['independentAttempts'] == 1 and p['unaidedSuccesses'] == 0
    practice = client.post(path + '/sessions').json()
    assert practice['exposure'] == 'practice'
    assert client.get('/api/profile').json()['due'] == 1
    assert client.post(path+'/hint',json={'session_id':practice['id']}).status_code == 200
    assisted = client.post(path+'/attempts',json={'move':'g6g7','session_id':practice['id'],'version':0}).json()
    assert assisted['success'] and assisted['assisted']
    assert client.get('/api/profile').json()['unaidedSuccesses'] == 0
    assert client.get('/api/exercises').json()[0]['streak'] == 0


def test_puzzle_hints_name_the_kind_of_move_then_the_piece_and_record_what_was_missed(client):
    ex = seed_exercise()
    path = '/api/exercises/' + ex
    s = client.post(path + '/sessions').json()
    first = client.post(path + '/hint', json={'session_id': s['id']}).json()
    assert [h['title'] for h in first['hints']] == ['Mossa forzante'] and 'uno scacco' in first['hint'] and not first['last']
    second = client.post(path + '/hint', json={'session_id': s['id']}).json()
    assert second['hints'][1] == {'level': 2, 'title': 'Dove guardare', 'text': 'Guarda la tua donna in g6: è il pezzo che muove.', 'squares': ['g6']}
    assert second['last'] and client.post(path + '/hint', json={'session_id': s['id']}).json()['hints'] == second['hints']
    with main.database() as con:
        stored = con.execute('SELECT hints, solution FROM puzzle_sessions WHERE id=?', (s['id'],)).fetchone()
    assert stored['hints'] == 2 and json.loads(stored['solution'])['kind'] == 'forcing'
    # A solution shown without hints is recorded as well.
    client.post(path + '/attempts', json={'move': 'g6g7', 'session_id': s['id'], 'version': 0})
    again = client.post(path + '/sessions').json()
    assert client.post(path + '/reveal', json={'session_id': again['id']}).json()['closed']
    with main.database() as con:
        assert json.loads(con.execute('SELECT solution FROM puzzle_sessions WHERE id=?', (again['id'],)).fetchone()[0])['move'] == 'g6g7'


def test_reveal_and_review_schedule(client):
    seed_exercise()
    s = client.post('/api/exercises/ex/sessions').json()
    result = client.post('/api/exercises/ex/reveal',json={'session_id':s['id']}).json()
    assert result['closed'] and result['assisted'] and result['best']['pv']
    # Why the move works comes with it: the Puzzle shows it under the solution, with no questionnaire first.
    assert result['solution']['move'] == 'g6g7' and result['solution']['kind'] == 'forcing'
    assert client.post('/api/exercises/ex/reveal',json={'session_id':s['id']}).status_code == 409
    with main.database() as con:
        con.execute("UPDATE exercises SET due_at='2000-01-01' WHERE id='ex'")
        con.execute("UPDATE training_memory SET review_after='2000-01-01T00:00:00+00:00'")
    s = client.post('/api/exercises/ex/sessions').json()
    assert s['exposure'] == 'review'
    result = client.post('/api/exercises/ex/attempts',json={'session_id':s['id'],'version':0,'move':'g6g7'}).json()
    assert result['success']
    assert client.get('/api/profile').json()['unaidedSuccesses'] == 1
    assert client.get('/api/exercises').json()[0]['streak'] == 1


def wait_analysis(client, game_id):
    job_id = client.post(f'/api/games/{game_id}/analysis').json()['jobId']
    for _ in range(300):
        job = client.get('/api/jobs/' + job_id).json()
        if job['status'] != 'running':
            assert job['status'] == 'complete', job
            return job['result']
        time.sleep(.05)
    pytest.fail('analysis timed out')


def test_drill_budget_and_only_new_decisions_analyzed(client):
    assert len(client.get('/api/drills').json()) == 5
    g = client.post('/api/drills/italiana/start',json={'target':3}).json()
    assert g['drill']['startPly'] == 6 and not g['drill']['complete']
    while not g['drill']['complete']:
        g = client.post(f"/api/games/{g['id']}/moves",json={'move':g['legalMoves'][0],'version':g['version'],'actor':'human' if g['turn']==g['playerColor'] else 'maia'}).json()
    assert g['drill']['decisions'] == 3
    assert client.post(f"/api/games/{g['id']}/moves",json={'move':g['legalMoves'][0],'version':g['version'],'actor':'maia'}).status_code == 409
    result = wait_analysis(client,g['id'])
    assert len(result['decisions']) == 3
    assert all(d['ply']>=6 for d in result['decisions'])


def every_position_clear(monkeypatch):
    """The game of a test becomes puzzles whatever backend/clarity.py would say: the test is about something else."""
    from backend import clarity
    monkeypatch.setattr(clarity, 'judge', lambda board, played=None, elo=None, **_: {'v': clarity.VERSION, 'kind': 'material'})


def test_import_analysis_and_personal_drill(client, monkeypatch):
    # 3.Qxe5+ loses the queen, but the strongest move the puzzle rejects (c3 against Bc4) loses only at depth.
    every_position_clear(monkeypatch)
    body={'pgn':'[White "Test"]\n[Black "Other"]\n\n1. e4 e5 2. Qh5 Nc6 3. Qxe5+ Nxe5 *','color':'w'}
    response=client.post('/api/import',json=body)
    assert response.status_code==200,response.text
    g=response.json()
    assert client.post('/api/import',json=body).json()['id']==g['id']
    analysis=wait_analysis(client,g['id'])
    assert analysis['reviewVersion'] == 3 and len(analysis['moves']) == 6
    board=chess.Board()
    for entry,move in zip(analysis['moves'],g['moves']):
        assert entry['fen'] == board.fen() and entry['played'] == move
        assert entry['actual']['perspective'] == ('w' if board.turn else 'b')
        assert entry['isPlayer'] == (board.turn == chess.WHITE)
        choices = entry['stockfishCandidates']
        assert len(choices) == min(3, board.legal_moves.count())
        assert choices[0] == entry['best']
        assert len({choice['pv'][0] for choice in choices}) == len(choices)
        assert [choice['cp'] for choice in choices] == sorted([choice['cp'] for choice in choices], reverse=True)
        for choice in choices:
            assert choice['perspective'] == ('w' if board.turn else 'b')
            assert chess.Move.from_uci(choice['pv'][0]) in board.legal_moves
            line = board.copy()
            for uci, san in zip(choice['pv'], choice['san']):
                assert line.san(chess.Move.from_uci(uci)) == san
                line.push_uci(uci)
        board.push_uci(move)
    assert any(d['played']=='h5e5' and d['loss']>180 for d in analysis['critical'])
    exs=client.get('/api/exercises').json()
    assert exs
    drill=client.post('/api/drills/personal:'+exs[0]['id']+'/start',json={}).json()
    assert drill['fen']==exs[0]['fen']
    assert drill['playerColor']==exs[0]['turn']
    assert client.post('/api/import',json={'pgn':'1. e5 *'}).status_code==422


def test_forced_moves_are_in_step_review_but_not_personal_weaknesses(client):
    g=client.post('/api/games',json={'color':'b','fen':'k7/8/2KQ4/8/8/8/8/8 b - - 0 1'}).json()
    assert g['legalMoves'] == ['a8a7']
    assert client.post(f"/api/games/{g['id']}/moves",json={'move':'a8a7','version':0,'actor':'human'}).status_code == 200
    analysis=wait_analysis(client,g['id'])
    assert len(analysis['moves']) == 1 and analysis['moves'][0]['forced']
    assert analysis['moves'][0]['label'] == 'Mossa obbligata'
    assert len(analysis['moves'][0]['stockfishCandidates']) == 1
    assert analysis['decisions'] == [] and analysis['critical'] == []


def test_a_puzzle_shows_the_opponent_move_that_led_to_it(client):
    # After 1...e5 the en passant capture dxe6 only makes sense if the double step is visible.
    fen = '4k3/4p3/8/3P4/8/8/8/4K3 b - - 0 1'
    with main.database() as con:
        con.execute('INSERT INTO games(id,initial_fen,moves,player_color,elo,title,created_at,analysis,analysis_version,source) VALUES(?,?,?,?,?,?,?,?,?,?)', ('ep',fen,'["e7e5"]','w',1500,'Test',main.now(),None,None,'pgn'))
        con.execute('INSERT INTO exercises(id,game_id,ply,initial_fen,history,theme,best_move,loss,due_at) VALUES(?,?,?,?,?,?,?,?,?)',
                    ('ex-ep','ep',1,fen,'["e7e5"]','Presa en passant','d5e6',300,main.now()))
    seed_exercise()
    exercises = {e['id']: e for e in client.get('/api/exercises').json()}
    assert exercises['ex-ep']['lastMove'] == 'e7e5' and 'd5e6' in exercises['ex-ep']['legalMoves']
    assert exercises['ex']['lastMove'] is None


def test_a_puzzle_has_a_short_code_from_game_number_move_and_side(client):
    fen = '4k3/4p3/8/3P4/8/8/8/4K3 b - - 0 1'
    with main.database() as con:
        con.execute('INSERT INTO games(id,initial_fen,moves,player_color,elo,title,created_at,analysis,analysis_version,source) VALUES(?,?,?,?,?,?,?,?,?,?)', ('ep',fen,'["e7e5"]','w',1500,'Test',main.now(),None,None,'pgn'))
        con.execute('INSERT INTO exercises(id,game_id,ply,initial_fen,history,theme,best_move,loss,due_at) VALUES(?,?,?,?,?,?,?,?,?)',
                    ('ex-ep','ep',1,fen,'["e7e5"]','Presa en passant','d5e6',300,main.now()))
        con.execute('INSERT INTO exercises(id,game_id,ply,initial_fen,history,theme,best_move,loss,due_at) VALUES(?,?,?,?,?,?,?,?,?)',
                    ('ex-ep0','ep',0,fen,'[]','Prima mossa','e7e6',300,main.now()))
        number = con.execute("SELECT number FROM games WHERE id='ep'").fetchone()[0]
    codes = {e['id']: e['code'] for e in client.get('/api/exercises').json()}
    # After 1...e5 White is to move at move 2; before it, Black at move 1.
    assert codes['ex-ep'] == f'{number}-2B' and codes['ex-ep0'] == f'{number}-1N'
    assert client.get('/api/exercises/ex-ep').json()['code'] == f'{number}-2B'

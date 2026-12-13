from test_coach import client, seed_exercise
from backend import main

KEY = '7k/8/5KQ1/8/8/8/8/8 w - -'


def seed():
    seed_exercise()
    with main.database() as con:
        con.execute("UPDATE exercises SET position_key=? WHERE id='ex'", (KEY,))


def guess(client, session, move, version):
    return client.post('/api/exercises/ex/attempts', json={'session_id': session, 'move': move, 'version': version}).json()


def test_each_guess_keeps_the_hint_seen_before_it_and_progress_says_which_hint_did_not_suffice(client):
    seed()
    s = client.post('/api/exercises/ex/sessions').json()['id']
    assert not guess(client, s, 'g6g8', 0)['success']
    first = client.post('/api/exercises/ex/hint', json={'session_id': s}).json()
    assert not guess(client, s, 'g6g8', 1)['success']
    second = client.post('/api/exercises/ex/hint', json={'session_id': s}).json()
    assert guess(client, s, 'g6g7', 2)['success']
    keys = [main.puzzle_history.hint_key(h['title']) for h in second['hints']]
    assert keys[0] == 'kind' and len(keys) == 2 and len(first['hints']) == 1
    with main.database() as con:
        rows = [tuple(r) for r in con.execute("SELECT move, hint_level, hint FROM attempts WHERE session_id=? ORDER BY id", (s,))]
    assert rows == [('g6g8', 0, None), ('g6g8', 1, 'kind'), ('g6g7', 2, keys[1])]
    hints = {h['key']: h for h in client.get('/api/gaps').json()['hints']}
    assert (hints['kind']['wrong'], hints['kind']['solved']) == (1, 0)
    assert (hints[keys[1]]['solved'], hints[keys[1]]['wrong']) == (1, 0)


def test_a_wrong_move_played_again_in_a_later_session_is_named_and_listed(client):
    seed()
    s1 = client.post('/api/exercises/ex/sessions').json()['id']
    first = guess(client, s1, 'g6g8', 0)
    assert first['repeated'] is None
    # The same wrong move twice in one session is not a repetition across sessions.
    assert guess(client, s1, 'g6g8', 1)['repeated'] is None
    client.post('/api/exercises/ex/reveal', json={'session_id': s1})
    assert client.get('/api/gaps').json()['repeats'] == []
    s2 = client.post('/api/exercises/ex/sessions').json()['id']
    again = guess(client, s2, 'g6g8', 0)
    assert again['repeated']['sessions'] == 1 and again['repeated']['san'] == 'Qg8+'
    [listed] = client.get('/api/gaps').json()['repeats']
    assert (listed['exercise'], listed['san'], listed['sessions'], listed['persistent']) == ('ex', 'Qg8+', 2, True)


def test_a_puzzle_stays_persistent_until_three_sessions_without_the_repeated_move(client):
    seed_exercise()
    with main.database() as con:
        con.execute("UPDATE exercises SET position_key=? WHERE id='ex'", (KEY,))
        for i in (1, 2):
            con.execute("INSERT INTO puzzle_sessions(id,exercise_id,created_at,status,guesses,exposure) VALUES(?,?,?,?,?,?)",
                        (f's{i}', 'ex', main.now(), 'revealed', 1, 'review'))
            con.execute("INSERT INTO attempts(exercise_id,move,success,assisted,created_at,session_id,is_first,exposure) VALUES(?,?,?,?,?,?,?,?)",
                        ('ex', 'g6g8', 0, 0, main.now(), f's{i}', 1, 'review'))
        assert main.puzzle_history.persistent(con, 'ex')
        # Three later sessions without the repeated move end the persistence.
        for i in (3, 4, 5):
            con.execute("INSERT INTO puzzle_sessions(id,exercise_id,created_at,status,guesses,exposure) VALUES(?,?,?,?,?,?)",
                        (f's{i}', 'ex', main.now() + str(i), 'complete', 1, 'review'))
        assert not main.puzzle_history.persistent(con, 'ex')


def test_the_cap_holds_the_review_stage_of_a_persistent_puzzle(client):
    seed()
    with main.database() as con:
        con.execute("UPDATE exercises SET streak=2 WHERE id='ex'")
        for i in (1, 2):
            con.execute("INSERT INTO puzzle_sessions(id,exercise_id,created_at,status,guesses,exposure) VALUES(?,?,?,?,?,?)",
                        (f'old{i}', 'ex', main.now(), 'revealed', 1, 'review'))
            con.execute("INSERT INTO attempts(exercise_id,move,success,assisted,created_at,session_id,is_first,exposure) VALUES(?,?,?,?,?,?,?,?)",
                        ('ex', 'g6g8', 0, 0, main.now(), f'old{i}', 1, 'review'))
    s = client.post('/api/exercises/ex/sessions').json()['id']
    result = guess(client, s, 'g6g7', 0)
    assert result['success'] and result['scheduled']
    # Without the repeated mistake a third success would retire it, and the next review would be three days away.
    row = client.get('/api/exercises/ex').json()
    assert row['retired'] is None and row['streak'] == 2


def test_a_move_accepted_once_on_a_position_stays_accepted(client):
    # Puzzle 96-22B: Bc4+ passed on one day and failed on another, only from engine noise near the threshold.
    seed()
    s1 = client.post('/api/exercises/ex/sessions').json()['id']
    assert not guess(client, s1, 'g6g8', 0)['success']
    with main.database() as con:
        con.execute("UPDATE attempts SET success=1 WHERE session_id=?", (s1,))
    client.post('/api/exercises/ex/reveal', json={'session_id': s1})
    s2 = client.post('/api/exercises/ex/sessions').json()['id']
    assert guess(client, s2, 'g6g8', 0)['success']


def test_a_borderline_loss_is_judged_again_in_one_search(monkeypatch):
    import chess
    board, move = chess.Board(), chess.Move.from_uci('d2d4')
    line = lambda uci, cp: {'cp': cp, 'mate': None, 'pv': [uci], 'san': []}
    best, actual = line('e2e4', -228), line('d2d4', -310)
    asked = []
    monkeypatch.setattr(main.mistakes.evaluator, 'rank', lambda b, moves, nodes: asked.append(moves) or [line('e2e4', -300), line('d2d4', -330)])
    # 0.82 lost in two searches, 0.30 in one: the same-search comparison decides.
    assert not main.mistakes.accepted(best, actual) and main.mistakes.judge(board, move, best, actual)
    assert asked == [[chess.Move.from_uci('e2e4'), move]]
    # Far from the threshold the first verdict stands, without another search.
    assert not main.mistakes.judge(board, move, best, line('d2d4', -500)) and len(asked) == 1


def test_a_rejected_move_that_still_mates_says_a_quicker_mate_exists(client):
    # Puzzle 78-34B: 34.h7 mates in 4, yet 34.Qg7# mates at once; it was shown as "refuted", the line cut before the mate.
    fen = '1rq2k2/p4p2/4R2P/8/6Q1/8/PPP2PP1/3R2K1 w - - 0 34'
    with main.database() as con:
        con.execute('INSERT INTO games(id,initial_fen,moves,player_color,elo,title,created_at,analysis,analysis_version,source) VALUES(?,?,?,?,?,?,?,?,?,?)', ('slow',fen,'[]','w',1500,'Test',main.now(),None,None,'pgn'))
        con.execute('INSERT INTO exercises(id,game_id,ply,initial_fen,history,theme,best_move,loss,due_at) VALUES(?,?,?,?,?,?,?,?,?)',
                    ('slow','slow',0,fen,'[]','Riconoscere il matto','g4g7',1000,main.now()))
    s = client.post('/api/exercises/slow/sessions').json()['id']
    slow = client.post('/api/exercises/slow/attempts', json={'session_id': s, 'move': 'h6h7', 'version': 0}).json()
    assert not slow['success'] and slow['slowerMate'] == 4
    assert 'matto (in 4)' in slow['message'] and slow['actual']['san'][-1].endswith('#')
    # A move that does not mate and drops a piece (Rd2 leaves Re6 to ...Qxe6) keeps the usual verdict, even at +9.
    other = client.post('/api/exercises/slow/attempts', json={'session_id': s, 'move': 'd1d2', 'version': 1}).json()
    assert not other['success'] and other['slowerMate'] is None and other['missedMate'] is None and 'alternativa migliore' in other['message']


def test_a_rejected_move_that_stays_won_says_a_mate_was_missed(client):
    # Puzzle 33-22B: Nxd6# mates at once, Nxe7 stays at +10 and was called "refuted".
    fen = 'B2qkb2/3brp2/p2p3p/2p1pNp1/4P3/3P2BP/1PPQ1PP1/R4RK1 w - - 1 22'
    with main.database() as con:
        con.execute('INSERT INTO games(id,initial_fen,moves,player_color,elo,title,created_at,analysis,analysis_version,source) VALUES(?,?,?,?,?,?,?,?,?,?)', ('won',fen,'[]','w',1500,'Test',main.now(),None,None,'pgn'))
        con.execute('INSERT INTO exercises(id,game_id,ply,initial_fen,history,theme,best_move,loss,due_at) VALUES(?,?,?,?,?,?,?,?,?)',
                    ('won','won',0,fen,'[]','Riconoscere il matto','f5d6',1000,main.now()))
    s = client.post('/api/exercises/won/sessions').json()['id']
    won = client.post('/api/exercises/won/attempts', json={'session_id': s, 'move': 'f5e7', 'version': 0}).json()
    assert not won['success'] and won['slowerMate'] is None, won
    assert won['missedMate'] == 1, ' '.join(won['actual']['san'])
    assert 'vince, ma c\'è un matto in 1' in won['message'] and won['actual']['cp'] >= main.OUTCOME_CAP_CP

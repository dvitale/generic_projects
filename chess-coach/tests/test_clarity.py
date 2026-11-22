import json
import chess
from test_coach import client, seed_exercise
from backend import clarity, main


def test_a_mate_or_a_won_piece_within_three_moves_makes_a_clear_puzzle():
    # Back-rank mate in one.
    assert clarity.verdict(chess.Board('6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1'))['kind'] == 'mate'
    # Mate in one, where the strongest rejected move still mates, only later.
    found = clarity.verdict(chess.Board('r6k/8/5KQ1/8/8/8/8/8 w - - 0 1'), played='g6g8')
    assert found['kind'] == 'mate' and found['san'] == 'Qg7#' and found['wrong']['mate'] > 1
    # The queen left en prise is taken at once.
    found = clarity.verdict(chess.Board('4k3/8/8/3q4/8/8/3Q4/4K3 w - - 0 1'))
    assert found['kind'] == 'material' and found['san'] == 'Qxd5' and found['solution']['gain'] >= clarity.GAIN


def test_saving_a_piece_the_game_move_loses_is_a_clear_defence():
    # The pawn on d4 attacks the queen: any queen move keeps it, the game move Kg1 leaves it to dxe3.
    board = chess.Board('k7/8/8/8/3p4/4Q3/8/7K w - - 0 1')
    found = clarity.verdict(board, played='h1g1')
    assert found['kind'] == 'defence' and found['wrong']['san'] == 'Kg1' and found['wrong']['gain'] <= -8


def test_a_position_where_the_strong_moves_differ_only_at_engine_depth_is_unclear():
    # The opening position: every strong move passes and none wins anything within three moves.
    found = clarity.verdict(chess.Board())
    assert found['kind'] == 'unclear' and not clarity.clear(found)
    # Even a weak game move is not refuted concretely there.
    assert clarity.verdict(chess.Board(), played='a2a3')['kind'] == 'unclear'


def test_the_horizon_never_stops_mid_exchange():
    board = chess.Board('4k3/8/8/3r4/8/8/3R4/3RK3 w - - 0 1')
    # Rxd5 wins a rook; a line cut before Black would recapture still counts the exchange that follows.
    assert clarity.swing(board, ['d2d5'], chess.WHITE) == (5, False)
    assert clarity.swing(board, ['d2d5', 'e8e7', 'd5d7', 'e7d7', 'd1d7', 'e8e7'], chess.WHITE, plies=3)[0] == 5


def seed(con, ident, fen, moves, ply=0):
    con.execute('INSERT INTO games(id,initial_fen,moves,player_color,elo,title,created_at,analysis,analysis_version,source) VALUES(?,?,?,?,?,?,?,?,?,?)',
                (ident, fen, json.dumps(moves), 'w', 1500, 'Test', main.now(), None, None, 'pgn'))
    return main.store_exercise(con, {'id': ident, 'revision': 0, 'initial_fen': fen}, moves,
                               {'ply': ply, 'theme': 'Conseguenze tattiche', 'loss': 300, 'best': {'pv': ['d2d5']}}, main.now())


def test_puzzles_stored_before_the_rule_are_judged_once_and_the_unclear_ones_leave_the_rotation(client):
    with main.database() as con:
        unclear = seed(con, 'opening', chess.STARTING_FEN, ['a2a3'])
        sharp = seed(con, 'queen', '4k3/8/8/3q4/8/8/3Q4/4K3 w - - 0 1', ['e1f1'])
    main.judge_puzzle_clarity()
    with main.database() as con:
        rows = {r['id']: (r['retired'], json.loads(r['clarity'])['kind']) for r in con.execute('SELECT * FROM exercises')}
    assert rows == {unclear: ('unclear', 'unclear'), sharp: (None, 'material')}
    assert [e['id'] for e in client.get('/api/exercises').json()] == [sharp]
    # Judged once: a later start leaves the stored verdict alone.
    with main.database() as con:
        con.execute("UPDATE exercises SET clarity=json_set(clarity,'$.kind','mate') WHERE id=?", (sharp,))
    main.judge_puzzle_clarity()
    with main.database() as con:
        assert json.loads(con.execute('SELECT clarity FROM exercises WHERE id=?', (sharp,)).fetchone()[0])['kind'] == 'mate'


def test_game_analysis_makes_a_puzzle_only_of_a_clear_position(client, monkeypatch):
    seen = []
    def judged(board, played=None, elo=None, **_):  # clarity.judge
        seen.append(played)
        return {'v': clarity.VERSION, 'kind': 'unclear'}
    monkeypatch.setattr(clarity, 'judge', judged)
    pgn = '[FEN "6k1/8/5KQ1/8/8/8/6P1/8 b - - 0 1"]\n[SetUp "1"]\n\n1... Kh8 2. Qg8+ *'
    game = client.post('/api/import', json={'pgn': pgn, 'color': 'w'}).json()
    job = client.post(f"/api/games/{game['id']}/analysis", json={}).json()
    status = client.get('/api/jobs/' + job['jobId']).json()
    import time
    for _ in range(300):
        if status['status'] != 'running':
            break
        time.sleep(0.1)
        status = client.get('/api/jobs/' + job['jobId']).json()
    assert status['status'] == 'complete' and seen == ['g6g8']
    assert client.get('/api/exercises').json() == []


PUZZLE_90_9B = 'rn1qkb1r/pp3ppp/2p1p3/3p4/3P1Bn1/2N5/PPPQPP2/2KR1BNR w kq - 0 9'


def test_a_try_rejected_only_at_depth_stands_and_one_that_loses_material_does_not():
    # Puzzle 90-9B: ...Nxf2 forks the rooks. e4 opens the second rank to the queen; Be3 guards f2 too and keeps a
    # piece more, the engine only prefers e4 at depth. f3 and Bh3 let the fork through.
    board = chess.Board(PUZZLE_90_9B)
    best = main.evaluator.evaluate(board, nodes=150000)
    for uci, verdict in [('f4e3', True), ('f2f3', False), ('f1h3', False)]:
        actual = main.evaluator.evaluate(board, chess.Move.from_uci(uci), nodes=150000)
        assert clarity.stands(board, best, actual) is verdict, uci
    # A slower mate never stands against a mate in one.
    board = chess.Board('r6k/8/5KQ1/8/8/8/8/8 w - - 0 1')
    best = main.evaluator.evaluate(board, nodes=50000)
    assert not clarity.stands(board, best, main.evaluator.evaluate(board, chess.Move.from_uci('g6g8'), nodes=50000))


def test_an_attempt_that_stands_solves_the_puzzle_and_names_the_engine_move(client, monkeypatch):
    from test_coach import seed_exercise
    seed_exercise()
    monkeypatch.setattr(clarity, 'stands', lambda board, best, actual: actual['pv'][0] == 'g6f7')
    s = client.post('/api/exercises/ex/sessions').json()
    result = client.post('/api/exercises/ex/attempts', json={'move': 'g6f7', 'session_id': s['id'], 'version': 0}).json()
    assert result['success'] and result['closed'] and result['alternative'] == 'Qg7#'
    assert 'non perde nulla' in result['message']


def maia_says(monkeypatch, moves):
    monkeypatch.setattr(clarity.maia, 'available', lambda: True)
    monkeypatch.setattr(clarity.maia, 'predict', lambda fen, a, b: {'moves': [{'uci': u, 'probability': p} for u, p in moves]})


def test_the_wrong_answers_are_the_moves_a_player_of_the_rating_would_try(monkeypatch):
    # Puzzle 90-9B at 1145, as Maia predicts it: Nh3 guards f2, Bg3 loses only at depth, f3 lets ...Nf2 fork the rooks.
    maia_says(monkeypatch, [('g1h3', .24), ('f4g3', .2), ('f2f3', .15), ('e2e3', .09)])
    found = clarity.verdict(chess.Board(PUZZLE_90_9B), elo=1145)
    statuses = {t['san']: t['status'] for t in found['tries']}
    # f3 ...Nf2 loses the exchange or a whole rook depending on the search: a defence puzzle on f3, or not clear.
    assert found['kind'] == 'defence' and found['wrong']['san'] == 'f3' and statuses['f3'] == 'falls' or found['kind'] == 'unclear' and statuses['f3'] == 'stands'
    assert {statuses['Nh3'], statuses['Bg3']} <= {'accepted', 'stands'} and 'e3' not in statuses
    # When nothing a player would try walks into a trap, there is nothing to learn.
    maia_says(monkeypatch, [('g1h3', .24), ('f4g3', .2)])
    found = clarity.verdict(chess.Board(PUZZLE_90_9B), elo=1145)
    assert found['kind'] == 'unclear' and found['reason'] == 'stands'


def test_the_game_move_is_always_one_of_the_tries(monkeypatch):
    maia_says(monkeypatch, [('e3d3', .5), ('e3e4', .2)])
    found = clarity.verdict(chess.Board('k7/8/8/8/3p4/4Q3/8/7K w - - 0 1'), played='h1g1', elo=1500)
    assert found['kind'] == 'defence' and found['wrong']['san'] == 'Kg1' and found['tries'][0]['game']


def test_a_habit_whose_fault_does_not_show_within_three_moves_makes_the_puzzle_unclear(monkeypatch):
    # Puzzle 90-9B: f3 falls, but a player who keeps playing Bg3 (rejected only at depth) cannot see why from the puzzle.
    maia_says(monkeypatch, [('f2f3', .15)])
    real, judged = clarity.holds, clarity.accepted
    # Bg3 is close to e4 for the engine: rejected here, so the test does not depend on the search.
    monkeypatch.setattr(clarity, 'accepted', lambda best, actual: actual['pv'][0] != 'f4g3' and judged(best, actual))
    monkeypatch.setattr(clarity, 'holds', lambda best, actual, good, bad: False if actual['pv'][0] == 'f4g3' else real(best, actual, good, bad))
    found = clarity.verdict(chess.Board(PUZZLE_90_9B), elo=1145, habits=['f4g3'])
    habit = next(t for t in found['tries'] if t['san'] == 'Bg3')
    assert habit['habit'] and habit['status'] == 'hidden'
    assert found['kind'] == 'unclear' and found['reason'] == 'habit' and found['habit'] == 'Bg3'
    # A habit that holds (accepted at the attempt as well) leaves the verdict to the other tries.
    monkeypatch.setattr(clarity, 'holds', lambda best, actual, good, bad: True)
    found = clarity.verdict(chess.Board(PUZZLE_90_9B), elo=1145, habits=['f4g3'])
    assert found.get('reason') != 'habit' and next(t for t in found['tries'] if t['san'] == 'Bg3')['status'] in ('stands', 'accepted')


def test_the_puzzle_is_judged_on_the_solution_the_hints_explain(monkeypatch):
    # Mate in one two ways: judged on the one the hints talk about, the engine's own first choice is not a wrong answer.
    maia_says(monkeypatch, [('h1h2', .3)])
    board = chess.Board('k7/8/1K6/8/8/8/8/2R4R w - - 0 1')
    for solution, san in (('c1c8', 'Rc8#'), ('h1h8', 'Rh8#')):
        found = clarity.verdict(board, elo=1145, solution=solution)
        assert found['san'] == san and found['kind'] in ('mate', 'unclear')
        assert all(t['san'] not in ('Rc8#', 'Rh8#') for t in found['tries'])
    # A stored solution the engine no longer accepts is not used: the engine's best is.
    found = clarity.verdict(board, elo=1145, solution='c1c2')
    assert found['san'] in ('Rc8#', 'Rh8#')


def test_the_player_habits_are_passed_to_the_clarity_and_a_repeated_move_judges_again(client, monkeypatch):
    seed_exercise()
    with main.database() as con:
        con.execute("UPDATE exercises SET position_key='7k/8/5KQ1/8/8/8/8/8 w - -' WHERE id='ex'")
    seen = []
    monkeypatch.setattr(clarity, 'judge', lambda board, played=None, elo=None, solution=None, habits=(): seen.append((solution, list(habits))) or {'v': clarity.VERSION, 'kind': 'mate'})
    later = []
    monkeypatch.setattr(main, 'judge_later', later.append)
    result = None
    for _ in range(2):
        s = client.post('/api/exercises/ex/sessions').json()
        result = client.post('/api/exercises/ex/attempts', json={'move': 'g6g8', 'session_id': s['id'], 'version': 0}).json()
        client.post('/api/exercises/ex/reveal', json={'session_id': s['id']})
    assert result and result['repeated'] and later == ['ex']
    main.judge_exercise('ex')
    assert seen[-1] == ('g6g7', ['g6g8'])

import json

import pytest
from backend import main, serious
from test_coach import client


def new(client, **extra):
    return client.post('/api/games', json={'serious': True, 'elo': 800, **extra})


def play(client, g, *moves):
    for i, move in enumerate(moves):
        g = client.post(f"/api/games/{g['id']}/moves", json={'move': move, 'actor': 'maia' if i % 2 else 'human', 'version': g['version'], 'revision': g['revision']}).json()
    return g


def test_no_help_while_it_lasts_then_everything_opens(client):
    g = new(client).json()
    assert g['serious'] and g['title'] == 'Partita seria con Maia 800' and g['moveSelection'] == serious.SELECTION
    g = play(client, g, 'e2e4', 'e7e5')
    body = {'version': 2, 'revision': 0}
    assert not g['canUndo']
    for path, data in {'suggestion': body, 'undo': body, 'reset': body, 'analysis': {}, 'level': {'elo': 600, 'revision': 0}, 'blunder/seen': {'ply': 0}}.items():
        assert client.post(f"/api/games/{g['id']}/{path}", json=data).status_code == 409, path
    assert client.get(f"/api/games/{g['id']}/evaluation?ply=2").status_code == 409
    assert client.get(f"/api/games/{g['id']}/blunder?ply=0").status_code == 409
    assert client.get('/api/games/' + g['id']).json()['moves'] == ['e2e4', 'e7e5']
    assert client.post(f"/api/games/{g['id']}/resign", json=body).json()['result'] == '0-1'
    assert client.get(f"/api/games/{g['id']}/evaluation?ply=2").status_code == 200
    # Finished, but the moves stay as they were played.
    assert client.post(f"/api/games/{g['id']}/undo", json={'version': 2, 'revision': 1}).status_code == 409


def test_a_free_game_keeps_its_help(client):
    g = play(client, client.post('/api/games', json={}).json(), 'e2e4', 'e7e5')
    assert not g['serious'] and g['canUndo'] and client.get(f"/api/games/{g['id']}/evaluation?ply=2").status_code == 200


def test_only_one_at_a_time_and_only_against_maia_from_the_start(client):
    g = new(client).json()
    assert client.get('/api/serious').json()['open'] == {'id': g['id'], 'number': g['number'], 'elo': 800}
    assert new(client).status_code == 409 and client.post('/api/games', json={}).status_code == 200
    client.post(f"/api/games/{g['id']}/resign", json={'version': 0, 'revision': 0})
    # Given up before a move: neither a defeat nor an open game.
    state = client.get('/api/serious').json()
    assert state['open'] is None and state['levels'] == [] and state['level'] == 800
    assert new(client, opponent='stockfish').status_code == 422
    assert new(client, engine='experimental').status_code == 422
    assert new(client, fen='4k3/8/8/8/8/8/4P3/4K3 w - - 0 1').status_code == 422


def test_maia_never_offers_to_resign(client, monkeypatch):
    monkeypatch.setattr(main.evaluator, 'evaluate', lambda *a, **k: {'cp': -3000, 'mate': None})
    moves = ['g1f3', 'g8f6', 'f3g1', 'f6g8'] * 20 + ['e2e4']
    row = {'elo': 800, 'source': 'maia', 'termination': None, 'resign_declined': None, 'initial_fen': main.chess.STARTING_FEN, 'player_color': 'w'}
    monkeypatch.setattr(main, 'reconstruct', lambda fen, m: main.chess.Board('4k3/8/8/8/8/8/4P3/4K3 b - - 0 1'))
    assert main.bot_resigns(row | {'serious': 0}, moves) and not main.bot_resigns(row | {'serious': 1}, moves)


@pytest.mark.parametrize('results,expected', [
    ([], (800, 0, None)),
    ([(800, 1)] * 6, (800, 6, None)),
    ([(800, 1)] * 7, (1100, 0, 'up')),
    ([(800, 0)] * 7, (600, 0, 'down')),
    ([(800, .5)] * 12, (800, 5, None)),
    # Only the last ten count: the three old defeats leave the window.
    ([(800, 0)] * 3 + [(800, 1), (800, 0)] + [(800, 1)] * 6, (1100, 0, 'up')),
    ([(800, 1)] * 7 + [(1100, 0)], (1100, 0, None)),
    # The player's own choice of level restarts the count there; the ladder has a bottom.
    ([(800, 1)] * 5 + [(1400, 1)], (1400, 1, None)),
    ([(600, 0)] * 9, (600, 0, None)),
])
def test_the_level_follows_the_last_ten_results(results, expected):
    found = serious.propose(results)
    assert (found['level'], found['points'], found['moved']) == expected


def test_results_and_progress_are_kept_apart(client):
    e = lambda cp: {'cp': cp, 'mate': None, 'pv': [], 'san': [], 'perspective': 'w'}
    fen = main.chess.STARTING_FEN
    decision = {'ply': 0, 'fen': fen, 'played': 'f2f3', 'playedSan': 'f3', 'best': e(30), 'actual': e(-400), 'loss': 430, 'theme': '', 'forced': False, 'label': ''}
    mate = ['f2f3', 'e7e5', 'g2g4', 'd8h4']
    with main.database() as con:
        for ident, flag, color in (('a', 1, 'w'), ('b', 1, 'b'), ('c', 0, 'w')):
            con.execute('INSERT INTO games(id,initial_fen,moves,player_color,elo,title,created_at,analysis,analysis_version,source,serious) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                        (ident, fen, json.dumps(mate), color, 800, ident, '2026-12-22T10:00:00+00:00', json.dumps({'version': 4, 'decisions': [decision], 'critical': []}), 4, 'maia', flag))
    state = client.get('/api/serious').json()
    assert (state['points'], state['played']) == (1, 2)
    assert state['levels'] == [{'level': 800, 'games': 2, 'wins': 1, 'draws': 0, 'losses': 1, 'analyzed': 2, 'errors': 1, 'overlooked': 0}]
    groups = {g['kind']: g['recent']['games'] for g in client.get('/api/learning-progress').json()['groups']}
    assert groups == {'games': 1, 'drills': 0, 'serious': 1}


def test_an_error_within_reach_decides_before_a_hard_one_even_in_a_lost_position(monkeypatch):
    # Game 297: 9. Bxf6 is an even trade, 18. Rae1 leaves the queen where the rook attacks it.
    def error(ply, fen, move, best, actual, loss, hard):
        return {'ply': ply, 'fen': fen, 'played': move, 'loss': loss, 'hard': hard, 'best': {'cp': best, 'mate': None}, 'actual': {'cp': actual, 'mate': None, 'pv': [move]}}
    trade = error(16, 'r1bq1rk1/ppp2ppp/5n2/4n1B1/8/8/PPP2PPP/RN1QKB1R w KQ - 0 9', 'g5f6', 5, -363, 368, True)
    queen = error(34, '3r2k1/1pN2ppp/p4q2/8/2pP2b1/8/PP1QrPPP/R4RK1 w - - 2 18', 'a1e1', -394, -962, 206, False)
    monkeypatch.setattr(serious.learning, 'decisions', lambda row: row['decisions'])
    assert serious.decisive({'decisions': [trade, queen], 'player_color': 'w'})['label'] == '18. Rae1'
    assert serious.decisive({'decisions': [trade], 'player_color': 'w'})['mark'] == 'hard'

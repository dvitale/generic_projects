import json

import chess
from test_coach import client
from backend import habits, main

# Errors within reach from the player's games (tests/test_reach.py): a rook and a queen left to be taken at once.
RXC2 = ('r4rk1/5ppp/p7/5b2/R6N/1PN4P/1PnR1KP1/8 w - - 0 24', 'd2c2', 'h4f5 f8d8 d2e2', 'd2c2 f5c2 a4a3 f8b8', (777, -598))
QF3 = ('3r2k1/1Q6/4b3/2P5/3q4/r5P1/4B1PN/2R2R1K w - - 0 34', 'b7f3', 'b7e7 a3e3 f1f4', 'b7f3 a3f3 e2f3 g8g7', (1024, 103))
# An error only the engine sees: nothing is lost at once.
QC1 = ('r1bq1rk1/ppp2ppp/2n1p3/8/2PP1B2/P1n1PN1P/5PP1/R2QKB1R w KQ - 1 12', 'd1c1', 'd1c2 e6e5 d4e5', 'd1c1 c3e4 f1d3 e4f6 c4c5', (707, 206))


def add(con, name, case, reply=None, seconds=None, **columns):
    """A game of two moves from the position of `case`: the player's error and the reply, which loses `reply` centipawns
    (None: an analysis of the player's moves only, as the old ones)."""
    fen, played, best, actual, cp = case
    error = {'ply': 0, 'fen': fen, 'played': played, 'playedSan': chess.Board(fen).san(chess.Move.from_uci(played)), 'theme': '', 'forced': False,
             'isPlayer': True, 'best': {'cp': cp[0], 'mate': None, 'pv': best.split(), 'san': []}, 'actual': {'cp': cp[1], 'mate': None, 'pv': actual.split(), 'san': []}}
    analysis = {'decisions': [error]}
    if reply is not None:
        analysis['moves'] = [error, {'ply': 1, 'isPlayer': False, 'best': {'cp': -cp[1], 'mate': None}, 'actual': {'cp': -cp[1] - reply, 'mate': None}}]
    row = {'id': name, 'initial_fen': fen, 'moves': json.dumps(actual.split()[:2]), 'player_color': 'w', 'elo': 600, 'title': name,
           'created_at': f'2030-01-01T00:00:{len(name):02d}', 'analysis': json.dumps(analysis), 'analysis_version': 2, 'source': 'maia',
           'move_times': json.dumps([None if seconds is None else {'emt': seconds}, None]), **columns}
    con.execute(f"INSERT INTO games({','.join(row)}) VALUES({','.join('?' * len(row))})", list(row.values()))


def test_lapses_by_thinking_time_and_the_time_of_each_flagged_move(client):
    with main.database() as con:
        add(con, 'quick', RXC2, seconds=2.4)
        add(con, 'slower', QF3, seconds=12)
        add(con, 'hard', QC1, seconds=1)
        add(con, 'untimed', RXC2)
    pace = client.get('/api/learning-progress').json()['pace']
    # The game without times is left out; the hard error is a decision played at once, not a lapse.
    assert pace['games'] == 3 and pace['quickSeconds'] == habits.QUICK_SECONDS
    assert [(b['decisions'], b['lapses']) for b in pace['bands']] == [(2, 1), (0, 0), (1, 1), (0, 0)]
    quality = client.get('/api/games/quick/decision-quality').json()
    assert quality['quickSeconds'] == 3 and quality['flagged'][0]['seconds'] == 2.4 and quality['flagged'][0]['quick']
    assert quality['moments'][0]['quick']
    slower = client.get('/api/games/slower/decision-quality').json()['flagged'][0]
    assert slower['seconds'] == 12 and not slower['quick']
    untimed = client.get('/api/games/untimed/decision-quality').json()['flagged'][0]
    assert untimed['seconds'] is None and not untimed['quick']


def test_the_bands_read_only_the_most_recent_games(client, monkeypatch):
    monkeypatch.setattr(habits, 'RECENT', 2)
    with main.database() as con:
        for name, seconds in (('a', 1), ('bb', 5), ('ccc', 40)):  # The longer the name, the later the game.
            add(con, name, RXC2, seconds=seconds)
    pace = client.get('/api/learning-progress').json()['pace']
    assert pace['games'] == 2 and [b['lapses'] for b in pace['bands']] == [0, 1, 0, 1]


def test_errors_given_back_by_maia_per_level(client):
    with main.database() as con:
        add(con, 'back', RXC2, reply=400)
        add(con, 'punished', QF3, reply=0)
        add(con, 'small', RXC2, reply=179, elo=800)
        add(con, 'hard', QC1, reply=400, elo=800)  # Not within reach: no error to give back.
        add(con, 'old', RXC2, elo=800)  # No analysis of the reply.
        add(con, 'other', RXC2, reply=400, elo=800, engine='experimental')
        add(con, 'import', RXC2, reply=400, elo=800, source='pgn')
        add(con, 'online', RXC2, reply=400, elo=1100, source='pgn', pgn_headers=json.dumps({'White': 'Player', 'Black': 'Maia 1100'}))
    returned = client.get('/api/learning-progress').json()['returned']
    assert returned['levels'] == [{'elo': 600, 'games': 2, 'errors': 2, 'returned': 1}, {'elo': 800, 'games': 2, 'errors': 1, 'returned': 0},
                                  {'elo': 1100, 'games': 1, 'errors': 1, 'returned': 1}]  # Imported from Maia online.
    assert client.get('/api/games/back/decision-quality').json()['givenBack'] == {'errors': 1, 'returned': 1}
    assert client.get('/api/games/punished/decision-quality').json()['givenBack'] == {'errors': 1, 'returned': 0}
    # Any opponent counts in the review of one game; without the reply there is nothing to say.
    assert client.get('/api/games/import/decision-quality').json()['givenBack'] == {'errors': 1, 'returned': 1}
    assert client.get('/api/games/old/decision-quality').json()['givenBack'] == {'errors': 0, 'returned': 0}


def test_a_decided_position_gives_nothing_back():
    """The reply is judged with the cap of Review: from +12 to +7 for the opponent nothing changed."""
    row = {'analysis': json.dumps({'moves': [{'ply': 1, 'best': {'cp': 1200, 'mate': None}, 'actual': {'cp': 700, 'mate': None}},
                                             {'ply': 3, 'best': {'cp': 0, 'mate': 2}, 'actual': {'cp': 300, 'mate': None}}]})}
    assert habits.replies(row) == {1: 0, 3: 300}

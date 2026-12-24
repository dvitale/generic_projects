import json

import chess
import pytest
from test_coach import client, seed_exercise
from backend import engine, learning, main, reach, serious, training_schedule


def decision(fen, played, best, actual, cp, mate=None, best_mate=None):
    d = {'ply': 0, 'fen': fen, 'played': played, 'playedSan': chess.Board(fen).san(chess.Move.from_uci(played)), 'theme': '', 'forced': False,
         'best': {'cp': cp[0], 'mate': best_mate, 'pv': best.split(), 'san': []}, 'actual': {'cp': cp[1], 'mate': mate, 'pv': actual.split(), 'san': []}}
    return engine.rescore(d)


# From the player's serious games: number and move of each.
QC1 = ('r1bq1rk1/ppp2ppp/2n1p3/8/2PP1B2/P1n1PN1P/5PP1/R2QKB1R w KQ - 1 12', 'd1c1', 'd1c2 e6e5 d4e5', 'd1c1 c3e4 f1d3 e4f6 c4c5', (707, 206))
C4 = ('r1bq1rk1/ppp2ppp/2n1p3/3n4/3P1B2/P1P1PN1P/5PP1/R2QKB1R w KQ - 0 11', 'c3c4', 'f4g3 d5c3 d1c2', 'c3c4 d5f4 e3f4 d8f6 g2g3', (136, -96))
RXC2 = ('r4rk1/5ppp/p7/5b2/R6N/1PN4P/1PnR1KP1/8 w - - 0 24', 'd2c2', 'h4f5 f8d8 d2e2', 'd2c2 f5c2 a4a3 f8b8', (777, -598))
QF3 = ('3r2k1/1Q6/4b3/2P5/3q4/r5P1/4B1PN/2R2R1K w - - 0 34', 'b7f3', 'b7e7 a3e3 f1f4', 'b7f3 a3f3 e2f3 g8g7', (1024, 103))
H3 = ('rnbqkb1r/pp1ppppp/2p5/4P3/3P2n1/8/PPP2PPP/RNBQKBNR w KQkq - 1 4', 'h2h3', 'd1g4 d7d6 g4f4', 'h2h3 g4h6 g1f3 d7d6', (773, 176))
# A knight checks and takes the rook; a rook checks and takes the other one.
A3 = ('r2qkbnr/ppp2ppp/4p3/3p1b2/1nPP1B2/4PN2/PP3PPP/RN1QKB1R w KQkq - 1 6', 'a2a3', 'b1a3 c7c6 f1e2', 'a2a3 b4c2 e1d2 c2a1 b1c3 g8f6', (-9, -397))
RXH2 = ('8/8/r5p1/8/3k4/3P4/P2K3p/7R w - - 2 54', 'h1h2', 'a2a4 a6a4 d2e2', 'h1h2 a6a2 d2d1 a2h2 d1e1 h2b2', (-8, -600))
# The same forks, there for the player to give: the queen and the knight check and take a rook.
QXE7 = ('1n2k1nr/1rp1q1bp/p2pQ1p1/8/4P3/8/PPP2PPP/RNB1K2R w KQk - 1 12', 'e6e7', 'e6c8 e8f7 c8b7 b8d7', 'e6e7 g8e7 c2c3 a6a5', (690, -508))
ND4 = ('6r1/2pn4/p1Np3R/2nk2p1/8/4P3/P6P/6K1 w - - 2 31', 'c6d4', 'c6e7 d5e4 e7g8 e4e3', 'c6d4 d5e4 h6h7 e4e3', (29, -684))


@pytest.mark.parametrize('case,hard', [(QC1, True), (C4, True), (RXC2, False), (QF3, False), (H3, False), (A3, False), (RXH2, False), (QXE7, False), (ND4, False)])
def test_an_error_is_hard_when_nothing_is_lost_or_missed_at_once(case, hard):
    assert decision(*case)['hard'] is hard


def test_a_check_is_a_fork_only_if_the_same_piece_then_takes():
    fen, _, _, line, _ = A3
    assert reach.forks(fen, line.split(), 1)
    # The check without the capture, a line cut short, and a capture by another piece.
    assert not reach.forks(fen, 'a2a3 b4c2 e1d2 g8f6'.split(), 1)
    assert not reach.forks(fen, 'a2a3 b4c2 e1d2'.split(), 1)
    assert not reach.forks('4k3/8/8/8/1b5r/8/3P4/R3K2N w - - 0 1', 'a1a2 b4d2 e1d2 h4h1'.split(), 1)


def test_mates_are_within_reach_and_small_losses_are_no_errors():
    nf5 = ('rnb1k1r1/ppp2nqp/3p1p2/4p3/2BPP2N/8/PPPQ1PPP/RN3RK1 w q - 6 11', 'h4f5', 'f2f4 e5d4', 'h4f5 g7g2', (423, 0))
    assert not decision(*nf5, mate=-1)['hard']
    assert not decision(*QC1[:4], (707, 206), best_mate=2)['hard']
    assert not decision(*QC1[:4], (300, 206))['hard']
    # A stored decision without a line to read is never called hard.
    assert engine.rescore({'best': {'cp': 500, 'mate': None}, 'actual': {'cp': 0, 'mate': None}})['hard'] is False


def test_quality_and_the_serious_game_count_and_choose_the_errors_within_reach(client):
    # The hard error comes first and loses as much as the other: the reason is asked on the one within reach.
    hard, near = decision(*QC1), decision(*RXC2)
    items = [{**hard, 'ply': 22}, {**near, 'ply': 46}]
    quality = learning.quality(items)
    assert (quality['errors'], quality['hardErrors']) == (2, 1)
    row = {'player_color': 'w', 'analysis': json.dumps({'decisions': items}), 'analysis_version': 0, 'moves': '[]'}
    assert (serious.decisive(row)['ply'], serious.decisive(row)['mark']) == (46, 'blunder')
    row['analysis'] = json.dumps({'decisions': items[:1]})
    assert serious.decisive(row)['mark'] == 'hard'


def test_new_puzzles_of_hard_errors_come_last(client, monkeypatch):
    seed_exercise()
    with main.database() as con:
        ex = con.execute("SELECT * FROM exercises WHERE id='ex'").fetchone()
        con.execute("UPDATE exercises SET loss=1200,hard=1 WHERE id='ex'")
        for i in (1, 2):
            con.execute('INSERT INTO exercises(id,game_id,ply,initial_fen,history,theme,best_move,loss,due_at) VALUES(?,?,?,?,?,?,?,?,?)',
                        (f'near{i}', 'seed', i, ex['initial_fen'], '[]', 'T', ex['best_move'], 300 + i, ex['due_at']))
        # Even a hard position of the other kind leaves its place to the second puzzle within reach.
        con.execute('INSERT INTO prevention_positions(id,game_id,ply,initial_fen,history,original_move,due_at,hard) VALUES(?,?,?,?,?,?,?,1)',
                    ('bp', 'seed', 9, ex['initial_fen'], '[]', 'g6g8', ex['due_at']))
        assert {q['id'] for q in training_schedule.plan(con, main.now())['queue']} == {'near1', 'near2'}
        monkeypatch.setenv('CHESS_COACH_NEW_PUZZLE_LIMIT', '2')
        listed, waiting, _ = main.listed_exercises(con, main.now())
        assert {r['id'] for r in listed} == {'near1', 'near2'} and waiting == 1


def test_a_puzzle_is_hard_only_if_it_was_in_every_game(client):
    seed_exercise()
    with main.database() as con:
        near, hard = decision(*RXC2), decision(*QC1)
        for ident, d in (('g1', hard), ('g2', near)):
            con.execute('''INSERT INTO games(id,initial_fen,moves,player_color,elo,title,created_at,analysis,analysis_version,source)
                           VALUES(?,?,'[]','w',800,?,'2026-12-23',?,0,'maia')''', (ident, d['fen'], ident, json.dumps({'decisions': [d]})))
        con.execute("DELETE FROM exercise_sources WHERE exercise_id='ex'")
        con.execute("INSERT INTO exercise_sources VALUES('ex','g1',0,'2026-12-23')")
        main.retire_obsolete_exercises(con)
        assert con.execute("SELECT hard FROM exercises WHERE id='ex'").fetchone()[0] == 1
        con.execute("INSERT INTO exercise_sources VALUES('ex','g2',0,'2026-12-23')")
        main.retire_obsolete_exercises(con)
        assert con.execute("SELECT hard FROM exercises WHERE id='ex'").fetchone()[0] == 0


def test_a_piece_given_and_taken_back_in_the_line_is_not_lost_but_one_the_reply_takes_is():
    value = lambda cp, line: {'cp': cp, 'mate': None, 'pv': line.split()}
    # Game 303, 14. e6: a rook for a knight, then the rook in a8.
    e6 = {'fen': 'r2qk2r/3bbpp1/p1n4p/1p1BP3/2pP4/5N2/PP3PPP/R1BQR1K1 w kq - 1 14', 'best': value(573, 'd5e4 e7b4'),
          'actual': value(318, 'e5e6 f7e6 e1e6 d7e6 d5c6 e8f8 f3e5 f8g8 c6a8 d8a8')}
    assert not reach.within(e6)
    # The same line stopped before the rook falls still shows a loss.
    assert reach.within({**e6, 'actual': value(318, 'e5e6 f7e6 e1e6 d7e6 d5c6 e8f8')})
    # A knight the reply takes at once stays within reach, whatever comes back later.
    knight = {'fen': '4k1r1/8/3p4/8/8/5N2/8/4K1R1 w - - 0 1', 'best': value(0, 'g1g8'), 'actual': value(-300, 'f3e5 d6e5 g1g8 e8e7 g8g7')}
    assert reach.within(knight)

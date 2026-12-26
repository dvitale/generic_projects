import json

import chess

from backend import main
from backend.engine import board_outcome
from test_coach import client

# Game #315: the last position is there for the second time and Rb7+ would make a third one, but Nc6 mates.
MOVES = '''e2e4 b7b5 g1f3 h7h6 d2d4 c8b7 b1c3 b7e4 c3e4 a7a5 f1b5 h8h7 e1g1 a8a7 e4g3 h7h8 f1e1 a7b7 a2a4 b7b5 a4b5 h8h7 c1d2
c7c6 b5c6 d7c6 f3e5 d8d4 d2a5 d4d1 e1d1 h7h8 a5c3 c6c5 a1a8 e7e6 a8b8 e8e7 b8b7 e7f6 e5d7 f6e7 d7e5 e7e8 b7b8 e8e7'''.split()


def shuffled(times):
    board = chess.Board()
    for uci in ['g1f3', 'g8f6', 'f3g1', 'f6g8'] * times:
        board.push_uci(uci)
    return board


def test_a_repetition_ends_the_game_only_once_it_is_on_the_board():
    board = shuffled(1)
    for uci in ['g1f3', 'g8f6', 'f3g1']:
        board.push_uci(uci)
    # Black could play Ng8 and reach it: python-chess already calls it a draw.
    assert board.is_game_over(claim_draw=True) and board_outcome(board) is None
    board.push_uci('f6g8')
    assert board_outcome(board).termination == chess.Termination.THREEFOLD_REPETITION and board_outcome(board).result() == '1/2-1/2'


def test_fifty_moves_must_have_been_played():
    fen = 'k7/8/8/8/8/8/8/KR6 w - - %d 90'
    assert chess.Board(fen % 99).is_game_over(claim_draw=True) and board_outcome(chess.Board(fen % 99)) is None
    assert board_outcome(chess.Board(fen % 100)).termination == chess.Termination.FIFTY_MOVES


def test_mate_and_stalemate_end_the_game():
    assert board_outcome(chess.Board('k1Q5/8/1K6/8/8/8/8/8 b - - 0 1')).result() == '1-0'
    assert board_outcome(chess.Board('k7/2Q5/1K6/8/8/8/8/8 b - - 0 1')).termination == chess.Termination.STALEMATE


def test_a_game_that_could_be_repeated_goes_on_to_the_mate(client):
    with main.database() as con:
        con.execute("""INSERT INTO games(id,initial_fen,moves,player_color,elo,title,created_at,source)
                       VALUES('g315',?,?,'w',600,'Partita',?,'maia')""", (chess.STARTING_FEN, json.dumps(MOVES), main.now()))
    g = client.get('/api/games/g315').json()
    assert g['result'] is None and 'e5c6' in g['legalMoves']
    g = client.post('/api/games/g315/moves', json={'move': 'e5c6', 'version': g['version'], 'revision': g['revision'], 'actor': 'human'}).json()
    assert g['result'] == '1-0'

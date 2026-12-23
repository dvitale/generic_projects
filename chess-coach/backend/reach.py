"""Errors within the player's reach and hard ones: the first are seen by looking one move ahead, the others need a longer
calculation or a judgement of the position. A fixed rule on material and mates, see docs/giudizio-mosse.md."""
from functools import lru_cache

import chess

VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
MATERIAL = 2  # Pawns of material: less than a piece or the exchange stays hard to see.
MATED_IN, MATE_IN = 3, 2


def material(board, color):
    return sum(VALUES.get(p.piece_type, 0) * (1 if p.color == color else -1) for p in board.piece_map().values())


def gained(fen, line, plies):
    """Material the side to move has gained after `plies` moves of the line and the captures that follow at once."""
    board = chess.Board(fen)
    color, start = board.turn, material(board, board.turn)
    for i, uci in enumerate(line):
        move = chess.Move.from_uci(uci)
        if move not in board.legal_moves or i >= plies and not board.is_capture(move):
            break
        board.push(move)
    return material(board, color) - start


def forked(fen, line):
    """The reply gives check and, once the king has answered, the same piece captures: material lost one move later."""
    if len(line) < 4:
        return False
    board, (played, check, answer, capture) = chess.Board(fen), map(chess.Move.from_uci, line[:4])
    board.push(played)
    if capture.from_square != check.to_square or not board.gives_check(check):
        return False
    board.push(check)
    board.push(answer)
    return board.is_capture(capture) and gained(fen, line, 4) <= -MATERIAL


def within(d):
    """The reply mates soon, wins material at once or forks with check, or a short mate or material was there to take. Without a line to read, True."""
    best, actual = d['best'], d['actual']
    if not d.get('fen') or not best.get('pv') or not actual.get('pv'):
        return True
    return _within(d['fen'], best['mate'], actual['mate'], tuple(best['pv']), tuple(actual['pv']))


@lru_cache(maxsize=16384)  # Every reading of an analysis asks again.
def _within(fen, best_mate, mate, best, actual):
    if best_mate is not None and 0 < best_mate <= MATE_IN:
        return True
    if mate is not None and -MATED_IN <= mate < 0:
        return True
    lost = gained(fen, actual, 2)
    if lost <= -MATERIAL or forked(fen, actual):
        return True
    taken = gained(fen, best, 1)
    return chess.Board(fen).is_capture(chess.Move.from_uci(best[0])) and taken >= MATERIAL and taken - lost >= MATERIAL

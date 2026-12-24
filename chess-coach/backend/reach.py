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


def kept(fen, line):
    """Material at the end of the line, leaving out a last capture of one's own that may still be taken back."""
    board = chess.Board(fen)
    color, balance = board.turn, [material(board, board.turn)]
    capture = False
    for uci in line:
        move = chess.Move.from_uci(uci)
        if move not in board.legal_moves:
            break
        capture = board.turn == color and board.is_capture(move)
        board.push(move)
        balance.append(material(board, color))
    return balance[-2 if capture else -1] - balance[0]


def forks(fen, line, first):
    """The move at index `first` of the line gives check and, once the king has answered, the same piece captures."""
    if len(line) < first + 3:
        return False
    board, moves = chess.Board(fen), [chess.Move.from_uci(uci) for uci in line[:first + 3]]
    for move in moves[:first]:
        board.push(move)
    check, answer, capture = moves[first:]
    if capture.from_square != check.to_square or not board.gives_check(check):
        return False
    board.push(check)
    board.push(answer)
    return board.is_capture(capture)


def within(d):
    """The reply mates soon, wins material at once or forks with check, or a short mate, material or a fork with check was there to
    take. Without a line to read, True."""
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
    # A rook given on the way and taken back later in the same line is not lost (game 303, 14. e6). A piece the reply itself takes is.
    if lost <= -MATERIAL < gained(fen, actual[:2], 2) and (end := kept(fen, actual)) > -MATERIAL:
        lost = end
    if lost <= -MATERIAL or forks(fen, actual, 1) and gained(fen, actual, 4) <= -MATERIAL:
        return True
    # What the best move took: at once, or one move later with a fork.
    taken = [gained(fen, best, 1)] if chess.Board(fen).is_capture(chess.Move.from_uci(best[0])) else []
    if forks(fen, best, 0):
        taken.append(gained(fen, best, 3))
    return any(t >= MATERIAL and t - lost >= MATERIAL for t in taken)

"""Evaluation of the positions of a game being played, and «Perché è un blunder» built on it.

The evaluation bar asks for every position of the game (`quick`). The blunder check uses the same two evaluations,
before and after the player's move, so it adds no search: a move is a blunder when it loses at least BLUNDER_CP by
the review rule (`review_loss`, the ?? of Rivedi). Only then are the two lines completed (`settle`) and explained
with `explain.explain`, the sentence Rivedi shows."""
from functools import lru_cache

import chess

from . import explain
from .engine import evaluator, missed_mate, objective, review_label, review_loss

NODES = 30000  # the evaluation bar's quick search
BLUNDER_CP = 300  # "??" in Rivedi (web/src/moveClass.tsx)


@lru_cache(maxsize=1024)
def quick(fen):
    """Stockfish's evaluation of a position, from the side to move; ended games without a search."""
    board = chess.Board(fen)
    side = 'w' if board.turn else 'b'
    if board.is_checkmate():
        return {'cp': -100000, 'mate': 0, 'pv': [], 'san': [], 'depth': 0, 'nodes': 0, 'perspective': side}
    if board.is_game_over(claim_draw=True):
        return {'cp': 0, 'mate': None, 'pv': [], 'san': [], 'depth': 0, 'nodes': 0, 'perspective': side}
    return evaluator.evaluate(board, nodes=NODES)


def played_line(board, move, after):
    """The evaluation after the move, turned to the mover's side, with the move at the head of its line."""
    mate = after['mate']
    return {**after, 'cp': -after['cp'], 'mate': -mate if mate else None, 'perspective': 'w' if board.turn else 'b',
            'pv': [move.uci()] + after['pv'], 'san': [board.san(move)] + after['san']}


def fallback(fen, best, actual):
    """Both lines when no sentence applies: the sequences themselves explain the drop."""
    return {'motif': 'engine', 'title': explain.TITLES['engine'], 'text': f"Linea di Stockfish dopo la tua mossa: {' '.join(actual['san'])}.",
            'better': f"Stockfish preferisce {best['san'][0]}: {' '.join(best['san'])}." if best['san'] else None,
            'focus': [], 'fen': fen, 'line': actual['pv'], 'bestLine': best['pv'], 'bestWins': False}


@lru_cache(maxsize=256)
def check(fen, uci):
    """Verdict on `uci` played from `fen`; for a blunder also the scores, the reason and both lines."""
    board = chess.Board(fen)
    move = chess.Move.from_uci(uci)
    after = board.copy(stack=False)
    after.push(move)
    san = board.san(move)
    if board.legal_moves.count() == 1 or after.is_checkmate():
        return {'blunder': False, 'loss': 0, 'label': review_label({'forced': True} if not after.is_checkmate() else {'loss': 0}), 'san': san}
    best, actual = quick(fen), played_line(board, move, quick(after.fen()))
    loss = 0 if best['pv'][:1] == [uci] else review_loss(best, actual)
    result = {'blunder': loss >= BLUNDER_CP, 'loss': loss, 'label': review_label({'loss': loss, 'missedMate': missed_mate(best, actual)}), 'san': san}
    if result['blunder']:
        best, actual = evaluator.settle(board, best), evaluator.settle(board, actual)
        white = board.turn == chess.WHITE
        result.update(before=objective(best, white), after=objective(actual, white),
                      explanation=explain.explain(fen, uci, best, actual) or fallback(fen, best, actual))
    return result

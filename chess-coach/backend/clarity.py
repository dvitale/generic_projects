"""Whether a puzzle can be understood by a human: within three moves of the solver (PLIES half-moves) the solution must
do concretely better than the strongest move the puzzle rejects. Concretely means a mate, or at least LOSS pawns of
material more at the end of the horizon; a solution that wins material must win at least GAIN pawns. Positional solutions, whose advantage only shows at engine depth, and
positions where the wrong moves lose only at engine depth never make a puzzle: they frustrate and teach nothing."""
import chess

from .engine import capped, evaluator, review_loss
from .insights import material
from .mistakes import accepted

PLIES = 6  # three moves of the solver, each answered by the opponent
MATE = 3
GAIN = 3  # pawns: a piece, or the exchange and a pawn; two pawns over three moves read as noise
LOSS = 2  # pawns the wrong move must lose against the solution: a piece for a pawn is a lost piece
QUIET = 4  # half-moves a capture sequence may run past the horizon, so the count never stops mid-exchange
CANDIDATES = 5  # the solution and the strongest alternatives, in one MultiPV search
NODES = 150000
VERSION = 1
WINNING = 200  # a try keeping at least two pawns is still winning, whatever the engine prefers at depth
CLOSE = 150  # otherwise it may give up at most a pawn and a half on the engine scale


def swing(board, pv, color, plies=PLIES):
    """Material won by color along the first plies of the line (and the captures that follow at once), and whether
    the line ends the game inside them."""
    cursor = board.copy(stack=False)
    for index, uci in enumerate(pv[:plies + QUIET]):
        move = chess.Move.from_uci(uci)
        if move not in cursor.legal_moves or index >= plies and not cursor.is_capture(move):
            break
        cursor.push(move)
    return material(cursor, color) - material(board, color), cursor.is_checkmate()


def outcome(board, evaluation):
    """What a line does for the side to move within the horizon: mate (in moves) or material won."""
    if evaluation['mate'] is not None and 0 < evaluation['mate'] <= MATE:
        return {'mate': evaluation['mate'], 'gain': 0, 'line': evaluation['san'][:PLIES]}
    line = evaluator.extend(board, evaluation, plies=PLIES)
    won, mated = swing(board, line['pv'], board.turn)
    lost = mated and len(line['pv'][:PLIES]) % 2 == 0  # the last move of an even line is the opponent's
    return {'mate': None if not mated else -1 if lost else (len(line['pv'][:PLIES]) + 1) // 2,
            'gain': won, 'line': line['san'][:PLIES]}


def better(good, bad):
    """Whether one outcome is concretely better than the other within the horizon."""
    if good['mate'] is not None and good['mate'] > 0:
        # A slower mate is rejected too when it misses a short one: finding the quick mate is the puzzle.
        return bad['mate'] is None or bad['mate'] < 0 or bad['mate'] > good['mate']
    if bad['mate'] is not None and bad['mate'] < 0:
        return True
    return bad['mate'] is None and good['gain'] - bad['gain'] >= LOSS


def verdict(board, choices=None, played=None):
    """The clarity of the position as a puzzle. kind is 'mate' or 'material' (what the solution wins) or 'defence'
    (the solution only saves what the strongest rejected move loses), with the two lines; 'unclear' otherwise, also
    when every strong move is accepted and the game move (played, a uci) is not refuted concretely either: then the
    puzzle has no concrete wrong answer to learn from."""
    choices = choices or evaluator.candidates(board, nodes=NODES, count=CANDIDATES)
    out = {'v': VERSION, 'kind': 'unclear'}
    if not choices or not choices[0]['pv']:
        return out
    best = choices[0]
    out['san'] = best['san'][0]
    wrong = next((c for c in choices[1:] if c['pv'] and not accepted(best, c)), None)
    if wrong is None and played and played != best['pv'][0] and chess.Move.from_uci(played) in board.legal_moves:
        # Every strong move passes: the mistake of the game is the wrong answer to compare with.
        game = evaluator.evaluate(board, chess.Move.from_uci(played), nodes=NODES)
        wrong = game if game['pv'] and not accepted(best, game) else None
    if wrong is None:
        return {**out, 'reason': 'accepted'}
    good, bad = outcome(board, best), outcome(board, wrong)
    out.update(solution=good, wrong={**bad, 'san': wrong['san'][0]})
    if not better(good, bad):
        return out
    if good['mate'] is not None and good['mate'] > 0:
        return {**out, 'kind': 'mate'}
    if good['gain'] >= GAIN:
        return {**out, 'kind': 'material'}
    # Neither a mate nor a won piece: clear only as the defence against what the wrong move loses.
    return {**out, 'kind': 'defence'} if bad['gain'] <= -LOSS or bad['mate'] is not None else out


def stands(board, best, actual):
    """Whether a try the engine rejects only at depth stands as a solution (puzzle 90-9B: Be3 guards f2 against the
    knight fork as well as e4 does): within the horizon it loses nothing concrete against the best move, and it keeps
    a winning position or stays close to the best one. A try that misses a mate or the material the solution wins
    stays wrong."""
    if not best['pv'] or not actual['pv'] or actual['mate'] is not None and actual['mate'] < 0:
        return False
    if capped(actual) < WINNING and review_loss(best, actual) >= CLOSE:
        return False
    return not better(outcome(board, best), outcome(board, actual))


def judge(board, played=None):
    """The verdict, or None when the engine fails on the position: such a position never becomes a puzzle."""
    try:
        return verdict(board, played=played)
    except Exception:
        return None


def clear(found):
    return bool(found) and found['kind'] != 'unclear'

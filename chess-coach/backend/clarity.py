"""Whether a puzzle can be understood by a human: within three moves of the solver (PLIES half-moves) the solution must
do concretely better than the strongest move the puzzle rejects. Concretely means a mate, or at least LOSS pawns of
material more at the end of the horizon; a solution that wins material must win at least GAIN pawns. Positional solutions, whose advantage only shows at engine depth, and
positions where the wrong moves lose only at engine depth never make a puzzle: they frustrate and teach nothing."""
import chess

from .engine import capped, evaluator, review_loss
from .insights import material
from .maia import maia
from .mistakes import accepted

PLIES = 6  # three moves of the solver, each answered by the opponent
MATE = 3
GAIN = 3  # pawns: a piece, or the exchange and a pawn; two pawns over three moves read as noise
LOSS = 2  # pawns the wrong move must lose against the solution: a piece for a pawn is a lost piece
QUIET = 4  # half-moves a capture sequence may run past the horizon, so the count never stops mid-exchange
CANDIDATES = 5  # the solution and the strongest alternatives, in one MultiPV search
NODES = 150000
VERSION = 3  # 2: the wrong answers are the moves Maia expects at the player's rating, with the game move;
# 3: judged on the solution the hints explain, and the player's own repeated wrong moves are tries too
TRY_SHARE = 0.10  # a move Maia gives at least this share is one a player of the rating would really try
TRIES = 4
MAIA_ELO = (600, 2600)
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


def likely(board, elo):
    """The moves a player of this rating would try (Maia, share at least TRY_SHARE), most likely first; [] without Maia."""
    if elo is None or not maia.available():
        return []
    elo = min(max(int(elo), MAIA_ELO[0]), MAIA_ELO[1])
    try:
        moves = maia.predict(board.fen(), elo, elo)['moves']
    except Exception:
        return []
    return [(m['uci'], m['probability']) for m in moves[:TRIES] if m['probability'] >= TRY_SHARE]


def kind(good, bad):
    """What a puzzle teaches when the solution is concretely better than bad: 'mate', 'material', 'defence' or None."""
    if better(good, bad) and good['mate'] is not None and good['mate'] > 0:
        return 'mate'
    if better(good, bad) and good['gain'] >= GAIN:
        return 'material'
    # Neither a mate nor a won piece: clear only as the defence against what the wrong move loses.
    return 'defence' if better(good, bad) and (bad['gain'] <= -LOSS or bad['mate'] is not None) else None


def loses(good, bad):
    """Whether a try gives away material the solution keeps: at least LOSS pawns, the solution at least a pawn better.
    Weaker than kind, which makes a puzzle: the solution may still be a pawn short at the horizon, about to win it
    back (puzzle 90-9B: e4 dxe4 is regained by Nxe4, f3 loses the exchange to ...Nf2)."""
    return bad['mate'] is None and bad['gain'] <= -LOSS and good['gain'] - bad['gain'] >= 1


def legal(board, uci):
    try:
        return bool(uci) and chess.Move.from_uci(uci) in board.legal_moves
    except ValueError:
        return False


def tried(board, played, elo, solution=None, habits=()):
    """The verdict from the wrong answers a player would really give: the game move, the player's own wrong moves
    repeated in two sessions or more (habits, uci) and Maia's likely moves. Each is 'accepted' (as good as the solution),
    'stands' (rejected by the engine only at depth: accepted in the puzzle as well, see stands) or 'falls' (concretely
    worse within three moves). The puzzle is clear when one of them falls: there is a trap the player walks into. A
    habit that is rejected yet neither falls nor stands ('hidden') makes it unclear: the player keeps choosing a move
    whose fault the puzzle cannot show within three moves. The solution is the move the hints explain (solution, uci)
    while the engine accepts it, else the engine's best. None without Maia and habits."""
    tries = likely(board, elo)
    habits = [h for h in dict.fromkeys(habits) if legal(board, h) and h != played]
    if not tries and not habits:
        return None
    best = evaluator.evaluate(board, nodes=NODES)
    out = {'v': VERSION, 'kind': 'unclear'}
    if not best['pv']:
        return out
    if legal(board, solution) and solution != best['pv'][0]:
        # Judged on the solution the hints talk about, as long as the engine finds it as good as its first choice.
        own = evaluator.evaluate(board, chess.Move.from_uci(str(solution)), nodes=NODES)
        # A slower mate never replaces a quick one: finding it is the puzzle (see better).
        quicker = best['mate'] is not None and best['mate'] > 0 and own['mate'] != best['mate']
        if own['pv'] and accepted(best, own) and not quicker:
            best = own
    out['san'], top = best['san'][0], best['pv'][0]
    moves = ([(played, None, False)] if legal(board, played) else []) + [(h, None, True) for h in habits] + [(u, s, False) for u, s in tries]
    good, seen, found = None, set(), []
    for uci, share, habit in moves:
        if uci == top or uci in seen:
            continue
        seen.add(uci)
        move = chess.Move.from_uci(uci)
        actual = evaluator.evaluate(board, move, nodes=NODES)
        item = {'uci': uci, 'san': board.san(move), 'share': share and round(share, 2), 'game': uci == played, **({'habit': True} if habit else {})}
        if not actual['pv'] or accepted(best, actual):
            found.append({**item, 'status': 'accepted'})
            continue
        good = good or outcome(board, best)
        bad = outcome(board, actual)
        what = kind(good, bad)
        status = 'falls' if what else 'stands' if not habit or holds(best, actual, good, bad) else 'hidden'
        found.append({**item, **bad, 'status': status, 'teaches': what})
    out['tries'] = found
    hidden = next((t for t in found if t['status'] == 'hidden'), None)
    if hidden is not None:
        return {**out, 'reason': 'habit', 'habit': hidden['san']}
    trap = next((t for t in found if t.get('teaches')), None)
    if trap is None:
        return {**out, 'reason': 'stands'}
    return {**out, 'kind': trap['teaches'], 'solution': good,
            'wrong': {k: trap[k] for k in ('mate', 'gain', 'line', 'san')}}


def verdict(board, choices=None, played=None, elo=None, solution=None, habits=()):
    """The clarity of the position as a puzzle for a player of rating elo (see tried and strongest)."""
    if choices is None and (found := tried(board, played, elo, solution, habits)) is not None:
        return found
    return strongest(board, choices, played)


def strongest(board, choices=None, played=None):
    """Without Maia: the clarity of the position as a puzzle. kind is 'mate' or 'material' (what the solution wins) or 'defence'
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
    what = kind(good, bad)
    return {**out, 'kind': what} if what else out


def stands(board, best, actual):
    """Whether a try the engine rejects only at depth stands as a solution (puzzle 90-9B: Be3 guards f2 against the
    knight fork as well as e4 does): within the horizon it loses nothing concrete against the best move, and it keeps
    a winning position or stays close to the best one. A try that misses a mate or the material the solution wins
    stays wrong."""
    if not best['pv'] or not actual['pv'] or actual['mate'] is not None and actual['mate'] < 0:
        return False
    if capped(actual) < WINNING and review_loss(best, actual) >= CLOSE:
        return False
    return holds(best, actual, outcome(board, best), outcome(board, actual))


def holds(best, actual, good, bad):
    """stands, from the two outcomes already computed."""
    if not best['pv'] or not actual['pv'] or actual['mate'] is not None and actual['mate'] < 0:
        return False
    if capped(actual) < WINNING and review_loss(best, actual) >= CLOSE:
        return False
    return kind(good, bad) is None and not loses(good, bad)


def judge(board, played=None, elo=None, solution=None, habits=()):
    """The verdict, or None when the engine fails on the position: such a position never becomes a puzzle."""
    try:
        return verdict(board, played=played, elo=elo, solution=solution, habits=habits)
    except Exception:
        return None


def clear(found):
    return bool(found) and found['kind'] != 'unclear'

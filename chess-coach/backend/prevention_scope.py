"""How many moves hold in a Blunder prevention position, what the opponent threatens and what the holding moves do."""
import chess

from .engine import evaluator
from . import explain

VERSION = 1
SURVEY_NODES = 50000  # Per legal move, in one MultiPV search over all of them.
RECHECK_MARGIN = 0.10  # Moves this close to the blunder threshold are judged again at full depth.
THREAT_NODES = 300000
NARROW = 3  # At most this many holding moves: the position says so before the first try.
THREAT_AFTER = 2  # Failed tries in the session before the threat is named...
WAYS_AFTER = 3  # ...and before what the holding moves do is described.


def side(color):
    return 'il Bianco' if color == chess.WHITE else 'il Nero'


def describe(board, move):
    """'l’alfiere in h5 cattura il cavallo in f3, con scacco', from the side to move on board."""
    if board.is_castling(move):
        text = 'l’arrocco ' + ('corto' if chess.square_file(move.to_square) > chess.square_file(move.from_square) else 'lungo')
    else:
        piece, target = board.piece_at(move.from_square), board.piece_at(move.to_square)
        where = chess.square_name(move.from_square)
        if board.is_en_passant(move):
            text = f"{explain.the(piece)} in {where} cattura en passant"
        elif target:
            text = f"{explain.the(piece)} in {where} cattura {explain.the(target)} in {chess.square_name(move.to_square)}"
        else:
            text = f"{explain.the(piece)} va in {chess.square_name(move.to_square)}"
    return text + (', con scacco' if board.gives_check(move) else '')


def way(board, move):
    """What a holding move does, without naming it: a check, a capture, a new attack on a piece, or a quiet move."""
    if board.gives_check(move):
        return 'dà scacco', True
    if board.is_capture(move):
        target = board.piece_at(move.to_square)
        return (f"cattura {explain.the(target)} in {chess.square_name(move.to_square)}" if target else 'cattura en passant'), True
    after = board.copy(stack=False)
    after.push(move)
    mover = after.piece_at(move.to_square)
    before = board.attacks(move.from_square)
    targets = [s for s in after.attacks(move.to_square) if s not in before and (p := after.piece_at(s)) and p.color != mover.color
               and p.piece_type != chess.KING and (explain.value(p) >= 3 or explain.value(p) > explain.value(mover))]
    if targets:
        target = max(targets, key=lambda s: explain.value(after.piece_at(s)))
        return f"attacca {explain.the(after.piece_at(target))} in {chess.square_name(target)}", True
    return 'è tranquilla', False


def survey(board, original, accepted, near, deep):
    """accepted(best, evaluation, original): verdict from the survey; near(best, evaluation): too close to the threshold,
    then deep(move) decides at full depth. Returns the scope stored with the position."""
    moves = list(board.legal_moves)
    lines = [e for e in evaluator.rank(board, moves, nodes=SURVEY_NODES) if e['pv']]
    best = max(lines, key=lambda e: e['cp'])
    safe, rejected = [], []
    for e in lines:
        move = chess.Move.from_uci(e['pv'][0])
        ok = accepted(best, e, move.uci() == original)
        if move.uci() != original and near(best, e):
            ok = deep(move)
        (safe if ok else rejected).append((move, e))
    opponent, mover = side(not board.turn), side(board.turn)
    count = len(safe)
    message = None
    if 0 < count <= NARROW:
        holds = 'regge una sola mossa' if count == 1 else f"reggono solo {count} mosse"
        message = f"Qui {holds} su {len(moves)}: prima di cercarla, chiediti che cosa minaccia {opponent}."
    threat = ways = None
    if not board.is_check():
        passed = board.copy(stack=False)
        passed.turn, passed.ep_square = not board.turn, None
        if passed.is_valid():
            answer = evaluator.evaluate(passed, nodes=THREAT_NODES)
            standing = {'cp': -answer['cp'], 'mate': -answer['mate'] if answer['mate'] is not None else None}
            if answer['pv'] and not accepted(best, standing, False):
                move = chess.Move.from_uci(answer['pv'][0])
                san = ('' if passed.turn == chess.WHITE else '…') + passed.san(move)
                refutes = sum(len(e['pv']) > 1 and e['pv'][1] == move.uci() for _, e in rejected)
                threat = (f"Se {mover} passasse, {opponent} giocherebbe {san}: {describe(passed, move)}."
                          + (f" È anche la risposta a {refutes} delle {len(rejected)} mosse respinte." if refutes >= 2 else ''))
    if safe:
        found = [way(board, move) for move, _ in safe]
        texts = list(dict.fromkeys(text for text, _ in found))
        if count == 1:
            ways = f"L’unica mossa che regge {texts[0]}."
        elif all(forcing for _, forcing in found):
            ways = (f"Reggono solo mosse con tempo: {'; '.join('una ' + t for t in texts)}. Cerca una mossa che costringa "
                    f"{opponent} a rispondere, invece di lasciargli il tempo di attuare la sua minaccia.")
        else:
            ways = f"Fra le mosse che reggono: {'; '.join('una ' + t for t in texts)}."
    return {'version': VERSION, 'total': len(moves), 'safe': count, 'safeMoves': [m.uci() for m, _ in safe],
            'message': message, 'threat': threat, 'ways': ways}


def public(scope, failures):
    """What the player sees: the narrow warning at once, the threat and the holding moves after failed tries."""
    if not scope:
        return None
    return {'total': scope['total'], 'safe': scope['safe'], 'narrow': bool(scope.get('message')), 'message': scope.get('message'),
            'threat': scope.get('threat') if failures >= THREAT_AFTER else None,
            'ways': scope.get('ways') if failures >= WAYS_AFTER else None, 'failures': failures,
            'threatAfter': THREAT_AFTER, 'waysAfter': WAYS_AFTER}

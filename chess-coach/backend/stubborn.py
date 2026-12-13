"""Stubborn puzzles: what the wrong moves on one position share, which of them was the right idea played too early,
and what the solution threatens. Every reading is a fixed rule over Stockfish lines; nothing is guessed."""
import chess

from .engine import evaluator
from . import mistakes

# A puzzle is stubborn with this many wrong tries in one session, or this many different wrong moves overall.
SESSION_WRONG = 3
DISTINCT_WRONG = 4
# Review intervals of a stubborn puzzle after each independent success; the third success retires it as learnt.
HOURS = [24, 72, 168]
# Plies of a refutation searched for what it wins.
REACH = 10
NODES = 80000
# A move after the solution and its reply counts as the right idea when it loses at most this much against the best.
SAME_IDEA_CP = 30
# The solution threatens something when the side to move would gain at least this much with a free move.
THREAT_CP = 150
VERSION = 2
NAMES = {chess.PAWN: 'il pedone', chess.KNIGHT: 'il cavallo', chess.BISHOP: "l'alfiere", chess.ROOK: 'la torre',
         chess.QUEEN: 'la donna', chess.KING: 'il re'}
VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}


def is_stubborn(wrong):
    """wrong: (session, move, time) of the wrong guesses on the position, as puzzle_history.wrong_moves gives them."""
    per = {}
    for s, _, _ in wrong:
        per[s] = per.get(s, 0) + 1
    return bool(per) and (max(per.values()) >= SESSION_WRONG or len({m for _, m, _ in wrong}) >= DISTINCT_WRONG)


def named(piece, square):
    return f"{NAMES[piece.piece_type]} in {chess.square_name(square)}"


def by(text):
    """'da' joined to the article: dal cavallo, dall'alfiere, dalla torre."""
    for article, joined in (('il ', 'dal '), ("l'", "dall'"), ('la ', 'dalla ')):
        if text.startswith(article):
            return joined + text[len(article):]
    return 'da ' + text


def refutations(wrong):
    """Refutation lines from the position after each move: stored lines start with the move itself."""
    return {uci: pv[1:] if pv and pv[0] == uci else pv for uci, pv in wrong.items()}


def punishment(board, move, pv):
    """What the refutation of a wrong move wins: a mate, the first piece the opponent takes (not a recapture),
    or else just its first reply. With the 'lever': the opponent move that first attacks what is lost."""
    cursor = board.copy(stack=False)
    cursor.push(move)
    me, lever, steps = board.turn, None, []
    for uci in pv[:REACH]:
        step = chess.Move.from_uci(uci)
        if step not in cursor.legal_moves:
            break
        steps.append((cursor.copy(stack=False), step))
        mover = cursor.copy(stack=False)
        cursor.push(step)
        # Only the opponent's mate punishes; a mate of the player's own in the line is not a refutation.
        if cursor.is_checkmate() and cursor.turn == me:
            return {'key': f'mate:{chess.square_name(step.to_square)}', 'kind': 'mate', 'square': step.to_square,
                    'lever': step.uci(), 'leverSan': '…' + mover.san(step), 'plies': len(steps)}
    for i, (before, step) in enumerate(steps):
        if before.turn == me or not before.is_capture(step) or before.is_en_passant(step):
            continue
        victim = before.piece_at(step.to_square)
        # A piece taken back after the player captured on the same square is an exchange, not a punishment.
        prev_board, prev = steps[i - 1] if i else (board, move)
        if victim.piece_type == chess.PAWN or (prev.to_square == step.to_square and prev_board.is_capture(prev)):
            continue
        # The lever: the first opponent move after which its piece attacks the square of the lost piece.
        lever_board, lever = next(((b, m) for b, m in steps[:i + 1] if b.turn != me and step.to_square in _attacks_after(b, m)), (before, step))
        return {'key': f'piece:{chess.square_name(step.to_square)}:{victim.piece_type}', 'kind': 'piece',
                'square': step.to_square, 'piece': victim.piece_type, 'lever': lever.uci(),
                'leverSan': '…' + lever_board.san(lever), 'plies': i + 1}
    first = steps[0] if steps else None
    return {'key': f'reply:{first[1].uci() if first else None}', 'kind': 'reply', 'lever': first[1].uci() if first else None,
            'leverSan': '…' + first[0].san(first[1]) if first else None, 'plies': 4}


def gives_away(board, move, pv):
    """The opponent's first reply takes a piece for nothing (Qg8+ Kxg8, Ng7+ Bxg7): said even when the game stays won.
    A recapture is not giving away (Nxe7 Bxe7 wins the exchange). pv: the line from the position after the move."""
    p = punishment(board, move, pv)
    return p['kind'] == 'piece' and p['plies'] == 1


def _attacks_after(board, move):
    after = board.copy(stack=False)
    after.push(move)
    return after.attacks(move.to_square)


def pinned_against(board, square):
    """A relative pin of the piece on square: (pinner, shielded) when an enemy slider would hit a more valuable piece
    or the king behind it, else None."""
    piece = board.piece_at(square)
    if piece is None:
        return None
    for df, dr in ((1, 0), (0, 1), (1, 1), (1, -1)):
        ends = []
        for sign in (1, -1):
            f, r = chess.square_file(square), chess.square_rank(square)
            while True:
                f, r = f + sign * df, r + sign * dr
                if not (0 <= f < 8 and 0 <= r < 8):
                    ends.append(None)
                    break
                if board.piece_at(chess.square(f, r)):
                    ends.append(chess.square(f, r))
                    break
        for a, b in (ends, ends[::-1]):
            if a is None or b is None:
                continue
            slider, behind = board.piece_at(a), board.piece_at(b)
            straight = df == 0 or dr == 0
            if (slider.color != piece.color and behind.color == piece.color
                    and slider.piece_type in ((chess.ROOK, chess.QUEEN) if straight else (chess.BISHOP, chess.QUEEN))
                    and VALUES[behind.piece_type] > VALUES[piece.piece_type]):
                return a, b
    return None


def san_line(board, ucis):
    cursor, out = board.copy(stack=False), []
    for uci in ucis:
        move = chess.Move.from_uci(uci)
        if move not in cursor.legal_moves:
            break
        out.append(cursor.san(move))
        cursor.push(move)
    return out


def groups(board, wrong, winning=(), won=()):
    """wrong: {move uci: refutation pv (uci, from the position after the move)}; winning: the moves that still lead to
    a mate of the player's, only slower; won: the moves that stay decisively won without mating, rejected only for the
    mate they miss (puzzle 33-22B: Nxe7 at +10 against Nxd6#), unless the first reply takes a piece for nothing. Groups of moves with the same punishment, largest first, each with its moves,
    the lever and a line to replay from the puzzle position."""
    found = {}
    for uci, pv in refutations(wrong).items():
        move = chess.Move.from_uci(uci)
        if move not in board.legal_moves:
            continue
        # A slower win is not punished by what the line captures on the way.
        p = {'key': 'slow', 'kind': 'slow', 'lever': None, 'leverSan': None, 'plies': len(pv)} if uci in winning else punishment(board, move, pv)
        # Nor is a move that stays won without giving a piece away: its line is a continuation, not a refutation.
        if uci in won and not gives_away(board, move, pv):
            p = {'key': 'won', 'kind': 'won', 'lever': None, 'leverSan': None, 'plies': min(len(pv), 5)}
        g = found.setdefault(p['key'], {**p, 'moves': [], 'levers': {}, 'line': [uci] + pv[:p['plies']]})
        g['moves'].append(board.san(move))
        lever = p['leverSan']
        if lever:
            g['levers'][lever] = g['levers'].get(lever, 0) + 1
            g.setdefault('leverUci', {})[lever] = p['lever']
    # A short line that stops at the same lever as a group with a known loss belongs to that group.
    for key, g in list(found.items()):
        if g['kind'] == 'reply':
            home = next((h for h in found.values() if h['kind'] != 'reply' and g['lever'] in h.get('leverUci', {}).values()), None)
            if home:
                home['moves'] += g['moves']
                for san, n in g['levers'].items():
                    home['levers'][san] = home['levers'].get(san, 0) + n
                del found[key]
    out = []
    for g in sorted(found.values(), key=lambda g: -len(g['moves'])):
        lever = max(g['levers'], key=g['levers'].get) if g['levers'] else None
        if g['kind'] == 'mate':
            what = f"permette il matto in {chess.square_name(g['square'])}" if len(g['moves']) == 1 else f"permettono il matto in {chess.square_name(g['square'])}"
        elif g['kind'] == 'slow':
            what = f"{'vince' if len(g['moves']) == 1 else 'vincono'} ancora, ma più lentamente: c'era un matto più rapido"
        elif g['kind'] == 'won':
            what = f"{'vince' if len(g['moves']) == 1 else 'vincono'} ancora, ma {'lascia' if len(g['moves']) == 1 else 'lasciano'} sfuggire il matto"
        elif g['kind'] == 'piece':
            lost = f"{NAMES[g['piece']]} in {chess.square_name(g['square'])}"
            what = f"{'perde' if len(g['moves']) == 1 else 'perdono'} {lost}"
        else:
            what = f"{'è confutata' if len(g['moves']) == 1 else 'sono confutate'} da {lever}" if lever else 'è confutata'
        pin = None
        if g['kind'] == 'piece':
            piece = board.piece_at(g['square'])
            pinned = pinned_against(board, g['square']) if piece and piece.color == board.turn and piece.piece_type == g['piece'] else None
            if pinned:
                pinner, shielded = pinned
                pin = (f"{NAMES[piece.piece_type].capitalize()} in {chess.square_name(g['square'])} è inchiodato "
                       f"{by(named(board.piece_at(pinner), pinner))} contro {named(board.piece_at(shielded), shielded)}: non può spostarsi senza perdere di più.")
        out.append({'key': g['key'], 'kind': g['kind'], 'moves': g['moves'], 'what': what, 'lever': lever,
                    'leverUci': g.get('leverUci', {}).get(lever), 'pin': pin, 'line': g['line']})
    return out


def summary(groups_, total):
    """One sentence on the largest group, without the solution: what to defend, not how."""
    if not groups_:
        return None
    g = groups_[0]
    n = len(g['moves'])
    lever = f" per {g['lever']}" if g['lever'] and g['kind'] in ('piece', 'mate') else ''
    if n == 1:
        return f"Le tue {total} mosse sbagliate cadono per motivi diversi: guardale una per una."
    return f"{n} delle tue {total} mosse sbagliate {g['what']}{lever}: {', '.join(g['moves'])}."


def pins_created(board, move):
    """Own pieces left pinned to the king by the move that were not pinned before: (pinned square, pinner square)."""
    after = board.copy(stack=False)
    after.push(move)
    me, out = board.turn, []
    for square in chess.SquareSet(after.occupied_co[me]):
        if after.piece_type_at(square) == chess.KING or not after.is_pinned(me, square) or board.is_pinned(me, square) and square != move.to_square:
            continue
        ray = after.pin(me, square)
        pinner = next((s for s in ray if after.piece_at(s) and after.piece_at(s).color != me), None)
        if pinner is not None:
            out.append((square, pinner))
    return out


def order(board, solution, wrong):
    """Wrong moves that are the best idea once the solution and the opponent's best reply are played: the right idea
    in the wrong order, with why it fails at once. wrong: {move uci: refutation pv}."""
    move = chess.Move.from_uci(solution)
    after = board.copy(stack=False)
    after.push(move)
    reply = evaluator.evaluate(after, nodes=NODES)
    if not reply['pv'] or after.is_game_over():
        return []
    answer = chess.Move.from_uci(reply['pv'][0])
    later = after.copy(stack=False)
    later.push(answer)
    s_san, r_san = board.san(move), '…' + after.san(answer)
    out = []
    for uci, pv in refutations(wrong).items():
        early = chess.Move.from_uci(uci)
        if early not in later.legal_moves or early not in board.legal_moves:
            continue
        best, actual, loss = evaluator.compare(later, early, nodes=NODES)
        if not mistakes.accepted(best, actual) or loss > SAME_IDEA_CP:
            continue
        m_san = board.san(early)
        refutation = san_line(board.copy(stack=False), [uci] + pv[:3])[1:]
        first = f"…{refutation[0]}" if refutation else None
        text = f"{m_san} è l'idea giusta, ma troppo presto."
        pins = pins_created(board, early)
        if pins:
            square, pinner = pins[0]
            hit = pinner in _attacks_after(board, move) or answer.from_square == pinner
            text += (f" Giocata subito lascia {named(board.piece_at(square), square)} inchiodato "
                     f"{by(named(board.piece_at(pinner), pinner))} contro il re{f', e {first} ne approfitta' if first else ''}.")
            if hit:
                text += f" {s_san} attacca prima {NAMES[board.piece_type_at(pinner)]}: dopo {r_san}, {m_san} funziona."
            else:
                text += f" Dopo {s_san} {r_san}, invece, {m_san} funziona."
        else:
            text += (f" Giocata subito permette {' '.join(refutation)}." if refutation else '') + f" Dopo {s_san} {r_san}, invece, {m_san} funziona."
        out.append({'move': m_san, 'text': text, 'early': [uci] + pv[:4], 'late': [solution, answer.uci(), uci]})
    return out


def threat(board, solution, lever_uci):
    """What the solution threatens, when a free move would gain at least THREAT_CP; and the answer if the opponent
    plays the main punishment anyway."""
    move = chess.Move.from_uci(solution)
    after = board.copy(stack=False)
    after.push(move)
    if after.is_check() or after.is_game_over():
        return None
    base = evaluator.evaluate(after, nodes=NODES)
    free = after.copy(stack=False)
    free.push(chess.Move.null())
    free = chess.Board(free.fen())
    shot = evaluator.evaluate(free, nodes=NODES)
    if not shot['pv'] or shot['cp'] + base['cp'] < THREAT_CP:
        return None
    s_san = board.san(move)
    text = f"{s_san} non si limita a difendere: minaccia {shot['san'][0]}."
    line = None
    if lever_uci:
        lever = chess.Move.from_uci(lever_uci)
        if lever in after.legal_moves:
            anyway = after.copy(stack=False)
            l_san = after.san(lever)
            anyway.push(lever)
            answer = evaluator.evaluate(anyway, nodes=NODES)
            if answer['pv'] and anyway.is_capture(chess.Move.from_uci(answer['pv'][0])) and answer['cp'] >= -base['cp'] - 50:
                text += f" Se l'avversario gioca comunque …{l_san}, rispondi {answer['san'][0]} e recuperi il materiale."
                line = [solution, lever_uci] + answer['pv'][:3]
    text += " Prima di difenderti, chiediti se una minaccia tua toglie il tempo all'avversario."
    return {'text': text, 'line': line or [solution]}

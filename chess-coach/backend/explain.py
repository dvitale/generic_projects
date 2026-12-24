"""One plain-language sentence on why a mistake loses, read from Stockfish's refutation line.

Each motif is claimed only when a board check confirms it (static exchange, attacks, legal
escapes) and the engine line agrees on the material outcome. Otherwise the text states what
the line shows; with no verified motif it says that there is no simple rule to learn there."""
import chess

from . import reach
from .engine import expected
from .insights import VALUES, features, material

KING_VALUE = 100
NAMES = {chess.PAWN: ('pedone', 'pedoni', 'm'), chess.KNIGHT: ('cavallo', 'cavalli', 'm'),
         chess.BISHOP: ('alfiere', 'alfieri', 'm'), chess.ROOK: ('torre', 'torri', 'f'),
         chess.QUEEN: ('donna', 'donne', 'f'), chess.KING: ('re', 're', 'm')}
NUMBERS = {2: 'due', 3: 'tre', 4: 'quattro', 5: 'cinque', 6: 'sei', 7: 'sette', 8: 'otto'}
TITLES = {'mate': 'Matto contro', 'missed_mate': 'Matto non visto', 'hanging': 'Pezzo in presa',
          'undefended': 'Difesa tolta', 'ignored_threat': 'Minaccia non parata', 'opened_line': 'Linea aperta',
          'skewer': 'Infilata', 'fork': 'Attacco doppio', 'trapped': 'Pezzo intrappolato',
          'after_trade': 'In presa dopo il cambio', 'discovered': 'Attacco di scoperta', 'pin': 'Inchiodatura', 'promotion': 'Promozione avversaria',
          'material': 'Perdita di materiale', 'pressure': 'Pezzo inchiodato', 'missed_gain': 'Occasione mancata', 'king': 'Re esposto', 'positional': 'Svantaggio di posizione',
          'reply': 'Attacco permesso', 'missed_idea': 'Idea non vista', 'queens': 'Cambio delle donne', 'engine': 'Nessuna regola semplice'}
MIN_LOSS = 80
# Queen paper (arXiv 2610.03695): the better move is presented as the point only when it beats every other choice by
# UNIQUE expected score; otherwise several moves were good and the text says so instead of claiming its motif.
UNIQUE = 0.05
# Motifs whose sentence names only the attempted line, never the better move: safe before a solution is revealed.
SAFE_MOTIFS = {'mate', 'hanging', 'undefended', 'ignored_threat', 'skewer', 'fork', 'after_trade', 'trapped', 'discovered', 'pin', 'pressure', 'promotion', 'material', 'king'}


def the(piece):
    name, _, gender = NAMES[piece.piece_type]
    return f"l’{name}" if name[0] in 'aeiou' else ('la ' if gender == 'f' else 'il ') + name


def one(piece):
    name, _, gender = NAMES[piece.piece_type]
    return ('una ' if gender == 'f' else 'un ') + name


def agree(piece, stem):
    return stem + ('a' if NAMES[piece.piece_type][2] == 'f' else 'o')


def pronoun(piece):
    return 'la' if NAMES[piece.piece_type][2] == 'f' else 'lo'


def pieces_text(pieces):
    """"due pedoni e un cavallo", largest first."""
    parts = []
    for kind in sorted({p.piece_type for p in pieces}, key=lambda t: -VALUES[t]):
        count = sum(p.piece_type == kind for p in pieces)
        sample = next(p for p in pieces if p.piece_type == kind)
        parts.append(one(sample) if count == 1 else f"{NUMBERS.get(count, count)} {NAMES[kind][1]}")
    return parts[0] if len(parts) == 1 else ', '.join(parts[:-1]) + ' e ' + parts[-1]


def articled(preposition, side):
    """'del Nero' from 'il Nero': Italian merges the preposition with the article."""
    return side.replace('il ', preposition + ' ', 1)


def by(piece):
    """'dal pedone', 'dalla torre', 'dall’alfiere'."""
    name = the(piece)
    return 'dal ' + name[3:] if name.startswith('il ') else 'dal' + name


def value(piece):
    return KING_VALUE if piece.piece_type == chess.KING else VALUES[piece.piece_type]


def see(board, square, by):
    """Material `by` wins by starting the captures on `square`, or 0 if capturing loses."""
    target = board.piece_at(square)
    if target is None or target.color != (not by):
        return 0
    cursor, side, victim, gains = board.copy(stack=False), by, value(target), []
    while True:
        attackers = list(cursor.attackers(side, square))
        if not attackers:
            break
        attacker = min(attackers, key=lambda s: value(cursor.piece_at(s)))
        gains.append(victim - (gains[-1] if gains else 0))
        victim = value(cursor.piece_at(attacker))
        cursor.set_piece_at(square, cursor.remove_piece_at(attacker))
        side = not side
    for i in range(len(gains) - 1, 0, -1):
        gains[i - 1] = -max(-gains[i - 1], gains[i])
    return max(gains[0], 0) if gains else 0


def unsafe(board, square):
    piece = board.piece_at(square)
    return piece is not None and see(board, square, not piece.color) > 0


def trapped(board, square):
    """The piece on `square` is lost where it stands and every legal escape loses it too."""
    piece = board.piece_at(square)
    if piece is None or piece.piece_type in (chess.PAWN, chess.KING) or piece.color != board.turn or not unsafe(board, square):
        return False
    for move in board.legal_moves:
        if move.from_square != square:
            continue
        gained = board.piece_at(move.to_square)
        after = board.copy(stack=False)
        after.push(move)
        if see(after, move.to_square, after.turn) <= (value(gained) if gained else 0):
            return False
    return True


def label(board, move):
    return f"{board.fullmove_number}{'.' if board.turn else '…'} {board.san(move)}"


def walk(board, pv):
    """Positions along the line and the pieces each side captured."""
    positions, taken = [board.copy(stack=False)], {chess.WHITE: [], chess.BLACK: []}
    for uci in pv:
        cursor = positions[-1]
        move = chess.Move.from_uci(uci)
        if move not in cursor.legal_moves:
            break
        captured = chess.Piece(chess.PAWN, not cursor.turn) if cursor.is_en_passant(move) else cursor.piece_at(move.to_square)
        if captured:
            taken[cursor.turn].append(captured)
        following = cursor.copy(stack=False)
        following.push(move)
        positions.append(following)
    return positions, taken


def settled(positions, pv, me, taken):
    """Material for `me` at the end of the line, counting the recapture still pending on the last move's square.

    The piece that recapture wins is added to `taken`, so the text names every piece behind the balance."""
    end, balance = positions[-1], material(positions[-1], me)
    if len(positions) < 2:
        return balance
    square = chess.Move.from_uci(pv[len(positions) - 2]).to_square
    if gain := see(end, square, end.turn):
        taken[end.turn].append(end.piece_at(square))
    return balance + gain if end.turn == me else balance - gain


def recapture(positions, pv):
    """The cheapest legal recapture on the last move's square when it wins material, or None."""
    end = positions[-1]
    if len(positions) < 2:
        return None
    square = chess.Move.from_uci(pv[len(positions) - 2]).to_square
    if not see(end, square, end.turn):
        return None
    moves = [m for m in end.legal_moves if m.to_square == square]
    return min(moves, key=lambda m: value(end.piece_at(m.from_square)), default=None)


def extend(positions, pv):
    """The line with its pending recapture played, so text and replay show what the balance counts."""
    pv = pv[:len(positions) - 1]
    if move := recapture(positions, pv):
        following = positions[-1].copy(stack=False)
        following.push(move)
        return positions + [following], pv + [move.uci()]
    return positions, pv


def balance(gained, given):
    """Pieces of the same kind on both lists cancel out: a traded queen is neither won nor lost."""
    gained, given = list(gained), list(given)
    for piece in list(gained):
        if match := next((p for p in given if p.piece_type == piece.piece_type), None):
            gained.remove(piece)
            given.remove(match)
    return gained, given


def sans(positions, pv, start, count=8):
    # explain() passes the whole line, so the text shows every capture the balance counts.
    return ' '.join(label(positions[i], chess.Move.from_uci(pv[i])) if i == start or positions[i].turn else positions[i].san(chess.Move.from_uci(pv[i]))
                    for i in range(start, min(len(positions) - 1, start + count)))


def beyond(board, origin, through):
    """First piece behind `through` on the line from `origin`."""
    df = (chess.square_file(through) > chess.square_file(origin)) - (chess.square_file(through) < chess.square_file(origin))
    dr = (chess.square_rank(through) > chess.square_rank(origin)) - (chess.square_rank(through) < chess.square_rank(origin))
    f, r = chess.square_file(through) + df, chess.square_rank(through) + dr
    while 0 <= f < 8 and 0 <= r < 8:
        square = chess.square(f, r)
        if board.piece_at(square):
            return square
        f, r = f + df, r + dr
    return None


def fork(answer, landing, hitter, me):
    targets = [s for s in answer.attacks(landing) if (p := answer.piece_at(s)) and p.color == me
               and (p.piece_type == chess.KING or value(p) > value(hitter) or unsafe(answer, s))]
    return sorted(targets, key=lambda s: -value(answer.piece_at(s))) if len(targets) >= 2 else []


def after_trade(board, positions, pv, me):
    """An even trade, then the opponent takes a piece that was left attacked: that piece is the loss, not the traded one.

    The line must take it where it stood after the recapture. None when the recapture itself uncovers it (opened line)."""
    if len(positions) < 5:
        return None
    reply, back = chess.Move.from_uci(pv[1]), chess.Move.from_uci(pv[2])
    after, traded = positions[1], positions[3]
    target, hitter = after.piece_at(reply.to_square), after.piece_at(reply.from_square)
    if (not target or target.color != me or back.to_square != reply.to_square or value(target) != value(hitter)
            or value(target) < 3 or see(after, reply.to_square, not me)):
        return None
    touched = {reply.to_square}
    for i in range(3, len(positions) - 1):
        move = chess.Move.from_uci(pv[i])
        square, piece = move.to_square, traded.piece_at(move.to_square)
        if (positions[i].turn != me and square not in touched and piece and piece.color == me and value(piece) >= 3
                and move in traded.legal_moves and see(traded, square, not me) >= 2
                and back.from_square not in chess.SquareSet(chess.between(move.from_square, square))):
            break
        touched |= {move.from_square, square}
    else:
        return None
    attacker, taken = traded.piece_at(move.from_square), traded.copy(stack=False)
    taken.push(move)
    defenders, pinned = list(taken.attackers(me, square)), None
    if not defenders:
        reason = f" e nessuno {pronoun(piece)} difende"
    elif any(m.to_square == square for m in taken.legal_moves):
        reason = f" e, anche se riprendi, {the(attacker)} vale meno"
    else:
        reason = ''
        for d in defenders:
            pinned = next((a for a in taken.attackers(not me, d) if taken.is_pinned(me, d) and a in taken.pin(me, d)), None)
            if pinned is not None:
                reason = (f"; {the(taken.piece_at(d))} in {chess.square_name(d)} non può riprendere, perché è "
                          f"{agree(taken.piece_at(d), 'inchiodat')} {by(taken.piece_at(pinned))} in {chess.square_name(pinned)}")
                break
    stays = 'resta' if unsafe(board, square) and board.piece_at(square) == piece else 'è'
    return 'after_trade', (f"Dopo {board.san(chess.Move.from_uci(pv[0]))} il cambio {label(after, reply)} {label(positions[2], back)} è alla pari, ma "
                           f"{the(piece)} in {chess.square_name(square)} {stays} {agree(piece, 'attaccat')} {by(attacker)} in "
                           f"{chess.square_name(move.from_square)}: {traded.san(move)} {pronoun(piece)} cattura{reason}."), [
                               chess.square_name(square), chess.square_name(move.from_square)]


def sound(fen, played, reply):
    """Why a capture against a sound move takes nothing: what was given and what was taken. None without a capture to count.

    Only for a move the engine already judged sound: «dopo non perdi altro» is its verdict, not a check made here."""
    board, move = chess.Board(fen), chess.Move.from_uci(played)
    me, grabbed, moved, san = board.turn, board.piece_at(move.to_square), board.piece_at(move.from_square), board.san(move)
    after = board.copy(stack=False)
    after.push(move)
    answer = chess.Move.from_uci(reply)
    lost, hitter = after.piece_at(answer.to_square), after.piece_at(answer.from_square)
    if lost is None or move.promotion or answer.promotion:
        return None
    text, given, won = None, value(lost), None
    if answer.to_square == move.to_square and grabbed and value(grabbed) >= value(moved):
        won = value(grabbed)
        text = f"{san} ha già preso {one(grabbed)}, quindi {label(after, answer)} non cattura {the(lost)} gratis"
    else:
        end = after.copy(stack=False)
        end.push(answer)
        back = min((m for m in end.legal_moves if m.to_square == answer.to_square), key=lambda m: value(end.piece_at(m.from_square)), default=None)
        if back and value(hitter) >= given:
            won = value(hitter)
            text = f"Se {label(after, answer)} cattura {the(lost)}, riprendi {one(hitter)} con {label(end, back)}"
    if text is None:
        return None
    if won > given:
        return f"{text}: prendi più di quanto perdi."
    ahead = ' Sei in vantaggio di materiale: i cambi alla pari ti aiutano.' if material(board, me) >= 3 and given >= 3 else ''
    return f"{text}: è un cambio alla pari e dopo non perdi altro.{ahead}"


def exchanged(board, positions, pv):
    """The played move took a piece of the same value or more and is taken back at once: an exchange, not a piece left en prise."""
    move = chess.Move.from_uci(pv[0])
    grabbed, moved = board.piece_at(move.to_square), board.piece_at(move.from_square)
    return (len(positions) > 2 and grabbed is not None and value(grabbed) >= 3 and value(grabbed) >= value(moved)
            and chess.Move.from_uci(pv[1]).to_square == move.to_square)


def refutation(board, played, positions, pv, lost):
    """Motif of the opponent's reply that wins material, with the squares to look at."""
    me, move = board.turn, chess.Move.from_uci(played)
    after = positions[1]
    moved = after.piece_at(move.to_square)
    grabbed = board.piece_at(move.to_square) or (chess.Piece(chess.PAWN, not me) if board.is_en_passant(move) else None)
    san = board.san(move)
    lead = f"{san} prende {one(grabbed)}, ma" if grabbed else f"Dopo {san}"
    if len(positions) < 3:
        return None
    reply, answer = chess.Move.from_uci(pv[1]), positions[2]
    reply_text, hitter = label(after, reply), after.piece_at(reply.from_square)
    target = after.piece_at(reply.to_square)
    landing = reply.to_square
    # A piece taken back at once attacks nothing any more: «Qxe3+ forks king and knight» was only a trade of queens (game 125).
    forked = [] if target and len(positions) > 3 and chess.Move.from_uci(pv[2]).to_square == landing else fork(answer, landing, hitter, me)
    lost_kinds = {p.piece_type for p in lost}
    # A reply that also uncovers a slider on a piece the line really loses, worth more than what it forks, is a discovered
    # attack: Qxd3 Bxf2+ forks king and rook, but the point is the queen in d3 left to the queen in d8 (game 16, move 15).
    forked_value = max((value(answer.piece_at(s)) for s in forked if answer.piece_at(s).piece_type != chess.KING), default=0)
    for square in chess.SquareSet(answer.occupied_co[me]):
        piece = answer.piece_at(square)
        if piece.piece_type not in lost_kinds or not 3 <= value(piece) or value(piece) <= forked_value or not unsafe(answer, square):
            continue
        slider = next((a for a in answer.attackers(not me, square)
                       if a != landing and reply.from_square in chess.SquareSet(chess.between(a, square))), None)
        if slider is not None:
            check = 'dà scacco, ' if answer.is_check() else ''
            then = f": devi rispondere allo scacco e non puoi salvar{pronoun(piece)}" if answer.is_check() else ''
            return 'discovered', (f"{lead} {reply_text} {check}sposta {the(hitter)} e scopre {the(answer.piece_at(slider))} in {chess.square_name(slider)}, "
                                  f"che attacca {the(piece)} in {chess.square_name(square)} (attacco di scoperta){then}."), [chess.square_name(slider), chess.square_name(square)]
    if found := after_trade(board, positions, pv, me):
        return found
    if forked:
        listed = [f"{the(answer.piece_at(s))} in {chess.square_name(s)}" for s in forked]
        kind = 'forchetta' if hitter.piece_type in (chess.KNIGHT, chess.PAWN) else 'attacco doppio'
        took = f"prende {the(target)} e " if target else ''
        return 'fork', (f"{lead} {reply_text} {took}attacca insieme {', '.join(listed[:-1])} e {listed[-1]} ({kind}): "
                        f"non puoi salvare tutto."), [chess.square_name(landing)] + [chess.square_name(s) for s in forked]
    if target and target.color == me and see(after, reply.to_square, not me) > 0:
        square = chess.square_name(reply.to_square)
        if reply.to_square == move.to_square:
            if not after.is_attacked_by(me, reply.to_square):
                return 'hanging', f"{lead} {the(moved)} in {square} non è {agree(moved, 'difes')}: {reply_text} {pronoun(moved)} cattura.", [square]
            how = f"con {one(hitter)}, che vale meno" if value(hitter) < value(moved) else 'e la difesa non basta'
            return 'hanging', f"{lead} {the(moved)} in {square} è {agree(moved, 'attaccat')} più di quanto sia {agree(moved, 'difes')}: {reply_text} {pronoun(moved)} cattura {how}.", [square]
        defenders = board.attackers(me, reply.to_square)
        if move.from_square in defenders and move.to_square not in after.attackers(me, reply.to_square):
            opener = f"{san} prende {one(grabbed)}, ma" if grabbed else san
            return 'undefended', (f"{opener} sposta {the(board.piece_at(move.from_square))} da {chess.square_name(move.from_square)} "
                                  f"e lascia senza difesa {the(target)} in {square}: {reply_text} {pronoun(target)} cattura."), [chess.square_name(move.from_square), square]
        waiting = board.copy(stack=False)
        if not waiting.is_check():
            waiting.push(chess.Move.null())
            if reply in waiting.legal_moves and see(waiting, reply.to_square, not me) > 0:
                return 'ignored_threat', (f"{the(target).capitalize()} in {square} era già {agree(target, 'attaccat')} e {san} non {pronoun(target)} "
                                          f"protegge: {reply_text} {pronoun(target)} cattura."), [square]
        if move.from_square in chess.SquareSet(chess.between(reply.from_square, reply.to_square)):
            return 'opened_line', f"{lead} libera la linea {chess.square_name(reply.from_square)}–{square}: {reply_text} cattura {the(target)}.", [chess.square_name(reply.from_square), square]
        return 'hanging', f"{lead} {the(target)} in {square} non è {agree(target, 'difes')} abbastanza: {reply_text} {pronoun(target)} cattura.", [square]
    if answer.is_check() and hitter.piece_type in (chess.BISHOP, chess.ROOK, chess.QUEEN):
        king = answer.king(me)
        behind = beyond(answer, landing, king)
        prize = answer.piece_at(behind) if behind is not None else None
        if prize and prize.color == me and value(prize) >= 3 and king in answer.attacks(landing):
            return 'skewer', (f"{lead} {reply_text} dà scacco al re e, quando il re si sposta, {the(hitter)} cattura "
                              f"{the(prize)} in {chess.square_name(behind)} (infilata)."), [chess.square_name(landing), chess.square_name(behind)]
    # Pieces the line actually loses come first; a short line may stop before the loss.
    candidates = sorted((s for s in chess.SquareSet(answer.occupied_co[me]) if value(answer.piece_at(s)) >= 3 and answer.piece_at(s).piece_type != chess.KING),
                        key=lambda s: (answer.piece_at(s).piece_type not in lost_kinds, s != move.to_square, -value(answer.piece_at(s))))
    # When the line does lose a piece, a pinned or cornered piece it never loses is not the reason.
    if any(value(p) >= 3 for p in lost):
        candidates = [s for s in candidates if answer.piece_at(s).piece_type in lost_kinds]
    for square in candidates:
        if trapped(answer, square):
            piece = answer.piece_at(square)
            return 'trapped', (f"{lead} {the(piece)} in {chess.square_name(square)} resta {agree(piece, 'intrappolat')}: dopo {reply_text} è "
                               f"{agree(piece, 'attaccat')} e non ha case sicure."), [chess.square_name(square), chess.square_name(landing)]
    for square in candidates:
        piece = answer.piece_at(square)
        for slider in answer.attackers(not me, square):
            if slider != landing and reply.from_square in chess.SquareSet(chess.between(slider, square)) and unsafe(answer, square):
                return 'discovered', (f"{lead} {reply_text} sposta {the(hitter)} e scopre {the(answer.piece_at(slider))} in {chess.square_name(slider)}, "
                                      f"che attacca {the(piece)} in {chess.square_name(square)} (attacco di scoperta)."), [chess.square_name(slider), chess.square_name(square)]
        if answer.is_pinned(me, square) and unsafe(answer, square):
            return 'pin', (f"{lead} {reply_text} inchioda {the(piece)} in {chess.square_name(square)} al re: non può spostarsi "
                           f"e viene {agree(piece, 'pers')}."), [chess.square_name(square)]
    if len(positions) >= 5:
        # The natural recapture moves a piece off a line and the opponent's slider takes what stood behind it.
        recapture, closing = chess.Move.from_uci(pv[2]), chess.Move.from_uci(pv[3])
        prize, slider = positions[3].piece_at(closing.to_square), positions[3].piece_at(closing.from_square)
        if (target and recapture.to_square == reply.to_square and prize and prize.color == me and value(prize) >= 3
                and slider.piece_type in (chess.BISHOP, chess.ROOK, chess.QUEEN)
                and recapture.from_square in chess.SquareSet(chess.between(closing.from_square, closing.to_square))):
            return 'opened_line', (f"Dopo {san}, {reply_text} prende {one(target)}: se {pronoun(target)} riprendi con {label(positions[2], recapture)} "
                                   f"liberi la linea {chess.square_name(closing.from_square)}–{chess.square_name(closing.to_square)} e "
                                   f"{label(positions[3], closing)} cattura {the(prize)}."), [chess.square_name(recapture.from_square), chess.square_name(closing.to_square)]
    # Slow traps: the piece is cut off first and attacked only by the opponent's next move.
    if len(positions) >= 5:
        later, closing = positions[4], chess.Move.from_uci(pv[3])
        for square in chess.SquareSet(later.occupied_co[me]):
            piece = later.piece_at(square)
            if piece.piece_type in lost_kinds and trapped(later, square):
                return 'trapped', (f"{lead} {the(piece)} in {chess.square_name(square)} resta {agree(piece, 'intrappolat')}: dopo {reply_text} "
                                   f"e {label(positions[3], closing)} non ha più case sicure."), [chess.square_name(square)]
    return None


COUNTS = {1: 'uno', 2: 'due', 3: 'tre', 4: 'quattro'}


def pawn_damage(end, best_end, me):
    """Pawn weaknesses of `me` at the end of the played line that the better line does not leave."""
    def doubled(board):
        files = [chess.square_file(s) for s in board.pieces(chess.PAWN, me)]
        return {f for f in files if files.count(f) > 1}
    reasons = []
    if new := sorted(doubled(end) - doubled(best_end)):
        reasons.append('pedoni doppiati in colonna ' + ' e '.join(chess.FILE_NAMES[f] for f in new))
    isolated = [s for s in features(end, me)['isolated'] if s not in features(best_end, me)['isolated']]
    # Doubled pawns that are also isolated are already named once.
    isolated = [s for s in isolated if chess.FILE_NAMES.index(s[0]) not in doubled(end)]
    if isolated:
        reasons.append(('un pedone isolato in ' if len(isolated) == 1 else 'pedoni isolati in ') + ', '.join(isolated))
    return reasons


def pressure(positions, pv, me):
    """The reply pins a piece of `me` to the king and attacks it more than it is defended: nothing is lost yet,
    but saving the piece costs what the rest of the line shows. Returns (square, attackers, defenders) or None."""
    if len(positions) < 4:
        return None
    after, answer = positions[1], positions[2]
    for square in chess.SquareSet(answer.occupied_co[me]):
        piece = answer.piece_at(square)
        if piece.piece_type in (chess.PAWN, chess.KING) or not answer.is_pinned(me, square) or after.is_pinned(me, square):
            continue
        attackers, defenders = len(answer.attackers(not me, square)), len(answer.attackers(me, square))
        if attackers > defenders and chess.Move.from_uci(pv[1]).to_square != square:
            return square, attackers, defenders
    return None


def threats(before, after, by):
    """What the last move newly threatens: ('mate', move) for a mate in one, or the piece of at least 3 it now wins."""
    if after.is_check():
        return []
    found, free = [], after.copy(stack=False)
    if free.turn != by:
        free.push(chess.Move.null())
    for move in free.legal_moves:
        if free.gives_check(move):
            end = free.copy(stack=False)
            end.push(move)
            if end.is_checkmate():
                found.append(('mate', free.san(move)))
                break
    hit = [s for s in chess.SquareSet(after.occupied_co[not by]) if after.piece_type_at(s) != chess.KING
           and value(after.piece_at(s)) >= 3 and see(after, s, by) > 0 and see(before, s, by) == 0]
    return found + [('piece', s) for s in sorted(hit, key=lambda s: -value(after.piece_at(s)))]


def answered(positions, pv, start, square):
    """The line confirms the threat made by the move at `start`: the piece leaves, the attacker is taken, or the piece falls."""
    move = chess.Move.from_uci(pv[start])
    after = [chess.Move.from_uci(uci) for uci in pv[start + 1:min(start + 3, len(positions) - 1)]]
    return bool(after) and (after[0].from_square == square or after[0].to_square == move.to_square
                            or len(after) > 1 and after[1].to_square == square)


def allowed(positions, pv, best_positions, opponent, san, best_san):
    """The reply makes a threat, one move ahead, that the better move did not allow. Returns (text, focus) or None."""
    if len(positions) < 3:
        return None
    after, answer, reply = positions[1], positions[2], chess.Move.from_uci(pv[1])
    them = after.turn
    if after.is_capture(reply) or see(answer, reply.to_square, not them):
        return None
    other, same = best_positions[1], []
    if reply in other.legal_moves:
        end = other.copy(stack=False)
        end.push(reply)
        same = threats(other, end, them)
    for kind, what in threats(after, answer, them):
        if kind == 'mate' and not any(k == 'mate' for k, _ in same):
            return (f"Dopo {san} {opponent} gioca {label(after, reply)} e minaccia matto in una mossa ({what}): "
                    f"devi pararlo subito. Con {best_san} questa minaccia non c’era."), [chess.square_name(reply.to_square)]
        if kind == 'piece' and ('piece', what) not in same and answered(positions, pv, 1, what):
            piece, square = answer.piece_at(what), chess.square_name(what)
            return (f"Dopo {san} {opponent} gioca {label(after, reply)} e attacca {the(piece)} in {square}: "
                    f"devi occupartene subito. Con {best_san} questo attacco non c’era."), [chess.square_name(reply.to_square), square]
    return None


def idea(board, positions, best_positions, best_pv, opponent, best_san, wins):
    """What the better move did at once and the played one did not: a capture (`wins`: its line keeps the material), a check that
    costs castling, a mate threat, an attack."""
    if len(best_positions) < 3:
        return None
    me, after, move, reply = board.turn, best_positions[1], chess.Move.from_uci(best_pv[0]), chess.Move.from_uci(best_pv[1])
    home, prey = after.king(not me), board.piece_at(move.to_square)
    if wins and prey and positions[1].piece_at(move.to_square) == prey and see(board, move.to_square, me) > 0:
        square = chess.square_name(move.to_square)
        why = 'nessuno lo difendeva' if not board.is_attacked_by(not me, move.to_square) else 'anche contando le riprese ci guadagnavi'
        if why.startswith('nessuno') and NAMES[prey.piece_type][2] == 'f':
            why = 'nessuno la difendeva'
        return f"Con {best_san} prendevi {the(prey)} in {square}: {why}.", [square]
    if (after.is_check() and board.has_castling_rights(not me) and reply.from_square == home and not after.is_capture(reply)
            and (len(positions) < 3 or positions[2].has_castling_rights(not me))):
        return (f"Con {best_san} davi scacco e il re avversario doveva muoversi in {chess.square_name(reply.to_square)}: "
                f"{opponent} non poteva più arroccare e il suo re restava esposto."), [chess.square_name(move.to_square), chess.square_name(home)]
    if see(after, move.to_square, not me):
        return None
    mine = threats(board, positions[1], me)
    for kind, what in threats(board, after, me):
        if kind == 'mate' and not any(k == 'mate' for k, _ in mine):
            return f"Con {best_san} minacciavi matto in una mossa ({what}): {opponent} doveva pararlo subito.", [chess.square_name(move.to_square)]
        if kind == 'piece' and see(positions[1], what, me) == 0 and answered(best_positions, best_pv, 0, what):
            square = chess.square_name(what)
            return f"Con {best_san} attaccavi subito {the(after.piece_at(what))} in {square}: {opponent} doveva occuparsene.", [chess.square_name(move.to_square), square]
    return None


def queens_off(board, positions, pv, best_positions, best_pv, san, best_san):
    """The played move lets the queens go at once while the opponent's king is the bare one; the better line keeps them on."""
    me = board.turn
    both = lambda b: b.pieces(chess.QUEEN, me) and b.pieces(chess.QUEEN, not me)
    gone = next((i for i, b in enumerate(positions[:4]) if not b.queens), None)
    if not both(board) or gone is None or len(best_positions) < 4 or not all(both(b) for b in best_positions):
        return None
    after, king = best_positions[1], best_positions[1].king(not me)
    if features(after, not me)['kingShield'] or len(features(after, me)['kingShield']) < 2:
        return None
    # The queen that stays must have something to do there: a check in the better line.
    check = next((i for i in range(0, len(best_positions) - 1, 2) if best_positions[i + 1].is_check()
                  and best_positions[i].piece_type_at(chess.Move.from_uci(best_pv[i]).from_square) == chess.QUEEN), None)
    if check is None:
        return None
    # The capture of a queen that completes the trade; the played move itself needs no second mention.
    trade = f" ({sans(positions, pv, 1, gone - 1)})" if gone > 1 else ''
    how = f"dava subito scacco con {best_san}" if check == 0 else f"poteva dare scacco con {label(best_positions[check], chess.Move.from_uci(best_pv[check]))}"
    return (f"{san} porta al cambio delle donne{trade}, ma il re avversario in {chess.square_name(king)} non ha pedoni davanti e il tuo sì: "
            f"conveniva tenerle per attaccarlo. Con {best_san} la tua donna restava in gioco e {how}."), [chess.square_name(king)]


def idle(board, played, best_move, after, alternative):
    """The piece (not the queen: more squares are no merit early on) left with 3 squares or less, at least 3 less than after the better move."""
    def spot(move, square):
        if move.from_square == square:
            return move.to_square
        if board.is_castling(move) and board.piece_type_at(square) == chess.ROOK:
            rank, kingside = chess.square_rank(move.from_square), board.is_kingside_castling(move)
            if square == chess.square(7 if kingside else 0, rank):
                return chess.square(5 if kingside else 3, rank)
        return square
    me, found = board.turn, None
    for square in chess.SquareSet(board.occupied_co[me]):
        if board.piece_type_at(square) not in (chess.KNIGHT, chess.BISHOP, chess.ROOK):
            continue
        here, there = spot(chess.Move.from_uci(played), square), spot(chess.Move.from_uci(best_move), square)
        few, many = (len(b.attacks(s) & ~chess.SquareSet(b.occupied_co[me])) for b, s in ((after, here), (alternative, there)))
        if few <= 3 <= many - few and (found is None or many - few > found[4] - found[3]):
            found = board.piece_at(square), here, there, few, many
    return found


def positional(board, played, best_move, best_san, opponent, big=False):
    me = board.turn
    after, alternative = board.copy(stack=False), board.copy(stack=False)
    after.push_uci(played)
    alternative.push_uci(best_move)
    mine, mine_alt = features(after, me), features(alternative, me)
    theirs, theirs_alt = features(after, not me), features(alternative, not me)
    reasons = []
    if board.queens and len(mine['kingShield']) < len(mine_alt['kingShield']):
        castles = board.is_castling(chess.Move.from_uci(best_move))
        reasons.append(f'lascia il re dov’è, mentre {best_san} lo metteva al sicuro dietro i pedoni' if castles else 'indebolisce i pedoni davanti al tuo re')
    if new := [s for s in theirs['passed'] if s not in theirs_alt['passed']]:
        reasons.append(f"concede {articled('al', opponent)} un pedone passato in {', '.join(new)}")
    if new := [s for s in mine['isolated'] if s not in mine_alt['isolated']]:
        reasons.append(f"ti lascia un pedone isolato in {', '.join(new)}")
    if mine['doubled'] > mine_alt['doubled']:
        reasons.append('ti lascia pedoni doppiati')
    # The squares of one piece never account for a big loss: naming them there sounds arbitrary (game 303, 14. e6).
    if not big and len(reasons) < 2 and (found := idle(board, played, best_move, after, alternative)):
        piece, here, there, few, many = found
        squares = 'senza case' if few == 0 else 'con una casa sola' if few == 1 else f'con {few} case'
        place = f" in {chess.square_name(there)}" if there != here else ''
        reasons.append(f"lascia {the(piece)} in {chess.square_name(here)} {squares} a disposizione, mentre dopo {best_san}{place} ne avrebbe {many}")
    return reasons[:2]


def explain(fen, played, best, actual, choices=None):
    board = chess.Board(fen)
    pv, best_pv = actual.get('pv') or [], best.get('pv') or []
    if not pv or not best_pv or pv[0] != played or best_pv[0] == played:
        return None
    mated, missed = (actual.get('mate') or 0) < 0 <= (best.get('mate') or 0), (best.get('mate') or 0) > 0 and not (actual.get('mate') or 0) > 0
    mate_change = mated or missed
    if not mate_change and best['cp'] - actual['cp'] < MIN_LOSS:
        return None
    me, opponent = board.turn, 'il Nero' if board.turn else 'il Bianco'
    positions, taken = walk(board, pv)
    best_positions, best_taken = walk(board, best_pv)
    if len(positions) < 2 or len(best_positions) < 2:
        return None
    san, best_san = board.san(chess.Move.from_uci(played)), board.san(chess.Move.from_uci(best_pv[0]))
    # A line cut in the middle of an exchange would otherwise look like a loss of material.
    net = settled(positions, pv, me, taken) - material(board, me)
    best_net = settled(best_positions, best_pv, me, best_taken) - material(board, me)
    shown, shown_pv = extend(positions, pv)
    best_shown, best_shown_pv = extend(best_positions, best_pv)
    line_text, best_text = sans(shown, shown_pv, 1, len(shown_pv)), sans(best_shown, best_shown_pv, 0, len(best_shown_pv))
    focus, motif, text = [], None, None
    exchange = exchanged(board, positions, pv)
    if mated:
        motif, text = 'mate', f"Dopo {san} {opponent} ha un matto in {abs(actual['mate'])}: {line_text}."
        end = positions[-1]
        if end.is_checkmate() and chess.square_rank(end.king(me)) == (0 if me else 7) and all(
                end.piece_at(s) and end.piece_at(s).color == me for s in end.attacks(end.king(me))
                if chess.square_rank(s) != chess.square_rank(end.king(me))):
            text += ' Il tuo re è chiuso sulla traversa dai suoi stessi pezzi.'
    elif missed:
        motif, text = 'missed_mate', f"Avevi un matto in {best['mate']}: {best_text}. {san} lo lascia sfuggire."
    # A pawn is enough when the reply simply takes it.
    elif net < 0 and net - best_net == -1 and not exchange and (found := refutation(board, played, positions, pv, taken[not me])) \
            and found[0] in ('hanging', 'undefended', 'ignored_threat', 'opened_line'):
        motif, text, focus = found
    # A motif needs the line to lose material, unless the line stops right after the reply.
    elif not (exchange and net >= 0) and (net - best_net <= -2 or len(positions) <= 3 and best['cp'] - actual['cp'] >= 150) and (
            found := refutation(board, played, positions, pv, taken[not me])):
        motif, text, focus = found
    elif net - best_net <= -2 and net < 0:
        if any(chess.Move.from_uci(pv[i]).promotion for i in range(1, len(positions) - 1) if positions[i].turn != me):
            motif, text = 'promotion', f"Dopo {san} il pedone {articled('del', opponent)} arriva a promozione: {line_text}."
        else:
            lost, won = balance(taken[not me], taken[me])
            won = f", in cambio di {pieces_text(won)}" if won else ''
            motif, text = 'material', f"Dopo {san} la risposta più forte {articled('del', opponent)} ({line_text}) ti costa {pieces_text(lost or taken[not me])}{won}."
    elif net >= 0 and (best_net - net >= 2 or best_net >= 2 and net <= 1) and (gained := balance(best_taken[me], best_taken[not me])[0]):
        # The move loses nothing: the point is the material the better move would have won, not a positional trend.
        opening = f"{san} è un cambio e non perde materiale" if exchange else f"{san} non perde materiale"
        motif, text = 'missed_gain', f"{opening}, ma lascia sfuggire un’occasione: c’era una mossa che vinceva {pieces_text(gained)}."
    else:
        # Checks that trade or win pieces are an exchange, not an attack on the king.
        checks = [i for i in range(1, len(positions) - 1) if positions[i].turn != me and positions[i + 1].is_check()
                  and not ((p := positions[i].piece_at(chess.Move.from_uci(pv[i]).to_square)) and value(p) >= 3)]
        if len(checks) >= 2:
            motif, text = 'king', f"Dopo {san} il tuo re resta esposto: {opponent} prende l’iniziativa con una serie di scacchi ({line_text})."
        elif pinned := pressure(positions, pv, me):
            square, attackers, defenders = pinned
            piece, reply = positions[2].piece_at(square), chess.Move.from_uci(pv[1])
            damage = pawn_damage(shown[-1], best_shown[-1], me)
            cost = f" e ti restano {' e '.join(damage)}" if damage else ''
            motif, focus = 'pressure', [chess.square_name(square), chess.square_name(reply.to_square)]
            text = (f"Dopo {san}, {label(positions[1], reply)} inchioda {the(piece)} in {chess.square_name(square)} al re: è "
                    f"{agree(piece, 'attaccat')} da {COUNTS.get(attackers, attackers)} pezzi e {agree(piece, 'difes')} da "
                    f"{COUNTS.get(defenders, defenders) if defenders else 'nessuno'}{' solo' if defenders == 1 else ''}. "
                    f"Non perdi materiale subito, ma per salvarlo devi accettare questa linea: {sans(shown, shown_pv, 2, len(shown_pv))}{cost}.")
        elif found := allowed(positions, pv, best_positions, opponent, san, best_san):
            motif, (text, focus) = 'reply', found
        elif found := idea(board, positions, best_positions, best_pv, opponent, best_san, best_net > net):
            motif, (text, focus) = 'missed_idea', found
        elif net >= best_net and (found := queens_off(board, positions, pv, best_positions, best_pv, san, best_san)):
            motif, (text, focus) = 'queens', found
        elif reasons := positional(board, played, best_pv[0], best_san, opponent, best['cp'] - actual['cp'] >= 180):
            # What the board shows, without passing a small weakness off as the whole of a big loss.
            motif, text = 'positional', f"Non perdi materiale subito. La differenza che si vede: {san} {' e '.join(reasons)}."
            if best['cp'] - actual['cp'] >= 180:
                text += ' Da sola non spiega tutta la perdita: il resto si vede solo calcolando a lungo.'
        else:
            motif, text = 'engine', (f"{san + ' è un cambio e non perde materiale. ' if exchange and net >= 0 else ''}Qui non c’è una regola semplice da imparare: "
                                     f"la differenza con {best_san} si vede solo calcolando a lungo. Se non la vedi, passa oltre.")
    gained, given = balance(best_taken[me], best_taken[not me])
    # What the played line wins as well is no merit of the better move (game 301, 20. Qxd5: both captures take the same knight).
    better, best_wins = None, best_net >= 2 and bool(gained) and (mated or best_net > net)
    rival = next((c for c in choices or [] if c.get('pv') and c['pv'][0] not in (best_pv[0], played)
                  and expected(best) - expected(c) < UNIQUE), None)
    if motif != 'missed_mate':
        if rival:
            best_wins = False
            better = (f"Stockfish preferisce {best_san}: {best_text}. Quasi altrettanto buona era "
                      f"{board.san(chess.Move.from_uci(rival['pv'][0]))}: non c’era un solo colpo da trovare.")
        elif best_wins:
            traded = f", in cambio di {pieces_text(given)}" if given else ''
            better = f"Con {best_san} vincevi {pieces_text(gained)}{traded}: {best_text}."
        else:
            better = f"Stockfish preferisce {best_san}: {best_text}."
            if best_net == net >= 2 and not mated:
                better += ' Il materiale guadagnato è lo stesso con le due mosse.'
    if motif == 'engine':  # The lines stay behind «Mostra».
        better = f"Stockfish preferisce {best_san}" + (f", ma quasi altrettanto buona era {board.san(chess.Move.from_uci(rival['pv'][0]))}." if rival else '.')
    if motif == 'missed_gain' and better and reach.forks(fen, best_pv, 0):
        prize = best_positions[2].piece_at(chess.Move.from_uci(best_pv[2]).to_square)
        if prize and value(prize) >= 3:
            better += (f" {best_san} dà scacco e attacca anche {the(prize)} in {best_pv[2][2:4]}: parato lo scacco, {pronoun(prize)} prendi.")
    if motif == 'after_trade' and better:
        square, first = chess.parse_square(focus[0]), chess.Move.from_uci(best_pv[0])
        back = chess.Move.from_uci(best_pv[2]) if len(best_positions) > 3 else None
        piece = board.piece_at(square)
        if first.from_square == square:
            better += f" Così {the(piece)} lascia subito {focus[0]}."
        elif back and back.from_square == square and back.to_square == chess.Move.from_uci(best_pv[1]).to_square:
            better += f" Così a riprendere è proprio {the(piece)} in {focus[0]}, che si toglie dalla presa."
    return {'motif': motif, 'title': TITLES[motif], 'text': text, 'better': better, 'focus': focus,
            'fen': fen, 'line': shown_pv, 'bestLine': best_shown_pv, 'bestWins': best_wins}

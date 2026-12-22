"""«Converti il vantaggio»: games against Maia that were winning and were not won, replayed from the last winning decision."""
import json

import chess

from .drills import decisions_played
from .engine import objective
from .learning import decisions, value

PREFIX = 'convert:'
WON_CP = 300  # A decision with at least this evaluation (or a mate) for the player was winning.
_CACHE = {}  # game id -> (stamp, turning point): the stored analyses are large and rarely change.


def is_conversion(session):
    return bool(session) and session['template_id'].startswith(PREFIX)


def turning_point(row):
    """The last independent decision of the player with a winning position, from which the win slipped away; else None."""
    stamp = (row['revision'], row['analysis_version'], len(row['analysis'] or ''))
    found = _CACHE.get(row['id'])
    if found is None or found[0] != stamp:
        winning = [d for d in decisions(row) if value(d['best']) >= WON_CP]
        point = max(winning, key=lambda d: d['ply']) if winning else None
        found = _CACHE[row['id']] = (stamp, point and {'ply': point['ply'], 'fen': point['fen'],
                                                       'evaluation': objective(point['best'], row['player_color'] == 'w')})
    return found[1]


def outcome(row, session, result):
    """'active', 'won' (no suggestion and no undo), 'assisted' (won with either) or 'missed'."""
    if result == '*':
        moves = json.loads(row['moves'])
        ended = 0 < session['target'] <= decisions_played(row['initial_fen'], moves, session['start_ply'], row['player_color'])
        return 'missed' if ended else 'active'
    if result != ('1-0' if row['player_color'] == 'w' else '0-1'):
        return 'missed'
    # Every undo of a drill increases its revision.
    return 'assisted' if row['revision'] or json.loads(row['assisted_plies']) else 'won'


def catalog(con, result_of):
    """Positions still to convert first, then the converted ones; the most recent games first in each group."""
    attempts = {}
    for r in con.execute('''SELECT g.*, s.template_id, s.start_ply, s.target FROM drill_sessions s JOIN games g ON g.id=s.game_id
                            WHERE g.source='drill' AND s.template_id LIKE ? ORDER BY g.created_at''', (PREFIX + '%',)):
        attempts.setdefault(r['template_id'].removeprefix(PREFIX), []).append(outcome(r, r, result_of(r)))
    items = []
    for row in con.execute("SELECT * FROM games WHERE source='maia' AND analysis IS NOT NULL ORDER BY created_at DESC, id"):
        if result_of(row) in ('*', '1-0' if row['player_color'] == 'w' else '0-1'):
            continue
        point = turning_point(row)
        if point is None:
            continue
        tries = [a for a in attempts.get(row['id'], []) if a != 'active']
        items.append({'id': PREFIX + row['id'], 'number': row['number'], 'elo': row['elo'], 'color': row['player_color'],
                      'fen': point['fen'], 'moveNumber': chess.Board(point['fen']).fullmove_number, 'evaluation': point['evaluation'],
                      'drawn': result_of(row) == '1/2-1/2', 'tries': len(tries), 'last': tries[-1] if tries else None,
                      'converted': 'won' in tries})
    items.sort(key=lambda i: i['converted'])
    return {'items': items, 'total': len(items), 'converted': sum(i['converted'] for i in items)}

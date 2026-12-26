"""Two things the result of a game does not show: the errors played without looking, and those the opponent gave back.

Both read what is already stored: the active time of every move (`move_times`) and the analysis of both sides. The ideas
come from Lichess Insights (move time as a dimension, «luck»); the errors are the ones Review calls within reach.
See docs/tempo-ed-errori-restituiti.md.
"""
import json

from . import pgn_import
from .engine import ERROR_CP, review_loss
from .game_cache import per_game
from .opponents import MAIA

QUICK_SECONDS = 3  # A move played sooner was not looked at.
BANDS = [(QUICK_SECONDS, 'Meno di 3 s'), (10, '3–10 s'), (30, '10–30 s'), (None, 'Oltre 30 s')]
RECENT = 30  # Games with recorded times that the bands are read from.
FEW = 20  # Fewer cases than this say little: shown, but marked.


def near(d):
    """An error within the player's reach, as Review counts it: not a hard one, and not a missed mate (counted apart)."""
    return d['loss'] >= ERROR_CP and not d.get('hard') and not d.get('missedMate')


def lapse(d):
    """What a look at the board would have avoided: an error within reach or a missed mate in 1-2."""
    return near(d) or bool(d.get('missedMate'))


def seconds(row):
    """{ply: active seconds of the move}, where they were recorded."""
    return {ply: t['emt'] for ply, t in enumerate(json.loads(row['move_times'])) if t and t.get('emt') is not None}


def timing(row, d):
    """How long a decision took, for the lists of Review: unknown for moves played before the times were recorded."""
    found = seconds(row).get(d['ply'])
    return {'seconds': found, 'quick': found is not None and found < QUICK_SECONDS}


def pace(records):
    """Decisions and lapses of the last RECENT games with recorded times, by thinking time."""
    bands, games = [{'label': label, 'decisions': 0, 'lapses': 0} for _, label in BANDS], 0
    for row, items in records:
        times = seconds(row)
        timed = [d for d in items if d['ply'] in times]
        if not timed:
            continue
        for d in timed:
            band = next(b for b, (limit, _) in zip(bands, BANDS) if limit is None or times[d['ply']] < limit)
            band['decisions'] += 1
            band['lapses'] += lapse(d)
        games += 1
        if games == RECENT:
            break
    return {'games': games, 'quickSeconds': QUICK_SECONDS, 'few': FEW, 'bands': bands}


def replies(row):
    """{ply: loss} of every analysed move, by the rule of Review; only a full analysis has the opponent's."""
    return {d['ply']: review_loss(d['best'], d['actual']) for d in json.loads(row['analysis']).get('moves', [])}


def given_back(row, items):
    """Errors within reach whose reply was analysed, and those the opponent answered with an error of its own."""
    losses = per_game('replies', row, replies)
    answers = [losses[d['ply'] + 1] for d in items if near(d) and d['ply'] + 1 in losses]
    return {'errors': len(answers), 'returned': sum(loss >= ERROR_CP for loss in answers)}


def against_maia(row):
    """A game played here against Maia, or one imported from Maia online: the experimental engine has no calibrated level."""
    if row['source'] != 'pgn':
        return row['source'] == 'maia' and (row['engine'] or MAIA) == MAIA
    opponent = json.loads(row['pgn_headers']).get('Black' if row['player_color'] == 'w' else 'White', '')
    return pgn_import.maia_level(opponent) is not None


def returned(records):
    """Per Maia level, over every fully analysed game against it: the player's errors within reach and those given back.
    The level is the one the game ended at."""
    levels = {}
    for row, items in records:
        if not against_maia(row) or not per_game('replies', row, replies):
            continue
        level = levels.setdefault(row['elo'], {'elo': row['elo'], 'games': 0, 'errors': 0, 'returned': 0})
        level['games'] += 1
        for key, count in given_back(row, items).items():
            level[key] += count
    return {'few': FEW, 'levels': [levels[elo] for elo in sorted(levels) if levels[elo]['errors']]}

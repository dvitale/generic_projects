"""What a page needs from every analysed game, computed once per game: the stored analyses are large and rarely change."""
_CACHE = {}  # (name, game id) -> (stamp, value)


def per_game(name, row, compute):
    """compute(row), kept until the game changes. The stamp covers all that decisions are read from; treat the value as
    read-only. It lives in the process: a new version of the rules starts from nothing."""
    stamp = hash(tuple(row[k] for k in ('initial_fen', 'moves', 'player_color', 'assisted_plies', 'analysis_version', 'analysis')))
    found = _CACHE.get((name, row['id']))
    if found is None or found[0] != stamp:
        found = _CACHE[(name, row['id'])] = (stamp, compute(row))
    return found[1]

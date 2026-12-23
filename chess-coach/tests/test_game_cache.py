import json

import chess
from backend import game_cache, learning, main
from test_coach import client
from test_reach import QC1, RXC2, decision


def test_the_lists_follow_a_game_that_changes(client, monkeypatch):
    loads = []
    real = main.learning.load_analysis
    monkeypatch.setattr(learning, 'load_analysis', lambda text: loads.append(1) or real(text))
    d = decision(*QC1)
    with main.database() as con:
        con.execute('''INSERT INTO games(id,initial_fen,moves,player_color,elo,title,created_at,analysis,analysis_version,source)
                       VALUES('g',?,?,'w',800,'g','2026-12-23T10:00:00+00:00',?,1,'maia')''', (d['fen'], json.dumps([d['played']]), json.dumps({'decisions': [d]})))
    quality = lambda: next(g for g in client.get('/api/games').json() if g['id'] == 'g')
    assert quality()['quality']['errors'] == 1 and quality()['result'] is None
    count = len(loads)
    quality(); client.get('/api/profile')
    assert len(loads) == count  # Nothing is read twice.
    with main.database() as con:
        # The same length of analysis, a help and the end of the game: each shows at once.
        con.execute("UPDATE games SET analysis=? WHERE id='g'", (json.dumps({'decisions': [{**d, 'actual': d['best']}]}),))
    assert quality()['quality']['errors'] == 0
    with main.database() as con:
        con.execute("UPDATE games SET assisted_plies='[0]',termination='resign' WHERE id='g'")
    assert quality()['quality']['decisions'] == 0 and quality()['result'] == '0-1'

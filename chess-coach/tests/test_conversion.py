import json

from backend import conversion, main
from test_coach import client

# White mates with Qc8#; Qc7 is stalemate.
WON = 'k7/8/1K6/8/8/8/2Q5/8 w - - 0 1'


def line(cp=0, mate=None, pv=('c2c8',)):
    return {'cp': 99999 if mate and mate > 0 else cp, 'mate': mate, 'pv': list(pv), 'san': [], 'perspective': 'w'}


def thrown_away(ident='g1', fen=WON, moves=('c2c7',), best=None, termination=None, elo=600):
    decision = {'ply': 0, 'fen': fen, 'played': moves[0], 'playedSan': '', 'best': best or line(mate=1), 'actual': line(0, pv=moves), 'theme': ''}
    with main.database() as con:
        con.execute('''INSERT INTO games(id,initial_fen,moves,player_color,elo,title,created_at,analysis,analysis_version,source,termination)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?)''', (ident, fen, json.dumps(moves), 'w', elo, 'Partita', main.now(),
                    json.dumps({'decisions': [decision], 'moves': [decision]}), len(moves), 'maia', termination))


def play(client, g, move):
    return client.post(f"/api/games/{g['id']}/moves", json={'move': move, 'version': g['version'], 'revision': g['revision'], 'actor': 'human'}).json()


def test_a_win_thrown_away_is_replayed_and_converted(client):
    thrown_away()
    item = client.get('/api/conversions').json()['items'][0]
    assert (item['id'], item['fen'], item['drawn'], item['tries'], item['converted']) == ('convert:g1', WON, True, 0, False)
    # The level and the length are those of the game, whatever the drill settings say.
    g = client.post('/api/drills/convert:g1/start', json={'elo': 1500, 'target': 3, 'color': 'b'}).json()
    assert (g['elo'], g['playerColor'], g['fen'], g['drill']['target'], g['drill']['conversion']) == (600, 'w', WON, 0, 'active')
    assert client.get('/api/conversions').json()['items'][0]['tries'] == 0
    assert play(client, g, 'c2c7')['drill']['conversion'] == 'missed'
    g = play(client, client.post('/api/drills/convert:g1/start', json={}).json(), 'c2c8')
    assert g['drill']['complete'] and g['drill']['conversion'] == 'won'
    found = client.get('/api/conversions').json()
    assert found['converted'] == 1 and found['items'][0]['tries'] == 2 and found['items'][0]['last'] == 'won'


def test_a_win_after_an_undo_does_not_count(client):
    thrown_away()
    g = play(client, client.post('/api/drills/convert:g1/start', json={}).json(), 'c2c7')
    g = client.post(f"/api/games/{g['id']}/undo", json={'version': g['version'], 'revision': g['revision']}).json()
    assert play(client, g, 'c2c8')['drill']['conversion'] == 'assisted'
    assert client.get('/api/conversions').json()['converted'] == 0


def test_only_unwon_games_with_a_real_advantage_are_listed(client):
    thrown_away('won', moves=('c2c8',))
    thrown_away('small', best=line(cp=250))
    thrown_away('resigned', moves=('c2c3',), best=line(cp=300), termination='resign')
    thrown_away('open', moves=('c2c3',))
    assert [i['id'] for i in client.get('/api/conversions').json()['items']] == ['convert:resigned']
    assert client.post('/api/drills/convert:small/start', json={}).status_code == 404


def test_the_drill_ends_as_won_where_maia_would_resign(client, monkeypatch):
    thrown_away()
    monkeypatch.setattr(main, 'resign_rule', lambda elo: (main.RESIGN_CP, 1, 0))
    g = play(client, client.post('/api/drills/convert:g1/start', json={}).json(), 'c2d2')
    g = client.post(f"/api/games/{g['id']}/maia-move", json={'version': g['version'], 'revision': g['revision']}).json()
    assert (g['termination'], g['result'], g['drill']['complete'], g['drill']['conversion']) == ('engine_resign', '1-0', True, 'won')
    # An ordinary drill is still played on.
    plain = client.post('/api/drills/torre-re/start', json={'elo': 600, 'target': 0}).json()
    with main.database() as con:
        assert not main.bot_resigns(main.find_game(con, plain['id']), plain['moves'])

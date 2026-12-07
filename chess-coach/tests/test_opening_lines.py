import json
from datetime import datetime, timedelta

import chess

from test_coach import client
from backend import main, opening_lines


def play(client, s, uci):
    return client.post(f"/api/opening-lines/sessions/{s['id']}/move", json={'move': uci, 'version': s['version']})


def test_every_line_is_legal_starts_from_its_family_and_has_a_name():
    assert len(opening_lines.FAMILY) == 9 and len(opening_lines.LINE) == 92
    for family in opening_lines.FAMILY.values():
        for line in family['lines']:
            assert line['moves'][:len(family['rootMoves'])] == family['rootMoves'] and line['name']
    # Names come from the Lichess catalogue when the final position has one.
    assert opening_lines.LINE['italiana:fried-liver']['name'] == 'Two Knights Defense, Fried Liver Attack'
    assert opening_lines.LINE['russa:damiano']['name'] == 'Damiano Variation'
    # A line that another one extends is not an end of the review tree.
    ends = opening_lines.terminal('italiana')
    assert 'italiana:fried-liver' in ends and 'italiana:knight-attack' not in ends and 'italiana:giuoco-piano' not in ends


def test_ruy_lopez_family_names_its_lines_and_branches_after_the_closed_variation():
    lines = {l['id'].removeprefix('spagnola:'): l['name'] for l in opening_lines.FAMILY['spagnola']['lines']}
    assert lines['morphy'] == 'Morphy Defense' and lines['marshall'] == 'Marshall Attack' and lines['bird'] == 'Bird Variation'
    # Lichess gives the same name to 5...Be7 and to 9.h3: the deeper line keeps its own fallback.
    assert lines['closed'] == 'Closed' and lines['closed-main'] == 'Closed, 9.h3'
    assert len(set(lines.values())) == len(lines)
    ends = set(opening_lines.terminal('spagnola'))
    assert {'spagnola:closed-main', 'spagnola:marshall', 'spagnola:anti-marshall', 'spagnola:berlin-wall'} <= ends
    assert not ends & {'spagnola:morphy', 'spagnola:closed', 'spagnola:open', 'spagnola:berlin'}


def test_colle_zukertort_family_names_its_lines_and_ends_after_the_knight_reaches_e5():
    # Every line reaches at least White's 12th move: shorter lines leave too little to drill.
    assert all(len(l['moves']) >= 23 for l in opening_lines.FAMILY['zukertort']['lines'] if l['id'] in opening_lines.terminal('zukertort'))
    lines = {l['id'].removeprefix('zukertort:'): l['name'] for l in opening_lines.FAMILY['zukertort']['lines']}
    assert lines['nbd2'] == 'Zukertort Variation, 5...cxd4' and lines['anti-colle'] == 'Colle System, Anti-Colle'
    # Lichess calls 5.b3 the Rubinstein Opening: inside this family the line keeps its own name.
    assert lines['b3'] == 'Colle-Zukertort, 5.b3' and len(set(lines.values())) == len(lines)
    ends = set(opening_lines.terminal('zukertort'))
    assert {'zukertort:main-qe7', 'zukertort:symmetrical', 'zukertort:grunfeld'} <= ends
    assert not ends & {'zukertort:b3', 'zukertort:anti-colle'} and len(ends) == 10


def test_catalog_counts_the_games_that_reached_each_line(client):
    moves = [m.uci() for m in _sans('e4 e5 Nf3 Nf6 Nxe5 Nxe4 Qe2')]
    with main.database() as con:
        con.execute("INSERT INTO games(id,initial_fen,moves,player_color,elo,title,created_at,source) VALUES(?,?,?,?,?,?,?,?)",
                    ('g1', chess.STARTING_FEN, json.dumps(moves), 'w', 1500, 'Petroff', main.now(), 'maia'))
    families = {f['id']: f for f in client.get('/api/opening-lines?color=w').json()}
    lines = {l['id']: l for l in families['russa']['lines']}
    assert families['russa']['games'] == 1 and lines['russa:damiano']['met'] == 1 and lines['russa:stafford']['met'] == 0
    assert families['italiana']['games'] == 0
    assert all(l['met'] == 0 for l in client.get('/api/opening-lines?color=b').json()[2]['lines'])


def _sans(text):
    board, out = chess.Board(), []
    for san in text.split():
        out.append(board.push_san(san))
    return out


def test_review_rejects_moves_out_of_book_shows_the_book_and_schedules_the_line(client):
    s = client.post('/api/opening-lines/sessions', json={'family': 'italiana', 'color': 'w', 'lines': ['italiana:hungarian']}).json()
    assert s['status'] == 'active' and s['turn'] == 'w' and s['moves'] == []
    wrong = play(client, s, 'd2d4').json()
    assert wrong['wrong'] == {'san': 'd4', 'expected': ['e4']} and wrong['moves'] == [] and wrong['expected'] == ['e4']
    s = play(client, wrong, 'e2e4').json()
    # The opponent answers from the book at once.
    assert s['sans'] == ['e4', 'e5'] and s['reply'] == 'e7e5' and s['expected'] is None
    assert play(client, {**s, 'version': 0}, 'g1f3').status_code == 409
    s = play(client, s, 'g1f3').json()
    s = play(client, s, 'f1c4').json()
    assert s['status'] == 'complete' and s['sans'][-1] == 'Be7' and s['line']['id'] == 'italiana:hungarian'
    assert s['errors'] == [{'ply': 0, 'played': ['d4'], 'expected': ['e4']}]
    # An error resets the line: it comes back in four hours, and the plan lists it.
    assert s['review']['streak'] == 0 and s['independent']
    with main.database() as con:
        rows = opening_lines.plan_rows(con)
    assert [(r['kind'], r['id'], r['stage']) for r in rows] == [('line', 'italiana:hungarian:w', 0)]
    assert play(client, s, 'e1g1').status_code == 409


def test_a_clean_review_promotes_the_line_and_an_early_repetition_is_practice(client):
    def clean():
        s = client.post('/api/opening-lines/sessions', json={'family': 'italiana', 'color': 'w', 'lines': ['italiana:hungarian']}).json()
        for uci in ('e2e4', 'g1f3', 'f1c4'):
            s = play(client, s, uci).json()
        return s
    first = clean()
    assert first['errors'] == [] and first['review']['streak'] == 1 and first['independent']
    second = clean()
    assert not second['independent'] and second['review']['streak'] == 1
    with main.database() as con:
        con.execute("UPDATE opening_line_reviews SET due_at=?", ((datetime.fromisoformat(main.now()) - timedelta(hours=1)).isoformat(),))
    assert clean()['review']['streak'] == 2
    assert client.get('/api/training-plan').status_code == 200


def test_as_black_the_opponent_opens_and_a_hint_counts_as_help(client):
    s = client.post('/api/opening-lines/sessions', json={'target': 'caro-kann:panov', 'color': 'b'}).json()
    assert s['family'] == 'caro-kann' and s['sans'] == ['e4'] and s['target'] == 'Panov Attack'
    s = client.post(f"/api/opening-lines/sessions/{s['id']}/hint", json={'version': s['version']}).json()
    assert s['expected'] == ['c6'] and s['hints'] == 1
    # The target steers the opponent: 2.d4 d5 3.exd5 cxd5 4.c4.
    for uci in ('c7c6', 'd7d5', 'c6d5'):
        s = play(client, s, uci).json()
    assert s['status'] == 'complete' and s['line']['name'] == 'Panov Attack' and s['review']['streak'] == 0


def test_ruy_lopez_review_as_black_reaches_the_berlin_wall_and_its_drill_starts_after_the_marshall(client):
    moves = [m.uci() for m in _sans('e4 e5 Nf3 Nc6 Bb5 Nf6 O-O Nxe4 d4 Nd6 Bxc6 dxc6 dxe5 Nf5 Qxd8+ Kxd8 Nc3')]
    with main.database() as con:
        con.execute("INSERT INTO games(id,initial_fen,moves,player_color,elo,title,created_at,source) VALUES(?,?,?,?,?,?,?,?)",
                    ('g-berlin', chess.STARTING_FEN, json.dumps(moves), 'b', 1500, 'Berlino', main.now(), 'maia'))
    family = next(f for f in client.get('/api/opening-lines?color=b').json() if f['id'] == 'spagnola')
    lines = {l['id']: l for l in family['lines']}
    assert family['games'] == 1 and lines['spagnola:berlin-wall']['met'] == 1 and lines['spagnola:marshall']['met'] == 0
    s = client.post('/api/opening-lines/sessions', json={'target': 'spagnola:berlin-wall', 'color': 'b'}).json()
    assert s['family'] == 'spagnola' and s['familyName'] == 'Partita spagnola' and s['sans'] == ['e4']
    for uci in ('e7e5', 'b8c6', 'g8f6', 'f6e4', 'e4d6', 'd7c6', 'd6f5', 'e8d8'):
        s = play(client, s, uci).json()
    assert s['status'] == 'complete' and s['errors'] == [] and s['line']['name'] == 'Berlin Defense, Berlin Wall'
    assert s['review']['streak'] == 1
    g = client.post('/api/drills/line:spagnola:marshall/start', json={'color': 'b', 'target': 3}).json()
    assert g['drill']['startPly'] == 16 and g['title'].startswith('Partita spagnola: Marshall Attack')


def test_colle_zukertort_review_as_white_reaches_ne5_and_its_drill_starts_there(client):
    s = client.post('/api/opening-lines/sessions', json={'target': 'zukertort:main-qe7', 'color': 'w'}).json()
    assert s['family'] == 'zukertort' and s['familyName'] == 'Colle-Zukertort' and s['moves'] == []
    for uci in ('d2d4', 'g1f3', 'e2e3', 'f1d3', 'b2b3', 'e1g1', 'c1b2', 'b1d2', 'f3e5', 'e3d4', 'b2a3', 'c2c3'):
        s = play(client, s, uci).json()
    assert s['status'] == 'complete' and s['errors'] == [] and s['line']['name'] == 'Colle-Zukertort, 8...Qe7 9.Ne5'
    g = client.post('/api/drills/line:zukertort:main-qe7/start', json={'color': 'w', 'target': 3}).json()
    assert g['drill']['startPly'] == 23 and g['title'].startswith('Colle-Zukertort: Colle-Zukertort, 8...Qe7 9.Ne5')


def test_colle_zukertort_plan_and_line_idea_reach_the_catalogue_the_review_and_the_drill(client):
    families = {f['id']: f for f in client.get('/api/opening-lines?color=w').json()}
    plan = families['zukertort']['plan']
    assert len(plan) == 5 and plan[0].startswith('Schema:') and families['italiana']['plan'] == []
    ideas = {l['id']: l['idea'] for l in families['zukertort']['lines']}
    # Every line the review can end on has its own idea; the lines it only passes through need none.
    assert all(ideas[i] for i in opening_lines.terminal('zukertort')) and ideas['zukertort:b3'] is None
    s = client.post('/api/opening-lines/sessions', json={'target': 'zukertort:grunfeld', 'color': 'b'}).json()
    assert s['plan'] == plan and s['idea'].startswith('Contro …g6 e …Ag7')
    g = client.post('/api/drills/line:zukertort:symmetrical/start', json={'color': 'w', 'target': 3}).json()
    assert g['drill']['plan'] == plan and '10.a3 (+0,05)' in g['drill']['idea']
    g = client.post('/api/drills/line:russa:damiano-qe2/start', json={'color': 'w', 'target': 3}).json()
    assert g['drill']['plan'] == [] and g['drill']['idea'] is None


def test_a_drill_starts_against_maia_from_the_end_of_a_line(client):
    g = client.post('/api/drills/line:russa:damiano-qe2/start', json={'color': 'w', 'target': 3}).json()
    assert g['drill']['startPly'] == 11 and g['title'].startswith('Difesa russa (Petroff): Damiano Variation, 4.Qe2')
    assert client.post('/api/drills/line:russa:nope/start', json={}).status_code == 404


def _decide(client, g):
    """Play the first legal move for whoever is to move, as the player or as Maia."""
    actor = 'human' if g['turn'] == g['playerColor'] else 'maia'
    return client.post(f"/api/games/{g['id']}/moves", json={'move': g['legalMoves'][0], 'version': g['version'], 'actor': actor}).json()


def test_a_drill_defaults_to_ten_moves_and_reaching_the_target_starts_the_review(client):
    g = client.post('/api/drills/line:italiana:giuoco-piano/start', json={}).json()
    assert g['drill']['target'] == 10 and g['drill']['templateId'] == 'line:italiana:giuoco-piano'
    g = client.post('/api/drills/line:italiana:giuoco-piano/start', json={'target': 3}).json()
    while not g['drill']['complete']:
        g = _decide(client, g)
    # Stockfish starts on its own once the last decision is played.
    assert g['analysisJobId']
    assert client.post(f"/api/drills/line:italiana:giuoco-piano/start", json={'target': 21}).status_code == 422


def test_a_drill_can_be_extended_without_limit_and_ended_when_the_player_chooses(client):
    g = client.post('/api/drills/line:russa:damiano-qe2/start', json={'target': 3}).json()
    while not g['drill']['complete']:
        g = _decide(client, g)
    target = lambda t: client.post(f"/api/games/{g['id']}/drill/target", json={'version': g['version'], 'revision': g['revision'], 'target': t})
    assert target(2).status_code == 422
    g = target(0).json()
    assert not g['drill']['complete'] and g['drill']['target'] == 0
    for _ in range(4):
        g = _decide(client, g)
    assert g['drill']['decisions'] == 5 and not g['drill']['complete']
    if g['turn'] != g['playerColor']:
        g = _decide(client, g)
    g = target(g['drill']['decisions']).json()
    assert g['drill']['complete'] and g['analysisJobId']
    assert client.post(f"/api/games/{g['id']}/drill/target", json={'version': 0, 'revision': g['revision'], 'target': 0}).status_code == 409

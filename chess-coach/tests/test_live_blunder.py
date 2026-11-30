from backend import live_eval
from test_coach import client  # noqa: F401
from test_resign import move


def play(client, ucis):
    g = client.post('/api/games', json={'color': 'w'}).json()
    for i, uci in enumerate(ucis):
        g = move(client, g, uci, 'human' if i % 2 == 0 else 'maia')
    return g


def test_a_hanging_queen_is_a_blunder_with_reason_and_both_lines(client):
    # 1. e4 e5 2. Qh5 Nc6 3. Qxe5+?? Nxe5: the queen is lost.
    g = play(client, ['e2e4', 'e7e5', 'd1h5', 'b8c6', 'h5e5', 'c6e5'])
    data = client.get(f"/api/games/{g['id']}/blunder?ply=4").json()
    assert data['blunder'] and data['loss'] >= live_eval.BLUNDER_CP and data['san'] == 'Qxe5+'
    explanation = data['explanation']
    assert explanation['line'][:2] == ['h5e5', 'c6e5'] and explanation['bestLine'] and explanation['bestLine'][0] != 'h5e5'
    assert explanation['text'] and data['before'] and data['after'].startswith('−')


def test_a_sound_move_is_not_a_blunder_and_only_the_players_moves_are_checked(client):
    g = play(client, ['e2e4', 'e7e5'])
    data = client.get(f"/api/games/{g['id']}/blunder?ply=0").json()
    assert not data['blunder'] and 'explanation' not in data
    assert client.get(f"/api/games/{g['id']}/blunder?ply=1").status_code == 422
    assert client.get(f"/api/games/{g['id']}/blunder?ply=2").status_code == 404


def test_the_check_reuses_the_evaluation_bar_search(client, monkeypatch):
    g = play(client, ['e2e4', 'e7e5'])
    live_eval.quick.cache_clear(); live_eval.check.cache_clear()
    for ply in (0, 1):
        assert client.get(f"/api/games/{g['id']}/evaluation?ply={ply}").status_code == 200
    calls = []
    monkeypatch.setattr(live_eval.evaluator, 'evaluate', lambda *a, **k: calls.append(a))
    assert not client.get(f"/api/games/{g['id']}/blunder?ply=0").json()['blunder']
    assert calls == []


def undo(client, g):
    r = client.post(f"/api/games/{g['id']}/undo", json={'version': g['version'], 'revision': g['revision']})
    assert r.status_code == 200, r.text
    return r.json()


def test_looking_is_free_but_undoing_a_seen_blunder_makes_the_new_try_assisted(client):
    g = play(client, ['e2e4', 'e7e5', 'd1h5', 'b8c6', 'h5e5', 'c6e5'])
    seen = f"/api/games/{g['id']}/blunder/seen"
    assert client.post(seen, json={'ply': 0, 'revision': g['revision']}).status_code == 409  # not a blunder
    assert client.post(seen, json={'ply': 4, 'revision': g['revision']}).json()['seen'] == [4]
    # Looking alone leaves the game untouched; the next move is not assisted.
    later = move(client, g, 'g1f3', 'human')
    assert later['assistedPlies'] == []
    later = move(client, later, 'e5f3', 'maia')
    # Undoing the later move goes back to ply 6: not the seen blunder, still free.
    back = undo(client, later)
    assert back['version'] == 6 and back['assistedPlies'] == []
    # Undoing the blunder itself: the move played again at ply 4 is assisted, the mark is spent.
    back = undo(client, back)
    assert back['version'] == 4 and back['assistedPlies'] == [4]
    again = move(client, back, 'f1c4', 'human')
    assert again['assistedPlies'] == [4]
    assert client.post(seen, json={'ply': 4, 'revision': g['revision']}).status_code == 409  # old revision


def test_undoing_an_unseen_blunder_is_not_assisted(client):
    g = play(client, ['e2e4', 'e7e5', 'd1h5', 'b8c6', 'h5e5', 'c6e5'])
    assert undo(client, g)['assistedPlies'] == []

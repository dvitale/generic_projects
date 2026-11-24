import json
from datetime import datetime, timedelta, timezone
import chess
import pytest
from backend import main, prevention, problems
from test_coach import client, wait_analysis

FEN='r6k/8/5KQ1/8/8/8/8/8 w - - 0 1'


def seed(client, black=False):
    board=chess.Board(FEN)
    if black:board=board.mirror()
    game=client.post('/api/games',json={'fen':board.fen(),'color':'b' if black else 'w'}).json()
    move='g3g1' if black else 'g6g8'
    r=client.post(f"/api/games/{game['id']}/moves",json={'move':move,'version':0,'revision':0,'actor':'human'})
    assert r.status_code==200
    wait_analysis(client,game['id'])
    catalog=client.get('/api/prevention').json()
    assert len(catalog['positions'])==1,catalog
    p=catalog['positions'][0]
    return game,p


def session(client,p):
    r=client.post(f"/api/prevention/{p['id']}/sessions")
    assert r.status_code==200,r.text
    assert not r.json().get('excluded'),r.text
    return r.json()


def attempt(client,p,s,move):
    return client.post(f"/api/prevention/{p['id']}/attempts",json={'session_id':s['id'],'version':s['version'],'move':move})


@pytest.mark.parametrize('black',[False,True])
def test_accepts_non_best_non_losing_move_for_both_colors_and_does_not_change_game(client,black):
    game,p=seed(client,black)
    assert p['turn']==('b' if black else 'w')
    assert not {'original_move','best','verification'} & p.keys()
    s=session(client,p)
    assert session(client,p)['id']==s['id']
    move='g3h4' if black else 'g6h5'
    result=attempt(client,p,s,move)
    assert result.status_code==200,result.text
    result=result.json()
    assert result['success'] and result['closed'] and result['firstTry']
    assert result['example']['pv'][0]!=move # A mate in one exists; this move is still accepted.
    assert result['original']['san'] in {'Qg8+','Qg1+'}
    assert attempt(client,p,s,move).status_code==409
    assert client.get('/api/prevention').json()['stats']=={'firstAttempts':1,'firstSuccesses':1}
    assert client.get('/api/games/'+game['id']).json()['moves']==['g3g1' if black else 'g6g8']


def test_retry_illegal_reveal_and_practice_do_not_inflate_independent_success(client):
    _,p=seed(client);s=session(client,p)
    assert attempt(client,p,s,'g6h5').json()['success']
    s=session(client,p)
    # Make a valid-looking but illegal king move; no attempt should be recorded.
    before=client.get('/api/prevention').json()['stats']
    assert attempt(client,p,s,'f6f8').status_code==422
    assert client.get('/api/prevention').json()['stats']==before
    wrong=attempt(client,p,s,'g6g8').json()
    assert not wrong['success'] and not wrong['closed'] and wrong['original'] is None and wrong['example'] is None
    assert 'stessa mossa della partita' in wrong['message']
    assert attempt(client,p,s,'g6g7').status_code==409
    s['version']=wrong['version']
    good=attempt(client,p,s,'g6g7').json()
    assert good['success'] and not good['firstTry']
    prior=client.get('/api/prevention').json()['stats']
    s=session(client,p)
    assert s['exposure']=='practice'
    result=client.post(f"/api/prevention/{p['id']}/reveal",json={'session_id':s['id'],'version':s['version']}).json()
    assert result['closed'] and result['assisted'] and not result['success']
    assert client.get('/api/prevention').json()['stats']==prior


def test_first_failure_then_success_remains_failed_first_attempt(client):
    _,p=seed(client);s=session(client,p)
    wrong=attempt(client,p,s,'g6g8').json();s['version']=wrong['version']
    assert attempt(client,p,s,'g6g7').json()['success']
    assert client.get('/api/prevention').json()['stats']=={'firstAttempts':1,'firstSuccesses':0}
    assert client.get('/api/prevention').json()['positions'][0]['streak']==0


def test_selection_filters_lost_positions_and_measures_blunders_in_expected_score():
    v=lambda cp,mate=None:{'cp':cp,'mate':mate}
    assert prevention.eligible(v(20),v(-300))
    assert not prevention.eligible(v(-400),v(-900))  # Already lost before the move.
    # 20 points of expected score, not pawns: +0.50 to -1.80 is a blunder, +8 to +7 is not, a win thrown to a draw is.
    assert prevention.eligible(v(50),v(-180)) and not prevention.eligible(v(50),v(-150))
    assert not prevention.eligible(v(800),v(700)) and prevention.eligible(v(800),v(0))
    assert not prevention.eligible(v(100000,1),v(700))
    assert prevention.eligible(v(0),v(-100000,-2))
    assert prevention.safe(v(-100)) and not prevention.safe(v(-101))
    assert prevention.safe(v(100000,5)) and not prevention.safe(v(-100000,-10))


def test_backfill_is_idempotent_and_undo_keeps_original_position(client):
    game,p=seed(client)
    main.init_db();main.init_db()
    assert len(client.get('/api/prevention').json()['positions'])==1
    r=client.post(f"/api/games/{game['id']}/undo",json={'version':1,'revision':0})
    assert r.status_code==200,r.text
    current=client.get('/api/prevention').json()['positions'][0]
    assert current['id']==p['id'] and current['fen']==p['fen'] and current['gameId']!=game['id']
    assert session(client,current)['version']==0


def test_deep_verification_can_exclude_false_candidates(client,monkeypatch):
    _,p=seed(client)
    monkeypatch.setattr(prevention.evaluator,'compare',lambda *a,**k:({'cp':0,'mate':None},{'cp':0,'mate':None},0))
    response=client.post(f"/api/prevention/{p['id']}/sessions").json()
    assert response['excluded']
    assert client.get('/api/prevention').json()['positions']==[]
    assert client.post(f"/api/prevention/{p['id']}/sessions").status_code==409


def test_catalog_uses_all_personal_decisions_not_just_three_critical_moments(client):
    g=client.post('/api/games',json={}).json()
    moves=['e2e4','e7e5','g1f3','b8c6','f1b5','a7a6','b5a4','g8f6','d2d3']
    board=chess.Board();decisions=[]
    for ply,uci in enumerate(moves):
        decisions.append({'ply':ply,'fen':board.fen(),'played':uci,'best':{'cp':0,'mate':None},'actual':{'cp':-400,'mate':None}})
        board.push_uci(uci)
    with main.database() as con:
        row=dict(main.find_game(con,g['id']));row['moves']=json.dumps(moves)
        prevention.seed_game(con,row,{'decisions':decisions,'critical':decisions[:3]},main.now())
    positions=client.get('/api/prevention').json()['positions']
    assert sorted(p['ply'] for p in positions)==[0,2,4,6,8]
    assert all(p['turn']=='w' for p in positions)


def test_due_positions_rotate_so_the_same_ones_do_not_always_come_first(client):
    _, p = seed(client)
    session(client, p)  # Verifies the position and marks it as shown.
    with main.database() as con:
        for ply, ident in enumerate(('a', 'b'), start=1):
            con.execute('''INSERT INTO prevention_positions(id,game_id,ply,initial_fen,history,original_move,due_at,verification)
                SELECT ?,game_id,?,initial_fen,history,original_move,'2000-01-01T00:00:00+00:00',verification
                FROM prevention_positions WHERE id=?''', (ident, ply, p['id']))
    order = lambda: [x['id'] for x in client.get('/api/prevention').json()['positions']]
    assert order() == ['a', 'b', p['id']]
    session(client, {'id': 'a'})
    assert order() == ['b', p['id'], 'a']


def test_practice_after_closing_checks_moves_without_recording(client):
    _,p=seed(client)
    s=session(client,p)
    body=lambda move:{'session_id':s['id'],'move':move}
    assert client.post(f"/api/prevention/{p['id']}/practice",json=body('g6h5')).status_code==409
    assert attempt(client,p,s,'g6h5').json()['closed']
    before=client.get('/api/prevention').json()['stats']
    bad=client.post(f"/api/prevention/{p['id']}/practice",json=body('g6g8')).json()
    good=client.post(f"/api/prevention/{p['id']}/practice",json=body('g6h5')).json()
    assert (bad['success'],bad['san'],good['success'])==(False,'Qg8+',True)
    assert client.get('/api/prevention').json()['stats']==before
    with main.database() as con:
        assert con.execute('SELECT count(*) FROM prevention_attempts WHERE session_id=?',(s['id'],)).fetchone()[0]==1


def test_any_move_that_avoids_the_game_blunder_is_accepted():
    from backend.prevention import accepted
    e = lambda cp=None, mate=None: {'cp': cp if mate is None else (100000 - mate if mate > 0 else -100000 - mate), 'mate': mate}
    # Avoiding the blunder is enough: near equality a move that loses 2.00 is still accepted, 2.50 is not.
    assert accepted(e(0), e(-200)) and not accepted(e(0), e(-250))
    assert accepted(e(-80), e(-270)) and not accepted(e(-80), e(-360))
    # With a large lead a few pawns matter little; throwing the win away does.
    assert accepted(e(900), e(500)) and not accepted(e(300), e(-90))
    # The game move itself is never accepted, whatever a deeper search now says.
    assert not accepted(e(-80), e(-90), original=True)
    # A mate against is never accepted; giving up a mate is judged by the expected score of what remains.
    assert not accepted(e(-50), e(mate=-5))
    assert not accepted(e(mate=3), e(-20)) and accepted(e(mate=3), e(400))


def line(*moves):
    return {'cp': -900, 'mate': None, 'pv': list(moves)}


def test_elementary_refutations_lose_material_or_mate_within_four_plies():
    hanging = chess.Board(FEN)
    assert prevention.elementary(hanging, line('g6g8', 'a8g8'))
    assert prevention.elementary(hanging, {'cp': -100000, 'mate': -1, 'pv': []})
    # An even exchange is not a loss: the recapture inside the window restores the balance.
    trade = chess.Board('4k3/8/4p3/3q4/8/8/3Q4/4K3 w - - 0 1')
    assert not prevention.elementary(trade, line('d2d5', 'e6d5'))
    # The loss must be concrete inside the window: a queen lost on the sixth ply is calculation, not a glance.
    slow = chess.Board('4k3/8/8/8/8/8/1q6/Q3K3 w - - 0 1')
    assert not prevention.elementary(slow, line('e1f1', 'e8e7', 'f1g1', 'e7e6', 'g1h1', 'b2a1'))


def test_reach_separates_lapses_from_typical_and_complex_errors(monkeypatch):
    board = chess.Board(FEN)
    def fake(blunder, reply):
        return lambda requests: [{'moves': [{'uci': 'g6g8', 'probability': blunder}]}, {'moves': [{'uci': 'a8g8', 'probability': reply}]}]
    cases = [((0.30, 0.9), line('g6g8', 'a8g8'), 'typical'), ((0.01, 0.9), line('g6g8', 'a8g8'), 'lapse'),
             ((0.01, 0.05), line('g6g8', 'a8g8'), 'lapse')]
    for (blunder, reply), actual, status in cases:
        monkeypatch.setattr(prevention.maia, 'predict_many', fake(blunder, reply))
        assert prevention.assess_reach([(board, 'g6g8', actual, 1500)])[0]['status'] == status
    # A refutation that is neither short nor likely for the opponent asks for calculation: it belongs to Puzzle.
    monkeypatch.setattr(prevention, 'elementary', lambda *a: False)
    monkeypatch.setattr(prevention.maia, 'predict_many', fake(0.01, 0.05))
    verdict = prevention.assess_reach([(board, 'g6g8', line('g6g8', 'a8g8'), 1500)])[0]
    assert verdict['status'] == 'complex' and verdict['reply'] == 'a8g8' and verdict['level'] == 1500
    monkeypatch.setattr(prevention.maia, 'predict_many', fake(0.01, 0.20))
    assert prevention.assess_reach([(board, 'g6g8', line('g6g8', 'a8g8'), 1500)])[0]['status'] == 'lapse'
    # Without the engine line there is no evidence, and without Maia no verdict: the position stays as before.
    assert prevention.assess_reach([(board, 'g6g8', {'cp': -900, 'mate': None, 'pv': []}, 1500)]) == [None]
    monkeypatch.setattr(prevention.maia, 'available', lambda: False)
    assert prevention.assess_reach([(board, 'g6g8', line('g6g8', 'a8g8'), 1500)]) == [None]


@pytest.mark.skipif(not prevention.maia.available(), reason='modello Maia o onnxruntime assenti')
def test_real_maia_marks_the_hanging_queen_as_a_lapse_and_the_catalog_hides_other_verdicts(client):
    _, p = seed(client)
    with main.database() as con:
        reach = json.loads(con.execute('SELECT reach FROM prevention_positions WHERE id=?', (p['id'],)).fetchone()[0])
    assert reach['status'] == 'lapse' and reach['elementary'] and reach['blunderProbability'] < 0.25 and reach['level'] == problems.START_RATING  # the player's rating, not the bot's
    catalog = client.get('/api/prevention').json()
    assert catalog['reach'] | {'description': ''} == {'lapse': 1, 'typical': 0, 'complex': 0, 'pending': 0, 'inPuzzles': 0, 'available': True, 'description': ''}
    with main.database() as con:
        con.execute("UPDATE prevention_positions SET reach_status='typical' WHERE id=?", (p['id'],))
    catalog = client.get('/api/prevention').json()
    assert catalog['positions'] == [] and catalog['reach']['typical'] == 1
    # Positions indexed before the rule (or by an older version) are judged again by the backfill.
    with main.database() as con:
        con.execute('UPDATE prevention_positions SET reach=NULL,reach_status=NULL WHERE id=?', (p['id'],))
    assert client.get('/api/prevention').json()['reach']['pending'] == 1
    prevention.backfill_reach(main.database, main.load_analysis)
    assert [x['id'] for x in client.get('/api/prevention').json()['positions']] == [p['id']]


def test_positions_left_to_puzzle_leave_the_training_plan_and_the_game_pack(client):
    game, p = seed(client)
    plan = lambda: json.dumps(client.get('/api/training-plan').json())
    assert p['id'] in plan()
    with main.database() as con:
        con.execute("UPDATE prevention_positions SET reach_status='complex' WHERE id=?", (p['id'],))
        listed = con.execute('SELECT count(*) FROM prevention_positions WHERE ' + prevention.training_schedule.PREVENTION_LISTED.format('prevention_positions.'))
        assert listed.fetchone()[0] == 0
    assert p['id'] not in plan()
    pack = client.get(f"/api/study/games/{game['id']}/pack")
    assert pack.status_code != 200 or p['id'] not in pack.text


def test_a_position_that_is_a_puzzle_in_rotation_is_trained_there_only(client):
    game,p=seed(client)
    # The blunder is a puzzle too: once started there, the position leaves the prevention until the puzzle is learnt.
    with main.database() as con:
        ex=con.execute('SELECT id FROM exercises WHERE game_id=?',(game['id'],)).fetchone()[0]
        con.execute("INSERT INTO attempts(exercise_id,move,success,assisted,created_at) VALUES(?,'g6g8',0,0,?)",(ex,main.now()))
    catalog=client.get('/api/prevention').json()
    assert catalog['positions']==[] and catalog['reach']['inPuzzles']==1
    assert p['id'] not in json.dumps(client.get('/api/training-plan').json())
    with main.database() as con:
        con.execute("UPDATE exercises SET retired='mastered' WHERE id=?",(ex,))
    assert [x['id'] for x in client.get('/api/prevention').json()['positions']]==[p['id']]


def test_the_blunder_of_the_game_played_again_is_a_habit_and_comes_back_within_a_day(client):
    _,p=seed(client)
    s=session(client,p)
    first=attempt(client,p,s,'g6g8').json()
    assert first['habit'] is None and 'stessa mossa della partita' in first['message']
    client.post(f"/api/prevention/{p['id']}/reveal",json={'session_id':s['id'],'version':first['version']})
    s=session(client,p)
    again=attempt(client,p,s,'g6g8').json()
    assert again['habit']['sessions']==1 and 'abitudine' in again['message']
    client.post(f"/api/prevention/{p['id']}/reveal",json={'session_id':s['id'],'version':again['version']})
    # Solved at a later review, the position still comes back within a day while the habit is among the last sessions.
    with main.database() as con:
        con.execute("UPDATE prevention_positions SET streak=5,due_at='2000-01-01T00:00:00+00:00' WHERE id=?", (p['id'],))
        con.execute("DELETE FROM training_memory WHERE kind='prevention'")
    s=session(client,p)
    assert s['exposure']=='review'
    good=attempt(client,p,s,'g6h5').json()
    assert good['success'] and good['scheduled']
    with main.database() as con:
        row=con.execute('SELECT streak,due_at FROM prevention_positions WHERE id=?',(p['id'],)).fetchone()
    assert row['streak']==prevention.HABIT_STAGE
    assert datetime.fromisoformat(row['due_at'])-datetime.now(timezone.utc)<=timedelta(hours=24)


def test_positions_are_prepared_ahead_so_opening_them_searches_nothing(client,monkeypatch):
    _,p=seed(client)
    with main.database() as con:
        assert prevention.unprepared(con)==[p['id']]
    assert prevention.prepare_next(main.database,main.reconstruct)==p['id']
    with main.database() as con:
        assert prevention.unprepared(con)==[]
        row=con.execute('SELECT verification,scope FROM prevention_positions WHERE id=?',(p['id'],)).fetchone()
    assert json.loads(row[0])['ruleVersion']==prevention.RULE_VERSION and json.loads(row[1])['total']>0
    assert prevention.prepare_next(main.database,main.reconstruct) is None
    def no_search(*a,**k):raise AssertionError('opening a prepared position searched again')
    monkeypatch.setattr(prevention.evaluator,'compare',no_search)
    monkeypatch.setattr(prevention.evaluator,'rank',no_search)
    assert session(client,p)['scope']['total']>0
    # A newer survey version makes it pending again.
    monkeypatch.setattr(prevention.prevention_scope,'VERSION',prevention.prevention_scope.VERSION+1)
    with main.database() as con:
        assert prevention.unprepared(con)==[p['id']]


def test_background_preparation_excludes_false_candidates_and_skips_failures(client,monkeypatch):
    _,p=seed(client)
    monkeypatch.setattr(prevention,'failed',set())
    monkeypatch.setattr(prevention.evaluator,'compare',lambda *a,**k:(_ for _ in ()).throw(RuntimeError('engine gone')))
    assert prevention.prepare_next(main.database,main.reconstruct)==p['id']
    assert prevention.prepare_next(main.database,main.reconstruct) is None
    monkeypatch.setattr(prevention,'failed',set())
    monkeypatch.setattr(prevention.evaluator,'compare',lambda *a,**k:({'cp':0,'mate':None},{'cp':0,'mate':None},0))
    assert prevention.prepare_next(main.database,main.reconstruct)==p['id']
    assert client.get('/api/prevention').json()['positions']==[]


def test_the_background_loop_waits_until_the_app_is_idle(client,monkeypatch):
    import threading,time
    done=[]
    monkeypatch.setattr(prevention,'prepare_next',lambda *a:done.append(1) or None)
    stop=threading.Event()
    prevention.touch()
    loop=threading.Thread(target=prevention.prepare_pending,args=(main.database,main.reconstruct,stop),kwargs={'idle':0.3,'poll':0.05})
    loop.start()
    time.sleep(0.15);busy=len(done)
    client.get('/api/prevention')
    time.sleep(0.15);still=len(done)
    time.sleep(0.5);stop.set();loop.join(2)
    assert busy==0 and still==0 and done


def test_a_position_has_a_code_like_puzzles_and_opens_from_it(client):
    game,p=seed(client)
    number=client.get(f"/api/games/{game['id']}").json()['number']
    assert p['code']==f"{number}-1B"
    for text in (f"#{number}-1B",f"BLUNDER #{number}-1b",f"{number}-1W"):
        r=client.get('/api/prevention/code/'+text.replace('#','%23'))
        assert r.status_code==200 and r.json()['id']==p['id'],(text,r.text)
    assert client.get(f'/api/prevention/code/%23{number}-2B').status_code==404
    assert client.get('/api/prevention/code/abc').status_code==422

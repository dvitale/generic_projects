import chess
from backend import prevention, prevention_scope
from test_prevention import seed, session, attempt
from test_coach import client

# Game #88, move 13: of 32 legal moves only a few hold, the ones that gain a tempo (g4 hits the bishop, b4 the queen).
FEN88='r3kb1N/pp4pp/3p1n2/2q1p2b/3n4/2NP1P2/PPPB2PP/R2QK2R w KQq - 1 13'


def test_the_survey_counts_the_few_holding_moves_and_names_the_threat_of_a_pass():
    scope=prevention.scope_of(chess.Board(FEN88),'e1g1')
    assert scope['total']==32 and 'g2g4' in scope['safeMoves'] and 'e1g1' not in scope['safeMoves']
    assert 1<=scope['safe']<=prevention_scope.NARROW
    assert scope['message'].startswith('Qui reggono solo') and 'su 32' in scope['message'] and 'il Nero' in scope['message']
    assert 'il Nero giocherebbe …O-O-O' in scope['threat']
    assert 'attacca l’alfiere in h5' in scope['ways']


def test_ways_and_threats_are_told_without_naming_the_move():
    board=chess.Board(FEN88)
    assert prevention_scope.way(board,chess.Move.from_uci('g2g4'))==('attacca l’alfiere in h5',True)
    assert prevention_scope.way(board,chess.Move.from_uci('b2b4'))==('attacca la donna in c5',True)
    assert prevention_scope.way(board,chess.Move.from_uci('h2h3'))==('è tranquilla',False)
    passed=board.copy(stack=False);passed.turn=chess.BLACK
    assert prevention_scope.describe(passed,chess.Move.from_uci('d4f3'))=='il cavallo in d4 cattura il pedone in f3, con scacco'


def test_the_warning_comes_at_once_the_threat_after_two_failures_and_the_ways_after_three(client,monkeypatch):
    fake={'version':prevention_scope.VERSION,'total':20,'safe':2,'safeMoves':['g6h5','g6g7'],'message':'Qui reggono solo 2 mosse su 20.',
          'threat':'Se il Bianco passasse…','ways':'Fra le mosse che reggono…'}
    calls=[]
    monkeypatch.setattr(prevention_scope,'survey',lambda *a:calls.append(a) or fake)
    _,p=seed(client)
    s=session(client,p)
    assert s['scope']=={**s['scope'],'narrow':True,'message':'Qui reggono solo 2 mosse su 20.','threat':None,'ways':None,'failures':0}
    for n in (1,2,3):
        r=attempt(client,p,s,'g6g8').json();s['version']=r['version']
        assert r['scope']['failures']==n
        assert (r['scope']['threat'] is not None)==(n>=prevention_scope.THREAT_AFTER)
        assert (r['scope']['ways'] is not None)==(n>=prevention_scope.WAYS_AFTER)
    # Reopening the same session keeps what was already shown; the survey is stored and not run again.
    again=session(client,p)
    assert again['id']==s['id'] and again['scope']['ways']=='Fra le mosse che reggono…'
    assert len(calls)==1


def test_a_position_with_many_holding_moves_gives_no_warning(client):
    _,p=seed(client)
    scope=session(client,p)['scope']
    assert scope['safe']>prevention_scope.NARROW and not scope['narrow'] and scope['message'] is None

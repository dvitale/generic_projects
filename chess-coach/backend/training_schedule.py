"""Transparent spaced review, shared by puzzles and blunder prevention."""
import json
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import HTTPException
from pydantic import BaseModel, Field


def numbered(title, number):
    """'#12 · title': the game number named in the archive and in Review."""
    return f"#{number} · {title}" if number is not None and title else title

INTERVAL_HOURS = [4, 24, 72, 168, 336, 720, 2160, 4320]
TABLES = {'puzzle': 'exercises', 'prevention': 'prevention_positions'}
# Prevention positions offered anywhere: confirmed by Stockfish and, once Maia judged them, lapses only; none that is
# a puzzle in rotation already tried, which asks for more than avoiding the blunder: one lesson per position, with one
# rule. A puzzle still waiting for its release leaves the position here meanwhile. {0} is the qualifier of
# prevention_positions ('p.', or 'prevention_positions.' without an alias).
PREVENTION_LISTED = ("{0}enabled=1 AND ({0}reach_status IS NULL OR {0}reach_status='lapse') AND NOT EXISTS(SELECT 1 FROM "
                     "exercise_sources s JOIN exercises x ON x.id=s.exercise_id WHERE s.game_id={0}game_id AND s.ply={0}ply "
                     "AND x.retired IS NULL AND EXISTS(SELECT 1 FROM attempts a WHERE a.exercise_id=x.id))")
# Other scheduled items, as functions(con) returning plan rows; they keep their own review rules.
PROVIDERS = []
# New positions the plan of the day takes at most, and the loss (centipawns) a new puzzle needs to enter it by itself: the
# games create puzzles faster than a few a day can be solved, so the plan takes the ones that cost the most.
PLAN_NEW, PLAN_LOSS = 2, 300


def init_schema(con):
    con.executescript('''
    CREATE TABLE IF NOT EXISTS training_settings(id INTEGER PRIMARY KEY CHECK(id=1), minutes INTEGER NOT NULL,
      new_limit INTEGER NOT NULL, weekdays TEXT NOT NULL, timezone TEXT NOT NULL);
    INSERT OR IGNORE INTO training_settings(id,minutes,new_limit,weekdays,timezone) VALUES(1,15,3,'[0,1,2,3,4,5,6]','Europe/Rome');
    CREATE TABLE IF NOT EXISTS training_reviews(kind TEXT NOT NULL,target_id TEXT NOT NULL,session_id TEXT NOT NULL,
      created_at TEXT NOT NULL,success INTEGER NOT NULL,independent INTEGER NOT NULL,
      PRIMARY KEY(kind,session_id));
    CREATE TABLE IF NOT EXISTS training_memory(kind TEXT NOT NULL,target_id TEXT NOT NULL,
      review_after TEXT NOT NULL,PRIMARY KEY(kind,target_id));
    ''')
    # `minutes` stays for the databases that have it: the length of the day is a number of reviews.
    if 'reviews' not in {r[1] for r in con.execute('PRAGMA table_info(training_settings)')}:
        con.execute('ALTER TABLE training_settings ADD COLUMN reviews INTEGER NOT NULL DEFAULT 5')


def day_start(con, timestamp):
    """Midnight of the player's day (training timezone), as a UTC timestamp."""
    zone = ZoneInfo(con.execute('SELECT timezone FROM training_settings WHERE id=1').fetchone()[0])
    today = datetime.fromisoformat(timestamp).astimezone(zone).date()
    return datetime.combine(today, datetime.min.time(), zone).astimezone(timezone.utc).isoformat()


def new_puzzle_quota(con, timestamp):
    """New puzzles still to release today: the daily limit of new positions minus the puzzles first tried today.
    CHESS_COACH_NEW_PUZZLE_LIMIT overrides the setting (the test servers create many puzzles a day)."""
    override = os.environ.get('CHESS_COACH_NEW_PUZZLE_LIMIT')
    limit = int(override) if override else con.execute('SELECT new_limit FROM training_settings WHERE id=1').fetchone()[0]
    started = con.execute('''SELECT count(*) FROM (SELECT min(created_at) AS first FROM attempts GROUP BY exercise_id)
                             WHERE first>=?''', (day_start(con, timestamp),)).fetchone()[0]
    return max(0, limit - started)


# Puzzles already tried that the Puzzle list offers for review each day, the least recently shown first: a backlog (the
# puzzles back in rotation after a clarity rule, a week without training) comes back over the next days, not all at once.
REVIEW_LIMIT = 15


def review_puzzle_quota(con, timestamp):
    """Reviews still to offer today: REVIEW_LIMIT (CHESS_COACH_REVIEW_LIMIT overrides it) minus the puzzles tried
    before today and tried again today."""
    override = os.environ.get('CHESS_COACH_REVIEW_LIMIT')
    limit = int(override) if override else REVIEW_LIMIT
    start = day_start(con, timestamp)
    done = con.execute('''SELECT count(*) FROM (SELECT min(created_at) AS first, max(created_at) AS last FROM attempts
                          GROUP BY exercise_id) WHERE first<? AND last>=?''', (start, start)).fetchone()[0]
    return max(0, limit - done)


def eligible(con, kind, target_id, timestamp):
    row = con.execute('SELECT review_after FROM training_memory WHERE kind=? AND target_id=?', (kind,target_id)).fetchone()
    return not row or row['review_after'] <= timestamp


def record(con, kind, row, session, success, assisted, timestamp, cap=None, hours=None):
    """Record the first answer once. Retries never promote a review stage; cap limits the stage reached;
    hours replaces the review intervals (stubborn puzzles), still within the cap's interval."""
    first = session['guesses'] == 0
    independent = first and session['exposure'] != 'practice' and eligible(con,kind,row['id'],timestamp)
    if not first:
        return False
    inserted = con.execute('INSERT OR IGNORE INTO training_reviews VALUES(?,?,?,?,?,?)',
        (kind,row['id'],session['id'],timestamp,int(success and not assisted),int(independent)))
    if not inserted.rowcount or not independent:
        return False
    promoted = success and not assisted
    intervals = hours or INTERVAL_HOURS
    stage = min(row['streak']+1,len(intervals),cap or len(intervals)) if promoted else 0
    delay = (min(intervals[stage-1],INTERVAL_HOURS[cap-1]) if cap else intervals[stage-1]) if promoted else 4
    next_review = (datetime.fromisoformat(timestamp)+timedelta(hours=delay)).isoformat()
    # Failed exercises remain in the user's due list; only their independent retest waits.
    due = next_review if promoted else min(row['due_at'],timestamp)
    con.execute(f'UPDATE {TABLES[kind]} SET streak=?,due_at=? WHERE id=?',(stage,due,row['id']))
    con.execute('INSERT OR REPLACE INTO training_memory VALUES(?,?,?)',(kind,row['id'],next_review))
    return promoted


class Settings(BaseModel):
    reviews: int = Field(ge=1,le=30)
    newLimit: int = Field(ge=0,le=10)
    weekdays: list[int] = Field(min_length=1,max_length=7)
    timezone: str = Field(default='Europe/Rome',max_length=80)


def settings_view(row):
    return {'reviews':row['reviews'],'newLimit':row['new_limit'],'weekdays':json.loads(row['weekdays']),'timezone':row['timezone']}


def plan(con, timestamp):
    settings = settings_view(con.execute('SELECT * FROM training_settings WHERE id=1').fetchone())
    zone = ZoneInfo(settings['timezone']);current = datetime.fromisoformat(timestamp);today = current.astimezone(zone).date()
    start = datetime.combine(today,datetime.min.time(),zone).astimezone(timezone.utc).isoformat()
    end = datetime.combine(today+timedelta(days=1),datetime.min.time(),zone).astimezone(timezone.utc).isoformat()
    today_rows = con.execute('SELECT * FROM training_reviews WHERE created_at>=? AND created_at<?',(start,end)).fetchall()
    independent = [r for r in today_rows if r['independent']]
    seen_today = {(r['kind'],r['target_id']) for r in independent}
    rows=[]
    for kind,table in TABLES.items():
        where='WHERE '+PREVENTION_LISTED.format('e.') if kind=='prevention' else 'WHERE e.retired IS NULL'
        for r in con.execute(f'''SELECT e.*,g.title AS game_title,g.number AS game_number,g.pgn_headers AS headers,
          m.review_after,(SELECT count(*) FROM training_reviews v WHERE v.kind=? AND v.target_id=e.id AND v.independent=1) AS reviews
          FROM {table} e JOIN games g ON g.id=e.game_id
          LEFT JOIN training_memory m ON m.kind=? AND m.target_id=e.id {where}''',(kind,kind)):
            ready_at=max(r['due_at'],r['review_after'] or r['due_at'])
            rows.append({'kind':kind,'id':r['id'],'gameId':r['game_id'],'ply':r['ply'],
              'title':numbered(r['game_title'],r['game_number']),'theme':r['theme'] if kind=='puzzle' else 'Evita il blunder',
              'stage':r['streak'],'dueAt':r['due_at'],'readyAt':ready_at,'new':not r['reviews'] and r['streak']==0,
              'loss':r['loss'] if kind=='puzzle' else None,'hard':bool(r['hard'])})
    for provider in PROVIDERS:rows.extend(provider(con))
    # Among the new positions the errors out of reach (backend/reach.py) come last, before them the puzzles, the costliest
    # first as in the Puzzle list.
    rows.sort(key=lambda r:(r['new'],r['new'] and bool(r.get('hard')),r['new'] and r['kind']=='puzzle',-(r.get('loss') or 0) if r['new'] else 0,r['readyAt'],r['id']))
    ready=[r for r in rows if r['readyAt']<=timestamp]
    # Do not prescribe the same decision twice through puzzle and prevention.
    queue=[];positions=set();new_count=0
    total_target=settings['reviews'];new_limit=min(settings['newLimit'],PLAN_NEW)
    new_done=0
    for r in independent:
        older=con.execute('SELECT 1 FROM training_reviews WHERE kind=? AND target_id=? AND independent=1 AND created_at<?',
                          (r['kind'],r['target_id'],r['created_at'])).fetchone()
        if not older:new_done+=1
        item=next((x for x in rows if x['kind']==r['kind'] and x['id']==r['target_id']),None)
        if item:positions.add((item['gameId'],item['ply']))
    active=today.weekday() in settings['weekdays']
    slots=max(0,total_target-len(independent)) if active else 0
    # The kinds share the day: each takes at most its share of the slots, then the others' unused share, so a backlog
    # of old puzzles does not leave the blunder prevention out for weeks.
    kinds={r['kind'] for r in ready}
    share=-(-slots//max(1,len(kinds)))
    for limited in (True,False):
        for r in ready:
            identity=(r['gameId'],r['ply'])
            if len(queue)>=slots:break
            if r in queue or identity in positions or (r['kind'],r['id']) in seen_today:continue
            if limited and sum(q['kind']==r['kind'] for q in queue)>=share:continue
            # One new position of each kind before a second one, or one kind would always take them all.
            # A hard one waits for the second round: it never takes the place of one within reach.
            if limited and r['new'] and (r.get('hard') or any(q['new'] and q['kind']==r['kind'] for q in queue)):continue
            if r['new'] and new_count+new_done>=new_limit:continue
            if r['new'] and r['kind']=='puzzle' and r['loss']<PLAN_LOSS:continue
            queue.append(r);positions.add(identity);new_count+=int(r['new'])
    queue.sort(key=lambda r:(r['new'],r['readyAt'],r['id']))
    calendar=[]
    for offset in range(7):
        day=today+timedelta(days=offset)
        due=sum(datetime.fromisoformat(r['readyAt']).astimezone(zone).date()==day or
                (offset==0 and datetime.fromisoformat(r['readyAt']).astimezone(zone).date()<day) for r in rows)
        calendar.append({'date':day.isoformat(),'planned':day.weekday() in settings['weekdays'],'due':due})
    return {'settings':settings,'today':today.isoformat(),'activeDay':active,'target':total_target,
      'completed':len(independent),'successful':sum(r['success'] for r in independent),
      'practice':len(today_rows)-len(independent),'ready':len(ready),'waiting':sum(r['dueAt']<=timestamp<r['readyAt'] for r in rows),
      'queue':queue,'calendar':calendar,'nextDue':min((r['readyAt'] for r in rows if r['readyAt']>timestamp),default=None),
      'intervalHours':INTERVAL_HOURS,'total':len(rows)}


def install(app,database,now):
    @app.get('/api/training-plan')
    def get_plan():
        with database() as con:return plan(con,now())

    @app.post('/api/training-plan/settings')
    def save_settings(body:Settings):
        if any(d<0 or d>6 for d in body.weekdays) or len(set(body.weekdays))!=len(body.weekdays):
            raise HTTPException(422,'Seleziona giorni della settimana validi.')
        try:ZoneInfo(body.timezone)
        except (ZoneInfoNotFoundError,ValueError):raise HTTPException(422,'Fuso orario non valido.')
        with database() as con:
            con.execute('UPDATE training_settings SET reviews=?,new_limit=?,weekdays=?,timezone=? WHERE id=1',
                        (body.reviews,body.newLimit,json.dumps(sorted(body.weekdays)),body.timezone))
            return plan(con,now())

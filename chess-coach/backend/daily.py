"""The day in three steps: reviews, a serious game with its correction, one exercise on the recurring weakness."""
from datetime import date

from . import conversion, serious, training_schedule


SESSION = 5  # Answers that complete a day of «È sicura?» or «Cosa è cambiato?».


def focus(con, today, start, result_of):
    """«È sicura?», «Cosa è cambiato?» and «Converti il vantaggio» in turn; the first when nothing is left to convert."""
    turn = ('safety', 'pressure', 'convert')[date.fromisoformat(today).toordinal() % 3]
    if turn == 'convert':
        tried = [r for r in con.execute('''SELECT g.*,s.template_id,s.start_ply,s.target FROM drill_sessions s JOIN games g ON g.id=s.game_id
                                           WHERE g.created_at>=? AND s.template_id LIKE ?''', (start, conversion.PREFIX + '%'))]
        done = any(conversion.outcome(r, r, result_of(r)) != 'active' for r in tried)
        if tried or any(not i['converted'] for i in conversion.catalog(con, result_of)['items']):
            return {'id': 'convert', 'done': int(done), 'target': 1, 'complete': done}
        turn = 'safety'
    count = con.execute(f'SELECT count(*) FROM {turn}_checks WHERE answered_at>=?', (start,)).fetchone()[0]
    return {'id': turn, 'done': min(count, SESSION), 'target': SESSION, 'complete': count >= SESSION}


def steps(con, timestamp, result_of):
    plan, start = training_schedule.plan(con, timestamp), training_schedule.day_start(con, timestamp)
    # Nothing left in the queue also completes the reviews: there may be fewer than the target.
    reviews = {'id': 'reviews', 'done': min(plan['completed'], plan['target']), 'target': plan['target'],
               'complete': plan['completed'] >= plan['target'] or not plan['queue'], 'next': plan['queue'][0] if plan['queue'] else None}
    last = serious.last_game(con, result_of)
    today = last if last and last['createdAt'] >= start else None
    state = 'running' if serious.open_game(con) else 'todo' if not today else today['state']
    return {'activeDay': plan['activeDay'], 'steps': [
        reviews, {'id': 'serious', 'state': state, 'done': int(state == 'done'), 'target': 1, 'complete': state == 'done'},
        focus(con, plan['today'], start, result_of)]}


def install(app, database, now, result_of):
    @app.get('/api/today')
    def today():
        with database() as con:
            return steps(con, now(), result_of)

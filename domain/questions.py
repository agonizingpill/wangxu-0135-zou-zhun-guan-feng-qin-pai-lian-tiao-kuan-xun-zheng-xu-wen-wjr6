"""带上本会话的房间和主题，超过上下文时限便请求重新指明。"""
import json
from runtime.errors import BusinessError
from runtime.records import expect, pick, read, require, rows, terms


FIELDS = ('room', 'topic', 'speaker', 'last_query', 'context_window', 'session_end')
TABLE = 'questions'


def values_for(conn, body):
    values = {
        'room': read(body, 'room', 'code'),
        'topic': read(body, 'topic', 'text'),
        'speaker': read(body, 'speaker', 'choice:guest:staff'),
        'last_query': read(body, 'last_query', 'text'),
        'context_window': read(body, 'context_window', 'int:0:2359'),
        'session_end': read(body, 'session_end', 'int:1:2359'),
    }

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM questions_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO questions_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
        (code, item['revision'], role, action, snapshot),
    )
    return item


def register(conn, body, role):
    code = read(body, 'code', 'code')
    expect(body, ('code', *FIELDS))
    if pick(conn, TABLE, code):
        raise BusinessError('Existing code has its own revision history', code='duplicate_code')
    values = values_for(conn, body)
    conn.execute(
        'INSERT INTO questions(code, room, topic, speaker, last_query, context_window, session_end) VALUES (?, ?, ?, ?, ?, ?, ?)',
        (code, *(values[name] for name in FIELDS)),
    )
    return remember(conn, code, role, 'registered')


def checked_revision(conn, body):
    code = read(body, 'code', 'code')
    previous = require(conn, TABLE, code, live=True)
    expected = read(body, 'if_revision', 'int:1:1000000000')
    if expected != previous['revision']:
        raise BusinessError('Revision moved, refresh before changing this record', code='stale_revision')
    return previous


def revise(conn, body, role):
    expect(body, ('code', 'if_revision', *FIELDS))
    previous = checked_revision(conn, body)
    values = values_for(conn, {**previous, **body})
    if all(previous[name] == values[name] for name in FIELDS):
        return previous
    conn.execute(
        'UPDATE questions SET room=?, topic=?, speaker=?, last_query=?, context_window=?, session_end=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE questions SET withdrawn=1, revision=revision+1 WHERE code=?',
        (previous['code'],),
    )
    return remember(conn, previous['code'], role, 'withdrawn')


def browse(conn, body, role):
    limit = read(body, 'limit', 'int:1:100', default=30)
    cursor = read(body, 'after', 'code', default=None)
    where = ['withdrawn=0']
    values = []
    if cursor is not None:
        where.append('code > ?')
        values.append(cursor)
    for column in FIELDS:
        if column in body:
            where.append(column + '=?')
            values.append(values_for_filter(column, body))
    expect(body, ('limit', 'after', *FIELDS))
    where_sql = ' AND '.join(where)
    matches = rows(conn, f'SELECT * FROM questions WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'room': 'code', 'topic': 'text', 'speaker': 'choice:guest:staff', 'last_query': 'text', 'context_window': 'int:0:2359', 'session_end': 'int:1:2359'}
    return read(body, column, policies[column])


def resolve(conn, body, role):
    """Resolve a follow-up against the live room/topic context.

    Pure read path: no quote card is issued, so card revalidation can reuse
    it without creating cards as a side effect.
    """
    from domain.organ_clauses import evaluate as search
    question = require(conn,TABLE,read(body,'code','code'))
    follow = read(body,'follow')
    at = read(body,'at','int:0:2359')
    if question['withdrawn'] or (question['speaker']=='staff' and role=='viewer'):
        return {'status':'unexpected_context','answer':None}
    if not question['context_window'] <= at < question['session_end']:
        return {'status':'clarify_room','answer':None}
    query = follow if len(terms(follow)) >= 4 else f"{question['topic']} {follow}"
    result = search(conn,{'query':query,'at':at,'room':question['room']},role)
    if not result['evidence']:
        return {'status':'abstain','answer':None}
    best = result['evidence'][0]
    return {'status':'cited','answer':best['quote'], 'citation':best,'question_revision':question['revision']}


def evaluate(conn, body, role):
    """Follow-up command: answer with evidence and guarantee one quote card.

    The card is keyed by the answered question/clause pair, so retries and
    polite rewordings that settle on the same clause return the same card code
    instead of issuing duplicates.
    """
    response = resolve(conn, body, role)
    if response['status'] != 'cited':
        return response
    question = require(conn, TABLE, read(body,'code','code'))
    from domain import quote_cards
    card = quote_cards.ensure_card(conn, question, response, role)
    response['card'] = card
    response['quote_card'] = card
    response['card_code'] = card['code']
    response['page'] = response['citation']['page']
    return response

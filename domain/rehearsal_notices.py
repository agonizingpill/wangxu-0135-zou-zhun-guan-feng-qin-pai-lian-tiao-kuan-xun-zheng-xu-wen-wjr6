"""核验标题、当前时刻和发布角色，权限判断先于原文返回。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('room', 'edition', 'audience', 'opens', 'expires', 'title', 'publisher')
TABLE = 'rehearsal_notices'


def values_for(conn, body):
    values = {
        'room': read(body, 'room', 'code'),
        'edition': read(body, 'edition', 'int:1:10000'),
        'audience': read(body, 'audience', 'choice:public:crew:board'),
        'opens': read(body, 'opens', 'int:0:2359'),
        'expires': read(body, 'expires', 'int:1:2359'),
        'title': read(body, 'title', 'text'),
        'publisher': read(body, 'publisher', 'text'),
    }
    if values['expires'] <= values['opens']:
        raise BusinessError('Rehearsal window is inverted')
    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM rehearsal_notices_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO rehearsal_notices_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO rehearsal_notices(code, room, edition, audience, opens, expires, title, publisher) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE rehearsal_notices SET room=?, edition=?, audience=?, opens=?, expires=?, title=?, publisher=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE rehearsal_notices SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM rehearsal_notices WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'room': 'code', 'edition': 'int:1:10000', 'audience': 'choice:public:crew:board', 'opens': 'int:0:2359', 'expires': 'int:1:2359', 'title': 'text', 'publisher': 'text'}
    return read(body, column, policies[column])


LEVELS = {'viewer':0, 'operator':1, 'admin':2}
AUDIENCES = {'public':0, 'crew':1, 'board':2}


def evaluate(conn, body, role):
    code = read(body,'code','code')
    tick = read(body,'at','int:0:2359')
    notice = pick(conn,TABLE,code)
    if not notice or notice['withdrawn'] or LEVELS[role] < AUDIENCES[notice['audience']]:
        return {'status':'not_available'}
    if not notice['opens'] <= tick < notice['expires']:
        return {'status':'outside_session'}
    return {'status':'current','title':notice['title'],'audience':notice['audience'],
            'notice_revision':notice['revision'],'room':notice['room'],'edition':notice['edition']}

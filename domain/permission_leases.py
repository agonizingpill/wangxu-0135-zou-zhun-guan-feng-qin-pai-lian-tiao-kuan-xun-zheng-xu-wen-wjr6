"""独立核验通知阅读范围；失效、角色不符或窗重叠时使用最窄授权。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('notice', 'role_floor', 'begin', 'expire', 'room', 'signed')
TABLE = 'permission_leases'


def values_for(conn, body):
    values = {
        'notice': read(body, 'notice', 'code'),
        'role_floor': read(body, 'role_floor', 'choice:viewer:operator:admin'),
        'begin': read(body, 'begin', 'int:0:2359'),
        'expire': read(body, 'expire', 'int:1:2359'),
        'room': read(body, 'room', 'code'),
        'signed': read(body, 'signed', 'text'),
    }
    require(conn, 'rehearsal_notices', values['notice'], live=True)
    if values['begin'] >= values['expire']:
        raise BusinessError('Access requires a positive time window')
    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM permission_leases_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO permission_leases_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO permission_leases(code, notice, role_floor, begin, expire, room, signed) VALUES (?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE permission_leases SET notice=?, role_floor=?, begin=?, expire=?, room=?, signed=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE permission_leases SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM permission_leases WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'notice': 'code', 'role_floor': 'choice:viewer:operator:admin', 'begin': 'int:0:2359', 'expire': 'int:1:2359', 'room': 'code', 'signed': 'text'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    from domain import rehearsal_notices
    code = read(body,'notice','code')
    at = read(body,'at','int:0:2359')
    meta = rehearsal_notices.evaluate(conn,{'code':code,'at':at},role)
    if meta['status']!='current':
        return {'status':'denied','grant_revision':None}
    statements = rows(conn,"""SELECT * FROM permission_leases WHERE notice=? AND withdrawn=0
        AND room=? AND begin<=? AND ?<expire ORDER BY expire-begin, code""",(code,meta['room'],at,at))
    if not statements or any(rehearsal_notices.LEVELS[role] < rehearsal_notices.LEVELS[row['role_floor']] for row in statements):
        return {'status':'denied','grant_revision':None}
    lease = statements[0]
    return {'status':'allowed','grant':lease['code'],'grant_revision':lease['revision'],'notice_revision':meta['notice_revision']}

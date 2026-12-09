"""以前置授权和四个版本比较重新解释已签的引用，屏蔽旧答案原文。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('question', 'clause', 'grant', 'known_notice', 'known_grant', 'known_clause', 'known_question')
TABLE = 'quote_cards'


def values_for(conn, body):
    values = {
        'question': read(body, 'question', 'code'),
        'clause': read(body, 'clause', 'code'),
        'grant': read(body, 'grant', 'code'),
        'known_notice': read(body, 'known_notice', 'int:1:1000000'),
        'known_grant': read(body, 'known_grant', 'int:1:1000000'),
        'known_clause': read(body, 'known_clause', 'int:1:1000000'),
        'known_question': read(body, 'known_question', 'int:1:1000000'),
    }
    require(conn, 'questions', values['question'], live=True)
    require(conn, 'organ_clauses', values['clause'], live=True)
    require(conn, 'permission_leases', values['grant'], live=True)

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM quote_cards_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO quote_cards_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO quote_cards(code, question, clause, grant, known_notice, known_grant, known_clause, known_question) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE quote_cards SET question=?, clause=?, grant=?, known_notice=?, known_grant=?, known_clause=?, known_question=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE quote_cards SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM quote_cards WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'question': 'code', 'clause': 'code', 'grant': 'code', 'known_notice': 'int:1:1000000', 'known_grant': 'int:1:1000000', 'known_clause': 'int:1:1000000', 'known_question': 'int:1:1000000'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    from domain.questions import evaluate as answer
    card = require(conn,TABLE,read(body,'code','code'))
    if card['withdrawn']:
        return {'status':'citation_expired','quote':None}
    at = read(body,'at','int:0:2359')
    response = answer(conn,{'code':card['question'],'follow':read(body,'follow'),'at':at},role)
    active = response.get('citation') or {}
    expected = (card['clause'],card['grant'],card['known_clause'],card['known_grant'],card['known_notice'],card['known_question'])
    existing = tuple(active.get(key) for key in ('code','grant','clause_revision','grant_revision','notice_revision'))+(response.get('question_revision'),)
    return {'status':'verified' if expected==existing else 'citation_expired',
            'quote':active['quote'] if expected==existing else None,'page':active['page'] if expected==existing else None}

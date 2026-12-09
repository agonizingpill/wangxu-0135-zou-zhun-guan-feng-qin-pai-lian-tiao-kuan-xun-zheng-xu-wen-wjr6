"""以前置授权和四个版本比较重新解释已签的引用，屏蔽旧答案原文。"""
import hashlib
import json
from runtime.errors import BusinessError
from runtime.records import expect, pick, read, require, rows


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


def auto_card_code(question_code, clause_code):
    """Deterministic card code for a question/clause pair.

    The readable form is used when it satisfies the code contract; otherwise a
    compact digest keeps the primary key within the column length.  The code
    is stable across retries and polite rewordings of the same answer.
    """
    readable = f"CARD-{question_code}-{clause_code}"
    if len(readable) <= 60 and all(
        ch.isascii() and (ch.isalnum() or ch in '._-') for ch in readable
    ) and readable[0].isalnum():
        return readable
    digest = hashlib.sha256(f"{question_code}\x1f{clause_code}".encode('utf-8')).hexdigest()[:20]
    return f"CARD-AUTO-{digest}"


def ensure_card(conn, question, answer, role):
    """Return the card backing a cited follow-up, issuing it at most once.

    A live card already signed for the same question/clause pair is reused
    (including a card installed by the catalog).  Otherwise one deterministic
    card is inserted with the four current revision fingerprints and an
    immutable registration revision row.  Repeating the same ask — or adding
    polite padding that still lands on the same clause — never mints a second
    card.  When a withdrawal makes the follow-up cite another clause, a
    different pair yields a different card while the original card remains for
    revalidation.
    """
    best = answer['citation']
    question_code = question['code']
    clause_code = best['code']
    existing = conn.execute(
        "SELECT * FROM quote_cards WHERE question=? AND clause=? AND withdrawn=0 "
        "ORDER BY revision DESC, code LIMIT 1",
        (question_code, clause_code),
    ).fetchone()
    if existing is not None:
        card = dict(existing)
        return {'code': card['code'], 'page': best['page'], 'question': question_code,
                'clause': clause_code, 'grant': card['grant'],
                'revision': card['revision'], 'issued': False}
    code = auto_card_code(question_code, clause_code)
    if pick(conn, TABLE, code) is not None:
        digest = hashlib.sha256(f'{question_code}\x1f{clause_code}'.encode('utf-8')).hexdigest()[:20]
        code = f"CARD-AUTO-{digest}"
    conn.execute(
        'INSERT INTO quote_cards(code, question, clause, grant, known_notice, known_grant, '
        'known_clause, known_question) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (code, question_code, clause_code, best['grant'], best['notice_revision'],
         best['grant_revision'], best['clause_revision'], answer['question_revision']),
    )
    remember(conn, code, role, 'registered')
    return {'code': code, 'page': best['page'], 'question': question_code,
            'clause': clause_code, 'grant': best['grant'], 'revision': 1, 'issued': True}


def evaluate(conn, body, role):
    from domain.questions import resolve as answer
    card = require(conn,TABLE,read(body,'code','code'))
    if card['withdrawn']:
        return {'status':'citation_expired','quote':None}
    at = read(body,'at','int:0:2359')
    response = answer(conn,{'code':card['question'],'follow':read(body,'follow'),'at':at},role)
    current = response.get('citation') or {}
    expected = (card['clause'],card['grant'],card['known_clause'],card['known_grant'],card['known_notice'],card['known_question'])
    existing = tuple(current.get(key) for key in ('code','grant','clause_revision','grant_revision','notice_revision'))+(response.get('question_revision'),)
    return {'status':'verified' if expected==existing else 'citation_expired',
            'quote':current['quote'] if expected==existing else None,'page':current['page'] if expected==existing else None}

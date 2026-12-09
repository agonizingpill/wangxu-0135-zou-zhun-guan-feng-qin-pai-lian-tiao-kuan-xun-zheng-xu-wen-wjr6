"""只检索仍符合授权和文档修订的分段，返回带页号的原文证据。"""
import json
from runtime.errors import BusinessError
from runtime.records import expect, pick, read, require, rows


FIELDS = ('notice', 'anchor', 'page', 'topic', 'text', 'notice_seen', 'witness')
TABLE = 'organ_clauses'


def values_for(conn, body):
    values = {
        'notice': read(body, 'notice', 'code'),
        'anchor': read(body, 'anchor', 'code'),
        'page': read(body, 'page', 'int:1:1000'),
        'topic': read(body, 'topic', 'text'),
        'text': read(body, 'text', 'text'),
        'notice_seen': read(body, 'notice_seen', 'int:1:1000000'),
        'witness': read(body, 'witness', 'text'),
    }
    require(conn, 'rehearsal_notices', values['notice'], live=True)

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM organ_clauses_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO organ_clauses_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO organ_clauses(code, notice, anchor, page, topic, text, notice_seen, witness) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE organ_clauses SET notice=?, anchor=?, page=?, topic=?, text=?, notice_seen=?, witness=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE organ_clauses SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM organ_clauses WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'notice': 'code', 'anchor': 'code', 'page': 'int:1:1000', 'topic': 'text', 'text': 'text', 'notice_seen': 'int:1:1000000', 'witness': 'text'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    from domain.permission_leases import evaluate as permission
    from domain import retrieval
    query_text = read(body, 'query')
    at = read(body, 'at', 'int:0:2359')
    room = read(body, 'room', 'code')
    query_terms = retrieval.evidence_terms(query_text)
    clause_rows = rows(conn, """SELECT c.* FROM organ_clauses c JOIN rehearsal_notices n ON n.code=c.notice
        WHERE n.room=? AND c.withdrawn=0 AND n.withdrawn=0 AND n.revision=c.notice_seen""", (room,))
    documents = retrieval.room_documents(conn, room, clause_rows)
    evidence = []
    grants = {}
    for document in documents:
        clause = document['row']
        notice_code = clause['notice']
        if notice_code not in grants:
            # Authorization is re-derived per request (current policy/clock);
            # clauses sharing a notice in one search share the verdict.
            grants[notice_code] = permission(conn, {'notice': notice_code, 'at': at}, role)
        grant = grants[notice_code]
        if grant['status'] != 'allowed':
            continue
        score = (3 * len(query_terms & document['topic_terms'])
                 + len(query_terms & document['text_terms']))
        if score:
            evidence.append({'code': clause['code'], 'page': clause['page'], 'anchor': clause['anchor'],
                             'quote': clause['text'], 'score': score,
                             'clause_revision': clause['revision'],
                             'notice_revision': grant['notice_revision'],
                             'grant': grant['grant'], 'grant_revision': grant['grant_revision']})
    evidence.sort(key=lambda row: (-row['score'], row['page'], row['code']))
    return {'status': 'evidence' if evidence else 'no_citable_clause', 'evidence': evidence[:3]}

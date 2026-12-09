"""The leader console-key journey seed.

One room (``ORGAN-LOFT``) holds 64 on-duty clause segments.  Exactly two of
them authorise borrowing the console key and both are current under the same
public notice/lease:

* ``CL-KEY-GATE`` on page 12 — collect at the gatehouse (门房), the shorter
  route that saves a stretch of walking;
* ``CL-KEY-STEW`` on page 47 — borrow from the on-duty steward (管事), where
  the qin can be tried on the spot (当场试琴).

The builder exercises the real registration commands so validation, revision
history and foreign keys are all enforced.  It is opt-in: the default
``fixtures/day.json`` catalog stays unchanged for the regression suite.
"""
from domain import organ_clauses, permission_leases, questions, rehearsal_notices

ROOM = "ORGAN-LOFT"
NOTICE_CODE = "NO-KEY"
GRANT_CODE = "ACL-KEY"
QUESTION_CODE = "Q-LEAD"
AT_MINUTE = 1200

GATE_CLAUSE = "CL-KEY-GATE"
GATE_PAGE = 12
GATE_TOPIC = "控制台钥匙·门房领取"
GATE_TEXT = "控制台钥匙可到门房领取，门房紧邻排练厅侧院，走这条路线能少走一段路。"

STEW_CLAUSE = "CL-KEY-STEW"
STEW_PAGE = 47
STEW_TOPIC = "控制台钥匙·当班管事"
STEW_TEXT = "控制台钥匙向当班管事借用，管事在琴房值守，借到钥匙后可以当场试琴。"

# The plain intent and a politely padded rendering of the same question.
BARE_QUERY = "控制台钥匙找谁借"
POLITE_QUERY = "您好，请问控制台钥匙找谁借？麻烦您了，谢谢！"

DISTRACTOR_TOPICS = (
    ("管风琴音栓排班", "本周管风琴音栓由值班演奏员按表切换，演出前须核对音栓配置。"),
    ("排练时间安排", "上午九点至十二点为合唱团合排，下午两点后是管风琴独奏排练。"),
    ("乐谱归档", "用完的乐谱按编号放回谱柜，缺页要在值班簿上登记。"),
    ("座椅与站位", "唱诗班座椅按分区摆放，移动后须恢复原位并检查固定件。"),
    ("灯光与走台", "舞台灯光在走台前三十分钟开启，调光由技术管理员负责。"),
    ("火警与疏散", "发现火情立即按响警铃并从两侧通道疏散，不得乘坐电梯。"),
    ("茶点供应", "休息时段茶点设在门厅侧桌，纸杯请投入分类回收桶。"),
    ("调音记录", "管风琴每月调音一次，调音数据记录在设备档案的附页。"),
)


def clause_catalog():
    """Return the 64 clause bodies with the two key routes embedded."""
    reserved_pages = {GATE_PAGE, STEW_PAGE}
    clauses = [
        {"code": GATE_CLAUSE, "page": GATE_PAGE, "topic": GATE_TOPIC, "text": GATE_TEXT},
        {"code": STEW_CLAUSE, "page": STEW_PAGE, "topic": STEW_TOPIC, "text": STEW_TEXT},
    ]
    next_page = 1
    for index in range(1, 63):
        while next_page in reserved_pages:
            next_page += 1
        page = next_page
        reserved_pages.add(page)
        next_page += 1
        topic, body = DISTRACTOR_TOPICS[index % len(DISTRACTOR_TOPICS)]
        clauses.append({
            "code": f"CL-SEG-{index:02d}",
            "page": page,
            "topic": topic,
            "text": f"{body}同室第{index}段当班条款，编号CL-SEG-{index:02d}，请按页签阅。",
        })
    return clauses


def build_scene(conn, role="admin"):
    """Register the notice, lease, leader question and all 64 clauses."""
    rehearsal_notices.register(conn, {
        "code": NOTICE_CODE,
        "room": ROOM,
        "edition": 31,
        "audience": "public",
        "opens": 0,
        "expires": 2359,
        "title": "控制台钥匙当班条款",
        "publisher": "松湾室内乐周统筹",
    }, role)
    permission_leases.register(conn, {
        "code": GRANT_CODE,
        "notice": NOTICE_CODE,
        "role_floor": "viewer",
        "begin": 0,
        "expire": 2359,
        "room": ROOM,
        "signed": "当班领队串章",
    }, role)
    questions.register(conn, {
        "code": QUESTION_CODE,
        "room": ROOM,
        "topic": "控制台钥匙",
        "speaker": "staff",
        "last_query": "key",
        "context_window": 0,
        "session_end": 2359,
    }, role)
    for position, item in enumerate(clause_catalog(), start=1):
        organ_clauses.register(conn, {
            "code": item["code"],
            "notice": NOTICE_CODE,
            "anchor": f"A-{position:02d}",
            "page": item["page"],
            "topic": item["topic"],
            "text": item["text"],
            "notice_seen": 1,
            "witness": f"原件第 {item['page']} 页签阅",
        }, role)
    return {
        "room": ROOM,
        "notice": NOTICE_CODE,
        "grant": GRANT_CODE,
        "question": QUESTION_CODE,
        "clause_count": len(clause_catalog()),
        "gate": {"code": GATE_CLAUSE, "page": GATE_PAGE, "text": GATE_TEXT},
        "steward": {"code": STEW_CLAUSE, "page": STEW_PAGE, "text": STEW_TEXT},
        "polite_query": POLITE_QUERY,
        "bare_query": BARE_QUERY,
    }

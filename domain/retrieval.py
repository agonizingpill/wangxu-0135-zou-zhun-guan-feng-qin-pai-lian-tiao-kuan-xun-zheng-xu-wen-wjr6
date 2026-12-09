"""CJK-aware evidence terms and a signature-guarded clause token index.

The original matcher scored clauses by intersecting ``records.terms`` sets.
That tokenizer treats every contiguous CJK run as a single token, so a Chinese
question padded with polite phrases (``您好，请问……麻烦……谢谢``) shared no
token with a clause and the follow-up abstained.  ``evidence_terms`` keeps the
legacy tokens (Latin words and whole CJK runs, so exact phrase matches and the
existing English behaviour are unchanged) and additionally emits adjacent CJK
bigrams, which let a padded question still overlap the same on-duty clause.

Tokenized clause corpora are cached per database file and room.  The cache is
rebuilt whenever the signature of the visible joined rows changes, so
withdrawals, revisions and notice realignment are observed on the next request
while forty consecutive follow-ups over 64 segments stay sub-millisecond.
Authorization remains live on every request; only the clause corpus is
cached.
"""
from __future__ import annotations

import re
import threading
from collections import OrderedDict
from unicodedata import normalize

from runtime.records import terms

# Courtesy bigrams that carry no clause evidence; dropping them keeps added
# pleasantries from contributing spurious overlap.  Domain words such as
# 当班 / 领队 / 钥匙 are deliberately not listed.
POLITE_BIGRAMS = frozenset({
    "您好", "你好", "请问", "麻烦", "多谢", "谢谢", "感谢", "劳驾",
    "打扰", "客气", "不好意思", "一下", "咱们", "我们", "各位", "辛苦",
})

_CJK_RUN = re.compile(r"[㐀-䶿一-鿿豈-﫿]+")
_CACHE_MAX_DATABASES = 64
_index: "OrderedDict[str, dict]" = OrderedDict()
_index_lock = threading.Lock()


def _normalized(text: str) -> str:
    return normalize("NFC", " ".join(normalize("NFKD", text).casefold().split()))


def evidence_terms(text: str) -> frozenset[str]:
    """Legacy exact tokens plus CJK bigrams for one query or clause field."""
    tokens = set(terms(text))
    for run in _CJK_RUN.findall(_normalized(text)):
        for index in range(len(run) - 1):
            bigram = run[index:index + 2]
            if bigram not in POLITE_BIGRAMS:
                tokens.add(bigram)
    return frozenset(tokens)


def database_key(conn) -> str:
    """Stable cache key for the connection's main database file."""
    try:
        row = conn.execute("PRAGMA database_list").fetchone()
        if row is not None and len(row) > 2 and row[2]:
            return str(row[2])
    except Exception:  # pragma: no cover - defensive for unusual connections
        pass
    return ":memory:"


def _build_document(row: dict) -> dict:
    return {
        "row": row,
        "topic_terms": evidence_terms(row["topic"]),
        "text_terms": evidence_terms(row["text"]),
    }


def room_documents(conn, room: str, rows) -> list[dict]:
    """Return tokenized documents for ``rows`` with a signature-guarded cache.

    ``rows`` are the live clause rows already joined to their current notice
    revision for the requested room.  The raw row signature is compared on
    every call, so committed withdrawals and edits invalidate the token cache
    immediately.
    """
    plain = [dict(row) for row in rows]
    signature = repr(plain)
    key = database_key(conn)
    with _index_lock:
        entry = _index.get(key)
        if entry is None:
            entry = {"rooms": {}}
            _index[key] = entry
        else:
            _index.move_to_end(key)
        rooms = entry["rooms"]
        cached = rooms.get(room)
        if cached is not None and cached["signature"] == signature:
            documents = cached["documents"]
        else:
            documents = [_build_document(row) for row in plain]
            rooms[room] = {"signature": signature, "documents": documents}
        while len(_index) > _CACHE_MAX_DATABASES:
            _index.popitem(last=False)
    return documents


def reset_cache() -> None:
    """Drop all cached indexes (mainly for tests)."""
    with _index_lock:
        _index.clear()

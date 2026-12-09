-- Current quote-card and immutable revision evidence.
CREATE TABLE quote_cards (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    question TEXT NOT NULL REFERENCES questions(code) CHECK (length(question) BETWEEN 1 AND 500),
    clause TEXT NOT NULL REFERENCES organ_clauses(code) CHECK (length(clause) BETWEEN 1 AND 500),
    grant TEXT NOT NULL REFERENCES permission_leases(code) CHECK (length(grant) BETWEEN 1 AND 500),
    known_notice INTEGER NOT NULL CHECK (known_notice BETWEEN 1 AND 1000000),
    known_grant INTEGER NOT NULL CHECK (known_grant BETWEEN 1 AND 1000000),
    known_clause INTEGER NOT NULL CHECK (known_clause BETWEEN 1 AND 1000000),
    known_question INTEGER NOT NULL CHECK (known_question BETWEEN 1 AND 1000000)
);
CREATE INDEX quote_cards_lookup
    ON quote_cards (question, withdrawn, code);
CREATE TABLE quote_cards_revisions (
    code TEXT NOT NULL
        REFERENCES quote_cards(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER quote_cards_revision_increments
BEFORE UPDATE ON quote_cards
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER quote_cards_no_restore_on_update
BEFORE UPDATE ON quote_cards
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;

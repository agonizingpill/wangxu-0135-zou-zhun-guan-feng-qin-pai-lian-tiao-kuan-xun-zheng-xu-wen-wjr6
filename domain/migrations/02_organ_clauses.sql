-- Current clause and immutable revision evidence.
CREATE TABLE organ_clauses (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    notice TEXT NOT NULL REFERENCES rehearsal_notices(code) CHECK (length(notice) BETWEEN 1 AND 500),
    anchor TEXT NOT NULL CHECK (length(anchor) BETWEEN 1 AND 500),
    page INTEGER NOT NULL CHECK (page BETWEEN 1 AND 1000),
    topic TEXT NOT NULL CHECK (length(topic) BETWEEN 1 AND 500),
    text TEXT NOT NULL CHECK (length(text) BETWEEN 1 AND 500),
    notice_seen INTEGER NOT NULL CHECK (notice_seen BETWEEN 1 AND 1000000),
    witness TEXT NOT NULL CHECK (length(witness) BETWEEN 1 AND 500)
);
CREATE INDEX organ_clauses_lookup
    ON organ_clauses (notice, withdrawn, code);
CREATE TABLE organ_clauses_revisions (
    code TEXT NOT NULL
        REFERENCES organ_clauses(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER organ_clauses_revision_increments
BEFORE UPDATE ON organ_clauses
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER organ_clauses_no_restore_on_update
BEFORE UPDATE ON organ_clauses
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;

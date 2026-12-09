-- Current notice and immutable revision evidence.
CREATE TABLE rehearsal_notices (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    room TEXT NOT NULL CHECK (length(room) BETWEEN 1 AND 500),
    edition INTEGER NOT NULL CHECK (edition BETWEEN 1 AND 10000),
    audience TEXT NOT NULL CHECK (audience IN ('public', 'crew', 'board')),
    opens INTEGER NOT NULL CHECK (opens BETWEEN 0 AND 2359),
    expires INTEGER NOT NULL CHECK (expires BETWEEN 1 AND 2359),
    title TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 500),
    publisher TEXT NOT NULL CHECK (length(publisher) BETWEEN 1 AND 500)
);
CREATE INDEX rehearsal_notices_lookup
    ON rehearsal_notices (room, withdrawn, code);
CREATE TABLE rehearsal_notices_revisions (
    code TEXT NOT NULL
        REFERENCES rehearsal_notices(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER rehearsal_notices_revision_increments
BEFORE UPDATE ON rehearsal_notices
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER rehearsal_notices_no_restore_on_update
BEFORE UPDATE ON rehearsal_notices
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;

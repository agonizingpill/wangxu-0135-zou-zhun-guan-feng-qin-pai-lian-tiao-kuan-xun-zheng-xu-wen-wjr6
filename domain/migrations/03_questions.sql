-- Current question and immutable revision evidence.
CREATE TABLE questions (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    room TEXT NOT NULL CHECK (length(room) BETWEEN 1 AND 500),
    topic TEXT NOT NULL CHECK (length(topic) BETWEEN 1 AND 500),
    speaker TEXT NOT NULL CHECK (speaker IN ('guest', 'staff')),
    last_query TEXT NOT NULL CHECK (length(last_query) BETWEEN 1 AND 500),
    context_window INTEGER NOT NULL CHECK (context_window BETWEEN 0 AND 2359),
    session_end INTEGER NOT NULL CHECK (session_end BETWEEN 1 AND 2359)
);
CREATE INDEX questions_lookup
    ON questions (room, withdrawn, code);
CREATE TABLE questions_revisions (
    code TEXT NOT NULL
        REFERENCES questions(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER questions_revision_increments
BEFORE UPDATE ON questions
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER questions_no_restore_on_update
BEFORE UPDATE ON questions
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;

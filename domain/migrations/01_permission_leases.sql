-- Current access-lease and immutable revision evidence.
CREATE TABLE permission_leases (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    notice TEXT NOT NULL REFERENCES rehearsal_notices(code) CHECK (length(notice) BETWEEN 1 AND 500),
    role_floor TEXT NOT NULL CHECK (role_floor IN ('viewer', 'operator', 'admin')),
    begin INTEGER NOT NULL CHECK (begin BETWEEN 0 AND 2359),
    expire INTEGER NOT NULL CHECK (expire BETWEEN 1 AND 2359),
    room TEXT NOT NULL CHECK (length(room) BETWEEN 1 AND 500),
    signed TEXT NOT NULL CHECK (length(signed) BETWEEN 1 AND 500)
);
CREATE INDEX permission_leases_lookup
    ON permission_leases (notice, withdrawn, code);
CREATE TABLE permission_leases_revisions (
    code TEXT NOT NULL
        REFERENCES permission_leases(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER permission_leases_revision_increments
BEFORE UPDATE ON permission_leases
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER permission_leases_no_restore_on_update
BEFORE UPDATE ON permission_leases
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;

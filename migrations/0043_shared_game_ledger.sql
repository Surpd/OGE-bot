BEGIN;

ALTER TABLE mini_app_xp DROP CONSTRAINT IF EXISTS mini_app_xp_source_fkey;
ALTER TABLE mini_app_xp ALTER COLUMN source TYPE text USING source::text;
ALTER TABLE mini_app_xp ADD COLUMN IF NOT EXISTS source_type text NOT NULL DEFAULT 'ordinary';
ALTER TABLE mini_app_xp ADD COLUMN IF NOT EXISTS ordinal integer NOT NULL DEFAULT 1;
ALTER TABLE mini_app_xp DROP CONSTRAINT IF EXISTS mini_app_xp_points_check;
ALTER TABLE mini_app_xp ADD CONSTRAINT mini_app_xp_points_check CHECK(points>=0);
UPDATE mini_app_xp x SET ordinal = (
    SELECT min(a.attempt_no) FROM attempts a
    WHERE a.problem_id::text=x.source AND a.user_id=x.owner AND a.is_correct
) WHERE x.source_type='ordinary' AND EXISTS (
    SELECT FROM attempts a WHERE a.problem_id::text=x.source AND a.user_id=x.owner AND a.is_correct
);
WITH first_credit AS (
    SELECT DISTINCT ON (x.owner,p.fingerprint) x.owner,x.source,p.fingerprint
    FROM mini_app_xp x JOIN issued_problems p ON p.id::text=x.source
    WHERE p.family_id LIKE 'OGE19-%' AND x.source_type='ordinary'
      AND NOT EXISTS (
          SELECT FROM mini_app_xp canonical
          WHERE canonical.owner=x.owner AND canonical.variant='19:' || p.fingerprint
      )
    ORDER BY x.owner,p.fingerprint,x.occurred,x.source
)
UPDATE mini_app_xp x SET variant='19:' || f.fingerprint
FROM first_credit f WHERE x.owner=f.owner AND x.source=f.source;
ALTER TABLE mini_app_xp DROP CONSTRAINT mini_app_xp_pkey;
ALTER TABLE mini_app_xp ADD PRIMARY KEY(owner,source_type,source,ordinal);

CREATE TABLE IF NOT EXISTS mini_app_activity (
    owner uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source_type text NOT NULL,
    source text NOT NULL,
    ordinal integer NOT NULL,
    variant text NOT NULL,
    number integer NOT NULL,
    outcome text NOT NULL,
    assisted boolean,
    used_hint boolean,
    solution_before boolean,
    attempt integer NOT NULL,
    mode text NOT NULL,
    channel text NOT NULL,
    occurred timestamptz NOT NULL,
    PRIMARY KEY(owner,source_type,source,ordinal)
);
CREATE INDEX IF NOT EXISTS mini_app_activity_period ON mini_app_activity(owner,occurred);

ALTER TABLE part2_grades ADD COLUMN IF NOT EXISTS game_channel text
    CHECK (game_channel IN ('bot','mini_app'));

-- Append-only capture avoids locking a pending row while committing a new answer.
CREATE TABLE IF NOT EXISTS mini_app_game_dirty (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    owner uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source text NOT NULL,
    task text NOT NULL
);
CREATE INDEX IF NOT EXISTS mini_app_game_dirty_owner ON mini_app_game_dirty(owner,id);

CREATE OR REPLACE FUNCTION mini_app_capture_game() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO mini_app_game_dirty(owner,source,task)
    VALUES(NEW.owner,NEW.source,NEW.task);
    RETURN NULL;
END $$;
CREATE OR REPLACE TRIGGER mini_app_capture_game AFTER INSERT OR UPDATE ON adaptive_dirty
 FOR EACH ROW EXECUTE FUNCTION mini_app_capture_game();

CREATE OR REPLACE FUNCTION mini_app_capture_completion() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO mini_app_game_dirty(owner,source,task)
    VALUES(NEW.user_id,'completion',NEW.id::text);
    RETURN NULL;
END $$;
CREATE OR REPLACE TRIGGER mini_app_capture_completion AFTER UPDATE OF finished_at ON sessions
 FOR EACH ROW WHEN (NEW.mode='mini_app' AND OLD.finished_at IS NULL AND NEW.finished_at IS NOT NULL)
 EXECUTE FUNCTION mini_app_capture_completion();

INSERT INTO mini_app_game_dirty(owner,source,task)
SELECT DISTINCT owner,source,task FROM (
    SELECT user_id owner,'ordinary' source,problem_id::text task FROM attempts
    UNION ALL SELECT s.user_id,'mixed',a.problem_id::text FROM mixed_training_attempts a
        JOIN mixed_training_problems p ON p.id=a.problem_id
        JOIN mixed_training_sessions s ON s.id=p.session_id
    UNION ALL SELECT s.user_id,'scenario',a.session_id::text||':'||a.position
        FROM oge15_attempts a JOIN oge15_sessions s ON s.id=a.session_id
    UNION ALL SELECT u.id,'written',i.id::text FROM part2_issues i
        JOIN users u ON u.telegram_user_id=i.owner
        WHERE EXISTS(SELECT FROM part2_grades g WHERE g.issue_id=i.id)
    UNION ALL SELECT user_id,'replay',id::text FROM training_error_replays WHERE attempt_count>0
) archive
WHERE NOT EXISTS (
    SELECT FROM mini_app_game_dirty queued
    WHERE (queued.owner,queued.source,queued.task)=(archive.owner,archive.source,archive.task)
);

ALTER TABLE mini_app_activity ENABLE ROW LEVEL SECURITY;
ALTER TABLE mini_app_game_dirty ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON mini_app_activity, mini_app_game_dirty FROM PUBLIC;
DO $$
DECLARE role_name text;
BEGIN
    FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname=role_name) THEN
            EXECUTE format('REVOKE ALL ON mini_app_activity, mini_app_game_dirty FROM %I',role_name);
        END IF;
    END LOOP;
END $$;

COMMIT;

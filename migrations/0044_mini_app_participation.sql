BEGIN;

ALTER TABLE mini_app_league_entries DROP CONSTRAINT IF EXISTS mini_app_league_entries_points_check;
ALTER TABLE mini_app_league_entries ADD CHECK (points >= 0);
ALTER TABLE mini_app_league_standings DROP CONSTRAINT IF EXISTS mini_app_league_standings_points_check;
ALTER TABLE mini_app_league_standings ADD CHECK (points >= 0);

CREATE TABLE IF NOT EXISTS mini_app_league_windows (
    owner uuid NOT NULL,
    week date NOT NULL,
    joined_at timestamptz NOT NULL,
    left_at timestamptz,
    PRIMARY KEY (owner,week,joined_at),
    FOREIGN KEY (owner,week) REFERENCES mini_app_league_entries(owner,week) ON DELETE CASCADE,
    CHECK (left_at >= joined_at)
);
CREATE UNIQUE INDEX IF NOT EXISTS mini_app_league_window_open ON mini_app_league_windows(owner,week)
    WHERE left_at IS NULL;
ALTER TABLE mini_app_league_windows ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON mini_app_league_windows FROM PUBLIC;
DO $$
DECLARE role_name text;
BEGIN
    FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
            EXECUTE format('REVOKE ALL ON mini_app_league_windows FROM %I', role_name);
        END IF;
    END LOOP;
END $$;

ALTER TABLE mini_app_awards ADD COLUMN IF NOT EXISTS seen_at timestamptz;

CREATE TABLE IF NOT EXISTS mini_app_season_epoch (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    started_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
ALTER TABLE mini_app_season_epoch ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON mini_app_season_epoch FROM PUBLIC;
DO $$
DECLARE role_name text;
BEGIN
    FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
            EXECUTE format('REVOKE ALL ON mini_app_season_epoch FROM %I', role_name);
        END IF;
    END LOOP;
END $$;

CREATE OR REPLACE FUNCTION mini_app_capture_confirmed_skill() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.state->>'stage' = 'confirmed'
        AND (TG_OP = 'INSERT' OR OLD.state->>'stage' IS DISTINCT FROM 'confirmed') THEN
        INSERT INTO mini_app_game_dirty(owner,source,task)
        VALUES(NEW.owner,'completion','confirmed:'||NEW.skill);
    END IF;
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS mini_app_capture_confirmed_skill ON adaptive_skills;
CREATE TRIGGER mini_app_capture_confirmed_skill AFTER INSERT OR UPDATE OF state ON adaptive_skills
    FOR EACH ROW EXECUTE FUNCTION mini_app_capture_confirmed_skill();

COMMIT;

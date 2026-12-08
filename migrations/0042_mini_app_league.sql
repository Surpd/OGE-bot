BEGIN;

CREATE TABLE IF NOT EXISTS mini_app_league_entries (
    owner uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    week date NOT NULL,
    tier smallint NOT NULL CHECK (tier BETWEEN 0 AND 3),
    local boolean NOT NULL,
    points integer NOT NULL CHECK (points > 0),
    PRIMARY KEY (owner, week)
);
CREATE INDEX IF NOT EXISTS mini_app_league_cohort
    ON mini_app_league_entries (week,tier,local,points DESC);

CREATE TABLE IF NOT EXISTS mini_app_league_closed (
    week date PRIMARY KEY,
    closed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE IF NOT EXISTS mini_app_league_standings (
    owner uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    week date NOT NULL REFERENCES mini_app_league_closed(week) ON DELETE CASCADE,
    tier smallint NOT NULL CHECK (tier BETWEEN 0 AND 3),
    points integer NOT NULL CHECK (points > 0),
    place integer,
    participants integer NOT NULL CHECK (participants > 0),
    next_tier smallint NOT NULL CHECK (next_tier BETWEEN 0 AND 3),
    PRIMARY KEY (owner, week)
);

ALTER TABLE mini_app_league_entries ENABLE ROW LEVEL SECURITY;
ALTER TABLE mini_app_league_closed ENABLE ROW LEVEL SECURITY;
ALTER TABLE mini_app_league_standings ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON mini_app_league_entries, mini_app_league_closed, mini_app_league_standings
    FROM PUBLIC;
DO $$
DECLARE role_name text;
BEGIN
    FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
            EXECUTE format('REVOKE ALL ON mini_app_league_entries, mini_app_league_closed,
                            mini_app_league_standings FROM %I', role_name);
        END IF;
    END LOOP;
END $$;

COMMIT;

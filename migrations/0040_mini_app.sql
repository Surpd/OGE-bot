BEGIN;

CREATE UNIQUE INDEX IF NOT EXISTS mini_app_one_active
    ON sessions (user_id) WHERE finished_at IS NULL AND (mode = 'mini_app');

CREATE TABLE IF NOT EXISTS mini_app_requests (
    owner uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    request_id uuid NOT NULL,
    action text NOT NULL,
    digest text NOT NULL,
    session_id uuid NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    PRIMARY KEY (owner, request_id)
);

CREATE TABLE IF NOT EXISTS mini_app_xp (
    owner uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source uuid NOT NULL REFERENCES issued_problems(id) ON DELETE CASCADE,
    variant text NOT NULL,
    points integer NOT NULL CHECK (points > 0),
    independent boolean NOT NULL,
    corrected boolean NOT NULL,
    occurred timestamptz NOT NULL,
    PRIMARY KEY (owner, source),
    UNIQUE (owner, variant)
);
CREATE INDEX IF NOT EXISTS mini_app_xp_period ON mini_app_xp (owner, occurred);
CREATE INDEX IF NOT EXISTS mini_app_xp_league ON mini_app_xp (occurred, owner);

CREATE TABLE IF NOT EXISTS mini_app_daily_challenges (
    day date PRIMARY KEY,
    snapshot jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS mini_app_daily_results (
    owner uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day date NOT NULL REFERENCES mini_app_daily_challenges(day),
    correct boolean NOT NULL,
    occurred timestamptz NOT NULL,
    PRIMARY KEY (owner, day)
);

ALTER TABLE mini_app_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE mini_app_xp ENABLE ROW LEVEL SECURITY;
ALTER TABLE mini_app_daily_challenges ENABLE ROW LEVEL SECURITY;
ALTER TABLE mini_app_daily_results ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON mini_app_requests, mini_app_xp, mini_app_daily_challenges,
    mini_app_daily_results FROM PUBLIC;
DO $$
DECLARE role_name text;
BEGIN
    FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
            EXECUTE format('REVOKE ALL ON mini_app_requests, mini_app_xp,
                mini_app_daily_challenges, mini_app_daily_results FROM %I', role_name);
        END IF;
    END LOOP;
END $$;

COMMIT;

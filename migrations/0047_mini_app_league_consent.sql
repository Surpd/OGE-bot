BEGIN;

-- Previous enrolment applied to a single week. Keep those windows and
-- record consent for future weeks only when learners explicitly grant it.
CREATE TABLE IF NOT EXISTS mini_app_league_consent (
    owner uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    joined_at timestamptz NOT NULL,
    left_at timestamptz,
    PRIMARY KEY (owner,joined_at),
    CHECK (left_at >= joined_at)
);
CREATE UNIQUE INDEX IF NOT EXISTS mini_app_league_consent_open
    ON mini_app_league_consent(owner) WHERE left_at IS NULL;

ALTER TABLE mini_app_league_entries ADD COLUMN IF NOT EXISTS consent_credited boolean NOT NULL DEFAULT false;

ALTER TABLE mini_app_league_consent ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON mini_app_league_consent FROM PUBLIC;
DO $$
DECLARE role_name text;
BEGIN
    FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
            EXECUTE format('REVOKE ALL ON mini_app_league_consent FROM %I', role_name);
        END IF;
    END LOOP;
END $$;

COMMIT;

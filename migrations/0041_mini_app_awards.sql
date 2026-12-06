BEGIN;

ALTER TABLE mini_app_xp DROP CONSTRAINT IF EXISTS mini_app_xp_points_check;
ALTER TABLE mini_app_xp ADD CONSTRAINT mini_app_xp_points_check CHECK (points >= 0);

CREATE TABLE IF NOT EXISTS mini_app_awards (
    owner uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    award_id text NOT NULL,
    earned_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (owner, award_id)
);
ALTER TABLE mini_app_awards ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON mini_app_awards FROM PUBLIC;
DO $$
DECLARE role_name text;
BEGIN
    FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
            EXECUTE format('REVOKE ALL ON mini_app_awards FROM %I', role_name);
        END IF;
    END LOOP;
END $$;

COMMIT;

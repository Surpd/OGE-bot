BEGIN;

CREATE TABLE IF NOT EXISTS mini_app_quest_epoch (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    started_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
INSERT INTO mini_app_quest_epoch DEFAULT VALUES ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS mini_app_quest_sets (
    owner uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    period text NOT NULL CHECK (period IN ('daily','weekly')),
    starts_on date NOT NULL,
    goals text[] NOT NULL CHECK (
        cardinality(goals) = CASE period WHEN 'daily' THEN 2 ELSE 3 END
    ),
    PRIMARY KEY (owner, period, starts_on)
);

ALTER TABLE mini_app_quest_epoch ENABLE ROW LEVEL SECURITY;
ALTER TABLE mini_app_quest_sets ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON mini_app_quest_epoch, mini_app_quest_sets FROM PUBLIC;
DO $$
DECLARE role_name text;
BEGIN
    FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname=role_name) THEN
            EXECUTE format('REVOKE ALL ON mini_app_quest_epoch, mini_app_quest_sets FROM %I',role_name);
        END IF;
    END LOOP;
END $$;

COMMIT;


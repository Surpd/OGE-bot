BEGIN;

-- Freeze the rollout quarter even if season tracking is first opened months later.
DO $$
DECLARE
    rollout date := (date_trunc('quarter', now() AT TIME ZONE 'Europe/Moscow') + interval '3 months')::date;
BEGIN
    EXECUTE format('ALTER TABLE mini_app_season_epoch ADD COLUMN IF NOT EXISTS tiers_from date NOT NULL DEFAULT %L::date', rollout);
END $$;

COMMIT;

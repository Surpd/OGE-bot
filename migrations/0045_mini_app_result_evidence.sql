BEGIN;

ALTER TABLE adaptive_evidence ADD COLUMN IF NOT EXISTS mini_app_delta jsonb;
ALTER TABLE mini_app_awards ADD COLUMN IF NOT EXISTS earned_session uuid;

COMMIT;

CREATE TABLE IF NOT EXISTS telegram_card_files (
    bot_id bigint NOT NULL,
    image_key text NOT NULL CHECK (length(image_key) = 64),
    file_id text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (bot_id, image_key)
);

CREATE INDEX IF NOT EXISTS telegram_card_files_expiry
    ON telegram_card_files (bot_id, updated_at DESC, image_key DESC);

ALTER TABLE telegram_card_files ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON telegram_card_files FROM PUBLIC;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE ALL ON telegram_card_files FROM anon;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        REVOKE ALL ON telegram_card_files FROM authenticated;
    END IF;
END $$;

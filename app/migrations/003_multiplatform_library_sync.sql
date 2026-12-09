-- Store encrypted OAuth tokens and sync state for multi-platform library mirroring.
ALTER TABLE connected_accounts ADD COLUMN encrypted_access_token text;
ALTER TABLE connected_accounts ADD COLUMN encrypted_refresh_token text;
ALTER TABLE connected_accounts ADD COLUMN token_expires_at timestamptz;
ALTER TABLE connected_accounts ADD COLUMN last_synced_at timestamptz;
ALTER TABLE connected_accounts ADD COLUMN sync_error text;

ALTER TABLE owned_games ADD COLUMN synced_at timestamptz NOT NULL DEFAULT now();
CREATE INDEX owned_games_user_platform ON owned_games(user_id, platform);

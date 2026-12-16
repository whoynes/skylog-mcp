-- A regional job retains its approved product size across failures and retries.
-- reserved_bytes is a live quota hold only while queued or running.
ALTER TABLE retrieval_jobs ADD COLUMN IF NOT EXISTS approved_bytes BIGINT
    CHECK (approved_bytes > 0);

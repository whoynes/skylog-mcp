CREATE TABLE IF NOT EXISTS retrieval_jobs (
    id BIGSERIAL PRIMARY KEY,
    file_set TEXT NOT NULL UNIQUE REFERENCES observations(observation_id),
    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'staged', 'failed')),
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    reserved_bytes BIGINT CHECK (reserved_bytes IS NULL OR reserved_bytes >= 0),
    size_bytes BIGINT CHECK (size_bytes IS NULL OR size_bytes >= 0),
    uri TEXT,
    sha256 TEXT,
    error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS retrieval_requests (
    id BIGSERIAL PRIMARY KEY,
    job_id BIGINT NOT NULL REFERENCES retrieval_jobs(id),
    agent TEXT NOT NULL CHECK (btrim(agent) <> ''),
    purpose TEXT NOT NULL CHECK (btrim(purpose) <> ''),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS retrieval_jobs_queue
    ON retrieval_jobs(created_at, id) WHERE status = 'queued';
CREATE INDEX IF NOT EXISTS retrieval_requests_recent
    ON retrieval_requests(created_at DESC, id DESC);

CREATE TABLE IF NOT EXISTS observations (
    observation_id TEXT PRIMARY KEY CHECK (btrim(observation_id) <> ''),
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS requests (
    id BIGSERIAL PRIMARY KEY,
    agent TEXT NOT NULL CHECK (btrim(agent) <> ''),
    criteria JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS events (
    id BIGSERIAL PRIMARY KEY,
    request_id BIGINT NOT NULL REFERENCES requests(id),
    observation_id TEXT REFERENCES observations(observation_id),
    metadata JSONB,
    CHECK ((observation_id IS NULL) = (metadata IS NULL)),
    UNIQUE (request_id, observation_id)
);
CREATE INDEX IF NOT EXISTS requests_recent ON requests(created_at DESC, id DESC);

CREATE OR REPLACE FUNCTION skylog_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Skylog history is append-only';
END;
$$;
CREATE OR REPLACE TRIGGER protect_events BEFORE UPDATE OR DELETE ON events
FOR EACH ROW EXECUTE FUNCTION skylog_immutable();
CREATE OR REPLACE TRIGGER protect_requests BEFORE UPDATE OR DELETE ON requests
FOR EACH ROW EXECUTE FUNCTION skylog_immutable();

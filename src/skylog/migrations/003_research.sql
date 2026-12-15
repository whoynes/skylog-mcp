CREATE TABLE IF NOT EXISTS research_notes (
    id BIGSERIAL PRIMARY KEY,
    agent TEXT NOT NULL,
    request_id BIGINT REFERENCES requests(id),
    note TEXT NOT NULL CHECK (length(btrim(note)) BETWEEN 1 AND 4000),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS tool_log (
    id BIGSERIAL PRIMARY KEY,
    agent TEXT NOT NULL,
    tool TEXT NOT NULL,
    succeeded BOOLEAN NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE OR REPLACE TRIGGER protect_notes BEFORE UPDATE OR DELETE ON research_notes
FOR EACH ROW EXECUTE FUNCTION skylog_immutable();
CREATE OR REPLACE TRIGGER protect_log BEFORE UPDATE OR DELETE ON tool_log
FOR EACH ROW EXECUTE FUNCTION skylog_immutable();

-- Existing notes remain independent. Never infer links from free text.
ALTER TABLE research_notes ADD COLUMN IF NOT EXISTS supersedes_id BIGINT
    REFERENCES research_notes(id) CHECK (supersedes_id < id);

-- Ordinary notes have NULL parents. A concurrent correction cannot fork a chain.
CREATE UNIQUE INDEX IF NOT EXISTS research_notes_one_correction
    ON research_notes(supersedes_id);

-- SAS Lineage — Turso (SQLite) DDL
-- Load target for Tool 2; query surface for Tool 3.
-- Re-runnable: all tables use CREATE TABLE IF NOT EXISTS.

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS tables (
    id              TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    libref          TEXT NOT NULL,
    engine          TEXT NOT NULL,
    path            TEXT NOT NULL,
    layer           TEXT NOT NULL CHECK (layer IN ('RAW', 'ODS', 'STG', 'MART')),
    is_remote       INTEGER NOT NULL DEFAULT 0 CHECK (is_remote IN (0, 1)),
    meta_id         TEXT,
    is_intermediate INTEGER NOT NULL DEFAULT 0 CHECK (is_intermediate IN (0, 1)),
    path_resolved   TEXT NOT NULL DEFAULT '',
    description          TEXT,
    description_evidence TEXT,
    grain                TEXT,  -- JSON list of column names
    grain_evidence       TEXT,
    grain_doubt          TEXT
);

CREATE TABLE IF NOT EXISTS libref_aliases (
    table_id_a  TEXT NOT NULL REFERENCES tables(id),
    table_id_b  TEXT NOT NULL REFERENCES tables(id),
    path        TEXT NOT NULL,
    PRIMARY KEY (table_id_a, table_id_b)
);

CREATE TABLE IF NOT EXISTS columns (
    id          TEXT PRIMARY KEY,
    table_id    TEXT NOT NULL REFERENCES tables(id),
    name        TEXT NOT NULL,
    layer       TEXT NOT NULL CHECK (layer IN ('RAW', 'ODS', 'STG', 'MART')),
    data_type   TEXT NOT NULL,
    nullable    INTEGER NOT NULL DEFAULT 1 CHECK (nullable IN (0, 1)),
    generated_in TEXT NOT NULL DEFAULT '[]',  -- JSON array of job ids
    -- jobs of generated_in that a person's answer put there
    person_confirmed_in TEXT NOT NULL DEFAULT '[]',
    -- as in provenance.json
    stated_by_job TEXT NOT NULL DEFAULT '[]',
    -- NULL when nothing is stated; evidence is as in provenance.json
    format      TEXT,              -- as written, such as DATE9.
    format_evidence TEXT,
    length      INTEGER,           -- bytes SAS stores
    length_evidence TEXT,
    -- what the column means, and where the fact it rests on was seen
    kind        TEXT CHECK (kind IN
                    ('text', 'number', 'date', 'datetime', 'time')),
    kind_evidence TEXT,
    -- the SAS label, without its quotes
    label       TEXT,
    label_evidence TEXT,
    -- 1-based place in the primary key; NULL outside it
    primary_key_position INTEGER
);

CREATE INDEX IF NOT EXISTS idx_columns_table ON columns(table_id);

CREATE TABLE IF NOT EXISTS jobs (
    id                  TEXT PRIMARY KEY,
    name                TEXT NOT NULL,
    flow_id             TEXT,
    frequency           TEXT CHECK (frequency IN ('daily', 'weekly', 'monthly', 'quarterly', 'annual') OR frequency IS NULL),
    frequency_evidence  TEXT,   -- JSON array serialised as text
    owner               TEXT,
    domain              TEXT,
    meta_id             TEXT,
    folder_path         TEXT,
    inputs              TEXT,   -- JSON array of table ids
    outputs             TEXT    -- JSON array of table ids
);

CREATE TABLE IF NOT EXISTS lineage_chain (
    id                      TEXT PRIMARY KEY,
    mart_column_id          TEXT NOT NULL REFERENCES columns(id),
    source_column_id        TEXT NOT NULL REFERENCES columns(id),
    chain_order             INTEGER NOT NULL,
    job_id                  TEXT NOT NULL REFERENCES jobs(id),
    step_name               TEXT NOT NULL,
    step_type               TEXT NOT NULL CHECK (step_type IN (
                                'DATA', 'PROC_SQL', 'PROC_FORMAT',
                                'PROC_SORT', 'SCD2', 'RSUBMIT', 'OTHER'
                            )),
    transformation_logic    TEXT NOT NULL DEFAULT '',
    unmappable_reason       TEXT CHECK (unmappable_reason IN (
                                'macro_unresolved', 'dynamic_column_name',
                                'hand_written_code', 'remote_execution',
                                'step_count_mismatch', 'multi_source'
                            ) OR unmappable_reason IS NULL),
    evidence                TEXT CHECK (evidence IN (
                                'metadata_macro', 'metadata_query',
                                'parsed_sql', 'log_confirmed',
                                'person_confirmed', 'columns_export'
                            ) OR evidence IS NULL),
    hop_id                  TEXT NOT NULL,
    transform_type          TEXT,
    confirmed_by            TEXT NOT NULL DEFAULT '[]',  -- JSON array of evidence
    fed_by                  TEXT NOT NULL DEFAULT '[]',  -- JSON array of hop ids
    no_statement_reason     TEXT CHECK (no_statement_reason IN (
                                'log_origin', 'macro_unresolved', 'no_code'
                            ) OR no_statement_reason IS NULL)
);

CREATE TABLE IF NOT EXISTS table_lineage (
    id                  TEXT PRIMARY KEY,
    source_table_id     TEXT NOT NULL REFERENCES tables(id),
    target_table_id     TEXT NOT NULL REFERENCES tables(id),
    job_id              TEXT NOT NULL REFERENCES jobs(id),
    step_name           TEXT NOT NULL,
    transform_type      TEXT NOT NULL DEFAULT '',
    evidence            TEXT CHECK (evidence IN (
                            'metadata_macro', 'metadata_query',
                            'parsed_sql', 'log_confirmed',
                            'person_confirmed', 'columns_export'
                        ) OR evidence IS NULL)
);

CREATE INDEX IF NOT EXISTS idx_tl_source ON table_lineage(source_table_id);
CREATE INDEX IF NOT EXISTS idx_tl_target ON table_lineage(target_table_id);

CREATE INDEX IF NOT EXISTS idx_lc_mart    ON lineage_chain(mart_column_id, chain_order);
CREATE INDEX IF NOT EXISTS idx_lc_source  ON lineage_chain(source_column_id);
CREATE INDEX IF NOT EXISTS idx_lc_job     ON lineage_chain(job_id);
CREATE INDEX IF NOT EXISTS idx_lc_hop     ON lineage_chain(hop_id);

CREATE TABLE IF NOT EXISTS quality_rules (
    id                      TEXT PRIMARY KEY,
    job_id                  TEXT NOT NULL REFERENCES jobs(id),
    rule_name               TEXT NOT NULL,
    rule_definition         TEXT NOT NULL,
    applies_to_column_id    TEXT REFERENCES columns(id)
);

CREATE INDEX IF NOT EXISTS idx_qr_job     ON quality_rules(job_id);
CREATE INDEX IF NOT EXISTS idx_qr_column  ON quality_rules(applies_to_column_id);

CREATE TABLE IF NOT EXISTS flags (
    id          TEXT PRIMARY KEY,
    ref_id      TEXT NOT NULL,
    reason      TEXT NOT NULL CHECK (reason IN (
                    'macro_unresolved', 'dynamic_column_name',
                    'hand_written_code', 'remote_execution', 'include_by_name',
                    'step_count_mismatch', 'multi_source',
                    'custom_transform_unmapped', 'source_stale',
                    'membership_mismatch', 'job_in_two_flows',
                    'job_not_returned', 'step_disagreement',
                    'libref_alias', 'meta_id_conflict',
                    'unresolved_libref', 'job_name_mismatch',
                    'libref_conflict', 'unstitched_hop',
                    'invariant_violated', 'query_alias_rebound',
                    'multi_writer_temp_column', 'literal_only_temp_table',
                    'write_order_unknown',
                    'unreached_temp_table', 'code_source_mismatch',
                    'log_only_provenance', 'duplicate_job_stem',
                    'inventory_row_skipped', 'kind_conflict',
                    'code_log_disagreement',
                    'columns_export_disagreement'
                )),
    context     TEXT NOT NULL DEFAULT '',
    snippet     TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_flags_ref  ON flags(ref_id);

-- A hop missing from a trail. No row is a hop: lineage_chain holds those.
CREATE TABLE IF NOT EXISTS gaps (
    id                  TEXT PRIMARY KEY,
    job_id              TEXT NOT NULL REFERENCES jobs(id),
    step_name           TEXT NOT NULL,
    table_id            TEXT NOT NULL REFERENCES tables(id),
    column_id           TEXT REFERENCES columns(id),  -- NULL: none is known
    reason              TEXT NOT NULL CHECK (reason IN (
                            'macro_not_supplied', 'step_not_read',
                            'dynamic_column_name', 'no_source_found',
                            'no_statement', 'job_not_supplied'
                        )),
    context             TEXT NOT NULL DEFAULT '',
    macro               TEXT,
    location            TEXT,   -- JSON object
    source_table_ids    TEXT NOT NULL DEFAULT '[]'  -- JSON array; empty: end unknown
);

CREATE INDEX IF NOT EXISTS idx_gaps_column ON gaps(column_id);
CREATE INDEX IF NOT EXISTS idx_gaps_table  ON gaps(table_id);

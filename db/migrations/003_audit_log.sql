-- Every MCP tool call is recorded here (written from M3 on).
CREATE TABLE audit_log (
    id          bigserial PRIMARY KEY,
    ts          timestamptz NOT NULL DEFAULT now(),
    actor       text NOT NULL,
    tool        text NOT NULL,
    args        jsonb NOT NULL,
    result_hash text NOT NULL
);
CREATE INDEX audit_log_ts ON audit_log (ts);

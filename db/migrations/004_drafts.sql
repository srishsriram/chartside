-- Draft notes written by the agent's draft_note tool. A draft is created as
-- 'pending' and only a physician, through the API, moves it to 'approved' or
-- 'rejected'. thread_id points at the LangGraph thread waiting on the decision.
CREATE TABLE drafts (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    patient_id  text NOT NULL REFERENCES patients(id),
    thread_id   text NOT NULL,
    title       text NOT NULL,
    body        text NOT NULL,
    citations   jsonb NOT NULL DEFAULT '[]',
    status      text NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'approved', 'rejected')),
    created_at  timestamptz NOT NULL DEFAULT now(),
    decided_at  timestamptz,
    decided_by  text
);
CREATE INDEX drafts_status_created ON drafts (status, created_at);

-- Flattened FHIR R4 resources from Synthea. Every row carries patient_id so
-- patient scoping is enforced in SQL. Primary keys are FHIR resource ids, which
-- are what citations point to.

CREATE TABLE patients (
    id          text PRIMARY KEY,
    birth_date  date,
    gender      text,
    deceased_at timestamptz
);

CREATE TABLE encounters (
    id          text PRIMARY KEY,
    patient_id  text NOT NULL REFERENCES patients(id),
    status      text,
    class_code  text,
    type_code   text,
    type_display text,
    reason_code text,
    reason_display text,
    start_at    timestamptz,
    end_at      timestamptz
);
CREATE INDEX encounters_patient_start ON encounters (patient_id, start_at);

CREATE TABLE conditions (
    id             text PRIMARY KEY,
    patient_id     text NOT NULL REFERENCES patients(id),
    encounter_id   text,
    code           text,
    code_system    text,
    display        text,
    clinical_status text,
    onset_at       timestamptz,
    abated_at      timestamptz
);
CREATE INDEX conditions_patient_onset ON conditions (patient_id, onset_at);

-- One row per observation value. Observations with components (blood pressure)
-- get one row per component; component_idx is -1 for a plain value.
CREATE TABLE observations (
    id            text NOT NULL,
    component_idx integer NOT NULL DEFAULT -1,
    patient_id    text NOT NULL REFERENCES patients(id),
    encounter_id  text,
    category      text,
    code          text,
    code_system   text,
    display       text,
    value_num     double precision,
    value_text    text,
    unit          text,
    effective_at  timestamptz,
    PRIMARY KEY (id, component_idx)
);
CREATE INDEX observations_patient_code_time ON observations (patient_id, code, effective_at);

CREATE TABLE medication_requests (
    id           text PRIMARY KEY,
    patient_id   text NOT NULL REFERENCES patients(id),
    encounter_id text,
    status       text,
    code         text,
    display      text,
    authored_at  timestamptz
);
CREATE INDEX medication_requests_patient_time ON medication_requests (patient_id, authored_at);

CREATE TABLE document_references (
    id           text PRIMARY KEY,
    patient_id   text NOT NULL REFERENCES patients(id),
    encounter_id text,
    type_display text,
    note_date    timestamptz,
    text         text NOT NULL,
    text_deid    text
);
CREATE INDEX document_references_patient_date ON document_references (patient_id, note_date);

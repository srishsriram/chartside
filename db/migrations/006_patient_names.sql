-- Synthea's invented patient names, for the UI only. No model tool selects this column.
ALTER TABLE patients ADD COLUMN name text;

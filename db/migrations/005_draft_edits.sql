-- A physician can edit a draft before approving it. approved_body is the text
-- that was approved; edited records whether it differs from the model's draft.
ALTER TABLE drafts ADD COLUMN approved_body text;
ALTER TABLE drafts ADD COLUMN edited boolean;

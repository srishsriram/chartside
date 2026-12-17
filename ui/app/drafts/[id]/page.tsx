"use client";

import { diffWords } from "diff";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { getJson, postJson, type Draft } from "@/lib/api";
import { label } from "@/lib/patients";

const PHYSICIAN_KEY = "chartside.physician";

export default function DraftReview() {
  const { id } = useParams<{ id: string }>();
  const [draft, setDraft] = useState<Draft | null>(null);
  const [edited, setEdited] = useState<string | null>(null);
  const [physician, setPhysician] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    getJson<Draft>(`/drafts/${id}`).then(setDraft, (e: Error) => setError(e.message));
  }, [id]);

  useEffect(() => {
    const saved = window.localStorage.getItem(PHYSICIAN_KEY);
    // Reading a browser-only value after mount; the server render has no localStorage.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (saved) setPhysician(saved);
  }, []);

  if (error && !draft) return <p className="banner">Could not load this draft: {error}</p>;
  if (!draft) return <p className="muted">Loading…</p>;

  const pending = draft.status === "pending";
  const original = draft.body;
  const current = pending ? (edited ?? original) : (draft.approved_body ?? original);
  const changed = current !== original;

  const decide = async (decision: "approve" | "reject") => {
    setSaving(true);
    setError(null);
    window.localStorage.setItem(PHYSICIAN_KEY, physician);
    try {
      const body = decision === "approve" && changed ? { physician, body: current } : { physician };
      setDraft(await postJson<Draft>(`/drafts/${id}/${decision}`, body));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <p>
        <Link href="/drafts">← Approval queue</Link>
      </p>
      <h1>{draft.title}</h1>
      <p className="muted">
        Patient <Link href={`/patients/${draft.patient_id}`}>{label(draft.patient_name, draft.patient_id)}</Link> · drafted{" "}
        {new Date(draft.created_at).toLocaleString()} · status <strong>{draft.status}</strong>
        {draft.decided_by && ` by ${draft.decided_by}`}
      </p>
      <div className="columns">
        <section className="card">
          <h2>{pending ? "Edit before approving" : "Approved text"}</h2>
          {pending ? (
            <textarea
              className="editor"
              value={current}
              onChange={(e) => setEdited(e.target.value)}
              aria-label="Draft text"
            />
          ) : (
            <div className="diff">{current}</div>
          )}
        </section>
        <section className="card">
          <h2>Changes from the assistant&apos;s draft</h2>
          {changed ? (
            <div className="diff">
              {diffWords(original, current).map((part, i) =>
                part.added ? (
                  <ins key={i}>{part.value}</ins>
                ) : part.removed ? (
                  <del key={i}>{part.value}</del>
                ) : (
                  <span key={i}>{part.value}</span>
                ),
              )}
            </div>
          ) : (
            <p className="muted">No changes: the text is the assistant&apos;s draft.</p>
          )}
        </section>
      </div>
      {pending && (
        <div className="row">
          <input
            placeholder="Physician name"
            value={physician}
            onChange={(e) => setPhysician(e.target.value)}
            aria-label="Physician name"
          />
          <button disabled={saving || !physician.trim()} onClick={() => void decide("approve")}>
            {changed ? "Approve with edits" : "Approve"}
          </button>
          <button className="danger" disabled={saving || !physician.trim()} onClick={() => void decide("reject")}>
            Reject
          </button>
        </div>
      )}
      {error && <p className="banner">{error}</p>}
    </>
  );
}

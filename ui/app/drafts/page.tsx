"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { getJson, type Draft } from "@/lib/api";

const FILTERS = ["pending", "approved", "rejected"] as const;

export default function ApprovalQueue() {
  const [status, setStatus] = useState<(typeof FILTERS)[number]>("pending");
  const [loaded, setLoaded] = useState<{ status: string; drafts: Draft[] } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getJson<Draft[]>(`/drafts?status=${status}`).then(
      (drafts) => setLoaded({ status, drafts }),
      (e: Error) => setError(e.message),
    );
  }, [status]);

  const drafts = loaded?.status === status ? loaded.drafts : null;

  return (
    <>
      <h1>Approval queue</h1>
      <p className="muted">
        Draft notes written by the assistant. Nothing is added to the chart until a physician approves it.
      </p>
      <div className="row">
        {FILTERS.map((f) => (
          <button key={f} className={f === status ? "" : "secondary"} onClick={() => setStatus(f)}>
            {f}
          </button>
        ))}
      </div>
      {error && <p className="banner">Could not load drafts: {error}</p>}
      {drafts === null ? (
        <p className="muted">Loading…</p>
      ) : drafts.length === 0 ? (
        <p className="muted">No {status} drafts.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Title</th>
              <th>Patient</th>
              <th>Created</th>
              <th>Decided by</th>
            </tr>
          </thead>
          <tbody>
            {drafts.map((d) => (
              <tr key={d.id}>
                <td>
                  <Link href={`/drafts/${d.id}`}>{d.title}</Link>
                  {d.edited && <span className="badge warn">edited</span>}
                </td>
                <td>
                  <Link href={`/patients/${d.patient_id}`}>
                    <code>{d.patient_id.slice(0, 13)}…</code>
                  </Link>
                </td>
                <td>{new Date(d.created_at).toLocaleString()}</td>
                <td>{d.decided_by ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}

"use client";

import { useEffect, useState } from "react";

import { getJson, type Source } from "@/lib/api";

// What a citation points to: the FHIR resource's fields, the cited section inside its
// full (de-identified) note, or the guideline passage with a link to the source.
export function SourceDrawer({
  patientId,
  sourceId,
  onClose,
}: {
  patientId: string;
  sourceId: string;
  onClose: () => void;
}) {
  const [loaded, setLoaded] = useState<{ id: string; source: Source | null; error: string | null }>();

  useEffect(() => {
    let current = true;
    getJson<Source>(`/patients/${patientId}/sources/${encodeURIComponent(sourceId)}`).then(
      (source) => current && setLoaded({ id: sourceId, source, error: null }),
      (e: Error) => current && setLoaded({ id: sourceId, source: null, error: e.message }),
    );
    return () => {
      current = false;
    };
  }, [patientId, sourceId]);

  const ready = loaded?.id === sourceId ? loaded : undefined;

  return (
    <aside className="drawer" aria-label="Cited source">
      <div className="row">
        <strong>Source</strong>
        <code className="muted">{sourceId}</code>
        <button className="secondary" style={{ marginLeft: "auto" }} onClick={onClose}>
          Close
        </button>
      </div>
      {!ready && <p className="muted">Loading…</p>}
      {ready?.error && <p className="banner">Not found for this patient: {ready.error}</p>}
      {ready?.source && <SourceBody source={ready.source} />}
    </aside>
  );
}

function SourceBody({ source }: { source: Source }) {
  if (source.kind === "guideline") {
    const meta = source.metadata ?? {};
    return (
      <>
        <h3>{String(meta.title ?? "Guideline")}</h3>
        <pre>{source.text}</pre>
        {typeof meta.source_url === "string" && (
          <a href={meta.source_url} target="_blank" rel="noreferrer">
            Open the published guideline
          </a>
        )}
      </>
    );
  }
  if (source.kind === "note") {
    return (
      <>
        <h3>
          {source.type_display} · {source.note_date}
        </h3>
        <p className="muted">Cited section</p>
        <pre>{source.text}</pre>
        <p className="muted">Full note (de-identified)</p>
        <pre>{source.note_text}</pre>
      </>
    );
  }
  return (
    <>
      <h3>{source.kind}</h3>
      {(source.rows ?? []).map((row, i) => (
        <table key={i}>
          <tbody>
            {Object.entries(row)
              .filter(([, value]) => value !== null)
              .map(([key, value]) => (
                <tr key={key}>
                  <th>{key}</th>
                  <td>{String(value)}</td>
                </tr>
              ))}
          </tbody>
        </table>
      ))}
    </>
  );
}

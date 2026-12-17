"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { Answer } from "@/components/Answer";
import { SourceDrawer } from "@/components/SourceDrawer";
import { useAgentStream, type Turn } from "@/components/useAgentStream";
import { getJson, type Overview } from "@/lib/api";
import { label } from "@/lib/patients";

const SUMMARY_LABEL = "Summary of the chart";

export default function PatientPage() {
  const { id } = useParams<{ id: string }>();
  const [overview, setOverview] = useState<Overview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [source, setSource] = useState<string | null>(null);
  const { turns, run, busy } = useAgentStream(id);

  useEffect(() => {
    getJson<Overview>(`/patients/${id}/overview`).then(setOverview, (e: Error) => setError(e.message));
  }, [id]);

  const ask = () => {
    const text = question.trim();
    if (!text) return;
    setQuestion("");
    void run("ask", text);
  };

  if (error) return <p className="banner">Could not load this patient: {error}</p>;
  if (!overview) return <p className="muted">Loading…</p>;
  const { patient } = overview;

  return (
    <>
      <h1>{label(patient.name, patient.id)}</h1>
      <p className="muted">
        {patient.gender}, {patient.age_years} years (born {patient.birth_date})
        {patient.deceased_on && `, died ${patient.deceased_on}`}
      </p>
      <div className="columns">
        <section>
          <div className="card">
            <h2>Active problems ({overview.problems.length})</h2>
            <ul>
              {overview.problems.map((p) => (
                <li key={p.id}>
                  {p.display} <span className="muted">since {p.onset ?? "unknown"}</span>
                </li>
              ))}
            </ul>
          </div>
          <div className="card">
            <h2>Active medications ({overview.medications.length})</h2>
            {overview.medications.length === 0 ? (
              <p className="muted">None</p>
            ) : (
              <ul>
                {overview.medications.map((m) => (
                  <li key={m.id}>{m.display}</li>
                ))}
              </ul>
            )}
          </div>
          <div className="card">
            <h2>Timeline (last {overview.encounters.length} visits)</h2>
            <ul className="timeline">
              {overview.encounters.map((e) => (
                <li key={e.id}>
                  <strong>{e.date}</strong> {e.type_display ?? e.class_code}
                  {e.reason_display && <div className="muted">{e.reason_display}</div>}
                </li>
              ))}
            </ul>
          </div>
        </section>
        <section>
          <div className="row">
            <button disabled={busy} onClick={() => void run("summary", SUMMARY_LABEL)}>
              Summarize chart
            </button>
            <span className="muted">Questions usually take a few seconds. A summary can take over a minute.</span>
          </div>
          {turns.map((turn) => (
            <TurnView key={turn.key} turn={turn} onCite={setSource} />
          ))}
          <div className="row">
            <input
              style={{ flex: 1 }}
              placeholder="Ask about this chart"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && !busy && ask()}
              aria-label="Question"
            />
            <button disabled={busy || !question.trim()} onClick={ask}>
              Ask
            </button>
          </div>
        </section>
      </div>
      {source && <SourceDrawer patientId={id} sourceId={source} onClose={() => setSource(null)} />}
    </>
  );
}

function TurnView({ turn, onCite }: { turn: Turn; onCite: (id: string) => void }) {
  const final = turn.final;
  return (
    <div className="card">
      <h2>{turn.question}</h2>
      {turn.statuses.map((status, i) => (
        <p key={i} className="status">
          → {status}
        </p>
      ))}
      <Answer text={final?.answer ?? turn.text} onCite={onCite} />
      {turn.running && <p className="muted">…</p>}
      {final && (
        <p className="muted">
          {final.verified ? (
            <span className="badge ok">citations verified</span>
          ) : (
            <span className="badge warn" title={final.verification}>
              unverified: {final.verification}
            </span>
          )}
          {final.tool_calls_used} tool calls · {(final.timings.elapsed_ms / 1000).toFixed(1)} s
        </p>
      )}
      {turn.draftId && (
        <p className="banner">
          A draft note is waiting for physician approval. <Link href={`/drafts/${turn.draftId}`}>Review it</Link>
        </p>
      )}
      {turn.error && <p className="banner">Request failed: {turn.error}</p>}
    </div>
  );
}

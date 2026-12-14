"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { getJson, type PatientRow } from "@/lib/api";

export default function PatientPicker() {
  const router = useRouter();
  const [patients, setPatients] = useState<PatientRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState("");

  useEffect(() => {
    getJson<PatientRow[]>("/patients").then(setPatients, (e: Error) => setError(e.message));
  }, []);

  const needle = filter.trim().toLowerCase();
  const shown = (patients ?? []).filter(
    (p) => !needle || p.id.includes(needle) || p.gender.startsWith(needle) || String(p.age_years) === needle,
  );

  return (
    <>
      <h1>Patients</h1>
      <div className="row">
        <input
          placeholder="Filter by id, sex or age"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          aria-label="Filter patients"
        />
        <span className="muted">{patients ? `${shown.length} of ${patients.length}` : "Loading…"}</span>
      </div>
      {error && <p className="banner">Could not load patients: {error}</p>}
      <table>
        <thead>
          <tr>
            <th>Patient</th>
            <th>Sex</th>
            <th>Age</th>
            <th>Active problems</th>
            <th>Last visit</th>
          </tr>
        </thead>
        <tbody>
          {shown.map((p) => (
            <tr key={p.id} className="clickable" onClick={() => router.push(`/patients/${p.id}`)}>
              <td>
                <code>{p.id.slice(0, 13)}…</code>
              </td>
              <td>{p.gender}</td>
              <td>{p.age_years}</td>
              <td>{p.active_problems}</td>
              <td>{p.last_visit ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

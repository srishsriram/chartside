// Shapes returned by the chart assistant API (agent/api.py), and small fetch helpers.
// Every call goes through the /api proxy route, so the browser never needs the API's URL.

export type PatientRow = {
  id: string;
  gender: string;
  age_years: number;
  active_problems: number;
  last_visit: string | null;
};

export type Overview = {
  patient: { id: string; birth_date: string; gender: string; age_years: number; deceased_on: string | null };
  problems: { id: string; display: string; onset: string | null }[];
  medications: { id: string; display: string; prescribed_on: string | null }[];
  encounters: {
    id: string;
    date: string;
    class_code: string;
    type_display: string | null;
    reason_display: string | null;
  }[];
};

export type ToolCallLog = { name: string; arguments: string; is_error?: boolean; refused?: boolean };

export type FinalAnswer = {
  request_id: string;
  answer: string;
  citations: string[];
  invalid_citations: string[];
  verified: boolean;
  verification: string;
  tool_calls: ToolCallLog[];
  tool_calls_used: number;
  draft_id: string | null;
  timings: { prompt_ms: number; predicted_ms: number; elapsed_ms: number };
};

export type Draft = {
  id: string;
  patient_id: string;
  thread_id: string;
  title: string;
  body: string;
  citations: string[];
  status: "pending" | "approved" | "rejected";
  created_at: string;
  decided_at: string | null;
  decided_by: string | null;
  approved_body: string | null;
  edited: boolean | null;
};

export type Source = {
  kind: "observation" | "condition" | "medication" | "encounter" | "patient" | "note" | "guideline";
  id: string;
  rows?: Record<string, unknown>[];
  text?: string;
  metadata?: Record<string, unknown>;
  note_id?: string;
  type_display?: string;
  note_date?: string;
  note_text?: string;
};

export async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`/api${path}`, { cache: "no-store" });
  if (!response.ok) throw new Error(`${response.status} ${await response.text()}`);
  return (await response.json()) as T;
}

export async function postJson<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`${response.status} ${await response.text()}`);
  return (await response.json()) as T;
}

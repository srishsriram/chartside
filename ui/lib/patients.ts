// Finding a patient in the list: by name (accents and case ignored), sex or age.

import type { PatientRow } from "./api.ts";

export function plain(text: string): string {
  return text
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase();
}

export function matches(patient: PatientRow, filter: string): boolean {
  const needle = plain(filter.trim());
  if (!needle) return true;
  return (
    plain(patient.name ?? "").includes(needle) ||
    patient.gender === needle ||
    String(patient.age_years) === needle ||
    patient.id.startsWith(needle)
  );
}

/** The name, or a short id for a chart loaded before names were. */
export function label(name: string | null, id: string): string {
  return name ?? `${id.slice(0, 13)}…`;
}

// Splits an answer into text and citation chips. Citations are written as [id] or
// [id, id] after a claim (see agent/citations.py); ids are FHIR resource ids, note
// chunk ids (<uuid>:<n>) or guideline chunk ids (guideline:<slug>:<n>). Brackets
// that hold no id, like a brand name [NuvaRing], stay as text.

export type Segment = { kind: "text"; text: string } | { kind: "cite"; ids: string[] };

const BRACKETS = /\[([^[\]]+)\]/g;
const ID_SHAPE =
  /^(?:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?::\d+)?|guideline:[a-z0-9-]+:\d+)$/;

export function citedIds(group: string): string[] {
  return group
    .split(/[,;\s]+/)
    .map((token) => token.replace(/^(?:id|ref|source)\s*[:=]\s*/i, "").toLowerCase())
    .filter((token) => ID_SHAPE.test(token));
}

export function segments(answer: string): Segment[] {
  const out: Segment[] = [];
  let last = 0;
  for (const match of answer.matchAll(BRACKETS)) {
    const ids = citedIds(match[1]);
    if (ids.length === 0) continue;
    if (match.index > last) out.push({ kind: "text", text: answer.slice(last, match.index) });
    out.push({ kind: "cite", ids });
    last = match.index + match[0].length;
  }
  if (last < answer.length) out.push({ kind: "text", text: answer.slice(last) });
  return out;
}

export function chipLabel(id: string): string {
  if (id.startsWith("guideline:")) {
    const [, slug, n] = id.split(":");
    return `${slug.replace(/^(uspstf|cdc)-/, "$1 ").replace(/-/g, " ")} §${n}`;
  }
  const [uuid, chunk] = id.split(":");
  return chunk === undefined ? `…${uuid.slice(-6)}` : `note …${uuid.slice(-6)}:${chunk}`;
}

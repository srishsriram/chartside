"use client";

import { useCallback, useRef, useState } from "react";

import type { FinalAnswer } from "@/lib/api";
import { readSse } from "@/lib/sse";

export type Turn = {
  key: string;
  question: string;
  statuses: string[];
  text: string;
  final: FinalAnswer | null;
  draftId: string | null;
  error: string | null;
  running: boolean;
};

type Status = { tool: string; arguments: string };

// One streamed agent request (ask or summary): tool status lines, the answer as it is
// written, then the final event with citations and verification.
export function useAgentStream(patientId: string) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const counter = useRef(0);

  const update = (key: string, change: (turn: Turn) => Turn) =>
    setTurns((all) => all.map((turn) => (turn.key === key ? change(turn) : turn)));

  const run = useCallback(
    async (path: "ask" | "summary", question: string) => {
      counter.current += 1;
      const index = `turn-${counter.current}`;
      setTurns((all) => [
        ...all,
        { key: index, question, statuses: [], text: "", final: null, draftId: null, error: null, running: true },
      ]);
      try {
        const response = await fetch(`/api/patients/${patientId}/${path}`, {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify(path === "ask" ? { question } : {}),
        });
        if (!response.ok) throw new Error(`${response.status} ${await response.text()}`);
        for await (const { event, data } of readSse(response)) {
          if (event === "status") {
            const status = data as Status;
            update(index, (t) => ({ ...t, statuses: [...t.statuses, `${status.tool} ${status.arguments}`] }));
          } else if (event === "token") {
            const text = (data as { text: string }).text;
            update(index, (t) => ({ ...t, text: t.text + text }));
          } else if (event === "final") {
            update(index, (t) => ({ ...t, final: data as FinalAnswer }));
          } else if (event === "approval_required") {
            update(index, (t) => ({ ...t, draftId: (data as { draft_id: string }).draft_id }));
          } else if (event === "error") {
            update(index, (t) => ({ ...t, error: (data as { message: string }).message }));
          }
        }
      } catch (e) {
        update(index, (t) => ({ ...t, error: (e as Error).message }));
      } finally {
        update(index, (t) => ({ ...t, running: false }));
      }
    },
    [patientId],
  );

  return { turns, run, busy: turns.some((t) => t.running) };
}

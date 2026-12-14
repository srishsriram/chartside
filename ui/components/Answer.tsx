"use client";

import { chipLabel, segments } from "@/lib/citations";

// The answer text with each citation as a chip that opens its source.
export function Answer({ text, onCite }: { text: string; onCite: (id: string) => void }) {
  return (
    <div className="answer">
      {segments(text).map((segment, i) =>
        segment.kind === "text" ? (
          <span key={i}>{segment.text}</span>
        ) : (
          segment.ids.map((id) => (
            <button key={`${i}-${id}`} className="chip" title={id} onClick={() => onCite(id)}>
              {chipLabel(id)}
            </button>
          ))
        ),
      )}
    </div>
  );
}

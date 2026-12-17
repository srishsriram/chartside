"use client";

import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

import { getJson, type Models } from "@/lib/api";

/** The tested models and the loaded one, re-read on navigation and when the window regains focus. */
export function useModels(): { models: Models | null; error: string | null } {
  const pathname = usePathname();
  const [models, setModels] = useState<Models | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const load = () =>
      getJson<Models>("/models").then(
        (found) => {
          setModels(found);
          setError(null);
        },
        (e: Error) => setError(e.message),
      );
    void load();
    window.addEventListener("focus", load);
    return () => window.removeEventListener("focus", load);
  }, [pathname]);

  return { models, error };
}

"use client";

import Link from "next/link";

import { useModels } from "./useModels";

export function RunningModel() {
  const { models, error } = useModels();
  if (!models && !error) return null;
  const name = error ? null : models?.running_name;
  return (
    <Link href="/models" className={name ? "badge ok" : "badge warn"}>
      {name ? `Model: ${name}` : "No model running"}
    </Link>
  );
}

"use client";

import { useModels } from "@/components/useModels";
import type { ModelCard } from "@/lib/api";

const percent = (value: number) => `${(100 * value).toFixed(0)}%`;
const seconds = (value: number) => (value < 10 ? `${value.toFixed(1)} s` : `${Math.round(value)} s`);

export default function ModelsPage() {
  const { models, error } = useModels();

  return (
    <>
      <h1>Models</h1>
      <p className="muted">
        Every model runs on this computer. Speeds were measured here, on an RTX 3080 Ti (12 GB) with 32 GB of RAM, so
        other computers will differ.
      </p>
      {error && <p className="banner">Could not load the models: {error}</p>}
      {!models && !error && <p className="muted">Loading…</p>}
      {models && !models.running && (
        <p className="banner">
          {models.running_name
            ? `The model server is running ${models.running_name}, which hasn't been tested here.`
            : "No model is running, or it is still loading. Start one with its command below."}
        </p>
      )}
      <div className="models">
        {models?.models.map((card) => (
          <Card key={card.id} card={card} running={card.id === models.running} />
        ))}
      </div>
    </>
  );
}

function Card({ card, running }: { card: ModelCard; running: boolean }) {
  const m = card.measured;
  return (
    <section className={running ? "card running" : "card"}>
      <h2>
        {card.name} {running && <span className="badge ok">running now</span>}
        {card.default && <span className="badge plain">default</span>}
      </h2>
      <p>{card.summary}</p>
      <p>
        <strong>Good at:</strong> {card.good_at}
      </p>
      <p>
        <strong>Weak at:</strong> {card.weak_at}
      </p>

      <h3>Speed on this computer</h3>
      <dl>
        <dt>Simple question</dt>
        <dd>{seconds(m.question_s)}</dd>
        <dt>Chart summary</dt>
        <dd>{seconds(m.summary_s)}</dd>
        <dt>Reading 10 pages (estimate)</dt>
        <dd>{seconds(m.read_ten_pages_s)}</dd>
        <dt>Starting up</dt>
        <dd>{seconds(m.load_s)}</dd>
      </dl>

      <h3>Quality in our tests</h3>
      <dl>
        <dt>Calculator questions correct (of {m.calculator_cases})</dt>
        <dd>{percent(m.calculators)}</dd>
        <dt>Claims backed by their source (of {m.claims})</dt>
        <dd>{percent(m.claims_supported)}</dd>
      </dl>

      <h3>What it needs</h3>
      <dl>
        <dt>Download</dt>
        <dd>{card.download_gb} GB</dd>
        <dt>Graphics memory in use here</dt>
        <dd>{m.gpu_gb_in_use} GB</dd>
        <dt>RAM in use here</dt>
        <dd>{m.ram_gb_in_use} GB</dd>
      </dl>
      <p className="muted">Memory figures are for the whole computer, including Windows.</p>
      <p>
        <strong>Other computers (estimate, not tested):</strong> {card.estimated_needs}
      </p>

      {!running && (
        <>
          <h3>Switch to it</h3>
          <p className="muted">Stop the running model with Ctrl+C in its window, then run:</p>
          <pre>.\models\serve.ps1 -Profile {card.id}</pre>
        </>
      )}
      <p className="muted">Build: {card.build}</p>
    </section>
  );
}

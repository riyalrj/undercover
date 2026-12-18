import type { Step } from "./types";

/** Lay out a record for reading, and leave any other text as it is. */
function readable(detail: string) {
  try {
    return JSON.stringify(JSON.parse(detail), null, 2);
  } catch {
    return detail;
  }
}

function time(step: Step) {
  return new Date(step.created_at).toLocaleTimeString("en-US");
}

export function Steps({ steps }: Readonly<{ steps: Step[] }>) {
  return (
    <section className="panel steps">
      <h2>What the agent did</h2>
      {steps.length === 0 && <p>Nothing yet. Steps appear here as it works.</p>}
      <ol>
        {steps.map((step) => (
          <li key={step.step_id}>
            {step.detail ? (
              <details>
                <summary>
                  {step.title} <time>{time(step)}</time>
                </summary>
                <pre>{readable(step.detail)}</pre>
              </details>
            ) : (
              <p>
                {step.title} <time>{time(step)}</time>
              </p>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}

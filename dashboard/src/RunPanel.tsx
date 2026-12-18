import { getLatestRun, useApi } from "./api";
import { moment } from "./format";
import { StatusMark } from "./StatusMark";
import type { Run } from "./types";

function Facts({ run }: Readonly<{ run: Run }>) {
  const done = run.todos.filter((todo) => todo.status === "done").length;
  return (
    <dl className="facts">
      <div>
        <dt>Items done</dt>
        <dd>
          {done} of {run.todos.length}
        </dd>
      </div>
      <div>
        <dt>Claims in this run</dt>
        <dd>Up to {run.max_claims}</dd>
      </div>
      <div>
        <dt>Started</dt>
        <dd>{moment(run.started_at)}</dd>
      </div>
      {run.finished_at && (
        <div>
          <dt>Finished</dt>
          <dd>{moment(run.finished_at)}</dd>
        </div>
      )}
    </dl>
  );
}

/** The agent's run over the queue: its to-do list, then its summary. */
export function RunPanel() {
  const { data } = useApi(getLatestRun, { live: true });
  if (!data) return null;
  const { run } = data;
  if (!run)
    return (
      <section className="panel run" aria-label="The agent's run">
        <h2>The agent hasn&apos;t run yet</h2>
        <p>Its to-do list appears here when it starts.</p>
      </section>
    );
  return (
    <section className="panel run" aria-label="The agent's run">
      <h2>
        {run.finished_at
          ? "The agent's latest run"
          : "The agent is working the queue"}
      </h2>
      {run.summary && <p className="reason">{run.summary}</p>}
      <Facts run={run} />
      {run.todos.length === 0 && !run.finished_at && (
        <p>It is planning its to-do list.</p>
      )}
      <ol className="todos" aria-label="To-do list">
        {run.todos.map((todo, place) => (
          <li key={place}>
            <span>{todo.content}</span>
            <StatusMark status={todo.status} />
          </li>
        ))}
      </ol>
    </section>
  );
}

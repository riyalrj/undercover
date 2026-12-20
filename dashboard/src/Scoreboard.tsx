import { useState } from "react";
import { listEvaluations, startEvaluation, useApi } from "./api";
import { duration, moment, setName } from "./format";
import { Loading } from "./Loading";
import { Mark } from "./Mark";
import { MEASURES, shortfall } from "./measures";
import { PageHeader } from "./PageHeader";
import { Problem } from "./Problem";
import { StartForm } from "./StartForm";
import type { ClaimSet, EvaluationSummary } from "./types";

/** Each labelled set, whole or just its tiny claims. */
const CHOICES: [ClaimSet, boolean][] = [
  ["evaluation", false],
  ["evaluation", true],
  ["held_out", false],
  ["held_out", true],
];

function NewEvaluation() {
  const [choice, setChoice] = useState(0);
  return (
    <StartForm
      name="an evaluation"
      start={(agents) => {
        const [claimSet, tiny] = CHOICES[choice] ?? CHOICES[0];
        return startEvaluation(agents, claimSet, tiny);
      }}
    >
      <label>
        Claims
        <select
          value={choice}
          onChange={(event) => {
            setChoice(Number(event.target.value));
          }}
        >
          {CHOICES.map(([claimSet, tiny], place) => (
            <option key={place} value={place}>
              {setName(claimSet, tiny)}
            </option>
          ))}
        </select>
      </label>
    </StartForm>
  );
}

function Row({ evaluation }: Readonly<{ evaluation: EvaluationSummary }>) {
  const { run_id, claim_set, tiny, scores, seconds } = evaluation;
  const warning = shortfall(evaluation);
  const worked = `${String(evaluation.claims_worked)} of ${String(evaluation.claims_in_total)} claims`;
  return (
    <tr>
      <th scope="row">
        <a href={`#/evaluations/${String(run_id)}`}>
          {setName(claim_set, tiny)}
        </a>
        <span className="note when">{moment(evaluation.started_at)}</span>
        <span className="note">
          Version {evaluation.version}, {evaluation.model}, reasoning effort{" "}
          {evaluation.reasoning_effort}, {evaluation.agents} at once
          {evaluation.round_id !== null &&
            `, in round ${String(evaluation.round_id)}`}
        </span>
        {warning && <span className="note miss">{warning}</span>}
      </th>
      {scores && seconds !== null ? (
        <>
          {MEASURES.map(([name, read]) => (
            <td key={name} className="amount" data-label={name}>
              {read(scores)}
            </td>
          ))}
          <td className="amount" data-label="Time for the run">
            {duration(seconds)}
          </td>
        </>
      ) : (
        <td colSpan={MEASURES.length + 1} className="progress">
          {evaluation.status === "stopped" ? (
            <Mark color="stopped">
              Stopped after {worked}, so it has no scores
            </Mark>
          ) : (
            <Mark color="in_progress">Working: {worked} so far</Mark>
          )}
        </td>
      )}
    </tr>
  );
}

export function Scoreboard() {
  const { data: evaluations, error } = useApi(listEvaluations, { live: true });
  const newest = evaluations?.[0];
  return (
    <>
      <title>Scoreboard | UnderCover</title>
      <PageHeader title="Scoreboard">
        An evaluation has the agent work copies of claims that our handlers have
        already decided, then compares its decisions with theirs. Decision
        accuracy looks at the decision alone. Accuracy also needs the payout to
        be within a dollar.
      </PageHeader>
      <Problem message={error} />
      {!evaluations && !error && <Loading />}
      <section className="panel" aria-label="Start an evaluation">
        {/* The key starts the form afresh when an evaluation appears or ends. */}
        <NewEvaluation
          key={newest && `${String(newest.run_id)} ${newest.status}`}
        />
      </section>
      {evaluations?.length === 0 && (
        <section className="panel" aria-label="Evaluations">
          <h2>There hasn&apos;t been an evaluation yet</h2>
          <p>Its scores appear here when one finishes.</p>
        </section>
      )}
      {newest && (
        <div className="panel table-panel">
          <table className="rows scoreboard">
            <thead>
              <tr>
                <th scope="col">Evaluation</th>
                {MEASURES.map(([name]) => (
                  <th key={name} scope="col" className="amount">
                    {name}
                  </th>
                ))}
                <th scope="col" className="amount">
                  Time for the run
                </th>
              </tr>
            </thead>
            <tbody>
              {evaluations.map((evaluation) => (
                <Row key={evaluation.run_id} evaluation={evaluation} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

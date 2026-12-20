import { getEvaluation, useApi } from "./api";
import { Fact } from "./Fact";
import {
  DECISION_LABELS,
  cost,
  duration,
  moment,
  money,
  setName,
} from "./format";
import { Loading } from "./Loading";
import { MEASURES, shortfall } from "./measures";
import { PageHeader } from "./PageHeader";
import { Problem } from "./Problem";
import { StatusMark } from "./StatusMark";
import type { ClaimGrade, Decision, EvaluatedClaim, Evaluation } from "./types";

function Facts({ evaluation }: Readonly<{ evaluation: Evaluation }>) {
  const { scores, seconds } = evaluation;
  return (
    <dl className="facts">
      {scores &&
        MEASURES.map(([name, read]) => (
          <Fact key={name} name={name} value={read(scores)} />
        ))}
      {scores && (
        <Fact name="Judge's cost" value={cost(evaluation.judge_cost)} />
      )}
      {seconds !== null && (
        <Fact name="Time for the run" value={duration(seconds)} />
      )}
      <Fact
        name="Claims worked"
        value={`${String(evaluation.claims_worked)} of ${String(evaluation.claims_in_total)}`}
      />
      <Fact name="Claim agents at once" value={evaluation.agents} />
      {evaluation.round_id !== null && (
        <Fact
          name="Part of"
          value={
            <a href={`#/rounds/${String(evaluation.round_id)}`}>
              Round {evaluation.round_id}
            </a>
          }
        />
      )}
      <Fact name="Version" value={evaluation.version} />
      <Fact name="Model" value={evaluation.model} />
      <Fact name="Reasoning effort" value={evaluation.reasoning_effort} />
      <Fact name="Started" value={moment(evaluation.started_at)} />
    </dl>
  );
}

/** Say in words how the agent's answer compares with the handler's. */
function verdict({ correct, decision, handler_decision }: EvaluatedClaim) {
  if (!decision) return "No decision";
  if (correct) return "Right";
  return decision === handler_decision ? "Wrong payout" : "Wrong decision";
}

function Result({ claim }: Readonly<{ claim: EvaluatedClaim }>) {
  if (claim.correct === null) return <StatusMark status={claim.status} />;
  return (
    <span className={claim.correct ? "status" : "status miss"}>
      <span className="mark" aria-hidden="true" />
      {verdict(claim)}
    </span>
  );
}

/** Show the judge's grade, and whether the agent's grounds were the handler's. */
function Graded({ grade }: Readonly<{ grade: ClaimGrade }>) {
  const yesOrNo = (likely: number) => (likely >= 0.5 ? "yes" : "no");
  return (
    <>
      {grade.letter}
      <span className="note">Same grounds: {yesOrNo(grade.same_grounds)}</span>
      <span className="note">Same section: {yesOrNo(grade.same_section)}</span>
    </>
  );
}

function Answer({
  by,
  decision,
  payout,
}: Readonly<{ by: string; decision: Decision | null; payout: number | null }>) {
  return (
    <>
      <td data-label={by}>{decision && DECISION_LABELS[decision]}</td>
      <td className="amount" data-label={`${by}'s payout`}>
        {decision === "approve" && money(payout ?? 0)}
      </td>
    </>
  );
}

function Row({
  claim,
  over,
}: Readonly<{ claim: EvaluatedClaim; over: boolean }>) {
  const missed = claim.correct === false;
  return (
    <tr>
      <th scope="row" className="mono">
        <a href={`#/claims/${claim.claim_id}`}>{claim.copy_of}</a>
      </th>
      <td className="summary">
        {claim.summary}
        {missed && claim.reason && <span className="note">{claim.reason}</span>}
      </td>
      <td data-label="Result">
        <Result claim={claim} />
      </td>
      <Answer by="Agent" decision={claim.decision} payout={claim.payout} />
      <Answer
        by="Handler"
        decision={claim.handler_decision}
        payout={claim.handler_payout}
      />
      <td className="grade" data-label="Grade">
        {claim.grade && <Graded grade={claim.grade} />}
        {!claim.grade && over && "Not graded"}
      </td>
      <td className="amount" data-label="Cost of the mistake">
        {claim.cost_of_mistake ? money(claim.cost_of_mistake) : ""}
      </td>
      <td className="amount" data-label="Model cost">
        {cost(claim.cost)}
      </td>
      <td className="amount" data-label="Time">
        {duration(claim.seconds)}
      </td>
    </tr>
  );
}

function Claims({
  claims,
  over,
}: Readonly<{ claims: EvaluatedClaim[]; over: boolean }>) {
  return (
    <div className="panel table-panel">
      <table className="rows evaluated">
        <thead>
          <tr>
            <th scope="col">Claim</th>
            <th scope="col">Summary</th>
            <th scope="col">Result</th>
            <th scope="col">Agent</th>
            <th scope="col" className="amount">
              Payout
            </th>
            <th scope="col">Handler</th>
            <th scope="col" className="amount">
              Payout
            </th>
            <th scope="col">Grade</th>
            <th scope="col" className="amount">
              Mistake
            </th>
            <th scope="col" className="amount">
              Model cost
            </th>
            <th scope="col" className="amount">
              Time
            </th>
          </tr>
        </thead>
        <tbody>
          {claims.map((claim) => (
            <Row key={claim.claim_id} claim={claim} over={over} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

const STATES = {
  running:
    "The agent is working on this evaluation. Its scores come at the end.",
  stopped:
    "This evaluation was stopped before it finished, so it has no scores.",
  finished: null,
};

export function EvaluationPage({ runId }: Readonly<{ runId: string }>) {
  const { data: evaluation, error } = useApi(getEvaluation, {
    id: runId,
    live: true,
  });
  const claims =
    evaluation && `: ${setName(evaluation.claim_set, evaluation.tiny)}`;
  const state = evaluation && STATES[evaluation.status];
  const warning = evaluation && shortfall(evaluation);
  return (
    <>
      <title>{`Evaluation ${runId} | UnderCover`}</title>
      <PageHeader title={`Evaluation ${runId}${claims ?? ""}`}>
        Each claim that the agent worked, with its decision beside the one our
        handler made.
      </PageHeader>
      <Problem message={error} />
      {!evaluation && !error && <Loading />}
      {evaluation && (
        <>
          <section className="panel run" aria-label="Scores">
            {state && <p>{state}</p>}
            {warning && <p className="problem">{warning}</p>}
            <Facts evaluation={evaluation} />
          </section>
          <Claims
            claims={evaluation.claims}
            over={evaluation.status === "finished"}
          />
        </>
      )}
    </>
  );
}

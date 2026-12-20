import { averageGrade, cost, moment, percent } from "./format";
import { StageMark, VerdictMark } from "./RoundMark";
import { isOpen } from "./rounds";
import type { RoundSummary, Scores } from "./types";

const HEADINGS = [
  "Round",
  "Version tried",
  "Reason",
  "Accuracy",
  "Grade",
  "Verdict",
  "Cost",
];
const NUMBERS = new Set(["Accuracy", "Grade", "Cost"]);

/** A held-out score of the version that was tried, under the one it started from. */
function Score({
  round,
  name,
  write,
}: Readonly<{
  round: RoundSummary;
  name: string;
  write: (scores: Scores) => string;
}>) {
  const { held_out_before: before, held_out_after: after } = round;
  return (
    <td className="amount" data-label={name}>
      {after && write(after)}
      {!after && round.version !== null && !isOpen(round) && "Not evaluated"}
      {before && after && (
        <span className="note mono">from {write(before)}</span>
      )}
    </td>
  );
}

function Verdict({ round }: Readonly<{ round: RoundSummary }>) {
  if (round.kept === null) return <>{!isOpen(round) && "No version tried"}</>;
  return (
    <>
      <VerdictMark kept={round.kept} />
      <span className="note">{round.why}</span>
    </>
  );
}

function Row({ round }: Readonly<{ round: RoundSummary }>) {
  const { round_id, version } = round;
  return (
    <tr>
      <th scope="row">
        <a href={`#/rounds/${String(round_id)}`}>Round {round_id}</a>
        <span className="note when">{moment(round.started_at)}</span>
        <span className="note">
          <StageMark stage={round.stage} />
        </span>
      </th>
      <td data-label="Version tried">
        {version !== null && (
          <>
            <a href={`#/configuration/${String(version)}`}>Version {version}</a>
            <span className="note">
              {round.model}, {round.reasoning_effort}
            </span>
          </>
        )}
      </td>
      <td className="summary">{round.reason}</td>
      <Score
        round={round}
        name="Accuracy"
        write={(scores) => percent(scores.accuracy)}
      />
      <Score
        round={round}
        name="Grade"
        write={(scores) => averageGrade(scores.grade)}
      />
      <td data-label="Verdict">
        <Verdict round={round} />
      </td>
      <td className="amount" data-label="Cost">
        {cost(round.cost)}
      </td>
    </tr>
  );
}

/** Every round, newest first. */
export function RoundsTable({ rounds }: Readonly<{ rounds: RoundSummary[] }>) {
  return (
    <div className="panel table-panel">
      <table className="rows rounds">
        <thead>
          <tr>
            {HEADINGS.map((name) => (
              <th
                key={name}
                scope="col"
                className={NUMBERS.has(name) ? "amount" : undefined}
              >
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rounds.map((round) => (
            <Row key={round.round_id} round={round} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

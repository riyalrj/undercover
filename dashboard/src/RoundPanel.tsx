import { useState } from "react";
import { startRound, stopRound } from "./api";
import { Dialog } from "./Dialog";
import { Fact } from "./Fact";
import { cost, moment, money } from "./format";
import { useHandler } from "./handler";
import { StageMark } from "./RoundMark";
import { STEPS, ending, stepOf } from "./rounds";
import type { Round, RoundSummary } from "./types";

/** Say how far the evaluation in hand has got. */
function progress({ evaluation }: Round) {
  if (!evaluation) return "";
  const { number, claims_worked, claims_in_total } = evaluation;
  return ` Evaluation ${String(number)} of 3 has worked ${String(claims_worked)} of ${String(claims_in_total)} claims.`;
}

/** Say what an open round is doing. */
function doing({ stage, version, based_on, kept, why }: Round) {
  const tried = `Version ${String(version)}`;
  switch (stage) {
    case "first_evaluations":
      return `Version ${String(based_on)} needs scores to compare a change with.`;
    case "change_waiting":
      return "The improver waits until a handler approves or rejects its change.";
    case "evaluations":
      return `${tried} is being tested on both sets of claims.`;
    case "verdict":
      return `${tried} was ${kept ? "kept" : "rolled back"}. ${why ?? ""} The improver is writing its new recipe.`;
    case "recipe_waiting":
      return "The improver waits until a handler approves or rejects its new recipe.";
    default:
      return version === null
        ? "The improver is reading the results and writing a change."
        : "The improver is carrying on with its recipe.";
  }
}

function Steps({ round }: Readonly<{ round: Round }>) {
  const now = stepOf(round);
  const states = STEPS.map((_, place) => {
    if (place === now) return "now";
    return place < now ? "done" : "next";
  });
  return (
    <ol className="stages">
      {STEPS.map((name, place) => (
        <li
          key={name}
          className={states[place]}
          aria-current={place === now ? "step" : undefined}
        >
          <span className="bar" aria-hidden="true" />
          {name}
        </li>
      ))}
    </ol>
  );
}

function Spent({ round }: Readonly<{ round: Round }>) {
  const share = Math.min(1, round.cost / (round.spending_limit || 1));
  return (
    <>
      {cost(round.cost)} of {money(round.spending_limit)}
      <span className="meter" aria-hidden="true">
        <span style={{ width: `${String(share * 100)}%` }} />
      </span>
    </>
  );
}

function StopDialog({
  round,
  onDone,
  onClose,
}: Readonly<{ round: Round; onDone: () => void; onClose: () => void }>) {
  const { round_id, version, kept, based_on } = round;
  const untested = `Version ${String(version)} hasn't had its verdict, so it will be rolled back, and version ${String(based_on)} stays the current one.`;
  const before =
    version === null ? "The current version stays as it is." : untested;
  return (
    <Dialog
      title={`Stop round ${String(round_id)}?`}
      action="Stop the round"
      danger
      onConfirm={() => stopRound(round_id).then(onDone)}
      onClose={onClose}
    >
      <p>
        {kept === null
          ? before
          : `The verdict on version ${String(version)} stands.`}
      </p>
      <p>The work in hand finishes, and no more starts.</p>
    </Dialog>
  );
}

/** The round that is open: where it has got to, and what it has spent. */
export function OpenRound({
  round,
  onDone,
}: Readonly<{ round: Round; onDone: () => void }>) {
  const { can_approve_over_limit } = useHandler();
  const [stopping, setStopping] = useState(false);
  return (
    <section className="panel run" aria-label="The open round">
      <header>
        <h2>Round {round.round_id}</h2>
        {can_approve_over_limit && (
          <button
            type="button"
            className="quiet"
            onClick={() => {
              setStopping(true);
            }}
          >
            Stop the round
          </button>
        )}
      </header>
      <Steps round={round} />
      <p>
        {doing(round)}
        {progress(round)}
      </p>
      <dl className="facts">
        <Fact name="Stage" value={<StageMark stage={round.stage} />} />
        <Fact name="Spent" value={<Spent round={round} />} />
        <Fact name="Works from" value={`Version ${String(round.based_on)}`} />
        <Fact
          name="Follows"
          value={`Recipe version ${String(round.recipe_version)}`}
        />
        <Fact
          name="Started"
          value={`${moment(round.started_at)}, by ${round.started_by}`}
        />
      </dl>
      {stopping && (
        <StopDialog
          round={round}
          onDone={onDone}
          onClose={() => {
            setStopping(false);
          }}
        />
      )}
    </section>
  );
}

/** Start a round when none is open, under how the last one ended. */
export function NoRound({
  last,
  limit,
  onDone,
}: Readonly<{
  last: RoundSummary | undefined;
  limit: number;
  onDone: () => void;
}>) {
  const { can_approve_over_limit } = useHandler();
  const [starting, setStarting] = useState(false);
  return (
    <section className="panel run" aria-label="Start a round">
      <header>
        <h2>{last ? "No round is open" : "There hasn't been a round yet"}</h2>
        {can_approve_over_limit && (
          <button
            type="button"
            onClick={() => {
              setStarting(true);
            }}
          >
            Start a round
          </button>
        )}
      </header>
      <p>
        {last
          ? ending(last)
          : "In a round, the improver reads how the current version did, proposes one change and has it tested. Nothing changes until a handler approves it."}
      </p>
      {starting && (
        <Dialog
          title="Start a round?"
          action="Start a round"
          onConfirm={() => startRound().then(onDone)}
          onClose={() => {
            setStarting(false);
          }}
        >
          <p>
            The improver reads the results and proposes a change for a handler
            to approve. If the current version has no scores yet, it is
            evaluated first.
          </p>
          <p>
            The round can spend up to {money(limit)}. While it works, no
            dispatch or evaluation can start.
          </p>
        </Dialog>
      )}
    </section>
  );
}

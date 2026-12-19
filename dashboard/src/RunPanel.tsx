import type { ReactNode } from "react";
import { getLatestDispatch, startDispatch, useApi } from "./api";
import { cost, duration, moment, money } from "./format";
import { StartForm } from "./StartForm";
import { StatusMark } from "./StatusMark";
import type { Dispatch, RunClaim, RunStatus, Status, Summary } from "./types";

const TITLES: Record<RunStatus, string> = {
  running: "The agent is working the queue",
  finished: "The latest dispatch",
  stopped: "The latest dispatch was stopped",
};

function ClaimLink({ claimId }: Readonly<{ claimId: string }>) {
  return (
    <a className="mono" href={`#/claims/${claimId}`}>
      {claimId}
    </a>
  );
}

function Fact({ name, value }: Readonly<{ name: string; value: ReactNode }>) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>{value}</dd>
    </div>
  );
}

function Facts({ dispatch }: Readonly<{ dispatch: Dispatch }>) {
  const { claims, summary, seconds } = dispatch;
  const open = claims.filter(
    ({ status }) => status === "waiting" || status === "in_progress",
  ).length;
  return (
    <dl className="facts">
      <Fact
        name="Claims worked"
        value={`${String(claims.length - open)} of ${String(claims.length)}`}
      />
      {summary && (
        <>
          <Fact name="Approved" value={summary.approved} />
          <Fact name="Declined" value={summary.declined} />
          <Fact name="Referred" value={summary.referred} />
        </>
      )}
      <Fact name="Model cost" value={cost(dispatch.cost)} />
      {seconds !== null && <Fact name="Time" value={duration(seconds)} />}
      <Fact name="Claim agents at once" value={dispatch.agents} />
      <Fact name="Started" value={moment(dispatch.started_at)} />
    </dl>
  );
}

function Left({
  status,
  claims,
}: Readonly<{
  status: Status;
  claims: { claim_id: string; payout?: number }[];
}>) {
  if (claims.length === 0) return null;
  return (
    <div>
      <dt>
        <StatusMark status={status} />
      </dt>
      {claims.map(({ claim_id, payout }) => (
        <dd key={claim_id}>
          <ClaimLink claimId={claim_id} />
          {payout !== undefined && ` ${money(payout)}`}
        </dd>
      ))}
    </div>
  );
}

/** What is still to do after a dispatch. */
function StillToDo({ summary }: Readonly<{ summary: Summary }>) {
  const named = (ids: string[]) => ids.map((claim_id) => ({ claim_id }));
  return (
    <dl className="left" aria-label="Still to do">
      <Left status="awaiting_sign_off" claims={summary.awaiting_sign_off} />
      <Left status="needs_handler" claims={named(summary.needs_handler)} />
      <Left status="in_progress" claims={named(summary.in_progress)} />
    </dl>
  );
}

function Claims({ claims }: Readonly<{ claims: RunClaim[] }>) {
  return (
    <ol className="run-claims" aria-label="Claims in this dispatch">
      {claims.map((claim) => (
        <li key={claim.claim_id}>
          <span>
            <ClaimLink claimId={claim.claim_id} /> {claim.summary}
          </span>
          <StatusMark status={claim.status} />
        </li>
      ))}
    </ol>
  );
}

/** Start a dispatch, and follow the latest one to its summary. */
export function RunPanel() {
  const { data } = useApi(getLatestDispatch, { live: true });
  if (!data) return null;
  const { dispatch } = data;
  return (
    <section className="panel run" aria-label="The latest dispatch">
      <header>
        <h2>
          {dispatch
            ? TITLES[dispatch.status]
            : "There hasn't been a dispatch yet"}
        </h2>
        {/* The key starts the form afresh when a dispatch appears or ends. */}
        <StartForm
          key={dispatch && `${String(dispatch.run_id)} ${dispatch.status}`}
          name="a dispatch"
          start={startDispatch}
        />
      </header>
      {!dispatch && (
        <p>
          A dispatch works every waiting claim, and carries on with any left in
          progress.
        </p>
      )}
      {dispatch?.status === "stopped" && (
        <p>The next dispatch carries on from where it got to.</p>
      )}
      {dispatch && (
        <>
          <Facts dispatch={dispatch} />
          {dispatch.summary && <StillToDo summary={dispatch.summary} />}
          <Claims claims={dispatch.claims} />
        </>
      )}
    </section>
  );
}

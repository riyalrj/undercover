import { getLatestDispatch, useApi } from "./api";
import { moment } from "./format";
import { StatusMark } from "./StatusMark";
import type { Dispatch, RunClaim, RunStatus } from "./types";

const TITLES: Record<RunStatus, string> = {
  running: "The agent is working the queue",
  finished: "The latest dispatch",
  stopped: "The latest dispatch was stopped",
};

function Facts({ dispatch }: Readonly<{ dispatch: Dispatch }>) {
  return (
    <dl className="facts">
      <div>
        <dt>Claims</dt>
        <dd>{dispatch.claims.length}</dd>
      </div>
      <div>
        <dt>Claim agents at once</dt>
        <dd>{dispatch.agents}</dd>
      </div>
      <div>
        <dt>Started</dt>
        <dd>{moment(dispatch.started_at)}</dd>
      </div>
    </dl>
  );
}

function Claims({ claims }: Readonly<{ claims: RunClaim[] }>) {
  return (
    <ol className="run-claims" aria-label="Claims in this dispatch">
      {claims.map((claim) => (
        <li key={claim.claim_id}>
          <span>
            <a className="mono" href={`#/claims/${claim.claim_id}`}>
              {claim.claim_id}
            </a>{" "}
            {claim.summary}
          </span>
          <StatusMark status={claim.status} />
        </li>
      ))}
    </ol>
  );
}

/** The latest dispatch: its claims, and where each one stands. */
export function RunPanel() {
  const { data } = useApi(getLatestDispatch, { live: true });
  if (!data) return null;
  const { dispatch } = data;
  return (
    <section className="panel run" aria-label="The latest dispatch">
      {dispatch ? (
        <>
          <h2>{TITLES[dispatch.status]}</h2>
          <Facts dispatch={dispatch} />
          <Claims claims={dispatch.claims} />
        </>
      ) : (
        <>
          <h2>There hasn&apos;t been a dispatch yet</h2>
          <p>Its claims appear here when one starts.</p>
        </>
      )}
    </section>
  );
}

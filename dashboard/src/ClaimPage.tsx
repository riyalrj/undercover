import { getClaim, listSteps, useApi } from "./api";
import { DecisionPanel } from "./DecisionPanel";
import { Evidence } from "./Evidence";
import { day, label, money } from "./format";
import { Problem } from "./Problem";
import { StatusMark } from "./StatusMark";
import { Steps } from "./Steps";
import type { Claim } from "./types";

/** A signed-off claim is paid within a few seconds. */
function isBeingPaid({ sign_off, payment }: Claim) {
  return sign_off !== null && payment === null;
}

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const {
    data: claim,
    error,
    refresh,
  } = useApi(getClaim, { id: claimId, live: true, aboutToChange: isBeingPaid });
  const { data: steps } = useApi(listSteps, { id: claimId, live: true });
  return (
    <>
      <title>{`${claimId} | UnderCover`}</title>
      <Problem message={error} />
      {claim && (
        <>
          <h1>{claim.summary}</h1>
          {claim.copy_of && (
            <p className="lead">
              This is a copy of {claim.copy_of.claim_id}, made for{" "}
              <a href={`#/evaluations/${String(claim.copy_of.evaluation_id)}`}>
                evaluation {claim.copy_of.evaluation_id}
              </a>
              . Nothing here affects the real claim.
            </p>
          )}
          <dl className="facts">
            <div>
              <dt>Claim</dt>
              <dd className="mono">{claim.claim_id}</dd>
            </div>
            <div>
              <dt>Status</dt>
              <dd>
                <StatusMark status={claim.status} />
              </dd>
            </div>
            <div>
              <dt>Type</dt>
              <dd>{label(claim.claim_type)}</dd>
            </div>
            <div>
              <dt>Claimed</dt>
              <dd>{money(claim.amount_claimed)}</dd>
            </div>
            <div>
              <dt>Incident</dt>
              <dd>
                {claim.incident_location}, {day(claim.incident_date)}
              </dd>
            </div>
            <div>
              <dt>Filed</dt>
              <dd>{day(claim.submitted_on)}</dd>
            </div>
          </dl>
          <DecisionPanel
            claim={claim}
            latest={steps?.at(-1)}
            onSignedOff={refresh}
          />
          <div className="columns">
            <Evidence claim={claim} />
            <Steps steps={steps ?? []} />
          </div>
        </>
      )}
    </>
  );
}

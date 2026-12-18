import { getClaim, listSteps, useApi } from "./api";
import { DecisionPanel } from "./DecisionPanel";
import { Evidence } from "./Evidence";
import { day, label, money } from "./format";
import { Problem } from "./Problem";
import { StatusMark } from "./StatusMark";
import { Steps } from "./Steps";

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const {
    data: claim,
    error,
    refresh,
  } = useApi(getClaim, { claimId, live: true });
  const { data: steps } = useApi(listSteps, { claimId, live: true });
  return (
    <>
      <title>{`${claimId} | UnderCover`}</title>
      <Problem message={error} />
      {claim && (
        <>
          <h1>{claim.summary}</h1>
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
            latestStep={steps?.at(-1)?.title}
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

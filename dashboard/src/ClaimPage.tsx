import { getClaim, listSteps, useApi } from "./api";
import { DecisionPanel } from "./DecisionPanel";
import { Evidence } from "./Evidence";
import { Fact } from "./Fact";
import { day, label, money } from "./format";
import { Loading } from "./Loading";
import { PageHeader } from "./PageHeader";
import { Problem } from "./Problem";
import { StatusMark } from "./StatusMark";
import { Steps } from "./Steps";
import type { Claim } from "./types";

/** Say what the page shows, and when the claim is only a copy of one. */
function About({ copyOf }: Readonly<{ copyOf: Claim["copy_of"] }>) {
  if (!copyOf)
    return (
      <>
        What the customer sent us, what the agent decided and how it got there.
      </>
    );
  return (
    <>
      This is a copy of {copyOf.claim_id}, made for{" "}
      <a href={`#/evaluations/${String(copyOf.evaluation_id)}`}>
        evaluation {copyOf.evaluation_id}
      </a>
      . Nothing here affects the real claim.
    </>
  );
}

function Facts({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel" aria-label="About this claim">
      <dl className="facts">
        <Fact
          name="Claim"
          value={<span className="mono">{claim.claim_id}</span>}
        />
        <Fact name="Status" value={<StatusMark status={claim.status} />} />
        <Fact name="Type" value={label(claim.claim_type)} />
        <Fact name="Claimed" value={money(claim.amount_claimed)} />
        <Fact
          name="Incident"
          value={`${claim.incident_location}, ${day(claim.incident_date)}`}
        />
        <Fact name="Filed" value={day(claim.submitted_on)} />
      </dl>
    </section>
  );
}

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
      <PageHeader title={claim?.summary ?? claimId}>
        {claim && <About copyOf={claim.copy_of} />}
      </PageHeader>
      <Problem message={error} />
      {!claim && !error && <Loading />}
      {claim && (
        <>
          <Facts claim={claim} />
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

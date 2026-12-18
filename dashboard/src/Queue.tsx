import { listClaims, useApi } from "./api";
import { DECISION_LABELS, STATUS_LABELS, label, money } from "./format";
import { Problem } from "./Problem";
import { RunPanel } from "./RunPanel";
import { StatusMark } from "./StatusMark";
import type { ClaimSummary, Status } from "./types";

const STATUSES = Object.keys(STATUS_LABELS) as Status[];

/** One segment for each claim, in queue order, with the counts as its legend. */
function QueueStrip({ claims }: Readonly<{ claims: ClaimSummary[] }>) {
  return (
    <section className="panel" aria-label="Where the claims stand">
      <div className="strip" aria-hidden="true">
        {claims.map((claim) => (
          <span
            key={claim.claim_id}
            className={`mark ${claim.status}`}
            title={`${claim.claim_id}: ${STATUS_LABELS[claim.status]}`}
          />
        ))}
      </div>
      <ul className="legend">
        {STATUSES.map((status) => (
          <li key={status}>
            <StatusMark status={status} />
            <span className="count">
              {claims.filter((claim) => claim.status === status).length}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Row({ claim }: Readonly<{ claim: ClaimSummary }>) {
  return (
    <tr>
      <th scope="row" className="mono">
        <a href={`#/claims/${claim.claim_id}`}>{claim.claim_id}</a>
      </th>
      <td className="customer">{claim.customer_name}</td>
      <td className="type">{label(claim.claim_type)}</td>
      <td className="summary">{claim.summary}</td>
      <td className="amount">{money(claim.amount_claimed)}</td>
      <td>
        <StatusMark status={claim.status} />
      </td>
      <td className="decision">
        {claim.decision && DECISION_LABELS[claim.decision]}
      </td>
      <td className="amount">
        {claim.decision === "approve" && money(claim.payout ?? 0)}
      </td>
    </tr>
  );
}

export function Queue() {
  const { data: claims, error } = useApi(listClaims, { live: true });
  return (
    <>
      <title>Claims queue | UnderCover</title>
      <h1>Claims queue</h1>
      <Problem message={error} />
      <RunPanel />
      {claims && (
        <>
          <QueueStrip claims={claims} />
          <div className="panel table-panel">
            <table className="queue">
              <thead>
                <tr>
                  <th scope="col">Claim</th>
                  <th scope="col">Customer</th>
                  <th scope="col">Type</th>
                  <th scope="col">Summary</th>
                  <th scope="col" className="amount">
                    Claimed
                  </th>
                  <th scope="col">Status</th>
                  <th scope="col">Decision</th>
                  <th scope="col" className="amount">
                    Payout
                  </th>
                </tr>
              </thead>
              <tbody>
                {claims.map((claim) => (
                  <Row key={claim.claim_id} claim={claim} />
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}

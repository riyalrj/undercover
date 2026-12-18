import { useState } from "react";
import { listHandlers, signOff, useApi } from "./api";
import { money, moment } from "./format";
import { Problem } from "./Problem";
import type { Claim } from "./types";

function SignOffForm({
  claimId,
  payout,
  onSignedOff,
}: Readonly<{ claimId: string; payout: number; onSignedOff: () => void }>) {
  const { data: handlers } = useApi(listHandlers);
  const [handlerId, setHandlerId] = useState("");
  const [problem, setProblem] = useState<string | null>(null);

  return (
    <form
      className="sign-off"
      onSubmit={(event) => {
        event.preventDefault();
        signOff(claimId, handlerId).then(onSignedOff, (error: unknown) => {
          setProblem((error as Error).message);
        });
      }}
    >
      <p>
        This payout is over the approval limit, so it isn&apos;t paid until a
        handler signs off.
      </p>
      <label>
        Your name
        <select
          required
          value={handlerId}
          onChange={(event) => {
            setHandlerId(event.target.value);
          }}
        >
          <option value="">Choose your name</option>
          {handlers
            ?.filter((handler) => handler.can_approve_over_limit)
            .map((handler) => (
              <option key={handler.handler_id} value={handler.handler_id}>
                {handler.name}
              </option>
            ))}
        </select>
      </label>
      <button type="submit">Sign off and pay {money(payout)}</button>
      <Problem message={problem} />
    </form>
  );
}

function headline({ decision, payout }: NonNullable<Claim["outcome"]>) {
  if (decision === "approve") return `Approved for ${money(payout)}`;
  return decision === "decline" ? "Declined" : "Referred to a handler";
}

function paymentState({ payment, status }: Claim) {
  if (payment)
    return `Paid ${money(payment.amount)}, ${moment(payment.paid_at)}`;
  return status === "awaiting_sign_off"
    ? "Waiting for sign-off"
    : "Not paid yet";
}

export function DecisionPanel({
  claim,
  latestStep,
  onSignedOff,
}: Readonly<{
  claim: Claim;
  latestStep: string | undefined;
  onSignedOff: () => void;
}>) {
  const { outcome, sign_off } = claim;
  if (!outcome) {
    const working = claim.status === "in_progress";
    return (
      <section className="panel decision-panel" aria-label="Decision">
        <h2>
          {working ? "The agent is working on this claim" : "No decision yet"}
        </h2>
        <p role="status">
          {working
            ? (latestStep ?? "Starting")
            : "The agent hasn't started this claim."}
        </p>
      </section>
    );
  }
  return (
    <section className="panel decision-panel" aria-label="Decision">
      <h2>{headline(outcome)}</h2>
      <p className="reason">{outcome.reason}</p>
      <dl className="facts">
        <div>
          <dt>Policy section</dt>
          <dd>{outcome.policy_section}</dd>
        </div>
        <div>
          <dt>Decided</dt>
          <dd>{moment(outcome.decided_at)}</dd>
        </div>
        {sign_off && (
          <div>
            <dt>Signed off</dt>
            <dd>
              {sign_off.handler_name}, {moment(sign_off.signed_off_at)}
            </dd>
          </div>
        )}
        {outcome.decision === "approve" && (
          <div>
            <dt>Payment</dt>
            <dd>{paymentState(claim)}</dd>
          </div>
        )}
      </dl>
      {claim.status === "awaiting_sign_off" && (
        <SignOffForm
          claimId={claim.claim_id}
          payout={outcome.payout}
          onSignedOff={onSignedOff}
        />
      )}
    </section>
  );
}

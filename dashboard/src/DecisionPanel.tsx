import { useState } from "react";
import { listHandlers, signOff, useApi } from "./api";
import { money, moment } from "./format";
import { Problem } from "./Problem";
import type { Claim, Step } from "./types";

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
      <button type="submit">Sign off {money(payout)}</button>
      <Problem message={problem} />
    </form>
  );
}

function headline({ decision, payout }: NonNullable<Claim["outcome"]>) {
  if (decision === "approve") return `Approved for ${money(payout)}`;
  return decision === "decline" ? "Declined" : "Referred to a handler";
}

function paymentState({ payment, status, copy_of }: Claim) {
  if (payment)
    return `Paid ${money(payment.amount)}, ${moment(payment.paid_at)}`;
  if (status !== "awaiting_sign_off")
    return "Not paid yet. The agent pays it next.";
  return copy_of
    ? "None. It is over the approval limit, so a real claim would wait for a sign-off here."
    : "Waiting for sign-off";
}

/** What the page says about a claim with no decision, as a heading and a line. */
function undecided({ status, failures }: Claim, latest?: Step) {
  if (status === "in_progress")
    return [
      "The agent is working on this claim",
      latest?.title ?? "Starting",
    ] as const;
  if (status === "needs_handler")
    return [
      "Left for a handler",
      `The agent couldn't finish this claim in ${String(failures)} tries, so a handler needs to decide it.`,
    ] as const;
  return [
    "No decision yet",
    failures
      ? "The agent couldn't finish this claim, so it is back in the queue to be tried again."
      : "The agent hasn't started this claim.",
  ] as const;
}

export function DecisionPanel({
  claim,
  latest,
  onSignedOff,
}: Readonly<{
  claim: Claim;
  latest: Step | undefined;
  onSignedOff: () => void;
}>) {
  const { outcome, sign_off } = claim;
  if (!outcome) {
    const [heading, line] = undecided(claim, latest);
    const failed = claim.status !== "in_progress" && claim.failures > 0;
    return (
      <section className="panel decision-panel" aria-label="Decision">
        <h2>{heading}</h2>
        <p role="status">{line}</p>
        {failed && latest && (
          <dl className="facts">
            <div>
              <dt>What went wrong</dt>
              <dd>{latest.detail}</dd>
            </div>
          </dl>
        )}
      </section>
    );
  }
  return (
    <section className="panel decision-panel" aria-label="Decision">
      <h2>{headline(outcome)}</h2>
      <p className="reason">{outcome.reason}</p>
      <dl className="facts">
        <div>
          <dt>Deciding section</dt>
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
      {claim.status === "awaiting_sign_off" && !claim.copy_of && (
        <SignOffForm
          claimId={claim.claim_id}
          payout={outcome.payout}
          onSignedOff={onSignedOff}
        />
      )}
    </section>
  );
}

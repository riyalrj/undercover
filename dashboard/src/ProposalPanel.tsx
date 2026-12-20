import { useState } from "react";
import { answerProposal } from "./api";
import { Change } from "./Change";
import { Dialog } from "./Dialog";
import { Diff } from "./Diff";
import { useHandler } from "./handler";
import type { Proposal, ProposalKind } from "./types";

const WORDS: Record<
  ProposalKind,
  Record<"title" | "text" | "approving", string>
> = {
  change: {
    title: "The improver proposes a change",
    text: "The instructions",
    approving:
      "It is saved as a new version and tested, once on the evaluation set and twice on the held-out set. It becomes the current version only if our rule keeps it.",
  },
  recipe: {
    title: "The improver proposes a new recipe",
    text: "The recipe",
    approving:
      "The next round follows it. Nothing about the claim agent changes.",
  },
};

interface Answering {
  roundId: number;
  proposal: Proposal;
  onDone: () => void;
  onClose: () => void;
}

function Approve({
  roundId,
  proposal: { number, kind },
  onDone,
  onClose,
}: Readonly<Answering>) {
  return (
    <Dialog
      title={`Approve this ${kind}?`}
      action="Approve"
      onConfirm={() =>
        answerProposal(roundId, number, "approve", "").then(onDone)
      }
      onClose={onClose}
    >
      <p>{WORDS[kind].approving}</p>
    </Dialog>
  );
}

function Reject({
  roundId,
  proposal: { number, kind },
  onDone,
  onClose,
}: Readonly<Answering>) {
  const [reason, setReason] = useState("");
  const reject = async () => {
    if (!reason.trim())
      throw new Error("Say why, so that the improver can do better.");
    await answerProposal(roundId, number, "reject", reason.trim());
    onDone();
  };
  return (
    <Dialog
      title={`Reject this ${kind}?`}
      action="Reject"
      danger
      onConfirm={reject}
      onClose={onClose}
    >
      <p>
        Nothing changes. The improver reads your reason and may propose again.
      </p>
      <label>
        Your reason
        <textarea
          rows={4}
          aria-required
          value={reason}
          onChange={(event) => {
            setReason(event.target.value);
          }}
        />
      </label>
    </Dialog>
  );
}

/** What the improver proposes, for a handler to approve or reject. */
export function ProposalPanel({
  roundId,
  proposal,
  onDone,
}: Readonly<{ roundId: number; proposal: Proposal; onDone: () => void }>) {
  const { can_approve_over_limit } = useHandler();
  const [answer, setAnswer] = useState<"approve" | "reject" | null>(null);
  const { title, text } = WORDS[proposal.kind];
  const answering: Answering = {
    roundId,
    proposal,
    onDone,
    onClose: () => {
      setAnswer(null);
    },
  };
  return (
    <section className="panel run" aria-labelledby="proposal">
      <h2 id="proposal">{title}</h2>
      <p className="reason">{proposal.reason}</p>
      {proposal.kind === "change" && (
        <dl className="facts">
          <Change
            name="Model"
            before={proposal.model_before}
            after={proposal.model}
          />
          <Change
            name="Reasoning effort"
            before={proposal.reasoning_effort_before}
            after={proposal.reasoning_effort}
          />
        </dl>
      )}
      <div>
        <h3>{text}</h3>
        <Diff lines={proposal.changes} />
      </div>
      {can_approve_over_limit && (
        <div className="actions">
          <button
            type="button"
            onClick={() => {
              setAnswer("approve");
            }}
          >
            Approve
          </button>
          <button
            type="button"
            className="quiet"
            onClick={() => {
              setAnswer("reject");
            }}
          >
            Reject
          </button>
        </div>
      )}
      {answer === "approve" && <Approve {...answering} />}
      {answer === "reject" && <Reject {...answering} />}
    </section>
  );
}

import type { RoundSummary, Stage } from "./types";

/** Each stage of a round, with the color of its mark. */
export const STAGES: Record<Stage, [string, string]> = {
  first_evaluations: ["First evaluations", "in_progress"],
  improving: ["Improver working", "in_progress"],
  change_waiting: ["Change waiting for approval", "waiting"],
  evaluations: ["Evaluations", "in_progress"],
  verdict: ["Verdict", "in_progress"],
  recipe_waiting: ["Recipe waiting for approval", "waiting"],
  finished: ["Finished", "finished"],
  stopped: ["Stopped", "stopped"],
};

export const STEPS = [
  "First evaluations",
  "The change",
  "Approval",
  "Evaluations",
  "Verdict",
  "New recipe",
];

/** Say which of the steps an open round has got to. */
export function stepOf({ stage, version, kept }: RoundSummary) {
  if (stage === "improving") {
    if (kept !== null) return 5;
    return version === null ? 1 : 3;
  }
  return [
    "first_evaluations",
    "",
    "change_waiting",
    "evaluations",
    "verdict",
    "recipe_waiting",
  ].indexOf(stage);
}

export function isOpen({ stage }: RoundSummary) {
  return stage !== "finished" && stage !== "stopped";
}

/** Say how a round ended, in a sentence or two. */
export function ending(round: RoundSummary) {
  const { round_id, version, kept, why, problem, stopped_by } = round;
  const name = `Round ${String(round_id)}`;
  const word = kept ? "kept" : "rolled back";
  const verdict = version
    ? ` Version ${String(version)} was ${word}. ${why ?? ""}`
    : "";
  if (stopped_by) return `${name} was stopped by ${stopped_by}.${verdict}`;
  if (problem) return `${name} stopped. ${problem}${verdict}`;
  return `${name} finished.${verdict || " The improver found nothing to change."}`;
}

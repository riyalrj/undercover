import { averageGrade, cost, duration, money, percent } from "./format";
import type { EvaluationSummary, Scores } from "./types";

/** An evaluation's measures, in the order we show them. */
export const MEASURES: [string, (scores: Scores) => string][] = [
  ["Decision accuracy", (scores) => percent(scores.decision_accuracy)],
  ["Accuracy", (scores) => percent(scores.accuracy)],
  ["Average grade", (scores) => averageGrade(scores.grade)],
  ["Cost of mistakes", (scores) => money(scores.cost_of_mistakes)],
  ["Straight-through rate", (scores) => percent(scores.straight_through_rate)],
  ["Model cost per claim", (scores) => cost(scores.model_cost_per_claim)],
  ["Time per claim", (scores) => duration(scores.seconds_per_claim)],
];

/** Write how far a number moved, with its sign and its unit. */
function moved(distance: number, digits: number, unit: string) {
  const size = Math.abs(distance).toFixed(digits);
  if (Number(size) === 0) return "No change";
  return `${distance < 0 ? "-" : "+"}${size}${unit}`;
}

const share = (before: number, after: number) =>
  before ? moved((after / before - 1) * 100, 0, "%") : "";

/** Write how far a measure moved, as our rule compares it, if our rule does. */
export function movement(measure: string, before: Scores, after: Scores) {
  switch (measure) {
    case "Accuracy":
      return moved((after.accuracy - before.accuracy) * 100, 0, " points");
    case "Average grade":
      return before.grade !== null && after.grade !== null
        ? moved(after.grade - before.grade, 2, "")
        : "";
    case "Model cost per claim":
      return share(before.model_cost_per_claim, after.model_cost_per_claim);
    case "Time per claim":
      return share(before.seconds_per_claim, after.seconds_per_claim);
    default:
      return "";
  }
}

/** Warn that the scores count claims that the agent never got to finish. */
export function shortfall(evaluation: EvaluationSummary) {
  const { scores, claims_worked, claims_in_total } = evaluation;
  if (!scores || claims_worked === claims_in_total) return null;
  return `Only ${String(claims_worked)} of ${String(claims_in_total)} claims worked. The rest count as referred.`;
}

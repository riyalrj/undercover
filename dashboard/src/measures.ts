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

/** Warn that the scores count claims that the agent never got to finish. */
export function shortfall(evaluation: EvaluationSummary) {
  const { scores, claims_worked, claims_in_total } = evaluation;
  if (!scores || claims_worked === claims_in_total) return null;
  return `Only ${String(claims_worked)} of ${String(claims_in_total)} claims worked. The rest count as referred.`;
}

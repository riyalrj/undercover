import { cost, duration, money, percent } from "./format";
import type { Scores } from "./types";

/** An evaluation's measures, in the order we show them. */
export const MEASURES: [string, (scores: Scores) => string][] = [
  ["Decision accuracy", (scores) => percent(scores.decision_accuracy)],
  ["Accuracy", (scores) => percent(scores.accuracy)],
  ["Cost of mistakes", (scores) => money(scores.cost_of_mistakes)],
  ["Straight-through rate", (scores) => percent(scores.straight_through_rate)],
  ["Model cost per claim", (scores) => cost(scores.model_cost_per_claim)],
  ["Time per claim", (scores) => duration(scores.seconds_per_claim)],
];

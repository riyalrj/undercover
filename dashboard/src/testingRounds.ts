import { SCORES, SETTINGS, VERSION_2 } from "./testing";
import type { Proposal, Recipe, Round, RoundSummary, Scores } from "./types";

export const AFTER: Scores = { ...SCORES, accuracy: 0.8, grade: 1.5 };

/** A round that has just started. */
export const OPEN: Round = {
  round_id: 5,
  stage: "first_evaluations",
  recipe_version: 1,
  based_on: 1,
  version: null,
  model: null,
  reasoning_effort: null,
  reason: null,
  held_out_before: null,
  held_out_after: null,
  kept: null,
  why: null,
  cost: 0.021,
  spending_limit: 0.5,
  started_by: "Dana Whitfield",
  started_at: "2026-12-19T10:00:00+00:00",
  stopped_by: null,
  ended_at: null,
  problem: null,
  reviews: [],
  settings: SETTINGS,
  evaluation: {
    run_id: 9,
    number: 2,
    claims_worked: 14,
    claims_in_total: 25,
  },
  proposal: null,
};

const CHANGE: Proposal = {
  number: 1,
  kind: "change",
  text: VERSION_2.instructions,
  reason: "It approved a claim that was filed too late.",
  model: "openai/gpt-6-luna",
  model_before: "openai/gpt-6-luna",
  reasoning_effort: "medium",
  reasoning_effort_before: "low",
  changes: VERSION_2.changes,
};

export const CHANGE_WAITING: Round = {
  ...OPEN,
  stage: "change_waiting",
  held_out_before: SCORES,
  evaluation: null,
  proposal: CHANGE,
};

/** The round once a handler has approved its change. */
export const IN_TEST: Round = {
  ...CHANGE_WAITING,
  stage: "evaluations",
  version: 2,
  model: "openai/gpt-6-luna",
  reasoning_effort: "medium",
  reason: CHANGE.reason,
  evaluation: OPEN.evaluation,
  proposal: null,
  reviews: [
    {
      kind: "change",
      proposed_reason: CHANGE.reason,
      decision: "approve",
      reason: "",
      handler_name: "Dana Whitfield",
      reviewed_at: "2026-12-19T10:05:00+00:00",
    },
  ],
};

export const JUDGED: Round = {
  ...IN_TEST,
  stage: "verdict",
  evaluation: null,
  held_out_after: AFTER,
  kept: true,
  why: "Accuracy improved by more than the noise.",
};

export const RECIPE_WAITING: Round = {
  ...JUDGED,
  stage: "recipe_waiting",
  proposal: {
    ...CHANGE,
    number: 2,
    kind: "recipe",
    text: "1. Group the claims.",
    reason: "A rule for a group of claims carries over.",
    model: null,
    model_before: null,
    reasoning_effort: null,
    reasoning_effort_before: null,
    changes: [
      { kind: "added", parts: [{ text: "1. Group them.", changed: false }] },
    ],
  },
};

export const FINISHED: Round = {
  ...JUDGED,
  stage: "finished",
  ended_at: "2026-12-19T10:20:00+00:00",
};

/** A round in which the improver proposed nothing. */
export const NOTHING_TRIED: RoundSummary = {
  ...OPEN,
  round_id: 4,
  stage: "finished",
  ended_at: "2026-12-19T09:00:00+00:00",
};

export const RECIPE_1: Recipe = {
  version: 1,
  current: false,
  recipe: "1. Add a rule for each claim.",
  reason: "The recipe as our team wrote it.",
  proposed_by: "Our team",
  approved_by: null,
  created_at: "2026-12-19T09:00:00+00:00",
  changes: [],
};

export const RECIPE_2: Recipe = {
  ...RECIPE_1,
  version: 2,
  current: true,
  recipe: "1. Add a rule for each group of claims.",
  reason: "A rule for a group of claims carries over.",
  proposed_by: "The improver",
  approved_by: "Dana Whitfield",
  changes: [
    {
      kind: "added",
      parts: [{ text: "1. Add a rule for each group.", changed: false }],
    },
  ],
};

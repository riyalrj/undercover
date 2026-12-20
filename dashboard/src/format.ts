import type { ClaimSet, Decision, Status } from "./types";

export const STATUS_LABELS: Record<Status, string> = {
  waiting: "Waiting",
  in_progress: "In progress",
  awaiting_sign_off: "Waiting for sign-off",
  decided: "Decided",
  needs_handler: "Left for a handler",
};

export const DECISION_LABELS: Record<Decision, string> = {
  approve: "Approved",
  decline: "Declined",
  refer: "Referred",
};

const SET_LABELS: Record<ClaimSet, string> = {
  evaluation: "Evaluation set",
  held_out: "Held-out set",
};

/** Name the claims an evaluation works, such as "Held-out set, tiny claims". */
export function setName(claimSet: ClaimSet, tiny: boolean) {
  return SET_LABELS[claimSet] + (tiny ? ", tiny claims" : "");
}

/** Write a share such as 0.88 as "88%". */
export function percent(share: number) {
  return `${String(Math.round(share * 100))}%`;
}

/** Write an average grade such as 1.848 as "1.85 of 3". */
export function averageGrade(grade: number | null) {
  return grade === null ? "Not graded" : `${grade.toFixed(2)} of 3`;
}

const dollars = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
});

export function money(amount: number) {
  return dollars.format(amount);
}

const modelCost = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 4,
});

/** Write what a model cost, to a hundredth of a cent, so that columns line up. */
export function cost(amount: number) {
  return modelCost.format(amount);
}

/** Write a number of seconds such as 94.6 as "1 min 35 s". */
export function duration(seconds: number) {
  const whole = Math.round(seconds);
  const minutes = Math.floor(whole / 60);
  return minutes > 0
    ? `${String(minutes)} min ${String(whole % 60)} s`
    : `${String(whole)} s`;
}

/** Write a date such as 2026-06-24 as "June 24, 2026". */
export function day(date: string) {
  return new Date(`${date}T00:00:00Z`).toLocaleDateString("en-US", {
    dateStyle: "long",
    timeZone: "UTC",
  });
}

/** Write a moment in the reader's own time zone. */
export function moment(time: string) {
  return new Date(time).toLocaleString("en-US", {
    dateStyle: "long",
    timeStyle: "short",
  });
}

/** Turn a code such as trip_delay into "Trip delay". */
export function label(code: string) {
  const words = code.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

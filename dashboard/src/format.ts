import type { Decision, Status } from "./types";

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
  maximumFractionDigits: 4,
});

/** Write what a model cost, which can be a fraction of a cent. */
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

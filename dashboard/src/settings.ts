import { money } from "./format";
import type { NewSettings } from "./types";

/** How a kind of number is typed in, beside its unit. Shares are typed as percents. */
export const UNITS = {
  dollars: { scale: 1, max: undefined, step: 0.01, before: "$", after: "" },
  percent: { scale: 100, max: 100, step: 1, before: "", after: "%" },
  points: { scale: 100, max: 100, step: 1, before: "", after: "points" },
  change: { scale: 100, max: 1000, step: 1, before: "", after: "%" },
  grade: { scale: 1, max: 3, step: 0.05, before: "", after: "of 3" },
  part: { scale: 1, max: 3, step: 0.05, before: "", after: "of a grade" },
  agents: { scale: 1, max: 25, step: 1, before: "", after: "agents" },
};

export interface Field {
  /** Where the number is, such as noise.accuracy. */
  path: string;
  label: string;
  unit: keyof typeof UNITS;
}

export const APPROVAL_LIMIT: Field = {
  path: "payout_approval_limit",
  label: "Approval limit",
  unit: "dollars",
};
export const FOR_THE_IMPROVER: [Field, string][] = [
  [
    {
      path: "objectives.accuracy",
      label: "Objective: least accuracy",
      unit: "percent",
    },
    "A version that scores less on the held-out claims is rolled back.",
  ],
  [
    {
      path: "objectives.grade",
      label: "Objective: least average grade",
      unit: "grade",
    },
    "The judge's grade on the held-out claims, from 0 for an F to 3 for an A.",
  ],
  [
    {
      path: "round_spending_limit",
      label: "Spending limit for each round",
      unit: "dollars",
    },
    "Covers the improver, its evaluations and the judge.",
  ],
  [
    { path: "agents", label: "Claim agents at once", unit: "agents" },
    "How many claims an evaluation in a round works at the same time.",
  ],
];
export const OBJECTIVES = FOR_THE_IMPROVER.map(([field]) => field).slice(0, 2);
const MEASURES = [
  ["accuracy", "Accuracy", "points"],
  ["grade", "Average grade", "part"],
  ["cost_per_claim", "Model cost per claim", "change"],
  ["seconds_per_claim", "Time per claim", "change"],
] as const;
/** Each measure, with its noise and then its tolerance. */
export const MARGINS = MEASURES.map(([name, measure, unit]) => ({
  measure,
  fields: ["noise", "tolerance"].map((group): Field => {
    const label = `${measure}, ${group}`;
    return { path: `${group}.${name}`, label, unit };
  }),
}));
const FIELDS = [
  APPROVAL_LIMIT,
  ...FOR_THE_IMPROVER.map(([field]) => field),
  ...MARGINS.flatMap(({ fields }) => fields),
];

type Numbers = Record<string, number>;

/** Find the part of the settings that holds a number, and the number's name in it. */
function find(settings: NewSettings, path: string): [Numbers, string] {
  const groups = settings as unknown as Record<string, Numbers>;
  const [group, name] = path.split(".");
  return name ? [groups[group], name] : [settings as unknown as Numbers, group];
}

/** Return a setting as it is typed in, such as 60 for a share of 0.6. */
export function read(settings: NewSettings, { path, unit }: Field) {
  const [numbers, name] = find(settings, path);
  return Number((numbers[name] * UNITS[unit].scale).toFixed(6));
}

/** Write a setting as it is typed in. Dollars and grades have two decimals. */
export function typed(settings: NewSettings, field: Field) {
  const value = read(settings, field);
  return UNITS[field.unit].step < 1 ? value.toFixed(2) : String(value);
}

/** Read the settings back from the form. */
export function fromForm(settings: NewSettings, form: FormData) {
  const changed = structuredClone(settings);
  for (const { path, unit } of FIELDS) {
    const [numbers, name] = find(changed, path);
    numbers[name] = Number(form.get(path)) / UNITS[unit].scale;
  }
  return changed;
}

/** Write a setting with its unit, such as "60%". */
export function written(settings: NewSettings, field: Field) {
  if (field.unit === "dollars") return money(read(settings, field));
  const { after } = UNITS[field.unit];
  return `${typed(settings, field)}${after === "%" ? "" : " "}${after}`;
}

/** List what differs between two sets of settings, as a name and both values. */
export function differences(before: NewSettings, after: NewSettings) {
  return FIELDS.filter(
    (field) => read(before, field) !== read(after, field),
  ).map((field) => ({
    label: field.label,
    from: written(before, field),
    to: written(after, field),
  }));
}

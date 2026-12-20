import { Mark } from "./Mark";
import { STAGES } from "./rounds";
import type { Stage } from "./types";

/** The stage of a round, as a color and a word. */
export function StageMark({ stage }: Readonly<{ stage: Stage }>) {
  const [name, color] = STAGES[stage];
  return <Mark color={color}>{name}</Mark>;
}

/** Our rule's verdict on the version that a round tried. */
export function VerdictMark({ kept }: Readonly<{ kept: boolean }>) {
  return kept ? (
    <Mark color="current">Kept</Mark>
  ) : (
    <Mark color="rolled_back">Rolled back</Mark>
  );
}

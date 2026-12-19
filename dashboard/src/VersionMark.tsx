import { Mark } from "./Mark";
import type { VersionStatus } from "./types";

const VERSION_LABELS: Record<VersionStatus, string> = {
  current: "Current",
  in_test: "Being tested",
  replaced: "Replaced",
  rolled_back: "Rolled back",
};

/** What became of a version, as a color and a word. */
export function VersionMark({ status }: Readonly<{ status: VersionStatus }>) {
  return <Mark color={status}>{VERSION_LABELS[status]}</Mark>;
}

import { Mark } from "./Mark";
import type { VersionStatus } from "./types";
import { VERSION_LABELS } from "./versions";

/** What became of a version, as a color and a word. */
export function VersionMark({ status }: Readonly<{ status: VersionStatus }>) {
  return <Mark color={status}>{VERSION_LABELS[status]}</Mark>;
}

import type { VersionStatus } from "./types";

/** What became of a version of the claim agent's configuration. */
export const VERSION_LABELS: Record<VersionStatus, string> = {
  current: "Current",
  in_test: "Being tested",
  replaced: "Replaced",
  rolled_back: "Rolled back",
};

import { STATUS_LABELS } from "./format";
import type { Status } from "./types";

export function StatusMark({ status }: Readonly<{ status: Status }>) {
  return (
    <span className="status">
      <span className={`mark ${status}`} aria-hidden="true" />
      {STATUS_LABELS[status]}
    </span>
  );
}

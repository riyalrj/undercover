import { STATUS_LABELS, TODO_LABELS } from "./format";
import type { Status, TodoStatus } from "./types";

const LABELS = { ...STATUS_LABELS, ...TODO_LABELS };

export function StatusMark({
  status,
}: Readonly<{ status: Status | TodoStatus }>) {
  return (
    <span className="status">
      <span className={`mark ${status}`} aria-hidden="true" />
      {LABELS[status]}
    </span>
  );
}

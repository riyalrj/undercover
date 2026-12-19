import { STATUS_LABELS } from "./format";
import { Mark } from "./Mark";
import type { Status } from "./types";

export function StatusMark({ status }: Readonly<{ status: Status }>) {
  return <Mark color={status}>{STATUS_LABELS[status]}</Mark>;
}

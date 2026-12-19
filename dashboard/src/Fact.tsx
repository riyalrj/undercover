import type { ReactNode } from "react";

/** One named value in a list of facts. */
export function Fact({
  name,
  value,
}: Readonly<{ name: string; value: ReactNode }>) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>{value}</dd>
    </div>
  );
}

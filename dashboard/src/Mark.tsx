import type { ReactNode } from "react";

/** A status as a color and a word. The color is a class in styles.css. */
export function Mark({
  color,
  children,
}: Readonly<{ color: string; children: ReactNode }>) {
  return (
    <span className="status">
      <span className={`mark ${color}`} aria-hidden="true" />
      {children}
    </span>
  );
}

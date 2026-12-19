import type { ReactNode } from "react";

/** A page's title, and a sentence or two on what the page is for. */
export function PageHeader({
  title,
  children,
}: Readonly<{ title: string; children?: ReactNode }>) {
  return (
    <header className="page-header">
      <h1>{title}</h1>
      {children && <p className="lead">{children}</p>}
    </header>
  );
}

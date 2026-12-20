import type { ReactNode } from "react";

/**
 * A page's title, and a sentence or two on what the page is for. A page that belongs
 * to a list has a link back to it, as an address and a name.
 */
export function PageHeader({
  title,
  back,
  children,
}: Readonly<{
  title: string;
  back?: [string, string];
  children?: ReactNode;
}>) {
  return (
    <div className="page-header">
      {back && (
        <a className="back" href={back[0]}>
          {back[1]}
        </a>
      )}
      <h1>{title}</h1>
      {children && <p className="lead">{children}</p>}
    </div>
  );
}

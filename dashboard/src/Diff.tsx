import type { DiffLine } from "./types";

const SIGNS = { added: "Added: ", removed: "Removed: ", same: "", gap: "" };

/** What changed between two texts, with the changed words of each line marked. */
export function Diff({ lines }: Readonly<{ lines: DiffLine[] }>) {
  if (lines.length === 0) return <p>The text is the same in both.</p>;
  return (
    <ol className="diff">
      {lines.map(({ kind, parts }, place) => (
        <li key={place} className={kind}>
          <span className="hidden">{SIGNS[kind]}</span>
          {parts.map(({ text, changed }, part) =>
            changed ? <mark key={part}>{text}</mark> : text,
          )}
        </li>
      ))}
    </ol>
  );
}

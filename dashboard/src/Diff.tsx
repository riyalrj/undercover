import type { DiffLine } from "./types";

const SIGNS = { added: "Added: ", removed: "Removed: ", same: "", gap: "" };

/** Show a list's dash as a bullet, as a dash looks like the sign of a removal. */
const bulleted = (text: string) => text.replace(/^(\s*)[-*] /, "$1\u2022 ");

const isEmpty = ({ kind, parts }: DiffLine) =>
  kind === "same" && parts.every(({ text }) => !text.trim());

/** What changed between two texts, with the changed words of each line marked. */
export function Diff({ lines }: Readonly<{ lines: DiffLine[] }>) {
  if (lines.length === 0) return <p>The text is the same in both.</p>;
  const shown = lines
    .filter((line) => !isEmpty(line))
    .map(({ kind, parts: [first, ...others] }) => ({
      kind,
      parts: [{ ...first, text: bulleted(first.text) }, ...others],
    }));
  return (
    <ol className="diff">
      {shown.map(({ kind, parts }, place) => (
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

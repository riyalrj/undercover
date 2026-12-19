import { useEffect, useSyncExternalStore } from "react";
import { ClaimPage } from "./ClaimPage";
import { EvaluationPage } from "./EvaluationPage";
import { InstructionsPage } from "./InstructionsPage";
import { Queue } from "./Queue";
import { Scoreboard } from "./Scoreboard";

function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => {
    window.removeEventListener("hashchange", onChange);
  };
}

function page(hash: string) {
  if (hash === "#/instructions") return <InstructionsPage />;
  if (hash === "#/scoreboard") return <Scoreboard />;
  const runId = /^#\/evaluations\/(\d+)$/.exec(hash)?.[1];
  if (runId) return <EvaluationPage key={runId} runId={runId} />;
  const claimId = /^#\/claims\/([\w-]+)$/.exec(hash)?.[1];
  return claimId ? <ClaimPage key={claimId} claimId={claimId} /> : <Queue />;
}

/** Say which link a page belongs under. An evaluation's copies end in its number. */
function section(hash: string) {
  if (hash === "#/instructions") return hash;
  const evaluating = /^#\/(?:scoreboard|evaluations|claims\/[\w-]+-E\d+$)/;
  return evaluating.test(hash) ? "#/scoreboard" : "#/";
}

const LINKS = [
  ["#/", "Queue"],
  ["#/scoreboard", "Scoreboard"],
  ["#/instructions", "Instructions"],
];

export function App() {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash);

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [hash]);

  return (
    <>
      <header className="top">
        <a className="wordmark" href="#/">
          UnderCover
        </a>
        <nav aria-label="Main">
          {LINKS.map(([href, name]) => (
            <a
              key={href}
              href={href}
              aria-current={href === section(hash) ? "page" : undefined}
            >
              {name}
            </a>
          ))}
        </nav>
      </header>
      <main>{page(hash)}</main>
    </>
  );
}

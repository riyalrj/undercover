import { useEffect, useSyncExternalStore } from "react";
import { ClaimPage } from "./ClaimPage";
import { InstructionsPage } from "./InstructionsPage";
import { Queue } from "./Queue";

function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => {
    window.removeEventListener("hashchange", onChange);
  };
}

function page(hash: string) {
  if (hash === "#/instructions") return <InstructionsPage />;
  const claimId = /^#\/claims\/([\w-]+)$/.exec(hash)?.[1];
  return claimId ? <ClaimPage key={claimId} claimId={claimId} /> : <Queue />;
}

export function App() {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash);
  const onInstructions = hash === "#/instructions";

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
          <a href="#/" aria-current={onInstructions ? undefined : "page"}>
            Queue
          </a>
          <a
            href="#/instructions"
            aria-current={onInstructions ? "page" : undefined}
          >
            Instructions
          </a>
        </nav>
      </header>
      <main>{page(hash)}</main>
    </>
  );
}

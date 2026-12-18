import { useSyncExternalStore } from "react";
import { InstructionsPage } from "./InstructionsPage";
import { Queue } from "./Queue";

function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => {
    window.removeEventListener("hashchange", onChange);
  };
}

export function App() {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash);
  const onInstructions = hash === "#/instructions";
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
      <main>{onInstructions ? <InstructionsPage /> : <Queue />}</main>
    </>
  );
}

import { useEffect, useSyncExternalStore, type ReactNode } from "react";
import { getMe, useApi } from "./api";
import { signOut, useSignedIn } from "./auth";
import { ClaimPage } from "./ClaimPage";
import { EvaluationPage } from "./EvaluationPage";
import { HandlerContext } from "./handler";
import { InstructionsPage } from "./InstructionsPage";
import { Problem } from "./Problem";
import { Queue } from "./Queue";
import { Scoreboard } from "./Scoreboard";
import { SignInPage } from "./SignInPage";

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

function Navigation({ hash }: Readonly<{ hash: string }>) {
  return (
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
  );
}

function Top({
  name,
  children,
}: Readonly<{ name?: string; children?: ReactNode }>) {
  return (
    <header className="top">
      <a className="wordmark" href="#/">
        UnderCover
      </a>
      {children}
      <div className="signed-in">
        {name && <span>{name}</span>}
        <button type="button" className="quiet" onClick={signOut}>
          Sign out
        </button>
      </div>
    </header>
  );
}

/** Every page, for the handler who is signed in. */
function Dashboard() {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash);
  const { data: handler, error } = useApi(getMe);

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [hash]);

  if (!handler)
    return (
      <>
        <Top />
        <main>
          <Problem message={error} />
        </main>
      </>
    );
  return (
    <HandlerContext value={handler}>
      <Top name={handler.name}>
        <Navigation hash={hash} />
      </Top>
      <main>{page(hash)}</main>
    </HandlerContext>
  );
}

export function App() {
  const userId = useSignedIn();
  if (userId === undefined) return null;
  return userId === null ? <SignInPage /> : <Dashboard key={userId} />;
}

import { useEffect, useSyncExternalStore, type ReactNode } from "react";
import { getMe, useApi } from "./api";
import { signOut, useSignedIn } from "./auth";
import { ClaimPage } from "./ClaimPage";
import { ConfigurationPage, VersionPage } from "./ConfigurationPage";
import { EvaluationPage } from "./EvaluationPage";
import { HandlerContext } from "./handler";
import { ImprovementPage } from "./ImprovementPage";
import { Loading } from "./Loading";
import { Problem } from "./Problem";
import { Queue } from "./Queue";
import { RecipePage } from "./RecipePages";
import { RoundPage } from "./RoundPage";
import { Scoreboard } from "./Scoreboard";
import { SettingsPage } from "./SettingsPage";
import { SignInPage } from "./SignInPage";

function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => {
    window.removeEventListener("hashchange", onChange);
  };
}

/** Find the page at an address such as #/claims/CLM-1001. */
function page(hash: string) {
  const [, name, id] = hash.split("/");
  if (name === "claims" && id) return <ClaimPage key={id} claimId={id} />;
  if (name === "scoreboard") return <Scoreboard />;
  if (name === "evaluations" && id)
    return <EvaluationPage key={id} runId={id} />;
  if (name === "improvement") return <ImprovementPage />;
  if (name === "rounds" && id) return <RoundPage key={id} id={id} />;
  if (name === "recipes" && id) return <RecipePage key={id} id={id} />;
  if (name === "configuration")
    return id ? <VersionPage key={id} id={id} /> : <ConfigurationPage />;
  if (name === "settings") return <SettingsPage />;
  return <Queue />;
}

const LINKS = [
  ["#/", "Queue"],
  ["#/scoreboard", "Scoreboard"],
  ["#/improvement", "Improvement"],
  ["#/configuration", "Configuration"],
  ["#/settings", "Settings"],
];

/** Say which link a page belongs under. An evaluation's copies end in its number. */
function section(hash: string) {
  if (/^#\/(?:evaluations|claims\/[\w-]+-E\d+$)/.test(hash))
    return "#/scoreboard";
  if (/^#\/(?:rounds|recipes)/.test(hash)) return "#/improvement";
  const [, ...others] = LINKS.map(([href]) => href);
  return others.find((href) => hash.startsWith(href)) ?? "#/";
}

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
          {!error && <Loading />}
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

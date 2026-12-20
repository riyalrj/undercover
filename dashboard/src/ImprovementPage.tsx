import {
  getRound,
  getSettings,
  listConfigurations,
  listRecipes,
  listRounds,
  useApi,
} from "./api";
import { useHandler } from "./handler";
import { Loading } from "./Loading";
import { PageHeader } from "./PageHeader";
import { Problem } from "./Problem";
import { ProposalPanel } from "./ProposalPanel";
import { RecipesTable } from "./RecipePages";
import { NoRound, OpenRound } from "./RoundPanel";
import { Reviews } from "./RoundPage";
import { RoundsTable } from "./RoundsTable";
import { isOpen } from "./rounds";
import { ScoreCharts } from "./ScoreCharts";
import type { RoundSummary, Settings } from "./types";

/** The open round as it happens, with the proposal that waits for a handler. */
function Current({ id, onOver }: Readonly<{ id: string; onOver: () => void }>) {
  const { data: round, error, refresh } = useApi(getRound, { id, live: true });
  const onDone = () => {
    refresh();
    onOver();
  };
  return (
    <>
      <Problem message={error} />
      {!round && !error && <Loading />}
      {round && <OpenRound round={round} onDone={onDone} />}
      {round?.proposal && (
        <ProposalPanel
          key={round.proposal.number}
          roundId={round.round_id}
          proposal={round.proposal}
          onDone={onDone}
        />
      )}
      {round && round.reviews.length > 0 && <Reviews reviews={round.reviews} />}
    </>
  );
}

/** How the versions have scored, and every round and recipe behind them. */
function History({
  rounds,
  settings,
}: Readonly<{ rounds: RoundSummary[]; settings: Settings }>) {
  const versions = useApi(listConfigurations, { live: true });
  const recipes = useApi(listRecipes, { live: true });
  const problem = versions.error ?? recipes.error;
  if (!versions.data || !recipes.data)
    return problem ? <Problem message={problem} /> : <Loading />;
  return (
    <>
      <ScoreCharts versions={versions.data} objectives={settings.objectives} />
      {rounds.length > 0 && (
        <>
          <h2>Rounds so far</h2>
          <RoundsTable rounds={rounds} />
        </>
      )}
      <h2>The improver&apos;s recipe</h2>
      <RecipesTable recipes={recipes.data} />
    </>
  );
}

export function ImprovementPage() {
  const { can_approve_over_limit } = useHandler();
  const { data: rounds, error, refresh } = useApi(listRounds, { live: true });
  const { data: settings } = useApi(getSettings);
  const newest = rounds?.[0];
  return (
    <>
      <title>Improvement | UnderCover</title>
      <PageHeader title="Improvement">
        The improver proposes better versions of the claim agent. A handler
        approves each change, and our rule keeps it or rolls it back on claims
        that the improver never sees.
      </PageHeader>
      <Problem message={error} />
      {!(rounds && settings) && !error && <Loading />}
      {!can_approve_over_limit && (
        <p className="panel">
          You can follow the rounds here, but you can&apos;t start or stop one,
          or approve what the improver proposes. That needs a handler who can
          sign off payouts over the limit.
        </p>
      )}
      {newest && isOpen(newest) && (
        <Current
          key={newest.round_id}
          id={String(newest.round_id)}
          onOver={refresh}
        />
      )}
      {rounds && settings && !(newest && isOpen(newest)) && (
        <NoRound
          last={newest}
          limit={settings.round_spending_limit}
          onDone={refresh}
        />
      )}
      {rounds && settings && <History rounds={rounds} settings={settings} />}
    </>
  );
}

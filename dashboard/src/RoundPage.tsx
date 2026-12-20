import { getRound, useApi } from "./api";
import { Fact } from "./Fact";
import { cost, moment, money } from "./format";
import { Loading } from "./Loading";
import { Mark } from "./Mark";
import { MEASURES, movement } from "./measures";
import { PageHeader } from "./PageHeader";
import { Problem } from "./Problem";
import { StageMark, VerdictMark } from "./RoundMark";
import { ending, isOpen } from "./rounds";
import { MARGINS, OBJECTIVES, written } from "./settings";
import type { Review, Round, RoundSettings } from "./types";

const VersionLink = ({ version }: Readonly<{ version: number }>) => (
  <a href={`#/configuration/${String(version)}`}>Version {version}</a>
);

function Facts({ round }: Readonly<{ round: Round }>) {
  const { recipe_version, ended_at } = round;
  const recipe = String(recipe_version);
  return (
    <section className="panel run" aria-label="About this round">
      {!isOpen(round) && <p>{ending(round)}</p>}
      <dl className="facts">
        <Fact name="Stage" value={<StageMark stage={round.stage} />} />
        <Fact
          name="Worked from"
          value={<VersionLink version={round.based_on} />}
        />
        <Fact
          name="Followed"
          value={<a href={`#/recipes/${recipe}`}>Recipe version {recipe}</a>}
        />
        <Fact
          name="Spent"
          value={`${cost(round.cost)} of ${money(round.spending_limit)}`}
        />
        <Fact name="Started by" value={round.started_by} />
        <Fact name="Started" value={moment(round.started_at)} />
        {ended_at && <Fact name="Ended" value={moment(ended_at)} />}
      </dl>
    </section>
  );
}

/** What our rule allows a measure, in small text beside how far it moved. */
function Margin({
  settings,
  measure,
}: Readonly<{ settings: RoundSettings; measure: string }>) {
  const margin = MARGINS.find((each) => each.measure === measure);
  if (!margin) return null;
  const [noise, tolerance] = margin.fields.map((field) =>
    written(settings, field),
  );
  return (
    <span className="note">
      Noise {noise}, tolerance {tolerance}
    </span>
  );
}

/** The version that a round tried, with its held-out scores beside the old ones. */
function Tried({
  round,
  version,
}: Readonly<{ round: Round; version: number }>) {
  const { held_out_before: before, held_out_after: after, kept } = round;
  return (
    <section className="panel run" aria-labelledby="tried">
      <h2 id="tried">
        <VersionLink version={version} />
      </h2>
      <dl className="facts">
        <Fact name="The improver's reason" value={round.reason} />
        <Fact
          name="Verdict"
          value={kept === null ? "Not yet" : <VerdictMark kept={kept} />}
        />
        {round.why && <Fact name="Why" value={round.why} />}
        <Fact name="Model" value={round.model} />
        <Fact name="Reasoning effort" value={round.reasoning_effort} />
      </dl>
      {before && (
        <table className="wide scores">
          <caption>Held-out scores, averaged over two evaluations each</caption>
          <thead>
            <tr>
              <th scope="col">Measure</th>
              <th scope="col" className="amount">
                Version {round.based_on}
              </th>
              <th scope="col" className="amount">
                Version {version}
              </th>
              <th scope="col" className="amount">
                Change
              </th>
            </tr>
          </thead>
          <tbody>
            {MEASURES.map(([name, write]) => (
              <tr key={name}>
                <th scope="row">{name}</th>
                <td className="amount">{write(before)}</td>
                <td className="amount">
                  {after ? write(after) : "Not evaluated"}
                </td>
                <td className="amount">
                  {after && movement(name, before, after)}
                  <Margin settings={round.settings} measure={name} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

/** Each proposal of a round, with what a handler decided and why. */
export function Reviews({ reviews }: Readonly<{ reviews: Review[] }>) {
  return (
    <section className="panel" aria-labelledby="reviews">
      <h2 id="reviews">What handlers decided</h2>
      <ul className="reviews">
        {reviews.map((review, place) => (
          <li key={`${String(place)} ${review.reviewed_at}`}>
            <p>
              <Mark
                color={
                  review.decision === "approve" ? "current" : "rolled_back"
                }
              >
                {review.decision === "approve" ? "Approved" : "Rejected"}
              </Mark>{" "}
              a new {review.kind === "recipe" ? "recipe" : "version"}
              <span className="note">
                {review.handler_name}, {moment(review.reviewed_at)}
              </span>
            </p>
            <div>
              <p>
                <strong>The improver:</strong> {review.proposed_reason}
              </p>
              {review.reason && (
                <p>
                  <strong>{review.handler_name}:</strong> {review.reason}
                </p>
              )}
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

function SettingsUsed({ round }: Readonly<{ round: Round }>) {
  const { settings } = round;
  return (
    <section className="panel" aria-labelledby="settings-used">
      <h2 id="settings-used">The settings it worked to</h2>
      <dl className="facts spaced">
        {OBJECTIVES.map((field) => (
          <Fact
            key={field.path}
            name={field.label}
            value={written(settings, field)}
          />
        ))}
        <Fact name="Claim agents at once" value={settings.agents} />
      </dl>
      <table className="margins wide">
        <thead>
          <tr>
            <th scope="col">Measure</th>
            <th scope="col" className="amount">
              Noise
            </th>
            <th scope="col" className="amount">
              Tolerance
            </th>
          </tr>
        </thead>
        <tbody>
          {MARGINS.map(({ measure, fields }) => (
            <tr key={measure}>
              <th scope="row">{measure}</th>
              {fields.map((field) => (
                <td key={field.path} className="amount">
                  {written(settings, field)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

/** Everything that was recorded of one round. */
export function RoundPage({ id }: Readonly<{ id: string }>) {
  const { data: round, error } = useApi(getRound, { id, live: true });
  return (
    <>
      <title>{`Round ${id} | UnderCover`}</title>
      <PageHeader title={`Round ${id}`} back={["#/improvement", "All rounds"]}>
        What the improver tried in this round, and what came of it.
      </PageHeader>
      <Problem message={error} />
      {!round && !error && <Loading />}
      {round && (
        <>
          <Facts round={round} />
          {round.version !== null && (
            <Tried round={round} version={round.version} />
          )}
          {round.reviews.length > 0 && <Reviews reviews={round.reviews} />}
          <SettingsUsed round={round} />
        </>
      )}
    </>
  );
}

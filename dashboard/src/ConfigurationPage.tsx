import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  getConfiguration,
  getSettings,
  listConfigurations,
  useApi,
} from "./api";
import { Change } from "./Change";
import { Diff } from "./Diff";
import { Fact } from "./Fact";
import { averageGrade, moment, percent } from "./format";
import { Loading } from "./Loading";
import { MEASURES } from "./measures";
import { PageHeader } from "./PageHeader";
import { Problem } from "./Problem";
import type { Configuration, ConfigurationSummary, Scores } from "./types";
import { VersionMark } from "./VersionMark";

const pageOf = (version: number) => `#/configuration/${String(version)}`;

/** Everything the claim agent is told, with the contents that every version ends in. */
function Instructions({ version }: Readonly<{ version: Configuration }>) {
  return (
    <article className="panel prose">
      <Markdown
        remarkPlugins={[remarkGfm]}
        components={{ h1: "h2", h2: "h3", h3: "h4" }}
      >
        {version.instructions + version.contents}
      </Markdown>
    </article>
  );
}

function Facts({ version }: Readonly<{ version: ConfigurationSummary }>) {
  const { approved_by } = version;
  return (
    <dl className="facts">
      <Fact name="Reason" value={version.reason} />
      <Fact name="Status" value={<VersionMark status={version.status} />} />
      <Fact name="Model" value={version.model} />
      <Fact name="Reasoning effort" value={version.reasoning_effort} />
      <Fact name="Proposed by" value={version.proposed_by} />
      {approved_by && <Fact name="Approved by" value={approved_by} />}
      <Fact name="Made" value={moment(version.created_at)} />
    </dl>
  );
}

function HeldOut({ scores }: Readonly<{ scores: Scores }>) {
  return (
    <div>
      <h3>Held-out scores, averaged over its evaluations</h3>
      <dl className="facts spaced">
        {MEASURES.map(([name, write]) => (
          <Fact key={name} name={name} value={write(scores)} />
        ))}
      </dl>
    </div>
  );
}

function Versions({
  versions,
}: Readonly<{ versions: ConfigurationSummary[] }>) {
  return (
    <section className="panel table-panel" aria-label="Every version">
      <table className="rows">
        <thead>
          <tr>
            <th scope="col">Version</th>
            <th scope="col">Status</th>
            <th scope="col">Model and effort</th>
            <th scope="col">Reason</th>
            <th scope="col" className="amount">
              Held-out accuracy
            </th>
            <th scope="col" className="amount">
              Held-out grade
            </th>
            <th scope="col">Approved by</th>
          </tr>
        </thead>
        <tbody>
          {versions.map((version) => (
            <tr key={version.version}>
              <th scope="row">
                <a href={pageOf(version.version)}>Version {version.version}</a>
                <span className="note when">{moment(version.created_at)}</span>
              </th>
              <td data-label="Status">
                <VersionMark status={version.status} />
              </td>
              <td data-label="Model and effort">
                {version.model}, {version.reasoning_effort}
              </td>
              <td className="summary">{version.reason}</td>
              <td className="amount" data-label="Held-out accuracy">
                {version.held_out
                  ? percent(version.held_out.accuracy)
                  : "Not evaluated"}
              </td>
              <td className="amount" data-label="Held-out grade">
                {version.held_out
                  ? averageGrade(version.held_out.grade)
                  : "Not evaluated"}
              </td>
              <td className="when" data-label="Approved by">
                {version.approved_by}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

/** With MODEL_NAME set, no version uses its own model. */
function ModelInPlace() {
  const { data: settings } = useApi(getSettings);
  if (!settings?.model_name) return null;
  return (
    <p className="panel note">
      MODEL_NAME is set, so every version works with {settings.model_name} in
      place of its own model.
    </p>
  );
}

function Current({ id }: Readonly<{ id: string }>) {
  const { data: version, error } = useApi(getConfiguration, { id });
  if (!version) return error ? <Problem message={error} /> : <Loading />;
  return (
    <>
      <h2>What version {version.version} tells the agent</h2>
      <Instructions version={version} />
    </>
  );
}

/** The current version in full, under a table of every version. */
export function ConfigurationPage() {
  const { data: versions, error } = useApi(listConfigurations, { live: true });
  const current = versions?.find(({ status }) => status === "current");
  return (
    <>
      <title>Configuration | UnderCover</title>
      <PageHeader title="Configuration">
        The claim agent&apos;s instructions, its model and its reasoning effort.
        Each change is a new version, and nothing here can be edited by hand.
      </PageHeader>
      <Problem message={error} />
      {!versions && !error && <Loading />}
      <ModelInPlace />
      {versions && <Versions versions={versions} />}
      {current && <Current id={String(current.version)} />}
    </>
  );
}

function Changes({
  version,
  before,
}: Readonly<{ version: Configuration; before: ConfigurationSummary }>) {
  return (
    <section className="panel run" aria-label="What it changed">
      <h2>What it changed from version {before.version}</h2>
      <dl className="facts">
        <Change name="Model" before={before.model} after={version.model} />
        <Change
          name="Reasoning effort"
          before={before.reasoning_effort}
          after={version.reasoning_effort}
        />
      </dl>
      <div>
        <h3>The instructions</h3>
        <Diff lines={version.changes} />
      </div>
    </section>
  );
}

/** One version, with what it changed from the one it was made from. */
export function VersionPage({ id }: Readonly<{ id: string }>) {
  const { data: version, error } = useApi(getConfiguration, { id });
  return (
    <>
      <title>{`Version ${id} | UnderCover`}</title>
      <PageHeader
        title={`Version ${id}`}
        back={["#/configuration", "All versions"]}
      >
        A version of the claim agent&apos;s configuration: its instructions, its
        model and its reasoning effort.
      </PageHeader>
      <Problem message={error} />
      {!version && !error && <Loading />}
      {version && (
        <>
          <section className="panel run" aria-label="About this version">
            <Facts version={version} />
            {version.held_out && <HeldOut scores={version.held_out} />}
          </section>
          {version.before && (
            <Changes version={version} before={version.before} />
          )}
          <h2>Everything it tells the agent</h2>
          <Instructions version={version} />
        </>
      )}
    </>
  );
}

import { useId, useState, type SubmitEvent } from "react";
import { Appearance } from "./Appearance";
import { changeSettings, getSettings, useApi } from "./api";
import { Dialog } from "./Dialog";
import { moment, money } from "./format";
import { useHandler } from "./handler";
import { Loading } from "./Loading";
import { PageHeader } from "./PageHeader";
import { Problem } from "./Problem";
import {
  APPROVAL_LIMIT,
  FOR_THE_IMPROVER,
  MARGINS,
  UNITS,
  differences,
  fromForm,
  typed,
  type Field,
} from "./settings";
import type { NewSettings, Settings } from "./types";

function NumberInput({
  field,
  settings,
  id,
}: Readonly<{ field: Field; settings: Settings; id?: string }>) {
  const { max, step, before, after } = UNITS[field.unit];
  return (
    <span className="number">
      {before}
      <input
        id={id}
        aria-label={id ? undefined : field.label}
        type="number"
        name={field.path}
        min={field.unit === "agents" ? 1 : 0}
        max={max}
        step={step}
        required
        defaultValue={typed(settings, field)}
      />
      <span className="unit">{after}</span>
    </span>
  );
}

function Setting({
  field,
  note,
  settings,
}: Readonly<{ field: Field; note: string; settings: Settings }>) {
  const id = useId();
  return (
    <div className="setting">
      <label htmlFor={id}>
        {field.label}
        <span className="note">{note}</span>
      </label>
      <NumberInput id={id} field={field} settings={settings} />
    </div>
  );
}

function Margins({ settings }: Readonly<{ settings: Settings }>) {
  return (
    <section className="panel" aria-labelledby="margins">
      <h2 id="margins">Noise and tolerance</h2>
      <p className="lead">
        A new version is kept when at least one measure improves by more than
        its noise, and none gets worse by more than its tolerance.
      </p>
      <table className="margins wide">
        <thead>
          <tr>
            <th scope="col">Measure</th>
            <th scope="col">Noise</th>
            <th scope="col">Tolerance</th>
          </tr>
        </thead>
        <tbody>
          {MARGINS.map(({ measure, fields }) => (
            <tr key={measure}>
              <th scope="row">{measure}</th>
              {fields.map((field) => (
                <td key={field.path}>
                  <NumberInput field={field} settings={settings} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function Confirm({
  settings,
  changed,
  onSaved,
  onClose,
}: Readonly<{
  settings: Settings;
  changed: NewSettings;
  onSaved: () => void;
  onClose: () => void;
}>) {
  return (
    <Dialog
      title="Save these changes?"
      action="Save changes"
      onConfirm={() => changeSettings(changed).then(onSaved)}
      onClose={onClose}
    >
      <p>
        They apply to every decision and every round that starts after this. A
        round that is open keeps the settings it started with.
      </p>
      <dl className="changes">
        {differences(settings, changed).map(({ label, from, to }) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>
              {from} to <strong>{to}</strong>
            </dd>
          </div>
        ))}
      </dl>
    </Dialog>
  );
}

/** The numbers, which only a handler who can sign off over the limit can change. */
function Numbers({
  settings,
  onSaved,
}: Readonly<{ settings: Settings; onSaved: () => void }>) {
  const { can_approve_over_limit } = useHandler();
  const [changed, setChanged] = useState<NewSettings | null>(null);
  const [note, setNote] = useState<string | null>(null);

  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const typed = fromForm(settings, new FormData(event.currentTarget));
    const same = differences(settings, typed).length === 0;
    setNote(same ? "Nothing has changed yet." : null);
    setChanged(same ? null : typed);
  };
  const { changed_by, changed_at } = settings;
  const last = changed_by
    ? `Last changed by ${changed_by}, ${moment(changed_at)}.`
    : "These are the settings we started with.";

  return (
    <>
      <form className="settings" onSubmit={submit}>
        {!can_approve_over_limit && (
          <p className="panel">
            You can see these settings, but you can&apos;t change them. That
            needs a handler who can sign off payouts over the limit.
          </p>
        )}
        <fieldset disabled={!can_approve_over_limit}>
          <section className="panel" aria-labelledby="paying">
            <h2 id="paying">Paying claims</h2>
            <Setting
              field={APPROVAL_LIMIT}
              note="A payout over this waits for a handler's sign-off."
              settings={settings}
            />
          </section>
          <section className="panel" aria-labelledby="improver">
            <h2 id="improver">The improver</h2>
            {FOR_THE_IMPROVER.map(([field, note]) => (
              <Setting
                key={field.path}
                field={field}
                note={note}
                settings={settings}
              />
            ))}
          </section>
          <Margins settings={settings} />
        </fieldset>
        <div className="save">
          {can_approve_over_limit && (
            <button type="submit">Save changes</button>
          )}
          <p role="status">{note ?? last}</p>
        </div>
      </form>
      {changed && (
        <Confirm
          settings={settings}
          changed={changed}
          onSaved={onSaved}
          onClose={() => {
            setChanged(null);
          }}
        />
      )}
    </>
  );
}

function Models({ settings }: Readonly<{ settings: Settings }>) {
  return (
    <section className="panel" aria-labelledby="models">
      <h2 id="models">Models the claim agent may use</h2>
      <p className="lead">
        {settings.model_name
          ? "MODEL_NAME is set, so this is the only one, and it counts as free."
          : "The improver can only propose one of these. They are set in data/models.json, so they can't be changed here."}
      </p>
      <table className="models wide">
        <thead>
          <tr>
            <th scope="col">Model</th>
            <th scope="col">Reasoning efforts</th>
            <th scope="col" className="amount">
              Input, per million tokens
            </th>
            <th scope="col" className="amount">
              Output, per million tokens
            </th>
          </tr>
        </thead>
        <tbody>
          {settings.models.map((each) => (
            <tr key={each.model}>
              <th scope="row">{each.model}</th>
              <td>{each.reasoning_efforts.join(", ")}</td>
              <td className="amount">{money(each.input_price)}</td>
              <td className="amount">{money(each.output_price)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

export function SettingsPage() {
  const { data: settings, error, refresh } = useApi(getSettings);
  return (
    <>
      <title>Settings | UnderCover</title>
      <PageHeader title="Settings">
        The limits that the claim agent and the improver work to, and how the
        dashboard looks in this browser.
      </PageHeader>
      <Problem message={error} />
      {!settings && !error && <Loading />}
      {settings && (
        <>
          {/* The key fills the form in afresh after a change. */}
          <Numbers
            key={settings.changed_at}
            settings={settings}
            onSaved={refresh}
          />
          <Models settings={settings} />
        </>
      )}
      <Appearance />
    </>
  );
}

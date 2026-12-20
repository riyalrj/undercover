import { useState } from "react";
import { percent } from "./format";
import type { ConfigurationSummary, NewSettings, Scores } from "./types";
import { VERSION_LABELS } from "./versions";

const WIDTH = 560;
const HEIGHT = 230;
/** More points than this would run into each other's labels. */
const MOST_POINTS = 10;
const PLOT = { left: 64, right: 448, top: 28, bottom: 188 };

interface Measure {
  name: string;
  read: (scores: Scores) => number | null;
  write: (value: number) => string;
  ticks: number[];
  objective: (objectives: NewSettings["objectives"]) => number;
}

const ACCURACY: Measure = {
  name: "Held-out accuracy",
  read: (scores) => scores.accuracy,
  write: percent,
  ticks: [0, 0.5, 1],
  objective: (objectives) => objectives.accuracy,
};
const GRADE: Measure = {
  name: "Held-out grade, out of 3",
  read: (scores) => scores.grade,
  write: (grade) => grade.toFixed(2),
  ticks: [0, 1, 2, 3],
  objective: (objectives) => objectives.grade,
};

interface Point {
  version: ConfigurationSummary;
  value: number;
  x: number;
  y: number;
}

function Dot({
  point: { version, value, x, y },
  measure,
  onShow,
}: Readonly<{
  point: Point;
  measure: Measure;
  onShow: (shown: boolean) => void;
}>) {
  const kept = version.status !== "rolled_back";
  const show = () => {
    onShow(true);
  };
  const hide = () => {
    onShow(false);
  };
  return (
    <a
      href={`#/configuration/${String(version.version)}`}
      aria-label={`Version ${String(version.version)}, ${kept ? "kept" : "rolled back"}: ${measure.write(value)}`}
      onPointerEnter={show}
      onPointerLeave={hide}
      onFocus={show}
      onBlur={hide}
    >
      <circle className="reach" cx={x} cy={y} r={18} />
      <circle
        className={kept ? "dot kept" : "dot undone"}
        cx={x}
        cy={y}
        r={6}
      />
      <text className="value" x={x} y={y - 14} textAnchor="middle">
        {measure.write(value)}
      </text>
    </a>
  );
}

function Chart({
  measure,
  versions,
  objectives,
}: Readonly<{
  measure: Measure;
  versions: ConfigurationSummary[];
  objectives: NewSettings["objectives"];
}>) {
  const [shown, setShown] = useState<Point | null>(null);
  const { left, right, top, bottom } = PLOT;
  const most = measure.ticks[measure.ticks.length - 1];
  const height = (value: number) => bottom - (value / most) * (bottom - top);
  const points = versions.flatMap((version, place): Point[] => {
    const value = version.held_out && measure.read(version.held_out);
    if (value === null) return [];
    const x = left + ((place + 0.5) / versions.length) * (right - left);
    return [{ version, value, x, y: height(value) }];
  });
  const kept = points.filter(({ version }) => version.status !== "rolled_back");
  const floor = measure.objective(objectives);
  return (
    <figure className="chart">
      <figcaption>{measure.name}</figcaption>
      <div className="plot">
        <svg
          viewBox={`0 0 ${String(WIDTH)} ${String(HEIGHT)}`}
          role="group"
          aria-label={`${measure.name} of each version`}
        >
          {measure.ticks.map((tick) => (
            <g key={tick}>
              <line
                className="grid"
                x1={left}
                x2={right}
                y1={height(tick)}
                y2={height(tick)}
              />
              <text x={left - 10} y={height(tick) + 4} textAnchor="end">
                {measure.write(tick).replace(".00", "")}
              </text>
            </g>
          ))}
          <line
            className="objective"
            x1={left}
            x2={right}
            y1={height(floor)}
            y2={height(floor)}
          />
          <text x={right + 8} y={height(floor) - 4}>
            Objective
            <tspan x={right + 8} dy="1.2em">
              {measure.write(floor)}
            </tspan>
          </text>
          <polyline
            className="path"
            points={kept
              .map(({ x, y }) => `${String(x)},${String(y)}`)
              .join(" ")}
          />
          {points.map((point) => (
            <Dot
              key={point.version.version}
              point={point}
              measure={measure}
              onShow={(on) => {
                setShown(on ? point : null);
              }}
            />
          ))}
          <text x={left - 10} y={HEIGHT - 14} textAnchor="end">
            Version
          </text>
          {versions.map(({ version }, place) => (
            <text
              key={version}
              x={left + ((place + 0.5) / versions.length) * (right - left)}
              y={HEIGHT - 14}
              textAnchor="middle"
            >
              {version}
            </text>
          ))}
        </svg>
        {shown && (
          <p
            className="tip"
            aria-hidden="true"
            style={{
              left: `${String((shown.x / WIDTH) * 100)}%`,
              top: `${String((shown.y / HEIGHT) * 100)}%`,
            }}
          >
            <strong>{measure.write(shown.value)}</strong> Version{" "}
            {shown.version.version}, {VERSION_LABELS[shown.version.status]}
            <span className="note">
              {shown.version.model}, {shown.version.reasoning_effort}
            </span>
          </p>
        )}
      </div>
    </figure>
  );
}

/** The held-out accuracy and grade of the newest versions, and the current one. */
export function ScoreCharts({
  versions,
  objectives,
}: Readonly<{
  versions: ConfigurationSummary[];
  objectives: NewSettings["objectives"];
}>) {
  const judged = versions.filter(
    ({ held_out, status }) => held_out && status !== "in_test",
  );
  const untested = versions
    .filter(({ held_out, status }) => !held_out && status === "rolled_back")
    .reverse();
  const charted = judged
    .filter(({ status }, place) => place < MOST_POINTS || status === "current")
    .reverse();
  return (
    <section className="panel" aria-labelledby="scores">
      <h2 id="scores">How each version scored on the held-out claims</h2>
      {charted.length < judged.length && (
        <p className="lead">
          The newest versions and the current one.{" "}
          <a href="#/configuration">Every version</a> has its scores on the
          Configuration page.
        </p>
      )}
      {judged.length === 0 ? (
        <p className="lead">
          Each version appears here once a round has evaluated it.
        </p>
      ) : (
        <>
          <div className="charts">
            {[ACCURACY, GRADE].map((measure) => (
              <Chart
                key={measure.name}
                measure={measure}
                versions={charted}
                objectives={objectives}
              />
            ))}
          </div>
          {untested.length > 0 && (
            <p className="note">
              Rolled back without being evaluated, so not shown: version{" "}
              {untested.map(({ version }) => version).join(", ")}.
            </p>
          )}
          <ul className="legend key">
            <li>
              <svg viewBox="0 0 28 14" aria-hidden="true">
                <path className="path" d="M0 7H28" />
                <circle className="dot kept" cx="14" cy="7" r="5" />
              </svg>
              Kept
            </li>
            <li>
              <svg viewBox="0 0 28 14" aria-hidden="true">
                <circle className="dot undone" cx="14" cy="7" r="5" />
              </svg>
              Rolled back
            </li>
            <li>
              <svg viewBox="0 0 28 14" aria-hidden="true">
                <path className="objective" d="M0 7H28" />
              </svg>
              Objective, the least we accept
            </li>
          </ul>
        </>
      )}
    </section>
  );
}

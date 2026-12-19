import { useState, type ReactNode } from "react";
import { Problem } from "./Problem";

/** Choose how many claim agents work at once, and start a run. */
export function StartForm({
  name,
  start,
  children,
}: Readonly<{
  name: string;
  start: (agents: number) => Promise<unknown>;
  children?: ReactNode;
}>) {
  const [agents, setAgents] = useState("3");
  const [starting, setStarting] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  return (
    <form
      className="start"
      onSubmit={(event) => {
        event.preventDefault();
        setStarting(true);
        setProblem(null);
        start(Number(agents)).catch((error: unknown) => {
          setStarting(false);
          setProblem((error as Error).message);
        });
      }}
    >
      {children}
      <label>
        Claim agents at once
        <input
          type="number"
          min={1}
          max={25}
          required
          value={agents}
          onChange={(event) => {
            setAgents(event.target.value);
          }}
        />
      </label>
      <button type="submit" disabled={starting}>
        {starting ? "Starting" : `Start ${name}`}
      </button>
      <Problem message={problem} />
    </form>
  );
}

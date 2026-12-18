import { useCallback, useEffect, useState } from "react";
import type { ClaimSummary, Instructions } from "./types";

const REFRESH_MS = 2000;
const OFFLINE =
  "Can't reach the claims system. Check that the backend is running. This page will catch up when it is.";

async function request(path: string, init?: RequestInit): Promise<unknown> {
  const response = await fetch(`/api${path}`, init).catch(() => null);
  if (!response || response.status >= 500) throw new Error(OFFLINE);
  const body: unknown = await response.json();
  if (!response.ok) throw new Error((body as { detail: string }).detail);
  return body;
}

export const listClaims = () => request("/claims") as Promise<ClaimSummary[]>;
export const getInstructions = () =>
  request("/instructions") as Promise<Instructions>;

interface Loaded<T> {
  data: T | null;
  error: string | null;
}

/** Load something from the backend. Live data is loaded again every two seconds. */
export function useApi<T>(
  load: (claimId: string) => Promise<T>,
  { live = false, claimId = "" } = {},
) {
  const [loaded, setLoaded] = useState<Loaded<T>>({ data: null, error: null });
  const [round, setRound] = useState(0);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;

    const again = () => {
      timer = setTimeout(update, REFRESH_MS);
    };
    const update = () => {
      load(claimId).then(
        (data) => {
          if (stopped) return;
          setLoaded({ data, error: null });
          if (live) again();
        },
        (error: unknown) => {
          if (stopped) return;
          setLoaded(({ data }) => ({ data, error: (error as Error).message }));
          again();
        },
      );
    };

    update();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [load, claimId, live, round]);

  const refresh = useCallback(() => {
    setRound((count) => count + 1);
  }, []);
  return { ...loaded, refresh };
}

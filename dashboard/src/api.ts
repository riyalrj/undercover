import { useCallback, useEffect, useState } from "react";
import { accessToken } from "./auth";
import type {
  Claim,
  ClaimSet,
  ClaimSummary,
  Configuration,
  ConfigurationSummary,
  Customer,
  Dispatch,
  Evaluation,
  EvaluationSummary,
  Handler,
  NewSettings,
  Policy,
  Recipe,
  Round,
  RoundSummary,
  Settings,
  Step,
} from "./types";

const REFRESH_MS = 2000;
const SOON_MS = 1000;
const OFFLINE =
  "Can't reach the claims system. Check that the backend is running. This page will catch up when it is.";

async function request(path: string, init?: RequestInit): Promise<unknown> {
  const response = await fetch(`/api${path}`, init).catch(() => null);
  if (response?.ok) return response.json();
  const problem = (await response?.json().catch(() => null)) as {
    detail: string;
  } | null;
  throw new Error(problem?.detail ?? OFFLINE);
}

/** Ask for something as the handler who is signed in. */
async function asHandler(path: string, init: RequestInit = {}) {
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${await accessToken()}`);
  return request(path, { ...init, headers });
}

const send = (method: string, path: string, body: object = {}) =>
  asHandler(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

export const listClaims = () => request("/claims") as Promise<ClaimSummary[]>;
export const getClaim = (claimId: string) =>
  request(`/claims/${claimId}`) as Promise<Claim>;
export const getPolicy = (claimId: string) =>
  request(`/claims/${claimId}/policy`) as Promise<Policy>;
export const getCustomer = (claimId: string) =>
  request(`/claims/${claimId}/customer`) as Promise<Customer>;
export const listSteps = (claimId: string) =>
  request(`/claims/${claimId}/steps`) as Promise<Step[]>;
export const getMe = () => asHandler("/me") as Promise<Handler>;
/** Wrapped in an object, so that no dispatch yet differs from not loaded yet. */
export const getLatestDispatch = async () => ({
  dispatch: (await request("/dispatches/latest")) as Dispatch | null,
});
export const listEvaluations = () =>
  request("/evaluations") as Promise<EvaluationSummary[]>;
export const getEvaluation = (runId: string) =>
  request(`/evaluations/${runId}`) as Promise<Evaluation>;
export const listConfigurations = () =>
  request("/configurations") as Promise<ConfigurationSummary[]>;
export const getConfiguration = (version: string) =>
  request(`/configurations/${version}`) as Promise<Configuration>;
export const getSettings = () => request("/settings") as Promise<Settings>;
export const listRecipes = () => request("/recipes") as Promise<Recipe[]>;
export const listRounds = () => request("/rounds") as Promise<RoundSummary[]>;
export const getRound = (roundId: string) =>
  request(`/rounds/${roundId}`) as Promise<Round>;

export const signOff = (claimId: string) =>
  send("POST", `/claims/${claimId}/sign-off`) as Promise<Claim>;
export const startDispatch = (agents: number) =>
  send("POST", "/dispatches", { agents });
export const startEvaluation = (
  agents: number,
  claimSet: ClaimSet,
  tiny: boolean,
) => send("POST", "/evaluations", { agents, claim_set: claimSet, tiny });
export const changeSettings = (settings: NewSettings) =>
  send("PUT", "/settings", settings);
export const startRound = () => send("POST", "/rounds");
export const stopRound = (roundId: number) =>
  send("POST", `/rounds/${String(roundId)}/stop`);
export const answerProposal = (
  roundId: number,
  number: number,
  decision: "approve" | "reject",
  reason: string,
) =>
  send("POST", `/rounds/${String(roundId)}/approval`, {
    number,
    decision,
    reason,
  });

interface Loaded<T> {
  data: T | null;
  error: string | null;
}

const never = () => false;

/**
 * Load something from the backend. Live data is loaded again every two seconds,
 * or every second while it is about to change.
 */
export function useApi<T>(
  load: (id: string) => Promise<T>,
  {
    live = false,
    id = "",
    aboutToChange = never,
  }: {
    live?: boolean;
    id?: string;
    aboutToChange?: (data: T) => boolean;
  } = {},
) {
  const [loaded, setLoaded] = useState<Loaded<T>>({ data: null, error: null });
  const [round, setRound] = useState(0);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;

    const again = (delay: number) => {
      timer = setTimeout(update, delay);
    };
    const update = () => {
      load(id).then(
        (data) => {
          if (stopped) return;
          setLoaded({ data, error: null });
          if (live) again(aboutToChange(data) ? SOON_MS : REFRESH_MS);
        },
        (error: unknown) => {
          if (stopped) return;
          setLoaded(({ data }) => ({ data, error: (error as Error).message }));
          again(REFRESH_MS);
        },
      );
    };

    update();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [load, id, live, aboutToChange, round]);

  const refresh = useCallback(() => {
    setRound((count) => count + 1);
  }, []);
  return { ...loaded, refresh };
}

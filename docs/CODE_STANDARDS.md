# Code standards

1. Keep it simple, do not overcomplicate.
2. Comments only when necessary.
3. Be concise: a short README and no emojis.
4. IMPORTANT: avoid overly defensive code. Handle exceptions only when necessary.
5. Use uv: ALWAYS `uv run`, NEVER `python3`.
6. TypeScript: strict mode, never `any`.
7. The agent has six parts, and each keeps to its own job: `dispatcher.py` runs many claims at once, `main.py` works one claim whatever goes wrong, `graph.py` is the claim agent, `tools.py` is what it can do, `service.py` is how the backend reaches it, and `improver.py` proposes better versions of the claim agent, in rounds.
8. Each kind of failure has one place that deals with it. A rate limit or a timeout goes to the dispatcher, which waits and tries again, then leaves the claim in progress. `graph.py` repeats a model call that failed in passing. `main.py` settles everything else, so one claim never stops the rest. In a round, `improver.py` repeats its own model calls, and `service.py` ends a round that can't go on.
9. Each side has one way to the others. The claim agent calls the backend through `agent/api.py`, which has nothing on scores or handlers' decisions, and the improver through `agent/rounds.py`. The dashboard calls the backend through `api.ts`, and Supabase only in `auth.ts`, to sign in. Only `backend/judge.py` calls the judge.
10. Write instructions to a model as goals: what it is for, what it has to work with and what good work looks like. Don't patch them for one mistake. The improver's recipe is data that it follows, so it may be a list of steps.

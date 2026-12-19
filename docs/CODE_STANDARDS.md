# Code standards

1. Keep it simple, do not overcomplicate.
2. Comments only when necessary.
3. Be concise: a short README and no emojis.
4. IMPORTANT: avoid overly defensive code. Handle exceptions only when necessary.
5. Use uv: ALWAYS `uv run`, NEVER `python3`.
6. TypeScript: strict mode, never `any`.
7. The agent has five parts, and each keeps to its own job: `dispatcher.py` runs many claims at once, `main.py` works one claim whatever goes wrong, `graph.py` is the claim agent, `tools.py` is what it can do, and `service.py` is how the backend reaches it.
8. Each kind of failure has one place that deals with it. A rate limit or a timeout goes to the dispatcher, which waits and tries again, then leaves the claim in progress. `graph.py` repeats a model call that failed in passing. `main.py` settles everything else, so one claim never stops the rest.

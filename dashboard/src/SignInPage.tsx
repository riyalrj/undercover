import { useState, type SubmitEvent } from "react";
import { signIn } from "./auth";
import { PageHeader } from "./PageHeader";
import { Problem } from "./Problem";

export function SignInPage() {
  const [signingIn, setSigningIn] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    setSigningIn(true);
    setProblem(null);
    signIn(
      fields.get("email") as string,
      fields.get("password") as string,
    ).catch((error: unknown) => {
      setSigningIn(false);
      setProblem((error as Error).message);
    });
  };

  return (
    <main className="sign-in">
      <title>Sign in | UnderCover</title>
      <p className="wordmark">UnderCover</p>
      <section className="panel" aria-label="Sign in">
        <PageHeader title="Sign in">
          For UnderCover&apos;s claims handlers.
        </PageHeader>
        <form className="stacked" onSubmit={submit}>
          <label>
            Email address
            <input type="email" name="email" autoComplete="username" required />
          </label>
          <label>
            Password
            <input
              type="password"
              name="password"
              autoComplete="current-password"
              required
            />
          </label>
          <Problem message={problem} />
          <button type="submit" disabled={signingIn}>
            {signingIn ? "Signing in" : "Sign in"}
          </button>
        </form>
      </section>
    </main>
  );
}

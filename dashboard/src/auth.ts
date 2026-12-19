/** Signing in with Supabase Auth. This is the only file that uses its client. */
import { createClient, isAuthRetryableFetchError } from "@supabase/supabase-js";
import { useEffect, useState } from "react";

const { VITE_SUPABASE_URL: url, VITE_SUPABASE_PUBLISHABLE_KEY: key } =
  import.meta.env;

/** Nobody can sign in until both settings are in .env. */
const auth = url && key ? createClient(url, key).auth : null;

export async function signIn(email: string, password: string) {
  if (!auth)
    throw new Error(
      "Sign-in isn't set up yet. Add VITE_SUPABASE_URL and VITE_SUPABASE_PUBLISHABLE_KEY to .env, then start the dashboard again.",
    );
  const { error } = await auth.signInWithPassword({ email, password });
  if (!error) return;
  if (error.code === "invalid_credentials")
    throw new Error(
      "That email address and password don't match. Check both and try again.",
    );
  throw new Error(
    isAuthRetryableFetchError(error)
      ? "Can't reach the sign-in service. Check your connection and try again."
      : error.message,
  );
}

/** Sign out of this browser. Supabase's default is every browser. */
export function signOut() {
  void auth?.signOut({ scope: "local" });
}

/** Return the token that tells the backend who is signed in, renewed if it's old. */
export async function accessToken() {
  const session = await auth?.getSession();
  return session?.data.session?.access_token ?? "";
}

/** Return the id of who is signed in, null for nobody, or undefined until we know. */
export function useSignedIn() {
  const [userId, setUserId] = useState<string | null | undefined>(
    auth ? undefined : null,
  );
  useEffect(() => {
    const listening = auth?.onAuthStateChange((_, session) => {
      setUserId(session?.user.id ?? null);
    });
    return () => {
      listening?.data.subscription.unsubscribe();
    };
  }, []);
  return userId;
}

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { getAccount, SESSION_EXPIRED, signIn, signOut } from "./api";
import type { Account } from "./api";
import App from "./App";

export default function SessionGate() {
  const [account, setAccount] = useState<Account | null>(null);
  const [checking, setChecking] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    function expire() {
      setAccount(null);
      setChecking(false);
    }
    window.addEventListener(SESSION_EXPIRED, expire);
    void getAccount(controller.signal)
      .then(setAccount)
      .catch(() => {
        if (!controller.signal.aborted) setAccount(null);
      })
      .finally(() => {
        if (!controller.signal.aborted) setChecking(false);
      });
    return () => {
      controller.abort();
      window.removeEventListener(SESSION_EXPIRED, expire);
    };
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      await signIn(String(fields.get("email")), String(fields.get("password")));
      setAccount(await getAccount(new AbortController().signal));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Unable to sign in.");
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    setBusy(true);
    setError("");
    try {
      await signOut();
      setAccount(null);
    } catch {
      setError("Unable to sign out.");
    } finally {
      setBusy(false);
    }
  }

  if (checking) return <p role="status">Checking session…</p>;

  if (account) {
    return <App accountEmail={account.email} onLogout={() => void logout()} logoutPending={busy} logoutError={error} />;
  }

  return (
    <main className="sign-in">
      <h1>TableFlow</h1>
      <form className="panel form-fields" onSubmit={(event) => void submit(event)}>
        <label>Email <input type="email" name="email" autoComplete="username" required /></label>
        <label>Password <input type="password" name="password" autoComplete="current-password" required /></label>
        <button type="submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        {error && <p role="alert">{error}</p>}
      </form>
    </main>
  );
}

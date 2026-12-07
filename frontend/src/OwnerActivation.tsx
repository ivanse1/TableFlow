import { useState } from "react";
import type { FormEvent } from "react";
import { activateOwner } from "./api";

export default function OwnerActivation({ token }: { token: string }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const password = String(fields.get("password"));
    if (password !== fields.get("confirmation")) {
      setError("Passwords do not match.");
      return;
    }

    setBusy(true);
    setError("");
    try {
      await activateOwner(token, password);
      window.location.replace(window.location.pathname);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Unable to activate the account.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="sign-in">
      <h1>Set your TableFlow password</h1>
      <form className="panel form-fields" onSubmit={(event) => void submit(event)}>
        <label>Password <input type="password" name="password" autoComplete="new-password" minLength={12} maxLength={128} required /></label>
        <label>Confirm password <input type="password" name="confirmation" autoComplete="new-password" minLength={12} maxLength={128} required /></label>
        <button type="submit" disabled={busy}>Set password</button>
        {error && <p role="alert">{error}</p>}
      </form>
    </main>
  );
}

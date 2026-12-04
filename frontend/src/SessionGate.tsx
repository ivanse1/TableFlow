import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { changePassword, getAccount, SESSION_EXPIRED, signIn, signOut, updateRestaurantTimeZone } from "./api";
import type { SessionProfile } from "./api";
import App from "./App";
import StaffCreateForm from "./StaffCreateForm";

export default function SessionGate() {
  const [account, setAccount] = useState<SessionProfile | null>(null);
  const [checking, setChecking] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [profileOpen, setProfileOpen] = useState(false);
  const [notice, setNotice] = useState("");
  const [settingsMessage, setSettingsMessage] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    function expire() {
      setAccount(null);
      setProfileOpen(false);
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
      setNotice("");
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
      setProfileOpen(false);
    } catch {
      setError("Unable to sign out.");
    } finally {
      setBusy(false);
    }
  }

  async function submitPassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const newPassword = String(fields.get("new-password"));
    setError("");
    if (newPassword !== fields.get("confirm-password")) {
      setError("New passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      await changePassword(String(fields.get("current-password")), newPassword);
      setAccount(null);
      setProfileOpen(false);
      setNotice("Password changed. Sign in with your new password.");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Unable to change password.");
    } finally {
      setBusy(false);
    }
  }

  async function submitTimeZone(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    setBusy(true);
    setSettingsMessage(null);
    try {
      const updated = await updateRestaurantTimeZone(String(fields.get("time-zone")).trim());
      setAccount((current) => current && { ...current, time_zone: updated.time_zone });
      setSettingsMessage({ ok: true, text: "Restaurant time zone updated." });
    } catch (failure) {
      setSettingsMessage({
        ok: false,
        text: failure instanceof Error ? failure.message : "Unable to update the restaurant time zone.",
      });
    } finally {
      setBusy(false);
    }
  }

  if (checking) return <p role="status">Checking session…</p>;

  if (account && (account.password_change_required || profileOpen)) {
    return (
      <main className="sign-in">
        <h1>Profile</h1>
        <p>{account.email} · {account.role}</p>
        {account.password_change_required && <p>Change your temporary password to continue.</p>}
        <form className="panel form-fields" onSubmit={(event) => void submitPassword(event)}>
          <label>Current password <input type="password" name="current-password" autoComplete="current-password" maxLength={128} required /></label>
          <label>New password <input type="password" name="new-password" autoComplete="new-password" minLength={12} maxLength={128} required /></label>
          <label>Confirm new password <input type="password" name="confirm-password" autoComplete="new-password" minLength={12} maxLength={128} required /></label>
          <button type="submit" disabled={busy}>Change password</button>
          {error && <p role="alert">{error}</p>}
          {!account.password_change_required && (
            <button type="button" disabled={busy} onClick={() => { setError(""); setProfileOpen(false); }}>Back to reservations</button>
          )}
          <button type="button" disabled={busy} onClick={() => void logout()}>Sign out</button>
        </form>
        {!account.password_change_required && (account.role === "owner" || account.role === "manager") && (
          <>
            <form className="panel form-fields" onSubmit={(event) => void submitTimeZone(event)}>
              <label>
                Restaurant time zone
                <input name="time-zone" defaultValue={account.time_zone} placeholder="Europe/Helsinki" maxLength={100} required />
              </label>
              <button type="submit" disabled={busy}>Save time zone</button>
              {settingsMessage && <p role={settingsMessage.ok ? "status" : "alert"}>{settingsMessage.text}</p>}
            </form>
            <StaffCreateForm canCreateManager={account.role === "owner"} />
          </>
        )}
      </main>
    );
  }

  if (account) {
    return <App restaurantTimeZone={account.time_zone} accountEmail={account.email} onProfile={() => { setError(""); setSettingsMessage(null); setProfileOpen(true); }} onLogout={() => void logout()} logoutPending={busy} logoutError={error} />;
  }

  return (
    <main className="sign-in">
      <h1>TableFlow</h1>
      {notice && <p role="status">{notice}</p>}
      <form className="panel form-fields" onSubmit={(event) => void submit(event)}>
        <label>Email <input type="email" name="email" autoComplete="username" required /></label>
        <label>Password <input type="password" name="password" autoComplete="current-password" required /></label>
        <button type="submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        {error && <p role="alert">{error}</p>}
      </form>
    </main>
  );
}

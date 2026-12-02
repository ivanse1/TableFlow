import { useState } from "react";
import type { FormEvent } from "react";
import { createStaff } from "./api";

export default function StaffCreateForm({ canCreateManager }: { canCreateManager: boolean }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [createdEmail, setCreatedEmail] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    setBusy(true);
    setError("");
    setCreatedEmail("");
    try {
      const account = await createStaff(
        String(fields.get("email")),
        String(fields.get("role")),
        String(fields.get("temporary-password")),
      );
      form.reset();
      setCreatedEmail(account.email);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Unable to create the account.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h2>Create staff account</h2>
      <form className="panel form-fields" onSubmit={(event) => void submit(event)}>
        <label>Email <input type="email" name="email" maxLength={254} required /></label>
        <label>
          Role
          <select name="role" defaultValue="staff">
            <option value="staff">Staff</option>
            {canCreateManager && <option value="manager">Manager</option>}
          </select>
        </label>
        <label>
          Temporary password
          <input type="password" name="temporary-password" autoComplete="new-password" minLength={12} maxLength={128} required />
        </label>
        <button type="submit" disabled={busy}>{busy ? "Creating account..." : "Create account"}</button>
        {error && <p role="alert">{error}</p>}
        {createdEmail && <p role="status">Account created for {createdEmail}.</p>}
      </form>
    </section>
  );
}

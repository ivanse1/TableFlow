import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { getOpeningHours, saveOpeningHours, saveOnlinePartySize } from "./api";
import type { OpeningDay } from "./api";

const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export default function OpeningHours({ timeZone }: { timeZone: string }) {
  const [days, setDays] = useState<OpeningDay[] | null>(null);
  const [duration, setDuration] = useState(120);
  const [partyLimit, setPartyLimit] = useState("");
  const [unconfigured, setUnconfigured] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    void getOpeningHours(controller.signal)
      .then(({ days, default_booking_minutes, max_online_party_size }) => {
        if (controller.signal.aborted) return;
        setDuration(default_booking_minutes);
        setPartyLimit(max_online_party_size?.toString() ?? "");
        setUnconfigured(days === null);
        setDays(days ?? weekdays.map(() => null));
      })
      .catch(() => {
        if (!controller.signal.aborted) setError("Unable to load opening hours.");
      });
    return () => controller.abort();
  }, []);

  function updateDay(index: number, day: OpeningDay) {
    setDays((current) => current?.map((value, position) => position === index ? day : value) ?? null);
    setError("");
    setNotice("");
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!days) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await saveOpeningHours(days, duration);
      setUnconfigured(false);
      setNotice("Opening hours saved.");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Unable to save opening hours.");
    } finally {
      setSaving(false);
    }
  }

  async function submitPartyLimit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await saveOnlinePartySize(partyLimit === "" ? null : Number(partyLimit));
      setNotice("Online party size limit saved.");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Unable to save the online party size limit.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <section>
      <h2>Opening hours</h2>
      {days === null && !error && <p role="status">Loading opening hours…</p>}
      {days && (
        <form className="panel" onSubmit={(event) => void submit(event)}>
          <p>Times are in {timeZone}. An earlier closing time means the following day. Leave last online seating empty to use closing time and booking duration.</p>
          {unconfigured && <p>No schedule has been saved yet.</p>}
          <fieldset disabled={saving}>
            <legend>Weekly schedule</legend>
            <label>
              Standard booking duration (minutes)
              <input type="number" min={1} max={1439} required value={duration || ""} onChange={(event) => setDuration(Number(event.target.value))} />
            </label>
            {weekdays.map((weekday, index) => {
              const day = days[index];
              return (
                <fieldset key={weekday}>
                  <legend>{weekday}</legend>
                  <label>
                    <input type="checkbox" checked={day !== null} onChange={(event) => {
                      updateDay(index, event.target.checked ? { opens_at: "11:00", closes_at: "22:00", last_seating_at: null } : null);
                    }} />
                    Open
                  </label>
                  {day && (
                    <div className="form-fields">
                      <label>Opens <input type="time" required value={day.opens_at} onChange={(event) => updateDay(index, { ...day, opens_at: event.target.value })} /></label>
                      <label>Closes <input type="time" required value={day.closes_at} onChange={(event) => updateDay(index, { ...day, closes_at: event.target.value })} /></label>
                      <label>Last online seating <input type="time" value={day.last_seating_at ?? ""} onChange={(event) => updateDay(index, { ...day, last_seating_at: event.target.value || null })} /></label>
                    </div>
                  )}
                </fieldset>
              );
            })}
          </fieldset>
          <button type="submit" disabled={saving}>Save opening hours</button>
        </form>
      )}
      {days && (
        <form className="panel form-fields" onSubmit={(event) => void submitPartyLimit(event)}>
          <label>
            Maximum online party size
            <input type="number" min={1} max={2147483647} step={1} value={partyLimit} disabled={saving}
              onChange={(event) => { setPartyLimit(event.target.value); setNotice(""); setError(""); }} />
          </label>
          <p>Leave empty for no separate limit. Staff can still book larger parties manually.</p>
          <button type="submit" disabled={saving}>Save party size limit</button>
        </form>
      )}
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
    </section>
  );
}

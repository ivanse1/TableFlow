import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { getOpeningHours, saveOpeningHours } from "./api";
import type { OpeningDay } from "./api";

const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export default function OpeningHours({ timeZone }: { timeZone: string }) {
  const [days, setDays] = useState<OpeningDay[] | null>(null);
  const [unconfigured, setUnconfigured] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    void getOpeningHours(controller.signal)
      .then(({ days }) => {
        if (controller.signal.aborted) return;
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
      await saveOpeningHours(days);
      setUnconfigured(false);
      setNotice("Opening hours saved.");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Unable to save opening hours.");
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
          <p>Times are in {timeZone}. An earlier closing time means the following day.</p>
          {unconfigured && <p>No schedule has been saved yet.</p>}
          <fieldset disabled={saving}>
            <legend>Weekly schedule</legend>
            {weekdays.map((weekday, index) => {
              const day = days[index];
              return (
                <fieldset key={weekday}>
                  <legend>{weekday}</legend>
                  <label>
                    <input type="checkbox" checked={day !== null} onChange={(event) => {
                      updateDay(index, event.target.checked ? { opens_at: "11:00", closes_at: "22:00" } : null);
                    }} />
                    Open
                  </label>
                  {day && (
                    <div className="form-fields">
                      <label>Opens <input type="time" required value={day.opens_at} onChange={(event) => updateDay(index, { ...day, opens_at: event.target.value })} /></label>
                      <label>Closes <input type="time" required value={day.closes_at} onChange={(event) => updateDay(index, { ...day, closes_at: event.target.value })} /></label>
                    </div>
                  )}
                </fieldset>
              );
            })}
          </fieldset>
          <button type="submit" disabled={saving}>Save opening hours</button>
        </form>
      )}
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
    </section>
  );
}

import { useEffect, useRef, useState } from "react";
import type { FormEvent, PointerEvent } from "react";
import { deleteTable, getTables, saveTable } from "./api";
import type { TableDetails } from "./api";
import type { RestaurantTable } from "./types";
import "./FloorEditor.css";

type Draft = TableDetails & { id?: number };

export default function FloorEditor({ onBack }: { onBack: () => void }) {
  const [tables, setTables] = useState<RestaurantTable[] | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const map = useRef<HTMLDivElement>(null);
  const drag = useRef<{ id: number; pointerId: number; x: number; y: number; left: number; top: number; scaleX: number; scaleY: number } | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    void getTables(controller.signal).then(setTables).catch(() => {
      if (!controller.signal.aborted) setError("Unable to load tables.");
    });
    return () => controller.abort();
  }, []);

  const saved = tables ?? [];
  const minX = Math.min(0, ...saved.map((table) => table.x)) - 50;
  const minY = Math.min(0, ...saved.map((table) => table.y)) - 40;
  const width = Math.max(400, ...saved.map((table) => table.x)) + 50 - minX;
  const height = Math.max(240, ...saved.map((table) => table.y)) + 40 - minY;
  const visible = saved.map((table) => draft?.id === table.id ? { ...table, ...draft } : table);
  const markers = draft && draft.id === undefined ? [...visible, draft] : visible;

  function select(table: Draft) {
    setDraft(table);
    setError("");
  }

  function startMove(event: PointerEvent<HTMLButtonElement>, table: Draft) {
    if (!map.current || table.id === undefined || !event.isPrimary || event.button !== 0) return;
    const rect = map.current.getBoundingClientRect();
    drag.current = {
      id: table.id, pointerId: event.pointerId, x: table.x, y: table.y,
      left: event.clientX, top: event.clientY, scaleX: width / rect.width, scaleY: height / rect.height,
    };
    select(table);
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  function move(event: PointerEvent<HTMLButtonElement>) {
    const active = drag.current;
    if (!active || active.pointerId !== event.pointerId) return;
    const x = active.x + (event.clientX - active.left) * active.scaleX;
    const y = active.y + (event.clientY - active.top) * active.scaleY;
    setDraft((current) => current?.id === active.id && current
      ? { ...current, x: Math.max(minX, Math.min(minX + width, Math.round(x))), y: Math.max(minY, Math.min(minY + height, Math.round(y))) }
      : current);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft) return;
    const { id, ...details } = draft;
    const original = saved.find((table) => table.id === id);
    const updates = original ? {
      ...(details.number !== original.number && { number: details.number }),
      ...(details.capacity !== original.capacity && { capacity: details.capacity }),
      ...(details.x !== original.x && { x: details.x }),
      ...(details.y !== original.y && { y: details.y }),
    } : details;
    if (Object.keys(updates).length === 0) return;
    setBusy(true);
    setError("");
    try {
      const updated = await saveTable(updates, id);
      setTables((current) => [...(current ?? []).filter((entry) => entry.id !== updated.id), updated]);
      select(updated);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Unable to save the table.");
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (draft?.id === undefined || !window.confirm(`Delete table ${draft.number}?`)) return;
    const id = draft.id;
    setBusy(true);
    setError("");
    try {
      await deleteTable(id);
      setTables((current) => current?.filter((table) => table.id !== id) ?? null);
      setDraft(null);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Unable to delete the table.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="floor-editor">
      <header>
        <h1>Edit floor plan</h1>
        <button type="button" onClick={onBack} disabled={busy}>Back to reservations</button>
      </header>
      {error && <p role="alert">{error}</p>}
      {tables === null && !error && <p role="status">Loading tables…</p>}
      {tables && (
        <div className="floor-editor-layout">
          <div className="panel floor-editor-map" ref={map}>
            {markers.map((table) => (
              <button type="button" key={table.id ?? "new"} disabled={busy}
                aria-pressed={draft !== null && draft.id === table.id}
                style={{ left: `${100 * (table.x - minX) / width}%`, top: `${100 * (table.y - minY) / height}%` }}
                onPointerDown={(event) => startMove(event, table)}
                onPointerMove={move}
                onLostPointerCapture={() => { drag.current = null; }}
                onClick={(event) => { if (event.detail === 0) select(table); }}>
                Table {table.number} · {table.capacity} seats
              </button>
            ))}
          </div>
          <div className="panel">
            <button type="button" disabled={busy} onClick={() => select({
              number: Math.max(0, ...saved.map((table) => table.number)) + 1,
              capacity: 2, x: Math.round(minX + width / 2), y: Math.round(minY + height / 2),
            })}>Add table</button>
            {draft && (
              <form onSubmit={(event) => void submit(event)}>
                <fieldset disabled={busy}>
                  <legend>{draft.id === undefined ? "New table" : "Table details"}</legend>
                  {(["number", "capacity", "x", "y"] as const).map((field) => (
                    <label key={field}>
                      {{ number: "Table number", capacity: "Seats", x: "Position X", y: "Position Y" }[field]}
                      <input type="number" step={field === "x" || field === "y" ? "any" : 1}
                        min={field === "number" || field === "capacity" ? 1 : undefined}
                        value={Number.isNaN(draft[field]) ? "" : draft[field]} required
                        onChange={(event) => setDraft({ ...draft, [field]: event.target.valueAsNumber })} />
                    </label>
                  ))}
                  <button type="submit">Save table</button>
                  {draft.id !== undefined && <button type="button" onClick={() => void remove()}>Delete table</button>}
                </fieldset>
              </form>
            )}
          </div>
        </div>
      )}
    </main>
  );
}

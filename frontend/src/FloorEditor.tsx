import { useEffect, useRef, useState } from "react";
import type { FormEvent, PointerEvent } from "react";
import { getReservations, getTables, retireTable, saveTable, updateReservation } from "./api";
import type { TableDetails } from "./api";
import type { Reservation, RestaurantTable } from "./types";
import ReservationDialog from "./ReservationDialog";
import "./FloorEditor.css";

type Draft = TableDetails & { id?: number };

type Retirement = { tableId: number; number: number; blockers: number[]; reservations: Reservation[] };

function availableTables(sourceId: number, booking: Reservation, tables: RestaurantTable[], reservations: Reservation[]) {
  const otherSeats = tables
    .filter((table) => table.id !== sourceId && booking.table_ids.includes(table.id))
    .reduce((sum, table) => sum + table.capacity, 0);
  const start = Date.parse(booking.starts_at);
  const end = Date.parse(booking.ends_at);
  const occupied = new Set(reservations
    .filter((other) => other.id !== booking.id && (other.status === "scheduled" || other.status === "arrived")
      && Date.parse(other.starts_at) < end && Date.parse(other.ends_at) > start)
    .flatMap((other) => other.table_ids));
  return tables
    .filter((table) => !booking.table_ids.includes(table.id) && !occupied.has(table.id)
      && otherSeats + table.capacity >= booking.guest_count)
    .sort((a, b) => a.capacity - b.capacity || a.number - b.number);
}

export default function FloorEditor({ timeZone, onBack }: { timeZone: string; onBack: () => void }) {
  const [tables, setTables] = useState<RestaurantTable[] | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [retirement, setRetirement] = useState<Retirement | null>(null);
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

  async function retire(id: number, number: number) {
    setBusy(true);
    setError("");
    try {
      const blockers = await retireTable(id);
      if (blockers.length > 0) {
        const reservations = await getReservations(new AbortController().signal);
        setRetirement({ tableId: id, number, blockers, reservations });
        return;
      }
      setRetirement(null);
      setTables((current) => current?.filter((table) => table.id !== id) ?? null);
      setDraft(null);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Unable to retire the table.");
    } finally {
      setBusy(false);
    }
  }

  async function moveBooking(booking: Reservation, targetId: number) {
    if (!retirement) return;
    setBusy(true);
    setError("");
    try {
      const updated = await updateReservation(booking.id, {
        replace_table: { source_id: retirement.tableId, target_id: targetId },
      });
      setRetirement((current) => current && {
        ...current,
        blockers: current.blockers.filter((id) => id !== booking.id),
        reservations: current.reservations.map((item) => item.id === updated.id ? updated : item),
      });
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Unable to move the reservation.");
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
      {error && !retirement && <p role="alert">{error}</p>}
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
                  {draft.id !== undefined && <button type="button" onClick={() => {
                    if (draft.id !== undefined && window.confirm(`Retire table ${draft.number} from the floor plan?`)) {
                      void retire(draft.id, draft.number);
                    }
                  }}>Retire table</button>}
                </fieldset>
              </form>
            )}
          </div>
        </div>
      )}
      {retirement && (
        <ReservationDialog title={`Retire table ${retirement.number}`} variant="transfer" onDismiss={() => {
          if (!busy) { setRetirement(null); setError(""); }
        }}>
          {retirement.blockers.length > 0 ? <p>Move active and upcoming reservations before retiring this table.</p>
            : <p>All listed reservations have been moved. You can now retire the table.</p>}
          {retirement.reservations.filter((booking) => retirement.blockers.includes(booking.id)).map((booking) => {
            const candidates = availableTables(retirement.tableId, booking, saved, retirement.reservations);
            const recommended = candidates[0];
            return (
              <div key={booking.id} className="floor-editor-transfer">
                <strong>{booking.guest_name} · {booking.guest_count} guests</strong>
                <span>{new Date(booking.starts_at).toLocaleString("en-GB", { timeZone })} – {new Date(booking.ends_at).toLocaleString("en-GB", { timeZone })}</span>
                {recommended ? (
                  <label>
                    Move to…
                    <select value="" disabled={busy} onChange={(event) => {
                      if (event.target.value) void moveBooking(booking, Number(event.target.value));
                    }}>
                      <option value="">Recommended: Table {recommended.number} ({recommended.capacity} seats)</option>
                      {candidates.map((table) => <option key={table.id} value={table.id}>Table {table.number} ({table.capacity} seats){table.id === recommended.id ? " - Recommended" : ""}</option>)}
                    </select>
                  </label>
                ) : <p>No suitable free table.</p>}
              </div>
            );
          })}
          {error && <p role="alert">{error}</p>}
          <button type="button" disabled={busy} onClick={() => void retire(retirement.tableId, retirement.number)}>
            {retirement.blockers.length > 0 ? "Retry retirement" : "Retire table"}
          </button>
        </ReservationDialog>
      )}
    </main>
  );
}

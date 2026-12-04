import { getReservationMarker } from "./reservationStatus";
import { useEffect, useRef, useState } from "react";
import type { Reservation, RestaurantTable } from "./types";
import type { PointerEvent } from "react";
import { updateReservation } from "./api";
import ReservationDialog from "./ReservationDialog";

type FloorPlanProps = {
  restaurantTimeZone: string;
  now: number;
  tables: RestaurantTable[];
  highlightedTableIds: number[];
  selectedReservationId: number | null;
  reservations: Reservation[];
  hasSelectedDate: boolean;
  onSelectReservation: (id: number) => void;
  onReservationTransferred: (reservation: Reservation) => void;
};

const TABLE_WIDTH = 100;
const TABLE_HEIGHT = 64;
const PADDING = 16;

export default function FloorPlan({
  restaurantTimeZone,
  now,
  tables,
  highlightedTableIds,
  selectedReservationId,
  reservations,
  hasSelectedDate,
  onSelectReservation,
  onReservationTransferred,
}: FloorPlanProps) {
  const reservationTime = new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: restaurantTimeZone,
  });

  const shortTime = new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: restaurantTimeZone,
  });

  const [selectedTableId, setSelectedTableId] = useState<number | null>(null);

  const lastReservationByTable = useRef(new Map<number, number>());

  const drag = useRef<{
    pointerId: number;
    x: number;
    y: number;
    candidates: Reservation[];
    sourceId: number;
  } | null>(null);
  const suppressClick = useRef(false);
  const saving = useRef(false);
  const [targetId, setTargetId] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [choice, setChoice] = useState<{
    candidates: Reservation[];
    sourceId: number;
    destination: number;
  } | null>(null);

  const viewportRef = useRef<HTMLDivElement>(null);
  const [viewport, setViewport] = useState({ width: 0, height: 0 });
  const hasTables = tables.length > 0;

  useEffect(() => {
    const element = viewportRef.current;
    if (!element) {
      return;
    }

    const observer = new ResizeObserver(([entry]) => {
      setViewport({
        width: entry.contentRect.width,
        height: entry.contentRect.height,
      });
    });

    observer.observe(element);
    return () => observer.disconnect();
  }, [hasTables]);

  if (!hasTables) {
    return <p className="empty">No tables have been added yet.</p>;
  }

  const minX = Math.min(...tables.map((table) => table.x));
  const maxX = Math.max(...tables.map((table) => table.x));
  const minY = Math.min(...tables.map((table) => table.y));
  const maxY = Math.max(...tables.map((table) => table.y));

  const width = maxX - minX + TABLE_WIDTH + PADDING * 2;
  const height = maxY - minY + TABLE_HEIGHT + PADDING * 2;
  const scale = Math.min(viewport.width / width, viewport.height / height);
  const highlightedIds = new Set(highlightedTableIds);

  const reservationsByTable = new Map<number, Reservation[]>();

  for (const reservation of reservations) {
    if (reservation.status === "cancelled" || reservation.status === "departed" || reservation.status === "no_show") {
      continue;
    }

    for (const tableId of reservation.table_ids) {
      const assigned = reservationsByTable.get(tableId) ?? [];
      assigned.push(reservation);
      reservationsByTable.set(tableId, assigned);
    }
  }

  for (const assigned of reservationsByTable.values()) {
    assigned.sort(
      (first, second) =>
        Date.parse(first.starts_at) - Date.parse(second.starts_at),
    );
  }

  const selectedTable = tables.find((table) => table.id === selectedTableId);
  const selectedReservations = selectedTable
    ? reservationsByTable.get(selectedTable.id) ?? []
    : [];

  function startDrag(event: PointerEvent<HTMLButtonElement>, candidates: Reservation[], sourceId: number) {
    suppressClick.current = false;
    if (event.button !== 0 || !event.isPrimary || saving.current) return;

    drag.current = {
      pointerId: event.pointerId,
      x: event.clientX,
      y: event.clientY,
      candidates,
      sourceId,
    };
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  function getTarget(event: PointerEvent<HTMLButtonElement>) {
    const start = drag.current;
    if (!start || start.pointerId !== event.pointerId) return null;
    if (Math.hypot(event.clientX - start.x, event.clientY - start.y) < 8) return null;

    const element = document.elementFromPoint(event.clientX, event.clientY);
    const table = element?.closest<HTMLElement>("[data-floor-table-id]");
    if (!table || !viewportRef.current?.contains(table)) return null;

    const id = Number(table.dataset.floorTableId);
    return start.candidates.some((reservation) => !reservation.table_ids.includes(id))
      ? id
      : null;
  }

  function clearDrag(event: PointerEvent<HTMLButtonElement>) {
    if (drag.current?.pointerId !== event.pointerId) return;
    drag.current = null;
    setTargetId(null);
  }

  async function finishDrag(event: PointerEvent<HTMLButtonElement>) {
    const start = drag.current;
    if (!start || start.pointerId !== event.pointerId) return;

    const destination = getTarget(event);
    suppressClick.current = Math.hypot(event.clientX - start.x, event.clientY - start.y) >= 8;
    clearDrag(event);
    if (destination === null || saving.current) return;

    if (start.candidates.length > 1) {
      setChoice({ candidates: start.candidates, sourceId: start.sourceId, destination });
      return;
    }

    await moveReservation(start.candidates[0], start.sourceId, destination);
  }

  async function moveReservation(reservation: Reservation, sourceId: number, destination: number) {
    if (saving.current) return;
    setChoice(null);
    saving.current = true;
    setError("");
    try {
      const updated = await updateReservation(reservation.id, {
        table_ids: reservation.table_ids.map((id) =>
          id === sourceId ? destination : id,
        ),
      });
      onReservationTransferred(updated);
      setSelectedTableId(destination);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Unable to move the reservation.");
    } finally {
      saving.current = false;
    }
  }

  return (
    <>
        {choice && (
          <ReservationDialog
            title="Which reservation do you want to move?"
            variant="transfer"
            onDismiss={() => setChoice(null)}
          >
            <div className="transfer-options">
              {choice.candidates.map((reservation) => (
                <button
                  key={reservation.id}
                  type="button"
                  disabled={reservation.table_ids.includes(choice.destination)}
                  onClick={() => void moveReservation(reservation, choice.sourceId, choice.destination)}
                >
                  {shortTime.format(new Date(reservation.starts_at))} · {reservation.guest_name} · {reservation.guest_count}
                </button>
              ))}
            </div>
          </ReservationDialog>
        )}
        {error && <p className="error" role="alert">{error}</p>}
        <div
        className="floor-plan-scroll" ref={viewportRef}
        role="region"
        aria-label="Floor plan"
        tabIndex={0}
        >
        <div style={{ width: width * scale, height: height * scale }}>
        <ul className="floor-plan" style={{ width, height, transform: `scale(${scale})` }}>
            {tables.map((table) => {
            const isHighlighted = highlightedIds.has(table.id);
            const tableReservations = reservationsByTable.get(table.id) ?? [];
            const markers = tableReservations.map((reservation) =>
              getReservationMarker(reservation, now),
            );
            const tableStatus =
              (["overstayed", "arrived", "delayed", "scheduled"] as const)
                .find((marker) => markers.includes(marker)) ?? "empty";
            return (
                <li
                key={table.id}
                data-floor-table-id={table.id}
                data-table-status={tableStatus}
                data-drop-target={targetId === table.id}
                className={
                    isHighlighted ? "floor-table is-highlighted" : "floor-table"
                }
                style={{
                    left: table.x - minX + PADDING,
                    top: table.y - minY + PADDING,
                    width: TABLE_WIDTH,
                    height: TABLE_HEIGHT,
                }}
                >
                <button
                    className={tableReservations.length ? "floor-table-button reservation-drag" : "floor-table-button"}
                    type="button"
                    aria-pressed={selectedTableId === table.id}
                    disabled={!hasSelectedDate}
                    onPointerDown={tableReservations.length ? (event) => startDrag(event, tableReservations, table.id) : undefined}
                    onPointerMove={(event) => {
                      if (drag.current?.pointerId === event.pointerId) setTargetId(getTarget(event));
                    }}
                    onPointerUp={finishDrag}
                    onPointerCancel={clearDrag}
                    onLostPointerCapture={clearDrag}
                    onClick={(event) => {
                      if (event.detail === 0 || !suppressClick.current) {
                        setSelectedTableId(table.id);
                        const rememberedId = lastReservationByTable.current.get(table.id);
                        const reservation =
                          tableReservations.find((item) => item.id === selectedReservationId) ??
                          tableReservations.find((item) => item.id === rememberedId) ??
                          tableReservations[0];

                        if (reservation) {
                          lastReservationByTable.current.set(table.id, reservation.id);
                          onSelectReservation(reservation.id);
                        }
                      }
                      suppressClick.current = false;
                    }}
                    >
                    <strong>Table {table.number} · {table.capacity} seats</strong>

                    <span className="sr-only">{tableStatus}</span>
                    {tableReservations.map((reservation) => (
                      <span className="floor-table-next" key={reservation.id}>
                        {shortTime.format(new Date(reservation.starts_at))} · {reservation.guest_name} · {reservation.guest_count}
                      </span>
                    ))}
                    {isHighlighted && <span className="sr-only">Assigned</span>}
                </button>
                </li>
            );
            })}
        </ul>
        </div>
        </div>
        {!hasSelectedDate && <p>Select a date to see table reservations.</p>}

        {hasSelectedDate && selectedTable && (
        <section className="floor-table-details">
            <h3>Table {selectedTable.number}</h3>

            {selectedReservations.length === 0 ? (
            <p>No reservations for this date.</p>
            ) : (
            <ul>
                {selectedReservations.map((reservation) => (
                <li key={reservation.id}>
                    <button
                    type="button"
                    className="reservation-drag"
                    onPointerDown={(event) => startDrag(event, [reservation], selectedTable.id)}
                    onPointerMove={(event) => {
                      if (drag.current?.pointerId === event.pointerId) setTargetId(getTarget(event));
                    }}
                    onPointerUp={finishDrag}
                    onPointerCancel={clearDrag}
                    onLostPointerCapture={clearDrag}
                    onClick={(event) => {
                      if (event.detail === 0 || !suppressClick.current) {
                        lastReservationByTable.current.set(selectedTable.id, reservation.id);
                        onSelectReservation(reservation.id);
                      }
                      suppressClick.current = false;
                    }}
                    >
                    {reservation.guest_name}
                    {" · "}
                    {reservationTime.format(new Date(reservation.starts_at))}
                    {" – "}
                    {reservationTime.format(new Date(reservation.ends_at))}
                    </button>
                </li>
                ))}
            </ul>
            )}
        </section>
        )}
    </>
  );
}
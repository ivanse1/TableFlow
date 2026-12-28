import type { ReservationMarker } from "./reservationStatus";
import { getReservationMarker, markerLabels } from "./reservationStatus";
import { useEffect, useRef, useState } from "react";
import { DateTime } from "luxon";

import { getReservations, getTables, openEvents, updateReservationStatus } from "./api";
import type { Reservation, RestaurantTable } from "./types";

import ReservationForm from "./ReservationForm";
import FloorPlan from "./FloorPlan";
import ReservationDialog from "./ReservationDialog";

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | {
      status: "success";
      stale?: boolean;
      tables: RestaurantTable[];
      reservations: Reservation[];
    };



type ReservationListProps = {
  restaurantTimeZone: string;
  now: number;
  reservations: Reservation[];
  tables: RestaurantTable[];
  onEdit: (id: number) => void;
  onSelect: (id: number) => void;
  selectedId: number | null;
  pendingStatusId: number | null;
  onArrived: (reservation: Reservation) => void;
};

function ReservationList({
  restaurantTimeZone,
  now,
  reservations,
  tables,
  onEdit,
  onSelect,
  selectedId,
  pendingStatusId,
  onArrived,
}: ReservationListProps) {
  const dateFormatter = new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: restaurantTimeZone,
  });

  const timeFormatter = new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: restaurantTimeZone,
  });

  if (reservations.length === 0) {
    return <p className="empty">No reservations yet.</p>;
  }

  const tableNumbers = new Map(
    tables.map((table) => [table.id, table.number]),
  );

  return (
    <ul className="reservation-list">
      {reservations.map((reservation) => {
        const start = new Date(reservation.starts_at);
        const end = new Date(reservation.ends_at);

        const assignedTables = reservation.table_ids
          .map((id) => tableNumbers.get(id) ?? `ID ${id}`)
          .join(", ");

        return (
          <li key={reservation.id}>
            <button className="reservation-summary" type="button" aria-pressed={selectedId === reservation.id} onClick={() => onSelect(reservation.id)}>
              <strong>{reservation.guest_name}</strong>
              <span className="reservation-status">{markerLabels[getReservationMarker(reservation, now)]}</span>
              <span>
                {dateFormatter.format(start)}, {timeFormatter.format(start)}
                {" – "}
                {dateFormatter.format(end)}, {timeFormatter.format(end)}
              </span>
              <span>{reservation.guest_count} guests · Tables: {assignedTables || "Not assigned"}</span>
            </button>
            <div className="reservation-actions">
              <button type="button" onClick={() => onEdit(reservation.id)}>
                Edit
              </button>
              {reservation.status === "scheduled" && (
                <button
                  type="button"
                  disabled={pendingStatusId !== null}
                  onClick={() => onArrived(reservation)}
                >
                  {pendingStatusId === reservation.id ? "Saving…" : "Arrived"}
                </button>
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

type AppProps = {
  restaurantTimeZone: string;
  accountEmail: string;
  onProfile: () => void;
  onEditFloor?: () => void;
  onLogout: () => void;
  logoutPending: boolean;
  logoutError: string;
};

export default function App({ restaurantTimeZone, accountEmail, onProfile, onEditFloor, onLogout, logoutPending, logoutError }: AppProps) {
  const [state, setState] = useState<LoadState>({
    status: "loading",
  });
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 5_000);
    return () => window.clearInterval(timer);
  }, []);

  const [hiddenMarkers, setHiddenMarkers] = useState<ReservationMarker[]>([]);
  const [reloadKey, setReloadKey] = useState(0);
  const [selectedReservationId, setSelectedReservationId] = useState<number | null>(null);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [isCreatingReservation, setIsCreatingReservation] = useState(false);
  const [cancellingId, setCancellingId] = useState<number | null>(null);
  const [cancelError, setCancelError] = useState("");

  const [selectedDate, setSelectedDate] = useState(
    () => DateTime.now().setZone(restaurantTimeZone).toISODate() ?? "",
  );

  const paused = editingId !== null || isCreatingReservation;
  const revision = useRef(0);

  useEffect(() => {
    if (paused) return;

    let active: AbortController | null = null;

    let disposed = false;
    let queued = false;

    async function loadData() {
      if (disposed || document.hidden) return;
      if (active) {
        queued = true;
        return;
      }

      const controller = new AbortController();
      active = controller;
      const startedAtRevision = revision.current;
      const timeout = window.setTimeout(() => controller.abort(), 12_000);

      try {
        const [tables, reservations] = await Promise.all([
          getTables(controller.signal),
          getReservations(controller.signal),
        ]);

        if (active && startedAtRevision === revision.current) {
          setState({ status: "success", tables, reservations });
        }
      } catch (error) {
        if (!active) return;

        const message = controller.signal.aborted
          ? "Request timed out."
          : error instanceof Error ? error.message : "Unable to load data.";
        controller.abort();
        setState((current) =>
          current.status === "success"
            ? { ...current, stale: true }
            : { status: "error", message },
        );
      } finally {
        window.clearTimeout(timeout);
        active = null;
        if (queued && !disposed) {
          queued = false;
          void loadData();
        }
      }
    }

    const socket = openEvents();
    socket.onopen = loadData;
    socket.onmessage = (event) => {
      if (event.data === "changed") void loadData();
    };
    void loadData();
    const timer = window.setInterval(loadData, 15_000);
    document.addEventListener("visibilitychange", loadData);
    window.addEventListener("online", loadData);

    return () => {
      disposed = true;
      socket.close();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", loadData);
      window.removeEventListener("online", loadData);
      active?.abort();
      active = null;
    };
  }, [reloadKey, paused]);

  function applySavedReservation(reservation: Reservation) {
    revision.current += 1;
    setState((current) => {
      if (current.status !== "success") {
        return current;
      }

      const reservations = [
        ...current.reservations.filter((item) => item.id !== reservation.id),
        reservation,
      ].sort(
        (first, second) =>
          Date.parse(first.starts_at) - Date.parse(second.starts_at),
      );

      return { ...current, reservations };
    });
  }

  function handleReservationSaved(reservation: Reservation) {
    applySavedReservation(reservation);
    setSelectedReservationId(reservation.id);
    setEditingId(null);
    setIsCreatingReservation(false);
  }

  async function handleReservationStatus(
    reservation: Reservation,
    status: Reservation["status"],
  ) {
    if (cancellingId !== null) {
      return;
    }

    if (
      status === "cancelled" &&
      !window.confirm(`Cancel the reservation for ${reservation.guest_name}?`)
    ) {
      return;
    }

    setCancelError("");
    setCancellingId(reservation.id);

    try {
      const updated = await updateReservationStatus(reservation, status);
      applySavedReservation(updated);
    } catch (error) {
      setCancelError(
        error instanceof Error
          ? error.message
          : "Unable to update the reservation status.",
      );
    } finally {
      setCancellingId(null);
    }
  }

  function selectReservation(id: number) {
    setSelectedReservationId(id);
    setEditingId(null);
  }

  function openReservation(id: number) {
    setCancelError("");
    setSelectedReservationId(id);
    setEditingId(id);
  }

  const editingReservation =
    state.status === "success"
      ? state.reservations.find((item) => item.id === editingId)
      : undefined;

  const selectedReservation =
    state.status === "success"
      ? state.reservations.find((item) => item.id === selectedReservationId)
      : undefined;

  const day = selectedDate
    ? DateTime.fromISO(selectedDate, { zone: restaurantTimeZone })
    : null;

  const [guestSearch, setGuestSearch] = useState("");
  const dayStart = day?.startOf("day").toMillis();
  const nextDayStart = day?.plus({ days: 1 }).startOf("day").toMillis();

  const reservationsForDay =
    state.status === "success"
      ? state.reservations.filter(
          (reservation) =>
            dayStart === undefined ||
            nextDayStart === undefined ||
            (
              Date.parse(reservation.starts_at) < nextDayStart &&
              Date.parse(reservation.ends_at) > dayStart
            ),
        )
      : [];

  const searchTerm = guestSearch.trim().toLowerCase();

  const visibleReservations = reservationsForDay.filter((reservation) =>
    reservation.guest_name.toLowerCase().includes(searchTerm) &&
    !hiddenMarkers.includes(getReservationMarker(reservation, now)),
  );
  return (
    <main className="app">
      <header className="page-header">
        <div>
          <p className="eyebrow">Restaurant management</p>
          <h1>TableFlow</h1>
          <p className="subtitle">
            Tables and reservations · {restaurantTimeZone} time
            {state.status === "success" && state.stale && (
              <strong role="status"> · Data may be outdated. {paused ? "Sync paused." : "Retrying…"}</strong>
            )}
          </p>
        </div>

        <button
          type="button"
          disabled={paused || state.status === "loading" || cancellingId !== null}
          onClick={() => {
            setCancelError("");
            setReloadKey((value) => value + 1);
          }}
        >
          {state.status === "loading" ? "Loading…" : "Refresh"}
        </button>
        <div>
          {onEditFloor && <button type="button" onClick={onEditFloor}>Edit floor plan</button>}
          <button type="button" onClick={onProfile}>{accountEmail} · Profile</button>
          <button type="button" disabled={logoutPending} onClick={onLogout}>Sign out</button>
          {logoutError && <p role="alert">{logoutError}</p>}
        </div>
      </header>

      {state.status === "loading" && (
        <p role="status">Loading tables and reservations…</p>
      )}

      {state.status === "error" && (
        <div className="error" role="alert">
          <strong>Data unavailable</strong>
          <p>{state.message}</p>
          <p>Check your connection and click Refresh.</p>
        </div>
      )}

      {state.status === "success" && (
        <>
          <div className="workspace">
  <section className="panel">
              <h2>Reservations · {visibleReservations.length}</h2>
              <button
                className="create-reservation-button"
                type="button"
                onClick={() => setIsCreatingReservation(true)}
              >
                + Create reservation
              </button>
              <div className="reservation-filters">
                <label>
                  Reservation date
                  <input
                    type="date"
                    value={selectedDate}
                    onChange={(event) => setSelectedDate(event.currentTarget.value)}
                  />
                </label>
                <label>
                  Guest name
                  <input
                    type="search"
                    value={guestSearch}
                    onChange={(event) => setGuestSearch(event.currentTarget.value)}
                    placeholder="Search by guest name"
                  />
                </label>
                <button
                  type="button"
                  onClick={() => setSelectedDate("")}
                  disabled={!selectedDate}
                >
                  Show all dates
                </button>
              </div>

              {cancelError && !editingReservation && (
                <p className="error" role="alert">{cancelError}</p>
              )}

              <fieldset>
                <legend>Show statuses</legend>
                {(Object.keys(markerLabels) as ReservationMarker[]).map((marker) => (
                  <label key={marker}>
                    <input
                      type="checkbox"
                      checked={!hiddenMarkers.includes(marker)}
                      onChange={(event) => {
                        const checked = event.currentTarget.checked;
                        setHiddenMarkers((current) =>
                          checked
                            ? current.filter((item) => item !== marker)
                            : [...current, marker],
                        );
                      }}
                    />
                    {markerLabels[marker]}{" "}
                  </label>
                ))}
              </fieldset>

              <ReservationList
                restaurantTimeZone={restaurantTimeZone}
                now={now}
                reservations={visibleReservations}
                tables={state.tables}
                onEdit={openReservation}
                onSelect={selectReservation}
                selectedId={selectedReservationId}
                pendingStatusId={cancellingId}
                onArrived={(reservation) => void handleReservationStatus(reservation, "arrived")}
              />
            </section>
                      <section className="panel floor-plan-panel">
              <h2>Floor plan · {state.tables.length}</h2>
              <FloorPlan
                restaurantTimeZone={restaurantTimeZone}
                now={now}
                tables={state.tables}
                highlightedTableIds={selectedReservation?.table_ids ?? []}
                selectedReservationId={selectedReservationId}
                reservations={selectedDate ? reservationsForDay : []}
                hasSelectedDate={Boolean(selectedDate)}
                onSelectReservation={openReservation}
                onReservationTransferred={applySavedReservation}
              />
            </section>
          </div>
          {isCreatingReservation && (
            <ReservationDialog
              title="Create reservation"
              variant="create"
              onDismiss={() => setIsCreatingReservation(false)}
            >
              <ReservationForm
                restaurantTimeZone={restaurantTimeZone}
                tables={state.tables}
                onSaved={handleReservationSaved}
                onCancelEdit={() => setIsCreatingReservation(false)}
              />
            </ReservationDialog>
          )}

          {editingReservation && (
            <ReservationDialog
              title={editingReservation.guest_name}
              variant="details"
              onDismiss={() => setEditingId(null)}
            >
              <p className="reservation-status">{markerLabels[getReservationMarker(editingReservation, now)]}</p>
              <p>Arrived: {editingReservation.arrived_at
                ? new Date(editingReservation.arrived_at).toLocaleString("en-GB", { timeZone: restaurantTimeZone })
                : "—"}</p>
              <p>Departed: {editingReservation.departed_at
                ? new Date(editingReservation.departed_at).toLocaleString("en-GB", { timeZone: restaurantTimeZone })
                : "—"}</p>
              <details>
                <summary>Status history</summary>
                {editingReservation.status_history.length ? (
                  <ol>
                    {editingReservation.status_history.map((entry, index) => (
                      <li key={`${entry.changed_at}:${index}`}>
                        {new Date(entry.changed_at).toLocaleString("en-GB", { timeZone: restaurantTimeZone })}
                        {" · "}{markerLabels[entry.previous_status]}{" → "}{markerLabels[entry.status]}
                      </li>
                    ))}
                  </ol>
                ) : <p>No recorded changes.</p>}
              </details>
              {(editingReservation.status === "scheduled" || editingReservation.status === "arrived") && (
                <ReservationForm
                  restaurantTimeZone={restaurantTimeZone}
                  key={editingReservation.id}
                  tables={state.tables}
                  reservation={editingReservation}
                  onSaved={handleReservationSaved}
                  onCancelEdit={() => setEditingId(null)}
                />
              )}

              {cancelError && (
                <p className="error" role="alert">
                  {cancelError}
                </p>
              )}

              {editingReservation.status === "scheduled" && (
                <>
                  <button type="button" disabled={cancellingId !== null}
                    onClick={() => void handleReservationStatus(editingReservation, "arrived")}>
                    Mark as arrived
                  </button>
                  <button type="button" disabled={cancellingId !== null}
                    onClick={() => void handleReservationStatus(editingReservation, "cancelled")}>
                    Cancel reservation
                  </button>
                  {now >= Date.parse(editingReservation.starts_at) && (
                    <button type="button" disabled={cancellingId !== null}
                      onClick={() => void handleReservationStatus(editingReservation, "no_show")}>
                      Mark as no-show
                    </button>
                  )}
                </>
              )}
              {editingReservation.status === "arrived" && (
                <button type="button" disabled={cancellingId !== null}
                  onClick={() => void handleReservationStatus(editingReservation, "departed")}>
                  Mark as departed
                </button>
              )}
              {editingReservation.status === "arrived" && (
                <button type="button" disabled={cancellingId !== null}
                  onClick={() => void handleReservationStatus(editingReservation, "scheduled")}>
                  Undo arrival
                </button>
              )}
              {editingReservation.status === "no_show" && (
                <button type="button" disabled={cancellingId !== null}
                  onClick={() => void handleReservationStatus(editingReservation, "scheduled")}>
                  Undo no-show
                </button>
              )}
              {editingReservation.status === "departed" && (
                <button type="button" disabled={cancellingId !== null}
                  onClick={() => void handleReservationStatus(editingReservation, "arrived")}>
                  Undo departure
                </button>
              )}
            </ReservationDialog>
          )}
        </>
      )}
    </main>
  );
}
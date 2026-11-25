import { useState } from "react";

import { updateReservation } from "./api";
import type { Reservation, RestaurantTable } from "./types";

type ReservationTransferProps = {
  reservation: Reservation;
  sourceTableId: number;
  tables: RestaurantTable[];
  onSaved: (reservation: Reservation) => void;
  onDismiss: () => void;
};

export default function ReservationTransfer({
  reservation,
  sourceTableId,
  tables,
  onSaved,
  onDismiss,
}: ReservationTransferProps) {
  const [target, setTarget] = useState("");
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState("");

  const availableTargets = tables.filter(
    (table) => !reservation.table_ids.includes(table.id),
  );

  async function save(action: "move" | "add") {
    const targetTable = availableTargets.find(
      (table) => String(table.id) === target,
    );

    if (!targetTable || isSaving) {
      return;
    }

    const tableIds =
      action === "move"
        ? reservation.table_ids.map((id) =>
            id === sourceTableId ? targetTable.id : id,
          )
        : [...reservation.table_ids, targetTable.id];

    setError("");
    setIsSaving(true);

    try {
      const updated = await updateReservation(reservation.id, {
        table_ids: tableIds,
      });
      onSaved(updated);
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "Unable to update the table assignment.",
      );
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <fieldset disabled={isSaving}>
      <legend>Change tables for {reservation.guest_name}</legend>

      <label>
        Target table
        <select
          value={target}
          onChange={(event) => {
            setTarget(event.currentTarget.value);
            setError("");
          }}
        >
          <option value="">
            {availableTargets.length
              ? "Select a table"
              : "No other tables available"}
          </option>
          {availableTargets.map((table) => (
            <option key={table.id} value={table.id}>
              Table {table.number} ({table.capacity} seats)
            </option>
          ))}
        </select>
      </label>

      <button type="button" disabled={!target} onClick={() => void save("move")}>
        Move to this table
      </button>
      <button type="button" disabled={!target} onClick={() => void save("add")}>
        Add this table
      </button>
      <button type="button" onClick={onDismiss}>
        Back
      </button>

      {isSaving && <p role="status">Saving table assignment…</p>}
      {error && <p role="alert">{error}</p>}
    </fieldset>
  );
}
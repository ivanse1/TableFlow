import { useState } from "react";
import type { FormEvent } from "react";

import { createReservation, updateReservation } from "./api";
import type { Reservation, ReservationSource, RestaurantTable } from "./types";

import { DateTime } from "luxon";

type ReservationFormProps = {
  restaurantTimeZone: string;
  tables: RestaurantTable[];
  reservation?: Reservation;
  onSaved: (reservation: Reservation) => void;
  onCancelEdit: () => void;
};

// Place this function before ReservationForm.
function parseRestaurantTime(value: FormDataEntryValue | null, restaurantTimeZone: string): Date | null {
  if (typeof value !== "string") {
    return null;
  }

  const time = DateTime.fromISO(value, { zone: restaurantTimeZone });

  if (
    !time.isValid ||
    time.toFormat("yyyy-MM-dd'T'HH:mm") !== value ||
    time.getPossibleOffsets().length !== 1
  ) {
    return null;
  }

  return time.toJSDate();
}

export default function ReservationForm({
  restaurantTimeZone,
  tables,
  reservation,
  onSaved,
  onCancelEdit
}: ReservationFormProps) {
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const initialStart = reservation
    ? DateTime.fromISO(reservation.starts_at, { zone: restaurantTimeZone })
        .toFormat("yyyy-MM-dd'T'HH:mm")
    : "";

  const initialEnd = reservation
    ? DateTime.fromISO(reservation.ends_at, { zone: restaurantTimeZone })
        .toFormat("yyyy-MM-dd'T'HH:mm")
    : "";

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const form = event.currentTarget;
    const fields = new FormData(form);

    setError("");
    setNotice("");

    const guestName = String(fields.get("guestName") ?? "").trim();
    const guestCount = Number(fields.get("guestCount"));
    const guestEmail = String(fields.get("guestEmail") ?? "").trim() || null;
    const guestPhone = String(fields.get("guestPhone") ?? "").trim() || null;
    const internalNotes = String(fields.get("internalNotes") ?? "").trim() || null;
    const source = (String(fields.get("source") ?? "") || null) as ReservationSource | null;
    const startInput = fields.get("startsAt");
    const endInput = fields.get("endsAt");
    const startUnchanged = !!reservation && startInput === initialStart;
    const endUnchanged = !!reservation && endInput === initialEnd;

    const startsAt = reservation && startUnchanged
      ? new Date(reservation.starts_at)
      : parseRestaurantTime(startInput, restaurantTimeZone);

    const endsAt = reservation && endUnchanged
      ? new Date(reservation.ends_at)
      : parseRestaurantTime(endInput, restaurantTimeZone);

    if (!guestName || !Number.isInteger(guestCount) || guestCount < 1) {
      setError("Enter a guest name and a whole guest count of at least 1.");
      return;
    }

    if (!startsAt || !endsAt || endsAt <= startsAt) {
        setError(
            "Enter valid restaurant times. The end must be after the start. Choose a different time if it falls during a clock change.",
        );
        return;
    }

    setIsSubmitting(true);

    try {
      const tableIds = fields.getAll("tableId").map(Number);

      if (reservation) {
        const sameTables =
          tableIds.length === reservation.table_ids.length &&
          tableIds.every((id) => reservation.table_ids.includes(id));

        const changes = {
          ...(guestName !== reservation.guest_name && { guest_name: guestName }),
          ...(guestCount !== reservation.guest_count && { guest_count: guestCount }),
          ...(guestEmail !== reservation.guest_email && { guest_email: guestEmail }),
          ...(guestPhone !== reservation.guest_phone && { guest_phone: guestPhone }),
          ...(internalNotes !== reservation.internal_notes && { internal_notes: internalNotes }),
          ...(source !== reservation.source && { source }),
          ...(!startUnchanged && { starts_at: startsAt.toISOString() }),
          ...(!endUnchanged && { ends_at: endsAt.toISOString() }),
          ...(!sameTables && { table_ids: tableIds }),
        };

        if (Object.keys(changes).length === 0) {
          setNotice("No changes to save.");
          return;
        }

        const updated = await updateReservation(reservation.id, changes);
        onSaved(updated);
        return;
      }

      const created = await createReservation({
        guest_name: guestName,
        guest_count: guestCount,
        guest_email: guestEmail,
        guest_phone: guestPhone,
        internal_notes: internalNotes,
        source,
        starts_at: startsAt.toISOString(),
        ends_at: endsAt.toISOString(),
        table_ids: tableIds,
      });

      onSaved(created);
      form.reset();
      setNotice("Reservation created.");
    } catch (error) {
      setError(
        error instanceof Error
          ? error.message
          : "Unable to create the reservation.",
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <form className="reservation-form" onSubmit={handleSubmit}>
      <fieldset disabled={isSubmitting}>
        <legend>{reservation ? "Edit reservation" : "New reservation"}</legend>

        <div className="form-fields">
          <label>
            Guest name
            <input name="guestName" required maxLength={100} defaultValue={reservation?.guest_name} />
          </label>

          <label>
            Guest count
            <input
              name="guestCount"
              type="number"
              min={1}
              step={1}
              defaultValue={reservation?.guest_count ?? 2}
              required
            />
          </label>

          <label>
            Starts at
            <input name="startsAt" type="datetime-local" defaultValue={initialStart} required />
          </label>

          <label>
            Ends at
            <input name="endsAt" type="datetime-local" defaultValue={initialEnd} required />
          </label>
        </div>

        <fieldset>
          <legend>Guest details (optional)</legend>
          <div className="form-fields">
            <label>
              Guest email
              <input name="guestEmail" type="email" maxLength={254} defaultValue={reservation?.guest_email ?? ""} />
            </label>
            <label>
              Guest phone
              <input name="guestPhone" type="tel" maxLength={40} defaultValue={reservation?.guest_phone ?? ""} />
            </label>
            <label>
              Booking source
              <select name="source" defaultValue={reservation?.source ?? ""}>
                <option value="">Not specified</option>
                <option value="phone">Phone</option>
                <option value="email">Email</option>
                <option value="in_person">In person</option>
                <option value="other">Other</option>
              </select>
            </label>
            <label>
              Internal notes
              <textarea name="internalNotes" maxLength={1000} defaultValue={reservation?.internal_notes ?? ""} />
            </label>
          </div>
        </fieldset>

        <p>Enter reservation times in {restaurantTimeZone} time.</p>

        <fieldset>
          <legend>Tables (optional)</legend>

          {tables.length === 0 && <p>No tables available to select.</p>}

          <div className="table-options">
            {tables.map((table) => (
              <label key={table.id}>
                <input name="tableId" type="checkbox" value={table.id} defaultChecked={reservation?.table_ids.includes(table.id) ?? false} />
                Table {table.number} ({table.capacity} seats)
              </label>
            ))}
          </div>
        </fieldset>

        <button type="submit">
          {isSubmitting ? "Saving…" : reservation ? "Save changes" : "Create reservation"}
        </button>

        {reservation && (
          <button type="button" onClick={onCancelEdit}>
            Cancel edit
          </button>
        )}
      </fieldset>

      {error && <p className="error" role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
    </form>
  );
}
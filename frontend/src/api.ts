import type { Reservation, RestaurantTable, ReservationCreate, ReservationUpdate } from "./types";

const API_URL = "http://127.0.0.1:8765/api";

async function getJson<T>(
  path: string,
  signal: AbortSignal,
): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, { signal });

  if (!response.ok) {
    throw new Error(
      `Unable to load data: HTTP ${response.status}`,
    );
  }

  return response.json() as Promise<T>;
}

export function getTables(signal: AbortSignal) {
  return getJson<RestaurantTable[]>("/tables", signal);
}

export function getReservations(signal: AbortSignal) {
  return getJson<Reservation[]>("/reservations", signal);
}

async function saveReservation(
  path: string,
  method: "POST" | "PATCH",
  payload: ReservationCreate | ReservationUpdate,
): Promise<Reservation> {
  const response = await fetch(`${API_URL}${path}`, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (response.status === 404 && method === "PATCH") {
    throw new Error("This reservation or a selected table no longer exists.");
  }

  if (response.status === 409) {
    throw new Error(
      "A selected table is already booked for this time. Choose another table or time.",
    );
  }

  if (response.status === 422) {
    throw new Error("Check the guest name, guest count, and reservation times.");
  }

  if (!response.ok) {
    throw new Error(`Unable to save the reservation: HTTP ${response.status}.`);
  }

  return response.json() as Promise<Reservation>;
}

export function createReservation(reservation: ReservationCreate) {
  return saveReservation("/reservations", "POST", reservation);
}

export function updateReservation(id: number, changes: ReservationUpdate) {
  return saveReservation(`/reservations/${id}`, "PATCH", changes);
}

export async function updateReservationStatus(
  id: number,
  status: Reservation["status"],
): Promise<Reservation> {
  const response = await fetch(`${API_URL}/reservations/${id}/status`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status }),
  });

  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(
      typeof body?.detail === "string"
        ? body.detail
        : `Unable to update the reservation status: HTTP ${response.status}.`,
    );
  }

  return response.json() as Promise<Reservation>;
}

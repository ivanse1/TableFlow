import type { Reservation, RestaurantTable, ReservationCreate, ReservationUpdate } from "./types";

const API_URL = `http://${window.location.hostname}:8765/api`;

export function openEvents() {
  const url = new URL(API_URL + "/events");
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return new WebSocket(url);
}

export const SESSION_EXPIRED = "tableflow-session-expired";

async function request(path: string, options?: RequestInit): Promise<Response> {
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    credentials: "include",
  });
  if (response.status === 401 && path !== "/auth/browser-login") {
    window.dispatchEvent(new Event(SESSION_EXPIRED));
  }
  return response;
}

export type OpeningDay = { opens_at: string; closes_at: string; last_seating_at: string | null } | null;

export function getOpeningHours(signal: AbortSignal) {
  return getJson<{ days: OpeningDay[] | null; default_booking_minutes: number; max_online_party_size: number | null }>("/restaurant/opening-hours", signal);
}

export async function saveOnlinePartySize(maxOnlinePartySize: number | null) {
  const response = await request("/restaurant/online-party-size", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ max_online_party_size: maxOnlinePartySize }),
  });
  if (!response.ok) {
    throw new Error(response.status === 422 ? "Enter a valid whole number of guests." : "Unable to save the online party size limit.");
  }
}

export async function saveOpeningHours(days: OpeningDay[], defaultBookingMinutes: number) {
  const response = await request("/restaurant/opening-hours", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ days, default_booking_minutes: defaultBookingMinutes }),
  });
  if (!response.ok) {
    throw new Error(response.status === 422 ? "Check the hours, last seating and standard duration." : "Unable to save opening hours.");
  }
}

export type Account = { id: number; email: string; restaurant_id: number; role: string; password_change_required: boolean };

export type SessionProfile = Account & { time_zone: string; restaurant_address: string | null };

export function getAccount(signal: AbortSignal) {
  return getJson<SessionProfile>("/auth/me", signal);
}

export async function activateOwner(token: string, password: string) {
  const response = await request("/auth/owner-activation", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, password }),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "Unable to activate the account.");
  }
}

export async function signIn(email: string, password: string) {
  const response = await request("/auth/browser-login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!response.ok) {
    throw new Error(response.status === 401 ? "Invalid email or password." : "Unable to sign in.");
  }
}

export async function changePassword(currentPassword: string, newPassword: string) {
  const response = await request("/auth/password", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "Unable to change password.");
  }
}

export async function createStaff(email: string, role: string, temporaryPassword: string): Promise<Account> {
  const response = await request("/staff", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, role, temporary_password: temporaryPassword }),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "Unable to create the account. Check the form and try again.");
  }
  return response.json() as Promise<Account>;
}

export async function signOut() {
  const response = await request("/auth/logout", { method: "POST" });
  if (!response.ok && response.status !== 401) {
    throw new Error("Unable to sign out.");
  }
}

async function getJson<T>(
  path: string,
  signal: AbortSignal,
): Promise<T> {
  const response = await request(path, { signal });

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

export type TableDetails = Omit<RestaurantTable, "id">;

export async function saveTable(details: Partial<TableDetails>, id?: number): Promise<RestaurantTable> {
  const response = await request(id === undefined ? "/tables" : `/tables/${id}`, {
    method: id === undefined ? "POST" : "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(details),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "Unable to save the table.");
  }
  return response.json();
}

export async function retireTable(id: number): Promise<number[]> {
  const response = await request(`/tables/${id}/retire`, { method: "POST" });
  if (response.ok) return [];

  const body = await response.json().catch(() => null);
  if (response.status === 409 && Array.isArray(body?.detail?.reservation_ids)) {
    return body.detail.reservation_ids;
  }
  throw new Error(typeof body?.detail === "string" ? body.detail : "Unable to retire the table.");
}

export function getReservations(signal: AbortSignal) {
  return getJson<Reservation[]>("/reservations", signal);
}

async function saveReservation(
  path: string,
  method: "POST" | "PATCH",
  payload: ReservationCreate | ReservationUpdate,
): Promise<Reservation> {
  const response = await request(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (response.status === 404 && method === "PATCH") {
    throw new Error("This reservation or a selected table no longer exists.");
  }

  if (response.status === 409) {
    const body = await response.json().catch(() => null);
    throw new Error(
      typeof body?.detail === "string" && !body.detail.startsWith("Conflict with reservation ")
        ? body.detail
        : "A selected table is already booked for this time. Choose another table or time.",
    );
  }

  if (response.status === 422) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "Check the reservation details, including contact information and times.");
  }

  if (!response.ok) {
    throw new Error(`Unable to save the reservation: HTTP ${response.status}.`);
  }

  return response.json() as Promise<Reservation>;
}

export function createReservation(reservation: ReservationCreate) {
  return saveReservation("/reservations", "POST", reservation);
}

export function updateReservation({ id, version }: Reservation, changes: ReservationUpdate) {
  return saveReservation(`/reservations/${id}?version=${version}`, "PATCH", changes);
}

export async function updateReservationStatus(
  { id, version }: Reservation,
  status: Reservation["status"],
): Promise<Reservation> {
  const response = await request(`/reservations/${id}/status?version=${version}`, {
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

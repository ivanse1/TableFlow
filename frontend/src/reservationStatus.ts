import type { Reservation } from "./types";

export function getReservationMarker(reservation: Reservation, now: number) {
  if (reservation.status === "arrived" && now >= Date.parse(reservation.ends_at)) {
    return "overstayed";
  }

  if (reservation.status === "scheduled" && now >= Date.parse(reservation.starts_at)) {
    return "delayed";
  }

  return reservation.status;
}

export type ReservationMarker = ReturnType<typeof getReservationMarker>;

export const markerLabels: Record<ReservationMarker, string> = {
  scheduled: "Scheduled",
  delayed: "Delayed",
  arrived: "Arrived",
  overstayed: "Overstayed",
  departed: "Departed",
  cancelled: "Cancelled",
  no_show: "No-show",
};

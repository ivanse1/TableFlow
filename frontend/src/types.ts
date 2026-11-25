export type RestaurantTable = {
  id: number;
  number: number;
  capacity: number;
  x: number;
  y: number;
};

export type ReservationStatus = "scheduled" | "arrived" | "departed" | "cancelled" | "no_show";

export type Reservation = {
  status: ReservationStatus;
  arrived_at: string | null;
  departed_at: string | null;
  status_history: {
    previous_status: ReservationStatus;
    status: ReservationStatus;
    changed_at: string;
  }[];
  id: number;
  guest_name: string;
  guest_count: number;
  starts_at: string;
  ends_at: string;
  table_ids: number[];
};

export type ReservationCreate = Omit<Reservation, "id" | "status" | "arrived_at" | "departed_at" | "status_history">;

export type ReservationUpdate = Partial<ReservationCreate>;
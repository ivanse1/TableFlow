export type RestaurantTable = {
  id: number;
  number: number;
  capacity: number;
  x: number;
  y: number;
};

export type ReservationStatus = "scheduled" | "arrived" | "departed" | "cancelled" | "no_show";

export type ReservationSource = "phone" | "email" | "in_person" | "other";

export type Reservation = {
  version: number;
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
  guest_email: string | null;
  guest_phone: string | null;
  internal_notes: string | null;
  source: ReservationSource | null;
  starts_at: string;
  ends_at: string;
  table_ids: number[];
};

type ReservationDetailField = "guest_email" | "guest_phone" | "internal_notes" | "source";

export type ReservationCreate =
  Omit<Reservation, "id" | "version" | "status" | "arrived_at" | "departed_at" | "status_history" | ReservationDetailField>
  & Partial<Pick<Reservation, ReservationDetailField>>;

export type ReservationUpdate = Partial<ReservationCreate> & {
  replace_table?: { source_id: number; target_id: number };
};
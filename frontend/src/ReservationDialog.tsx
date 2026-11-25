import { useEffect, useRef } from "react";
import type { ReactNode } from "react";

type ReservationDialogProps = {
  title: string;
  variant: "create" | "details" | "transfer";
  onDismiss: () => void;
  children: ReactNode;
};

export default function ReservationDialog({
  title,
  variant,
  onDismiss,
  children,
}: ReservationDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) {
      return;
    }

    dialog.showModal();

    return () => dialog.close();
  }, []);

  return (
    <dialog
      ref={dialogRef}
      className={`reservation-dialog reservation-dialog--${variant}`}
      aria-labelledby="reservation-dialog-title"
      onCancel={(event) => {
        event.preventDefault();
        onDismiss();
      }}
    >
      <div className="reservation-dialog-content">
        <header className="reservation-dialog-header">
          <h2 id="reservation-dialog-title">{title}</h2>
          <button type="button" onClick={onDismiss}>
            Close
          </button>
        </header>

        {children}
      </div>
    </dialog>
  );
}
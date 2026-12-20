import { useEffect, useRef, useState, type ReactNode } from "react";
import { Problem } from "./Problem";

/**
 * Ask a handler to confirm something before it happens. It stays open with the
 * reason if it is refused. The browser keeps the focus inside, closes it on
 * Escape and puts the focus back afterwards.
 */
export function Dialog({
  title,
  action,
  danger = false,
  onConfirm,
  onClose,
  children,
}: Readonly<{
  title: string;
  action: string;
  /** Stops something or turns it down, so its button isn't green. */
  danger?: boolean;
  onConfirm: () => Promise<unknown>;
  onClose: () => void;
  children: ReactNode;
}>) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [working, setWorking] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  const close = () => {
    dialog.current?.close();
  };

  return (
    <dialog ref={dialog} aria-labelledby="dialog-title" onClose={onClose}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          setWorking(true);
          setProblem(null);
          onConfirm().then(close, (error: unknown) => {
            setWorking(false);
            setProblem((error as Error).message);
          });
        }}
      >
        <h2 id="dialog-title">{title}</h2>
        {children}
        <Problem message={problem} />
        <footer>
          <button type="button" className="quiet" onClick={close}>
            Cancel
          </button>
          <button
            type="submit"
            className={danger ? "danger" : undefined}
            disabled={working}
          >
            {action}
          </button>
        </footer>
      </form>
    </dialog>
  );
}

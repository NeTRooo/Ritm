import { useEffect, useRef, useState, type ReactNode } from "react";
import { X } from "lucide-react";
import type { User } from "./api";

export function Brand() {
  return (
    <div className="brand">
      <img src="/mark.svg" width="38" alt="" />
      Ритм
    </div>
  );
}
export function Avatar({ user }: { user: Pick<User, "id" | "name"> }) {
  const initials = user.name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((s) => s[0])
    .join("")
    .toUpperCase();
  return (
    <span
      aria-label={user.name}
      title={user.name}
      className={"avatar tone" + (user.id % 5)}
    >
      {initials}
    </span>
  );
}
export function Modal({
  title,
  close,
  children,
  wide = false,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      className={wide ? "wide" : ""}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="pane">
        <header>
          <h2>{title}</h2>
          <button className="icon" aria-label="Закрыть" onClick={close}>
            <X />
          </button>
        </header>
        {children}
      </div>
    </dialog>
  );
}

export function useSubmit() {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  async function submit(action: () => Promise<void>) {
    if (pending) return;
    setPending(true);
    setError("");
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setPending(false);
    }
  }
  return {
    pending,
    submit,
    warning: error ? (
      <p className="error" role="alert">
        {error}
      </p>
    ) : null,
  };
}

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Icon } from "./Icon";

/* ---------------- toasts ---------------- */
interface ToastItem { id: number; text: string; action?: { label: string; onClick: () => void } }
const ToastCtx = createContext<(text: string, action?: ToastItem["action"]) => void>(() => {});

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const show = useCallback((text: string, action?: ToastItem["action"]) => {
    const id = Date.now() + Math.random();
    setItems((xs) => [...xs.slice(-2), { id, text, action }]);
    setTimeout(() => setItems((xs) => xs.filter((x) => x.id !== id)), 4200);
  }, []);
  return (
    <ToastCtx.Provider value={show}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {items.map((x) => (
          <div key={x.id} className="toast">
            <Icon name="check" size={18} />
            <span style={{ flex: 1 }}>{x.text}</span>
            {x.action && <button className="btn-link" onClick={x.action.onClick}>{x.action.label}</button>}
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}
export const useToast = () => useContext(ToastCtx);

/* ---------------- sheet (bottom sheet on mobile, dialog on wider screens) ---------------- */
export function Sheet({ open, onClose, title, children, closeLabel = "Close" }: {
  open: boolean; onClose: () => void; title: string; children: ReactNode; closeLabel?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const opener = useRef<Element | null>(null);
  useEffect(() => {
    if (!open) return;
    opener.current = document.activeElement;
    const el = ref.current;
    const focusables = () => Array.from(el?.querySelectorAll<HTMLElement>("button, [href], input, select, textarea, [tabindex]:not([tabindex='-1'])") ?? []).filter((x) => !x.hasAttribute("disabled"));
    (el?.querySelector<HTMLElement>("[data-autofocus]") ?? focusables().find((x) => x.tagName !== "BUTTON" || !x.classList.contains("icon-btn")) ?? focusables()[0])?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); onClose(); }
      if (e.key === "Tab") {
        const f = focusables();
        if (!f.length) return;
        const first = f[0], last = f[f.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    };
    document.addEventListener("keydown", onKey);
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prevOverflow;
      (opener.current as HTMLElement | null)?.focus?.();
    };
  }, [open, onClose]);
  if (!open) return null;
  // Rendered on <body> so no ancestor (animation, transform, overflow) can trap the fixed overlay.
  return createPortal(
    <div className="sheet-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="sheet" role="dialog" aria-modal="true" aria-labelledby="sheet-title" ref={ref}>
        <div className="sheet-grip" aria-hidden="true" />
        <div className="sheet-head">
          <h2 id="sheet-title">{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label={closeLabel}><Icon name="x" /></button>
        </div>
        {children}
      </div>
    </div>,
    document.body,
  );
}

/** Confirmation dialog for destructive actions (replaces window.confirm). */
export function ConfirmSheet({ open, title, body, confirmLabel, cancelLabel, onConfirm, onClose, busy }: {
  open: boolean; title: string; body: string; confirmLabel: string; cancelLabel: string; onConfirm: () => void; onClose: () => void; busy?: boolean;
}) {
  return (
    <Sheet open={open} onClose={onClose} title={title} closeLabel={cancelLabel}>
      <p className="muted">{body}</p>
      <div className="q-actions">
        <button className="btn btn-danger" onClick={onConfirm} disabled={busy}>{busy && <span className="spinner" aria-hidden="true" />}{confirmLabel}</button>
        <button className="btn btn-quiet" onClick={onClose} data-autofocus>{cancelLabel}</button>
      </div>
    </Sheet>
  );
}

import type { ReactNode } from "react";
import { statusText, useI18n } from "../lib/i18n";
import type { Kleene } from "../lib/types";
import { Icon } from "./Icon";

const ICON: Record<Kleene, string> = { T: "✓", F: "✕", U: "?" };

/** Three-valued status: icon + text + colour, so it never relies on colour alone. */
export function StatusBadge({ status, short = false }: { status: Kleene; short?: boolean }) {
  const { t } = useI18n();
  return (
    <span className={`badge badge-${status}`} data-status={status}>
      <span aria-hidden="true" className="badge-icon">{ICON[status]}</span>
      {statusText(t, status, short)}
    </span>
  );
}

export function SyntheticTag({ label }: { label?: string }) {
  return <span className="tag tag-synthetic" title={label}>Synthetic demo data</span>;
}

const ALERT_ICON = { info: "info", warn: "alert", error: "alert", ok: "check" } as const;

export function Alert({ kind = "info", title, children }: { kind?: "info" | "warn" | "error" | "ok"; title?: string; children: ReactNode }) {
  return (
    <div className={`alert alert-${kind}`} role={kind === "error" ? "alert" : "status"}>
      <Icon name={ALERT_ICON[kind]} size={18} />
      <div>{title && <strong className="alert-title">{title}</strong>}{children}</div>
    </div>
  );
}

export function ErrorBox({ error }: { error?: string | null }) {
  return error ? <Alert kind="error" title="Something went wrong">{error}</Alert> : null;
}

export function Loading({ label }: { label?: string }) {
  const { t } = useI18n();
  return <p className="muted" role="status" aria-live="polite"><span className="spinner" aria-hidden="true" /> {label ?? t("loading")}</p>;
}

export function Card({ children, className = "", as: As = "section", ...rest }: { children: ReactNode; className?: string; as?: "section" | "article" | "div"; [k: string]: unknown }) {
  return <As className={`card ${className}`} {...rest}>{children}</As>;
}

export function KV({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="kv">
      {items.map(([k, v]) => (<div key={k}><dt>{k}</dt><dd>{v ?? "—"}</dd></div>))}
    </dl>
  );
}

export function SourceLink({ url, children }: { url: string; children: ReactNode }) {
  // synthetic:// sources are not real web pages; render them as labelled text rather than a dead link.
  if (url.startsWith("synthetic://")) return <span className="source-synthetic" title={url}>{children} <small className="muted">(synthetic source)</small></span>;
  return <a href={url} target="_blank" rel="noopener noreferrer">{children}</a>;
}

export const fmtVal = (v: unknown): string => {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (Array.isArray(v)) return v.map(fmtVal).join(", ");
  if (typeof v === "number") return Number.isInteger(v) ? v.toLocaleString("en-IN") : v.toLocaleString("en-IN", { maximumFractionDigits: 3 });
  return String(v);
};
export const fmtDate = (s?: string | null) => (s ? new Date(s).toLocaleString() : "—");
export const pct = (x: number | null | undefined) => (x === null || x === undefined ? "—" : `${Math.round(x * 100)}%`);

import { useEffect, useState, useSyncExternalStore } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useUser } from "../lib/hooks";
import { useI18n, type StrKey } from "../lib/i18n";
import type { AttributeDef, Eligibility, Kleene, Lang, SchemeCard, TraceEntry } from "../lib/types";
import { Icon } from "./Icon";
import { useToast } from "./overlay";

/* ---------------- attribute schema (cached per language) ---------------- */
const attrCache = new Map<Lang, Promise<AttributeDef[]>>();
export function loadAttributes(lang: Lang) {
  if (!attrCache.has(lang)) attrCache.set(lang, api<AttributeDef[]>(`/api/attributes?lang=${lang}`).catch((e) => { attrCache.delete(lang); throw e; }));
  return attrCache.get(lang)!;
}
export function useAttributes() {
  const { lang } = useI18n();
  const [defs, setDefs] = useState<Record<string, AttributeDef> | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    loadAttributes(lang).then((d) => alive && setDefs(Object.fromEntries(d.map((a) => [a.name, a]))), (e: Error) => alive && setError(e.message));
    return () => { alive = false; };
  }, [lang]);
  return { defs, error };
}

/** Human formatting of an answer value. */
export function useFormat() {
  const { opt, lang } = useI18n();
  return (def: AttributeDef | undefined, v: unknown): string => {
    if (v === null || v === undefined || v === "") return "";
    if (typeof v === "boolean" || def?.type === "enum") return opt(v);
    if (typeof v === "number") {
      const n = v.toLocaleString(lang === "en" ? "en-IN" : `${lang}-IN`, { maximumFractionDigits: 2 });
      if (def?.unit === "INR") return `₹${n}`;
      if (def?.unit === "%") return `${n}%`;
      return n;
    }
    return String(v);
  };
}

/* ---------------- status ---------------- */
export type Status = Kleene | "none";
export const statusOf = (e?: Eligibility | null): Status => (!e ? "U" : e.no_approved_rules ? "none" : e.status);
const STATUS_ICON: Record<Status, "check" | "x" | "question" | "info"> = { T: "check", F: "x", U: "question", none: "info" };

/** Status = icon + words + colour; never colour alone. */
export function StatusPill({ status }: { status: Status }) {
  const { t } = useI18n();
  const cls = status === "none" ? "U" : status;
  return (
    <span className={`status status-${cls}`} data-status={status}>
      <span className="dot"><Icon name={STATUS_ICON[status]} size={14} /></span>
      {t(`st_${status}` as StrKey)}
    </span>
  );
}

const lowConfidence = (e: TraceEntry) => e.outcome === "U" && !e.missing;
const describe = (e: TraceEntry, lang: Lang) => e.description?.[lang] ?? e.description?.en ?? e.attribute.replace(/_/g, " ");

/** One plain sentence saying why a scheme has its status. */
export function useWhy() {
  const { t, lang } = useI18n();
  return (e: Eligibility, labels?: Record<string, AttributeDef>) => {
    if (e.no_approved_rules) return t("why_none");
    if (e.status === "T") return t("why_T");
    if (e.status === "F") {
      const failed = Object.entries(e.group_outcomes).filter(([, o]) => o === "F").map(([g]) => e.trace.find((x) => x.group_id === g)).filter(Boolean) as TraceEntry[];
      return t("why_F", { x: failed.map((x) => describe(x, lang)).join("; ") });
    }
    const names = e.missing_labels?.length ? e.missing_labels : e.missing_attributes.map((a) => labels?.[a]?.label ?? a.replace(/_/g, " "));
    const low = e.trace.filter(lowConfidence).map((x) => labels?.[x.attribute]?.label ?? x.attribute.replace(/_/g, " "));
    return t("why_U", { x: [...new Set([...names, ...low])].join(", ") });
  };
}

/** Criterion rows from the deterministic engine's trace, grouped (CNF: every group must hold, any rule within a group). */
export function CriteriaList({ e, defs }: { e: Eligibility; defs: Record<string, AttributeDef> | null }) {
  const { t, lang } = useI18n();
  const fmt = useFormat();
  if (e.no_approved_rules || e.trace.length === 0) return <p className="muted">{t("conds_none")}</p>;
  const groups = new Map<string, TraceEntry[]>();
  e.trace.forEach((x) => groups.set(x.group_id, [...(groups.get(x.group_id) ?? []), x]));
  return (
    <ul className="criteria-list">
      {[...groups.entries()].map(([gid, rules]) => {
        const outcome = (e.group_outcomes[gid] ?? rules[0].outcome) as Kleene;
        const low = outcome === "U" && rules.some(lowConfidence) && !rules.some((r) => r.missing && r.outcome === "U");
        const stateText = outcome === "U" ? (low ? t("crit_low") : t("crit_U")) : t(`crit_${outcome}` as StrKey);
        const answered = rules.find((r) => r.value_used !== null && r.value_used !== undefined);
        return (
          <li key={gid}>
            <span className={`crit-icon crit-${outcome}`}><Icon name={STATUS_ICON[outcome]} size={16} /></span>
            <div>
              <div className="crit-name">{rules.map((r) => describe(r, lang)).join(" · ")}</div>
              {rules.length > 1 && <p className="or-note">{t("any_one")}</p>}
              <div className={`crit-state ${outcome}`}>{stateText}</div>
              {answered && <div className="crit-detail">{t("your_answer", { x: fmt(defs?.[answered.attribute], answered.value_used) })}</div>}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

/* ---------------- saved schemes (citizen accounts) ---------------- */
let savedIds: Set<string> | null = null;
let savedFor: string | null = null;
const savedSubs = new Set<() => void>();
const emitSaved = () => savedSubs.forEach((f) => f());
const getSaved = () => savedIds;

export function useSaved() {
  const user = useUser();
  const { t } = useI18n();
  const toast = useToast();
  const nav = useNavigate();
  const loc = useLocation();
  const ids = useSyncExternalStore((cb) => { savedSubs.add(cb); return () => { savedSubs.delete(cb); }; }, getSaved, getSaved);
  const citizen = user?.role === "citizen";
  useEffect(() => {
    if (!citizen) { if (savedIds) { savedIds = null; savedFor = null; emitSaved(); } return; }
    if (savedFor === user!.user_id) return;
    savedFor = user!.user_id;
    api<SchemeCard[]>("/api/saved-schemes").then((xs) => { savedIds = new Set(xs.map((x) => x.scheme_id)); emitSaved(); }, () => { savedFor = null; });
  }, [citizen, user]);
  const toggle = async (id: string) => {
    if (!citizen) {
      toast(t("save_signin"), { label: t("signin"), onClick: () => nav("/login", { state: { from: loc.pathname + loc.search } }) });
      return;
    }
    const was = ids?.has(id);
    const next = new Set(ids ?? []);
    if (was) next.delete(id); else next.add(id);
    savedIds = next; emitSaved();
    try {
      await api(`/api/saved-schemes/${encodeURIComponent(id)}`, { method: was ? "DELETE" : "POST" });
      toast(t(was ? "unsaved_toast" : "saved_toast"));
    } catch {
      const back = new Set(savedIds ?? []); if (was) back.add(id); else back.delete(id);
      savedIds = back; emitSaved();
    }
  };
  return { isSaved: (id: string) => !!ids?.has(id), toggle };
}

export function SaveButton({ id, name }: { id: string; name: string }) {
  const { t } = useI18n();
  const { isSaved, toggle } = useSaved();
  const [bump, setBump] = useState(0);
  const on = isSaved(id);
  return (
    <button className="icon-btn" aria-pressed={on} aria-label={`${on ? t("unsave") : t("save")}: ${name}`} title={on ? t("unsave") : t("save")}
      onClick={() => { setBump((b) => b + 1); toggle(id); }}>
      <span key={bump} className={bump ? "bumped" : undefined} style={{ display: "inline-grid" }}><Icon name="bookmark" filled={on} /></span>
    </button>
  );
}

/* ---------------- scheme result row ---------------- */
export function SchemeRow({ s, e, defs, why: whyOverride, desc }: { s: SchemeCard; e?: Eligibility | null; defs?: Record<string, AttributeDef> | null; why?: string; desc?: string }) {
  const { t } = useI18n();
  const why = useWhy();
  const status = e ? statusOf(e) : null;
  const href = `/schemes/${encodeURIComponent(s.scheme_id)}`;
  const where = s.states.includes("ALL") || s.level === "central" ? t("all_india") : s.states.join(", ");
  return (
    <li className="result">
      <div className="result-top">
        <div>
          <p className="result-kicker">
            {s.category && <span>{categoryLabel(t, s.category)}</span>}
            {s.category && <span className="sep" aria-hidden="true">·</span>}
            <span>{s.level === "central" ? t("level_central") : t("level_state")}</span>
            {s.synthetic && <span className="tag tag-synthetic" style={{ marginLeft: 4 }}>{t("sample")}</span>}
          </p>
          <h3 className="result-title"><Link to={href}>{s.name}</Link></h3>
          {desc && <p className="small muted mt-2">{desc}</p>}
        </div>
        <SaveButton id={s.scheme_id} name={s.name} />
      </div>
      <p className="benefit"><Icon name="wallet" size={18} /><span><span className="sr-only">{t("benefit")}: </span>{s.benefit}</span></p>
      <p className="for"><Icon name="globe" size={18} /><span>{t("for_whom")}: {where}</span></p>
      {status && <div className="meta"><StatusPill status={status} /></div>}
      {(whyOverride || (e && e.status !== "T")) && <p className="why"><Icon name="lightbulb" size={16} />{whyOverride ?? why(e!, defs ?? undefined)}</p>}
      <div className="meta">
        <span className="view-link" aria-hidden="true">{t("view")}<Icon name="arrowRight" size={16} /></span>
      </div>
    </li>
  );
}

/** Plain-language label for a scheme category code from the API. */
export function categoryLabel(t: ReturnType<typeof useI18n>["t"], code: string) {
  const k = `catg_${code}` as StrKey;
  const s = t(k);
  return s === k ? code.replace(/_/g, " ") : s;
}

export function SkeletonRows({ n = 3 }: { n?: number }) {
  return (
    <div className="stack" aria-hidden="true">
      {Array.from({ length: n }).map((_, i) => (
        <div key={i} className="result"><div className="skeleton sk-line" style={{ width: "30%", marginTop: 0 }} /><div className="skeleton sk-title" /><div className="skeleton sk-line" style={{ width: "85%" }} /><div className="skeleton sk-line" style={{ width: "50%" }} /></div>
      ))}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message?: string | null; onRetry?: () => void }) {
  const { t } = useI18n();
  if (!message) return null;
  return (
    <div className="alert alert-error" role="alert">
      <Icon name="alert" size={18} />
      <div><strong className="alert-title">{t("something_wrong")}</strong><p>{message}</p>
        {onRetry && <button className="btn btn-secondary btn-sm mt-2" onClick={onRetry}><Icon name="refresh" size={16} />{t("retry")}</button>}</div>
    </div>
  );
}

export function Note({ children, icon = "info" }: { children: React.ReactNode; icon?: "info" | "shield" | "lock" | "alert" }) {
  return <div className="note"><Icon name={icon} size={18} /><div>{children}</div></div>;
}

import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { ErrorState, Note, useAttributes, useFormat } from "../components/citizen";
import { Icon } from "../components/Icon";
import { ConfirmSheet, Sheet, useToast } from "../components/overlay";
import { api } from "../lib/api";
import { clearAnswers, markOnboardingSeen, mergeAnswers, removeAnswer, setAnswer, useAnswers } from "../lib/answers";
import { useLoad, useUser } from "../lib/hooks";
import { useI18n, type StrKey } from "../lib/i18n";
import type { AttributeDef, AuditEntry, Profile as ProfileT } from "../lib/types";

const GROUPS: { key: StrKey; attrs: string[] }[] = [
  { key: "grp_about", attrs: ["age"] },
  { key: "grp_home", attrs: ["state", "district"] },
  { key: "grp_work", attrs: ["occupation", "annual_income", "land_holding_acres", "has_bank_account", "receives_govt_pension"] },
  { key: "grp_study", attrs: ["is_student", "education_level"] },
  { key: "grp_family", attrs: ["family_size"] },
];

/** Optional, progressive profile. Values are only what the person entered or confirmed from a certificate. */
export function Profile() {
  const { t, lang } = useI18n();
  const user = useUser();
  const loc = useLocation();
  const toast = useToast();
  const answers = useAnswers();
  const { defs, error } = useAttributes();
  const fmt = useFormat();
  const citizen = user?.role === "citizen";
  const [editing, setEditing] = useState<AttributeDef | null>(null);
  const [confirmAll, setConfirmAll] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const consent = useLoad(() => api<{ version: string; retention_days: number }>("/api/documents/consent"), []);

  // Signed in: the account profile is the source of truth; mirror it locally so every screen reuses it.
  useEffect(() => {
    if (!citizen) return;
    api<{ attributes: ProfileT }>("/api/profile").then((p) => mergeAnswers(Object.fromEntries(Object.entries(p.attributes).map(([k, a]) => [k, { value: a.value, confidence: a.confidence, source: a.source }])), true), () => {});
  }, [citizen]);

  const save = async (name: string, value: unknown) => {
    setBusy(true); setErr(null);
    try {
      if (citizen) await api("/api/profile", { method: "PUT", body: { attributes: { [name]: value }, lang } });
      if (value === null) removeAnswer(name); else setAnswer(name, value, { source: "stated" });
      setEditing(null); toast(t(value === null ? "removed_toast" : "updated_toast"));
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  const deleteAll = async () => {
    setBusy(true); setErr(null);
    try {
      if (citizen) await api("/api/profile", { method: "DELETE" });
      clearAnswers(); setConfirmAll(false); toast(t("deleted_all"));
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };

  const sensitive = defs ? Object.values(defs).filter((d) => d.sensitive) : [];
  const known = new Set(GROUPS.flatMap((g) => g.attrs));
  const others = defs ? Object.values(defs).filter((d) => !d.sensitive && !known.has(d.name)).map((d) => d.name) : [];

  const Row = ({ name }: { name: string }) => {
    const d = defs?.[name];
    if (!d) return null;
    const a = answers[name];
    const fromCert = a?.source?.includes("document") || a?.source === "certificate";
    const low = a?.confidence !== undefined && a.confidence < 0.85;
    return (
      <div className="prow">
        <div className="grow">
          <div className="plabel">{d.label}</div>
          <div className={`pval${a ? "" : " unset"}`}>
            {a ? fmt(d, a.value) : t("not_set")}
            {fromCert && <span className="tag">{t("from_cert")}</span>}
            {low && <span className="tag tag-synthetic">{t("needs_check")}</span>}
          </div>
        </div>
        <button className="btn btn-secondary btn-sm" onClick={() => setEditing(d)} aria-label={`${a ? t("edit") : t("add")}: ${d.label}`}>{a ? t("edit") : t("add")}</button>
      </div>
    );
  };

  return (
    <div className="page" style={{ maxWidth: "calc(980px + 2 * var(--gutter))" }}>
      <header className="page-head">
        <h1>{t("profile_title")}</h1>
        <p className="lead">{t("profile_lead")}</p>
      </header>
      <div className="settings-layout">
      <nav className="settings-nav" aria-label={t("on_this_page")}>
        <ol>
          {GROUPS.map((g) => <li key={g.key}><a href={`#${g.key}`}>{t(g.key)}</a></li>)}
          <li><a href="#grp-s">{t("grp_sensitive")}</a></li>
          <li><a href="#data-h">{t("data_title")}</a></li>
        </ol>
      </nav>
      <div>
      <div>
        {citizen ? <p className="small muted"><Icon name="lock" size={14} className="inline-icon" /> {t("on_account")}</p>
          : <Note icon="info"><p>{t("on_device")} {!user && <Link to="/login" state={{ from: loc.pathname }}>{t("sign_in_sync")}</Link>}</p></Note>}
      </div>
      <ErrorState message={error || err} />
      {!defs ? <p className="loading-row"><span className="spinner" aria-hidden="true" />{t("loading")}</p> : (
        <>
          {GROUPS.map((g) => (
            <section key={g.key} className="pgroup" aria-labelledby={g.key}>
              <h2 id={g.key}>{t(g.key)}</h2>
              <div className="panel flush">{g.attrs.map((a) => <Row key={a} name={a} />)}</div>
            </section>
          ))}
          {others.length > 0 && <section className="pgroup"><div className="panel flush">{others.map((a) => <Row key={a} name={a} />)}</div></section>}
          <section className="pgroup" aria-labelledby="grp-s">
            <h2 id="grp-s">{t("grp_sensitive")}</h2>
            <p className="hint" style={{ marginBottom: 8 }}>{t("grp_sensitive_d")}</p>
            <div className="panel flush">{sensitive.map((d) => <Row key={d.name} name={d.name} />)}</div>
          </section>
        </>
      )}

      <section className="pgroup mt-6" aria-labelledby="data-h">
        <h2 id="data-h">{t("data_title")}</h2>
        <div className="panel stack">
          <p className="small">{t("data_device")}</p>
          {consent.data && <p className="small">{t("data_docs", { d: consent.data.retention_days, v: consent.data.version })}</p>}
          <div className="row">
            <button className="btn btn-danger btn-sm" onClick={() => setConfirmAll(true)} disabled={busy}><Icon name="trash" size={16} />{t("delete_all")}</button>
            <Link className="btn btn-quiet btn-sm" to="/" onClick={() => markOnboardingSeen(false)}>{t("show_intro")}</Link>
          </div>
        </div>
        {citizen && <Activity />}
      </section>
      </div>
      </div>

      <Sheet open={!!editing} onClose={() => setEditing(null)} title={editing?.label ?? ""} closeLabel={t("cancel")}>
        {editing && <EditForm def={editing} initial={answers[editing.name]?.value} busy={busy} onSave={(v) => save(editing.name, v)} onRemove={answers[editing.name] ? () => save(editing.name, null) : undefined} />}
      </Sheet>
      <ConfirmSheet open={confirmAll} title={t("delete_all_q")} body={t("delete_all_d")} confirmLabel={t("delete")} cancelLabel={t("cancel")}
        onConfirm={deleteAll} onClose={() => setConfirmAll(false)} busy={busy} />
    </div>
  );
}

function EditForm({ def, initial, onSave, onRemove, busy }: { def: AttributeDef; initial: unknown; onSave: (v: unknown) => void; onRemove?: () => void; busy: boolean }) {
  const { t, opt } = useI18n();
  const [val, setVal] = useState<unknown>(initial ?? null);
  const [text, setText] = useState(initial == null ? "" : String(initial));
  const numeric = def.type === "integer" || def.type === "number";
  const choices = def.type === "boolean" ? [true, false] : def.type === "enum" ? def.options ?? [] : null;
  const num = text.trim() === "" ? null : Number(text.replace(/,/g, ""));
  const ok = choices ? val !== null : numeric ? num !== null && Number.isFinite(num) && num >= 0 && (def.type !== "integer" || Number.isInteger(num)) : text.trim() !== "";
  return (
    <form onSubmit={(e) => { e.preventDefault(); if (ok) onSave(choices ? val : numeric ? num : text.trim()); }}>
      <p className="muted">{def.question}</p>
      {def.sensitive && <div className="note mt-3"><Icon name="lock" size={18} /><div>{t("why_ask_sensitive")}</div></div>}
      {choices && choices.length > 10 ? (
        <div className="unit-row">
          <label htmlFor={`edit-${def.name}`} className="sr-only">{def.label}</label>
          <select id={`edit-${def.name}`} className="big-input" value={val == null ? "" : String(val)} onChange={(e) => setVal(e.target.value || null)}>
            <option value="">—</option>
            {choices.map((o) => <option key={String(o)} value={String(o)}>{opt(o)}</option>)}
          </select>
        </div>
      ) : choices ? (
        <div className="choices" role="radiogroup" aria-label={def.label} style={{ maxHeight: "45dvh", overflow: "auto" }}>
          {choices.map((o) => <button type="button" key={String(o)} role="radio" aria-checked={val === o} className="choice" onClick={() => setVal(o)}><span className="radio" aria-hidden="true" />{opt(o)}</button>)}
        </div>
      ) : (
        <div className="unit-row">
          <label htmlFor={`edit-${def.name}`} className="sr-only">{def.label}</label>
          <input id={`edit-${def.name}`} className="big-input" inputMode={numeric ? "numeric" : "text"} value={text} onChange={(e) => setText(e.target.value)} />
          {def.unit && <span className="muted">{t(`unit_${def.unit}` as StrKey)}</span>}
        </div>
      )}
      <div className="q-actions">
        {onRemove && <button type="button" className="btn btn-quiet" onClick={onRemove} disabled={busy}><Icon name="trash" size={16} />{t("remove")}</button>}
        <span className="spacer" />
        <button className="btn btn-primary" disabled={!ok || busy}>{busy && <span className="spinner" aria-hidden="true" />}{t("save")}</button>
      </div>
    </form>
  );
}

const EVENT_TEXT: Record<string, string> = {
  query: "Search", retrieval: "Scheme texts looked up", profile_change: "Profile changed", eligibility_evaluation: "Eligibility checked",
  ranking_prediction: "Schemes ordered", generation: "Answer written", citation_verification: "Answer checked against sources",
  document_upload: "Certificate uploaded", document_consent: "Consent given", ocr_processing: "Certificate read", field_extraction: "Details read",
  citizen_confirmation: "Details confirmed by you", document_validation: "Certificate checked", review_routing: "Sent to a reviewer",
  reviewer_action: "Reviewer finished", document_deleted: "Certificate deleted", document_access: "Certificate opened",
  auth_login: "Signed in", auth_logout: "Signed out", profile_deleted: "Profile deleted",
};

function Activity() {
  const { t, lang } = useI18n();
  const audit = useLoad(() => api<AuditEntry[]>("/api/my/audit"), []);
  return (
    <details className="disclose boxed mt-4">
      <summary><Icon name="list" size={18} />{t("activity")}<Icon name="chevronDown" size={18} className="chev-d" /></summary>
      <div className="disclose-body">
        <p className="hint">{t("activity_d")}</p>
        {audit.loading ? <p className="loading-row"><span className="spinner" aria-hidden="true" />{t("loading")}</p> : (
          <ul className="list mt-2">
            {audit.data?.slice(0, 25).map((a) => (
              <li key={a.audit_id} className="prow" style={{ minHeight: 0 }}>
                <div className="grow"><div className="small" style={{ fontWeight: 600 }}>{EVENT_TEXT[a.event_type] ?? a.event_type.replace(/_/g, " ")}</div>
                  <div className="pval">{new Date(a.ts).toLocaleString(lang === "en" ? "en-IN" : `${lang}-IN`)}</div></div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </details>
  );
}

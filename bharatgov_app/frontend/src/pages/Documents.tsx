import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { DISCLAIMER } from "../components/AssessmentView";
import { ErrorState, Note, StatusPill, statusOf, useAttributes } from "../components/citizen";
import { FilePreview } from "../components/FilePreview";
import { Icon } from "../components/Icon";
import { ConfirmSheet, useToast } from "../components/overlay";
import { api, uploadWithProgress } from "../lib/api";
import { mergeAnswers, scrollBehavior } from "../lib/answers";
import { useLoad, useUser } from "../lib/hooks";
import { useI18n, type StrKey } from "../lib/i18n";
import type { Assessment, DocumentRec, Eligibility, ExtractedField, SchemeCard } from "../lib/types";

interface Consent { version: string; text: string; disclaimer: string; accepted_types: string[]; max_mb: number; retention_days: number }
interface Fields { document_id: string; doc_type: string; fields: Record<string, ExtractedField> }
interface Review { status: string; outcome?: string | null }
interface Detail { document: DocumentRec; assessment: Assessment | null; review: Review | null }
interface ConfirmResult { document: DocumentRec; assessment: Assessment; review: Review | null; profile_change?: { change_type: string; changed: string[] }; eligibility?: Eligibility }
type Step = "intro" | "upload" | "sending" | "confirm" | "result";

/** Field-level threshold below which we ask the person to check a value (mirrors γ = 0.85 used by the engine). */
const UNSURE = 0.85;

export function Documents() {
  const user = useUser();
  const { t } = useI18n();
  const loc = useLocation();
  if (user?.role !== "citizen") {
    return (
      <div className="page read">
        <header className="page-head"><h1>{t("doc_title")}</h1><p className="lead">{t("doc_lead")}</p></header>
        <div className="empty panel"><span className="empty-icon"><Icon name="lock" size={24} /></span><h2 className="h3">{t("doc_signin_t")}</h2><p>{t("doc_signin_d")}</p>
          {!user && <Link className="btn btn-primary" to="/login" state={{ from: loc.pathname + loc.search }}>{t("signin")}</Link>}</div>
      </div>
    );
  }
  return <DocumentFlow />;
}

function DocumentFlow() {
  const { t, lang } = useI18n();
  const toast = useToast();
  const [params] = useSearchParams();
  const consent = useLoad(() => api<Consent>("/api/documents/consent"), []);
  const schemes = useLoad(() => api<{ items: SchemeCard[] }>(`/api/schemes?lang=${lang}&page_size=100`), [lang]);
  const docs = useLoad(() => api<DocumentRec[]>("/api/documents"), []);
  const [scheme, setScheme] = useState(params.get("scheme") ?? "");
  const [agree, setAgree] = useState(false);
  const [step, setStep] = useState<Step>("intro");
  const [progress, setProgress] = useState(0);
  const [doc, setDoc] = useState<DocumentRec | null>(null);
  const [fields, setFields] = useState<Fields | null>(null);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [editing, setEditing] = useState<string | null>(null);
  const [result, setResult] = useState<ConfirmResult | Detail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [drag, setDrag] = useState(false);
  const [toDelete, setToDelete] = useState<DocumentRec | null>(null);
  const top = useRef<HTMLDivElement>(null);
  const { defs } = useAttributes();
  const fieldLabel = (f: ExtractedField) => {
    if (f.attribute && defs?.[f.attribute]?.label) return defs[f.attribute].label;
    const k = `fld_${f.field}` as StrKey;
    const s = t(k);
    if (s !== k) return s;
    const plain = f.field.replace(/_/g, " ");
    return plain.charAt(0).toUpperCase() + plain.slice(1);
  };
  useEffect(() => { if (!scheme && schemes.data?.items.length) setScheme(schemes.data.items[0].scheme_id); }, [schemes.data, scheme]);
  const firstStep = useRef(true);
  useEffect(() => {
    if (firstStep.current) { firstStep.current = false; return; }
    top.current?.scrollIntoView?.({ behavior: scrollBehavior(), block: "start" });
  }, [step]);

  const c = consent.data;
  const types = c ? c.accepted_types.map((x) => x.split("/")[1].toUpperCase().replace("JPEG", "JPG")).join(", ") : "";
  const schemeName = (id: string) => schemes.data?.items.find((s) => s.scheme_id === id)?.name ?? id;

  async function send(file: File) {
    if (!c) return;
    setError(null);
    if (!c.accepted_types.includes(file.type)) { setError(t("wrong_type", { types })); return; }
    if (file.size > c.max_mb * 1024 * 1024) { setError(t("too_big", { mb: c.max_mb })); return; }
    setStep("sending"); setProgress(0);
    try {
      const form = new FormData();
      form.set("file", file); form.set("scheme_id", scheme); form.set("consent", String(agree)); form.set("consent_version", c.version); form.set("language", lang);
      const d = await uploadWithProgress<DocumentRec>("/api/documents/upload", form, setProgress);
      const f = await api<Fields>(`/api/documents/${d.document_id}/fields`);
      setDoc(d); setFields(f); setEdits({}); setResult(null);
      setStep(d.status === "processing_failed" ? "result" : "confirm");
      docs.reload();
    } catch (e) { setError((e as Error).message); setStep("upload"); }
  }

  async function confirm() {
    if (!doc) return;
    setBusy(true); setError(null);
    try {
      const body = { fields: Object.fromEntries(Object.entries(edits).filter(([, v]) => v.trim() !== "").map(([k, v]) => [k, { value: v.trim() }])) };
      const r = await api<ConfirmResult>(`/api/documents/${doc.document_id}/confirm`, { body });
      setResult(r); setDoc(r.document); setStep("result"); docs.reload();
      // Confirmed certificate values now live in the server profile; mirror them so later checks reuse them.
      const p = await api<{ attributes: Record<string, { value: unknown; confidence: number; source?: string }> }>("/api/profile").catch(() => null);
      if (p && r.profile_change?.changed.length) mergeAnswers(Object.fromEntries(r.profile_change.changed.filter((k) => p.attributes[k]).map((k) => [k, { ...p.attributes[k], source: "certificate" }])), true);
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  async function open(d: DocumentRec) {
    setBusy(true); setError(null);
    try {
      const [f, full] = await Promise.all([api<Fields>(`/api/documents/${d.document_id}/fields`), api<Detail>(`/api/documents/${d.document_id}`)]);
      setDoc(full.document); setFields(f); setEdits({}); setScheme(full.document.scheme_id);
      if (full.document.status === "awaiting_confirmation") { setResult(null); setStep("confirm"); } else { setResult(full); setStep("result"); }
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  async function remove() {
    if (!toDelete) return;
    setBusy(true);
    try {
      await api(`/api/documents/${toDelete.document_id}`, { method: "DELETE" });
      if (doc?.document_id === toDelete.document_id) { setDoc(null); setFields(null); setResult(null); setStep("intro"); }
      setToDelete(null); toast(t("deleted_toast")); docs.reload();
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  const reset = () => { setDoc(null); setFields(null); setResult(null); setEdits({}); setStep(agree ? "upload" : "intro"); };

  return (
    <div className="page read" ref={top} style={{ scrollMarginTop: 80 }}>
      <header className="check-head">
        <p className="eyebrow"><Icon name="file" size={16} />{t("check_certificate")}</p>
        <h1 className="mt-2">{t("doc_title")}</h1>
        {(step === "intro" || step === "upload") && <p className="lead mt-2">{t("doc_lead")}</p>}
      </header>
      <Stepper step={step} />
      <Note icon="shield"><p>{t("doc_not_verify")}</p></Note>
      <ErrorState message={error || consent.error} />

      {step === "intro" && c && (
        <section className="panel mt-4 step-fwd" aria-labelledby="consent-h">
          <div className="field">
            <label htmlFor="doc-scheme">{t("doc_for")}</label>
            <select id="doc-scheme" value={scheme} onChange={(e) => setScheme(e.target.value)}>
              {schemes.data?.items.map((s) => <option key={s.scheme_id} value={s.scheme_id}>{s.name}</option>)}
            </select>
          </div>
          <h2 id="consent-h" className="h3 mt-5">{t("consent_title")}</h2>
          <p className="small mt-2">{c.text}</p>
          <ul className="small mt-3" style={{ paddingLeft: 18, margin: "12px 0 0" }}>
            <li>{t("consent_retention", { d: c.retention_days })}</li>
            <li>{t("no_aadhaar")}</li>
          </ul>
          <label className="check mt-4"><input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} /> {t("consent_agree")}</label>
          <div className="q-actions"><span className="spacer" />
            <button className="btn btn-primary" disabled={!agree || !scheme} onClick={() => setStep("upload")}>{t("continue")}<Icon name="arrowRight" size={18} /></button>
          </div>
        </section>
      )}

      {step === "upload" && c && (
        <section className="mt-4 step-fwd" aria-label={t("up_device")}>
          <p className="small muted">{t("doc_for")} <strong style={{ color: "var(--ink)" }}>{schemeName(scheme)}</strong> · <button className="btn-link" onClick={() => setStep("intro")}>{t("change")}</button></p>
          <div className={`dropzone mt-3${drag ? " drag" : ""}`}
            onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
            onDrop={(e) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files?.[0]; if (f) send(f); }}>
            <span className="dz-icon" aria-hidden="true"><Icon name="upload" size={26} /></span>
            <h2>{t("up_device")}</h2>
            <div className="upload-actions">
              <FileButton label={t("up_device")} icon="upload" accept={c.accepted_types.join(",")} onFile={send} primary />
              <FileButton label={t("up_camera")} icon="camera" accept="image/*" capture onFile={send} />
              <FileButton label={t("up_pdf")} icon="file" accept="application/pdf" onFile={send} />
            </div>
            <p className="hint mt-3">{t("drop_here")} · {t("accepted", { types, mb: c.max_mb })}</p>
          </div>
        </section>
      )}

      {step === "sending" && (
        <section className="panel mt-4 step-fwd" aria-live="polite">
          <p className="loading-row" style={{ paddingTop: 0 }}><span className="spinner" aria-hidden="true" />{progress < 1 ? t("uploading") : t("reading")}</p>
          <div className={`progress${progress >= 1 ? " indeterminate" : ""}`} role="progressbar" aria-valuemin={0} aria-valuemax={100}
            aria-valuenow={progress < 1 ? Math.round(progress * 100) : undefined} aria-label={progress < 1 ? t("uploading") : t("reading")}>
            <span style={progress < 1 ? { width: `${Math.round(progress * 100)}%` } : undefined} />
          </div>
        </section>
      )}

      {step === "confirm" && doc && fields && (
        <section className="mt-4 step-fwd" aria-labelledby="confirm-h">
          <h2 id="confirm-h">{t("confirm_title")}</h2>
          <p className="muted mt-2">{t("confirm_lead")}</p>
          <div className="panel mt-4">
            {Object.values(fields.fields).length === 0 && <p className="muted">{t("sig_missing_mandatory_fields")}</p>}
            {Object.values(fields.fields).map((f) => {
              const unsure = f.confidence < UNSURE || !f.pattern_ok;
              const isEditing = editing === f.field || edits[f.field] !== undefined;
              return (
                <div key={f.field} className={`field-row${unsure ? " unsure" : ""}`}>
                  <div className="grow">
                    <div className="fname">{fieldLabel(f)}</div>
                    <div className="fval">{edits[f.field]?.trim() ? edits[f.field] : String(f.value ?? "—")}</div>
                    {unsure && <p className="hint" style={{ color: "var(--warn)" }}><Icon name="alert" size={14} className="inline-icon" /> {t("unsure")}</p>}
                    {isEditing && (
                      <div className="field mt-2">
                        <label htmlFor={`fix-${f.field}`} className="sr-only">{t("your_value")}: {fieldLabel(f)}</label>
                        <input id={`fix-${f.field}`} autoFocus value={edits[f.field] ?? ""} placeholder={String(f.value ?? "")}
                          onChange={(e) => setEdits({ ...edits, [f.field]: e.target.value })} />
                      </div>
                    )}
                  </div>
                  {isEditing
                    ? <button className="btn btn-quiet btn-sm" onClick={() => { const { [f.field]: _x, ...rest } = edits; setEdits(rest); setEditing(null); }}>{t("keep")}</button> // eslint-disable-line @typescript-eslint/no-unused-vars
                    : <button className="btn btn-secondary btn-sm" onClick={() => { setEditing(f.field); setEdits({ ...edits, [f.field]: "" }); }}><Icon name="edit" size={16} />{t("correct_it")}</button>}
                </div>
              );
            })}
          </div>
          <FileToggle doc={doc} />
          <div className="q-actions">
            <button className="btn btn-quiet" onClick={reset}>{t("reupload")}</button><span className="spacer" />
            <button className="btn btn-primary" disabled={busy} onClick={confirm}>{busy && <span className="spinner" aria-hidden="true" />}{t("confirm_btn")}</button>
          </div>
        </section>
      )}

      {step === "result" && doc && <Outcome doc={doc} result={result} schemeName={schemeName(doc.scheme_id)} onAnother={() => { reset(); setStep(agree ? "upload" : "intro"); }} />}

      <p className="hint mt-5">{DISCLAIMER}</p>

      <section className="mt-6" aria-labelledby="mydocs-h">
        <h2 id="mydocs-h">{t("my_certs")}</h2>
        {docs.loading ? <p className="loading-row"><span className="spinner" aria-hidden="true" />{t("loading")}</p>
          : docs.error ? <ErrorState message={docs.error} onRetry={docs.reload} />
          : !docs.data?.length ? <div className="panel mt-3"><p className="muted small">{t("certs_empty")}</p></div> : (
            <ul className="list panel flush mt-3">
              {docs.data.map((d) => (
                <li key={d.document_id} className="prow">
                  <span className="prow-icon" aria-hidden="true"><Icon name="file" size={18} /></span>
                  <div className="grow">
                    <div className="plabel" style={{ overflowWrap: "anywhere" }}>{d.filename}</div>
                    <div className="pval">{schemeName(d.scheme_id)} · {t(`ds_${d.status}` as StrKey) || d.status}</div>
                  </div>
                  <button className="btn btn-secondary btn-sm" onClick={() => open(d)} disabled={busy}>{t("open")}</button>
                  <button className="icon-btn" aria-label={`${t("delete")}: ${d.filename}`} onClick={() => setToDelete(d)}><Icon name="trash" size={18} /></button>
                </li>
              ))}
            </ul>
          )}
      </section>
      <ConfirmSheet open={!!toDelete} title={t("delete_doc_q")} body={t("delete_doc_d")} confirmLabel={t("delete")} cancelLabel={t("cancel")}
        onConfirm={remove} onClose={() => setToDelete(null)} busy={busy} />
    </div>
  );
}

const STEPS: { key: "step_consent" | "step_upload" | "step_confirm" | "step_result"; of: Step[] }[] = [
  { key: "step_consent", of: ["intro"] }, { key: "step_upload", of: ["upload", "sending"] }, { key: "step_confirm", of: ["confirm"] }, { key: "step_result", of: ["result"] },
];

/** Where the person is in the four-step flow: bars + words, and one sentence for screen readers. */
function Stepper({ step }: { step: Step }) {
  const { t } = useI18n();
  const cur = STEPS.findIndex((s) => s.of.includes(step));
  return (
    <>
      <p className="sr-only" aria-live="polite">{t("step_of", { i: cur + 1, n: STEPS.length, x: t(STEPS[cur].key) })}</p>
      <ol className="stepper" aria-hidden="true">
        {STEPS.map((s, i) => <li key={s.key} className={i < cur ? "done" : i === cur ? "current" : undefined}><span className="st-label">{t(s.key)}</span></li>)}
      </ol>
    </>
  );
}

function FileButton({ label, icon, accept, capture, onFile, primary }: { label: string; icon: "upload" | "camera" | "file"; accept: string; capture?: boolean; onFile: (f: File) => void; primary?: boolean }) {
  const ref = useRef<HTMLInputElement>(null);
  return (
    <>
      <button type="button" className={`btn ${primary ? "btn-primary" : "btn-secondary"}`} onClick={() => ref.current?.click()}><Icon name={icon} size={18} />{label}</button>
      <input ref={ref} type="file" hidden accept={accept} {...(capture ? { capture: "environment" } : {})} tabIndex={-1} aria-hidden="true"
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) onFile(f); }} />
    </>
  );
}

function FileToggle({ doc }: { doc: DocumentRec }) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  return (
    <div className="mt-3">
      <button className="btn-link small" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? t("hide_file") : t("view_file")}</button>
      {open && <div className="mt-2"><FilePreview documentId={doc.document_id} mime={doc.mime} autoOpen /></div>}
    </div>
  );
}

/** Human outcome. Signals become plain sentences; no scores, percentages or verdict words in the citizen view. */
function Outcome({ doc, result, schemeName, onAnother }: { doc: DocumentRec; result: ConfirmResult | Detail | null; schemeName: string; onAnother: () => void }) {
  const { t } = useI18n();
  const a = result?.assessment ?? null;
  const review = result?.review ?? null;
  const flagged = a ? Object.entries(a.signals).filter(([, s]) => s.applicable && s.value > 0).map(([k]) => k) : [];
  const changed = (result as ConfirmResult | null)?.profile_change?.changed ?? [];
  const elig = (result as ConfirmResult | null)?.eligibility;
  if (doc.status === "processing_failed" || !a) {
    return (
      <section className="panel mt-4 step-fwd">
        <div className="outcome"><span className="crit-icon crit-U"><Icon name="alert" size={16} /></span><div><strong>{t("ds_processing_failed")}</strong></div></div>
        <button className="btn btn-primary mt-3" onClick={onAnother}>{t("reupload")}</button>
      </section>
    );
  }
  return (
    <section className="mt-4 step-fwd" aria-live="polite">
      <div className="panel">
        {review?.outcome ? (
          <div className="outcome"><span className="crit-icon crit-U"><Icon name="info" size={16} /></span>
            <div><strong>{t("ds_reviewed")}</strong><p className="small mt-2">{t(`ro_${review.outcome}` as StrKey)}</p></div></div>
        ) : a.route_to_review ? (
          <div className="outcome"><span className="crit-icon crit-U"><Icon name="clock" size={16} /></span>
            <div><strong>{t("result_review_t")}</strong><p className="small mt-2">{t("result_review_d")}</p></div></div>
        ) : flagged.length === 0 ? (
          <div className="outcome"><span className="crit-icon crit-T"><Icon name="check" size={16} /></span>
            <div><strong>{t("result_ok_t")}</strong><p className="small mt-2">{t("result_ok_d")}</p></div></div>
        ) : null}
        {flagged.length > 0 && (
          <>
            <h2 className="small muted mt-4" style={{ fontWeight: 650, fontSize: "var(--fs-sm)" }}>{t("result_notes_t")}</h2>
            {flagged.map((k) => (
              <div key={k} className="outcome"><span className="crit-icon crit-U"><Icon name="question" size={16} /></span><p className="small">{t(`sig_${k}` as StrKey)}</p></div>
            ))}
          </>
        )}
      </div>
      {changed.length > 0 && <Note icon="info"><p>{t("profile_updated")}</p></Note>}
      {elig && (
        <div className="soft mt-3">
          <p className="small muted">{t("with_cert")} <strong style={{ color: "var(--ink)" }}>{schemeName}</strong></p>
          <div className="mt-2"><StatusPill status={statusOf(elig)} /></div>
          <Link className="btn-link small mt-2" style={{ display: "inline-block" }} to={`/schemes/${encodeURIComponent(doc.scheme_id)}`}>{t("view")}</Link>
        </div>
      )}
      <FileToggle doc={doc} />
      <button className="btn btn-secondary mt-4" onClick={onAnother}>{t("check_another")}</button>
    </section>
  );
}

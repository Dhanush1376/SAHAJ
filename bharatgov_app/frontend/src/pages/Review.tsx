import { useState } from "react";
import { AssessmentView } from "../components/AssessmentView";
import { FilePreview } from "../components/FilePreview";
import { Icon } from "../components/Icon";
import { Alert, Card, ErrorBox, Loading, fmtDate, fmtVal, pct } from "../components/ui";
import { api } from "../lib/api";
import { useAction, useLoad } from "../lib/hooks";
import type { Assessment, AuditEntry, DocumentRec, ExtractedField, ReviewItem } from "../lib/types";

interface Detail { item: ReviewItem; document: DocumentRec; fields: { fields: Record<string, ExtractedField> }; assessment: Assessment; audit: AuditEntry[] }
const OUTCOMES: [string, string][] = [
  ["consistent", "Consistent — no concern after review"], ["request_resubmission", "Request resubmission (e.g. unreadable)"],
  ["refer_to_issuing_authority", "Refer to issuing authority for verification"], ["unable_to_assess", "Unable to assess"],
];

export function Review() {
  const queue = useLoad(() => api<ReviewItem[]>("/api/review/queue"), []);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [outcome, setOutcome] = useState("");
  const [note, setNote] = useState("");
  const act = useAction();
  const open = (id: string) => act.run(async () => { setDetail(await api<Detail>(`/api/review/${id}`)); setOutcome(""); setNote(""); });
  const submit = (withOutcome: boolean) => act.run(async () => {
    await api(`/api/review/${detail!.item.review_id}/action`, { body: { outcome: withOutcome ? outcome : null, note: note || null } });
    await open(detail!.item.review_id); queue.reload();
  });
  return (
    <div className="page">
      <header className="staff-head">
        <div><h1>Review queue</h1>
          <p className="lead">Items are listed by review priority. Signals point to things worth checking; they are not findings. Outcomes never include “fraudulent”.</p></div>
        {queue.data && <span className="tag" style={{ marginLeft: 0 }}>{queue.data.length} assigned</span>}
      </header>
      <ErrorBox error={queue.error || act.error} />
      <div className="workspace">
        <Card>
          <h2>Assigned to me</h2>
          {queue.loading ? <Loading /> : queue.data?.length === 0 ? <p className="muted">Queue is empty.</p> : (
            <ul className="plain doc-list">{queue.data?.map((q) => (
              <li key={q.review_id} className={detail?.item.review_id === q.review_id ? "active" : undefined}>
                <div><strong>{q.scheme_id}</strong> <span className="tag">{q.status}</span>
                  <div className="small muted">priority ρ={q.risk.toFixed(2)}{q.critical.length > 0 && ` · critical: ${q.critical.join(", ")}`} · {fmtDate(q.created_at)}</div></div>
                <button className="btn btn-secondary btn-sm" onClick={() => open(q.review_id)} aria-label={`Open review for ${q.scheme_id}`}>Open</button>
              </li>))}</ul>
          )}
        </Card>
        <div className="stack">
          {!detail ? <div className="empty panel"><span className="empty-icon"><Icon name="list" size={24} /></span><h2>Select an item</h2><p>Choose an item from the queue to see the document, extracted fields and signals.</p></div> : (
            <>
              <Card>
                <div className="row-between"><h2>{detail.document.filename}</h2><span className="tag">{detail.item.status}</span></div>
                <p className="small muted">Scheme {detail.item.scheme_id} · uploaded {fmtDate(detail.document.created_at)} · {detail.document.ocr_path === "text_layer" ? "PDF text layer" : `OCR: ${detail.document.ocr_engine}`}</p>
                <FilePreview documentId={detail.document.document_id} mime={detail.document.mime} />
                <h3 className="h4">Extracted fields (after citizen confirmation)</h3>
                <div className="table-wrap"><table className="table"><thead><tr><th scope="col">Field</th><th scope="col">Value</th><th scope="col">c_f</th></tr></thead>
                  <tbody>{Object.values(detail.fields.fields).map((f) => <tr key={f.field}><th scope="row">{f.field}</th><td>{fmtVal(f.value)}{f.edited && <span className="tag">edited by citizen</span>}</td><td>{pct(f.confidence)}</td></tr>)}</tbody></table></div>
              </Card>
              <Card><h2>Signals</h2><AssessmentView a={detail.assessment} /></Card>
              <Card>
                <h2>Decision</h2>
                {detail.item.outcome ? <Alert kind="ok">Closed with outcome: {detail.item.outcome.replace(/_/g, " ")}</Alert> : (
                  <form className="stack" onSubmit={(e) => { e.preventDefault(); submit(true); }}>
                    <fieldset><legend>Outcome</legend>
                      {OUTCOMES.map(([v, l]) => <label key={v} className="check"><input type="radio" name="outcome" value={v} checked={outcome === v} onChange={() => setOutcome(v)} /> {l}</label>)}
                    </fieldset>
                    <div className="field"><label htmlFor="rn">Note (visible to reviewers and admins only)</label><textarea id="rn" maxLength={2000} rows={3} value={note} onChange={(e) => setNote(e.target.value)} /></div>
                    <div className="row">
                      <button className="btn btn-primary" disabled={!outcome || act.busy}>Record outcome</button>
                      <button type="button" className="btn btn-secondary" disabled={!note || act.busy} onClick={() => submit(false)}>Add note only</button>
                    </div>
                  </form>
                )}
                {(detail.item.notes?.length ?? 0) > 0 && <><h3 className="h4">Notes</h3><ul>{detail.item.notes!.map((n, i) => <li key={i}><small className="muted">{fmtDate(n.ts)}</small> {n.text}</li>)}</ul></>}
                <details><summary>Audit trail ({detail.audit.length})</summary>
                  <ul className="small">{detail.audit.map((a) => <li key={a.audit_id}>#{a.seq} {fmtDate(a.ts)} — {a.event_type}: {a.action}</li>)}</ul></details>
              </Card>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

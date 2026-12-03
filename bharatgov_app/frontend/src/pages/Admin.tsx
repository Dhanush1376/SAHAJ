import { useState } from "react";
import { Sheet } from "../components/overlay";
import { Alert, Card, ErrorBox, KV, Loading, SourceLink, fmtDate, fmtVal } from "../components/ui";
import { api, qs } from "../lib/api";
import { useAction, useLoad } from "../lib/hooks";
import type { AuditEntry, ReviewItem, User } from "../lib/types";

const TABS = ["Overview", "Ingestion", "Rule review", "Schemes", "Ranking", "Evaluation", "Review queue", "Audit log", "Users"] as const;
type Tab = (typeof TABS)[number];

export function Admin() {
  const [tab, setTab] = useState<Tab>("Overview");
  return (
    <div className="page">
      <header className="staff-head"><div><h1>Administration</h1><p className="lead">Sources, rules, models, evaluation runs, reviews and the audit log.</p></div></header>
      <div role="tablist" aria-label="Admin sections" className="tabs">
        {TABS.map((t) => <button key={t} role="tab" id={`tab-${t}`} aria-selected={tab === t} aria-controls="admin-panel" className={tab === t ? "tab active" : "tab"} onClick={() => setTab(t)}>{t}</button>)}
      </div>
      <div role="tabpanel" id="admin-panel" aria-labelledby={`tab-${tab}`}>
        {tab === "Overview" && <Overview />}
        {tab === "Ingestion" && <Ingestion />}
        {tab === "Rule review" && <Rules />}
        {tab === "Schemes" && <Schemes />}
        {tab === "Ranking" && <Ranking />}
        {tab === "Evaluation" && <Evaluation />}
        {tab === "Review queue" && <ReviewQueue />}
        {tab === "Audit log" && <Audit />}
        {tab === "Users" && <Users />}
      </div>
    </div>
  );
}

interface Health {
  database: string; encoder: string; encoder_semantic: boolean; nli: string; generator: string; ocr_engine_setting: string; ranking_model: string | null;
  audit_chain: { valid: boolean; entries: number; broken_at_seq?: number }; counts: Record<string, number>;
  thresholds: { gamma: number; eta: number; theta: number; epsilon: number; risk_weights: Record<string, number>; critical_signals: string[] };
  file_encryption: boolean; malware_scan: boolean;
}
function Overview() {
  const h = useLoad(() => api<Health>("/api/admin/health"), []);
  if (h.loading) return <Loading />;
  if (!h.data) return <ErrorBox error={h.error} />;
  const d = h.data;
  const dev = [d.database.includes("dev") && "database is the development adapter (not Atlas)", !d.encoder_semantic && "encoder is the hashing development encoder (not semantic)",
    d.nli.includes("not NLI") && "entailment uses the lexical proxy (not an NLI model)", !d.file_encryption && "file encryption at rest is off (BG_FILE_ENCRYPTION_KEY unset)",
    !d.malware_scan && "malware scanning is not configured"].filter(Boolean) as string[];
  return (
    <div className="grid-2">
      <Card><h2>Components</h2>
        <KV items={[["Database", d.database], ["Encoder", d.encoder], ["Entailment", d.nli], ["Generator", d.generator], ["OCR", d.ocr_engine_setting], ["Ranking model", d.ranking_model ?? "none (untrained mode)"]]} />
        {dev.length > 0 && <Alert kind="warn" title="Development adapters active">{<ul>{dev.map((x) => <li key={x}>{x}</li>)}</ul>}</Alert>}
      </Card>
      <Card><h2>Audit chain</h2>
        {d.audit_chain.valid ? <Alert kind="ok">Hash chain verified over {d.audit_chain.entries} entries.</Alert> : <Alert kind="error">Chain broken at entry #{d.audit_chain.broken_at_seq}.</Alert>}
        <h3 className="h4">Counts</h3><dl className="stat-grid">{Object.entries(d.counts).map(([k, v]) => <div key={k} className="stat"><dt>{k.replace(/_/g, " ")}</dt><dd>{v}</dd></div>)}</dl>
      </Card>
      <Card><h2>Thresholds</h2>
        <KV items={[["γ (confidence)", d.thresholds.gamma], ["η (entailment)", d.thresholds.eta], ["θ (review)", d.thresholds.theta], ["ε (tolerance)", d.thresholds.epsilon], ["Critical signals", d.thresholds.critical_signals.join(", ")]]} />
        <h3 className="h4">Risk weights wₖ</h3><KV items={Object.entries(d.thresholds.risk_weights).map(([k, v]) => [k.replace(/_/g, " "), v])} />
      </Card>
    </div>
  );
}

interface Job { job_id: string; scheme_id: string; status: string; clauses: number; proposed_rules: number; warnings: string[]; ts?: string; created_at?: string; source_url: string }
function Ingestion() {
  const jobs = useLoad(() => api<Job[]>("/api/admin/ingestion"), []);
  const sources = useLoad(() => api<{ source_id: string; scheme_id: string; url: string; title: string; version: number; official: boolean; status: string; last_verified: string | null }[]>("/api/admin/sources"), []);
  const [f, setF] = useState({ scheme_id: "", name_en: "", level: "state", department: "", states: "Punjab", category: "general", benefit_type: "cash_transfer", source_url: "", source_title: "", published: "", fmt: "pdf", fetch: false });
  const [file, setFile] = useState<File | null>(null);
  const [last, setLast] = useState<Job | null>(null);
  const act = useAction();
  const submit = () => act.run(async () => {
    const form = new FormData();
    Object.entries(f).forEach(([k, v]) => { if (v !== "") form.set(k, String(v)); });
    if (file && !f.fetch) form.set("file", file);
    setLast(await api<Job>("/api/admin/ingestion", { form })); jobs.reload(); sources.reload();
  });
  const inp = (k: keyof typeof f, label: string, extra: Record<string, unknown> = {}) => (
    <div className="field"><label htmlFor={`in-${k}`}>{label}</label><input id={`in-${k}`} value={String(f[k])} onChange={(e) => setF({ ...f, [k]: e.target.value })} {...extra} /></div>);
  return (
    <div className="grid-2">
      <Card>
        <h2>Ingest a source document</h2>
        <p className="small muted">Creates a <strong>draft</strong> scheme with clauses and <strong>proposed</strong> rules. Nothing becomes authoritative until rules are approved and the scheme is verified. Remote fetch is restricted to HTTPS on .gov.in / .nic.in.</p>
        <form className="stack" onSubmit={(e) => { e.preventDefault(); submit(); }}>
          {inp("scheme_id", "Scheme ID (A-Z, 0-9, -)", { required: true, pattern: "[A-Z0-9-]{3,40}" })}
          {inp("name_en", "Name (English)")}
          <div className="field"><label htmlFor="in-level">Level</label><select id="in-level" value={f.level} onChange={(e) => setF({ ...f, level: e.target.value })}><option>central</option><option>state</option></select></div>
          {inp("states", "States (comma-separated, or ALL)")}{inp("department", "Department")}{inp("category", "Category")}{inp("benefit_type", "Benefit type")}
          {inp("source_url", "Source URL", { required: true, type: "url" })}{inp("source_title", "Source title", { required: true })}{inp("published", "Published (YYYY-MM-DD)")}
          <div className="field"><label htmlFor="in-fmt">Format</label><select id="in-fmt" value={f.fmt} onChange={(e) => setF({ ...f, fmt: e.target.value })}><option>pdf</option><option>html</option><option>json</option></select></div>
          <label className="check"><input type="checkbox" checked={f.fetch} onChange={(e) => setF({ ...f, fetch: e.target.checked })} /> Fetch from source URL instead of uploading</label>
          {!f.fetch && <div className="field"><label htmlFor="in-file">File</label><input id="in-file" type="file" accept=".pdf,.html,.htm,.json" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></div>}
          <ErrorBox error={act.error} />
          <button className="btn btn-primary" disabled={act.busy || (!f.fetch && !file)}>{act.busy ? "Ingesting…" : "Ingest"}</button>
        </form>
        {last && <Alert kind="ok" title={`Job ${last.job_id}`}>{last.clauses} clauses, {last.proposed_rules} proposed rules.{last.warnings.length > 0 && <ul>{last.warnings.map((w) => <li key={w}>{w}</li>)}</ul>}</Alert>}
      </Card>
      <div className="stack">
        <Card><h2>Jobs</h2>{jobs.loading ? <Loading /> : jobs.data?.length === 0 ? <p className="muted">No ingestion jobs yet.</p> :
          <ul className="plain">{jobs.data?.map((j) => <li key={j.job_id}><strong>{j.scheme_id}</strong> <span className="tag">{j.status}</span> <small className="muted">{j.clauses} clauses · {j.proposed_rules} rules · {fmtDate(j.created_at ?? j.ts)}</small></li>)}</ul>}</Card>
        <Card><h2>Sources</h2>{sources.loading ? <Loading /> :
          <div className="table-wrap"><table className="table"><thead><tr><th scope="col">Scheme</th><th scope="col">Source</th><th scope="col">v</th><th scope="col">Status</th></tr></thead>
            <tbody>{sources.data?.map((s) => <tr key={s.source_id}><td>{s.scheme_id}</td><td className="small"><SourceLink url={s.url}>{s.title}</SourceLink></td><td>{s.version}</td><td>{s.status}{s.official && " · official domain"}</td></tr>)}</tbody></table></div>}</Card>
      </div>
    </div>
  );
}

interface RuleRec { rule_id: string; scheme_id: string; attribute: string; operator: string; value: unknown; group_id: string; clause_id: string; version: number; status: string; proposed_by?: string; reviewed_by?: string; review_note?: string; description?: Record<string, string> }
function Rules() {
  const [status, setStatus] = useState("proposed");
  const [scheme, setScheme] = useState("");
  const rules = useLoad(() => api<RuleRec[]>(`/api/admin/rules${qs({ status, scheme_id: scheme })}`), [status, scheme]);
  const [clause, setClause] = useState<Record<string, string>>({});
  const act = useAction();
  const showClause = (r: RuleRec) => act.run(async () => {
    const cl = await api<{ clause_id: string; text: string }[]>(`/api/admin/clauses?scheme_id=${r.scheme_id}`);
    setClause({ ...clause, [r.rule_id]: cl.find((c) => c.clause_id === r.clause_id)?.text ?? "(clause not found)" });
  });
  const [pending, setPending] = useState<{ r: RuleRec; decision: "approve" | "reject"; edit: boolean } | null>(null);
  const [note, setNote] = useState("");
  const [raw, setRaw] = useState("");
  const [jsonErr, setJsonErr] = useState<string | null>(null);
  const decide = (r: RuleRec, decision: "approve" | "reject") => { setPending({ r, decision, edit: false }); setNote(""); setJsonErr(null); };
  const editValue = (r: RuleRec) => { setPending({ r, decision: "approve", edit: true }); setNote(""); setRaw(JSON.stringify(r.value)); setJsonErr(null); };
  const confirmDecision = () => {
    if (!pending) return;
    let edits: Record<string, unknown> | null = null;
    if (pending.edit) {
      try { edits = { value: JSON.parse(raw) }; } catch { setJsonErr('Value must be valid JSON, e.g. 60, "Punjab" or ["sc","st"].'); return; }
    }
    const { r, decision } = pending;
    act.run(async () => {
      await api("/api/admin/rules/review", { body: { rule_id: r.rule_id, version: r.version, decision, note: note || null, edits } });
      setPending(null); rules.reload();
    });
  };
  return (
    <Card>
      <h2>Rule review</h2>
      <p className="small muted">Proposed rules (from the pattern proposer or any model) are never used for eligibility until approved here. Editing creates a new version and supersedes the old one.</p>
      <div className="row">
        <label className="inline">Status <select value={status} onChange={(e) => setStatus(e.target.value)}><option value="proposed">proposed</option><option value="approved">approved</option><option value="rejected">rejected</option><option value="superseded">superseded</option><option value="">all</option></select></label>
        <label className="inline">Scheme ID <input value={scheme} onChange={(e) => setScheme(e.target.value)} placeholder="any" /></label>
      </div>
      <ErrorBox error={rules.error || act.error} />
      {rules.loading ? <Loading /> : rules.data?.length === 0 ? <p className="muted">No rules with this status.</p> : (
        <div className="table-wrap"><table className="table">
          <thead><tr><th scope="col">Rule</th><th scope="col">Condition</th><th scope="col">Group</th><th scope="col">Status</th><th scope="col">Actions</th></tr></thead>
          <tbody>{rules.data?.map((r) => (
            <tr key={`${r.rule_id}-${r.version}`}>
              <td>{r.rule_id} <small className="muted">v{r.version}</small><div className="small muted">{r.proposed_by && `by ${r.proposed_by}`}</div></td>
              <td><code>{r.attribute} {r.operator} {JSON.stringify(r.value)}</code>
                {clause[r.rule_id] ? <blockquote className="small">{clause[r.rule_id]}</blockquote> : <div><button className="btn-link small" onClick={() => showClause(r)}>show source clause {r.clause_id}</button></div>}</td>
              <td className="small">{r.group_id}</td>
              <td>{r.status}{r.reviewed_by && <div className="small muted">{r.reviewed_by}</div>}</td>
              <td>{r.status === "proposed" && <div className="row"><button className="btn btn-primary btn-sm" onClick={() => decide(r, "approve")}>Approve</button><button className="btn btn-secondary btn-sm" onClick={() => editValue(r)}>Edit &amp; approve</button><button className="btn btn-danger btn-sm" onClick={() => decide(r, "reject")}>Reject</button></div>}
                {r.status === "approved" && <button className="btn btn-secondary btn-sm" onClick={() => editValue(r)}>Revise (new version)</button>}</td>
            </tr>))}</tbody>
        </table></div>
      )}
      <Sheet open={!!pending} onClose={() => setPending(null)} title={pending ? `${pending.edit ? "Edit and approve" : pending.decision === "approve" ? "Approve" : "Reject"} ${pending.r.rule_id} v${pending.r.version}` : ""}>
        {pending && (
          <form className="stack" onSubmit={(e) => { e.preventDefault(); confirmDecision(); }}>
            <p className="small muted"><code>{pending.r.attribute} {pending.r.operator} {JSON.stringify(pending.r.value)}</code></p>
            {pending.edit && (
              <div className="field">
                <label htmlFor="rule-val">New comparison value (JSON)</label>
                <input id="rule-val" className="mono" value={raw} onChange={(e) => { setRaw(e.target.value); setJsonErr(null); }} aria-invalid={!!jsonErr} aria-describedby="rule-val-h" data-autofocus />
                <small id="rule-val-h" className={jsonErr ? "hint warn-text" : "hint"} role={jsonErr ? "alert" : undefined}>{jsonErr ?? "Saving creates a new version and supersedes the old one."}</small>
              </div>
            )}
            <div className="field"><label htmlFor="rule-note">Review note (optional)</label><textarea id="rule-note" rows={3} maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} {...(pending.edit ? {} : { "data-autofocus": true })} /></div>
            <ErrorBox error={act.error} />
            <div className="q-actions" style={{ marginTop: "var(--s2)" }}>
              <button type="button" className="btn btn-quiet" onClick={() => setPending(null)}>Cancel</button><span className="spacer" />
              <button className={`btn ${pending.decision === "reject" ? "btn-danger" : "btn-primary"}`} disabled={act.busy}>{act.busy && <span className="spinner" aria-hidden="true" />}{pending.decision === "reject" ? "Reject rule" : pending.edit ? "Save new version" : "Approve rule"}</button>
            </div>
          </form>
        )}
      </Sheet>
    </Card>
  );
}

function Schemes() {
  const list = useLoad(() => api<{ scheme_id: string; name: string; status: string; level: string; states: string[]; last_verified: string | null; synthetic: boolean; clauses: number; approved_rules: number; proposed_rules: number }[]>("/api/admin/schemes"), []);
  const act = useAction();
  const verify = (id: string, activate: boolean) => act.run(async () => { await api(`/api/admin/schemes/${id}/verify`, { body: { activate } }); list.reload(); });
  return (
    <Card>
      <h2>Schemes</h2>
      <ErrorBox error={list.error || act.error} />
      {list.loading ? <Loading /> : (
        <div className="table-wrap"><table className="table">
          <thead><tr><th scope="col">Scheme</th><th scope="col">Status</th><th scope="col">Clauses</th><th scope="col">Rules (approved / proposed)</th><th scope="col">Last verified</th><th scope="col">Actions</th></tr></thead>
          <tbody>{list.data?.map((s) => (
            <tr key={s.scheme_id}><td>{s.name}<div className="small muted">{s.scheme_id}{s.synthetic && " · synthetic"}</div></td><td>{s.status}</td><td>{s.clauses}</td><td>{s.approved_rules} / {s.proposed_rules}</td><td>{s.last_verified ?? "—"}</td>
              <td className="row"><button className="btn btn-secondary btn-sm" onClick={() => verify(s.scheme_id, false)}>Mark verified today</button>
                {s.status !== "active" && <button className="btn btn-primary btn-sm" disabled={s.approved_rules === 0} title={s.approved_rules === 0 ? "Approve at least one rule first" : undefined} onClick={() => verify(s.scheme_id, true)}>Verify &amp; activate</button>}</td></tr>))}</tbody>
        </table></div>
      )}
    </Card>
  );
}

interface Pair { scheme_id: string; status: string; missing: string[]; features: Record<string, number>; my_grade: number | null; suggested_synthetic_grade: number }
interface Scenario { scenario_id: string; kind: string; language: string; query: string; profile: Record<string, { value: unknown }>; pairs: Pair[]; label: string }
interface ModelMeta { model_id: string; objective: string; synthetic_labels: boolean; label_sources: string[]; n_rows: number; n_scenarios: number; split_counts: Record<string, number>; "ndcg@5": Record<string, number | null>; trained_at: string; active: boolean }
function Ranking() {
  const [page, setPage] = useState(1);
  const sc = useLoad(() => api<{ total: number; items: Scenario[]; expert_labels: number }>(`/api/admin/ranking/scenarios?page=${page}`), [page]);
  const models = useLoad(() => api<ModelMeta[]>("/api/admin/ranking/models"), []);
  const [gen, setGen] = useState({ n: 40, seed: 7 });
  const [synthetic, setSynthetic] = useState(false);
  const act = useAction();
  const label = (s: Scenario, p: Pair, grade: number) => act.run(async () => { await api("/api/admin/ranking/labels", { body: { scenario_id: s.scenario_id, scheme_id: p.scheme_id, grade } }); sc.reload(); });
  return (
    <div className="stack">
      <div className="grid-2">
        <Card><h2>Scenarios (D3)</h2>
          <p className="small muted">Synthetic citizen scenarios with candidate schemes and their Table II features. Experts grade relevance 0–3. Expert labels so far: {sc.data?.expert_labels ?? 0}.</p>
          <form className="row" onSubmit={(e) => { e.preventDefault(); act.run(async () => { await api("/api/admin/ranking/scenarios", { body: gen }); sc.reload(); }); }}>
            <label className="inline">Count <input type="number" min={6} max={500} value={gen.n} onChange={(e) => setGen({ ...gen, n: Number(e.target.value) })} /></label>
            <label className="inline">Seed <input type="number" value={gen.seed} onChange={(e) => setGen({ ...gen, seed: Number(e.target.value) })} /></label>
            <button className="btn btn-primary" disabled={act.busy}>Generate</button>
          </form>
        </Card>
        <Card><h2>Train LambdaMART</h2>
          <label className="check"><input type="checkbox" checked={synthetic} onChange={(e) => setSynthetic(e.target.checked)} /> Allow synthetic heuristic labels (demo only; model is flagged SYNTHETIC)</label>
          <button className="btn btn-primary" disabled={act.busy} onClick={() => act.run(async () => { await api("/api/admin/ranking/train", { body: { use_synthetic_labels: synthetic } }); models.reload(); })}>Train</button>
          <p className="small muted">Without expert labels and without this box, training is refused rather than fabricating labels.</p>
        </Card>
      </div>
      <ErrorBox error={act.error || sc.error} />
      <Card><h2>Models</h2>{models.loading ? <Loading /> : models.data?.length === 0 ? <p className="muted">No models trained.</p> : (
        <div className="table-wrap"><table className="table"><thead><tr><th scope="col">Model</th><th scope="col">Labels</th><th scope="col">Rows / scenarios</th><th scope="col">nDCG@5 train / val / test</th><th scope="col">Trained</th></tr></thead>
          <tbody>{models.data?.map((m) => <tr key={m.model_id}><td>{m.model_id}{m.active && <span className="tag">active</span>}</td><td>{m.synthetic_labels ? <span className="tag tag-synthetic">SYNTHETIC</span> : "expert"} <small className="muted">{m.label_sources.join(", ")}</small></td>
            <td>{m.n_rows} / {m.n_scenarios}</td><td>{["train", "val", "test"].map((k) => fmtVal(m["ndcg@5"][k])).join(" / ")}{m.synthetic_labels && <div className="small muted">on synthetic labels — not a research result</div>}</td><td>{fmtDate(m.trained_at)}</td></tr>)}</tbody></table></div>)}</Card>
      {sc.loading ? <Loading /> : sc.data?.items.map((s) => (
        <Card key={s.scenario_id}>
          <div className="row-between"><h3 className="h4">{s.scenario_id} <span className="tag">{s.kind}</span> <span className="tag">{s.language}</span></h3><span className="tag tag-synthetic">{s.label}</span></div>
          <p>“{s.query}”</p>
          <p className="small muted">Profile: {Object.entries(s.profile).map(([k, v]) => `${k}=${fmtVal(v.value)}`).join(", ") || "empty"}</p>
          <div className="table-wrap"><table className="table"><thead><tr><th scope="col">Scheme</th><th scope="col">Status</th><th scope="col">x_sim</th><th scope="col">Missing</th><th scope="col">Your grade</th></tr></thead>
            <tbody>{s.pairs.map((p) => <tr key={p.scheme_id}><td>{p.scheme_id}</td><td>{p.status}</td><td>{p.features.x_sim?.toFixed(3)}</td><td className="small">{p.missing.join(", ")}</td>
              <td><label className="sr-only" htmlFor={`g-${s.scenario_id}-${p.scheme_id}`}>Grade {p.scheme_id}</label>
                <select id={`g-${s.scenario_id}-${p.scheme_id}`} value={p.my_grade ?? ""} onChange={(e) => e.target.value !== "" && label(s, p, Number(e.target.value))}>
                  <option value="">—</option><option value="0">0 irrelevant</option><option value="1">1 marginal</option><option value="2">2 relevant</option><option value="3">3 highly relevant</option></select>
                <small className="muted"> heuristic: {p.suggested_synthetic_grade}</small></td></tr>)}</tbody></table></div>
        </Card>
      ))}
      {sc.data && sc.data.total > 20 && <nav className="pager"><button className="btn btn-ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button><span>Page {page}</span><button className="btn btn-ghost" disabled={page * 20 >= sc.data.total} onClick={() => setPage(page + 1)}>Next</button></nav>}
    </div>
  );
}

interface Run { run_id: string; suite: string; ts: string; result: Record<string, unknown>; config?: Record<string, unknown> }
function Evaluation() {
  const runs = useLoad(() => api<Run[]>("/api/admin/evaluation/runs"), []);
  const ds = useLoad(() => api<Record<string, Record<string, unknown>>>("/api/admin/evaluation/datasets"), []);
  const act = useAction();
  const run = (suite: string, params: Record<string, unknown> = {}) => act.run(async () => { await api("/api/admin/evaluation/run", { body: { suite, params } }); runs.reload(); });
  return (
    <div className="stack">
      <Alert kind="warn" title="Read before citing any number">These runs use developer-seeded or synthetic data (see provenance in each result). They exercise the evaluation framework; they are not the paper's empirical results, which require native-speaker annotation, expert labels and a user study.</Alert>
      <Card><h2>Run a suite</h2>
        <div className="row">
          <button className="btn btn-primary" disabled={act.busy} onClick={() => run("checks")}>Prototype checks C1–C7</button>
          <button className="btn btn-ghost" disabled={act.busy} onClick={() => run("retrieval", { k: 5 })}>Retrieval (D1)</button>
          <button className="btn btn-ghost" disabled={act.busy} onClick={() => run("eligibility", { n: 60 })}>Eligibility (D2)</button>
          <button className="btn btn-ghost" disabled={act.busy} onClick={() => run("ranking", { k: 5, allow_synthetic: true })}>Ranking (D3)</button>
          <button className="btn btn-ghost" disabled={act.busy} onClick={() => run("documents", { n_per_variant: 2 })}>Documents (D4)</button>
        </div>
        {act.busy && <Loading label="Running suite (document and retrieval suites can take a few minutes)…" />}
        <ErrorBox error={act.error} />
      </Card>
      <Card><h2>Datasets</h2>{ds.data && <KV items={Object.entries(ds.data).map(([k, v]) => [k, String(v.provenance ?? v.status ?? JSON.stringify(v).slice(0, 120))])} />}</Card>
      <Card><h2>Runs</h2>{runs.loading ? <Loading /> : runs.data?.length === 0 ? <p className="muted">No runs yet.</p> : runs.data?.map((r) => (
        <details key={r.run_id}><summary>{r.suite} · {fmtDate(r.ts)} {r.suite === "checks" && typeof r.result.all_pass === "boolean" && (r.result.all_pass ? "· all pass" : "· some checks fail")}</summary>
          <pre className="json">{JSON.stringify(r.result, null, 2)}</pre></details>))}</Card>
    </div>
  );
}

function ReviewQueue() {
  const q = useLoad(() => api<ReviewItem[]>("/api/admin/review-queue"), []);
  const users = useLoad(() => api<User[]>("/api/admin/users"), []);
  const act = useAction();
  const reviewers = users.data?.filter((u) => u.role === "reviewer") ?? [];
  const name = (id: string | null) => users.data?.find((u) => u.user_id === id)?.username ?? id ?? "—";
  return (
    <Card><h2>All review items</h2><ErrorBox error={q.error || act.error} />
      {q.loading ? <Loading /> : q.data?.length === 0 ? <p className="muted">No review items.</p> : (
        <div className="table-wrap"><table className="table"><thead><tr><th scope="col">Item</th><th scope="col">Priority ρ</th><th scope="col">Status</th><th scope="col">Assigned</th><th scope="col">Reassign</th></tr></thead>
          <tbody>{q.data?.map((i) => <tr key={i.review_id}><td>{i.scheme_id}<div className="small muted">{fmtDate(i.created_at)}{i.critical.length > 0 && ` · ${i.critical.join(", ")}`}</div></td><td>{i.risk.toFixed(2)}</td><td>{i.status}{i.outcome && ` (${i.outcome})`}</td><td>{name(i.assigned_to)}</td>
            <td><label className="sr-only" htmlFor={`as-${i.review_id}`}>Assign reviewer</label><select id={`as-${i.review_id}`} value={i.assigned_to ?? ""} disabled={i.status === "closed"}
              onChange={(e) => act.run(async () => { await api(`/api/admin/review/${i.review_id}/assign`, { body: { reviewer_id: e.target.value } }); q.reload(); })}>
              <option value="" disabled>choose…</option>{reviewers.map((r) => <option key={r.user_id} value={r.user_id}>{r.username}</option>)}</select></td></tr>)}</tbody></table></div>)}
    </Card>
  );
}

function Audit() {
  const [f, setF] = useState({ event_type: "", scheme_id: "", document_id: "", session_id: "" });
  const [applied, setApplied] = useState(f);
  const [page, setPage] = useState(1);
  const a = useLoad(() => api<{ items: AuditEntry[]; total: number; chain: { valid: boolean; entries: number; broken_at_seq?: number } }>(`/api/admin/audit${qs({ ...applied, page })}`), [applied, page]);
  return (
    <Card><h2>Audit log</h2>
      <p className="small muted">Append-only and hash-chained: each entry stores the hash of the previous one, so any later edit is detectable. The application has no update or delete path for audit entries.</p>
      {a.data && (a.data.chain.valid ? <Alert kind="ok">Chain verified ({a.data.chain.entries} entries).</Alert> : <Alert kind="error">Chain broken at #{a.data.chain.broken_at_seq}.</Alert>)}
      <form className="row" onSubmit={(e) => { e.preventDefault(); setPage(1); setApplied(f); }}>
        {(Object.keys(f) as (keyof typeof f)[]).map((k) => <label key={k} className="inline">{k.replace(/_/g, " ")} <input value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></label>)}
        <button className="btn btn-primary">Filter</button>
      </form>
      <ErrorBox error={a.error} />
      {a.loading ? <Loading /> : (
        <>
          <div className="table-wrap"><table className="table"><thead><tr><th scope="col">#</th><th scope="col">Time</th><th scope="col">Event</th><th scope="col">Action</th><th scope="col">Refs</th><th scope="col">Hash</th></tr></thead>
            <tbody>{a.data?.items.map((e) => <tr key={e.audit_id}><td>{e.seq}</td><td className="small">{fmtDate(e.ts)}</td><td>{e.event_type}</td><td className="small">{e.action}
              {Object.keys(e.metadata).length > 0 && <details><summary className="small">metadata</summary><pre className="json">{JSON.stringify(e.metadata, null, 1)}</pre></details>}</td>
              <td className="small">{[e.scheme_id, e.document_id && `doc ${e.document_id.slice(0, 8)}`, e.session_id && `sess ${e.session_id.slice(0, 8)}`].filter(Boolean).join(" · ")}</td><td className="small mono">{e.hash.slice(0, 10)}…</td></tr>)}</tbody></table></div>
          <nav className="pager"><button className="btn btn-ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>Newer</button><span>Page {page} · {a.data?.total} entries</span><button className="btn btn-ghost" disabled={(a.data?.items.length ?? 0) < 50} onClick={() => setPage(page + 1)}>Older</button></nav>
        </>
      )}
    </Card>
  );
}

function Users() {
  const users = useLoad(() => api<(User & { created_at: string; disabled: boolean })[]>("/api/admin/users"), []);
  const [f, setF] = useState({ username: "", password: "", role: "reviewer", display_name: "" });
  const act = useAction();
  return (
    <div className="grid-2">
      <Card><h2>Users</h2>{users.loading ? <Loading /> : (
        <div className="table-wrap"><table className="table"><thead><tr><th scope="col">User</th><th scope="col">Role</th><th scope="col">Created</th></tr></thead>
          <tbody>{users.data?.map((u) => <tr key={u.user_id}><td>{u.username}<div className="small muted">{u.display_name}</div></td><td>{u.role}</td><td className="small">{fmtDate(u.created_at)}</td></tr>)}</tbody></table></div>)}</Card>
      <Card><h2>Create user</h2>
        <form className="stack" onSubmit={(e) => { e.preventDefault(); act.run(async () => { await api("/api/admin/users", { body: { ...f, display_name: f.display_name || null } }); setF({ ...f, username: "", password: "" }); users.reload(); }); }}>
          <div className="field"><label htmlFor="nu">Username</label><input id="nu" required minLength={3} pattern="[a-zA-Z0-9_.\-]+" value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} /></div>
          <div className="field"><label htmlFor="nd">Display name</label><input id="nd" value={f.display_name} onChange={(e) => setF({ ...f, display_name: e.target.value })} /></div>
          <div className="field"><label htmlFor="np">Initial password</label><input id="np" type="password" autoComplete="new-password" required minLength={8} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></div>
          <div className="field"><label htmlFor="nr">Role</label><select id="nr" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}><option>citizen</option><option>reviewer</option><option>admin</option></select></div>
          <ErrorBox error={act.error} />
          <button className="btn btn-primary" disabled={act.busy}>Create</button>
        </form></Card>
    </div>
  );
}

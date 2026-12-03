import type { Assessment } from "../lib/types";
import { Alert, StatusBadge, fmtVal } from "./ui";

export const DISCLAIMER = "Document consistency signals are intended to assist review. They do not establish forgery or fraud. A human reviewer and the issuing authority retain the decision.";

const LABEL: Record<string, string> = {
  stated_vs_certified_mismatch: "Stated value differs from certificate", rule_violation: "Certified value fails a scheme rule",
  out_of_validity_window: "Outside validity window", identifier_check_failed: "Certificate number format check",
  visual_layout_irregularity: "Layout irregularity (font / size / baseline)", visual_compression_inconsistency: "Compression inconsistency (ELA)",
  low_field_confidence: "Low field-reading confidence", missing_mandatory_fields: "Mandatory fields missing",
};

/** Algorithm 4 output. The score is a review-priority aid, never a verdict. */
export function AssessmentView({ a }: { a: Assessment }) {
  const signals = Object.entries(a.signals);
  return (
    <div className="stack">
      <Alert kind="warn" title="Please read">{a.disclaimer || DISCLAIMER}</Alert>
      <div className="score-row">
        <div>
          <div className="small muted">Review-priority score ρ</div>
          <div className="score" aria-label={`Review priority score ${a.risk.toFixed(2)} of 1, threshold ${a.theta}`}>{a.risk.toFixed(2)}<span className="muted small"> / 1 (θ = {a.theta})</span></div>
          <meter min={0} max={1} low={a.theta} high={a.theta} optimum={0} value={a.risk} aria-hidden="true" />
        </div>
        <div>
          <div className="small muted">Routing</div>
          <strong>{a.route_to_review ? "Sent for human review" : "No review triggered"}</strong>
          {a.critical_triggered.length > 0 && <div className="small">Critical signal(s): {a.critical_triggered.map((c) => LABEL[c] ?? c).join(", ")}</div>}
        </div>
      </div>
      <div className="table-wrap"><table className="table">
        <caption className="sr-only">Consistency signals</caption>
        <thead><tr><th scope="col">Signal</th><th scope="col">Value sₖ</th><th scope="col">Weight wₖ</th><th scope="col">Share of score</th><th scope="col">Detail</th></tr></thead>
        <tbody>
          {signals.map(([k, s]) => (
            <tr key={k} className={s.value > 0 ? "row-flag" : undefined}>
              <td>{LABEL[k] ?? k}<div className="muted small">{s.family}{!s.applicable && " · not applicable to this file"}</div></td>
              <td>{s.applicable ? s.value.toFixed(2) : "n/a"}</td>
              <td>{s.weight.toFixed(2)}</td>
              <td>{a.risk > 0 ? `${Math.round(s.contribution * 100)}%` : "—"}</td>
              <td className="small">{detail(s.detail)}</td>
            </tr>
          ))}
        </tbody>
      </table></div>
      {a.rule_checks.length > 0 && (
        <>
          <h4>Rule checks on certified values (same rules as eligibility)</h4>
          <ul className="plain">{a.rule_checks.map((r) => <li key={r.rule_id}><StatusBadge status={r.outcome} short /> {r.attribute} {r.operator} {fmtVal(r.comparison_value)} <small className="muted">— value {fmtVal(r.value_used)} · {r.rule_id}</small></li>)}</ul>
        </>
      )}
      {a.corrections && a.corrections.length > 0 && <p className="small">Citizen corrections logged: {a.corrections.map((c) => `${c.field}: “${fmtVal(c.from)}” → “${fmtVal(c.to)}”`).join("; ")}</p>}
    </div>
  );
}

function detail(d: unknown): string {
  if (d === null || d === undefined) return "";
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.length === 0 ? "" : d.map((x) => (typeof x === "object" && x ? Object.entries(x).filter(([k]) => !["source_url", "clause_id", "rule_version"].includes(k)).map(([k, v]) => `${k}: ${fmtVal(v)}`).join(", ") : String(x))).join(" | ");
  if (typeof d === "object") return Object.entries(d as Record<string, unknown>).map(([k, v]) => `${k}: ${fmtVal(v)}`).join(", ");
  return String(d);
}

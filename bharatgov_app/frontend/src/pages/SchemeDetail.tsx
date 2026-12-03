import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { categoryLabel, CriteriaList, ErrorState, SaveButton, StatusPill, statusOf, useAttributes, useWhy } from "../components/citizen";
import { Icon } from "../components/Icon";
import { SourceLink } from "../components/ui";
import { api } from "../lib/api";
import { getReady, setReady, toProfile, useAnswers } from "../lib/answers";
import { useLoad } from "../lib/hooks";
import { useI18n } from "../lib/i18n";
import type { Clause, Eligibility, SchemeDetail } from "../lib/types";

const fmtDay = (s: string | null | undefined, lang: string) => (s ? new Date(s).toLocaleDateString(lang === "en" ? "en-IN" : `${lang}-IN`, { day: "numeric", month: "long", year: "numeric" }) : null);
const isRealUrl = (u: string | null | undefined) => !!u && /^https:\/\//.test(u);

export function SchemeDetailPage() {
  const { id = "" } = useParams();
  const { t, lang } = useI18n();
  const nav = useNavigate();
  const answers = useAnswers();
  const { defs } = useAttributes();
  const why = useWhy();
  const scheme = useLoad(() => api<SchemeDetail>(`/api/schemes/${encodeURIComponent(id)}?lang=${lang}`), [id, lang]);
  const answerKey = JSON.stringify(answers);
  // Evaluated by the deterministic engine with exactly what the person has told us (nothing filled in).
  const elig = useLoad(() => api<Eligibility>("/api/eligibility/evaluate", { body: { scheme_id: id, profile: toProfile(answers), lang } }), [id, lang, answerKey]);
  const [clauses, setClauses] = useState<Clause[] | null>(null);
  const [ready, setReadyState] = useState<string[]>(() => getReady(id));
  useEffect(() => { setClauses(null); }, [id, lang]);

  if (scheme.loading) return <div className="page read" aria-busy="true"><div className="skeleton sk-title" style={{ height: 36, marginTop: 24 }} /><div className="skeleton sk-line" /><div className="skeleton sk-line" style={{ width: "70%" }} /><div className="skeleton sk-card mt-5" /></div>;
  if (scheme.error || !scheme.data) return <div className="page read"><ErrorState message={scheme.error ?? t("not_found")} onRetry={scheme.reload} /></div>;
  const s = scheme.data;
  const e = elig.data;
  const status = e ? statusOf(e) : null;
  const answeredAny = Object.keys(answers).length > 0;
  const missingCount = e ? new Set([...e.missing_attributes, ...e.trace.filter((x) => x.outcome === "U" && !x.missing).map((x) => x.attribute)]).size : 0;
  const verified = fmtDay(s.last_verified, lang);
  const applyUrl = isRealUrl(s.application_url) && s.last_verified ? s.application_url : null;

  const toggleReady = (doc: string) => {
    const next = ready.includes(doc) ? ready.filter((d) => d !== doc) : [...ready, doc];
    setReadyState(next); setReady(s.scheme_id, next);
  };
  const loadText = async () => {
    if (!clauses) { try { setClauses(await api<Clause[]>(`/api/schemes/${encodeURIComponent(s.scheme_id)}/clauses?lang=${lang}`)); } catch { setClauses([]); } }
  };

  const where = s.states.includes("ALL") || s.level === "central" ? t("all_india") : s.states.join(", ");
  const sections: [string, string][] = [["sec-what", t("sec_what")], ["sec-why", t("sec_why")], ["sec-need", t("sec_need")], ["sec-next", t("sec_next")], ["sec-src", t("sec_source")]];

  return (
    <div className="page">
      <button className="back-link" onClick={() => (window.history.length > 1 ? nav(-1) : nav("/discover"))}>
        <Icon name="arrowLeft" size={18} />{t("back")}
      </button>
      <div className="detail-layout">
        <header className="detail-head">
          <div className="row-between" style={{ alignItems: "flex-start", flexWrap: "nowrap" }}>
            <div>
              <p className="result-kicker" style={{ marginBottom: 0 }}>
                <span>{categoryLabel(t, s.category)}</span><span className="sep" aria-hidden="true">·</span>
                <span>{s.level === "central" ? t("level_central") : t("level_state")}</span>
                {s.synthetic && <span className="tag tag-synthetic" style={{ marginLeft: 4 }}>{t("sample")}</span>}
              </p>
              <h1>{s.name}</h1>
            </div>
            <SaveButton id={s.scheme_id} name={s.name} />
          </div>
          <p className="benefit-big" aria-label={`${t("sec_help")} ${s.benefit}`}><Icon name="wallet" size={22} /><span>{s.benefit}</span></p>
          {s.synthetic && <p className="hint mt-3">{s.synthetic_label ?? t("sample_note")}</p>}
        </header>

        <aside className="detail-aside" aria-label={t("your_eligibility")}>
          <section className="aside-card" aria-labelledby="sec-can">
            <h2 id="sec-can">{t("sec_can")}</h2>
            {elig.loading && !e ? <p className="loading-row" style={{ padding: 0 }}><span className="spinner" aria-hidden="true" />{t("checking")}</p>
              : elig.error ? <ErrorState message={elig.error} onRetry={elig.reload} />
              : e && status && (
                <div className={`status-panel ${status === "none" ? "U" : status}`}>
                  <div>
                    {!answeredAny && status === "U" ? <p className="big">{t("find_out")}</p> : <StatusPill status={status} />}
                    {answeredAny && status !== "T" && <p className="small mt-2">{why(e, defs ?? undefined)}</p>}
                    <p className="small mt-2">{status === "T" ? t("advisory_T") : status === "F" ? `${t("F_help")} ${t("advisory")}` : t("advisory")}</p>
                  </div>
                </div>
              )}
            {e && status === "U" && (
              <div className="sticky-cta">
                <Link className="btn btn-primary btn-block btn-lg" to={`/check?scheme=${encodeURIComponent(s.scheme_id)}`}>
                  {answeredAny && missingCount > 0 ? t("answer_more", { n: missingCount }) : t("start_check")}<Icon name="arrowRight" size={18} />
                </Link>
              </div>
            )}
            {applyUrl && status !== "U" && <a className="btn btn-primary btn-block mt-4" href={applyUrl} target="_blank" rel="noopener noreferrer">{t("apply_online")}<Icon name="external" size={18} /></a>}
          </section>
          <section className="aside-card" aria-labelledby="facts-h">
            <h2 id="facts-h">{t("quick_facts")}</h2>
            <dl className="facts">
              <div><Icon name="globe" size={18} /><span><dt>{t("fact_coverage")}</dt><dd>{where}</dd></span></div>
              <div><Icon name="briefcase" size={18} /><span><dt>{t("fact_dept")}</dt><dd>{s.department}</dd></span></div>
              <div><Icon name="clock" size={18} /><span><dt>{t("fact_checked")}</dt><dd>{verified ?? t("not_verified")}</dd></span></div>
            </dl>
          </section>
          <nav className="aside-card toc" aria-labelledby="toc-h">
            <h2 id="toc-h">{t("on_this_page")}</h2>
            <ol>{sections.map(([id, label]) => <li key={id}><a href={`#${id}`}>{label}</a></li>)}</ol>
          </nav>
        </aside>

        <div className="detail-main">
          <section className="dsec" aria-labelledby="sec-what">
            <h2 id="sec-what">{t("sec_what")}</h2>
            <p>{s.description}</p>
          </section>

          <section className="dsec" aria-labelledby="sec-why">
            <h2 id="sec-why">{t("sec_why")}</h2>
            {e ? <CriteriaList e={e} defs={defs} /> : elig.loading ? <div className="skeleton sk-card" /> : null}
            {s.rule_count_pending_review > 0 && <p className="hint mt-3">{t("pending_rules")}</p>}
          </section>

          <section className="dsec" aria-labelledby="sec-need">
            <h2 id="sec-need">{t("sec_need")}</h2>
            {s.required_documents.length > 0 && <p className="hint" style={{ marginBottom: "var(--s3)" }}>{t("tick_ready")}</p>}
            <ul className="checklist">
              {s.required_documents.map((d) => {
                const done = ready.includes(d.doc_type);
                const shows = d.certifies.map((a) => defs?.[a]?.label ?? a.replace(/_/g, " ")).join(", ");
                return (
                  <li key={d.doc_type} className={done ? "done" : undefined}>
                    <label>
                      <input type="checkbox" checked={done} onChange={() => toggleReady(d.doc_type)} aria-describedby={`doc-${d.doc_type}`} />
                      <span>
                        <span className="doc-name">{d.name}</span>{" "}
                        <span className={`tag ${d.mandatory ? "tag-sensitive" : ""}`}>{d.mandatory ? t("doc_required") : t("doc_optional")}</span>
                        {shows && <span id={`doc-${d.doc_type}`} className="hint" style={{ display: "block" }}>{t("doc_shows", { x: shows })}</span>}
                        <span className="sr-only">{t("doc_ready")}</span>
                      </span>
                    </label>
                  </li>
                );
              })}
            </ul>
            {s.required_documents.length > 0 && (
              <Link className="btn btn-secondary mt-4" to={`/documents?scheme=${encodeURIComponent(s.scheme_id)}`}><Icon name="file" size={18} />{t("check_certificate")}</Link>
            )}
          </section>

          <section className="dsec" aria-labelledby="sec-next">
            <h2 id="sec-next">{t("sec_next")}</h2>
            {s.application_process.length > 0 && (<><h3 className="small muted" style={{ marginBottom: "var(--s3)" }}>{t("how_apply")}</h3>
              <ol className="next-steps">{s.application_process.map((x, i) => <li key={i}>{x}</li>)}</ol></>)}
            {applyUrl
              ? <a className="btn btn-primary mt-5" href={applyUrl} target="_blank" rel="noopener noreferrer">{t("apply_online")}<Icon name="external" size={18} /></a>
              : <p className="hint mt-4">{t("no_apply_link")}</p>}
          </section>

          <section className="dsec" aria-labelledby="sec-src">
            <h2 id="sec-src">{t("sec_source")}</h2>
            <ul className="plain">
              {s.source_documents.map((d) => (
                <li key={d.url} className="row" style={{ borderBottom: "none", padding: "4px 0", flexWrap: "nowrap", alignItems: "flex-start" }}>
                  <Icon name="file" size={18} className="muted" /> <span><SourceLink url={d.url}>{d.title}</SourceLink> <span className="small muted">· {t("version", { v: d.version })}</span></span>
                </li>
              ))}
            </ul>
            <p className="small muted mt-2">{verified ? t("verified_on", { d: verified }) : t("not_verified")}</p>
            <details className="disclose boxed mt-4" onToggle={(ev) => { if (ev.currentTarget.open) loadText(); }}>
              <summary><Icon name="quote" size={18} />{t("show_text")}<Icon name="chevronDown" size={18} className="chev-d" /></summary>
              <div className="disclose-body">
                {!clauses ? <p className="loading-row"><span className="spinner" aria-hidden="true" />{t("loading")}</p>
                  : clauses.map((c) => <div key={c.clause_id} id={c.clause_id} className="source-item" lang={c.language}>{c.text}{c.source_section && <div className="hint">{c.source_section}</div>}</div>)}
              </div>
            </details>
          </section>
        </div>
      </div>
    </div>
  );
}

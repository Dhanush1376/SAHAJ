import { Link, useLocation } from "react-router-dom";
import { ErrorState, SchemeRow, SkeletonRows, StatusPill, useAttributes } from "../components/citizen";
import { Icon } from "../components/Icon";
import { api } from "../lib/api";
import { useAnswers } from "../lib/answers";
import { useLoad, useUser } from "../lib/hooks";
import { useI18n, type StrKey } from "../lib/i18n";
import type { DocumentRec, Kleene, SchemeCard } from "../lib/types";

interface EvalRec { evaluation_id: string; scheme_id: string; status: Kleene; missing: string[]; ts: string }

/** Saved schemes, a way back into an unfinished check, and certificate status. Only real data; no invented application progress. */
export function MySchemes() {
  const { t } = useI18n();
  const user = useUser();
  const loc = useLocation();
  const answers = useAnswers();
  const n = Object.keys(answers).length;
  const citizen = user?.role === "citizen";
  return (
    <div className="page read">
      <header className="page-head"><h1>{t("my_title")}</h1></header>
      {n > 0 && (
        <section className="callout">
          <span className="callout-icon" aria-hidden="true"><Icon name="clock" size={20} /></span>
          <div className="grow"><h2 className="h3">{t("continue_title")}</h2><p className="small muted">{t("continue_d", { n })}</p></div>
          <Link to="/check" className="btn btn-primary">{t("continue_btn")}<Icon name="arrowRight" size={16} /></Link>
        </section>
      )}
      {citizen ? <SignedIn /> : (
        <div className="empty">
          <span className="empty-icon"><Icon name="bookmark" size={24} /></span>
          <h3>{n > 0 ? t("my_signin") : t("nothing_yet")}</h3>
          <p>{n > 0 ? t("answers_local") : t("nothing_yet_d")}</p>
          <div className="row" style={{ justifyContent: "center" }}>
            <Link className="btn btn-primary" to="/discover">{t("cta_explore")}</Link>
            {!user && <Link className="btn btn-secondary" to="/login" state={{ from: loc.pathname }}>{t("signin")}</Link>}
          </div>
        </div>
      )}
    </div>
  );
}

function SignedIn() {
  const { t, lang } = useI18n();
  const { defs } = useAttributes();
  const saved = useLoad(() => api<SchemeCard[]>(`/api/saved-schemes?lang=${lang}`), [lang]);
  const all = useLoad(() => api<{ items: SchemeCard[] }>(`/api/schemes?lang=${lang}&page_size=100`), [lang]);
  const evals = useLoad(() => api<EvalRec[]>("/api/my/evaluations"), []);
  const docs = useLoad(() => api<DocumentRec[]>("/api/documents"), []);
  const name = (id: string) => all.data?.items.find((s) => s.scheme_id === id)?.name ?? id;
  const latest = new Map<string, EvalRec>();
  evals.data?.forEach((e) => { const c = latest.get(e.scheme_id); if (!c || c.ts < e.ts) latest.set(e.scheme_id, e); });
  return (
    <>
      <section className="mt-6" aria-labelledby="saved-h">
        <h2 id="saved-h">{t("saved_title")}</h2>
        <div className="mt-3">
          <ErrorState message={saved.error} onRetry={saved.reload} />
          {saved.loading ? <SkeletonRows n={2} /> : saved.data?.length === 0
            ? <div className="panel"><p className="muted small">{t("saved_empty")} <Link to="/discover">{t("cta_explore")}</Link></p></div>
            : <ul className="results cols reveal">{saved.data?.map((s) => <SchemeRow key={s.scheme_id} s={s} defs={defs} />)}</ul>}
        </div>
      </section>

      {latest.size > 0 && (
        <section className="mt-6" aria-labelledby="latest-h">
          <h2 id="latest-h">{t("results_title")}</h2>
          <ul className="list panel flush mt-3">
            {[...latest.values()].sort((a, b) => b.ts.localeCompare(a.ts)).map((e) => (
              <li key={e.scheme_id}>
                <Link className="chev-row" to={`/schemes/${encodeURIComponent(e.scheme_id)}`}>
                  <span style={{ flex: 1 }}><span style={{ display: "block", fontWeight: 600 }}>{name(e.scheme_id)}</span><StatusPill status={e.status} /></span>
                  <Icon name="chevronRight" className="chev" />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="mt-6" aria-labelledby="certs-h">
        <div className="row-between"><h2 id="certs-h">{t("certs_title")}</h2><Link to="/documents" className="btn btn-quiet btn-sm"><Icon name="file" size={16} />{t("check_certificate")}</Link></div>
        {docs.loading ? <SkeletonRows n={1} /> : docs.error ? <ErrorState message={docs.error} onRetry={docs.reload} /> : docs.data?.length === 0 ? <div className="panel mt-3"><p className="muted small">{t("certs_empty")}</p></div> : (
          <ul className="list panel flush mt-3">
            {docs.data?.map((d) => (
              <li key={d.document_id} className="prow">
                <span className="prow-icon" aria-hidden="true"><Icon name="file" size={18} /></span>
                <div className="grow"><div className="plabel" style={{ overflowWrap: "anywhere" }}>{d.filename}</div><div className="pval">{name(d.scheme_id)} · {t(`ds_${d.status}` as StrKey)}</div></div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}

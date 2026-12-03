import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { categoryLabel, ErrorState, SchemeRow, SkeletonRows, useAttributes, useFormat } from "../components/citizen";
import { Icon } from "../components/Icon";
import { LogoMark } from "../components/Logo";
import { useToast } from "../components/overlay";
import { QuestionCard } from "../components/QuestionCard";
import { SourceLink } from "../components/ui";
import { api, ApiError, qs } from "../lib/api";
import { clearHistory, getAnswers, getHistory, getSessionId, mergeAnswers, pushHistory, setAnswer, setSessionId, toProfile } from "../lib/answers";
import { useLoad } from "../lib/hooks";
import { useI18n, type StrKey } from "../lib/i18n";
import type { AttributeDef, Eligibility, FollowUpResponse, Question, SchemeCard, SearchResponse } from "../lib/types";
import { CATEGORIES } from "./Home";

/** Discover = natural-language search with the assistant built in: grounded answer, ranked schemes, one follow-up question at a time. */
export function Discover() {
  const { t, lang } = useI18n();
  const toast = useToast();
  // The question can contain age, income or other personal details, so it travels in router state
  // (kept per history entry, never in the address bar, server logs or shared links) — not in ?q=.
  const location = useLocation();
  const nav = useNavigate();
  const urlQ = ((location.state as { q?: string } | null)?.q ?? "").trim();
  const [q, setQ] = useState(urlQ);
  const [res, setRes] = useState<SearchResponse | null>(null);
  const [elig, setElig] = useState<Record<string, Eligibility>>({});
  const [skipped, setSkipped] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [answering, setAnswering] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState(getHistory);
  const { defs } = useAttributes();
  const ran = useRef<string | null>(null);

  async function ensureSession(): Promise<string | null> {
    const existing = getSessionId();
    if (existing) return existing;
    const local = getAnswers();
    if (Object.keys(local).length === 0) return null;
    // Start a session that already knows what the person told us elsewhere, so they are not asked again.
    const s = await api<{ session_id: string }>("/api/eligibility/session", { method: "POST" });
    await api<FollowUpResponse>("/api/eligibility/follow-up", { body: { session_id: s.session_id, answers: toProfile(local), lang } });
    setSessionId(s.session_id);
    return s.session_id;
  }

  async function run(text: string, retried = false) {
    setBusy(true); setError(null);
    try {
      const sid = await ensureSession();
      const r = await api<SearchResponse>("/api/search", { body: { query: text, session_id: sid, lang: null, filters: {} } });
      setSessionId(r.session_id);
      setRes(r); setElig({}); setSkipped([]);
      // Facts the person stated in their question are theirs: keep them for later questions.
      mergeAnswers(Object.fromEntries(Object.entries(r.understanding.attributes).map(([k, a]) => [k, { value: a.value, confidence: a.confidence, source: "stated" }])), true);
      pushHistory(text); setHistory(getHistory());
    } catch (e) {
      if (e instanceof ApiError && e.status === 404 && !retried) { setSessionId(null); return run(text, true); }
      setError((e as Error).message);
    } finally { setBusy(false); }
  }

  // Old links that still carry ?q= are moved into state and the address is cleaned.
  useEffect(() => {
    const legacy = new URLSearchParams(location.search).get("q");
    if (legacy) nav("/discover", { replace: true, state: { q: legacy } });
  }, [location.search]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    setQ(urlQ);
    if (urlQ && ran.current !== urlQ) { ran.current = urlQ; run(urlQ); }
    if (!urlQ) { ran.current = null; setRes(null); setError(null); }
  }, [urlQ]); // eslint-disable-line react-hooks/exhaustive-deps

  const submit = (text: string) => {
    const s = text.trim();
    if (s.length < 2) return;
    if (s === urlQ) { ran.current = s; run(s); } else nav("/discover", { state: { q: s } });
  };

  const results = useMemo(() => (res?.results ?? []).map((r) => ({ ...r, eligibility: elig[r.scheme.scheme_id] ?? r.eligibility })), [res, elig]);
  const nextQuestion: Question | null = useMemo(() => {
    const count = new Map<string, { q: Question; n: number }>();
    results.filter((r) => r.eligibility.status === "U").forEach((r) => (r.eligibility.questions ?? []).forEach((qq) => {
      if (skipped.includes(qq.attribute)) return;
      const cur = count.get(qq.attribute);
      count.set(qq.attribute, { q: qq, n: (cur?.n ?? 0) + 1 });
    }));
    const list = [...count.values()].sort((a, b) => Number(a.q.sensitive) - Number(b.q.sensitive) || b.n - a.n);
    return list[0] ? { ...list[0].q, resolves_schemes: list[0].n } : null;
  }, [results, skipped]);

  async function answer(attr: string, value: unknown) {
    if (!res) return;
    setAnswering(true); setError(null);
    try {
      const f = await api<FollowUpResponse>("/api/eligibility/follow-up", {
        body: { session_id: res.session_id, answers: { [attr]: value }, lang, scheme_ids: res.results.map((r) => r.scheme.scheme_id) },
      });
      setAnswer(attr, value, { source: "stated" });
      setElig((cur) => ({ ...cur, ...Object.fromEntries(f.eligibility.map((e) => [e.scheme_id, e])) }));
      if (f.stability.some((s) => s.before !== s.after)) toast(t("results_updated"));
    } catch (e) { setError((e as Error).message); } finally { setAnswering(false); }
  }

  const qDef = (qq: Question): AttributeDef => defs?.[qq.attribute] ?? { name: qq.attribute, type: qq.type, label: qq.label ?? qq.attribute, question: qq.question, options: qq.options, sensitive: qq.sensitive };

  return (
    <div className="page">
      <div className="discover-head">
        <h1>{t("discover_title")}</h1>
        <p className="lead mt-2">{t("discover_lead")}</p>
        <form className="search lg" role="search" onSubmit={(e) => { e.preventDefault(); submit(q); }}>
          <Icon name="search" className="lead-icon" />
          <label htmlFor="ask" className="sr-only">{t("search_label")}</label>
          <input id="ask" value={q} maxLength={600} onChange={(e) => setQ(e.target.value)} placeholder={t("search_ph")} autoComplete="off" enterKeyHint="search" />
          <button className="btn btn-primary" disabled={busy || q.trim().length < 2} aria-label={t("search_btn")}>
            {busy ? <span className="spinner" aria-hidden="true" /> : <Icon name="arrowRight" size={18} />}<span className="btn-label">{t("search_btn")}</span>
          </button>
        </form>
      </div>
      <div className="chips" role="group" aria-label={t("browse_by")}>
        {CATEGORIES.map((c) => {
          const cq = t(`q_${c.key}` as StrKey);
          return <button key={c.key} className="chip" aria-pressed={urlQ === cq} onClick={() => submit(cq)}><Icon name={c.icon} size={18} />{t(`cat_${c.key}` as StrKey)}</button>;
        })}
      </div>

      {!urlQ && <Suggestions history={history} onPick={submit} onClear={() => { clearHistory(); setHistory([]); }} />}

      <div aria-live="polite" aria-busy={busy}>
        {busy && <><p className="loading-row"><span className="spinner" aria-hidden="true" />{t("searching")}</p><SkeletonRows /></>}
        {!busy && error && <ErrorState message={`${t("search_failed")} ${error}`} onRetry={urlQ ? () => run(urlQ) : undefined} />}
      </div>

      {!busy && res && (
        <div className="stack-lg mt-5">
          <AnswerBlock res={res} defs={defs} />
          {nextQuestion && (
            <div>
              <h2 className="h3" style={{ marginBottom: "var(--s3)" }}>{t("one_more")}</h2>
              <QuestionCard key={nextQuestion.attribute} compact def={qDef(nextQuestion)} busy={answering}
                onAnswer={(v) => answer(nextQuestion.attribute, v)} onSkip={() => setSkipped((s) => [...s, nextQuestion.attribute])}
                extra={<p className="hint mt-3">{t("followup_lead", { n: nextQuestion.resolves_schemes ?? 1 })}</p>} />
            </div>
          )}
          <section aria-labelledby="res-h">
            <div className="section-title" style={{ marginTop: 0 }}>
              <h2 id="res-h">{t("schemes_for_you")}</h2>
              <Link className="btn btn-quiet btn-sm" to="/discover">{t("new_search")}</Link>
            </div>
            {results.length === 0 ? (
              <div className="empty"><span className="empty-icon"><Icon name="search" size={24} /></span><h3>{t("no_results_t")}</h3><p>{t("no_results_d")}</p>
                <Link to="/discover" className="btn btn-secondary">{t("all_schemes")}</Link></div>
            ) : (
              <ul className="results reveal">{results.map((r) => <SchemeRow key={r.scheme.scheme_id} s={r.scheme} e={r.eligibility} defs={defs} />)}</ul>
            )}
            <p className="hint mt-4">{t("advisory")}</p>
          </section>
        </div>
      )}

      {!urlQ && !busy && <AllSchemes />}
    </div>
  );
}

function Suggestions({ history, onPick, onClear }: { history: string[]; onPick: (q: string) => void; onClear: () => void }) {
  const { t } = useI18n();
  return (
    <div className="suggest-grid">
      <div>
        <h2 className="suggest-title">{t("try_asking")}</h2>
        <div className="suggest">{(["ex_1", "ex_2", "ex_3"] as const).map((k) => <button key={k} onClick={() => onPick(t(k))}><Icon name="search" size={16} />{t(k)}</button>)}</div>
      </div>
      {history.length > 0 && (
        <div>
          <div className="row-between"><h2 className="suggest-title">{t("recent")}</h2><button className="btn-link small" onClick={onClear}>{t("clear")}</button></div>
          <div className="suggest">{history.map((h) => <button key={h} onClick={() => onPick(h)}><Icon name="clock" size={16} />{h}</button>)}</div>
        </div>
      )}
    </div>
  );
}

function AnswerBlock({ res, defs }: { res: SearchResponse; defs: Record<string, AttributeDef> | null }) {
  const { t } = useI18n();
  const fmt = useFormat();
  const a = res.answer;
  const src = new Map(a?.cited_sources.map((s, i) => [s.clause_id, i + 1]) ?? []);
  const understood = Object.entries(res.understanding.attributes);
  // Only cited facts here: eligibility is shown per scheme below (in plain words), and our own advisory replaces generic notices.
  const sentences = a?.sentences.filter((s) => s.kind === "fact" && s.citations.some((c) => src.has(c))) ?? [];
  return (
    <section aria-labelledby="ans-h">
      <div className="you-asked-wrap">
        <p className="sr-only">{t("you_asked")}</p>
        <p className="you-asked" lang={res.understanding.language}>{res.understanding.text}</p>
        {understood.length > 0 && (
          <div className="understood" aria-label={t("we_understood")}>
            <span className="u-label">{t("we_understood")}:</span>
            {understood.map(([k, v]) => <span key={k}>{defs?.[k]?.label ?? k}: {fmt(defs?.[k], v.value)}</span>)}
          </div>
        )}
      </div>
      {a && sentences.length > 0 && (
        <div className="answer" lang={a.language}>
          <h2 id="ans-h" className="answer-head"><LogoMark size={20} />{t("answer_title")}</h2>
          {sentences.map((s, i) => (
            <p key={i} className="fact">
              {s.text.replace(/^\s*\d+\.\s+/, "")}
              {s.citations.filter((c) => src.has(c)).map((c) => (
                <a key={c} className="src-ref" href={`#src-${c}`} aria-label={`${t("sources")} ${src.get(c)}`}>{src.get(c)}</a>
              ))}
            </p>
          ))}
          {a.dropped.length > 0 && <p className="notice">{t("removed_note")}</p>}
          {a.cited_sources.length > 0 && (
            <details className="disclose mt-3">
              <summary><Icon name="quote" size={18} />{t("source_list")} ({a.cited_sources.length})<Icon name="chevronDown" size={18} className="chev-d" /></summary>
              <div className="disclose-body">
                {a.cited_sources.map((s, i) => {
                  const ev = res.retrieval.evidence.find((e) => e.clause_id === s.clause_id);
                  return (
                    <div key={s.clause_id} id={`src-${s.clause_id}`} className="source-item">
                      <strong>{i + 1}.</strong> <SourceLink url={s.source_url}>{s.source_title}</SourceLink>{s.section && <span className="muted"> · {s.section}</span>}
                      {ev && <blockquote className="quote" lang={ev.language}>{ev.text}</blockquote>}
                    </div>
                  );
                })}
              </div>
            </details>
          )}
        </div>
      )}
    </section>
  );
}

const PAGE_SIZE = 8;
type Coverage = "" | "central" | "state";

/** Browse the full catalogue with the filters the API supports (category, level) and a client-side sort. */
function AllSchemes() {
  const { t, lang } = useI18n();
  const [page, setPage] = useState(1);
  const [category, setCategory] = useState("");
  const [level, setLevel] = useState<Coverage>("");
  const [sort, setSort] = useState<"default" | "name">("default");
  const { data, error, loading, reload } = useLoad(
    () => api<{ total: number; items: SchemeCard[]; facets?: { categories: string[]; levels: string[] } }>(`/api/schemes${qs({ lang, category, level, page_size: 100 })}`),
    [lang, category, level]);
  useEffect(() => setPage(1), [category, level, sort]);
  const sorted = useMemo(() => {
    const xs = [...(data?.items ?? [])];
    if (sort === "name") xs.sort((a, b) => a.name.localeCompare(b.name, lang));
    return xs;
  }, [data, sort, lang]);
  const pages = Math.max(1, Math.ceil(sorted.length / PAGE_SIZE));
  const items = sorted.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  const filtered = category !== "" || level !== "";
  return (
    <section aria-labelledby="all-h">
      <div className="section-title">
        <h2 id="all-h">{t("all_schemes")}</h2>
        {data && <span className="small muted" aria-live="polite">{t("schemes_count", { n: data.total })}</span>}
      </div>
      <div className="filters-bar">
        <div className="seg" role="group" aria-label={t("filter_coverage")}>
          {(["", "central", "state"] as Coverage[]).map((l) => (
            <button key={l || "all"} type="button" aria-pressed={level === l} onClick={() => setLevel(l)}>
              {l === "" ? t("cov_all") : l === "central" ? t("level_central") : t("level_state")}
            </button>
          ))}
        </div>
        <div className="field">
          <label htmlFor="f-cat">{t("filter_category")}</label>
          <select id="f-cat" value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">{t("all_categories")}</option>
            {(data?.facets?.categories ?? []).map((c) => <option key={c} value={c}>{categoryLabel(t, c)}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="f-sort">{t("sort_label")}</label>
          <select id="f-sort" value={sort} onChange={(e) => setSort(e.target.value as "default" | "name")}>
            <option value="default">{t("sort_default")}</option>
            <option value="name">{t("sort_name")}</option>
          </select>
        </div>
        {filtered && <button type="button" className="btn btn-quiet btn-sm" onClick={() => { setCategory(""); setLevel(""); }}><Icon name="x" size={16} />{t("clear_filters")}</button>}
      </div>
      <ErrorState message={error} onRetry={reload} />
      {loading ? <SkeletonRows n={2} /> : data && (
        <>
          {items.length === 0 && <div className="empty"><span className="empty-icon"><Icon name="search" size={24} /></span><h3>{t("no_filter_results")}</h3>
            <button className="btn btn-secondary" onClick={() => { setCategory(""); setLevel(""); }}>{t("clear_filters")}</button></div>}
          <ul className="results cols reveal">{items.map((s) => <SchemeRow key={s.scheme_id} s={s} desc={s.description} />)}</ul>
          {pages > 1 && (
            <nav className="pager" aria-label={t("all_schemes")}>
              <button className="btn btn-secondary btn-sm" disabled={page <= 1} onClick={() => setPage(page - 1)}><Icon name="chevronLeft" size={16} />{t("prev")}</button>
              <span className="small muted">{t("page_of", { p: page, n: pages })}</span>
              <button className="btn btn-secondary btn-sm" disabled={page >= pages} onClick={() => setPage(page + 1)}>{t("next_page")}<Icon name="chevronRight" size={16} /></button>
            </nav>
          )}
        </>
      )}
    </section>
  );
}

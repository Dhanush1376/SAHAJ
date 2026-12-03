import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ErrorState, SchemeRow, statusOf, useAttributes, useFormat } from "../components/citizen";
import { Icon } from "../components/Icon";
import { useToast } from "../components/overlay";
import { QuestionCard } from "../components/QuestionCard";
import { api } from "../lib/api";
import { DEMO_PERSONAS, type DemoPersona } from "../lib/demo";
import { clearAnswers, getAnswers, mergeAnswers, scrollBehavior, setAnswer, toProfile, useAnswers } from "../lib/answers";
import { useUser } from "../lib/hooks";
import { useI18n } from "../lib/i18n";
import type { Eligibility, Profile, SchemeCard } from "../lib/types";

/**
 * Guided eligibility check: ONE question at a time, and only questions the approved rules still need.
 * After every answer all target schemes are re-evaluated by the deterministic engine; a scheme that is decided
 * (T or F) stops generating questions (Proposition 1 guarantees new facts cannot undo that decision).
 * "Detailed" mode (the default here) also asks the questions of schemes that are already decided, so every
 * condition of every scheme ends up met / not met instead of unknown — more questions, clearer reasons.
 * The engine and its results are the same in both modes; only how many questions are asked differs.
 */
type Mode = "detailed" | "quick";
const MODE_KEY = "sahaj.checkMode";
const DEMO_STEP_MS = 1100;
export function Check() {
  const { t, lang } = useI18n();
  const toast = useToast();
  const user = useUser();
  const [params] = useSearchParams();
  const only = params.get("scheme");
  const answers = useAnswers();
  const { defs, error: defsError } = useAttributes();
  const fmt = useFormat();
  const [schemes, setSchemes] = useState<SchemeCard[] | null>(null);
  const [evals, setEvals] = useState<Eligibility[] | null>(null);
  const [skipped, setSkipped] = useState<string[]>([]);
  const [asked, setAsked] = useState<string[]>([]);        // attributes asked in this run, in order
  const [cursor, setCursor] = useState<number | null>(null); // when going Back: index into `asked`
  const [dir, setDir] = useState<"fwd" | "back">("fwd");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedToProfile, setSavedToProfile] = useState(false);
  const loadedProfile = useRef(false);
  const [mode, setModeState] = useState<Mode>(() => (sessionStorage.getItem(MODE_KEY) === "quick" ? "quick" : "detailed"));
  const setMode = (m: Mode) => { sessionStorage.setItem(MODE_KEY, m); setModeState(m); };
  const [demo, setDemo] = useState<DemoPersona | null>(null);
  const evalCache = useRef(new Map<string, Eligibility>());
  const usedAttrs = useRef(new Map<string, string[]>());

  // Signed-in citizens: reuse what is already in their profile (including confirmed certificate values).
  useEffect(() => {
    if (user?.role !== "citizen" || loadedProfile.current) return;
    loadedProfile.current = true;
    api<{ attributes: Profile }>("/api/profile").then((p) => mergeAnswers(Object.fromEntries(Object.entries(p.attributes).map(([k, a]) => [k, { value: a.value, confidence: a.confidence, source: a.source }]))), () => {});
  }, [user]);

  useEffect(() => {
    api<{ items: SchemeCard[] }>(`/api/schemes?lang=${lang}&page_size=100`).then((r) => setSchemes(only ? r.items.filter((s) => s.scheme_id === only) : r.items), (e: Error) => setError(e.message));
  }, [lang, only]);

  const evaluate = useCallback(async () => {
    if (!schemes) return;
    setBusy(true); setError(null);
    try {
      const profile = toProfile(getAnswers()) as Record<string, unknown>;
      // A scheme's result depends only on the attributes its rules read (all listed in its trace), so a scheme is
      // re-evaluated only when one of those answers changed. Same results, far fewer requests per answer.
      const keyFor = (id: string, used: string[]) => `${id}|${lang}|${JSON.stringify(used.map((a) => [a, profile[a] ?? null]))}`;
      setEvals(await Promise.all(schemes.map(async (s) => {
        const used = usedAttrs.current.get(s.scheme_id);
        const hit = used && evalCache.current.get(keyFor(s.scheme_id, used));
        if (hit) return hit;
        const e = await api<Eligibility>("/api/eligibility/evaluate", { body: { scheme_id: s.scheme_id, profile, lang } });
        // Missing attributes count too: a rule left unevaluated may be absent from the trace, and answering it must re-evaluate.
        const u = [...new Set([...e.trace.map((x) => x.attribute), ...e.missing_attributes])].sort();
        usedAttrs.current.set(s.scheme_id, u);
        evalCache.current.set(keyFor(s.scheme_id, u), e);
        return e;
      })));
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }, [schemes, lang]);
  const answerKey = JSON.stringify(answers);
  useEffect(() => { evaluate(); }, [evaluate, answerKey]);

  // Next question: the attribute needed by the most undecided schemes; sensitive ones last; never one the person skipped.
  const pending = useMemo(() => {
    if (!evals) return [];
    const n = new Map<string, number>();
    // A scheme with a condition group that is unknown ONLY because the person skipped it can no longer reach
    // "meets the conditions", so its other questions are not needed and are not asked.
    const blockedBySkip = (e: Eligibility) => Object.entries(e.group_outcomes).some(([g, o]) => {
      if (o !== "U") return false;
      const unknown = e.trace.filter((x) => x.group_id === g && x.outcome === "U");
      return unknown.length > 0 && unknown.every((x) => skipped.includes(x.attribute));
    });
    evals.filter((e) => mode === "detailed" || (e.status === "U" && !blockedBySkip(e))).forEach((e) => {
      const need = new Set([...e.missing_attributes, ...e.trace.filter((x) => x.outcome === "U" && !x.missing).map((x) => x.attribute)]);
      need.forEach((a) => { if (!skipped.includes(a) && !asked.includes(a)) n.set(a, (n.get(a) ?? 0) + 1); });
    });
    return [...n.entries()].sort((a, b) => Number(!!defs?.[a[0]]?.sensitive) - Number(!!defs?.[b[0]]?.sensitive) || b[1] - a[1]).map(([a]) => a);
  }, [evals, skipped, asked, defs, mode]);

  const reviewing = cursor !== null;
  const current = reviewing ? asked[cursor!] : pending[0];
  const total = asked.length + (reviewing ? 0 : pending.length);
  const position = reviewing ? cursor! + 1 : asked.length + 1;

  const answer = (v: unknown) => {
    const attr = current!;
    setAnswer(attr, v, { source: "stated" }); // a direct answer is stated by the person (confidence 1)
    setSkipped((s) => s.filter((x) => x !== attr));
    setDir("fwd");
    if (reviewing) { const next = cursor! + 1; setCursor(next < asked.length ? next : null); }
    else setAsked((a) => (a.includes(attr) ? a : [...a, attr]));
  };
  const skip = () => {
    const attr = current!;
    setSkipped((s) => [...new Set([...s, attr])]);
    setDir("fwd");
    if (reviewing) { const next = cursor! + 1; setCursor(next < asked.length ? next : null); }
    else setAsked((a) => (a.includes(attr) ? a : [...a, attr]));
  };
  const back = () => { setDir("back"); setCursor(reviewing ? Math.max(0, cursor! - 1) : asked.length - 1); };
  const restart = () => { clearAnswers(); setEvals(null); setSkipped([]); setAsked([]); setCursor(null); setSavedToProfile(false); setDemo(null); evaluate(); };
  const startDemo = (p: DemoPersona) => { restart(); setMode("detailed"); setDir("fwd"); setDemo(p); window.scrollTo({ top: 0, behavior: scrollBehavior() }); };
  const finishDemo = () => {
    if (!demo) return;
    Object.entries(demo.answers).forEach(([k, v]) => { if (defs?.[k]) setAnswer(k, v, { source: "stated" }); });
    setAsked((a) => [...new Set([...a, ...Object.keys(demo.answers).filter((k) => defs?.[k])])]);
    setCursor(null); setDemo(null);
  };
  const saveProfile = async () => {
    setBusy(true);
    try {
      const vals = Object.fromEntries(Object.entries(getAnswers()).filter(([, a]) => a.source !== "certificate").map(([k, a]) => [k, a.value]));
      await api("/api/profile", { method: "PUT", body: { attributes: vals, lang } });
      setSavedToProfile(true); toast(t("answers_saved"));
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };

  const name = only ? schemes?.[0]?.name : null;
  const loading = !schemes || !defs || (!evals && busy);
  const done = !!evals && !current;
  const reviewingRef = reviewing;
  // Demo: answer the question on screen for the sample person, one step at a time, through the normal flow.
  useEffect(() => {
    if (!demo || loading || busy || !current || reviewingRef) return;
    const id = window.setTimeout(() => (current in demo.answers ? answer(demo.answers[current]) : skip()), DEMO_STEP_MS);
    return () => window.clearTimeout(id);
  }, [demo, current, loading, busy, reviewingRef]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (done && demo) setDemo(null); }, [done, demo]);
  // Which schemes still use the attribute on screen (helps people see why it is asked).
  const usedBy = useMemo(() => {
    if (!current || !evals || !schemes) return [];
    return evals.map((e, i) => ({ e, s: schemes[i] })).filter(({ e }) => e.trace.some((x) => x.attribute === current)).map(({ s }) => s.name);
  }, [current, evals, schemes]);
  useEffect(() => { if (done) window.scrollTo({ top: 0, behavior: scrollBehavior() }); }, [done]);
  const byStatus = (s: string) => (evals ?? []).map((e, i) => ({ e, s: schemes![i] })).filter((x) => statusOf(x.e) === s || (s === "U" && statusOf(x.e) === "none"));

  return (
    <div className="page read">
      <header className="check-head">
        <p className="eyebrow"><Icon name="shieldCheck" size={16} />{t("nav_check")}</p>
        <h1 className="mt-2">{only && name ? t("check_title_one", { x: name }) : t("check_title")}</h1>
        {!done && <p className="lead mt-2">{t("check_lead")}</p>}
      </header>
      {demo ? (
        <div className="demo-run" role="status">
          <span className="demo-dot" aria-hidden="true" />
          <p className="grow"><strong>{t("demo_running", { x: t(demo.label) })}</strong></p>
          <button className="btn btn-secondary btn-sm" onClick={() => setDemo(null)}>{t("demo_stop")}</button>
          <button className="btn btn-primary btn-sm" onClick={finishDemo}>{t("demo_finish")}</button>
        </div>
      ) : !done && asked.length === 0 && !loading && (
        <div className="check-setup">
          <fieldset className="mode-pick">
            <legend className="plabel">{t("mode_label")}</legend>
            <div className="mode-options">
              {(["detailed", "quick"] as Mode[]).map((m) => (
                <button key={m} type="button" className="mode-option" aria-pressed={mode === m} onClick={() => setMode(m)}>
                  <span className="mode-radio" aria-hidden="true" />
                  <span><strong>{t(m === "detailed" ? "mode_detailed" : "mode_quick")}</strong>
                    <span className="small muted">{t(m === "detailed" ? "mode_detailed_d" : "mode_quick_d")}</span></span>
                </button>
              ))}
            </div>
          </fieldset>
          <DemoPanel onStart={startDemo} />
        </div>
      )}
      <div aria-live="polite">
        <ErrorState message={error || defsError} onRetry={evaluate} />
        {loading && !error && <div className="qcard" aria-busy="true"><p className="loading-row" style={{ padding: 0 }}><span className="spinner" aria-hidden="true" />{t("checking")}</p><div className="skeleton sk-title mt-5" /><div className="choices"><div className="skeleton" style={{ height: 56 }} /><div className="skeleton" style={{ height: 56 }} /></div></div>}
        {!loading && current && defs?.[current] && (
          <QuestionCard key={`${current}-${position}`} def={defs[current]} initial={demo && current in demo.answers ? demo.answers[current] : answers[current]?.value} direction={dir}
            progress={{ i: position, n: Math.max(total, position) }} busy={busy}
            onAnswer={answer} onSkip={skip} onBack={asked.length > 0 && (cursor ?? 1) > 0 ? back : undefined}
            extra={usedBy.length > 0 && <p className="used-by"><Icon name="info" size={16} /><span>{t("q_used_by", { x: usedBy.join(", ") })}</span></p>} />
        )}
        {!loading && done && (
          <div className="stack-lg step-fwd">
            <ResultSummary title={byStatus("T").length > 0 ? t("result_title") : t("result_none")} sub={byStatus("T").length === 0 ? t("result_none_d") : t("advisory_T")} />
            {byStatus("T").length > 0 && <ul className="results reveal">{byStatus("T").map((x) => <SchemeRow key={x.s.scheme_id} s={x.s} e={x.e} defs={defs} />)}</ul>}
            {byStatus("U").length > 0 && (
              <section>
                <h2 className="group-head"><Icon name="question" size={18} />{t("group_U")}</h2>
                <ul className="results">{byStatus("U").map((x) => <SchemeRow key={x.s.scheme_id} s={x.s} e={x.e} defs={defs} />)}</ul>
                {skipped.length > 0 && <button className="btn btn-secondary mt-4" onClick={() => { setAsked((a) => a.filter((x) => !skipped.includes(x))); setSkipped([]); }}>{t("answer_more", { n: skipped.length })}</button>}
              </section>
            )}
            {byStatus("F").length > 0 && (
              <details className="disclose boxed">
                <summary>{t("group_F", { n: byStatus("F").length })}<Icon name="chevronDown" size={18} className="chev-d" /></summary>
                <div className="disclose-body"><ul className="results">{byStatus("F").map((x) => <SchemeRow key={x.s.scheme_id} s={x.s} e={x.e} defs={defs} />)}</ul></div>
              </details>
            )}
            <DemoPanel onStart={startDemo} />
            <div className="callout">
              <span className="callout-icon" aria-hidden="true"><Icon name={savedToProfile ? "check" : "lock"} size={20} /></span>
              {user?.role === "citizen"
                ? <><p className="grow small">{savedToProfile ? t("answers_saved") : t("on_device")}</p>
                    {!savedToProfile && <button className="btn btn-primary btn-sm" disabled={busy} onClick={saveProfile}>{t("save_answers")}</button>}</>
                : <><p className="grow small">{t("answers_local")}</p><Link className="btn btn-secondary btn-sm" to="/login" state={{ from: "/check" }}>{t("signin")}</Link></>}
            </div>
          </div>
        )}
      </div>

      {!loading && asked.length > 0 && (
        <details className="disclose boxed answers-review mt-6">
          <summary>{t("your_answers")} ({asked.length})<Icon name="chevronDown" size={18} className="chev-d" /></summary>
          <div className="disclose-body">
            <ul className="list">
              {asked.map((a, i) => (
                <li key={a}>
                  <button className="chev-row" onClick={() => { setDir("back"); setCursor(i); window.scrollTo({ top: 0, behavior: scrollBehavior() }); }} aria-label={`${t("change")}: ${defs?.[a]?.label ?? a}`}>
                    <span style={{ flex: 1 }}><span className="small muted" style={{ display: "block" }}>{defs?.[a]?.label ?? a}</span>
                      {answers[a] ? fmt(defs?.[a], answers[a].value) : <span className="muted">{skipped.includes(a) ? t("skipped") : t("not_answered")}</span>}</span>
                    <span className="small" style={{ color: "var(--brand)", fontWeight: 600 }}>{t("change")}</span><Icon name="chevronRight" size={18} className="chev" />
                  </button>
                </li>
              ))}
            </ul>
            <button className="btn btn-quiet btn-sm mt-3" onClick={restart}><Icon name="refresh" size={16} />{t("start_over")}</button>
          </div>
        </details>
      )}
    </div>
  );
}

function ResultSummary({ title, sub }: { title: string; sub: string }) {
  return <header><h2 className="h1">{title}</h2><p className="lead mt-2">{sub}</p></header>;
}

function DemoPanel({ onStart }: { onStart: (p: DemoPersona) => void }) {
  const { t } = useI18n();
  return (
    <section className="demo-panel" id="demo" aria-labelledby="demo-title">
      <div className="demo-panel-head">
        <span className="demo-badge"><Icon name="play" size={14} />{t("demo_title")}</span>
        <p className="small muted" id="demo-title">{t("demo_lead")}</p>
      </div>
      <div className="demo-people">
        {DEMO_PERSONAS.map((p) => (
          <button key={p.id} type="button" className="demo-person" onClick={() => onStart(p)}>
            <span className="prow-icon" aria-hidden="true"><Icon name={p.icon} size={18} /></span>
            <span className="grow">{t(p.label)}</span><Icon name="play" size={16} />
          </button>
        ))}
      </div>
    </section>
  );
}

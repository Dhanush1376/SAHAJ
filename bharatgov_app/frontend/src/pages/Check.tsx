import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ErrorState, SchemeRow, statusOf, useAttributes, useFormat } from "../components/citizen";
import { Icon } from "../components/Icon";
import { useToast } from "../components/overlay";
import { QuestionCard } from "../components/QuestionCard";
import { api } from "../lib/api";
import { clearAnswers, getAnswers, mergeAnswers, scrollBehavior, setAnswer, toProfile, useAnswers } from "../lib/answers";
import { useUser } from "../lib/hooks";
import { useI18n } from "../lib/i18n";
import type { Eligibility, Profile, SchemeCard } from "../lib/types";

/**
 * Guided eligibility check: ONE question at a time, and only questions the approved rules still need.
 * After every answer all target schemes are re-evaluated by the deterministic engine; a scheme that is decided
 * (T or F) stops generating questions (Proposition 1 guarantees new facts cannot undo that decision).
 */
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
      const profile = toProfile(getAnswers());
      setEvals(await Promise.all(schemes.map((s) => api<Eligibility>("/api/eligibility/evaluate", { body: { scheme_id: s.scheme_id, profile, lang } }))));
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
    evals.filter((e) => e.status === "U" && !blockedBySkip(e)).forEach((e) => {
      const need = new Set([...e.missing_attributes, ...e.trace.filter((x) => x.outcome === "U" && !x.missing).map((x) => x.attribute)]);
      need.forEach((a) => { if (!skipped.includes(a) && !asked.includes(a)) n.set(a, (n.get(a) ?? 0) + 1); });
    });
    return [...n.entries()].sort((a, b) => Number(!!defs?.[a[0]]?.sensitive) - Number(!!defs?.[b[0]]?.sensitive) || b[1] - a[1]).map(([a]) => a);
  }, [evals, skipped, asked, defs]);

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
  const restart = () => { clearAnswers(); setSkipped([]); setAsked([]); setCursor(null); setSavedToProfile(false); };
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
  useEffect(() => { if (done) window.scrollTo({ top: 0, behavior: scrollBehavior() }); }, [done]);
  const byStatus = (s: string) => (evals ?? []).map((e, i) => ({ e, s: schemes![i] })).filter((x) => statusOf(x.e) === s || (s === "U" && statusOf(x.e) === "none"));

  return (
    <div className="page read">
      <h1>{only && name ? t("check_title_one", { x: name }) : t("check_title")}</h1>
      {!done && <p className="lead mt-2">{t("check_lead")}</p>}
      <div className="mt-5" aria-live="polite">
        <ErrorState message={error || defsError} onRetry={evaluate} />
        {loading && !error && <p className="loading-row"><span className="spinner" aria-hidden="true" />{t("checking")}</p>}
        {!loading && current && defs?.[current] && (
          <QuestionCard key={`${current}-${position}`} def={defs[current]} initial={answers[current]?.value} direction={dir}
            progress={{ i: position, n: Math.max(total, position) }} busy={busy}
            onAnswer={answer} onSkip={skip} onBack={asked.length > 0 && (cursor ?? 1) > 0 ? back : undefined} />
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
              <details className="disclose">
                <summary>{t("group_F", { n: byStatus("F").length })}<Icon name="chevronDown" size={18} className="chev-d" /></summary>
                <div className="disclose-body"><ul className="results">{byStatus("F").map((x) => <SchemeRow key={x.s.scheme_id} s={x.s} e={x.e} defs={defs} />)}</ul></div>
              </details>
            )}
            <div className="soft">
              {user?.role === "citizen"
                ? <div className="row-between"><span className="small">{savedToProfile ? t("answers_saved") : t("on_device")}</span>
                    {!savedToProfile && <button className="btn btn-primary btn-sm" disabled={busy} onClick={saveProfile}>{t("save_answers")}</button>}</div>
                : <div className="row-between"><span className="small">{t("answers_local")}</span><Link className="btn btn-secondary btn-sm" to="/login" state={{ from: "/check" }}>{t("signin")}</Link></div>}
            </div>
          </div>
        )}
      </div>

      {!loading && asked.length > 0 && (
        <details className="disclose answers-review mt-6">
          <summary>{t("your_answers")} ({asked.length})<Icon name="chevronDown" size={18} className="chev-d" /></summary>
          <div className="disclose-body">
            <ul className="list">
              {asked.map((a, i) => (
                <li key={a}>
                  <button className="chev-row" onClick={() => { setDir("back"); setCursor(i); window.scrollTo({ top: 0, behavior: scrollBehavior() }); }} aria-label={`${t("change")}: ${defs?.[a]?.label ?? a}`}>
                    <span style={{ flex: 1 }}><span className="small muted" style={{ display: "block" }}>{defs?.[a]?.label ?? a}</span>
                      {answers[a] ? fmt(defs?.[a], answers[a].value) : <span className="muted">{skipped.includes(a) ? t("skipped") : t("not_answered")}</span>}</span>
                    <span className="small" style={{ color: "var(--brand)" }}>{t("change")}</span><Icon name="chevronRight" size={18} className="chev" />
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
  return <header><h2 style={{ fontSize: "var(--fs-xl)" }}>{title}</h2><p className="muted mt-2">{sub}</p></header>;
}

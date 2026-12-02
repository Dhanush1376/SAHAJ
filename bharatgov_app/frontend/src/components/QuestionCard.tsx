import { useEffect, useRef, useState } from "react";
import { useI18n, type StrKey } from "../lib/i18n";
import type { AttributeDef } from "../lib/types";
import { Icon } from "./Icon";

/**
 * One question, full attention. Choices (enum / yes-no) advance on tap; numbers and text use Continue.
 * Empty answers are never sent: "Skip" leaves the attribute unknown, which the engine reports as insufficient.
 */
export function QuestionCard({ def, initial, onAnswer, onSkip, onBack, progress, compact, direction = "fwd", busy, extra }: {
  def: AttributeDef; initial?: unknown; onAnswer: (v: unknown) => void; onSkip?: () => void; onBack?: () => void;
  progress?: { i: number; n: number }; compact?: boolean; direction?: "fwd" | "back"; busy?: boolean; extra?: React.ReactNode;
}) {
  const { t, opt } = useI18n();
  const [val, setVal] = useState<unknown>(initial ?? null);
  const [text, setText] = useState(initial === null || initial === undefined ? "" : String(initial));
  const [why, setWhy] = useState(false);
  const pending = useRef<number | null>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const qid = `q-${def.name}`;
  useEffect(() => { headingRef.current?.focus({ preventScroll: true }); return () => { if (pending.current) clearTimeout(pending.current); }; }, []);

  const choose = (v: unknown) => {
    setVal(v);
    if (pending.current) clearTimeout(pending.current);
    pending.current = window.setTimeout(() => onAnswer(v), 220); // let the selection register visually first
  };
  const numeric = def.type === "integer" || def.type === "number";
  const num = text.trim() === "" ? null : Number(text.replace(/,/g, ""));
  const numOk = num !== null && Number.isFinite(num) && num >= 0 && (def.type !== "integer" || Number.isInteger(num));
  const submitTyped = () => { if (numeric ? numOk : text.trim()) onAnswer(numeric ? num : text.trim()); };
  const options: { v: unknown; label: string }[] = def.type === "boolean"
    ? [{ v: true, label: t("yes") }, { v: false, label: t("no") }]
    : (def.options ?? []).map((o) => ({ v: o, label: opt(o) }));
  const unitKey = def.unit ? (`unit_${def.unit}` as StrKey) : null;
  const longList = options.length > 10; // e.g. states: a dropdown is easier than 30+ buttons

  return (
    <section className={`qcard${compact ? " compact" : ""} ${direction === "back" ? "step-back" : "step-fwd"}`} aria-labelledby={qid}>
      {progress && (
        <div className="progress-line">
          <span>{t("q_of", progress)}</span>
          <span className="progress-bar" aria-hidden="true"><span style={{ width: `${Math.min(100, (progress.i / Math.max(progress.n, 1)) * 100)}%` }} /></span>
        </div>
      )}
      <h2 className="q" id={qid} ref={headingRef} tabIndex={-1}>{def.question}</h2>
      {def.sensitive && <div className="note mt-3"><Icon name="lock" size={18} /><div>{t("why_ask_sensitive")}</div></div>}

      {longList ? (
        <div className="unit-row">
          <label htmlFor={`${qid}-sel`} className="sr-only">{def.label}</label>
          <select id={`${qid}-sel`} className="big-input" value={val == null ? "" : String(val)} onChange={(e) => setVal(e.target.value || null)}>
            <option value="">—</option>
            {options.map((o) => <option key={String(o.v)} value={String(o.v)}>{o.label}</option>)}
          </select>
        </div>
      ) : options.length > 0 && def.type !== "integer" && def.type !== "number" ? (
        <div className="choices" role="radiogroup" aria-labelledby={qid}>
          {options.map((o) => (
            <button key={String(o.v)} type="button" role="radio" aria-checked={val === o.v} className="choice" disabled={busy} onClick={() => choose(o.v)}>
              <span className="radio" aria-hidden="true" />{o.label}
            </button>
          ))}
        </div>
      ) : (
        <form onSubmit={(e) => { e.preventDefault(); submitTyped(); }}>
          <div className="unit-row">
            <label htmlFor={`${qid}-in`} className="sr-only">{def.label}</label>
            <input id={`${qid}-in`} className="big-input" value={text} onChange={(e) => setText(e.target.value)} autoComplete="off"
              inputMode={numeric ? "numeric" : "text"} placeholder={numeric ? t("enter_number") : ""} aria-describedby={unitKey ? `${qid}-unit` : undefined} />
            {unitKey && <span id={`${qid}-unit`} className="muted">{t(unitKey)}</span>}
          </div>
          {numeric && text.trim() !== "" && !numOk && <p className="hint warn-text mt-2" role="alert">{t("enter_number")}</p>}
        </form>
      )}

      <div className="q-actions sticky">
        {onBack && <button type="button" className="btn btn-quiet" onClick={onBack}><Icon name="arrowLeft" size={18} />{t("back")}</button>}
        <span className="spacer" />
        {onSkip && <button type="button" className="btn btn-quiet" onClick={onSkip} disabled={busy}>{t("skip_q")}</button>}
        {longList && (
          <button type="button" className="btn btn-primary" onClick={() => val != null && onAnswer(val)} disabled={busy || val == null}>
            {busy && <span className="spinner" aria-hidden="true" />}{t("continue")}
          </button>
        )}
        {(numeric || options.length === 0) && (
          <button type="button" className="btn btn-primary" onClick={submitTyped} disabled={busy || (numeric ? !numOk : !text.trim())}>
            {busy && <span className="spinner" aria-hidden="true" />}{t("continue")}
          </button>
        )}
      </div>

      {!def.sensitive && (
        <div className="why-ask">
          <button type="button" className="btn-link small" aria-expanded={why} onClick={() => setWhy(!why)}>{t("why_ask")}</button>
          {why && <p className="hint mt-2">{t("why_ask_general")}</p>}
        </div>
      )}
      {extra}
    </section>
  );
}

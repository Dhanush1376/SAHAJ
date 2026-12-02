import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AssessmentView, DISCLAIMER } from "../components/AssessmentView";
import { CriteriaList, StatusPill } from "../components/citizen";
import { QuestionCard } from "../components/QuestionCard";
import { SourceLink } from "../components/ui";
import { ConfirmSheet } from "../components/overlay";
import { I18nProvider, useI18n } from "../lib/i18n";
import type { Assessment } from "../lib/types";
import { elig } from "./fixtures";

const wrap = (ui: React.ReactNode) => render(<I18nProvider>{ui}</I18nProvider>);

describe("StatusPill", () => {
  it("uses human words plus an icon for each value, never colour alone", () => {
    wrap(<><StatusPill status="T" /><StatusPill status="F" /><StatusPill status="U" /></>);
    expect(screen.getByText("You meet the listed conditions")).toBeInTheDocument();
    expect(screen.getByText("You don't meet one of the listed conditions")).toBeInTheDocument();
    expect(screen.getByText("We need a little more information")).toBeInTheDocument();
    expect(document.querySelectorAll(".status .dot svg")).toHaveLength(3);
  });
  it("is localised", () => {
    localStorage.setItem("bg.lang", "pa");
    wrap(<StatusPill status="U" />);
    expect(screen.getByText("ਸਾਨੂੰ ਥੋੜ੍ਹੀ ਹੋਰ ਜਾਣਕਾਰੀ ਚਾਹੀਦੀ ਹੈ")).toBeInTheDocument();
  });
});

describe("CriteriaList", () => {
  it("says a missing fact is unknown (never guessed) and shows the person's own answer", () => {
    wrap(<CriteriaList e={elig("U")} defs={null} />);
    expect(screen.getByText("We don't know this yet")).toBeInTheDocument();
    expect(screen.getByText("You meet this condition")).toBeInTheDocument();
    expect(screen.getByText("Your answer: Punjab")).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/C2-en|R1|0\.85|γ/); // no ids or thresholds in the citizen view
  });
  it("asks to confirm a value whose confidence is below the threshold", () => {
    const e = elig("U");
    e.trace[0] = { ...e.trace[0], confidence: 0.6, outcome: "U" };
    e.group_outcomes = { G1: "U", G2: "T" };
    e.trace[1] = { ...e.trace[1], outcome: "T", missing: false, value_used: 150000 };
    wrap(<CriteriaList e={e} defs={null} />);
    expect(screen.getByText("We still need to confirm this")).toBeInTheDocument();
  });
  it("explains when no approved rules exist", () => {
    wrap(<CriteriaList e={elig("U", { no_approved_rules: true, trace: [] })} defs={null} />);
    expect(screen.getByText(/can't check it/)).toBeInTheDocument();
  });
});

describe("QuestionCard", () => {
  const yesNo = { name: "receives_govt_pension", type: "boolean" as const, label: "Pension", question: "Do you already receive any government pension?", options: null, sensitive: false };
  it("advances on a single tap for choice questions", async () => {
    const onAnswer = vi.fn();
    wrap(<QuestionCard def={yesNo} onAnswer={onAnswer} onSkip={() => {}} progress={{ i: 2, n: 5 }} />);
    expect(screen.getByText("2 of 5")).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("radio", { name: "No" }));
    await vi.waitFor(() => expect(onAnswer).toHaveBeenCalledWith(false));
  });
  it("validates numbers and explains why sensitive questions are asked", async () => {
    const onAnswer = vi.fn();
    const user = userEvent.setup();
    wrap(<QuestionCard def={{ name: "age", type: "integer", label: "Age", question: "How old are you?", options: null, sensitive: true, unit: "years" }} onAnswer={onAnswer} onSkip={() => {}} />);
    expect(screen.getByText(/This answer is optional/)).toBeInTheDocument();
    const btn = screen.getByRole("button", { name: "Continue" });
    expect(btn).toBeDisabled();
    await user.type(screen.getByLabelText("Age"), "6.5");
    expect(btn).toBeDisabled();
    await user.clear(screen.getByLabelText("Age"));
    await user.type(screen.getByLabelText("Age"), "67");
    await user.click(btn);
    expect(onAnswer).toHaveBeenCalledWith(67);
  });
});

describe("AssessmentView (reviewer)", () => {
  const a: Assessment = {
    doc_type: "income_certificate", risk: 0.2, theta: 0.4, critical_triggered: ["rule_violation"], route_to_review: true, risk_band: "review_recommended",
    disclaimer: DISCLAIMER, rule_checks: [{ rule_id: "R3", attribute: "annual_income", operator: "lte", outcome: "F", value_used: 240000, comparison_value: 200000 }],
    signals: {
      rule_violation: { value: 1, applicable: true, family: "consistency", detail: [], weight: 0.2, contribution: 1 },
      visual_compression_inconsistency: { value: 0, applicable: false, family: "visual", detail: [], weight: 0.05, contribution: 0 },
    },
  };
  it("always shows the verbatim disclaimer and never a fraud verdict", () => {
    wrap(<AssessmentView a={a} />);
    expect(screen.getByText(DISCLAIMER)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/fraudulent|forged|fake/i);
    expect(screen.getByText("Sent for human review")).toBeInTheDocument();
  });
  it("shows non-applicable signals as n/a", () => {
    wrap(<AssessmentView a={a} />);
    const row = screen.getByText(/Compression inconsistency/).closest("tr")!;
    expect(within(row).getByText("n/a")).toBeInTheDocument();
  });
});

describe("SourceLink", () => {
  it("renders synthetic sources as labelled text, not a dead link", () => {
    render(<SourceLink url="synthetic://demo">Guide</SourceLink>);
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.getByText("(synthetic source)")).toBeInTheDocument();
  });
  it("opens real sources safely", () => {
    render(<SourceLink url="https://example.gov.in/a.pdf">Guide</SourceLink>);
    expect(screen.getByRole("link")).toHaveAttribute("rel", "noopener noreferrer");
  });
});

describe("wording helpers", () => {
  function Plural({ n }: { n: number }) { const { t } = useI18n(); return <p>{t("continue_d", { n })}</p>; }
  it("uses the right English plural instead of (s)", () => {
    wrap(<><Plural n={1} /><Plural n={3} /></>);
    expect(screen.getByText("You've answered 1 question on this device.")).toBeInTheDocument();
    expect(screen.getByText("You've answered 3 questions on this device.")).toBeInTheDocument();
  });
});

describe("ConfirmSheet", () => {
  it("puts focus on Cancel first so a destructive action is never one keypress away", () => {
    wrap(<ConfirmSheet open title="Delete this?" body="Gone for good." confirmLabel="Delete" cancelLabel="Cancel" onConfirm={() => {}} onClose={() => {}} />);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(document.activeElement).toBe(screen.getByText("Cancel", { selector: "button" }));
  });
});

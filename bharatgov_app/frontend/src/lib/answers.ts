import { useSyncExternalStore } from "react";
import { onAuthChange } from "./api";

/**
 * Citizen answers kept on this device (sessionStorage: cleared when the tab closes).
 * Signed-in citizens can additionally save them to their server profile. Nothing here is ever guessed:
 * an attribute is either answered by the person (or confirmed from a certificate) or absent.
 */
export interface Answer { value: unknown; confidence?: number; source?: string }
export type Answers = Record<string, Answer>;

const A_KEY = "sahaj.answers";
const S_KEY = "sahaj.session";
const H_KEY = "sahaj.history";

const read = <T,>(k: string, fallback: T): T => { try { return JSON.parse(sessionStorage.getItem(k) || "null") ?? fallback; } catch { return fallback; } };
let answers: Answers = read<Answers>(A_KEY, {});
const subs = new Set<() => void>();
const emit = () => subs.forEach((f) => f());
const persist = () => { sessionStorage.setItem(A_KEY, JSON.stringify(answers)); emit(); };

export const getAnswers = () => answers;
export function setAnswer(name: string, value: unknown, extra: Omit<Answer, "value"> = {}) {
  if (value === null || value === undefined || value === "") { removeAnswer(name); return; }
  answers = { ...answers, [name]: { value, ...extra } };
  persist();
}
export function mergeAnswers(incoming: Answers, overwrite = false) {
  const next = { ...answers };
  let changed = false;
  for (const [k, a] of Object.entries(incoming)) {
    if (a?.value === null || a?.value === undefined || a?.value === "") continue;
    if (overwrite || next[k] === undefined) { next[k] = a; changed = true; }
  }
  if (changed) { answers = next; persist(); }
}
export function removeAnswer(name: string) {
  if (!(name in answers)) return;
  const { [name]: _gone, ...rest } = answers; // eslint-disable-line @typescript-eslint/no-unused-vars
  answers = rest;
  persist();
}
export function clearAnswers() { answers = {}; sessionStorage.removeItem(H_KEY); sessionStorage.removeItem(S_KEY); persist(); }

export function useAnswers(): Answers {
  return useSyncExternalStore((cb) => { subs.add(cb); return () => { subs.delete(cb); }; }, getAnswers, getAnswers);
}

/** Profile payload for /api/eligibility/evaluate: confidence is passed through so low-confidence values stay "insufficient". */
export const toProfile = (a: Answers) =>
  Object.fromEntries(Object.entries(a).map(([k, v]) => [k, v.confidence !== undefined ? { value: v.value, confidence: v.confidence } : v.value]));

/** Server-side conversation session for search + follow-up (bound to whoever was signed in when it started). */
export const getSessionId = (): string | null => sessionStorage.getItem(S_KEY);
export const setSessionId = (id: string | null) => (id ? sessionStorage.setItem(S_KEY, id) : sessionStorage.removeItem(S_KEY));
onAuthChange(() => setSessionId(null));

/** Recent searches on this device only. */
export const getHistory = (): string[] => read<string[]>(H_KEY, []);
export function pushHistory(q: string) {
  const h = [q, ...getHistory().filter((x) => x !== q)].slice(0, 6);
  sessionStorage.setItem(H_KEY, JSON.stringify(h));
}
export const clearHistory = () => sessionStorage.removeItem(H_KEY);

/** "I have this document ready" ticks, per scheme. */
export const getReady = (schemeId: string): string[] => read<string[]>(`sahaj.ready.${schemeId}`, []);
export const setReady = (schemeId: string, docs: string[]) => sessionStorage.setItem(`sahaj.ready.${schemeId}`, JSON.stringify(docs));

/** Onboarding seen flag is not personal data, so it survives in localStorage. */
export const onboardingSeen = () => localStorage.getItem("sahaj.onboarded") === "1";
export const markOnboardingSeen = (v = true) => (v ? localStorage.setItem("sahaj.onboarded", "1") : localStorage.removeItem("sahaj.onboarded"));

/** "smooth" unless the person asked the system to reduce motion. */
export const scrollBehavior = (): ScrollBehavior =>
  typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";

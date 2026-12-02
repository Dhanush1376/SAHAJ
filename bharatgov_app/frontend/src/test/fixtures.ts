import type { Eligibility, SearchResponse } from "../lib/types";

export const elig = (status: "T" | "F" | "U", extra: Partial<Eligibility> = {}): Eligibility => ({
  scheme_id: "DEMO-PB-OAP-01", status, status_label: "x", gamma: 0.85, advisory_notice: "Advisory only.", no_approved_rules: false,
  group_outcomes: { G1: "T", G2: status === "U" ? "U" : status }, rule_versions: { R1: 1, R2: 1 },
  missing_attributes: status === "U" ? ["annual_income"] : [], missing_labels: status === "U" ? ["Annual family income (₹)"] : [],
  questions: status === "U" ? [{ attribute: "annual_income", label: "Annual family income (₹)", question: "What is your family's total annual income?", type: "number", options: null, sensitive: false }] : [],
  trace: [
    { rule_id: "R1", group_id: "G1", attribute: "state", operator: "eq", comparison_value: "Punjab", value_used: "Punjab", confidence: 0.9, outcome: "T", missing: false, clause_id: "C2-en", source_url: "synthetic://x", rule_version: 1, description: { en: "Resides in Punjab" } },
    { rule_id: "R2", group_id: "G2", attribute: "annual_income", operator: "lte", comparison_value: 200000, value_used: status === "U" ? null : 180000, confidence: status === "U" ? null : 1, outcome: status === "U" ? "U" : status, missing: status === "U", clause_id: "C2-en", source_url: "synthetic://x", rule_version: 1, description: { en: "Annual income at most ₹2,00,000" } },
  ],
  ...extra,
});

export const searchResponse = (): SearchResponse => ({
  session_id: "s1",
  understanding: { text: "pension", normalised: "pension", language: "en", script: "Latin", romanised: false, intent: "find_schemes", attributes: { state: { value: "Punjab", confidence: 0.9 } }, notes: [] },
  profile: {}, profile_change: { change_type: "extension", changed: ["state"], previous: {} },
  retrieval: { normalised_query: "pension", params: { k: 24, m: 3, B: 900, phi: { state: "Punjab" } }, index: "dev-exact-cosine", encoder: "hashing-dev-384", raw_hits: 24, evidence: [] },
  ranking: { mode: "untrained", model: null, notice: "Ranking model not trained: ordered by evidence relevance." },
  results: [{
    scheme: { scheme_id: "DEMO-PB-OAP-01", name: "Demo Punjab Old-Age Pension", description: "d", level: "state", department: "x", states: ["Punjab"], category: "social_security", benefit_type: "pension", benefit: "₹1,500 per month (synthetic figure).", last_verified: "2026-11-10", synthetic: true, synthetic_label: "Synthetic demonstration data — not an official government scheme.", official_source_url: "synthetic://x" },
    eligibility: elig("U"), ranking: { score: 0.4, why: [], features: { x_sim: 0.4 }, shap: null, base_value: null },
    evidence: [{ clause_id: "C1-en", scheme_id: "DEMO-PB-OAP-01", text: "An eligible senior citizen receives a pension.", language: "en", kind: "benefit", source_title: "Synthetic guideline", source_url: "synthetic://x", similarity: 0.46, tokens: 12 }],
  }],
  answer: {
    language: "en", provider: "extractive (no LLM; verbatim clause text)", nli_model: "lexical-proxy (not NLI)", eta: 0.5, citation_faithfulness: 0.5,
    dropped: [{ text: "Everyone gets money", reason: "not entailed" }], regenerated: 0,
    sentences: [{ text: "An eligible senior citizen receives a pension.", kind: "fact", citations: ["C1-en"], scheme_id: "DEMO-PB-OAP-01", ok: true, nli_max: 0.9, reason: null }],
    cited_sources: [{ clause_id: "C1-en", scheme_id: "DEMO-PB-OAP-01", source_title: "Synthetic guideline", source_url: "synthetic://x", section: "1. Pension amount" }],
  },
  questions: [{ attribute: "annual_income", label: "Annual family income (₹)", question: "What is your family's total annual income?", type: "number", options: null, sensitive: false, resolves_schemes: 3 }],
});

/** Route-table fetch mock: [method, path-prefix] -> body (or function of request body). */
export function mockFetch(routes: Record<string, unknown | ((body: unknown) => unknown)>) {
  const calls: { method: string; url: string; body: unknown }[] = [];
  const fn = vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = typeof init?.body === "string" ? JSON.parse(init.body) : init?.body;
    calls.push({ method, url, body });
    const key = Object.keys(routes).find((k) => { const [m, p] = k.split(" "); return m === method && url.startsWith(p); });
    if (!key) return new Response(JSON.stringify({ detail: "not mocked" }), { status: 404 });
    const v = routes[key];
    const out = typeof v === "function" ? (v as (b: unknown) => unknown)(body) : v;
    if (out instanceof Response) return out;
    return new Response(JSON.stringify(out), { status: 200, headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", fn);
  return calls;
}

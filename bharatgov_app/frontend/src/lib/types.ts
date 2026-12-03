export type Lang = "en" | "hi" | "pa" | "te";
export type Kleene = "T" | "F" | "U";
export type Role = "citizen" | "reviewer" | "admin";

export interface User { user_id: string; username: string; role: Role; display_name?: string | null }
export interface TokenPair { access_token: string; refresh_token: string; expires_in: number; user: User }

export interface AttrValue { value: unknown; confidence: number; source?: string; updated_at?: string; document_id?: string }
export type Profile = Record<string, AttrValue>;

export interface AttributeDef {
  name: string; type: "integer" | "number" | "enum" | "boolean" | "text"; label: string; question: string;
  options: string[] | null; sensitive: boolean; unit?: string | null;
}

export interface SchemeCard {
  scheme_id: string; name: string; description: string; level: string; department: string; states: string[];
  category: string; benefit_type: string; benefit: string; last_verified: string | null; synthetic: boolean;
  synthetic_label?: string; official_source_url: string;
}
export interface Criterion {
  rule_id: string; group_id: string; attribute: string; attribute_label: string; operator: string; value: unknown;
  text: string; clause_id: string; source_url: string; version: number;
}
export interface RequiredDoc { doc_type: string; name: string; mandatory: boolean; certifies: string[]; clause_id?: string }
export interface SchemeDetail extends SchemeCard {
  alt_names: string[]; status: string; version: number; application_url: string | null;
  source_documents: { title: string; url: string; version: number }[]; source_published: string | null; notes: string | null;
  application_process: string[]; required_documents: RequiredDoc[]; criteria: Criterion[]; rule_count_pending_review: number;
}
export interface Clause { clause_id: string; scheme_id: string; text: string; language: Lang; kind: string; source_title: string; source_url: string; source_section?: string }

export interface TraceEntry {
  rule_id: string; group_id: string; attribute: string; operator: string; comparison_value: unknown; value_used: unknown;
  confidence: number | null; outcome: Kleene; missing: boolean; clause_id: string; source_url: string; rule_version: number;
  description: Partial<Record<Lang, string>>;
}
export interface Question { attribute: string; label?: string; question: string; type: AttributeDef["type"]; options: string[] | null; sensitive: boolean; resolves_schemes?: number }
export interface Eligibility {
  scheme_id: string; status: Kleene; status_label: string; trace: TraceEntry[]; group_outcomes: Record<string, Kleene>;
  missing_attributes: string[]; missing_labels?: string[]; questions?: Question[]; rule_versions: Record<string, number>;
  gamma: number; advisory_notice: string; no_approved_rules: boolean; evaluation_id?: string;
}
export interface Evidence {
  clause_id: string; scheme_id: string; text: string; language: Lang; kind: string; source_title: string; source_url: string;
  source_section?: string; source_version?: number; verified_at?: string | null; similarity: number; tokens: number;
}
export interface Why { feature: string; phi: number; direction: "up" | "down"; text: string; value: Record<string, number> }
export interface RankingInfo { score: number; why: Why[]; features: Record<string, number>; shap: Record<string, number> | null; base_value: number | null }
export interface SearchResult { scheme: SchemeCard; eligibility: Eligibility; ranking: RankingInfo; evidence: Evidence[] }
export interface Sentence { text: string; kind: "fact" | "eligibility" | "notice"; citations: string[]; scheme_id: string | null; ok: boolean | null; nli_max: number | null; reason: string | null }
export interface Answer {
  language: Lang; provider: string; nli_model: string; eta: number; citation_faithfulness: number | null;
  dropped: { text: string; reason: string }[]; regenerated: number; sentences: Sentence[];
  cited_sources: { clause_id: string; scheme_id: string; source_title: string; source_url: string; section?: string }[];
}
export interface ProfileChange { change_type: "extension" | "correction" | "none"; changed: string[]; previous: Record<string, unknown> }
export interface SearchResponse {
  session_id: string;
  understanding: { text: string; normalised: string; language: Lang; script: string; romanised: boolean; intent: string; attributes: Profile; notes: string[] };
  profile: Profile; profile_change: ProfileChange;
  retrieval: { normalised_query: string; params: { k: number; m: number; B: number; phi: Record<string, unknown> }; index: string; encoder: string; raw_hits: number; evidence: Evidence[] };
  ranking: { mode: "trained" | "untrained"; model: { model_id: string; synthetic_labels: boolean; label_sources: string[]; trained_at: string; objective: string } | null; notice: string };
  results: SearchResult[]; answer: Answer | null; questions: Question[];
}
export interface FollowUpResponse {
  session_id: string; profile: Profile; profile_change: ProfileChange; eligibility: Eligibility[];
  stability: { scheme_id: string; before: Kleene | null; after: Kleene }[];
}

export interface Signal { value: number; applicable: boolean; family: string; detail: unknown; weight: number; contribution: number }
export interface Assessment {
  assessment_id?: string; doc_type: string; signals: Record<string, Signal>; risk: number; theta: number;
  critical_triggered: string[]; route_to_review: boolean; risk_band: string; disclaimer: string;
  rule_checks: { rule_id: string; attribute: string; operator: string; outcome: Kleene; value_used?: unknown; comparison_value?: unknown }[];
  certified_attributes?: Record<string, unknown>; corrections?: { field: string; from: unknown; to: unknown }[];
}
export interface ExtractedField {
  field: string; raw: string; value: unknown; confidence: number; pattern_ok: boolean; ocr_geo_mean: number;
  attribute: string | null; edited?: boolean;
}
export interface DocumentRec {
  document_id: string; scheme_id: string; mime: string; size: number; filename: string; status: string; doc_type?: string;
  ocr_engine?: string; ocr_path?: string; created_at: string; expires_at: string; consent: { given: boolean; version: string; ts: string };
  latest_assessment?: string;
}
export interface ReviewItem {
  review_id: string; document_id: string; scheme_id: string; assessment_id: string; risk: number; critical: string[];
  status: string; assigned_to: string | null; created_at: string; outcome: string | null; notes?: { by: string; ts: string; text: string }[];
}
export interface AuditEntry {
  audit_id: string; seq: number; ts: string; event_type: string; action: string; session_id: string | null; user_id: string | null;
  scheme_id: string | null; document_id: string | null; rule_versions: Record<string, number>; model_versions: Record<string, string>;
  metadata: Record<string, unknown>; prev_hash: string; hash: string;
}

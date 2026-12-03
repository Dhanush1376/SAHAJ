"""Shared, versioned domain objects (Sec. III-IV of the paper).

The *same* Rule objects are read by the eligibility engine (Alg. 2) and by the
document validator (Alg. 4) - there is no second rule system.
"""
from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SCHEMA_VERSION = "1.0"
SYNTHETIC_LABEL = "Synthetic demonstration data — not an official government scheme."


class Language(str, Enum):
    en = "en"
    hi = "hi"
    pa = "pa"
    te = "te"


class Script(str, Enum):
    latin = "Latin"
    devanagari = "Devanagari"
    gurmukhi = "Gurmukhi"
    telugu = "Telugu"
    mixed = "Mixed"
    unknown = "Unknown"


class Operator(str, Enum):
    gt = "gt"
    gte = "gte"
    lt = "lt"
    lte = "lte"
    eq = "eq"
    neq = "neq"
    in_ = "in"
    not_in = "not_in"
    is_true = "is_true"
    is_false = "is_false"
    between = "between"  # inclusive [lo, hi]


class RuleStatus(str, Enum):
    proposed = "proposed"      # machine/LLM-drafted, NOT authoritative
    approved = "approved"      # expert-reviewed, published
    rejected = "rejected"
    superseded = "superseded"


class AttributeType(str, Enum):
    integer = "integer"
    number = "number"
    string = "string"
    enum = "enum"
    boolean = "boolean"
    date = "date"


class AttributeDef(BaseModel):
    name: str
    type: AttributeType
    label: dict[str, str]
    question: dict[str, str]
    enum_values: list[str] | None = None
    sensitive: bool = False  # only requested where a published rule needs it
    unit: str | None = None


class Rule(BaseModel):
    """r_j = (alpha_j, omega_j, v_j, kappa_j, u_j) plus group, version, status."""
    model_config = ConfigDict(use_enum_values=True)

    rule_id: str
    scheme_id: str
    attribute: str
    operator: str  # a built-in Operator or one added via eligibility.register_operator
    value: Any = None
    group_id: str
    clause_id: str
    source_url: str
    version: int = 1
    confidence_threshold: float | None = None  # per-rule gamma override
    status: RuleStatus = RuleStatus.proposed
    description: dict[str, str] = Field(default_factory=dict)
    document_field: bool = False   # attribute can be certified by a document
    epsilon: float | None = None   # per-attribute tolerance for Eq. 17
    proposed_by: str | None = None
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = None

    @field_validator("operator", mode="before")
    @classmethod
    def _known_operator(cls, v):
        from app.core.eligibility import OPERATORS  # registry is the source of truth (extensible)
        v = v.value if isinstance(v, Enum) else str(v)
        if v not in OPERATORS:
            raise ValueError(f"unknown operator {v!r}")
        return v


class Clause(BaseModel):
    clause_id: str
    scheme_id: str
    text: str
    normalized_text: str | None = None
    language: Language
    kind: Literal["eligibility", "benefit", "application", "documents", "general"] = "general"
    source_title: str
    source_url: str
    source_section: str | None = None
    source_page: int | None = None
    source_published: date | None = None
    source_version: int = 1
    verified_at: date | None = None
    token_count: int | None = None
    embedding: list[float] | None = None
    # denormalised metadata for Atlas pre-filtering
    state: list[str] = Field(default_factory=list)
    level: Literal["central", "state"] = "central"
    category: str | None = None
    status: Literal["active", "closed", "draft"] = "active"


class RequiredDocument(BaseModel):
    doc_type: str
    name: dict[str, str]
    mandatory: bool = True
    certifies: list[str] = Field(default_factory=list)  # attributes it can certify
    clause_id: str | None = None


class Scheme(BaseModel):
    scheme_id: str
    name: dict[str, str]
    alt_names: list[str] = Field(default_factory=list)
    description: dict[str, str]
    level: Literal["central", "state"]
    department: str
    states: list[str] = Field(default_factory=lambda: ["ALL"])
    category: str
    benefit_type: Literal["cash_transfer", "pension", "scholarship", "insurance", "subsidy", "loan", "in_kind", "training"]
    benefit_description: dict[str, str]
    application_url: str | None = None
    official_source_url: str
    source_documents: list[dict[str, Any]] = Field(default_factory=list)
    source_published: date | None = None
    last_verified: date
    status: Literal["active", "closed", "draft"] = "active"
    version: int = 1
    required_documents: list[RequiredDocument] = Field(default_factory=list)
    application_process: dict[str, list[str]] = Field(default_factory=dict)
    target_group: dict[str, list[str]] = Field(default_factory=dict)  # for x_match
    notes: dict[str, str] = Field(default_factory=dict)
    languages: list[Language] = Field(default_factory=lambda: [Language.en])
    synthetic: bool = False
    synthetic_label: str | None = None
    schema_version: str = SCHEMA_VERSION


# ---- Profiles ----------------------------------------------------------------
class AttributeValue(BaseModel):
    value: Any
    confidence: float = Field(1.0, ge=0.0, le=1.0)
    source: Literal["stated", "query_extraction", "document_confirmed", "document_unconfirmed"] = "stated"
    updated_at: datetime | None = None


class Profile(BaseModel):
    """Partial map A: attribute -> (value, conf_A). Absent = undefined, never defaulted."""
    attributes: dict[str, AttributeValue] = Field(default_factory=dict)


# ---- Eligibility -------------------------------------------------------------
class TraceEntry(BaseModel):
    rule_id: str
    group_id: str
    attribute: str
    operator: str
    comparison_value: Any
    value_used: Any = None
    confidence: float | None = None
    outcome: Literal["T", "F", "U"]
    missing: bool = False
    clause_id: str
    source_url: str
    rule_version: int
    description: dict[str, str] = Field(default_factory=dict)


class EligibilityResult(BaseModel):
    scheme_id: str
    status: Literal["T", "F", "U"]
    status_label: Literal["likely_eligible", "not_eligible", "needs_more_information"]
    trace: list[TraceEntry]
    group_outcomes: dict[str, Literal["T", "F", "U"]]
    missing_attributes: list[str]
    rule_versions: dict[str, int]
    gamma: float
    advisory_notice: str = ("Advisory only. Outcomes reflect the encoded rules, not a government "
                            "decision. The issuing authority makes the final determination.")

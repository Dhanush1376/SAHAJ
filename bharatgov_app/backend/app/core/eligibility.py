"""Deterministic criterion-level eligibility (Sec. V-C, Eqs. 7-9, Algorithm 2).

    K = {F, U, T} with F < U < T            (Not Met < Insufficient < Met)
    f(r, A) = U  if alpha not in dom(A) or conf_A(alpha) < gamma
              T  elif omega(A(alpha), v)
              F  otherwise                                    (Eq. 7)
    a AND b = min(a, b);  a OR b = max(a, b)                  (Eq. 8)
    E(s, A) = min_p max_{r in G_p} f(r, A)                    (Eq. 9)
    M(s, A) = {alpha : f(r, A) = U}  if E(s, A) = U

No learned components. No LLM. Missing values are never imputed; U is never
converted to T or F. Identical inputs always give identical traces.
"""
from __future__ import annotations

from collections import OrderedDict
from datetime import date
from enum import IntEnum
from typing import Any, Callable, Iterable, Mapping

from app.models.schemas import EligibilityResult, Operator, Rule, RuleStatus, TraceEntry


class K(IntEnum):
    """Strong Kleene truth values, ordered F < U < T."""
    F = 0
    U = 1
    T = 2

    @property
    def symbol(self) -> str:
        return self.name


def k_and(*vals: K) -> K:
    """Kleene conjunction = min. Identity element T."""
    return K(min(vals, default=K.T))


def k_or(*vals: K) -> K:
    """Kleene disjunction = max. Identity element F."""
    return K(max(vals, default=K.F))


def info_leq(a: K, b: K) -> bool:
    """Information order: U is below T and F; T, F are maximal (a ⊑ b)."""
    return a == b or a == K.U


STATUS_LABEL = {K.T: "likely_eligible", K.F: "not_eligible", K.U: "needs_more_information"}


# ---- Operators omega_j ----------------------------------------------------------
class OperatorTypeError(ValueError):
    """Raised when a value cannot be compared with the rule's operator."""


def _num(x: Any) -> float:
    if isinstance(x, bool):
        raise OperatorTypeError("boolean given where number expected")
    if isinstance(x, (int, float)):
        return float(x)
    if isinstance(x, str):
        return float(x.replace(",", "").strip())
    raise OperatorTypeError(f"not numeric: {x!r}")


def _cmp_val(x: Any) -> Any:
    if isinstance(x, date):
        return x.toordinal()
    if isinstance(x, str):
        try:
            return date.fromisoformat(x).toordinal()
        except ValueError:
            pass
    return _num(x)


def _norm_str(x: Any) -> Any:
    return x.strip().lower() if isinstance(x, str) else x


OPERATORS: dict[str, Callable[[Any, Any], bool]] = {
    Operator.gt.value: lambda a, v: _cmp_val(a) > _cmp_val(v),
    Operator.gte.value: lambda a, v: _cmp_val(a) >= _cmp_val(v),
    Operator.lt.value: lambda a, v: _cmp_val(a) < _cmp_val(v),
    Operator.lte.value: lambda a, v: _cmp_val(a) <= _cmp_val(v),
    Operator.eq.value: lambda a, v: _norm_str(a) == _norm_str(v),
    Operator.neq.value: lambda a, v: _norm_str(a) != _norm_str(v),
    Operator.in_.value: lambda a, v: _norm_str(a) in {_norm_str(x) for x in v},
    Operator.not_in.value: lambda a, v: _norm_str(a) not in {_norm_str(x) for x in v},
    Operator.is_true.value: lambda a, v: _as_bool(a) is True,
    Operator.is_false.value: lambda a, v: _as_bool(a) is False,
    Operator.between.value: lambda a, v: _cmp_val(v[0]) <= _cmp_val(a) <= _cmp_val(v[1]),
}

OPERATOR_TEXT = {"gt": ">", "gte": "≥", "lt": "<", "lte": "≤", "eq": "=", "neq": "≠", "in": "∈",
                 "not_in": "∉", "is_true": "is yes", "is_false": "is no", "between": "between"}


def _as_bool(a: Any) -> bool:
    if isinstance(a, bool):
        return a
    if isinstance(a, str) and a.strip().lower() in {"true", "yes", "1", "haan", "ha", "हाँ", "हां", "ਹਾਂ"}:
        return True
    if isinstance(a, str) and a.strip().lower() in {"false", "no", "0", "nahi", "नहीं", "ਨਹੀਂ"}:
        return False
    raise OperatorTypeError(f"not boolean: {a!r}")


def register_operator(name: str, fn: Callable[[Any, Any], bool]) -> None:
    """Extensibility hook for new comparison operators."""
    OPERATORS[name] = fn


# ---- Rule evaluation (Eq. 7) -------------------------------------------------
def _attr(profile: Mapping[str, Any], name: str) -> tuple[bool, Any, float]:
    """Return (present, value, confidence). Accepts Profile-like dicts."""
    if name not in profile:
        return False, None, 0.0
    entry = profile[name]
    if isinstance(entry, Mapping) and "value" in entry:
        val, conf = entry.get("value"), float(entry.get("confidence", 1.0))
    elif hasattr(entry, "value") and hasattr(entry, "confidence"):
        val, conf = entry.value, float(entry.confidence)
    else:
        val, conf = entry, 1.0
    if val is None or (isinstance(val, str) and not val.strip()):
        return False, None, 0.0
    return True, val, conf


def evaluate_rule(rule: Rule, profile: Mapping[str, Any], gamma: float) -> tuple[K, Any, float | None]:
    # A per-rule threshold may only *raise* gamma. Allowing it to lower gamma would let a
    # value that is "not usable" (conf < gamma) decide a rule and then be replaced in an
    # extension A', breaking Proposition 1.
    threshold = max(gamma, rule.confidence_threshold or 0.0)
    present, value, conf = _attr(profile, rule.attribute)
    if not present or conf < threshold:
        return K.U, (value if present else None), (conf if present else None)
    op = OPERATORS.get(str(rule.operator))
    if op is None:
        raise ValueError(f"unknown operator {rule.operator!r} in rule {rule.rule_id}")
    try:
        ok = op(value, rule.value)
    except (OperatorTypeError, ValueError, TypeError):
        # A value of the wrong type is not a usable fact: Insufficient, never guessed.
        return K.U, value, conf
    return (K.T if ok else K.F), value, conf


def group_rules(rules: Iterable[Rule]) -> "OrderedDict[str, list[Rule]]":
    groups: OrderedDict[str, list[Rule]] = OrderedDict()
    for r in rules:
        groups.setdefault(r.group_id, []).append(r)
    return groups


def evaluate_scheme(scheme_id: str, rules: Iterable[Rule], profile: Mapping[str, Any], gamma: float,
                    *, only_approved: bool = True) -> EligibilityResult:
    """Algorithm 2. Only approved (expert-reviewed) rules are authoritative."""
    active = [r for r in rules if not only_approved or str(r.status) == RuleStatus.approved.value]
    trace: list[TraceEntry] = []
    missing: list[str] = []
    group_out: dict[str, str] = {}
    g_vals: list[K] = []
    for gid, members in group_rules(active).items():
        g = K.F  # identity element of Kleene OR
        for r in members:
            t, val, conf = evaluate_rule(r, profile, gamma)
            if t == K.U and r.attribute not in missing:
                missing.append(r.attribute)
            trace.append(TraceEntry(
                rule_id=r.rule_id, group_id=gid, attribute=r.attribute, operator=str(r.operator),
                comparison_value=r.value, value_used=val, confidence=conf, outcome=t.symbol,
                missing=(t == K.U), clause_id=r.clause_id, source_url=r.source_url,
                rule_version=r.version, description=r.description))
            g = k_or(g, t)
        group_out[gid] = g.symbol
        g_vals.append(g)
    # No approved rules => nothing is encoded => cannot decide (U), never T.
    status = k_and(*g_vals) if g_vals else K.U
    if status != K.U:
        missing = []
    return EligibilityResult(
        scheme_id=scheme_id, status=status.symbol, status_label=STATUS_LABEL[status], trace=trace,
        group_outcomes=group_out, missing_attributes=missing,
        rule_versions={r.rule_id: r.version for r in active}, gamma=gamma)


def usable(profile: Mapping[str, Any], gamma: float) -> dict[str, Any]:
    out = {}
    for k in profile:
        present, val, conf = _attr(profile, k)
        if present and conf >= gamma:
            out[k] = val
    return out


def extends(a: Mapping[str, Any], a_prime: Mapping[str, Any], gamma: float) -> bool:
    """A ⪯ A': every attribute usable in A is usable in A' with the same value."""
    ua, ub = usable(a, gamma), usable(a_prime, gamma)
    return all(k in ub and ub[k] == v for k, v in ua.items())


def classify_profile_change(old: Mapping[str, Any], new: Mapping[str, Any], gamma: float) -> str:
    """'extension' (Prop. 1 applies) or 'correction' (full re-evaluation + new audit entry)."""
    return "extension" if extends(old, new, gamma) else "correction"


def describe_rule(rule: Rule, lang: str = "en") -> str:
    if rule.description.get(lang):
        return rule.description[lang]
    if rule.description.get("en"):
        return rule.description["en"]
    v = rule.value
    if isinstance(v, list):
        v = ", ".join(map(str, v)) if str(rule.operator) != "between" else f"{v[0]} and {v[1]}"
    return f"{rule.attribute} {OPERATOR_TEXT.get(str(rule.operator), rule.operator)} {v if v is not None else ''}".strip()

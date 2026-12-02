"""Algorithm 2, Strong Kleene logic and Proposition 1."""
import itertools

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.core.eligibility import (K, classify_profile_change, evaluate_rule, evaluate_scheme, extends, info_leq, k_and,
                                  k_or, register_operator)
from app.models.schemas import Rule

GAMMA = 0.85


def R(rid, attr, op, val, group, status="approved", thr=None):
    return Rule(rule_id=rid, scheme_id="S", attribute=attr, operator=op, value=val, group_id=group, clause_id=f"C-{rid}",
                source_url="synthetic://x", status=status, confidence_threshold=thr)


def A(**kw):
    return {k: ({"value": v[0], "confidence": v[1]} if isinstance(v, tuple) else {"value": v, "confidence": 1.0}) for k, v in kw.items()}


# ---- Kleene truth tables (Eq. 11) ------------------------------------------------
@pytest.mark.parametrize("a,b", list(itertools.product(K, K)))
def test_kleene_connectives_are_min_max(a, b):
    assert k_and(a, b) == K(min(a, b))
    assert k_or(a, b) == K(max(a, b))


def test_kleene_strong_tables_spot_values():
    assert k_and(K.F, K.U) == K.F and k_and(K.T, K.U) == K.U and k_or(K.T, K.U) == K.T and k_or(K.F, K.U) == K.U


def test_identities():
    assert k_and() == K.T and k_or() == K.F


# ---- Eq. 10 rule evaluation --------------------------------------------------------
@pytest.mark.parametrize("op,val,x,expected", [
    ("gte", 60, 67, K.T), ("gte", 60, 59, K.F), ("gte", 60, 60, K.T), ("lte", 200000, 200000, K.T),
    ("lt", 10, 10, K.F), ("gt", 10, 11, K.T), ("eq", "Punjab", "punjab", K.T), ("neq", "a", "b", K.T),
    ("in", ["sc", "st"], "ST", K.T), ("not_in", ["sc"], "obc", K.T), ("is_true", None, True, K.T),
    ("is_false", None, True, K.F), ("between", [18, 35], 35, K.T), ("between", [18, 35], 36, K.F),
    ("lte", "2025-01-01", "2024-12-31", K.T),
])
def test_operators(op, val, x, expected):
    assert evaluate_rule(R("r", "a", op, val, "g"), A(a=x), GAMMA)[0] == expected


def test_missing_and_low_confidence_are_insufficient_never_imputed():
    r = R("r", "income", "lte", 100, "g")
    assert evaluate_rule(r, {}, GAMMA)[0] == K.U
    assert evaluate_rule(r, A(income=(50, 0.84)), GAMMA)[0] == K.U
    assert evaluate_rule(r, A(income=(50, 0.85)), GAMMA)[0] == K.T
    assert evaluate_rule(r, {"income": {"value": None, "confidence": 1}}, GAMMA)[0] == K.U
    assert evaluate_rule(r, {"income": {"value": "", "confidence": 1}}, GAMMA)[0] == K.U


def test_wrong_type_is_insufficient_not_false():
    assert evaluate_rule(R("r", "age", "gte", 60, "g"), A(age="unknown"), GAMMA)[0] == K.U
    assert evaluate_rule(R("r", "x", "is_true", None, "g"), A(x="maybe"), GAMMA)[0] == K.U


def test_per_rule_threshold_can_only_raise_gamma():
    lowered = R("r", "age", "gte", 60, "g", thr=0.5)
    assert evaluate_rule(lowered, A(age=(70, 0.6)), GAMMA)[0] == K.U  # gamma still applies
    raised = R("r2", "age", "gte", 60, "g", thr=0.95)
    assert evaluate_rule(raised, A(age=(70, 0.9)), GAMMA)[0] == K.U


def test_extensible_operator():
    register_operator("divisible_by", lambda a, v: int(a) % int(v) == 0)
    assert evaluate_rule(R("r", "n", "divisible_by", 3, "g"), A(n=9), GAMMA)[0] == K.T


# ---- Eq. 12 aggregation, CNF -------------------------------------------------------
TABLE3 = [R("r1", "state", "eq", "Punjab", "G1"), R("r2", "age", "gte", 60, "G2"),
          R("r3", "annual_income", "lte", 200000, "G3"), R("r4", "receives_govt_pension", "is_false", None, "G4")]


def test_paper_table3_worked_example():
    s1 = evaluate_scheme("S", TABLE3, A(state="Punjab", age=67), GAMMA)
    assert s1.status == "U" and s1.missing_attributes == ["annual_income", "receives_govt_pension"]
    s2 = evaluate_scheme("S", TABLE3, A(state="Punjab", age=67, annual_income=(180000, 0.94)), GAMMA)
    assert s2.status == "U" and s2.missing_attributes == ["receives_govt_pension"]
    s3 = evaluate_scheme("S", TABLE3, A(state="Punjab", age=67, annual_income=(180000, 0.94), receives_govt_pension=False), GAMMA)
    assert s3.status == "T" and s3.missing_attributes == [] and s3.status_label == "likely_eligible"
    alt = evaluate_scheme("S", TABLE3, A(state="Punjab", age=67, annual_income=(240000, 0.94)), GAMMA)
    assert alt.status == "F" and alt.missing_attributes == []  # no further question needed


def test_or_group_alternatives():
    rules = [R("a", "category", "in", ["sc", "st"], "G"), R("b", "disability", "is_true", None, "G")]
    assert evaluate_scheme("S", rules, A(category="general", disability=True), GAMMA).status == "T"
    assert evaluate_scheme("S", rules, A(category="general"), GAMMA).status == "U"
    assert evaluate_scheme("S", rules, A(category="general", disability=False), GAMMA).status == "F"
    assert evaluate_scheme("S", rules, A(category="sc"), GAMMA).status == "T"


def test_trace_contains_source_links_and_versions():
    res = evaluate_scheme("S", TABLE3, A(state="Punjab"), GAMMA)
    assert len(res.trace) == 4
    for t in res.trace:
        assert t.clause_id and t.source_url and t.rule_version == 1 and t.outcome in "TFU"
    assert res.group_outcomes == {"G1": "T", "G2": "U", "G3": "U", "G4": "U"}


def test_unapproved_rules_are_not_authoritative():
    rules = [R("p", "age", "gte", 60, "G", status="proposed")]
    res = evaluate_scheme("S", rules, A(age=10), GAMMA)
    assert res.status == "U" and res.trace == []  # nothing encoded -> cannot decide


def test_deterministic():
    p = A(state="Punjab", age=61)
    assert evaluate_scheme("S", TABLE3, p, GAMMA).model_dump() == evaluate_scheme("S", TABLE3, p, GAMMA).model_dump()


# ---- Proposition 1 -----------------------------------------------------------------
ATTRS = {"age": st.integers(0, 100), "income": st.integers(0, 500000), "state": st.sampled_from(["Punjab", "Haryana"]),
         "flag": st.booleans(), "cat": st.sampled_from(["sc", "st", "obc", "general"])}
OPS = {"age": [("gte", 60), ("lte", 35), ("between", [18, 70])], "income": [("lte", 200000), ("gt", 100000)],
       "state": [("eq", "Punjab"), ("neq", "Haryana")], "flag": [("is_true", None), ("is_false", None)],
       "cat": [("in", ["sc", "st"]), ("not_in", ["general"])]}


@st.composite
def rule_sets(draw):
    n_groups = draw(st.integers(1, 4))
    rules = []
    for g in range(n_groups):
        for j in range(draw(st.integers(1, 3))):
            attr = draw(st.sampled_from(sorted(ATTRS)))
            op, val = draw(st.sampled_from(OPS[attr]))
            rules.append(R(f"r{g}{j}", attr, op, val, f"G{g}"))
    return rules


@st.composite
def profile_and_extension(draw):
    full = {a: draw(s) for a, s in ATTRS.items()}
    confs = {a: draw(st.sampled_from([0.5, 0.84, 0.85, 1.0])) for a in full}
    present = draw(st.sets(st.sampled_from(sorted(full))))
    base = {a: {"value": full[a], "confidence": confs[a]} for a in present}
    ext = {k: dict(v) for k, v in base.items()}
    for a in sorted(set(full) - present):  # add missing facts
        if draw(st.booleans()):
            ext[a] = {"value": full[a], "confidence": draw(st.sampled_from([0.5, 0.9, 1.0]))}
    for a in sorted(present):  # attributes NOT usable in A may change value/confidence freely
        if confs[a] < GAMMA and draw(st.booleans()):
            ext[a] = {"value": draw(ATTRS[a]), "confidence": draw(st.sampled_from([0.5, 1.0]))}
    return base, ext


@settings(max_examples=1500, deadline=None)
@given(rule_sets(), profile_and_extension())
def test_proposition1_stability_property(rules, pe):
    a, a2 = pe
    assert extends(a, a2, GAMMA)
    e1, e2 = evaluate_scheme("S", rules, a, GAMMA), evaluate_scheme("S", rules, a2, GAMMA)
    for t1, t2 in zip(e1.trace, e2.trace):  # f(r, A) ⊑ f(r, A')
        assert info_leq(K[t1.outcome], K[t2.outcome])
    assert info_leq(K[e1.status], K[e2.status])
    if e1.status in ("T", "F"):
        assert e2.status == e1.status


def test_proposition1_exhaustive_small_domain():
    """Exhaustive check over a small finite domain for the Table III rule set."""
    domain = {"state": ["Punjab", "Haryana", None], "age": [59, 60, None], "annual_income": [200000, 200001, None],
              "receives_govt_pension": [True, False, None]}
    keys = sorted(domain)
    profiles = [dict(zip(keys, vals)) for vals in itertools.product(*(domain[k] for k in keys))]
    mk = lambda p: {k: {"value": v, "confidence": 1.0} for k, v in p.items() if v is not None}
    status = {i: evaluate_scheme("S", TABLE3, mk(p), GAMMA).status for i, p in enumerate(profiles)}
    checked = 0
    for i, p in enumerate(profiles):
        for j, q in enumerate(profiles):
            if all(p[k] is None or p[k] == q[k] for k in keys):  # q extends p
                checked += 1
                if status[i] in ("T", "F"):
                    assert status[j] == status[i]
    assert checked > 500


def test_correction_is_not_extension():
    old = A(age=67, annual_income=150000)
    assert classify_profile_change(old, A(age=67, annual_income=150000, state="Punjab"), GAMMA) == "extension"
    assert classify_profile_change(old, A(age=67, annual_income=180000), GAMMA) == "correction"
    assert classify_profile_change(old, A(age=67), GAMMA) == "correction"  # removal

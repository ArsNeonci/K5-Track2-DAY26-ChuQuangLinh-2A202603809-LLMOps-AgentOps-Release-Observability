"""Comprehensive unit tests for bundle.compute_digest, gate.decide, and release.decide_and_record."""

import json
import math
import re

import pytest

from lab.bundle import PINNED_FIELDS, compute_digest
from lab.gate import QUALITY_CHECKS, REQUIRED_METRICS, decide
from lab.release import AUDIT_FIELDS, decide_and_record


# ---------------------------------------------------------------------------
# 1. compute_digest
# ---------------------------------------------------------------------------


def test_compute_digest_format_and_determinism():
    bundle = {
        "model": "logix-mini",
        "params": {"temperature": 0.2, "max_tokens": 256},
        "prompt": "Trả về JSON chuẩn.",
        "tools": [{"name": "lookup", "parameters": {"id": "string"}}],
    }
    d1 = compute_digest(bundle)
    d2 = compute_digest(bundle)
    assert d1 == d2
    assert re.fullmatch(r"sha256:[0-9a-f]{16}", d1)


def test_compute_digest_key_order_independent_nested():
    b1 = {
        "model": "logix-mini",
        "params": {"temperature": 0.2, "max_tokens": 256, "nested": {"a": 1, "b": 2}},
        "prompt": "Hello",
        "tools": [{"name": "t1", "parameters": {"x": "int", "y": "str"}}],
    }
    b2 = {
        "tools": [{"parameters": {"y": "str", "x": "int"}, "name": "t1"}],
        "prompt": "Hello",
        "params": {"nested": {"b": 2, "a": 1}, "max_tokens": 256, "temperature": 0.2},
        "model": "logix-mini",
    }
    assert compute_digest(b1) == compute_digest(b2)


def test_compute_digest_ignores_non_pinned_fields():
    base = {
        "model": "logix-mini",
        "params": {"temperature": 0.1},
        "prompt": "Prompt",
        "tools": [],
    }
    with_meta = {
        **base,
        "name": "v2",
        "description": "Some description",
        "commit_message": "tweak",
        "author": "alice",
        "extra": {"foo": "bar"},
    }
    assert compute_digest(base) == compute_digest(with_meta)


@pytest.mark.parametrize(
    "field,new_val",
    [
        ("model", "logix-pro"),
        ("params", {"temperature": 0.3}),
        ("prompt", "Different prompt"),
        ("tools", [{"name": "other_tool"}]),
    ],
)
def test_compute_digest_changes_on_any_pinned_field(field, new_val):
    base = {
        "model": "logix-mini",
        "params": {"temperature": 0.2},
        "prompt": "Prompt",
        "tools": [],
    }
    modified = {**base, field: new_val}
    assert compute_digest(modified) != compute_digest(base)


def test_compute_digest_partial_pinned_fields():
    minimal = {"model": "m", "prompt": "p"}
    assert re.fullmatch(r"sha256:[0-9a-f]{16}", compute_digest(minimal))
    # Only PINNED_FIELDS present in data are included
    assert set(PINNED_FIELDS) == {"model", "params", "prompt", "tools"}
    with_empty_params = {"model": "m", "prompt": "p", "params": {}}
    assert compute_digest(minimal) != compute_digest(with_empty_params)


# ---------------------------------------------------------------------------
# 2. gate.decide
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("side", ["baseline", "candidate"])
@pytest.mark.parametrize("missing_key", REQUIRED_METRICS)
def test_decide_missing_metric_inconclusive(policy, metrics, side, missing_key):
    base = metrics()
    cand = metrics()
    target = base if side == "baseline" else cand
    del target[missing_key]

    res = decide(base, cand, policy)
    assert res["decision"] == "INCONCLUSIVE"
    assert res["policy_version"] == policy["policy_version"]
    assert res["checks"] == []
    assert any(missing_key in r and side in r for r in res["reasons"])


@pytest.mark.parametrize("side", ["baseline", "candidate"])
@pytest.mark.parametrize("bad_val", [None, float("nan")])
def test_decide_none_or_nan_metric_inconclusive(policy, metrics, side, bad_val):
    base = metrics()
    cand = metrics()
    target = base if side == "baseline" else cand
    target["score"] = bad_val

    res = decide(base, cand, policy)
    assert res["decision"] == "INCONCLUSIVE"
    assert res["checks"] == []
    assert any("score" in r and side in r for r in res["reasons"])


def test_decide_non_dict_metrics_inconclusive(policy, metrics):
    res = decide(None, metrics(), policy)
    assert res["decision"] == "INCONCLUSIVE"
    assert res["checks"] == []
    assert res["reasons"]


@pytest.mark.parametrize("side", ["baseline", "candidate"])
def test_decide_low_n_inconclusive(policy, metrics, side):
    base = metrics(n=policy["min_samples"] - 1) if side == "baseline" else metrics()
    cand = metrics(n=policy["min_samples"] - 1) if side == "candidate" else metrics()

    res = decide(base, cand, policy)
    assert res["decision"] == "INCONCLUSIVE"
    assert res["checks"] == []
    assert any("min_samples" in r and side in r for r in res["reasons"])


@pytest.mark.parametrize("side", ["baseline", "candidate"])
def test_decide_low_judge_coverage_inconclusive(policy, metrics, side):
    low_cov = policy["min_judge_coverage"] - 0.01
    base = metrics(judge_coverage=low_cov) if side == "baseline" else metrics()
    cand = metrics(judge_coverage=low_cov) if side == "candidate" else metrics()

    res = decide(base, cand, policy)
    assert res["decision"] == "INCONCLUSIVE"
    assert res["checks"] == []
    assert any("judge_coverage" in r and side in r for r in res["reasons"])


@pytest.mark.parametrize("bad_val", [0, 0.0, -5.0])
def test_decide_baseline_nonpositive_latency_or_cost_inconclusive(policy, metrics, bad_val):
    res_lat = decide(metrics(p95_latency_ms=bad_val), metrics(), policy)
    assert res_lat["decision"] == "INCONCLUSIVE"
    assert any("p95_latency_ms" in r for r in res_lat["reasons"])

    res_cost = decide(metrics(cost_per_item_usd=bad_val), metrics(), policy)
    assert res_cost["decision"] == "INCONCLUSIVE"
    assert any("cost_per_item_usd" in r for r in res_cost["reasons"])


def test_decide_exact_boundary_equality_passes(policy, metrics):
    base = metrics(
        n=policy["min_samples"],
        judge_coverage=policy["min_judge_coverage"],
        score=0.80,
        p95_latency_ms=1000.0,
        cost_per_item_usd=0.001,
    )
    cand = metrics(
        n=policy["min_samples"],
        judge_coverage=policy["min_judge_coverage"],
        json_valid_rate=policy["absolute"]["json_valid_rate_min"],
        tool_error_rate=policy["absolute"]["tool_error_rate_max"],
        score=0.80 - policy["relative"]["score_drop_max"],
        p95_latency_ms=1000.0 * policy["relative"]["p95_latency_ratio_max"],
        cost_per_item_usd=0.001 * policy["relative"]["cost_ratio_max"],
    )
    res = decide(base, cand, policy)
    assert res["decision"] == "PASS"
    assert res["reasons"] == []
    assert [c["name"] for c in res["checks"]] == list(QUALITY_CHECKS)
    assert all(c["ok"] for c in res["checks"])


def test_decide_score_drop_fails_even_with_high_absolute_metrics(policy, metrics):
    base = metrics(score=0.95)
    cand = metrics(
        score=0.90,  # drop = 0.05 > 0.02, even though 0.90 is high
        json_valid_rate=1.0,
        tool_error_rate=0.0,
    )
    res = decide(base, cand, policy)
    assert res["decision"] == "FAIL"
    assert [c["name"] for c in res["checks"]] == list(QUALITY_CHECKS)
    failed = [c for c in res["checks"] if not c["ok"]]
    assert [c["name"] for c in failed] == ["score_drop"]
    assert len(res["reasons"]) == 1
    assert "score_drop" in res["reasons"][0]


def test_decide_multiple_failed_checks_all_reported(policy, metrics):
    base = metrics(score=0.90, p95_latency_ms=1000.0, cost_per_item_usd=0.001)
    cand = metrics(
        json_valid_rate=0.80,
        tool_error_rate=0.20,
        score=0.80,
        p95_latency_ms=2000.0,
        cost_per_item_usd=0.003,
    )
    res = decide(base, cand, policy)
    assert res["decision"] == "FAIL"
    assert len(res["checks"]) == 5
    assert [c["name"] for c in res["checks"]] == list(QUALITY_CHECKS)
    assert all(not c["ok"] for c in res["checks"])
    assert len(res["reasons"]) == 5


def test_decide_inconclusive_has_priority_over_fail(policy, metrics):
    base = metrics()
    cand = metrics(
        n=policy["min_samples"] - 5,
        json_valid_rate=0.1,
        tool_error_rate=0.9,
        score=0.1,
    )
    res = decide(base, cand, policy)
    assert res["decision"] == "INCONCLUSIVE"
    assert res["checks"] == []


# ---------------------------------------------------------------------------
# 3. release.decide_and_record
# ---------------------------------------------------------------------------


class _FakeRegistry:
    def __init__(self):
        self.labels = {"production": 1}
        self.versions = {1: {"version": 1, "digest": "sha256:base1111"}}
        self.register_calls = 0
        self.label_calls = []

    def register(self, bundle):
        self.register_calls += 1
        for entry in self.versions.values():
            if entry["digest"] == bundle.digest:
                return entry
        v = max(self.versions) + 1
        self.versions[v] = {"version": v, "digest": bundle.digest}
        return self.versions[v]

    def set_label(self, version, label="production", reason=""):
        self.label_calls.append((version, label, reason))
        self.labels[label] = version
        return self.versions[version]

    def by_label(self, label="production"):
        v = self.labels.get(label)
        return self.versions[v] if v is not None else None


class _FakeBundle:
    def __init__(self, digest="sha256:cand2222"):
        self.digest = digest
        self.data = {}
        self.path = None


def _call_decide_and_record(tmp_path, policy, decision, override=None, reg=None, baseline_entry="DEFAULT"):
    if reg is None:
        reg = _FakeRegistry()
    if baseline_entry == "DEFAULT":
        baseline_entry = reg.by_label("production")
    audit_path = tmp_path / "audit.jsonl"
    rec = decide_and_record(
        release_id="rel-123",
        gate_result={"decision": decision},
        candidate=_FakeBundle(),
        baseline_entry=baseline_entry,
        registry=reg,
        audit_path=audit_path,
        policy=policy,
        dataset_version="ds-v1",
        evidence={"gate": "reports/rel-123-gate.json"},
        actor="ci-bot",
        override=override,
    )
    return reg, audit_path, rec


def test_decide_and_record_pass(tmp_path, policy):
    reg, audit_path, rec = _call_decide_and_record(tmp_path, policy, "PASS")
    assert rec["action"] == "promoted"
    assert rec["decision"] == "PASS"
    assert rec["stage"] == "production"
    assert rec["override"] is None
    assert rec["candidate_version"] == 2
    assert rec["candidate_digest"] == "sha256:cand2222"
    assert rec["baseline_version"] == 1
    assert rec["baseline_digest"] == "sha256:base1111"
    assert rec["production_version_after"] == 2
    assert reg.by_label("production")["version"] == 2
    assert set(rec.keys()) == set(AUDIT_FIELDS)

    lines = audit_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0]) == rec


def test_decide_and_record_fail_blocks(tmp_path, policy):
    reg, audit_path, rec = _call_decide_and_record(tmp_path, policy, "FAIL")
    assert rec["action"] == "blocked"
    assert rec["decision"] == "FAIL"
    assert rec["candidate_version"] == 2
    assert rec["production_version_after"] == 1
    assert reg.by_label("production")["version"] == 1
    assert len(reg.label_calls) == 0
    assert len(audit_path.read_text(encoding="utf-8").splitlines()) == 1


def test_decide_and_record_inconclusive_pauses(tmp_path, policy):
    reg, audit_path, rec = _call_decide_and_record(tmp_path, policy, "INCONCLUSIVE")
    assert rec["action"] == "paused"
    assert rec["decision"] == "INCONCLUSIVE"
    assert rec["candidate_version"] == 2
    assert rec["production_version_after"] == 1
    assert reg.by_label("production")["version"] == 1
    assert len(reg.label_calls) == 0
    assert len(audit_path.read_text(encoding="utf-8").splitlines()) == 1


@pytest.mark.parametrize("decision", ["FAIL", "INCONCLUSIVE"])
def test_decide_and_record_valid_override_promotes(tmp_path, policy, decision):
    ov = {
        "name": "emergency-promotion-v1",
        "reason": "Hotfix production outage",
        "ticket": "INC-42",
    }
    reg, audit_path, rec = _call_decide_and_record(tmp_path, policy, decision, override=ov)
    assert rec["action"] == "override-promoted"
    assert rec["decision"] == decision
    assert rec["override"] == ov
    assert rec["production_version_after"] == 2
    assert reg.by_label("production")["version"] == 2
    assert len(audit_path.read_text(encoding="utf-8").splitlines()) == 1


@pytest.mark.parametrize(
    "bad_override",
    [
        "not-a-dict",
        {"name": "unknown-override", "reason": "valid", "ticket": "INC-1"},
        {"name": "", "reason": "valid", "ticket": "INC-1"},
        {"name": "emergency-promotion-v1", "reason": "", "ticket": "INC-1"},
        {"name": "emergency-promotion-v1", "reason": "   \t\n ", "ticket": "INC-1"},
        {"name": "emergency-promotion-v1", "reason": "valid", "ticket": ""},
        {"name": "emergency-promotion-v1", "reason": "valid", "ticket": "   "},
        {"name": "emergency-promotion-v1", "reason": None, "ticket": "INC-1"},
        {"name": "emergency-promotion-v1", "reason": "valid"},
        {"name": "emergency-promotion-v1", "ticket": "INC-1"},
    ],
)
def test_decide_and_record_invalid_override_raises_without_side_effects(tmp_path, policy, bad_override):
    reg = _FakeRegistry()
    audit_path = tmp_path / "audit.jsonl"
    with pytest.raises(ValueError):
        decide_and_record(
            release_id="rel-bad",
            gate_result={"decision": "FAIL"},
            candidate=_FakeBundle(),
            baseline_entry=reg.by_label("production"),
            registry=reg,
            audit_path=audit_path,
            policy=policy,
            dataset_version="ds-v1",
            evidence={},
            actor="ci-bot",
            override=bad_override,
        )
    assert reg.register_calls == 0
    assert len(reg.label_calls) == 0
    assert reg.by_label("production")["version"] == 1
    assert not audit_path.exists()


def test_decide_and_record_invalid_decision_raises(tmp_path, policy):
    reg = _FakeRegistry()
    audit_path = tmp_path / "audit.jsonl"
    with pytest.raises(ValueError):
        decide_and_record(
            release_id="rel-bad-dec",
            gate_result={"decision": "UNKNOWN"},
            candidate=_FakeBundle(),
            baseline_entry=reg.by_label("production"),
            registry=reg,
            audit_path=audit_path,
            policy=policy,
            dataset_version="ds-v1",
            evidence={},
            actor="ci-bot",
            override=None,
        )
    assert reg.register_calls == 0
    assert not audit_path.exists()


def test_decide_and_record_none_baseline_entry(tmp_path, policy):
    reg, _, rec = _call_decide_and_record(tmp_path, policy, "PASS", baseline_entry=None)
    assert rec["baseline_version"] is None
    assert rec["baseline_digest"] is None
    assert rec["production_version_after"] == 2

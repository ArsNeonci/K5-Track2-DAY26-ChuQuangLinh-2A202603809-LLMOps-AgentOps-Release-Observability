"""Unit tests for StickyRouter (B1) and PSI drift detection (B2)."""

import pytest

from lab.canary import StickyRouter
from lab.drift import drift_level, psi


def _find_session_in_range(router: StickyRouter, low: int, high: int, exclude: set[str] | None = None) -> str:
    """Find a session_id whose bucket lies in [low, high]."""
    excluded = exclude or set()
    i = 0
    while True:
        sid = f"sess-{i}"
        if sid not in excluded and low <= router.bucket(sid) <= high:
            return sid
        i += 1


def test_sticky_router_keeps_cohort_across_ramp_and_drop():
    router = StickyRouter(salt="logix")
    router.set_percent(5)

    mid_sid = _find_session_in_range(router, 5, 24)
    low_sid = _find_session_in_range(router, 0, 4)

    # First assignment at 5%: mid_sid -> stable, low_sid -> canary
    assert router.assign(mid_sid) == "stable"
    assert router.assign(low_sid) == "canary"

    # Ramping 5% -> 25% -> 50% must NOT move mid_sid from stable to canary
    router.set_percent(25)
    assert router.assign(mid_sid) == "stable"
    router.set_percent(50)
    assert router.assign(mid_sid) == "stable"

    # Dropping percent to 0 before abort must NOT kick existing canary session off canary
    router.set_percent(0)
    assert router.assign(low_sid) == "canary"


def test_sticky_router_abort_and_drain():
    router = StickyRouter(salt="logix")
    router.set_percent(30)

    canary_sids = []
    seen = set()
    for _ in range(3):
        sid = _find_session_in_range(router, 0, 29, exclude=seen)
        seen.add(sid)
        canary_sids.append(sid)

    stable_sids = []
    for _ in range(2):
        sid = _find_session_in_range(router, 30, 99, exclude=seen)
        seen.add(sid)
        stable_sids.append(sid)

    for sid in canary_sids:
        assert router.assign(sid) == "canary"
    for sid in stable_sids:
        assert router.assign(sid) == "stable"

    to_drain = router.abort()
    assert router.aborted is True
    assert router.canary_percent == 0
    assert to_drain == sorted(canary_sids)
    assert all(sid not in to_drain for sid in stable_sids)

    # New session even with bucket 0 goes to stable after abort
    zero_bucket_new = _find_session_in_range(router, 0, 0, exclude=seen)
    assert router.assign(zero_bucket_new) == "stable"

    # Existing canary sessions stay on canary until drained via end_session
    drained_sid = canary_sids[0]
    remaining_sid = canary_sids[1]
    assert router.assign(drained_sid) == "canary"
    assert router.assign(remaining_sid) == "canary"

    router.end_session(drained_sid)
    # Remaining canary session still sticky until ended
    assert router.assign(remaining_sid) == "canary"
    # Drained session re-appearing gets treated as new -> stable
    assert router.assign(drained_sid) == "stable"


def test_psi_identity_missing_keys_and_symmetry():
    expected = {"giao_tre": 0.4, "hang_hong": 0.3, "sai_dia_chi": 0.2, "khac": 0.1}
    assert psi(expected, expected) == pytest.approx(0.0)

    # Missing keys in either dict should be handled via union of keys + eps floor
    actual_with_missing = {"giao_tre": 0.1, "hang_hong": 0.2, "hoan_tien": 0.7}
    val_forward = psi(expected, actual_with_missing)
    val_reverse = psi(actual_with_missing, expected)

    assert val_forward >= 0.0
    assert val_forward == pytest.approx(val_reverse)
    assert drift_level(val_forward) == "drift"

    # Small shift stays stable
    slightly_shifted = {"giao_tre": 0.41, "hang_hong": 0.29, "sai_dia_chi": 0.2, "khac": 0.1}
    small_psi = psi(expected, slightly_shifted)
    assert 0.0 < small_psi < 0.1
    assert drift_level(small_psi) == "stable"

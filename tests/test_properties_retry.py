"""Properties of the *current* v0.5 retry admission function.

Historical Aftermath 4.0 properties were translated into finite-domain,
metamorphic and seeded randomized checks on the actual v0.5 production module.
These tests require no hypothetical/provider guarantees and no external network.

The function under test assumes certified premise inputs. The API gateway must
still prove those premises; this suite does NOT certify Stripe/AWS or IAM.
"""
from __future__ import annotations

from itertools import product
from random import Random

import pytest

from kiro_aftermath.core import safe_retry

EFFECTS = (
    "UNKNOWN", "EFFECT_CONFIRMED", "ABSENCE_PROVEN",
    "PENDING_CONFIRMED", "CONFLICTING_EVIDENCE",
)
VERDICTS = {"ADMIT", "BLOCK", "NEED_OBSERVATION", "REVIEW"}


def check(effect="UNKNOWN", same_key=True, dedup_proven=True,
          params_equal=True, window_proven=True, duplicate_possible=False,
          absence_proven=False):
    return safe_retry(
        effect=effect, same_key=same_key, dedup_proven=dedup_proven,
        params_equal=params_equal, window_proven=window_proven,
        duplicate_possible=duplicate_possible, absence_proven=absence_proven,
    )


def expected_admission(effect, same_key, dedup, params, window, duplicate, absent):
    """Independent boolean invariant, not a copy of the implementation's branches."""
    if effect in ("EFFECT_CONFIRMED", "CONFLICTING_EVIDENCE"):
        return False
    if same_key:
        return dedup and params and window and not duplicate
    return effect == "ABSENCE_PROVEN" and absent and not duplicate


def test_exhaustive_finite_truth_table_no_false_admissions():
    checked = 0
    admitted = 0
    for effect, flags in product(EFFECTS, product((False, True), repeat=6)):
        same, dedup, params, window, duplicate, absent = flags
        verdict, reason = check(effect, same, dedup, params, window, duplicate, absent)
        assert verdict in VERDICTS and reason
        assert (verdict == "ADMIT") == expected_admission(
            effect, same, dedup, params, window, duplicate, absent
        ), (effect, flags, verdict)
        checked += 1
        admitted += verdict == "ADMIT"
    assert checked == 320  # five knowledge states x 2^6 premises
    assert admitted > 0


@pytest.mark.parametrize("same_key", [True, False])
def test_confirmed_effect_cannot_trigger_another_retry(same_key):
    assert check(effect="EFFECT_CONFIRMED", same_key=same_key, absence_proven=True)[0] == "BLOCK"


@pytest.mark.parametrize("same_key", [True, False])
def test_conflict_is_never_admitted_even_with_optimistic_flags(same_key):
    assert check(effect="CONFLICTING_EVIDENCE", same_key=same_key,
                 absence_proven=True)[0] != "ADMIT"


@pytest.mark.parametrize("label", ["", "FAILED", "SUCCEEDED", "UNMODELLED", None, "UNKNOWN "])
def test_unknown_effect_labels_fail_closed(label):
    assert check(effect=label)[0] == "BLOCK"


def test_unknown_cannot_be_promoted_to_absence_by_a_flag():
    assert check(effect="UNKNOWN", same_key=False, absence_proven=True)[0] == "BLOCK"


def test_positive_absence_proof_can_authorize_fresh_key_when_state_agrees():
    assert check(effect="ABSENCE_PROVEN", same_key=False, absence_proven=True) == (
        "ADMIT", "FRESH_KEY_AFTER_PROVEN_ABSENCE"
    )


def test_fresh_key_requires_both_positive_absence_knowledge_and_proof():
    for effect in EFFECTS:
        for absence in (False, True):
            admitted = check(effect=effect, same_key=False, absence_proven=absence)[0] == "ADMIT"
            assert admitted == (effect == "ABSENCE_PROVEN" and absence)


def test_receiver_idempotency_is_a_hard_same_key_precondition():
    assert check(dedup_proven=False)[0] != "ADMIT"


def test_canonical_parameters_are_a_hard_same_key_precondition():
    assert check(params_equal=False)[0] != "ADMIT"


def test_retention_window_is_a_hard_same_key_precondition():
    assert check(window_proven=False)[0] != "ADMIT"


def test_possible_prior_duplicate_cannot_be_masked_by_same_key():
    assert check(duplicate_possible=True)[0] != "ADMIT"


def test_unknown_can_be_safely_retried_only_with_full_same_key_guarantee():
    assert check() == ("ADMIT", "SAME_KEY_RETRY_PROVEN")


def test_pending_does_not_prove_absence():
    assert check(effect="PENDING_CONFIRMED", same_key=False, absence_proven=True)[0] == "BLOCK"


def test_absence_flag_does_not_weaken_same_key_requirements():
    for absence in (True, False):
        assert check(dedup_proven=False, absence_proven=absence)[0] != "ADMIT"


def test_strengthening_same_key_premises_cannot_revoke_a_previously_admitted_retry():
    rng = Random(1447)  # inherited deterministic seed from the v4 model family
    for _ in range(5000):
        flags = [bool(rng.getrandbits(1)) for _ in range(3)]
        dup = bool(rng.getrandbits(1))
        old = check(dedup_proven=flags[0], params_equal=flags[1],
                    window_proven=flags[2], duplicate_possible=dup)[0]
        stronger = check(dedup_proven=True, params_equal=True,
                         window_proven=True, duplicate_possible=False)[0]
        if old == "ADMIT":
            assert stronger == "ADMIT"


def test_weakening_any_single_same_key_guarantee_drops_admission():
    kwargs = {"dedup_proven": True, "params_equal": True,
              "window_proven": True, "duplicate_possible": False}
    assert check(**kwargs)[0] == "ADMIT"
    for name, value in (("dedup_proven", False), ("params_equal", False),
                        ("window_proven", False), ("duplicate_possible", True)):
        mutated = {**kwargs, name: value}
        assert check(**mutated)[0] != "ADMIT"


def test_randomized_flags_preserve_the_admission_invariants():
    rng = Random(9244)
    admitted = 0
    for _ in range(12000):
        args = dict(effect=rng.choice(EFFECTS), same_key=bool(rng.getrandbits(1)),
                    dedup_proven=bool(rng.getrandbits(1)),
                    params_equal=bool(rng.getrandbits(1)),
                    window_proven=bool(rng.getrandbits(1)),
                    duplicate_possible=bool(rng.getrandbits(1)),
                    absence_proven=bool(rng.getrandbits(1)))
        verdict, _ = safe_retry(**args)
        if verdict == "ADMIT":
            admitted += 1
            assert expected_admission(
                args["effect"], args["same_key"], args["dedup_proven"],
                args["params_equal"], args["window_proven"],
                args["duplicate_possible"], args["absence_proven"]
            )
    assert admitted > 0


def test_determinism_for_identical_premises():
    rng = Random(2026)
    for _ in range(1000):
        args = dict(effect=rng.choice(EFFECTS), same_key=bool(rng.getrandbits(1)),
                    dedup_proven=bool(rng.getrandbits(1)),
                    params_equal=bool(rng.getrandbits(1)),
                    window_proven=bool(rng.getrandbits(1)),
                    duplicate_possible=bool(rng.getrandbits(1)),
                    absence_proven=bool(rng.getrandbits(1)))
        assert safe_retry(**args) == safe_retry(**args)


def test_falsifiability_oracle_detects_permissive_mutant():
    """A deliberately unsafe toy mutant must violate the exact same oracle."""
    def unsafe_mutant(effect, same_key, dedup, params, window, duplicate, absent):
        if same_key:
            return dedup and params and window  # BUG: ignores possible duplicate
        return absent  # BUG: ignores epistemic knowledge

    counterexamples = [
        ("UNKNOWN", True, True, True, True, True, False),
        ("UNKNOWN", False, True, True, True, False, True),
        ("EFFECT_CONFIRMED", True, True, True, True, False, False),
    ]
    for args in counterexamples:
        assert unsafe_mutant(*args) != expected_admission(*args)
        assert (check(*args)[0] == "ADMIT") == expected_admission(*args)

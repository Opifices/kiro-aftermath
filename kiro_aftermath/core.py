"""Small, testable core. No claim of universal RFC 8785 or external safety."""
import hashlib
import hmac
import json
import re
from datetime import datetime, timezone
from typing import Any

_SHA = re.compile(r"^sha256:[0-9a-f]{64}$")


def canonical_bytes(data: Any) -> bytes:
    """Deterministic JSON for a RESTRICTED domain: ASCII object keys, no floats.

    This is NOT a general RFC 8785 implementation. It must not be used as a
    substitute for a certified JCS serializer for arbitrary JSON or signatures.
    """
    def validate(value, depth=0):
        if depth > 32:
            raise ValueError("JSON depth exceeds 32")
        if isinstance(value, int) and not isinstance(value, bool) and abs(value) > 9007199254740991:
            raise ValueError("Integer outside interoperable JSON range")
        if isinstance(value, float):
            raise ValueError("Floating-point JSON values are outside this canonical subset")
        if isinstance(value, dict):
            for key, item in value.items():
                if not isinstance(key, str) or not key.isascii():
                    raise ValueError("Canonical subset requires ASCII object keys")
                validate(item, depth+1)
        elif isinstance(value, list):
            for item in value:
                validate(item, depth+1)
        elif value is not None and not isinstance(value, (str, int, bool)):
            raise ValueError("Unsupported canonical JSON value")
    validate(data)
    return json.dumps(data, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(data: Any) -> str:
    return "sha256:" + hashlib.sha256(canonical_bytes(data)).hexdigest()


def derive_binding_id(namespace: str, tenant: str, provider: str, account: str, typ: str,
                business_id: str) -> str:
    """Public deterministic identifier, NOT authentication or a secret.

    HMAC is retained as a versioned derivation algorithm for compatibility with
    existing v1.0 stores. Anyone knowing the namespace can recompute it.
    """
    payload = canonical_bytes([tenant, provider, account, typ, business_id])
    return hmac.new(namespace.encode(), payload, hashlib.sha256).hexdigest()


def derive_correlation_id(namespace: str, binding_id: str) -> str:
    """Public correlation identifier; not a signature or access credential."""
    return "ka-" + hmac.new(namespace.encode(), ("correlation:v1:" + binding_id).encode(), "sha256").hexdigest()


def digest_valid(value: str) -> bool:
    return bool(_SHA.fullmatch(value))


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# Exhaustive domain for the effect-knowledge axis used by the v0.5 reference.
# Refuse unknown future labels rather than assuming they permit a safe retry.
_EFFECT_KNOWLEDGE = frozenset({
    "UNKNOWN", "EFFECT_CONFIRMED", "ABSENCE_PROVEN",
    "PENDING_CONFIRMED", "CONFLICTING_EVIDENCE",
})


def safe_retry(*, effect: str, same_key: bool, dedup_proven: bool,
               params_equal: bool, window_proven: bool, duplicate_possible: bool,
               absence_proven: bool) -> tuple[str, str]:
    """Admission for a retry inside a *trusted, already-authorized* context.

    This is a narrowly scoped predicate, NOT the full security gateway: it
    assumes the caller has checked authorization, contract provenance,
    outstanding dispatches, and business invariants. Neither a text assertion
    nor a mutable agent-supplied flag may establish one of these premises.

    The knowledge label and the independent absence proof must agree before
    a fresh-key retry. Unknown or contradictory labels are fail-closed.
    """
    if effect not in _EFFECT_KNOWLEDGE:
        return "BLOCK", "UNRECOGNIZED_EFFECT_KNOWLEDGE"
    if effect == "CONFLICTING_EVIDENCE":
        return "NEED_OBSERVATION", "CONFLICTING_EVIDENCE"
    if effect == "EFFECT_CONFIRMED":
        return "BLOCK", "EFFECT_ALREADY_CONFIRMED"
    if same_key:
        if not dedup_proven or not params_equal:
            return "NEED_OBSERVATION", "RETRY_GUARANTEE_NOT_CERTIFIED"
        if not window_proven:
            return "NEED_OBSERVATION", "IDEMPOTENCY_WINDOW_UNPROVEN"
        if duplicate_possible:
            return "REVIEW", "PRIOR_VIOLATION_POSSIBLE"
        return "ADMIT", "SAME_KEY_RETRY_PROVEN"
    if effect != "ABSENCE_PROVEN" or not absence_proven:
        return "BLOCK", "FRESH_KEY_WITHOUT_PROVEN_ABSENCE"
    if duplicate_possible:
        return "REVIEW", "PRIOR_VIOLATION_POSSIBLE"
    return "ADMIT", "FRESH_KEY_AFTER_PROVEN_ABSENCE"


def validate_timestamp(value: str) -> None:
    """Syntactic, offset-aware timestamp check, not a proof of chronology."""
    if not isinstance(value, str) or datetime.fromisoformat(value).utcoffset() is None:
        raise ValueError("Invalid timestamp")


def validate_text(value: str) -> None:
    """Reject non-text/empty/unencodable identity or display fields."""
    if not isinstance(value, str) or not value:
        raise ValueError("Expected nonempty text")
    value.encode("utf-8")

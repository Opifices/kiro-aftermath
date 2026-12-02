"""Provider boundary. All implementations here are local SQLite simulators.

A real adapter must separately certify identity scope, request correlation, remote
idempotency, observation completeness, temporal bounds and authorization.
Never infer those properties from MCP tool annotations.
"""
from __future__ import annotations

import sqlite3
import json
from dataclasses import dataclass
from uuid import uuid4

from .db import connect
from .core import now_iso
from .contracts import contract_for
from .evidence import valid_effect_fields


class ProviderConflict(Exception):
    """The same remote key was used with different request parameters."""


@dataclass(frozen=True)
class ProviderResult:
    effect_id: str
    created: bool


class MockProvider:
    """Independent *test* database: no real network/API or vendor attestations.

    MOCK_IDEMPOTENT has permanent key deduplication within this local database.
    MOCK_UNSAFE does not deduplicate: Aftermath may dispatch its first operation,
    but must not authorize uncertain retries. Both offer a complete local read
    of their simulated effects. A zero-count read is NOT promoted to real-world
    ABSENCE_PROVEN, because the gateway might have an unresolved send.
    """

    SUPPORTED = {"MOCK_IDEMPOTENT", "MOCK_UNSAFE"}

    def __init__(self, path: str):
        self.path = path

    @staticmethod
    def _effect_rows(con, provider, account, key, token):
        rows = con.execute("SELECT effect_id,request_digest,external_key,correlation_token FROM remote_effects WHERE provider=? AND account=? AND (external_key=? OR correlation_token=?) ORDER BY effect_id", (provider,account,key,token)).fetchall()
        if any(not valid_effect_fields(tuple(row)) for row in rows):
            raise ProviderConflict("RECEIVER_EFFECT_INTEGRITY_FAILURE")
        return rows

    @staticmethod
    def _claim_matches(con, provider, account, key, token, request_digest):
        rows = con.execute("SELECT external_key,correlation_token,request_digest FROM dispatch_claims WHERE provider=? AND account=? AND (external_key=? OR correlation_token=?) LIMIT 2", (provider,account,key,token)).fetchall()
        return len(rows) == 1 and tuple(rows[0]) == (key,token,request_digest)

    def dispatch(self, *, provider: str, account: str, key: str,
                 token: str, request_digest: str, expected_epoch: str | None = None) -> ProviderResult:
        if provider not in self.SUPPORTED:
            raise ValueError("UNSUPPORTED_REAL_PROVIDER")
        with connect(self.path, create=False) as con:
            con.execute("BEGIN IMMEDIATE")
            if expected_epoch is not None:
                epoch = con.execute("SELECT epoch FROM lineage WHERE id=1").fetchone()
                witness = self._claim_matches(con, provider, account, key, token, request_digest)
                if not epoch or epoch[0] != expected_epoch or not witness:
                    raise ProviderConflict("RECEIVER_CONTINUITY_UNPROVEN")
            rows = self._effect_rows(con, provider, account, key, token)
            if expected_epoch is not None and any(tuple(row)[1:] != (request_digest,key,token) for row in rows):
                raise ProviderConflict("RECEIVER_EFFECT_INTEGRITY_FAILURE")
            if provider == "MOCK_IDEMPOTENT":
                row = con.execute(
                    "SELECT effect_id,request_digest,correlation_token FROM remote_effects "
                    "WHERE provider=? AND account=? AND external_key=?",
                    (provider, account, key),
                ).fetchone()
                if row:
                    if row["request_digest"] != request_digest or row["correlation_token"] != token:
                        raise ProviderConflict("PROVIDER_IDEMPOTENCY_KEY_CONFLICT")
                    return ProviderResult(effect_id=row["effect_id"], created=False)
            effect_id = "mock-effect-" + str(uuid4())
            con.execute(
                "INSERT INTO remote_effects (provider,account,external_key,correlation_token,"
                "effect_id,request_digest) VALUES(?,?,?,?,?,?)",
                (provider, account, key, token, effect_id, request_digest),
            )
            return ProviderResult(effect_id=effect_id, created=True)

    def history_matches(self, *, provider, account, key, token, request_digest, observations, attempted, expected_epoch):
        """Check continuity of known evidence against a consistent receiver snapshot.

        This is a local simulator invariant, not rollback-proof external attestation.
        An undetectable coordinated rollback is outside the model.
        """
        try:
            with connect(self.path, create=False) as con:
                con.execute("BEGIN")
                epoch = con.execute("SELECT epoch FROM lineage WHERE id=1").fetchone()
                if not epoch or epoch[0] != expected_epoch:
                    return False
                has_claim = con.execute("SELECT 1 FROM dispatch_claims WHERE provider=? AND account=? AND (external_key=? OR correlation_token=?) LIMIT 1", (provider,account,key,token)).fetchone()
                if (attempted or has_claim) and not self._claim_matches(con,provider,account,key,token,request_digest):
                    return False
                revision = con.execute("SELECT COALESCE(MAX(revision),0) FROM observation_sequence").fetchone()[0]
                live = {tuple(r) for r in self._effect_rows(con,provider,account,key,token)}
                if any(r[1:] != (request_digest,key,token) for r in live):
                    return False
                latest = None
                for row in observations:
                    ev = json.loads(row['evidence_json'])
                    if (row['provider_revision'] > revision or ev['provider_epoch'] != expected_epoch
                            or not con.execute("SELECT 1 FROM observation_sequence WHERE revision=?", (row['provider_revision'],)).fetchone()):
                        return False
                    observed = {(e['effect_id'], e['request_digest'], e['external_key'], e['correlation_token']) for e in ev['effects']}
                    if not observed.issubset(live):
                        return False
                    latest = observed
                if latest and latest != live:
                    return False  # an earlier positive read is stale until a new observation
                return True
        except (sqlite3.Error, ProviderConflict, ValueError, KeyError, TypeError, UnicodeError):
            return False

    @staticmethod
    def _require_epoch(con, expected_epoch):
        if expected_epoch is not None:
            row = con.execute("SELECT epoch FROM lineage WHERE id=1").fetchone()
            if not row or row[0] != expected_epoch:
                raise ProviderConflict("RECEIVER_CONTINUITY_UNPROVEN")

    def prior_dispatch(self, *, provider, account, key, token, expected_epoch=None):
        with connect(self.path, create=False) as con:
            con.execute("BEGIN")
            self._require_epoch(con, expected_epoch)
            return bool(con.execute(
                "SELECT 1 FROM dispatch_claims WHERE provider=? AND account=? AND (external_key=? OR correlation_token=?) UNION ALL "
                "SELECT 1 FROM remote_effects WHERE provider=? AND account=? AND (external_key=? OR correlation_token=?) LIMIT 1",
                (provider, account, key, token, provider, account, key, token)).fetchone())

    def claim_matches(self, *, provider, account, key, token, request_digest, expected_epoch=None):
        with connect(self.path, create=False) as con:
            con.execute("BEGIN")
            self._require_epoch(con, expected_epoch)
            return self._claim_matches(con,provider,account,key,token,request_digest)

    def claim_initial(self, *, provider, account, key, token, request_digest, expected_epoch=None):
        """Independent durable witness; a crash before send may block, never grant a resend."""
        with connect(self.path, create=False) as con:
            con.execute("BEGIN IMMEDIATE")
            self._require_epoch(con, expected_epoch)
            args = (provider, account, key, token)
            if con.execute(
                "SELECT 1 FROM dispatch_claims WHERE provider=? AND account=? AND (external_key=? OR correlation_token=?) UNION ALL "
                "SELECT 1 FROM remote_effects WHERE provider=? AND account=? AND (external_key=? OR correlation_token=?) LIMIT 1",
                args + args).fetchone():
                return False
            con.execute("INSERT INTO dispatch_claims VALUES(?,?,?,?,?)", args + (request_digest,))
            return True

    def observe(self, *, provider: str, account: str, token: str, key: str | None = None) -> dict:
        if provider not in self.SUPPORTED:
            raise ValueError("UNSUPPORTED_REAL_PROVIDER")
        with connect(self.path, create=False) as con:
            # Sequence and read share a transaction; arrival order is irrelevant.
            con.execute("BEGIN IMMEDIATE")
            epoch = con.execute("SELECT epoch FROM lineage WHERE id=1").fetchone()
            if not epoch or not isinstance(epoch[0], str) or not epoch[0]:
                raise ProviderConflict("RECEIVER_CONTINUITY_UNPROVEN")
            rows = self._effect_rows(con,provider,account,key,token)
            revision = con.execute("INSERT INTO observation_sequence DEFAULT VALUES").lastrowid
            observed_at = now_iso()
        return {
            "observed_count": len(rows),
            "effect_ids": [r["effect_id"] for r in rows],
            "effects": [dict(r) for r in rows],
            "provider_revision": revision, "provider_epoch": epoch[0] if epoch else None, "observed_at": observed_at,
            "source": "MOCK_PROVIDER_EXHAUSTIVE_LOCAL_READ",
            "authentic_vendor_attestation": False,
            "complete_for_mock_database": True,
        }

    @classmethod
    def capabilities(cls, provider: str) -> dict:
        if provider not in cls.SUPPORTED:
            return {"provider": provider, "supported": False, "effective_profile": "OBSERVE_ONLY",
                    "reason": "NO_REAL_ADAPTER_INSTALLED", "can_dispatch": False}
        contract = contract_for(provider)
        dedup = contract.receiver_idempotency
        return {
            "provider": provider, "supported": True, "effective_profile": "WRAPPED_RECOVERABLE",
            "contract_status": "DEMO_SIMULATOR_ONLY", "can_dispatch": True,
            "receiver_idempotency": dedup,
            "contract_digest": contract.fingerprint,
            "contract_version": contract.version,
            "retention": "LOCAL_DATABASE_LIFETIME" if dedup else "NONE",
            "query_by_correlation": True,
            "absence_proof": False,
            "external_attestation": False,
            "note": "Capabilities are claims about this test simulator, not a real provider.",
        }

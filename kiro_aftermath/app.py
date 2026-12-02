"""Kiro Aftermath v1.0 — executable, loopback-only reference application.

Designed as an honest demonstration of recoverable operations, not as a
production execution authority. This server does not authenticate real tenants;
headers are explicit DEMO inputs. It never dispatches to real external systems.

Safety properties enforced here:
* Prepare is durable and scoped by tenant/principal/business operation identity.
* The immutable logical request digest is bound to the remote key.
* Admission and MAY_HAVE_BEEN_SENT are committed before simulated dispatch.
* A lost response does not imply an absent remote effect.
* The only retry admitted under uncertainty is a SAME_KEY retry against the
  MOCK_IDEMPOTENT provider, which has permanent deduplication in its own DB.
* Reads/evaluations/proposals never dispatch effects.
* New external-key retries are blocked without a sound absence proof.
* Recovery/handoff/certificates never transfer authorization to another actor.
"""
from __future__ import annotations

import hmac
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import __version__
from .core import derive_binding_id, derive_correlation_id, canonical_bytes, digest, now_iso, safe_retry
from .db import connect, initialize, continuity_ok, probe_lineage_pair
from .impact import Edge, classify_impact
from .providers import MockProvider, ProviderConflict
from .contracts import contract_for
from .evidence import validate_history, validate_observation, validate_operation_history, ordered_attempts
from .json_boundary import strict_json
from .decision import DecisionContext, reduce_inspections
from .core import validate_timestamp, validate_text
from .responses import (Knowledge, Admission, Prepared, DispatchResult, ErrorResponse, Observation, RecoveryPlan, Reconciliation, Timeline, Health, OperationList, RecoveryResult, Contrast, Capabilities, SignedEnvelope, Receipt, CaseCreated, CaseView, Marker, MarkerView, ImpactResponse)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PrepareRequest(StrictModel):
    provider: Literal["MOCK_IDEMPOTENT", "MOCK_UNSAFE"] = "MOCK_IDEMPOTENT"
    account: str = Field(default="mock-account", min_length=1, max_length=120)
    operation_type: Literal["effect.create"] = "effect.create"
    business_operation_id: str = Field(min_length=1, max_length=120)
    payload: dict


class EvaluateRequest(StrictModel):
    operation_id: str
    key_mode: Literal["INITIAL", "SAME_KEY", "FRESH_KEY"] = "INITIAL"


class DispatchRequest(EvaluateRequest):
    simulate_timeout_after_commit: bool = False
    simulate_timeout_before_provider: bool = False


class CaseRequest(StrictModel):
    title: str = Field(min_length=1, max_length=200)
    operation_ids: list[str] = Field(default_factory=list, max_length=100)


class CheckpointRequest(StrictModel):
    marker: str = Field(min_length=1, max_length=200)
    operation_ids: list[str] = Field(default_factory=list, max_length=100)


class HandoffRequest(StrictModel):
    operation_id: str
    expires_in_seconds: int = Field(default=600, ge=30, le=86400)


class GraphEdge(StrictModel):
    source: str
    target: str
    certainty: Literal["PROVEN", "POSSIBLE"] = "POSSIBLE"


class ImpactRequest(StrictModel):
    nodes: list[str] = Field(default_factory=list, max_length=500)
    seeds: list[str] = Field(min_length=1, max_length=500)
    edges: list[GraphEdge] = Field(default_factory=list, max_length=2000)


class DevIdentity(StrictModel):
    tenant: str
    principal: str


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _signed_document(payload: dict, secret: str) -> dict:
    """HMAC only proves demo-server integrity; it is NOT a provider signature."""
    fingerprint = digest(payload)
    mac = hmac.new(secret.encode(), fingerprint.encode(), "sha256").hexdigest()
    return {
        "payload": payload,
        "canonical_subset": "ASCII_KEYS_SAFE_INTS_v1",
        "digest": fingerprint,
        "authenticator_type": "HMAC_SHA256_DEMO_ONLY",
        "authenticator": mac,
        "is_provider_signature": False,
    }


def create_app(db_path: str | None = None, provider_path: str | None = None,
               dev_secret: str | None = None) -> FastAPI:
    ledger_db = db_path or os.getenv("AFTERMATH_DB", "./data/aftermath-v10.sqlite3")
    provider_db = provider_path or os.getenv("AFTERMATH_MOCK_DB", "./data/mock-provider-v10.sqlite3")
    secret = dev_secret or os.getenv("AFTERMATH_DEV_SECRET", "local-demo-token")
    if len(secret) == 0:
        raise ValueError("DEMO_SECRET_REQUIRED")
    initialize(ledger_db, provider_db)
    mock = MockProvider(provider_db)
    # Identity keys survive a change of the demo bearer token. The epoch is
    # a simulator namespace, not secret authentication material. Prefer the
    # surviving receiver epoch when reconstructing an empty ledger.
    with connect(ledger_db, create=False) as local, connect(provider_db, create=False) as remote:
        l_epoch = local.execute("SELECT epoch FROM lineage WHERE id=1").fetchone()
        r_epoch = remote.execute("SELECT epoch FROM lineage WHERE id=1").fetchone()
        signing_row = local.execute("SELECT secret FROM signing_material WHERE id=1").fetchone()
        local_signing_secret = signing_row[0] if signing_row else None
    identity_namespace = (l_epoch or r_epoch or ["unpaired-read-only"])[0]
    explicit_signing_secret = os.getenv("AFTERMATH_DEMO_SIGNING_SECRET")
    signing_secret = explicit_signing_secret or local_signing_secret
    if signing_secret == secret:
        raise ValueError("SIGNING_SECRET_MUST_DIFFER_FROM_BEARER_TOKEN")
    app = FastAPI(
        title="Kiro Aftermath — executable reference subset",
        version=__version__,
        description="Local-only demo. No production identity, security, or real vendor certification.",
        responses={404: {"model": ErrorResponse, "description": "Resource absent or outside demo owner scope"}, 503: {"model": ErrorResponse}, 400: {"model": ErrorResponse}, 401: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    )
    @app.middleware("http")
    async def limit_request(request, call_next):
        if request.method in {"POST", "PUT", "PATCH"}:
            content_length = request.headers.get("content-length")
            if request.headers.get("transfer-encoding") is not None:
                return JSONResponse({"detail": "TRANSFER_ENCODING_UNSUPPORTED: send a fixed Content-Length; chunked bodies are not supported"}, status_code=411)
            if content_length is None:
                return JSONResponse({"detail": "CONTENT_LENGTH_REQUIRED: send a fixed Content-Length; chunked bodies are not supported"}, status_code=411)
            try:
                if not 0 <= int(content_length) <= 262144:
                    return JSONResponse({"detail": "REQUEST_TOO_LARGE"}, status_code=413)
            except ValueError:
                return JSONResponse({"detail": "INVALID_CONTENT_LENGTH"}, status_code=400)
            body = await request.body()
            if len(body) > 262144:
                return JSONResponse({"detail": "REQUEST_TOO_LARGE"}, status_code=413)
            if len(body) != int(content_length):
                return JSONResponse({"detail": "CONTENT_LENGTH_MISMATCH"}, status_code=400)
            if body:
                try:
                    strict_json(body)
                except (ValueError, TypeError, RecursionError, UnicodeError):
                    return JSONResponse({"detail": "INVALID_JSON: UTF-8, unique keys and finite numbers required"}, status_code=400)
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        # Do not echo untrusted input or non-serializable validation context.
        return JSONResponse({"detail": "REQUEST_VALIDATION_FAILED"}, status_code=422)

    @app.exception_handler(ProviderConflict)
    async def provider_conflict(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(sqlite3.OperationalError)
    async def storage_unavailable(request, exc):
        return JSONResponse({"detail": "LOCAL_STORAGE_UNAVAILABLE"}, status_code=503)

    static_dir = Path(__file__).parent / "static"
    app.mount("/assets", StaticFiles(directory=str(static_dir)), name="assets")

    def identity(authorization: str = Header(default=""),
                 x_tenant: str = Header(default="local-tenant"),
                 x_principal: str = Header(default="local-developer")) -> DevIdentity:
        if not hmac.compare_digest(authorization.encode("utf-8"), f"Bearer {secret}".encode("utf-8")):
            raise HTTPException(status_code=401, detail="DEV_TOKEN_INVALID")
        if not x_tenant.strip() or not x_principal.strip():
            raise HTTPException(status_code=422, detail="IDENTITY_REQUIRED")
        if len(x_tenant) > 120 or len(x_principal) > 120:
            raise HTTPException(status_code=422, detail="IDENTITY_TOO_LONG")
        return DevIdentity(tenant=x_tenant, principal=x_principal)

    def signing_key(con):
        """Use a stable configured key, or require intact stored signing material."""
        try:
            validate_text(signing_secret)
            if signing_secret == secret or not signing_secret.strip():
                raise ValueError("Invalid signing secret")
            if not explicit_signing_secret:
                if len(signing_secret) != 64 or any(c not in "0123456789abcdef" for c in signing_secret):
                    raise ValueError("Invalid generated signing material")
                row = con.execute("SELECT secret FROM signing_material WHERE id=1").fetchone()
                if not row or row[0] != signing_secret:
                    raise ValueError("Signing material changed or missing")
        except (ValueError, UnicodeError) as exc:
            raise HTTPException(status_code=409, detail="SIGNING_MATERIAL_UNPROVEN") from exc
        return signing_secret

    def load_operation(con: sqlite3.Connection, tenant: str, op_id: str, principal: str | None = None):
        row = con.execute(
            "SELECT * FROM operations WHERE tenant=? AND operation_id=?",
            (tenant, op_id),
        ).fetchone()
        if not row or (principal is not None and row["principal"] != principal):
            raise HTTPException(status_code=404, detail="OPERATION_NOT_FOUND")
        return row

    def read_knowledge(con: sqlite3.Connection, tenant: str, op_id: str) -> dict:
        rows = con.execute(
            "SELECT * FROM observations WHERE tenant=? AND operation_id=? ORDER BY provider_revision,observation_id",
            (tenant, op_id),
        ).fetchall()
        op = load_operation(con, tenant, op_id)
        related = prepare_readonly(con, tenant, op_id)
        binding, prepared = related["binding"], related["prepared"]
        try:
            events = con.execute("SELECT * FROM events WHERE tenant=? AND operation_id=? ORDER BY rowid", (tenant,op_id)).fetchall()
            validate_timestamp(prepared["prepared_at"])
            validate_operation_history(con, tenant, op_id, op, binding, events)
            historical = validate_history(rows, events, key=binding["external_key"], token=prepared["correlation_token"], request_digest=op["request_digest"])
        except (ValueError, KeyError, TypeError, RecursionError, UnicodeError):
            historical = dict(effect_knowledge="CONFLICTING_EVIDENCE", multiplicity="UNDETERMINED", source="LEDGER_EVIDENCE_INTEGRITY_FAILURE", coverage="SIMULATOR_ONLY", absence_proven=False)
        attempted = con.execute("SELECT 1 FROM attempts WHERE tenant=? AND operation_id=? LIMIT 1", (tenant, op_id)).fetchone() is not None
        valid = historical["source"] != "LEDGER_EVIDENCE_INTEGRITY_FAILURE" and continuity_ok(con, provider_db) and mock.history_matches(
            provider=op["provider"], account=op["account"], key=binding["external_key"],
            token=prepared["correlation_token"], request_digest=op["request_digest"],
            observations=rows, attempted=attempted, expected_epoch=identity_namespace)
        result = {**historical, "historical_knowledge": historical["effect_knowledge"],
                  "historical_multiplicity": historical["multiplicity"],
                  "evidence_validity": "CURRENT_LOCAL_CHECK" if valid else "CONTINUITY_UNPROVEN"}
        if not valid and historical["effect_knowledge"] != "CONFLICTING_EVIDENCE":
            result.update(effect_knowledge="UNKNOWN", multiplicity="UNDETERMINED", source="HISTORICAL_EVIDENCE_NOT_CURRENT")
        return result

    def append_event(con: sqlite3.Connection, tenant: str, op_id: str, kind: str, details: dict):
        con.execute(
            "INSERT INTO events (tenant,event_id,operation_id,event_type,evidence_digest,occurred_at,details_json) "
            "VALUES(?,?,?,?,?,?,?)",
            (tenant, str(uuid4()), op_id, kind, digest(details), now_iso(), json.dumps(details, sort_keys=True)),
        )

    def prepare_readonly(con: sqlite3.Connection, tenant: str, op_id: str) -> dict:
        prepared = con.execute(
            "SELECT * FROM prepared_effects WHERE tenant=? AND operation_id=?",
            (tenant, op_id),
        ).fetchone()
        bindings = con.execute(
            "SELECT * FROM idempotency_bindings WHERE tenant=? AND operation_id=? LIMIT 2",
            (tenant, op_id),
        ).fetchall()
        binding = bindings[0] if len(bindings) == 1 else None
        op = load_operation(con, tenant, op_id)
        if prepared is None or binding is None:
            raise HTTPException(status_code=409, detail="LEDGER_BINDING_INTEGRITY_FAILURE")
        contract_row = con.execute("SELECT contract_digest FROM operation_contracts WHERE tenant=? AND operation_id=?", (tenant,op_id)).fetchone()
        try:
            for field in ("tenant", "operation_id", "principal", "provider", "account", "operation_type", "business_operation_id", "request_digest"):
                validate_text(op[field])
            validate_text(binding["binding_id"])
            contract = contract_for(op["provider"])
            payload = strict_json(op["payload_json"])
            if not isinstance(payload, dict) or op["operation_type"] != contract.operation:
                raise ValueError("Invalid persisted payload or operation type")
            scope = {"provider": op["provider"], "account": op["account"],
                     "type": op["operation_type"], "business_operation_id": op["business_operation_id"], "payload": payload}
            if len(canonical_bytes(scope)) > 65536:
                raise ValueError("Persisted payload exceeds limit")
            expected = digest(scope)
            expected_key = derive_binding_id(identity_namespace, tenant, op["provider"], op["account"], op["operation_type"], op["business_operation_id"])
            expected_token = derive_correlation_id(identity_namespace, expected_key)
        except (ValueError, KeyError, TypeError, RecursionError, UnicodeError) as exc:
            raise HTTPException(status_code=409, detail="LEDGER_BINDING_INTEGRITY_FAILURE") from exc
        if not contract_row or contract_row[0] != contract.fingerprint:
            raise HTTPException(status_code=409, detail="CONTRACT_BINDING_UNPROVEN")
        if (expected != op["request_digest"] or expected != binding["request_digest"] or expected != prepared["request_digest"] or binding["provider"] != op["provider"] or binding["account"] != op["account"] or binding["external_key"] != expected_key or prepared["correlation_token"] != expected_token or prepared["principal"] != op["principal"] or prepared["business_operation_id"] != op["business_operation_id"]):
            raise HTTPException(status_code=409, detail="LEDGER_BINDING_INTEGRITY_FAILURE")
        return {"prepared": prepared, "binding": binding}

    def decision_context(con, tenant, op_id, *, inspections=1, earlier=()):
        """One local transaction, bounded independent receiver inspections.

        Plan probes preserve the previous three-read fault boundary, but both
        policies now consume one immutable reduced context, not separate reads.
        No later read in this request can upgrade an invalid inspection.
        """
        op = load_operation(con, tenant, op_id)
        related = prepare_readonly(con, tenant, op_id)
        binding, prepared = related["binding"], related["prepared"]
        states = tuple(r[0] for r in con.execute("SELECT state FROM attempts WHERE tenant=? AND operation_id=?", (tenant,op_id)))
        # Read witness status between the first and final probes. Do not query
        # the receiver at all after constructing the immutable policy context.
        snapshots = list(earlier)
        prior, claim = False, bool(states)
        args = dict(provider=op["provider"], account=op["account"], key=binding["external_key"], token=prepared["correlation_token"], expected_epoch=identity_namespace)
        for _ in range(inspections):
            k = read_knowledge(con, tenant, op_id)
            if k["evidence_validity"] == "CURRENT_LOCAL_CHECK":
                try:
                    if states:
                        if not mock.claim_matches(**args, request_digest=binding["request_digest"]):
                            claim = False
                            k = {**k, "evidence_validity": "CONTINUITY_UNPROVEN"}
                    else:
                        prior = mock.prior_dispatch(**args) or prior
                except (sqlite3.Error, ProviderConflict):
                    k = {**k, "evidence_validity": "CONTINUITY_UNPROVEN"}
            snapshots.append(k)
        k = reduce_inspections(tuple(snapshots))
        return DecisionContext(op_id, op["provider"], k, states, prior, claim)

    def evaluate_op(con, tenant, op_id, key_mode):
        return decision_context(con, tenant, op_id).evaluate(key_mode)

    def observe_internal(tenant: str, operation_id: str, principal: str) -> dict:
        with connect(ledger_db, create=False) as con:
            op = load_operation(con, tenant, operation_id, principal)
            related = prepare_readonly(con, tenant, operation_id)
            prep, binding = related["prepared"], related["binding"]
        try:
            observation = mock.observe(provider=op["provider"], account=op["account"],
                token=prep["correlation_token"], key=binding["external_key"])
        except ProviderConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except sqlite3.Error as exc:
            raise HTTPException(status_code=503, detail="RECEIVER_STORAGE_UNAVAILABLE") from exc
        if observation["provider_epoch"] != identity_namespace:
            raise HTTPException(status_code=409, detail="RECEIVER_CONTINUITY_UNPROVEN")
        n = observation["observed_count"]
        mismatch = not validate_observation(observation, key=binding["external_key"], token=prep["correlation_token"], request_digest=op["request_digest"])
        kind = "CONFLICTING_EVIDENCE" if mismatch else "EFFECT_CONFIRMED" if n else "UNKNOWN"
        observation_id = str(uuid4())
        observation["observation_id"] = observation_id
        with connect(ledger_db, create=False) as con:
            con.execute("BEGIN IMMEDIATE")
            current = load_operation(con, tenant, operation_id, principal)
            current_binding = prepare_readonly(con, tenant, operation_id)
            if (current["request_digest"] != op["request_digest"] or
                    current_binding["binding"]["binding_id"] != binding["binding_id"] or
                    current_binding["binding"]["external_key"] != binding["external_key"] or
                    current_binding["prepared"]["correlation_token"] != prep["correlation_token"]):
                raise HTTPException(status_code=409, detail="LEDGER_BINDING_INTEGRITY_FAILURE")
            con.execute(
                "INSERT INTO observations (tenant,observation_id,operation_id,outcome,observed_count,source,observed_at,provider_revision,evidence_json) VALUES(?,?,?,?,?,?,?,?,?)",
                (tenant, observation_id, operation_id, kind, n, observation["source"], observation["observed_at"], observation["provider_revision"], json.dumps(observation, sort_keys=True)),
            )
            append_event(con, tenant, operation_id, "PROVIDER_OBSERVATION", observation)
            knowledge = read_knowledge(con, tenant, operation_id)
        return {"operation_id": operation_id, **observation, **knowledge}

    def timeline_internal(con: sqlite3.Connection, tenant: str, op_id: str):
        load_operation(con, tenant, op_id)
        if read_knowledge(con, tenant, op_id)["source"] == "LEDGER_EVIDENCE_INTEGRITY_FAILURE":
            raise HTTPException(status_code=409, detail="LEDGER_EVIDENCE_INTEGRITY_FAILURE")
        events = [dict(r) for r in con.execute(
            "SELECT event_id,event_type,evidence_digest,occurred_at,details_json "
            "FROM events WHERE tenant=? AND operation_id=? ORDER BY rowid",
            (tenant, op_id),
        ).fetchall()]
        for event in events:
            event["details"] = strict_json(event.pop("details_json"))
            event["digest_valid"] = digest(event["details"]) == event["evidence_digest"]
            event["observation_id"] = event["details"].get("observation_id")
        attempts = [{k: r[k] for k in ("attempt_id", "state", "created_at", "updated_at")}
                    for r in ordered_attempts(con, tenant, op_id)]
        observations = [dict(r) for r in con.execute(
            "SELECT observation_id,outcome,observed_count,source,observed_at,provider_revision,evidence_json "
            "FROM observations WHERE tenant=? AND operation_id=? ORDER BY provider_revision,observation_id",
            (tenant, op_id),
        ).fetchall()]
        for row in observations:
            row["evidence"] = strict_json(row.pop("evidence_json"))
        decisions = [dict(r) for r in con.execute("SELECT decision_id,action,verdict,reason_code,action_digest,created_at FROM decisions WHERE tenant=? AND operation_id=? ORDER BY rowid", (tenant,op_id))]
        return {"operation_id": op_id, "events": events,
                "attempts": attempts, "observations": observations, "decisions": decisions}

    def recovery_proposal(con: sqlite3.Connection, tenant: str, op_id: str, *, earlier=()) -> dict:
        op = load_operation(con, tenant, op_id)
        context = decision_context(con, tenant, op_id, inspections=3, earlier=earlier)
        k = context.knowledge
        same = context.evaluate("SAME_KEY")
        initial = context.evaluate("INITIAL")
        if k["evidence_validity"] != "CURRENT_LOCAL_CHECK":
            suggested = ["OBSERVE", "HUMAN_HANDOFF", "ABSTAIN"]
        elif (k["effect_knowledge"] == "CONFLICTING_EVIDENCE" or
                k["multiplicity"] == "MULTIPLE"):
            suggested = ["OBSERVE", "HUMAN_HANDOFF", "ABSTAIN"]
        elif k["effect_knowledge"] == "EFFECT_CONFIRMED":
            suggested = ["VERIFY_BUSINESS_OBLIGATIONS", "CONTINUE_WITH_EXISTING_EFFECT"]
        elif initial["reason_code"] == "PRIOR_DISPATCH_WITNESS":
            suggested = ["OBSERVE", "RECOVER_ORPHANED_DISPATCH_CLAIM", "REEVALUATE", "HUMAN_HANDOFF"]
        elif same["verdict"] == "ADMIT":
            suggested = ["OBSERVE", "RETRY_SAME_KEY_AFTER_RECHECK"]
        elif initial["verdict"] == "ADMIT":
            suggested = ["DISPATCH_INITIAL"]
        else:
            suggested = ["OBSERVE", "HUMAN_HANDOFF", "ABSTAIN"]
        return {
            "operation_id": op_id, "provider": op["provider"],
            "effect_knowledge": k["effect_knowledge"],
            "evidence_validity": k["evidence_validity"],
            "proposal": suggested, "execute_automatically": False,
            "does_not_authorize_dispatch": True,
            "same_key_evaluation": same,
            "residual_obligations": ["VERIFY_EXTERNAL_EFFECT_AND_BUSINESS_GOAL"],
            "scope": "LOCAL_SIMULATOR_ONLY",
        }

    @app.get("/healthz", response_model=Health)
    def healthz():
        """Bounded unauthenticated liveness/pairing check; never authorizes dispatch."""
        paired = probe_lineage_pair(ledger_db, provider_db, identity_namespace)
        return {"status": "ok" if paired else "review_required",
                "mode": "REFERENCE_MOCK_ONLY", "version": __version__,
                "paired_lineage_matches": paired,
                "scope": "LINEAGE_PAIR_ONLY", "operation_evidence_checked": False}

    @app.get("/demo", include_in_schema=False)
    def demo():
        return FileResponse(static_dir / "index.html")

    @app.post("/v1/demo/contrast", response_model=Contrast)
    def demo_contrast(who: DevIdentity = Depends(identity)):
        """Isolated simulated baseline: same lost response, different safeguards.

        Deliberately naive behavior is confined to independent temporary mock
        databases; it never mutates the active ledger or uses a real API.
        This is NOT a comparison against a production-grade alternative.
        """
        with TemporaryDirectory(prefix="aftermath-contrast-") as folder:
            sandbox = Path(folder)
            initialize(str(sandbox / "ledger.sqlite3"), str(sandbox / "provider.sqlite3"))
            receiver = MockProvider(str(sandbox / "provider.sqlite3"))
            marker = "contrast-single-logical-operation"
            request_fingerprint = digest({"scenario": marker, "tenant": who.tenant})
            first = receiver.dispatch(provider="MOCK_UNSAFE", account="naive",
                key="naive-first", token=marker, request_digest=request_fingerprint)
            repeated = receiver.dispatch(provider="MOCK_UNSAFE", account="naive",
                key="naive-new-key", token=marker, request_digest=request_fingerprint)
            naive = receiver.observe(provider="MOCK_UNSAFE", account="naive", token=marker)
            protected_first = receiver.dispatch(provider="MOCK_UNSAFE", account="guarded",
                key="guarded-first", token=marker, request_digest=request_fingerprint)
            verdict, reason = safe_retry(effect="UNKNOWN", same_key=False,
                dedup_proven=False, params_equal=True, window_proven=False,
                duplicate_possible=False, absence_proven=False)
            # The rejected retry is NEVER dispatched.
            assert verdict != "ADMIT", "A fresh-key retry is unsafe under ambiguity"
            guarded = receiver.observe(provider="MOCK_UNSAFE", account="guarded", token=marker)
            stable_first = receiver.dispatch(provider="MOCK_IDEMPOTENT", account="dedup",
                key="stable-key", token=marker, request_digest=request_fingerprint)
            stable_repeat = receiver.dispatch(provider="MOCK_IDEMPOTENT", account="dedup",
                key="stable-key", token=marker, request_digest=request_fingerprint)
            stable = receiver.observe(provider="MOCK_IDEMPOTENT", account="dedup", token=marker)
        return {
            "scope": "ISOLATED_LOCAL_SIMULATION_ONLY",
            "scenario": "First request committed; acknowledgement lost; operator considers retry",
            "not_a_real_vendor_comparison": True,
            "comparisons": [
                {"id": "naive", "title": "Naive new-key retry",
                 "remote_effects": naive["observed_count"], "retry_executed": repeated.created,
                 "decision": "RETRIED_WITH_NEW_KEY", "risk": "DUPLICATE_EFFECT_CREATED"},
                {"id": "guarded", "title": "Aftermath with non-idempotent mock",
                 "remote_effects": guarded["observed_count"], "retry_executed": False,
                 "decision": verdict, "reason_code": reason, "risk": "UNKNOWN_REMAINS; NO_NEW_MUTATION"},
                {"id": "dedup", "title": "Receiver-enforced same-key retry",
                 "remote_effects": stable["observed_count"],
                 "retry_executed": True, "created_second_effect": stable_repeat.created,
                 "decision": "RETRIED_SAME_KEY", "risk": "MOCK_DEDUPLICATION_ENFORCED"},
            ],
        }

    @app.get("/v1/providers/{provider}/capabilities", response_model=Capabilities)
    def capabilities(provider: str, who: DevIdentity = Depends(identity)):
        return MockProvider.capabilities(provider)

    @app.post("/v1/operations/prepare", response_model=Prepared)
    def prepare(req: PrepareRequest, who: DevIdentity = Depends(identity)):
        scope = {"provider": req.provider, "account": req.account,
                 "type": req.operation_type, "business_operation_id": req.business_operation_id,
                 "payload": req.payload}
        try:
            if len(canonical_bytes(scope)) > 65536:
                raise ValueError("Payload exceeds 64 KiB")
            request_digest = digest(scope)
        except (TypeError, ValueError, RecursionError, UnicodeError) as exc:
            raise HTTPException(status_code=422, detail="CANONICAL_PAYLOAD_INVALID") from exc
        with connect(ledger_db, create=False) as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute(
                "SELECT * FROM operations WHERE tenant=? AND principal=? AND business_operation_id=?",
                (who.tenant, who.principal, req.business_operation_id),
            ).fetchone()
            if row:
                if row["request_digest"] != request_digest:
                    raise HTTPException(status_code=409,
                                        detail="BUSINESS_ID_REUSED_WITH_DIFFERENT_PARAMETERS")
                op_id = row["operation_id"]
                related = prepare_readonly(con, who.tenant, op_id)
                return {
                    "operation_id": op_id,
                    "binding_id": related["binding"]["binding_id"],
                    "correlation_token": related["prepared"]["correlation_token"],
                    "external_key": related["binding"]["external_key"],
                    "request_digest": request_digest, "replayed": True,
                }
            other = con.execute(
                "SELECT 1 FROM operations WHERE tenant=? AND provider=? AND account=? "
                "AND operation_type=? AND business_operation_id=?",
                (who.tenant, req.provider, req.account,
                 req.operation_type, req.business_operation_id),
            ).fetchone()
            if other:
                raise HTTPException(status_code=409, detail="BUSINESS_OPERATION_ALREADY_RESERVED")
            op_id, binding_id = str(uuid4()), str(uuid4())
            ext_key = derive_binding_id(
                identity_namespace, who.tenant, req.provider, req.account,
                req.operation_type, req.business_operation_id,
            )
            token = derive_correlation_id(identity_namespace, ext_key)
            created_at = now_iso()
            con.execute(
                "INSERT INTO operations VALUES(?,?,?,?,?,?,?,?,?,?)",
                (who.tenant, op_id, who.principal, req.provider, req.account,
                 req.operation_type, req.business_operation_id, request_digest,
                 json.dumps(req.payload, sort_keys=True), created_at),
            )
            con.execute(
                "INSERT INTO prepared_effects VALUES(?,?,?,?,?,?,?)",
                (who.tenant, op_id, who.principal, req.business_operation_id,
                 request_digest, token, created_at),
            )
            con.execute(
                "INSERT INTO idempotency_bindings VALUES(?,?,?,?,?,?,?)",
                (who.tenant, binding_id, op_id, req.provider, req.account,
                 ext_key, request_digest),
            )
            con.execute("INSERT INTO operation_contracts VALUES(?,?,?)", (who.tenant,op_id,contract_for(req.provider).fingerprint))
            append_event(con, who.tenant, op_id, "PREPARED", {**scope, "contract_digest": contract_for(req.provider).fingerprint})
            return {"operation_id": op_id, "binding_id": binding_id,
                    "correlation_token": token, "external_key": ext_key,
                    "request_digest": request_digest, "replayed": False}

    @app.get("/v1/operations", response_model=OperationList)
    def list_operations(who: DevIdentity = Depends(identity)) -> dict:
        with connect(ledger_db, create=False) as con:
            con.execute("BEGIN")
            rows = con.execute("SELECT operation_id,business_operation_id,provider,created_at FROM operations WHERE tenant=? AND principal=? ORDER BY created_at DESC LIMIT 100", (who.tenant, who.principal)).fetchall()
            items = []
            for row in rows:
                # Preserve visibility of a damaged record without letting an
                # unrepresentable SQLite BLOB break every other inbox entry.
                display = dict(row)
                invalid_display = False
                for field in ("operation_id", "business_operation_id", "provider", "created_at"):
                    try:
                        validate_text(row[field])
                    except (ValueError, UnicodeError):
                        invalid_display = True
                        display[field] = "[unverified " + field + "]"
                try:
                    if invalid_display:
                        raise HTTPException(status_code=409, detail="LEDGER_BINDING_INTEGRITY_FAILURE")
                    k = read_knowledge(con, who.tenant, row["operation_id"])
                except HTTPException as exc:
                    if exc.status_code != 409 or exc.detail not in ("LEDGER_BINDING_INTEGRITY_FAILURE", "CONTRACT_BINDING_UNPROVEN"):
                        raise
                    k = dict(effect_knowledge="UNKNOWN", multiplicity="UNDETERMINED", source=exc.detail,
                             coverage="SIMULATOR_ONLY", absence_proven=False, historical_knowledge="UNKNOWN",
                             historical_multiplicity="UNDETERMINED", evidence_validity="CONTINUITY_UNPROVEN")
                if k["source"] in ("LEDGER_EVIDENCE_INTEGRITY_FAILURE", "LEDGER_BINDING_INTEGRITY_FAILURE", "CONTRACT_BINDING_UNPROVEN"):
                    transport = "UNVERIFIED"
                else:
                    attempts = ordered_attempts(con, who.tenant, row["operation_id"])
                    transport = attempts[-1]["state"] if attempts else "PREPARED"
                items.append({**display, **k, "transport_state": transport})
            return {"operations": items, "limit": 100}

    @app.get("/v1/operations/{operation_id}/knowledge", response_model=Knowledge)
    def knowledge(operation_id: str, who: DevIdentity = Depends(identity)):
        with connect(ledger_db, create=False) as con:
            con.execute("BEGIN")
            load_operation(con, who.tenant, operation_id, who.principal)
            return {"operation_id": operation_id,
                    **read_knowledge(con, who.tenant, operation_id)}

    @app.get("/v1/operations/{operation_id}/timeline", response_model=Timeline)
    def timeline(operation_id: str, who: DevIdentity = Depends(identity)):
        with connect(ledger_db, create=False) as con:
            con.execute("BEGIN")
            load_operation(con, who.tenant, operation_id, who.principal)
            return timeline_internal(con, who.tenant, operation_id)

    @app.post("/v1/actions/evaluate", response_model=Admission)
    def evaluate(req: EvaluateRequest, who: DevIdentity = Depends(identity)):
        with connect(ledger_db, create=False) as con:
            con.execute("BEGIN")
            load_operation(con, who.tenant, req.operation_id, who.principal)
            return evaluate_op(con, who.tenant, req.operation_id, req.key_mode)

    def finalize_attempt(tenant: str, op_id: str, attempt_id: str, outcome: str) -> str:
        with connect(ledger_db, create=False) as con:
            con.execute("BEGIN IMMEDIATE")
            changed = con.execute(
                "UPDATE attempts SET state=?,updated_at=? WHERE tenant=? AND operation_id=? AND attempt_id=? AND state='MAY_HAVE_BEEN_SENT'",
                (outcome, now_iso(), tenant, op_id, attempt_id),
            )
            if not changed.rowcount:
                current = con.execute("SELECT state FROM attempts WHERE tenant=? AND operation_id=? AND attempt_id=?", (tenant, op_id, attempt_id)).fetchone()
                if current is None or current["state"] != "CHANNEL_TIMEOUT":
                    raise HTTPException(status_code=409, detail="LEDGER_EVIDENCE_INTEGRITY_FAILURE")
            append_event(con, tenant, op_id,
                         outcome if changed.rowcount else "LATE_TRANSPORT_OUTCOME",
                         {"attempt_id": attempt_id, "transport_outcome": outcome})
            return outcome if changed.rowcount else "CHANNEL_TIMEOUT"

    @app.post("/v1/actions/dispatch", response_model=DispatchResult)
    def dispatch(req: DispatchRequest, who: DevIdentity = Depends(identity)):
        if req.simulate_timeout_after_commit and req.simulate_timeout_before_provider:
            raise HTTPException(status_code=422, detail="INCOMPATIBLE_FAULT_MODES")
        with connect(ledger_db, create=False) as con:
            con.execute("BEGIN IMMEDIATE")
            load_operation(con, who.tenant, req.operation_id, who.principal)
            verdict = evaluate_op(con, who.tenant, req.operation_id, req.key_mode)
            if verdict["verdict"] != "ADMIT":
                decision_id = str(uuid4())
                action_digest = digest(req.model_dump())
                con.execute("INSERT INTO decisions VALUES(?,?,?,?,?,?,?,?)", (who.tenant, decision_id, req.operation_id, req.key_mode, verdict["verdict"], verdict["reason_code"], action_digest, now_iso()))
                append_event(con, who.tenant, req.operation_id, "DISPATCH_DENIED", {**verdict, "witness_version": 2, "decision_id": decision_id, "action_digest": action_digest})
                con.commit()
                raise HTTPException(status_code=409, detail=verdict)
            op = load_operation(con, who.tenant, req.operation_id)
            related = prepare_readonly(con, who.tenant, req.operation_id)
            binding, prepared = related["binding"], related["prepared"]
            if req.key_mode == "INITIAL" and not mock.claim_initial(provider=op["provider"], account=op["account"], key=binding["external_key"], token=prepared["correlation_token"], request_digest=binding["request_digest"], expected_epoch=identity_namespace):
                raise HTTPException(status_code=409, detail="PRIOR_DISPATCH_WITNESS")
            attempt_id = str(uuid4())
            act = {"operation_id": req.operation_id, "key_mode": req.key_mode,
                   "binding_id": binding["binding_id"], "request_digest": op["request_digest"]}
            # The durable ADMIT and send barrier are in the same local transaction.
            decision_id = str(uuid4())
            ordinal = con.execute("SELECT count(*) FROM attempts WHERE tenant=? AND operation_id=?", (who.tenant, req.operation_id)).fetchone()[0] + 1
            con.execute(
                "INSERT INTO decisions VALUES(?,?,?,?,?,?,?,?)",
                (who.tenant, decision_id, req.operation_id, req.key_mode,
                 "ADMIT", verdict["reason_code"], digest(act), now_iso()),
            )
            stamp = now_iso()
            con.execute(
                "INSERT INTO attempts (tenant,attempt_id,operation_id,binding_id,state,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?)",
                (who.tenant, attempt_id, req.operation_id,
                 binding["binding_id"], "MAY_HAVE_BEEN_SENT", stamp, stamp),
            )
            append_event(con, who.tenant, req.operation_id,
                         "MAY_HAVE_BEEN_SENT", {"attempt_id": attempt_id, "witness_version": 2, "decision_id": decision_id, "ordinal": ordinal, "action": req.key_mode, "reason_code": verdict["reason_code"], "action_digest": digest(act)})
        # Commit has finished. This simulated external call is an independent DB.
        # If interrupted here, status remains MAY_HAVE_BEEN_SENT and UNKNOWN.
        provider_result = None
        dispatch_state = "CHANNEL_TIMEOUT"
        if not req.simulate_timeout_before_provider:
            try:
                provider_result = mock.dispatch(
                    provider=op["provider"], account=op["account"],
                    key=binding["external_key"], token=prepared["correlation_token"],
                    request_digest=binding["request_digest"], expected_epoch=identity_namespace,
                )
                dispatch_state = ("CHANNEL_TIMEOUT" if req.simulate_timeout_after_commit
                                  else "RESPONSE_RECEIVED")
            except ProviderConflict as exc:
                dispatch_state = "TRANSPORT_ERROR"
                # A late conflict is recorded without overwriting recovery.
                finalize_attempt(who.tenant, req.operation_id, attempt_id, dispatch_state)
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            except (sqlite3.Error, OSError):
                dispatch_state = "TRANSPORT_ERROR"
        dispatch_state = finalize_attempt(who.tenant, req.operation_id, attempt_id, dispatch_state)
        return {
            "operation_id": req.operation_id, "attempt_id": attempt_id,
            "dispatch_state": dispatch_state, "effect_knowledge": "UNKNOWN",
            "provider_result_exposed": dispatch_state == "RESPONSE_RECEIVED",
            "mock_provider_created_effect": (
                provider_result.created if dispatch_state == "RESPONSE_RECEIVED" and provider_result else None
            ),
            "warning": "Mock effect is not externally attested; request an observation.",
        }

    @app.post("/v1/operations/{operation_id}/mark-uncertain", response_model=RecoveryResult)
    def mark_uncertain(operation_id: str, who: DevIdentity = Depends(identity)):
        """Local demo only: recover a stranded send barrier after a lost worker.

        This does NOT prove the request failed or stop an old remote request.
        It merely releases a local in-flight gate so retry admission can again
        be decided from the receiver's guarantee. Unsafe receivers still block.
        """
        with connect(ledger_db, create=False) as con:
            con.execute("BEGIN IMMEDIATE")
            load_operation(con, who.tenant, operation_id, who.principal)
            if read_knowledge(con, who.tenant, operation_id)["source"] == "LEDGER_EVIDENCE_INTEGRITY_FAILURE":
                raise HTTPException(status_code=409, detail="LEDGER_EVIDENCE_INTEGRITY_FAILURE")
            rows = con.execute(
                "SELECT attempt_id FROM attempts WHERE tenant=? AND operation_id=? "
                "AND state='MAY_HAVE_BEEN_SENT'",
                (who.tenant, operation_id),
            ).fetchall()
            recovered_claim = False
            if not rows and not con.execute("SELECT 1 FROM attempts WHERE tenant=? AND operation_id=?", (who.tenant, operation_id)).fetchone():
                op = load_operation(con, who.tenant, operation_id)
                related = prepare_readonly(con, who.tenant, operation_id)
                binding, prep = related["binding"], related["prepared"]
                k = read_knowledge(con, who.tenant, operation_id)
                if k["evidence_validity"] == "CURRENT_LOCAL_CHECK" and mock.claim_matches(provider=op["provider"], account=op["account"], key=binding["external_key"], token=prep["correlation_token"], request_digest=op["request_digest"], expected_epoch=identity_namespace):
                    attempt_id = str(uuid4())
                    stamp = now_iso()
                    con.execute("INSERT INTO attempts VALUES(?,?,?,?,?,?,?)", (who.tenant, attempt_id, operation_id, binding["binding_id"], "CHANNEL_TIMEOUT", stamp, stamp))
                    append_event(con, who.tenant, operation_id, "ORPHANED_DISPATCH_CLAIM_RECOVERED", {"attempt_id": attempt_id, "absence_proven": False, "witness_version": 2, "ordinal": 1})
                    recovered_claim = True
            for row in rows:
                con.execute(
                    "UPDATE attempts SET state='CHANNEL_TIMEOUT',updated_at=? "
                    "WHERE tenant=? AND attempt_id=? AND state='MAY_HAVE_BEEN_SENT'",
                    (now_iso(), who.tenant, row["attempt_id"]),
                )
                append_event(con, who.tenant, operation_id,
                             "UNCERTAIN_AFTER_GATEWAY_INTERRUPTION",
                             {"attempt_id": row["attempt_id"]})
            return {"operation_id": operation_id, "reclassified_attempts": len(rows), "orphaned_claim_recovered": recovered_claim,
                    "effect_knowledge": read_knowledge(con, who.tenant, operation_id)["effect_knowledge"],
                    "absence_proven": False, "is_remote_cancellation": False}

    @app.post("/v1/operations/{operation_id}/observe", response_model=Observation)
    def observe(operation_id: str, who: DevIdentity = Depends(identity)):
        return observe_internal(who.tenant, operation_id, who.principal)

    @app.post("/v1/operations/{operation_id}/reconcile", response_model=Reconciliation)
    def reconcile(operation_id: str, who: DevIdentity = Depends(identity)):
        observed = observe_internal(who.tenant, operation_id, who.principal)
        with connect(ledger_db, create=False) as con:
            con.execute("BEGIN")
            load_operation(con, who.tenant, operation_id, who.principal)
            proposal = recovery_proposal(con, who.tenant, operation_id, earlier=(observed,))
        return {"observation": observed, "recovery": proposal,
                "remote_mutation_performed": False}

    @app.get("/v1/operations/{operation_id}/recovery-plan", response_model=RecoveryPlan)
    def recovery_plan(operation_id: str, who: DevIdentity = Depends(identity)):
        with connect(ledger_db, create=False) as con:
            con.execute("BEGIN")
            load_operation(con, who.tenant, operation_id, who.principal)
            return recovery_proposal(con, who.tenant, operation_id)

    @app.get("/v1/operations/{operation_id}/receipt", response_model=Receipt)
    def receipt(operation_id: str, who: DevIdentity = Depends(identity)):
        with connect(ledger_db, create=False) as con:
            con.execute("BEGIN")
            load_operation(con, who.tenant, operation_id, who.principal)
            key = signing_key(con)
            payload = {
                "operation_id": operation_id, "tenant": who.tenant,
                "knowledge": read_knowledge(con, who.tenant, operation_id),
                "events_count": con.execute(
                    "SELECT COUNT(*) AS n FROM events WHERE tenant=? AND operation_id=?",
                    (who.tenant, operation_id),
                ).fetchone()["n"],
                "issued_at": now_iso(),
                "scope": "SIMULATED_PROVIDER_LEDGER_ONLY",
            }
        # Backwards compatible 'receipt' response plus a strongly scoped MAC.
        return {"receipt": payload, **_signed_document(payload, key)}

    def checked_members(con, who, members, error):
        try:
            if (not isinstance(members, list) or len(members) > 100 or
                    any(not isinstance(x, str) or not x or len(x) > 120 for x in members) or
                    len(set(members)) != len(members)):
                raise ValueError("Invalid member list")
            for op_id in members:
                load_operation(con, who.tenant, op_id, who.principal)
        except (ValueError, TypeError, UnicodeError, HTTPException) as exc:
            raise HTTPException(status_code=409, detail=error) from exc
        return sorted(members)

    def aggregate_payload(kind, row, members):
        return dict(version=1, kind=kind, tenant=row["tenant"], principal=row["principal"],
                    aggregate_id=row["case_id" if kind == "case" else "checkpoint_id"],
                    label=row["title" if kind == "case" else "marker"], created_at=row["created_at"],
                    operation_ids=members)

    def store_membership(con, kind, row, members):
        payload = aggregate_payload(kind, row, members)
        con.execute("INSERT INTO aggregate_witnesses VALUES(?,?,?,?)",
                    (row["tenant"],kind,payload["aggregate_id"],digest(payload)))

    def membership_status(con, kind, row, members):
        error = "CASE_INTEGRITY_FAILURE" if kind == "case" else "CHECKPOINT_INTEGRITY_FAILURE"
        try:
            validate_timestamp(row["created_at"])
            payload = aggregate_payload(kind,row,members)
            fingerprint = digest(payload)
        except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
            raise HTTPException(status_code=409, detail=error) from exc
        witness = con.execute("SELECT membership_digest FROM aggregate_witnesses WHERE tenant=? AND kind=? AND aggregate_id=?",
                              (row["tenant"],kind,payload["aggregate_id"])).fetchone()
        if witness is None:
            return "ORIGINAL_MEMBERSHIP_UNVERIFIED"
        if witness[0] != fingerprint:
            raise HTTPException(status_code=409, detail=error)
        return "LOCAL_MEMBERSHIP_MATCH"

    def read_case_members(con, who, case_id):
        case = con.execute("SELECT * FROM cases WHERE tenant=? AND case_id=?", (who.tenant,case_id)).fetchone()
        if not case or case["principal"] != who.principal:
            raise HTTPException(status_code=404, detail="CASE_NOT_FOUND")
        members = checked_members(con, who, [r[0] for r in con.execute("SELECT operation_id FROM case_operations WHERE tenant=? AND case_id=? LIMIT 101", (who.tenant,case_id))], "CASE_INTEGRITY_FAILURE")
        return case, members, membership_status(con,"case",case,members)

    @app.post("/v1/cases/open", response_model=CaseCreated)
    def open_case(req: CaseRequest, who: DevIdentity = Depends(identity)):
        with connect(ledger_db, create=False) as con:
            con.execute("BEGIN IMMEDIATE")
            for op_id in set(req.operation_ids):
                load_operation(con, who.tenant, op_id, who.principal)
            case_id = str(uuid4())
            con.execute("INSERT INTO cases VALUES(?,?,?,?,?)",
                        (who.tenant, case_id, who.principal, req.title, now_iso()))
            for op_id in set(req.operation_ids):
                con.execute("INSERT INTO case_operations VALUES(?,?,?)",
                            (who.tenant, case_id, op_id))
            row = con.execute("SELECT * FROM cases WHERE tenant=? AND case_id=?", (who.tenant,case_id)).fetchone()
            store_membership(con, "case", row, sorted(set(req.operation_ids)))
        return {"case_id": case_id, "title": req.title,
                "operation_ids": sorted(set(req.operation_ids))}

    @app.get("/v1/cases/{case_id}", response_model=CaseView)
    def get_case(case_id: str, who: DevIdentity = Depends(identity)):
        with connect(ledger_db, create=False) as con:
            con.execute("BEGIN")
            row, opids, membership = read_case_members(con, who, case_id)
            ops = [{"operation_id": op_id, **read_knowledge(con, who.tenant, op_id)}
                   for op_id in opids]
        return {"case_id": case_id, "title": row["title"], "operations": ops,
                "created_at": row["created_at"], "membership_validity": membership}

    @app.get("/v1/cases/{case_id}/certificate", response_model=SignedEnvelope)
    def case_certificate(case_id: str, who: DevIdentity = Depends(identity)):
        with connect(ledger_db, create=False) as con:
            con.execute("BEGIN")
            case, operations, membership = read_case_members(con, who, case_id)
            key = signing_key(con)
            knowledge = {op_id: read_knowledge(con, who.tenant, op_id) for op_id in operations}
        suspicious = any(
            v["effect_knowledge"] == "CONFLICTING_EVIDENCE" or v["multiplicity"] == "MULTIPLE"
            for v in knowledge.values()
        )
        complete = membership == "LOCAL_MEMBERSHIP_MATCH" and bool(knowledge) and all(
            v["effect_knowledge"] == "EFFECT_CONFIRMED" and v["multiplicity"] == "ONE" and v["evidence_validity"] == "CURRENT_LOCAL_CHECK"
            for v in knowledge.values()
        )
        status = ("CONFLICTING_OR_DUPLICATE_EFFECTS" if suspicious else
                  "EFFECTS_OBSERVED_IN_SIMULATOR" if complete else "UNRESOLVED_UNKNOWN")
        payload = {
            "case_id": case_id, "tenant": who.tenant,
            "status": status, "membership_validity": membership,
            "operation_ids": operations,
            "obligations_certified": False,
            "vendor_attestation": False,
            "knowledge": knowledge, "issued_at": now_iso(),
            "scope": "REFERENCE_MOCK_ONLY",
        }
        return _signed_document(payload, key)

    @app.post("/v1/checkpoints", response_model=Marker)
    def create_checkpoint(req: CheckpointRequest, who: DevIdentity = Depends(identity)):
        with connect(ledger_db, create=False) as con:
            con.execute("BEGIN IMMEDIATE")
            for op_id in set(req.operation_ids):
                load_operation(con, who.tenant, op_id, who.principal)
            checkpoint_id = str(uuid4())
            con.execute("INSERT INTO checkpoints VALUES(?,?,?,?,?,?)",
                        (who.tenant, checkpoint_id, who.principal, req.marker,
                         json.dumps(sorted(set(req.operation_ids))), now_iso()))
            row = con.execute("SELECT * FROM checkpoints WHERE tenant=? AND checkpoint_id=?", (who.tenant,checkpoint_id)).fetchone()
            store_membership(con,"checkpoint",row,sorted(set(req.operation_ids)))
        return {"checkpoint_id": checkpoint_id, "marker": req.marker,
                "operation_ids": sorted(set(req.operation_ids)),
                "is_native_kiro_checkpoint": False}

    @app.get("/v1/checkpoints/{checkpoint_id}", response_model=MarkerView)
    def get_checkpoint(checkpoint_id: str, who: DevIdentity = Depends(identity)):
        with connect(ledger_db, create=False) as con:
            con.execute("BEGIN")
            row = con.execute("SELECT * FROM checkpoints WHERE tenant=? AND checkpoint_id=?",
                              (who.tenant, checkpoint_id)).fetchone()
            if row is None or row["principal"] != who.principal:
                raise HTTPException(status_code=404, detail="CHECKPOINT_NOT_FOUND")
            try:
                members = strict_json(row["operation_ids_json"])
            except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
                raise HTTPException(status_code=409, detail="CHECKPOINT_INTEGRITY_FAILURE") from exc
            operation_ids = checked_members(con,who,members,"CHECKPOINT_INTEGRITY_FAILURE")
            membership = membership_status(con,"checkpoint",row,operation_ids)
            return {
                "checkpoint_id": checkpoint_id, "marker": row["marker"],
                "operation_ids": operation_ids, "is_native_kiro_checkpoint": False,
                "membership_validity": membership,
                "knowledge": {op_id: read_knowledge(con, who.tenant, op_id)
                              for op_id in operation_ids},
            }

    @app.post("/v1/handoffs", response_model=SignedEnvelope)
    def create_handoff(req: HandoffRequest, who: DevIdentity = Depends(identity)):
        with connect(ledger_db, create=False) as con:
            con.execute("BEGIN IMMEDIATE")
            load_operation(con, who.tenant, req.operation_id, who.principal)
            knowledge = read_knowledge(con, who.tenant, req.operation_id)
            issued_at = _utc_now()
            handoff_id = str(uuid4())
            payload = {
                "handoff_id": handoff_id, "operation_id": req.operation_id,
                "tenant": who.tenant, "knowledge": knowledge,
                "scope": "HISTORICAL_LOCAL_SIMULATOR_SNAPSHOT",
                "permitted_by_handoff": ["READ_ONLY_INSPECTION"],
                "authority_transferred": False,
                "issued_at": issued_at.isoformat(),
                "expires_at": (issued_at + timedelta(seconds=req.expires_in_seconds)).isoformat(),
            }
            signed = _signed_document(payload, signing_key(con))
            con.execute("INSERT INTO handoffs VALUES(?,?,?,?,?,?,?,?)",
                        (who.tenant, handoff_id, who.principal, req.operation_id,
                         signed["digest"], json.dumps(signed, sort_keys=True),
                         payload["expires_at"], issued_at.isoformat()))
            return signed

    @app.get("/v1/handoffs/{handoff_id}", response_model=SignedEnvelope, responses={410: {"model": ErrorResponse, "description": "Handoff expired"}})
    def get_handoff(handoff_id: str, who: DevIdentity = Depends(identity)):
        with connect(ledger_db, create=False) as con:
            row = con.execute("SELECT * FROM handoffs WHERE tenant=? AND handoff_id=?",
                              (who.tenant, handoff_id)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="HANDOFF_NOT_FOUND")
            key = signing_key(con)
        try:
            signed = strict_json(row["payload_json"])
            if not isinstance(signed, dict) or not isinstance(signed.get("payload"), dict) or not isinstance(signed.get("authenticator"), str):
                raise ValueError("Invalid signed envelope")
            if len(signed["authenticator"]) != 64 or any(c not in "0123456789abcdef" for c in signed["authenticator"]):
                raise ValueError("Invalid MAC format")
            expected = _signed_document(signed["payload"], key)
            if row["evidence_digest"] != expected["digest"]:
                raise ValueError("Stored digest mismatch")
        except (ValueError, TypeError, KeyError, RecursionError, UnicodeError) as exc:
            raise HTTPException(status_code=409, detail="HANDOFF_INTEGRITY_FAILURE") from exc
        if (set(signed) != set(expected) or any(signed[k] != expected[k] for k in expected if k != "authenticator") or
                not hmac.compare_digest(signed["authenticator"].encode("utf-8"), expected["authenticator"].encode("utf-8"))):
            raise HTTPException(status_code=409, detail="HANDOFF_INTEGRITY_FAILURE")
        # Expiry is part of the authenticated payload, not a mutable DB column.
        # The denormalized column must match the signed expiry exactly.
        if (signed["payload"].get("tenant") != row["tenant"] or
                signed["payload"].get("operation_id") != row["operation_id"] or
                signed["payload"].get("handoff_id") != row["handoff_id"]):
            raise HTTPException(status_code=409, detail="HANDOFF_SCOPE_INTEGRITY_FAILURE")
        if signed["payload"].get("issued_at") != row["created_at"]:
            raise HTTPException(status_code=409, detail="HANDOFF_INTEGRITY_FAILURE")
        if signed["payload"].get("expires_at") != row["expires_at"]:
            raise HTTPException(status_code=409, detail="HANDOFF_EXPIRY_INTEGRITY_FAILURE")
        try:
            expiry = datetime.fromisoformat(signed["payload"]["expires_at"])
            if expiry.utcoffset() is None:
                raise ValueError("Missing timezone")
        except (ValueError, TypeError, KeyError) as exc:
            raise HTTPException(status_code=409, detail="HANDOFF_INTEGRITY_FAILURE") from exc
        if _utc_now() >= expiry:
            raise HTTPException(status_code=410, detail="HANDOFF_EXPIRED")
        return signed

    @app.post("/v1/impact/explain", response_model=ImpactResponse)
    def impact(req: ImpactRequest, who: DevIdentity = Depends(identity)):
        # The caller's edges are untrusted and cannot certify independence.
        # No public endpoint may supply certified_independent, because agent
        # statements are not verifiable non-interference proofs.
        labels = classify_impact(
            nodes=req.nodes, seeds=req.seeds,
            edges=[Edge(x.source, x.target, x.certainty) for x in req.edges],
            certified_independent=(),
        )
        return {"classification": labels,
                "trusted_independence_certificates": 0,
                "can_assert_preservation": False,
                "reason": "UNTRUSTED_GRAPH_WITHOUT_NON_INTERFERENCE_PROOFS"}

    original_openapi = app.openapi
    def documented_openapi():
        spec = original_openapi()
        spec.setdefault("components", {}).setdefault("securitySchemes", {})["LocalDemoBearer"] = {"type": "http", "scheme": "bearer", "description": "Shared local demo token; not real authentication."}
        for path, methods in spec["paths"].items():
            if path.startswith("/v1/"):
                for verb, method in methods.items():
                    method["security"] = [{"LocalDemoBearer": []}]
                    if verb in ("post", "put", "patch"):
                        for code, description in (("411","Fixed Content-Length required; chunked unsupported"),("413","Request exceeds body size limit")):
                            method["responses"][code] = {"description":description,"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ErrorResponse"}}}}
        return spec
    app.openapi = documented_openapi
    return app


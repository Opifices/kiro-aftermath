"""HTTP response contracts for the central recovery cycle."""
from typing import Literal, Any
from pydantic import BaseModel

EffectKnowledge = Literal['UNKNOWN','EFFECT_CONFIRMED','CONFLICTING_EVIDENCE']
Validity = Literal['CURRENT_LOCAL_CHECK','CONTINUITY_UNPROVEN']
Multiplicity = Literal['ONE','MULTIPLE','UNDETERMINED']

class Knowledge(BaseModel):
    operation_id: str
    effect_knowledge: EffectKnowledge
    multiplicity: Multiplicity
    source: str
    coverage: str
    absence_proven: Literal[False]
    historical_knowledge: EffectKnowledge
    historical_multiplicity: Multiplicity
    evidence_validity: Validity

class Admission(BaseModel):
    operation_id: str
    key_mode: Literal['INITIAL','SAME_KEY','FRESH_KEY']
    verdict: Literal['ADMIT','BLOCK','REVIEW','NEED_OBSERVATION']
    reason_code: str
    effect_knowledge: EffectKnowledge
    dispatch_authorized: bool
    contract: str
    contract_digest: str
    evidence_validity: Validity
    mode: str
    absence_proven: Literal[False]

class Prepared(BaseModel):
    operation_id: str
    binding_id: str
    correlation_token: str
    external_key: str
    request_digest: str
    replayed: bool

class DispatchResult(BaseModel):
    operation_id: str
    attempt_id: str
    dispatch_state: str
    effect_knowledge: EffectKnowledge
    provider_result_exposed: bool
    mock_provider_created_effect: bool | None
    warning: str

class ErrorResponse(BaseModel):
    detail: str | dict[str, Any]

class EvidenceState(BaseModel):
    effect_knowledge: EffectKnowledge
    multiplicity: Multiplicity
    source: str
    coverage: str
    absence_proven: Literal[False]
    historical_knowledge: EffectKnowledge
    historical_multiplicity: Multiplicity
    evidence_validity: Validity

class EffectIdentity(BaseModel):
    effect_id: str
    request_digest: str
    external_key: str
    correlation_token: str

class Observation(Knowledge):
    observation_id: str
    observed_count: int
    effect_ids: list[str]
    effects: list[EffectIdentity]
    provider_revision: int
    provider_epoch: str | None
    observed_at: str
    authentic_vendor_attestation: Literal[False]
    complete_for_mock_database: bool

class RecoveryPlan(BaseModel):
    operation_id: str
    provider: str
    effect_knowledge: EffectKnowledge
    evidence_validity: Validity
    proposal: list[str]
    execute_automatically: Literal[False]
    does_not_authorize_dispatch: Literal[True]
    same_key_evaluation: Admission
    residual_obligations: list[str]
    scope: str

class Reconciliation(BaseModel):
    observation: Observation
    recovery: RecoveryPlan
    remote_mutation_performed: Literal[False]

class Timeline(BaseModel):
    operation_id: str
    events: list[dict[str, Any]]
    attempts: list[dict[str, Any]]
    observations: list[dict[str, Any]]
    decisions: list[dict[str, Any]]

class Health(BaseModel):
    status: Literal['ok','review_required']
    mode: str
    version: str
    paired_lineage_matches: bool
    scope: Literal["LINEAGE_PAIR_ONLY"]
    operation_evidence_checked: Literal[False]

class OperationSummary(Knowledge):
    business_operation_id: str
    provider: str
    created_at: str
    transport_state: str

class OperationList(BaseModel):
    operations: list[OperationSummary]
    limit: int

class RecoveryResult(BaseModel):
    operation_id: str
    reclassified_attempts: int
    orphaned_claim_recovered: bool
    effect_knowledge: EffectKnowledge
    absence_proven: Literal[False]
    is_remote_cancellation: Literal[False]

class ContrastRow(BaseModel):
    model_config = {'extra':'allow'}
    id: str
    title: str
    remote_effects: int
    retry_executed: bool
    decision: str
    risk: str

class Contrast(BaseModel):
    scope: str
    scenario: str
    not_a_real_vendor_comparison: Literal[True]
    comparisons: list[ContrastRow]

class Capabilities(BaseModel):
    model_config = {'extra':'allow'}
    provider: str
    supported: bool
    effective_profile: str
    can_dispatch: bool

class SignedEnvelope(BaseModel):
    payload: dict[str, Any]
    canonical_subset: str
    digest: str
    authenticator_type: Literal['HMAC_SHA256_DEMO_ONLY']
    authenticator: str
    is_provider_signature: Literal[False]

class Receipt(SignedEnvelope):
    receipt: dict[str, Any]

class CaseCreated(BaseModel):
    case_id: str
    title: str
    operation_ids: list[str]

MembershipValidity = Literal["LOCAL_MEMBERSHIP_MATCH", "ORIGINAL_MEMBERSHIP_UNVERIFIED"]

class CaseView(BaseModel):
    membership_validity: MembershipValidity
    case_id: str
    title: str
    operations: list[Knowledge]
    created_at: str

class Marker(BaseModel):
    checkpoint_id: str
    marker: str
    operation_ids: list[str]
    is_native_kiro_checkpoint: Literal[False]

class MarkerView(Marker):
    membership_validity: MembershipValidity
    knowledge: dict[str, EvidenceState]

class ImpactResponse(BaseModel):
    classification: dict[str, str]
    trusted_independence_certificates: Literal[0]
    can_assert_preservation: Literal[False]
    reason: str

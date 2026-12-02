"""Pure admission policy shared by preview, dispatch and recovery plans.

A context is scoped to one request, never a reusable authorization. Combining
inspections is monotone with respect to loss of validity: a later good read
cannot erase a failed read within the same request.
"""
from dataclasses import dataclass
from typing import Mapping
from types import MappingProxyType
from .core import safe_retry
from .contracts import contract_for

CURRENT = 'CURRENT_LOCAL_CHECK'
UNPROVEN = 'CONTINUITY_UNPROVEN'


def reduce_inspections(inspections: tuple[Mapping, ...]) -> dict:
    if not inspections:
        raise ValueError('At least one inspection required')
    first = inspections[0]
    coherent = all(k['evidence_validity'] == CURRENT and
                   (k['effect_knowledge'], k['multiplicity']) ==
                   (first['effect_knowledge'], first['multiplicity'])
                   for k in inspections)
    if coherent:
        return dict(first)
    conflict = any(k['effect_knowledge'] == 'CONFLICTING_EVIDENCE' for k in inspections)
    return {**first, 'effect_knowledge': 'CONFLICTING_EVIDENCE' if conflict else 'UNKNOWN',
            'multiplicity': 'UNDETERMINED', 'evidence_validity': UNPROVEN,
            'source': 'REQUEST_INSPECTIONS_NOT_COHERENT'}


@dataclass(frozen=True)
class DecisionContext:
    operation_id: str
    provider: str
    knowledge: Mapping
    attempts: tuple[str, ...]
    prior_dispatch: bool
    claim_matches: bool

    def __post_init__(self):
        object.__setattr__(self, 'knowledge', MappingProxyType(dict(self.knowledge)))

    def evaluate(self, key_mode: str) -> dict:
        k = self.knowledge
        contract = contract_for(self.provider)
        if k['evidence_validity'] != CURRENT:
            verdict, reason = 'REVIEW', 'LEDGER_CONTINUITY_UNPROVEN'
        elif k['effect_knowledge'] == 'EFFECT_CONFIRMED':
            verdict, reason = 'BLOCK', 'EFFECT_ALREADY_CONFIRMED'
        elif k['effect_knowledge'] == 'CONFLICTING_EVIDENCE':
            verdict, reason = 'NEED_OBSERVATION', 'CONFLICTING_EVIDENCE'
        elif 'MAY_HAVE_BEEN_SENT' in self.attempts:
            verdict, reason = 'NEED_OBSERVATION', 'POSSIBLE_CONCURRENT_DISPATCH'
        elif key_mode == 'INITIAL':
            if self.attempts:
                verdict, reason = 'BLOCK', 'INITIAL_ALREADY_ATTEMPTED'
            elif self.prior_dispatch:
                verdict, reason = 'REVIEW', 'PRIOR_DISPATCH_WITNESS'
            else:
                verdict, reason = 'ADMIT', 'INITIAL_DISPATCH'
        elif not self.attempts:
            verdict, reason = 'BLOCK', 'NO_PRIOR_ATTEMPT'
        elif not self.claim_matches:
            verdict, reason = 'REVIEW', 'DISPATCH_WITNESS_UNPROVEN'
        else:
            capabilities = contract.capabilities()
            verdict, reason = safe_retry(effect=k['effect_knowledge'],
                same_key=key_mode == 'SAME_KEY', dedup_proven=capabilities['receiver_idempotency'],
                params_equal=True, window_proven=capabilities['receiver_idempotency'],
                duplicate_possible=False, absence_proven=False)
        return dict(operation_id=self.operation_id, key_mode=key_mode, verdict=verdict,
                    reason_code=reason, effect_knowledge=k['effect_knowledge'],
                    dispatch_authorized=verdict == 'ADMIT', contract=f'{self.provider}_SIMULATOR_ONLY',
                    contract_digest=contract.fingerprint, evidence_validity=k['evidence_validity'],
                    mode='REFERENCE_MOCK_ONLY', absence_proven=False)

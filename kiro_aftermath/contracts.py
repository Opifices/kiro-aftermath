"""Executable, immutable, built-in receiver contracts (not agent assertions)."""
from dataclasses import dataclass, asdict
from .core import digest

@dataclass(frozen=True)
class EffectContract:
    provider: str
    receiver_idempotency: bool
    operation: str = 'effect.create'
    version: int = 1
    scope: str = 'provider-account-key'
    absence_proof: bool = False
    exact_identity_required: bool = True

    @property
    def fingerprint(self):
        return digest(asdict(self))

    def capabilities(self):
        return {**asdict(self), 'contract_digest': self.fingerprint,
                'retention': 'LOCAL_DATABASE_LIFETIME' if self.receiver_idempotency else 'NONE'}

_CONTRACTS = {p: EffectContract(p, p == 'MOCK_IDEMPOTENT') for p in ('MOCK_IDEMPOTENT', 'MOCK_UNSAFE')}

def contract_for(provider):
    return _CONTRACTS[provider]

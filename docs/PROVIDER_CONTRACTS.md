# Executable contracts

The immutable `EffectContract` in `kiro_aftermath/contracts.py` supplies the two built-in contracts. A SHA-256 fingerprint is persisted on preparation and checked before admission/observation. Contract capability output is available via `GET /v1/providers/{provider}/capabilities` or `aftermath_inspect_power_capabilities`.

| Property | MOCK_UNSAFE | MOCK_IDEMPOTENT |
|---|---|---|
| Operation | effect.create | effect.create |
| Deduplication | No | Provider/account/key |
| Retention | None | Intact database lifetime |
| Exact effect identity required | Yes | Yes |
| Conclusive absence proof | No | No |

A contract is runtime-owned, not supplied by an agent. The application cannot import arbitrary provider contracts or certify third-party APIs. Extending to a real receiver requires a verified implementation and conformance tests for its specific operation, retention, visibility, correlation, authorization and failure behavior.

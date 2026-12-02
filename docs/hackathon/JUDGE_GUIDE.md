# Judge guide — 90-second evaluation

1. Open the public showcase URL supplied on Devpost. Select Unsafe receiver and run the fixed scenario; examine lost acknowledgement, blocked retry, one observed effect and the actual API trace.
2. Compare naive retry (2 effects) with protected strategies (1). Select Idempotent receiver to inspect admitted same-key retry; select Receiver history loss to see historical evidence invalidated and dispatch refused.
3. For the full Kiro integration, clone the public source repo and follow README and `../KIRO_ACCEPTANCE.md`. The local inbox and agent share the operation ID. Run `python scripts/recovery_regression_demo.py` for lost ledger reconstruction.
4. Review the public video and actual Kiro development evidence linked by the entrant. Optional Crew Evidence Desk is a separate read-only app; only judge it if the entrant supplies a working host demonstration and repository.

The public service executes the actual simulated runtime in ephemeral databases; no real provider credentials are used. Scope and guarantees are documented in `../SAFETY_MODEL.md`. The included automated verification report is not evidence of a real Kiro host handshake.

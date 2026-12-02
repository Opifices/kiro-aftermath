# Kiro Aftermath 1.1 — Release Candidate 1

**You can rewind your code. You cannot rewind the world.**

Aftermath is an evidence-driven recovery layer for Kiro agent actions. When a receiver commits an action but its acknowledgement disappears, an agent cannot safely equate uncertainty with failure. Aftermath binds a stable logical identity, records a send barrier, evaluates receiver-specific retry guarantees, observes the receiver independently and proposes a recovery path. The Ghost Operations Console lets a human inspect the same operation. The optional Evidence Desk Crew app reviews exported historical handoffs.

**Scope:** executable local simulation, not production middleware. No real payment/cloud mutation, vendor certification, production authentication or universal exactly-once guarantee. The public showcase runs isolated fixed experiments with the same engine; it does not expose the local gateway.

## Quickstart (Python 3.11+)

```sh
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e ".[test,mcp]"
kiro-aftermath-api
```

Open <http://127.0.0.1:8765/demo>. Start the guided flow with the unsafe receiver; compare the naive retry (two mock effects) with protected strategies (one effect each). Change to the idempotent receiver and repeat with a distinct business ID. Use the inbox to inspect previous operations, observe evidence, recover a stranded local barrier or export a handoff. The default local bearer is `local-demo-token`; use the same local tenant/principal in Kiro and the console. Do not expose this port publicly. New installations use fresh v100 stores. Existing v1.0.x pairs were reopened with this candidate; archive both before upgrading and do not downgrade after writing new membership witnesses. Older cases and checkpoints without original witnesses remain inspectable, but cannot certify original completeness. Older v0.x stores are not supported. Never erase evidence to force admission.

## Kiro

Open this repository in Kiro. Start the gateway in a terminal. Install the root Agent Plugin/Power (manifest `plugin.json`) using the local folder or published Git URL. The `kiro-aftermath-mcp` executable must be on Kiro's PATH. Alternatively, in the activated environment run `python scripts/configure_kiro.py --write` to create the workspace MCP config with an absolute Python path; if a config exists, run without `--write` and merge manually. Use **one** route, not both. Follow [live acceptance](docs/KIRO_ACCEPTANCE.md). The `.kiro` directory contains the safety requirements, design, tasks, steering and hooks.

In local Windows verification after RC1 (`mcp>=1.10,<2`, `mcp==1.30.0`), Kiro IDE `1.4.154` discovered all 19 `aftermath_*` tools via `.kiro/settings/mcp.json`, executed the `MOCK_UNSAFE` recovery demonstration (`6` MCP tool calls with individual approvals, `recovery-safety.md` steering, and `PreToolUse` hook), and authored `tests/test_judge_showcase_contract.py` (`20` passing `FastAPI TestClient` contract tests, run separately from the `247` RC1 baseline tests). In Kiro Crew `0.14.0`, `aftermath-evidence-desk` (`1.0.2`) verified `MATCH`/`MISMATCH` (`HMAC NOT_VERIFIED`, `Mutation authority NONE`) and `aftermath-recovery-reviewer` produced a single read-only review. Remaining Kiro items (`MOCK_IDEMPOTENT` flow in Kiro IDE, `PostFileSave` hook execution, integrated test run + manifest/wheel sync) and public deployment are tracked in [live acceptance](docs/KIRO_ACCEPTANCE.md) and [development log](docs/hackathon/KIRO_DEVELOPMENT_LOG.md).

## Public judge showcase

```sh
python -m pip install -e ".[showcase]"
kiro-aftermath-showcase
```

Open <http://127.0.0.1:8080/>. Choose unsafe retry, idempotent retry, or receiver history loss. Each run creates private temporary databases and displays actual API results. For a public URL use the [isolated Docker deployment](docs/DEPLOYMENT.md), not port 8765. The public URL must be published and tested by the entrant.

## Verification

`/healthz` is an unauthenticated, read-only pairing probe (two indexed lineage reads). It does not scan operations or certify their evidence. Inspect each operation and evaluate admission separately. POST/PUT/PATCH requests require a fixed `Content-Length` (up to 256 KiB); chunked bodies are not supported.

```sh
python -m pytest -q
python scripts/check_artifacts.py
python scripts/recovery_regression_demo.py
python scripts/check_policy_mutations.py
python scripts/http_smoke.py --api-only
python -m pip install -e ".[browser]"
python -m playwright install chromium
python scripts/browser_smoke.py
```

See [verification report](docs/verification_report.json), [testing](docs/TESTING.md), [architecture](docs/ARCHITECTURE.md), [safety model](docs/SAFETY_MODEL.md), [security](SECURITY.md), [provider contracts](docs/PROVIDER_CONTRACTS.md) and [API contract](openapi.yaml). Install from source via `pip install -e .` (the prior RC1 wheel and manifest are omitted from this source snapshot; build a wheel locally with `python -m pip wheel --no-deps -w dist .`). [Crew companion](crew-app/README.md) is optional and requires independent host acceptance.

## Kiroween 2026

Category recommendation: Frankenstein. Start with the [judge guide](docs/hackathon/JUDGE_GUIDE.md) and [submission checklist](docs/SUBMISSION.md). The [Devpost draft](docs/hackathon/DEVPOST.md), [video script](docs/hackathon/DEMO_SCRIPT.md), [prize checklist](docs/hackathon/PRIZE_CHECKLIST.md), [blog draft](docs/hackathon/BLOG_DRAFT.md) and [social draft](docs/hackathon/SOCIAL_BLITZ.md) are ready for entrant-specific evidence and publication. Do not claim unperformed Kiro/Crew execution or invented project history.

MIT licensed. The public showcase, Power and console share one recovery engine.

### Release candidate status

This candidate consolidates admission in an immutable per-request policy context, reduces every inspection conservatively, validates receiver field types and claim identity, checks aggregate ownership and membership, and tightens offline JSON import. It preserves the previous regression suite and adds systematic checks, including independent process exits at three commit boundaries. Read the [release review](docs/RELEASE_1.1_RC1.md), [verification matrix](docs/VERIFICATION_MATRIX.md), and `entrant_verification` in [verification report](docs/verification_report.json). Python/API version: `1.1.0rc1`; Agent Plugin SemVer: `1.1.0-rc.1`. This is a working release candidate, not a production-certified final release: subsequent local sessions verified `mcp==1.30.0` stdio smoke, Kiro IDE `1.4.154` (`MOCK_UNSAFE` MCP demo + `20` new showcase contract tests run separately from the `247` RC1 baseline), and Kiro Crew `0.14.0` (`Evidence Desk` + `aftermath-recovery-reviewer`), while `MOCK_IDEMPOTENT` in Kiro IDE, `PostFileSave` hook trigger, manifest/wheel resynchronization, public deployment, and entrant eligibility verification remain pending. Historical audit notes remain in `docs/AUDIT_1.0.1.md`, `docs/AUDIT_1.0.2.md` and `docs/AUDIT_1.0.3.md`.

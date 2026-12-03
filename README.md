# Kiro Aftermath

**You can rewind your code. You cannot rewind the world.**

Aftermath is a native recovery Power for Kiro IDE paired with a shared local recovery gateway and the native **Aftermath Evidence Desk** (`v1.1.1`) Kiro Crew application: it distinguishes a lost acknowledgement from a failed external effect, checks receiver evidence and guards retries.

**Scope:** two executable simulated receiver contracts only. No real payment/cloud mutation, vendor attestation, production identity or universal exactly-once guarantee. This release has no standalone public web simulator or hosted cloud service.

- **Judge instructions:** [JUDGE_TESTING.md](JUDGE_TESTING.md) and [START_HERE.md](START_HERE.md)
- **Downloadable judge build (`v1.2.0-rc.1`):** [GitHub Release](https://github.com/Opifices/kiro-aftermath/releases/tag/v1.2.0-rc.1) ([`Kiro_Aftermath_v1.2.0-rc.1_Judge_Build.zip`](https://github.com/Opifices/kiro-aftermath/releases/download/v1.2.0-rc.1/Kiro_Aftermath_v1.2.0-rc.1_Judge_Build.zip))
- **Independent Crew repository:** [Opifices/aftermath-evidence-desk](https://github.com/Opifices/aftermath-evidence-desk)

## Evaluate the downloadable test build

Start with **[JUDGE_TESTING.md](JUDGE_TESTING.md)** or **[START HERE](START_HERE.md)**. The setup helper prepares an isolated judge environment (requiring Python 3.11+ and access to PyPI for dependencies), generates a Power using a bare Python launcher (`${PLUGIN_ROOT}/launch_mcp.py` invoking the isolated venv interpreter), and starts the same local gateway used by Kiro IDE and Crew. An optional no-LLM sample (`python scripts/judge_sample.py --create-mock-incident`) is also included; optional Kiro IDE or Crew model turns require your own Kiro account and quota. No hosted service or real provider credentials.

## Developer installation in Kiro IDE

Prerequisites: Kiro IDE, Python 3.11+, a local terminal. In the extracted project root:

```sh
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -e ".[test,mcp]"
kiro-aftermath-api
```

Keep the gateway terminal running. It binds only to loopback by default. In Kiro's Powers panel, import the root folder (contains `plugin.json`). The `kiro-aftermath-mcp` executable must be on the PATH inherited by Kiro. Alternatively, the tested direct workspace configuration is:

```sh
python scripts/configure_kiro.py --write
```

If a workspace configuration already exists, run without `--write` and merge only the Aftermath entry. Reload Kiro as needed. Use **one** MCP registration, not both. Confirm the 19 tools and follow the [judge walkthrough](docs/hackathon/JUDGE_GUIDE.md). No credentials for a real provider are needed. Do not expose port 8765.

## Install in Kiro Crew

Use Kiro Crew 0.14.0 or a compatible later host. From its app library, install the `crew-app/` folder containing `app.json`, approve the app and enable it. Open **Aftermath Evidence Desk** from the sidebar, then **Refresh operations**. The app uses the host-provided SDK and a read-only app backend to read the same local gateway. Select an operation created in Kiro IDE; inspect its recovery plan and historical timeline. **Open reviewer draft** stages a message for the native `aftermath-recovery-reviewer` agent without sending it. Send only if desired. The reviewer has no effect execution tools.

The offline handoff importer is still available and checks digest and expiration, not private HMAC authenticity. See [Crew installation and limits](crew-app/README.md).

The Crew `1.1.1` backend, native Power activation, and read-only draft workflow were verified on Windows with Python 3.13.9, Kiro IDE 1.4.154 (`kiro-aftermath` Power `1.2.0-rc.1`), Kiro Crew `0.14.0` (`Aftermath Evidence Desk 1.1.1`), Aftermath Gateway `1.2.0rc1`, and MCP SDK `1.30.0`. For shared operation `227f1725-1c73-421a-a37b-f7aec0c14de0`, Kiro Power recorded `1` dispatch (`CHANNEL_TIMEOUT`), `1` independent local receiver observation (`EFFECT_CONFIRMED`, `ONE`), and `0` retries (`BLOCK`), and Crew `1.1.1` opened the unsent native reviewer draft and ran `1` read-only review turn with `0` tools executed. See [JUDGE_TESTING.md](JUDGE_TESTING.md), [native acceptance](docs/KIRO_ACCEPTANCE.md), [recorded evidence](docs/hackathon/KIRO_DEVELOPMENT_LOG.md) and [verification report](docs/verification_report.json).

## Local diagnostics and verification

The existing `/demo` page at <http://127.0.0.1:8765/demo> is a local developer diagnostic for the same gateway, not the product's public interface. The old independent public showcase has been retired. The local default demo identity is `local-tenant` / `local-developer`, bearer `local-demo-token`. Use only test data. Back up both existing v100 SQLite files before upgrading; do not delete evidence to regain admission. Older v0.x stores are not supported.

```sh
python -m pytest -q
python scripts/check_artifacts.py
python scripts/recovery_regression_demo.py
python scripts/http_smoke.py --api-only
python scripts/native_crew_smoke.py
# from crew-app/ui:
npm run build
npm test
```

See [architecture](docs/ARCHITECTURE.md), [security](SECURITY.md), [safety model](docs/SAFETY_MODEL.md), [contracts](docs/PROVIDER_CONTRACTS.md) and [API](openapi.yaml).

## Kiroween

Category: Frankenstein. Start with the [judge guide](docs/hackathon/JUDGE_GUIDE.md), [submission checklist](docs/SUBMISSION.md), [Devpost draft](docs/hackathon/DEVPOST.md) and [video script](docs/hackathon/DEMO_SCRIPT.md). The working test build must be publicly downloadable and available free of charge to judges. Publish the Crew app in its own public repository for the secondary prize. No public backend deployment is necessary for the downloadable test-build route in the rules. Real Kiro accounts/credits are controlled by Kiro; do not share credentials or require a paid Aftermath service.

MIT licensed. Independent community project; not an official Kiro/AWS product.

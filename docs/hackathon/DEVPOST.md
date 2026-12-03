# Devpost draft — complete and verify before submitting

**Project:** Kiro Aftermath — Recovery for Agent Actions

**Tagline:** You can rewind your code. You cannot rewind the world.

**Category:** Frankenstein

## Inspiration
An agent can lose the acknowledgement to an external action that actually succeeded. Treating UNKNOWN as FAILED can duplicate a deployment, refund or other effect. Aftermath explores evidence-driven recovery for actions that survive code checkpoints.

## What it does
Aftermath is a Kiro Power/MCP integration with a local recovery gateway. It prepares stable identity, records possible sends, evaluates retries against executable receiver contracts, observes a separate simulated receiver and proposes a safe next action. The native Crew Evidence Desk is designed to inspect the same local operations and open a specialist reviewer draft without transferring mutation authority. Its historical handoff importer checks digest consistency and expiration, not provider authentication.

## How we used Kiro
In recorded RC1 sessions, Kiro IDE 1.4.154 discovered 19 MCP tools, activated steering and PreToolUse, completed a six-tool recovery flow, and authored a regression test task that passed 20 tests. Kiro Crew 0.14.0 installed Evidence Desk 1.0.2 and ran its read-only reviewer. The details are in the development log. [Add the new 1.1.1 Crew app and native draft acceptance only once actually performed; explain what happened in your own words.]

## How it works / limitations
One FastAPI gateway, independent SQLite ledger and receiver stores, pure conservative admission policy, MCP stdio, native Crew SDK and narrowly scoped read-only backend. Both receivers are simulated. No live vendor calls, production authorization, universal exactly-once guarantee or claim of current vendor proof. The public test build runs locally; no hosted copy of the Kiro UI.

## Try it
[Public test-build release URL] · https://github.com/Opifices/kiro-aftermath · [Independent public Crew repository] · [Public YouTube video] · [Eligible bonus links]. Provide English setup instructions and retain free access. Do not submit placeholders.

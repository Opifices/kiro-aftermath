# Devpost draft — complete bracketed fields before submitting

**Project:** Kiro Aftermath — The Recovery Layer for Agent Actions

**Tagline:** You can rewind your code. You cannot rewind the world.

**Category:** Frankenstein

## Inspiration

AI coding agents can make requests whose external effects outlive their conversation or code checkpoint. When the acknowledgement disappears, a retry can silently duplicate a deployment, refund or other effect. Unknown is not failed. We wanted to give agents and humans an explicit, evidence-driven recovery workflow.

## What it does

Aftermath prepares a stable operation identity, durably records possible sends, evaluates retries against an executable receiver contract, independently observes the simulated receiver, and explains the next safe recovery action. The Ghost Operations Console shows transport status, historical evidence and validity separately. The public showcase lets judges run three isolated experiments without credentials. A read-only optional Crew companion inspects exported historical handoffs.

## How it works

Python/FastAPI, two independent SQLite stores, immutable built-in contracts, restricted canonical JSON, MCP and a lightweight browser UI. The unsafe mock blocks uncertain retry, the idempotent mock deduplicates the same key, and the history-loss scenario invalidates historical confirmation. The gateway re-evaluates admission at dispatch. Local evidence receipts and handoffs are not provider attestations or authority tokens.

## How we used Kiro

[Insert truthful personal account of actual Kiro Specs, steering, hooks, MCP/Power and code changes; link or show recorded evidence from the development log. This draft must not be submitted with a placeholder or unverified claims.]

## Challenges and accomplishments

A central challenge was separating transport uncertainty, receiver evidence and validity after storage failure. The project includes regression tests for restored receiver snapshots, orphaned send witnesses and contradictory observations, alongside concurrency/property tests. The working engine and showcase are scoped to simulated receivers; they do not execute real external operations or claim universal exactly-once semantics.

## What's next

Conformance-tested real provider adapters, authenticated authorization and externally anchored continuity. For now the implementation is deliberately narrow and testable.

**Links:** [public GitHub] · [public showcase] · [public YouTube demo under three minutes] · [published blog] · [social post, if eligible] · [separate Crew GitHub, only after host acceptance].

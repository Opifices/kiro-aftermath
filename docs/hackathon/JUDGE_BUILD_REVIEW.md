# Judge build review — 1.2 RC1, revision 2

This revision prioritizes ease of evaluation and documented Kiro integration. It does not change the recovery engine or introduce another public simulator.

| Official reference | Improvement |
|---|---|
| [Create Powers](https://kiro.dev/docs/powers/create/) | Agent Plugins manifest, activation keywords, `dev.kiro/INSTRUCTIONS.md`, Power-scoped steering and the existing recovery skill |
| [Install Powers](https://kiro.dev/docs/powers/installation/) | Local import with an absolute interpreter path generated on the evaluator's machine; explicit fallback to one direct workspace MCP registration |
| [Crew 0.14 manifest](https://github.com/kirodotdev/KiroCrew/blob/v0.14.0/docs/app-kit/manifest-reference.md) | Native page, owner-scoped backend and narrow permissions retained; version 1.1.1 |
| [Crew 0.14 API](https://github.com/kirodotdev/KiroCrew/blob/v0.14.0/docs/app-kit/api-reference.md#signed-principal-claim) | One-use signed owner claims, bounded replay cache; existing native unsent reviewer draft |
| [Crew publishing guidelines](https://kiro.dev/docs/crew/apps/publishing/) | Separate app package with icon, built bundle, English README, agent and skill; actual host acceptance and repository publication still required |
| [Kiroween rules](https://kiroween.devpost.com/rules) | Downloadable build with free local evaluation, no paid Aftermath service, optional no-LLM direct API exercise and actual Kiro demo as primary proof |

## Evaluator experience

Start with `START_HERE.md`. The setup creates an isolated virtual environment and paired judge databases, never rewrites an existing Kiro configuration, and does not stop another running gateway. The app inbox shows full operation IDs and filters by operation or business ID. The judge can inspect the same operation across hosts. A direct API sample is optional and is explicitly not a Kiro agent session. No real effects are supported.

## Evidence and limitations

The complete existing Python suite plus the replay regression passed (252 cases). The three new setup tests were checked separately with the adapter tests. All 18 JavaScript tests passed; the Crew bundle was rebuilt. Real loopback HTTP verified the direct sample and the signed adapter, including replay denial and exactly one dispatch. These tests are not a real Kiro or Crew host session. Fresh dependency installation, Power activation, native app rendering, actual owner authentication and draft launch must still be checked in the entrant's hosts. The prior 1.1 RC1 screenshots remain historical, not proof of the new interface. Record new footage using the English host UI where supported. Do not translate or fabricate old evidence.

The five judging criteria remain the reason for the changes: credible recovery use case (impact), official Kiro extension points (implementation), clear setup and coherent shared incident flow (design), evidence-aware recovery (innovation), and an authentic short native workflow (presentation). No award, registry listing or eligibility outcome is guaranteed.

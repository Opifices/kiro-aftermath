# Actual entrant Kiro development evidence

The following sessions were recorded on the entrant's Windows machine using the previous 1.1 RC1. They are historical records, not newly executed checks for 1.2 RC1. Antigravity/Gemini prepared and recorded tasks; the actions below marked Kiro were performed in the actual Kiro applications. The 1.2 native app changes were implemented separately with AI assistance, and await new host acceptance. No fabricated commit history.

| Mission | Host / result |
|---|---|
| 01B | MCP 1.30.0 installed after pinning `mcp>=1.10,<2`; real SDK smoke passed (19 discovered, five invoked), according to entrant report. |
| 02 | Kiro IDE 1.4.154: 19 tools connected; `aftermath_list_operations` returned empty list; PreToolUse and steering visible. |
| 03 | Kiro IDE 1.4.154: Kiro authored 20 public-route test cases and added task 1.1.1 to its spec; reported 20 passed in 13.48s and 14.04s in PowerShell. Initial PowerShell probe issues resolved. The old public-route feature and those tests are retired in this edition, not counted as current tests. |
| 04 | Kiro Crew 0.14.0: Evidence Desk 1.0.2 installed, digest MATCH and MISMATCH tested; HMAC NOT_VERIFIED, authority NONE. |
| 04B | Crew reviewer executed once with user approval, 0.09 credits, no tool execution; recommended read-only observation and human review. |
| 05 | Kiro IDE 1.4.154: six real MCP calls, individually approved. CHANNEL_TIMEOUT → UNKNOWN → NEED_OBSERVATION → EFFECT_CONFIRMED/ONE → proposal with SAME_KEY BLOCK. Same operation was resumed in local diagnostics. Estimated 0.45 credits. |

## Recorded images

These are screenshots of prior actual sessions, cropped/redacted for privacy; they do not depict the new Crew 1.1.1 interface. No private paths, raw logs, authentication material or handoff JSON are distributed here.

- [Kiro IDE recovery summary](media/live/kiro-recovery.png)
- [Kiro development test result](media/live/kiro-development.png)
- [Crew reviewer response](media/live/crew-review.png)

Full native 1.2 host acceptance must be performed and documented using [this procedure](../KIRO_ACCEPTANCE.md). No claim of live acceptance of the updated backend, draft handoff, direct Power installation or PostFileSave execution is made here.

"""Kiro PreToolUse advisory for external MCP tools, not an egress boundary.

The script never grants permission. It blocks a deliberately narrow set of
unprotected high-impact tool names, or prints a contextual reminder. It does not
pretend to enumerate all mutating MCP calls. Install only in a local workspace
where that policy is intended; Kiro hook availability depends on the surface.
"""
from __future__ import annotations
import json
import sys

# Exact suffixes only: avoids inadvertently denying arbitrary third-party tools.
RAW_MUTATION_TOOLS = frozenset({
    "mcp_aws_cloudformation_delete_stack",
    "mcp_aws_cloudformation_update_stack",
    "mcp_stripe_refunds_create",
})


def classify_hook(event: dict) -> tuple[int, str]:
    tool = str(event.get("tool_name", ""))
    if tool in RAW_MUTATION_TOOLS:
        return (2, "Kiro Aftermath: this raw mutation bypasses the protected gateway. "
                "This demo has NO real AWS/Stripe adapter. Stop here; use only the mock "
                "scenario or remove this workspace policy before legitimate real work.")
    if tool.startswith("mcp_") and not tool.startswith(("mcp_aftermath_", "mcp_kiro_aftermath_")):
        return (0, "Kiro Aftermath advisory: if this tool changes external state, "
                "the demo provides no real-provider protection; do not treat it as certified. "
                "This hook does not guarantee interception or safe rollback.")
    return 0, ""


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            raise ValueError("Hook event must be a JSON object")
    except (json.JSONDecodeError, ValueError) as exc:
        print(f"Kiro Aftermath: malformed hook event ({exc}); inspect manually.", file=sys.stderr)
        return 2  # Fail closed for configured hook, not a backend security guarantee.
    code, message = classify_hook(payload)
    if message:
        print(message, file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    raise SystemExit(main())

"""Official MCP SDK adapter exposing the recovery Kiro Aftermath tools.

The bridge is stdio-local and forwards to the loopback reference API. It never
claims that API calls are third-party authenticated or ready for production.
"""
from __future__ import annotations

import os
from urllib.parse import quote, urlsplit
from . import __version__


def _valid_header_value(value: str, *, max_length: int | None = None) -> bool:
    return bool(value and value.strip() and value == value.strip() and (max_length is None or len(value) <= max_length) and all(32 <= ord(ch) <= 126 for ch in value))


def _loopback_url(value: str) -> str:
    url = urlsplit(value)
    if (url.scheme != "http" or url.hostname not in {"127.0.0.1", "localhost", "::1"}
            or url.username is not None or url.password is not None or url.query
            or url.fragment or url.path not in ("", "/") or url.port is None):
        raise ValueError("REFERENCE_BRIDGE_REQUIRES_LOOPBACK_HTTP_WITH_PORT")
    return value.rstrip("/")


def main() -> None:
    try:
        from mcp.server.fastmcp import FastMCP
        import httpx
    except ImportError as exc:
        raise SystemExit("MCP SDK missing: pip install -e '.[mcp]'") from exc

    server = FastMCP(f"Kiro Aftermath (local simulator v{__version__})")
    api = _loopback_url(os.getenv("AFTERMATH_API_URL", "http://127.0.0.1:8765"))
    secret = os.getenv("AFTERMATH_DEV_SECRET", "local-demo-token")
    tenant = os.getenv("AFTERMATH_TENANT", "local-tenant")
    principal = os.getenv("AFTERMATH_PRINCIPAL", "local-developer")

    def call(method: str, path: str, body=None) -> dict:
        if not (_valid_header_value(secret) and _valid_header_value(tenant, max_length=120) and _valid_header_value(principal, max_length=120)):
            return {"error_type": "GATEWAY_CONFIGURATION_INVALID", "dispatch_authorized": False,
                    "instruction": "Check local bearer, tenant and principal header values (printable ASCII, no surrounding whitespace). No request was sent."}
        try:
            with httpx.Client(timeout=15, follow_redirects=False, trust_env=False) as client:
                result = client.request(method, api + path, json=body, headers={
                    "Authorization": f"Bearer {secret}",
                    "X-Tenant": tenant, "X-Principal": principal,
                })
                payload = result.json()
                if not isinstance(payload, dict):
                    raise ValueError("Gateway response must be a JSON object")
        except (httpx.RequestError, httpx.InvalidURL, ValueError):
            return {"error_type": "GATEWAY_RESPONSE_UNCERTAIN", "dispatch_authorized": False,
                    "operation_id": (body or {}).get("operation_id"),
                    "instruction": "Do not repeat a dispatch automatically. Inspect or reconcile the original operation; recover an abandoned barrier explicitly."}
        if result.status_code >= 400:
            detail = payload.get("detail")
            if result.status_code == 409 and isinstance(detail, dict) and "verdict" in detail:
                return {**detail, "http_status": 409, "dispatch_authorized": False, "error_type": "ADMISSION_DECISION"}
            return {"http_status": result.status_code, "error_type": "GATEWAY_ERROR", "detail": detail, "dispatch_authorized": False}
        return payload

    def item(value: str) -> str:
        return quote(value, safe="")

    @server.tool(name="aftermath_open_case")
    def open_case(title: str, operation_ids: list[str]) -> dict:
        """Create a recovery case linking prepared operations; local only."""
        return call("POST", "/v1/cases/open", {"title": title, "operation_ids": operation_ids})

    @server.tool(name="aftermath_prepare_effect")
    def prepare_effect(business_operation_id: str, payload: dict,
                       provider: str = "MOCK_IDEMPOTENT", account: str = "mock-account") -> dict:
        """Reserve logical identity/correlation BEFORE any local mock dispatch."""
        return call("POST", "/v1/operations/prepare", {
            "business_operation_id": business_operation_id, "payload": payload,
            "provider": provider, "account": account,
        })

    @server.tool(name="aftermath_inspect_effect")
    def inspect_effect(operation_id: str) -> dict:
        """Read current evidence-backed knowledge; UNKNOWN is not FAILED."""
        return call("GET", f"/v1/operations/{item(operation_id)}/knowledge")

    @server.tool(name="aftermath_request_observation")
    def request_observation(operation_id: str) -> dict:
        """Perform read-only observation of the separate mock provider database."""
        return call("POST", f"/v1/operations/{item(operation_id)}/observe")

    @server.tool(name="aftermath_reconcile_effect")
    def reconcile_effect(operation_id: str) -> dict:
        """Read mock provider and propose safe continuation, WITHOUT dispatch."""
        return call("POST", f"/v1/operations/{item(operation_id)}/reconcile")

    @server.tool(name="aftermath_preview_action")
    def preview_action(operation_id: str, key_mode: str = "SAME_KEY") -> dict:
        """Evaluate a dispatch decision without a remote write."""
        return call("POST", "/v1/actions/evaluate", {
            "operation_id": operation_id, "key_mode": key_mode,
        })

    @server.tool(name="aftermath_propose_recovery")
    def propose_recovery(operation_id: str) -> dict:
        """Generate a deterministic, NON-AUTHORIZING recovery proposal."""
        return call("GET", f"/v1/operations/{item(operation_id)}/recovery-plan")

    @server.tool(name="aftermath_request_dispatch")
    def request_dispatch(operation_id: str, key_mode: str = "INITIAL",
                         simulate_timeout_after_commit: bool = False,
                         simulate_timeout_before_provider: bool = False) -> dict:
        """Request a controlled MOCK write; server re-evaluates and persists ADMIT."""
        return call("POST", "/v1/actions/dispatch", {
            "operation_id": operation_id, "key_mode": key_mode,
            "simulate_timeout_after_commit": simulate_timeout_after_commit,
            "simulate_timeout_before_provider": simulate_timeout_before_provider,
        })

    @server.tool(name="aftermath_explain_impact")
    def explain_impact(seeds: list[str], nodes: list[str], edges: list[dict]) -> dict:
        """Propagate impact through a caller-supplied, UNTRUSTED dependency graph."""
        return call("POST", "/v1/impact/explain", {
            "seeds": seeds, "nodes": nodes, "edges": edges,
        })

    @server.tool(name="aftermath_create_external_checkpoint")
    def create_external_checkpoint(marker: str, operation_ids: list[str]) -> dict:
        """Create an Aftermath marker; NOT a native Kiro checkpoint."""
        return call("POST", "/v1/checkpoints", {
            "marker": marker, "operation_ids": operation_ids,
        })

    @server.tool(name="aftermath_create_handoff")
    def create_handoff(operation_id: str, expires_in_seconds: int = 600) -> dict:
        """Signed read-only handoff: does NOT transfer dispatch authority."""
        return call("POST", "/v1/handoffs", {
            "operation_id": operation_id, "expires_in_seconds": expires_in_seconds,
        })

    @server.tool(name="aftermath_inspect_power_capabilities")
    def inspect_power_capabilities(provider: str = "MOCK_IDEMPOTENT") -> dict:
        """Explain simulator-scoped guarantees; no real vendor is certified."""
        return call("GET", f"/v1/providers/{item(provider)}/capabilities")

    @server.tool(name="aftermath_get_case_certificate")
    def get_case_certificate(case_id: str) -> dict:
        """Return mock-scoped HMAC evidence summary, not vendor attestation."""
        return call("GET", f"/v1/cases/{item(case_id)}/certificate")

    @server.tool(name="aftermath_list_operations")
    def list_operations() -> dict:
        """List the latest 100 operations owned by this local demo principal."""
        return call("GET", "/v1/operations")

    @server.tool(name="aftermath_get_timeline")
    def get_timeline(operation_id: str) -> dict:
        """Read transport attempts, observations and admission history."""
        return call("GET", f"/v1/operations/{item(operation_id)}/timeline")

    @server.tool(name="aftermath_recover_uncertain_dispatch")
    def recover_uncertain_dispatch(operation_id: str) -> dict:
        """Explicitly recover an abandoned local barrier or exact orphaned witness. Never proves absence, cancels a send or dispatches."""
        return call("POST", f"/v1/operations/{item(operation_id)}/mark-uncertain")

    @server.tool(name="aftermath_get_checkpoint")
    def get_checkpoint(checkpoint_id: str) -> dict:
        """Inspect an Aftermath marker, with current evidence (not a native Kiro rewind)."""
        return call("GET", f"/v1/checkpoints/{item(checkpoint_id)}")

    @server.tool(name="aftermath_get_handoff")
    def get_handoff(handoff_id: str) -> dict:
        """Inspect an authenticated historical read-only handoff; grants no mutation authority."""
        return call("GET", f"/v1/handoffs/{item(handoff_id)}")

    @server.tool(name="aftermath_get_receipt")
    def get_receipt(operation_id: str) -> dict:
        """Get a simulator-scoped receipt; not a provider signature."""
        return call("GET", f"/v1/operations/{item(operation_id)}/receipt")

    server.run(transport="stdio")


if __name__ == "__main__":
    main()

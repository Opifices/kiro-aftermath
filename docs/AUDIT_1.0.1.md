# Independent audit closure — v1.0.1

This maintenance release addresses the eight findings supplied in the independent `bugs_report.txt` review. It does not introduce new provider guarantees or claim a production security audit.

| Finding | Disposition | Verification |
|---|---|---|
| 1 — Unbounded health scan | Replaced with read-only pair probe, at most two indexed queries, 200 ms SQLite lock timeout per connection. No operation-wide health verdict. | SQL trace, missing file, operation-level invalidation tests |
| 2 — Public HMAC namespace | Renamed derivation functions, clarified public non-authenticating identifiers, retained existing bytes for compatibility. Separate secret still signs envelopes. | v1.0 derivation compatibility test |
| 3 — Conflict priority | When evidence is current, conflicting evidence takes priority over an outstanding send; invalid continuity remains a higher-level review reason. | Incompatible same-revision observations plus active attempt |
| 4 — Redundant uniqueness | New schema retains strict business identity, removes redundant digest index. | Schema introspection and conflicting preparation |
| 5 — Unused graph tables | Removed from new schema. Impact analysis remains explicitly transient. | Schema introspection |
| 6 — Chunked diagnostics | Fixed Content-Length requirement explained; Transfer-Encoding rejected. | Streaming request and normal JSON request |
| 7 — MCP configuration | Validate printable ASCII header values before sending; reject malformed/non-object gateway JSON as uncertain. No catch-all that would mask programming errors. | Stub SDK + mocked HTTP, invalid header and malformed response cases |
| 8 — Connection lifetime | Name and document single-use connection ownership. Helpers borrow the connection without nested context managers. | Closed connection check |

Findings 2, 4, 5 and 8 concern semantic clarity or maintenance; the public namespace was already explicitly non-secret and no current signature forgery was demonstrated. Existing v100 stores are accepted unchanged; the unused tables and redundant uniqueness are removed on fresh creation, not by destructive in-place migration. The health response changes in this patch; callers must use `paired_lineage_matches` instead of `dispatch_continuity_verified`. A matching pair does not authorize dispatch.

The report's notes on MCP exceptions require nuance: `LocalProtocolError` is a `RequestError` and `UnicodeEncodeError` is a `ValueError` in Python/httpx. Header validation now detects configuration problems before a request is attempted. Real MCP/Kiro and Crew host execution remain unverified.

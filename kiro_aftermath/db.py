"""Local-only SQLite persistence. Separate simulated receiver database."""
import sqlite3
from contextlib import closing
from uuid import uuid4
from secrets import token_hex
from pathlib import Path

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS lineage (id INTEGER PRIMARY KEY CHECK(id=1), epoch TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS signing_material (id INTEGER PRIMARY KEY CHECK(id=1), secret TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS operations (
    tenant TEXT NOT NULL,
    operation_id TEXT NOT NULL,
    principal TEXT NOT NULL,
    provider TEXT NOT NULL,
    account TEXT NOT NULL,
    operation_type TEXT NOT NULL,
    business_operation_id TEXT NOT NULL,
    request_digest TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (tenant, operation_id),
    UNIQUE (tenant, principal, business_operation_id),
    UNIQUE (tenant, provider, account, operation_type, business_operation_id)
);
CREATE TABLE IF NOT EXISTS operation_contracts (
    tenant TEXT NOT NULL, operation_id TEXT NOT NULL, contract_digest TEXT NOT NULL,
    PRIMARY KEY(tenant,operation_id), FOREIGN KEY(tenant,operation_id) REFERENCES operations(tenant,operation_id)
);
CREATE TABLE IF NOT EXISTS prepared_effects (
    tenant TEXT NOT NULL,
    operation_id TEXT NOT NULL,
    principal TEXT NOT NULL,
    business_operation_id TEXT NOT NULL,
    request_digest TEXT NOT NULL,
    correlation_token TEXT NOT NULL,
    prepared_at TEXT NOT NULL,
    PRIMARY KEY (tenant, operation_id),
    UNIQUE (tenant, principal, business_operation_id),
    UNIQUE (tenant,correlation_token),
    FOREIGN KEY (tenant, operation_id) REFERENCES operations(tenant,operation_id)
);
CREATE TABLE IF NOT EXISTS idempotency_bindings (
    tenant TEXT NOT NULL,
    binding_id TEXT NOT NULL,
    operation_id TEXT NOT NULL,
    provider TEXT NOT NULL,
    account TEXT NOT NULL,
    external_key TEXT NOT NULL,
    request_digest TEXT NOT NULL,
    PRIMARY KEY (tenant,binding_id),
    UNIQUE (tenant,operation_id,binding_id),
    UNIQUE (tenant,operation_id),
    FOREIGN KEY (tenant,operation_id) REFERENCES operations(tenant,operation_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS unique_remote_key
 ON idempotency_bindings(tenant,provider,account,external_key) WHERE external_key IS NOT NULL;
CREATE TABLE IF NOT EXISTS decisions (
    tenant TEXT NOT NULL,
    decision_id TEXT NOT NULL,
    operation_id TEXT NOT NULL,
    action TEXT NOT NULL,
    verdict TEXT NOT NULL CHECK(verdict IN ('ADMIT','NEED_OBSERVATION','REVIEW','BLOCK')),
    reason_code TEXT NOT NULL,
    action_digest TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (tenant, decision_id),
    FOREIGN KEY (tenant,operation_id) REFERENCES operations(tenant,operation_id)
);
CREATE TABLE IF NOT EXISTS attempts (
    tenant TEXT NOT NULL,
    attempt_id TEXT NOT NULL,
    operation_id TEXT NOT NULL,
    binding_id TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('RECORDED','CLAIMED','MAY_HAVE_BEEN_SENT',
                                    'RESPONSE_RECEIVED','TRANSPORT_ERROR','CHANNEL_TIMEOUT','NO_SEND_PROVEN')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY(tenant,attempt_id),
    FOREIGN KEY (tenant,operation_id,binding_id)
      REFERENCES idempotency_bindings(tenant,operation_id,binding_id)
);
CREATE INDEX IF NOT EXISTS idx_attempts_operation ON attempts(tenant,operation_id,created_at);
CREATE TABLE IF NOT EXISTS observations (
    tenant TEXT NOT NULL,
    observation_id TEXT NOT NULL,
    operation_id TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('EFFECT_CONFIRMED','UNKNOWN','CONFLICTING_EVIDENCE')),
    observed_count INTEGER NOT NULL CHECK(observed_count>=0),
    source TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    provider_revision INTEGER NOT NULL,
    evidence_json TEXT NOT NULL,
    PRIMARY KEY(tenant,observation_id),
    FOREIGN KEY (tenant,operation_id) REFERENCES operations(tenant,operation_id)
);
CREATE INDEX IF NOT EXISTS idx_obs_operation ON observations(tenant,operation_id,observed_at);
CREATE TABLE IF NOT EXISTS events (
    tenant TEXT NOT NULL,
    event_id TEXT NOT NULL,
    operation_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    evidence_digest TEXT,
    occurred_at TEXT NOT NULL,
    details_json TEXT NOT NULL,
    PRIMARY KEY(tenant,event_id),
    FOREIGN KEY (tenant,operation_id) REFERENCES operations(tenant,operation_id)
);
CREATE INDEX IF NOT EXISTS idx_events_timeline ON events(tenant, operation_id,occurred_at,event_id);
CREATE TABLE IF NOT EXISTS cases (
    tenant TEXT NOT NULL,
    case_id TEXT NOT NULL,
    principal TEXT NOT NULL,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY(tenant,case_id)
);
CREATE TABLE IF NOT EXISTS case_operations (
    tenant TEXT NOT NULL,
    case_id TEXT NOT NULL,
    operation_id TEXT NOT NULL,
    PRIMARY KEY(tenant,case_id,operation_id),
    FOREIGN KEY (tenant,case_id) REFERENCES cases(tenant,case_id),
    FOREIGN KEY (tenant,operation_id) REFERENCES operations(tenant,operation_id)
);
CREATE TABLE IF NOT EXISTS aggregate_witnesses (
    tenant TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('case','checkpoint')),
    aggregate_id TEXT NOT NULL, membership_digest TEXT NOT NULL,
    PRIMARY KEY(tenant,kind,aggregate_id)
);
CREATE TABLE IF NOT EXISTS checkpoints (
    tenant TEXT NOT NULL,
    checkpoint_id TEXT NOT NULL,
    principal TEXT NOT NULL,
    marker TEXT NOT NULL,
    operation_ids_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY(tenant,checkpoint_id)
);
CREATE TABLE IF NOT EXISTS handoffs (
    tenant TEXT NOT NULL,
    handoff_id TEXT NOT NULL,
    principal TEXT NOT NULL,
    operation_id TEXT NOT NULL,
    evidence_digest TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY(tenant,handoff_id),
    FOREIGN KEY(tenant,operation_id) REFERENCES operations(tenant,operation_id)
);
CREATE INDEX IF NOT EXISTS idx_case_operations ON case_operations(tenant,operation_id);
"""

PROVIDER_SCHEMA = """
CREATE TABLE IF NOT EXISTS lineage (id INTEGER PRIMARY KEY CHECK(id=1), epoch TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS dispatch_claims (
    provider TEXT NOT NULL, account TEXT NOT NULL, external_key TEXT NOT NULL,
    correlation_token TEXT NOT NULL, request_digest TEXT NOT NULL,
    PRIMARY KEY(provider, account, external_key)
);
CREATE TABLE IF NOT EXISTS observation_sequence (revision INTEGER PRIMARY KEY AUTOINCREMENT);
CREATE TABLE IF NOT EXISTS remote_effects (
    provider TEXT NOT NULL,
    account TEXT NOT NULL,
    external_key TEXT NOT NULL,
    correlation_token TEXT NOT NULL,
    effect_id TEXT NOT NULL,
    request_digest TEXT NOT NULL,
    PRIMARY KEY(effect_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_provider_idempotency ON remote_effects(provider,account,external_key)
 WHERE provider='MOCK_IDEMPOTENT';
CREATE INDEX IF NOT EXISTS idx_remote_by_token ON remote_effects(provider,account,correlation_token);
"""


class SingleUseConnection(sqlite3.Connection):
    """Owns one context-manager scope; closes on exit. Never nest or reuse with blocks."""
    def __exit__(self, exc_type, exc, tb):
        try:
            return super().__exit__(exc_type, exc, tb)
        finally:
            self.close()


def connect(path: str, *, create: bool = False) -> sqlite3.Connection:
    """Open an existing store for one owning scope; creation is explicit."""
    con = sqlite3.connect(Path(path).resolve().as_uri() + ("?mode=rwc" if create else "?mode=rw"), uri=True, timeout=10, isolation_level=None, check_same_thread=False, factory=SingleUseConnection)
    try:
        con.row_factory = sqlite3.Row
        con.execute('PRAGMA foreign_keys=ON')
        con.execute('PRAGMA busy_timeout=10000')
        con.execute('PRAGMA journal_mode=WAL')
        return con
    except sqlite3.Error:
        con.close()
        raise


def initialize(db_path: str, provider_db_path: str) -> None:
    if Path(db_path).resolve() == Path(provider_db_path).resolve():
        raise ValueError("LEDGER_AND_PROVIDER_MUST_BE_SEPARATE")
    # An explicit schema boundary: never rewrite old evidence stores in place.
    ledger_new = False
    for path, schema in ((db_path, SCHEMA), (provider_db_path, PROVIDER_SCHEMA)):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with connect(path, create=True) as con:
            version = con.execute("PRAGMA user_version").fetchone()[0]
            existing = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' LIMIT 1").fetchone()
            if path == db_path:
                ledger_new = existing is None
            if (existing and version != 100) or version not in (0,100):
                raise ValueError("INCOMPATIBLE_STORAGE_SCHEMA: archive existing stores; use a fresh v1.0 pair")
            con.executescript(schema + "\nPRAGMA user_version=100;")

    # Establish a pair only when both sides are genuinely new and empty.
    with connect(db_path) as ledger, connect(provider_db_path) as provider:
        ledger.execute("BEGIN IMMEDIATE")
        provider.execute("BEGIN IMMEDIATE")
        if ledger_new:
            ledger.execute("INSERT OR IGNORE INTO signing_material VALUES(1,?)", (token_hex(32),))
        left = ledger.execute("SELECT epoch FROM lineage WHERE id=1").fetchone()
        right = provider.execute("SELECT epoch FROM lineage WHERE id=1").fetchone()
        if not left and not right and not ledger.execute("SELECT 1 FROM operations LIMIT 1").fetchone() and not provider.execute("SELECT 1 FROM remote_effects LIMIT 1").fetchone() and not provider.execute("SELECT 1 FROM dispatch_claims LIMIT 1").fetchone():
            epoch = str(uuid4())
            ledger.execute("INSERT INTO lineage VALUES(1,?)", (epoch,))
            provider.execute("INSERT INTO lineage VALUES(1,?)", (epoch,))


def continuity_ok(ledger, provider_path: str) -> bool:
    """Detect independently replaced databases; cannot detect rollback of both."""
    try:
        left = ledger.execute("SELECT epoch FROM lineage WHERE id=1").fetchone()
        with connect(provider_path, create=False) as provider:
            right = provider.execute("SELECT epoch FROM lineage WHERE id=1").fetchone()
        return bool(left and right and left[0] == right[0])
    except sqlite3.Error:
        return False


def probe_lineage_pair(ledger_path: str, provider_path: str, expected_epoch: str) -> bool:
    """Two read-only indexed lookups, no DB creation or per-operation work.

    This is a shallow health check, not an evidence or dispatch certificate.
    """
    try:
        def epoch(path):
            uri = Path(path).resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=0.2)) as con:
                row = con.execute("SELECT epoch FROM lineage WHERE id=1").fetchone()
                return row[0] if row else None
        return epoch(ledger_path) == epoch(provider_path) == expected_epoch
    except (sqlite3.Error, OSError, ValueError):
        return False

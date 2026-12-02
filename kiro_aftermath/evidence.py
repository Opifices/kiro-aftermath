"""Conservative evidence projection; no inference of remote absence from zero."""
import json

EFFECT_FIELDS = ('effect_id', 'request_digest', 'external_key', 'correlation_token')


def valid_effect_fields(values):
    """SQLite TEXT affinity is not a type guarantee; require nonempty UTF-8 strings."""
    try:
        return len(values) == 4 and all(isinstance(v, str) and bool(v) and bool(v.encode('utf-8')) for v in values)
    except UnicodeError:
        return False


def validate_observation(observation, *, key, token, request_digest):
    effects = observation['effects']
    ids = observation['effect_ids']
    if (not isinstance(effects, list) or not isinstance(ids, list) or
            any(not isinstance(e, dict) or set(e) != set(EFFECT_FIELDS) or
                not valid_effect_fields(tuple(e[n] for n in EFFECT_FIELDS)) for e in effects) or
            any(not isinstance(x, str) or not x for x in ids)):
        return False
    return (len(effects) == observation['observed_count'] == len(set(ids)) == len(ids)
            and {e['effect_id'] for e in effects} == set(ids)
            and all(e['request_digest'] == request_digest and e['external_key'] == key
                    and e['correlation_token'] == token for e in effects))

def project_history(rows):
    def result(state, multiplicity, source):
        return dict(effect_knowledge=state, multiplicity=multiplicity, source=source,
                    coverage='SIMULATOR_ONLY', absence_proven=False)
    previous = set()
    revision = None
    epoch = None
    for row in rows:
        evidence = json.loads(row['evidence_json'])
        ids = set(evidence['effect_ids'])
        if (row['outcome'] == 'CONFLICTING_EVIDENCE' or len(ids) != row['observed_count']
                or (epoch is not None and epoch != evidence['provider_epoch'])
                or (revision == row['provider_revision'] and ids != previous)
                or not previous.issubset(ids)):
            return result('CONFLICTING_EVIDENCE', 'UNDETERMINED', 'MOCK_OBSERVATIONS_CONFLICT')
        revision, epoch, previous = row['provider_revision'], evidence['provider_epoch'], ids
    if previous:
        return result('EFFECT_CONFIRMED', 'ONE' if len(previous)==1 else 'MULTIPLE', 'MOCK_PROVIDER_EXHAUSTIVE_LOCAL_READ')
    return result('UNKNOWN', 'UNDETERMINED', 'NEGATIVE_MOCK_READ_NOT_ABSENCE_PROOF' if rows else 'NO_OBSERVATION')


def validate_history(rows, events, *, key, token, request_digest):
    """Verify a bijection of local observations and their intact event witnesses.

    This detects partial local damage, not coordinated deletion/rewrite of both
    copies. Never reconstruct missing evidence or infer absence from damage.
    """
    from .core import digest
    from .json_boundary import strict_json
    witnesses = {}
    for event in events:
        details = strict_json(event['details_json'])
        if not isinstance(details, dict) or digest(details) != event['evidence_digest']:
            raise ValueError('Event integrity mismatch')
        if event['event_type'] == 'PROVIDER_OBSERVATION':
            oid = details['observation_id']
            if not isinstance(oid, str) or oid in witnesses:
                raise ValueError('Duplicate observation witness')
            witnesses[oid] = details
    for row in rows:
        ev = strict_json(row['evidence_json'])
        if not isinstance(ev, dict):
            raise ValueError('Observation must be an object')
        for name in ('observation_id', 'source', 'observed_at', 'provider_revision', 'observed_count'):
            if type(ev[name]) is not type(row[name]) or ev[name] != row[name]:
                raise ValueError('Observation metadata mismatch')
        if not isinstance(ev['effects'], list) or not isinstance(ev['effect_ids'], list):
            raise ValueError('Invalid effects shape')
        if (ev['source'] != 'MOCK_PROVIDER_EXHAUSTIVE_LOCAL_READ' or
                ev['authentic_vendor_attestation'] is not False or
                ev['complete_for_mock_database'] is not True or
                ev['provider_revision'] <= 0 or ev['observed_count'] < 0):
            raise ValueError('Invalid observation scope')
        from datetime import datetime
        if datetime.fromisoformat(ev['observed_at']).utcoffset() is None:
            raise ValueError('Observation timestamp requires offset')
        valid = validate_observation(ev, key=key, token=token, request_digest=request_digest)
        outcome = 'CONFLICTING_EVIDENCE' if not valid else 'EFFECT_CONFIRMED' if ev['observed_count'] else 'UNKNOWN'
        if row['outcome'] != outcome:
            raise ValueError('Observation outcome mismatch')
        witness = witnesses.pop(row['observation_id'], None)
        if witness is None or digest(witness) != digest(ev):
            raise ValueError('Observation witness mismatch')
    if witnesses:
        raise ValueError('Missing observation rows')
    return project_history(rows)


def ordered_attempts(con, tenant, op_id):
    """Use v2 durable witness ordinals; legacy rows retain SQLite insertion order.

    Legacy v100 histories did not record explicit ordinals. Their rowid order
    is best-effort local insertion order, not a proof of chronology after export.
    Call only after validation or propagate the integrity error.
    """
    from .json_boundary import strict_json
    rows = list(con.execute('SELECT attempt_id,binding_id,state,created_at,updated_at FROM attempts WHERE tenant=? AND operation_id=? ORDER BY rowid', (tenant,op_id)))
    ordinals = {}
    for event in con.execute("SELECT details_json FROM events WHERE tenant=? AND operation_id=? AND event_type IN ('MAY_HAVE_BEEN_SENT','ORPHANED_DISPATCH_CLAIM_RECOVERED')", (tenant,op_id)):
        details = strict_json(event['details_json'])
        aid = details['attempt_id']
        if aid in ordinals:
            raise ValueError('Duplicate attempt witness')
        n = details.get('ordinal') if details.get('witness_version') == 2 else None
        if details.get('witness_version') == 2 and (type(n) is not int or n < 1):
            raise ValueError('Invalid attempt ordinal')
        ordinals[aid] = n
    if set(ordinals) != {row['attempt_id'] for row in rows}:
        raise ValueError('Missing attempt or start witness')
    legacy = [r for r in rows if ordinals[r['attempt_id']] is None]
    newer = sorted((r for r in rows if ordinals[r['attempt_id']] is not None), key=lambda r: ordinals[r['attempt_id']])
    if [ordinals[r['attempt_id']] for r in newer] != list(range(len(legacy)+1, len(rows)+1)):
        raise ValueError('Attempt ordinal gap or collision')
    return legacy + newer


def validate_operation_history(con, tenant, op_id, op, binding, events):
    """Verify operational witnesses; legacy decisions match by multiset, not time."""
    from collections import Counter, defaultdict
    from .core import digest, validate_timestamp, validate_text
    from .json_boundary import strict_json

    def require(condition):
        if not condition:
            raise ValueError('Operational witness mismatch')

    attempts = ordered_attempts(con, tenant, op_id)
    decisions = {r['decision_id']: r for r in con.execute('SELECT * FROM decisions WHERE tenant=? AND operation_id=?', (tenant, op_id))}
    scope = dict(provider=op['provider'], account=op['account'], type=op['operation_type'],
                 business_operation_id=op['business_operation_id'], payload=strict_json(op['payload_json']))
    contract = con.execute('SELECT contract_digest FROM operation_contracts WHERE tenant=? AND operation_id=?', (tenant, op_id)).fetchone()[0]
    validate_timestamp(op["created_at"])
    for row in attempts:
        validate_text(row["attempt_id"])
        validate_text(row["binding_id"])
        validate_timestamp(row["created_at"])
        validate_timestamp(row["updated_at"])
    for row in decisions.values():
        validate_text(row["decision_id"])
        validate_timestamp(row["created_at"])
    prepared = 0
    by_attempt = defaultdict(list)
    legacy = Counter()

    def action_digest(mode):
        return digest(dict(operation_id=op_id, key_mode=mode, binding_id=binding['binding_id'], request_digest=op['request_digest']))

    def deny_digests(mode):
        return {digest(dict(operation_id=op_id, key_mode=mode, simulate_timeout_after_commit=a, simulate_timeout_before_provider=b))
                for a,b in [(False,False),(True,False),(False,True)]}

    def check_decision(details, verdict, action, reason, fingerprint):
        if details.get('witness_version') == 2:
            row = decisions.pop(details['decision_id'], None)
            require(row is not None and (row['verdict'],row['action'],row['reason_code'],row['action_digest']) == (verdict,action,reason,fingerprint))
        else:
            require('witness_version' not in details)
            legacy[(verdict,action,reason)] += 1

    require(bool(events) and events[0]['event_type'] == 'PREPARED')
    for event in events:
        details = strict_json(event['details_json'])
        require(isinstance(details, dict) and digest(details) == event['evidence_digest'])
        validate_text(event["event_id"])
        validate_timestamp(event['occurred_at'])
        kind = event['event_type']
        if kind == 'PREPARED':
            prepared += 1
            require(details == {**scope, 'contract_digest': contract})
        elif kind == 'DISPATCH_DENIED':
            mode, verdict, reason = details['key_mode'], details['verdict'], details['reason_code']
            require(details['operation_id'] == op_id and mode in ('INITIAL','SAME_KEY','FRESH_KEY') and verdict in ('BLOCK','REVIEW','NEED_OBSERVATION') and details['dispatch_authorized'] is False)
            if details.get('witness_version') == 2:
                require(details['action_digest'] in deny_digests(mode))
            check_decision(details, verdict, mode, reason, details.get('action_digest'))
        elif kind != 'PROVIDER_OBSERVATION':
            require(kind in ('MAY_HAVE_BEEN_SENT','ORPHANED_DISPATCH_CLAIM_RECOVERED','RESPONSE_RECEIVED','CHANNEL_TIMEOUT','TRANSPORT_ERROR','UNCERTAIN_AFTER_GATEWAY_INTERRUPTION','LATE_TRANSPORT_OUTCOME'))
            by_attempt[details['attempt_id']].append((kind, details))
    require(prepared == 1 and set(by_attempt) == {r['attempt_id'] for r in attempts})
    for ordinal, attempt in enumerate(attempts, 1):
        require(attempt['binding_id'] == binding['binding_id'])
        records = by_attempt[attempt['attempt_id']]
        start, details = records[0]
        require(start in ('MAY_HAVE_BEEN_SENT','ORPHANED_DISPATCH_CLAIM_RECOVERED'))
        if 'witness_version' in details:
            require(details['witness_version'] == 2 and details['ordinal'] == ordinal)
        if start == 'ORPHANED_DISPATCH_CLAIM_RECOVERED':
            require(ordinal == 1 and details['absence_proven'] is False)
            state = 'CHANNEL_TIMEOUT'
        else:
            mode = 'INITIAL' if ordinal == 1 else 'SAME_KEY'
            reason = 'INITIAL_DISPATCH' if ordinal == 1 else 'SAME_KEY_RETRY_PROVEN'
            if details.get('witness_version') == 2:
                require(details['action'] == mode and details['reason_code'] == reason and details['action_digest'] == action_digest(mode))
            check_decision(details, 'ADMIT', mode, reason, action_digest(mode))
            state = 'MAY_HAVE_BEEN_SENT'
        late = False
        recovered = False
        for kind, details in records[1:]:
            if kind == 'LATE_TRANSPORT_OUTCOME':
                require(state == 'CHANNEL_TIMEOUT' and recovered and not late and details['transport_outcome'] in ('RESPONSE_RECEIVED','CHANNEL_TIMEOUT','TRANSPORT_ERROR'))
                late = True
            else:
                require(state == 'MAY_HAVE_BEEN_SENT' and kind in ('RESPONSE_RECEIVED','CHANNEL_TIMEOUT','TRANSPORT_ERROR','UNCERTAIN_AFTER_GATEWAY_INTERRUPTION'))
                recovered = kind == 'UNCERTAIN_AFTER_GATEWAY_INTERRUPTION'
                state = 'CHANNEL_TIMEOUT' if recovered else kind
                require(details.get('transport_outcome',state) == state)
        require(state == attempt['state'])
    actual = Counter()
    for row in decisions.values():
        mode = row['action']
        require(mode in ('INITIAL','SAME_KEY','FRESH_KEY'))
        if row['verdict'] == 'ADMIT':
            require(row['action_digest'] == action_digest(mode))
        else:
            require(row['action_digest'] in deny_digests(mode))
        actual[(row['verdict'],mode,row['reason_code'])] += 1
    require(actual == legacy)

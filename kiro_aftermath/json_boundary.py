"""Strict JSON decoding before validation or use of persisted evidence."""
import json
import math


def strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('Duplicate JSON member')
            result[key] = value
        return result
    def reject_constant(value):
        raise ValueError('Non-finite JSON number')
    def check(value, depth=0):
        if depth > 64:
            raise ValueError('JSON nesting exceeds 64')
        if isinstance(value, str):
            value.encode('utf-8')
        elif isinstance(value, float) and not math.isfinite(value):
            raise ValueError('Non-finite JSON number')
        elif isinstance(value, dict):
            for k, v in value.items():
                check(k, depth+1); check(v, depth+1)
        elif isinstance(value, list):
            for v in value:
                check(v, depth+1)
    if isinstance(raw, bytes):
        raw = raw.decode('utf-8')
    result = json.loads(raw, object_pairs_hook=pairs, parse_constant=reject_constant)
    check(result)
    return result

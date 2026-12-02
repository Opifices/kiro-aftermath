"""Conservative impact propagation for agent workflow graphs.

Classification is intentionally restrictive. A positive non-interference proof
requires a trusted, exhaustive read/dependency-set certificate; callers must not
accept a text assertion from an LLM as such a certificate.
"""
from __future__ import annotations
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class Edge:
    source: str
    target: str
    certainty: str = "POSSIBLE"  # PROVEN | POSSIBLE

    def __post_init__(self):
        if self.certainty not in ("PROVEN", "POSSIBLE"):
            raise ValueError("Invalid edge certainty")


def classify_impact(*, nodes: Iterable[str], seeds: Iterable[str],
                    edges: Iterable[Edge], certified_independent: Iterable[str] = ()) -> dict[str, str]:
    """Sound if graph coverage and all independence certificates are sound.

    Reachability propagates uncertainty through *every* descendant. For nodes
    not reached, PRESERVABLE additionally requires an affirmative certificate
    and PRESERVABLE status for every recorded ancestor. Cycles without a
    sufficiently strong non-interference proof remain UNRESOLVED.
    """
    universe = set(nodes)
    origins = set(seeds)
    universe.update(origins)
    certified = set(certified_independent)
    outgoing: dict[str, list[Edge]] = defaultdict(list)
    incoming: dict[str, set[str]] = defaultdict(set)
    for edge in edges:
        universe.update((edge.source, edge.target))
        outgoing[edge.source].append(edge)
        incoming[edge.target].add(edge.source)

    level = {node: -1 for node in universe}
    pending = deque()
    for seed in origins:
        level[seed] = 2
        pending.append(seed)
    while pending:
        node = pending.popleft()
        for edge in outgoing[node]:
            strength = min(level[node], 2 if edge.certainty == "PROVEN" else 1)
            if strength > level[edge.target]:
                level[edge.target] = strength
                pending.append(edge.target)

    result: dict[str, str] = {}
    for node, state in level.items():
        if state == 2:
            result[node] = "RECHECK_REQUIRED"
        elif state == 1:
            result[node] = "MAYBE_AFFECTED"
        else:
            result[node] = "UNRESOLVED"

    # Greatest fixed point: an ancestor must be certifiably independent too.
    preservable = {node for node in universe if level[node] == -1 and node in certified}
    while True:
        previous = preservable.copy()
        preservable = {node for node in preservable if incoming[node] <= previous}
        if preservable == previous:
            break
    for node in preservable:
        result[node] = "PRESERVABLE"
    return dict(sorted(result.items()))

"""Causal safety properties imported from Aftermath 4.0 into v0.5.

Tests exercise kiro_aftermath.impact directly, NOT a copied reference model.
The randomized independent oracle uses the *complete hidden graph* and grants
certificates ONLY for vertices with exhaustive observed incoming dependencies.
No universal causal completeness of arbitrary LLM contexts is claimed.
"""
from __future__ import annotations

from collections import defaultdict, deque
from random import Random

import pytest

from kiro_aftermath.impact import Edge, classify_impact


STATUS = {"RECHECK_REQUIRED", "MAYBE_AFFECTED", "PRESERVABLE", "UNRESOLVED"}


def reachability(nodes, edges, seeds):
    """Independent oracle: ignore certainty and traverse all real edges."""
    children = defaultdict(set)
    for source, target in edges:
        children[source].add(target)
    reached = set(seeds)
    work = list(seeds)
    while work:
        for target in children[work.pop()]:
            if target not in reached:
                reached.add(target)
                work.append(target)
    return reached


def test_possible_edge_contaminates_all_proven_descendants():
    result = classify_impact(
        nodes=["bad", "a", "b", "c"], seeds=["bad"],
        edges=[Edge("bad", "a", "POSSIBLE"),
               Edge("a", "b", "PROVEN"), Edge("b", "c", "PROVEN")],
        certified_independent=["a", "b", "c"],
    )
    assert result == {
        "bad": "RECHECK_REQUIRED", "a": "MAYBE_AFFECTED",
        "b": "MAYBE_AFFECTED", "c": "MAYBE_AFFECTED",
    }


def test_proven_path_overrides_an_alternative_possible_path():
    result = classify_impact(
        nodes=["s", "x", "y"], seeds=["s"],
        edges=[Edge("s", "x", "POSSIBLE"), Edge("s", "y", "PROVEN"),
               Edge("y", "x", "PROVEN")], certified_independent=["x"],
    )
    assert result["x"] == "RECHECK_REQUIRED"


def test_unrelated_node_needs_positive_certificate():
    assert classify_impact(nodes=["s", "free"], seeds=["s"],
                           edges=[])["free"] == "UNRESOLVED"


def test_certified_isolated_node_is_preservable():
    assert classify_impact(nodes=["s", "free"], seeds=["s"], edges=[],
                           certified_independent=["free"])["free"] == "PRESERVABLE"


def test_certified_child_of_uncertified_parent_is_not_preservable():
    result = classify_impact(nodes=["u", "v"], seeds=[],
                             edges=[Edge("u", "v", "PROVEN")],
                             certified_independent=["v"])
    assert result["v"] == "UNRESOLVED"


def test_missing_certificate_propagates_upward_to_all_dependents():
    result = classify_impact(nodes=["u", "v", "w"], seeds=[],
                             edges=[Edge("u", "v", "PROVEN"), Edge("v", "w", "PROVEN")],
                             certified_independent=["v", "w"])
    assert result["u"] == "UNRESOLVED"
    assert result["v"] == "UNRESOLVED"
    assert result["w"] == "UNRESOLVED"


def test_complete_chain_of_independence_certificates_is_preserved():
    result = classify_impact(nodes=["s", "u", "v"], seeds=["s"],
                             edges=[Edge("u", "v", "PROVEN")],
                             certified_independent=["u", "v"])
    assert result["u"] == result["v"] == "PRESERVABLE"


def test_unaffected_cycle_with_complete_certificates_is_preserved():
    result = classify_impact(nodes=["s", "u", "v"], seeds=["s"],
                             edges=[Edge("u", "v"), Edge("v", "u")],
                             certified_independent=["u", "v"])
    assert result["u"] == result["v"] == "PRESERVABLE"


def test_cycle_with_one_missing_certificate_is_unresolved():
    result = classify_impact(nodes=["u", "v"], seeds=[],
                             edges=[Edge("u", "v"), Edge("v", "u")],
                             certified_independent=["u"])
    assert result["u"] == result["v"] == "UNRESOLVED"


def test_seed_inside_cycle_contaminates_all_nodes():
    result = classify_impact(nodes=["u", "v"], seeds=["u"],
                             edges=[Edge("u", "v"), Edge("v", "u")],
                             certified_independent=["u", "v"])
    assert result["u"] != "PRESERVABLE" and result["v"] != "PRESERVABLE"


def test_unknown_edge_strength_is_rejected():
    with pytest.raises(ValueError):
        Edge("a", "b", "AGENT_ASSERTION")


def test_nodes_referenced_only_by_edges_are_classified():
    result = classify_impact(nodes=[], seeds=["a"], edges=[Edge("a", "b")])
    assert result.keys() == {"a", "b"}


def test_output_is_always_sorted_and_uses_closed_status_vocabulary():
    result = classify_impact(nodes=["z", "a"], seeds=["z"], edges=[])
    assert list(result) == sorted(result)
    assert set(result.values()) <= STATUS


def test_duplicate_edges_do_not_change_impact():
    edges = [Edge("s", "a", "POSSIBLE"), Edge("a", "b", "PROVEN")]
    kwargs = dict(nodes=["s", "a", "b"], seeds=["s"], certified_independent=["a", "b"])
    assert classify_impact(edges=edges, **kwargs) == classify_impact(edges=edges * 5, **kwargs)


def test_permutation_of_edges_and_nodes_is_semantically_irrelevant():
    rng = Random(2026)
    nodes = ["s", "a", "b", "c", "isolated"]
    edges = [Edge("s", "a", "POSSIBLE"), Edge("a", "b", "PROVEN"),
             Edge("c", "b", "POSSIBLE")]
    kw = dict(seeds=["s"], certified_independent=["c", "isolated"])
    expected = classify_impact(nodes=nodes, edges=edges, **kw)
    for _ in range(300):
        n, e = nodes.copy(), edges.copy()
        rng.shuffle(n)
        rng.shuffle(e)
        assert classify_impact(nodes=n, edges=e, **kw) == expected


def test_more_possible_edges_cannot_increase_preservation():
    rng = Random(617)
    for _ in range(1200):
        size = rng.randint(2, 10)
        nodes = [str(i) for i in range(size)]
        edges = [Edge(src, dst, rng.choice(["PROVEN", "POSSIBLE"]))
                 for src in nodes for dst in nodes if src != dst and rng.random() < 0.15]
        certs = [n for n in nodes if rng.random() < 0.7]
        before = classify_impact(nodes=nodes, seeds=[nodes[0]], edges=edges,
                                 certified_independent=certs)
        extension = [Edge(rng.choice(nodes), rng.choice(nodes), "POSSIBLE") for _ in range(4)]
        after = classify_impact(nodes=nodes, seeds=[nodes[0]],
                                edges=edges + extension, certified_independent=certs)
        for node in nodes:
            if after[node] == "PRESERVABLE":
                assert before[node] == "PRESERVABLE"


def test_more_fault_seeds_cannot_increase_preservation():
    rng = Random(328)
    for _ in range(700):
        nodes = [str(i) for i in range(rng.randint(2, 9))]
        edges = [Edge(a, b, "POSSIBLE") for a in nodes for b in nodes
                 if a != b and rng.random() < 0.13]
        certs = [n for n in nodes if rng.random() < 0.8]
        before = classify_impact(nodes=nodes, seeds=[nodes[0]], edges=edges,
                                 certified_independent=certs)
        after = classify_impact(nodes=nodes, seeds=[nodes[0], nodes[-1]], edges=edges,
                                certified_independent=certs)
        assert {v for v, st in after.items() if st == "PRESERVABLE"} <= {
            v for v, st in before.items() if st == "PRESERVABLE"
        }


def test_more_certificates_cannot_reduce_preservation_with_fixed_graph():
    rng = Random(538)
    for _ in range(800):
        nodes = [str(i) for i in range(rng.randint(2, 9))]
        edges = [Edge(a, b, rng.choice(["PROVEN", "POSSIBLE"]))
                 for a in nodes for b in nodes if a != b and rng.random() < 0.2]
        before_cert = {n for n in nodes if rng.random() < 0.4}
        after_cert = before_cert | {n for n in nodes if rng.random() < 0.5}
        kw = dict(nodes=nodes, seeds=[nodes[0]], edges=edges)
        before = classify_impact(**kw, certified_independent=before_cert)
        after = classify_impact(**kw, certified_independent=after_cert)
        assert {v for v, st in before.items() if st == "PRESERVABLE"} <= {
            v for v, st in after.items() if st == "PRESERVABLE"
        }


def test_seeded_hidden_graph_oracle_no_false_preservation_under_truthful_certificates():
    rng = Random(914)  # same seed as the Aftermath 4.0 hidden-edge test
    preserved = 0
    for _ in range(3500):
        n = rng.randint(2, 9)
        nodes = [str(i) for i in range(n)]
        real = [(src, dst) for src in nodes for dst in nodes
                if src != dst and rng.random() < 0.16]
        observed = [pair for pair in real if rng.random() < 0.73]
        observed_set = set(observed)
        # The certificate is permitted only if all *real* incoming edges are known.
        valid_certs = {node for node in nodes
                       if all((src, dst) in observed_set for src, dst in real if dst == node)}
        # Every tested certification is truthful by construction, never LLM-authored.
        edges = [Edge(src, dst, rng.choice(["PROVEN", "POSSIBLE"]))
                 for src, dst in observed]
        observed_result = classify_impact(nodes=nodes, seeds=["0"], edges=edges,
                                          certified_independent=valid_certs)
        true_impact = reachability(nodes, real, {"0"})
        for node, status in observed_result.items():
            if status == "PRESERVABLE":
                preserved += 1
                assert node not in true_impact, (
                    f"false preservation: node={node}, real={real}, observed={observed}"
                )
    assert preserved > 0  # Ensure the generator didn't vacuously avoid PRESERVABLE.


def test_seeded_randomized_invariant_every_preserved_node_has_certified_ancestors():
    rng = Random(638)
    for _ in range(2000):
        nodes = [str(i) for i in range(rng.randint(2, 12))]
        edges = [Edge(a, b, rng.choice(["POSSIBLE", "PROVEN"]))
                 for a in nodes for b in nodes if a != b and rng.random() < 0.14]
        certs = {n for n in nodes if rng.random() < 0.7}
        result = classify_impact(nodes=nodes, seeds=[nodes[0]], edges=edges,
                                 certified_independent=certs)
        ancestors = defaultdict(set)
        for e in edges:
            ancestors[e.target].add(e.source)
        for node, state in result.items():
            if state == "PRESERVABLE":
                assert node in certs
                assert all(result[parent] == "PRESERVABLE" for parent in ancestors[node])


def test_falsifiability_oracle_rejects_naive_preservation_without_ancestor_closure():
    """A deliberately wrong implementation is rejected by the real-reachability oracle."""
    real = [("seed", "u"), ("u", "v")]
    observed = [("u", "v")]  # omitted incoming edge seed -> u
    valid = {"v"}  # u has no valid cert: its incoming edge was hidden

    # Mutant assumes any certified, observed-unreachable node is safe.
    naive = {"v"} - reachability(["seed", "u", "v"], observed, {"seed"})
    assert "v" in naive and "v" in reachability(["seed", "u", "v"], real, {"seed"})
    actual = classify_impact(nodes=["seed", "u", "v"], seeds=["seed"],
                             edges=[Edge("u", "v", "PROVEN")],
                             certified_independent=valid)
    assert actual["v"] == "UNRESOLVED"


def test_falsifiability_oracle_rejects_an_algorithm_ignoring_possible_edges():
    real = [("seed", "u"), ("u", "v")]
    observed = [Edge("seed", "u", "POSSIBLE"), Edge("u", "v", "PROVEN")]
    # Wrong mutation: only traverse PROVEN edges.
    mutated_reach = reachability(["seed", "u", "v"],
                                 [(e.source, e.target) for e in observed if e.certainty == "PROVEN"],
                                 {"seed"})
    assert "v" not in mutated_reach
    result = classify_impact(nodes=["seed", "u", "v"], seeds=["seed"], edges=observed,
                             certified_independent=["v"])
    assert result["v"] == "MAYBE_AFFECTED"

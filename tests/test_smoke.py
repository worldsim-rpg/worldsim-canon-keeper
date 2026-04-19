from worldsim_canon_keeper.agent import (
    _check_location_graph,
    _check_patch_monotonicity,
    _check_references,
)


def test_import():
    from worldsim_canon_keeper import validate  # noqa: F401


def test_prompts_exist():
    from pathlib import Path

    p = Path(__file__).parent.parent / "prompts" / "consistency_check.md"
    assert p.exists()


def test_references_ok():
    snap = {
        "locations": [{"id": "loc_a", "connections": ["loc_b"]},
                      {"id": "loc_b", "connections": ["loc_a"]}],
        "characters": [{"id": "c1", "location_id": "loc_a",
                        "faction_ids": ["f1"]}],
        "factions": [{"id": "f1"}],
        "secrets": [{"id": "s1", "known_by": ["c1"]}],
        "arcs": [{"id": "a1", "involved_entities": ["c1", "f1"]}],
    }
    assert _check_references(snap) == []


def test_references_broken():
    snap = {
        "locations": [],
        "characters": [{"id": "c1", "location_id": "loc_nope"}],
        "factions": [],
        "secrets": [{"id": "s1", "known_by": ["c_missing"]}],
        "arcs": [{"id": "a1", "involved_entities": ["x_missing"]}],
    }
    issues = _check_references(snap)
    assert any("unknown location" in i for i in issues)
    assert any("known_by unknown" in i for i in issues)
    assert any("references unknown entity" in i for i in issues)


def test_location_graph_bidirectional():
    snap = {
        "locations": [
            {"id": "loc_a", "connections": ["loc_b"]},
            {"id": "loc_b", "connections": []},
        ]
    }
    issues = _check_location_graph(snap)
    assert any("not bidirectional" in i for i in issues)


def test_location_graph_unknown_neighbor():
    snap = {"locations": [{"id": "loc_a", "connections": ["loc_ghost"]}]}
    issues = _check_location_graph(snap)
    assert any("unknown" in i for i in issues)


def test_patch_monotonicity_progress():
    before = {"arcs": [{"id": "a1", "progress": 0.6}]}
    patch = {
        "world_changes": [
            {"entity_type": "arc", "id": "a1",
             "field": "progress", "op": "set", "value": 0.2}
        ]
    }
    issues = _check_patch_monotonicity(patch, before)
    assert any("decreases" in i for i in issues)


def test_patch_monotonicity_resurrection():
    before = {"characters": [{"id": "c1", "condition": "dead"}]}
    patch = {
        "world_changes": [
            {"entity_type": "character", "id": "c1",
             "field": "condition", "op": "set", "value": "ok"}
        ]
    }
    issues = _check_patch_monotonicity(patch, before)
    assert any("resurrected" in i for i in issues)


def test_patch_monotonicity_forget_fact():
    patch = {
        "world_changes": [
            {"entity_type": "character", "id": "c1",
             "field": "known_facts", "op": "remove", "value": "x"}
        ]
    }
    issues = _check_patch_monotonicity(patch, {})
    assert any("cannot be removed" in i for i in issues)

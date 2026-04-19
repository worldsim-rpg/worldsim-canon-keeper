"""Contract-тесты canon-keeper.

Детерминированный слой тестируется без LLM. LLM-слой — с мок-клиентом.
"""

import json
from unittest.mock import MagicMock, patch

import pytest

from worldsim_canon_keeper.agent import (
    _check_location_graph,
    _check_patch_monotonicity,
    _check_references,
    validate,
)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _mock_client(response: str) -> MagicMock:
    client = MagicMock()
    client.complete.return_value = response
    return client


CLEAN_SNAPSHOT = {
    "locations": [
        {"id": "loc_a", "name": "Доки", "short_description": "d", "connections": ["loc_b"]},
        {"id": "loc_b", "name": "Рынок", "short_description": "d", "connections": ["loc_a"]},
    ],
    "characters": [
        {"id": "pc", "name": "Игрок", "is_player": True, "location_id": "loc_a"}
    ],
    "factions": [],
    "secrets": [],
    "arcs": [],
}


# ---------------------------------------------------------------------------
# _check_references
# ---------------------------------------------------------------------------


def test_check_references_clean():
    assert _check_references(CLEAN_SNAPSHOT) == []


def test_check_references_unknown_location():
    snap = {
        "locations": [{"id": "loc_a", "name": "A", "short_description": "d"}],
        "characters": [{"id": "pc", "name": "P", "location_id": "loc_unknown"}],
        "factions": [], "secrets": [], "arcs": [],
    }
    issues = _check_references(snap)
    assert any("loc_unknown" in i for i in issues)


def test_check_references_secret_unknown_knower():
    snap = {
        "locations": [{"id": "loc_a", "name": "A", "short_description": "d"}],
        "characters": [{"id": "pc", "name": "P", "location_id": "loc_a"}],
        "factions": [],
        "secrets": [{"id": "s1", "truth": "t", "known_by": ["ghost_npc"]}],
        "arcs": [],
    }
    issues = _check_references(snap)
    assert any("ghost_npc" in i for i in issues)


def test_check_references_arc_unknown_entity():
    snap = {
        "locations": [{"id": "loc_a", "name": "A", "short_description": "d"}],
        "characters": [], "factions": [],
        "secrets": [],
        "arcs": [{"id": "arc_1", "title": "T", "involved_entities": ["nonexistent"]}],
    }
    issues = _check_references(snap)
    assert any("nonexistent" in i for i in issues)


# ---------------------------------------------------------------------------
# _check_location_graph
# ---------------------------------------------------------------------------


def test_check_location_graph_bidirectional():
    snap = {
        "locations": [
            {"id": "loc_a", "connections": ["loc_b"]},
            {"id": "loc_b", "connections": ["loc_a"]},
        ]
    }
    assert _check_location_graph(snap) == []


def test_check_location_graph_not_bidirectional():
    snap = {
        "locations": [
            {"id": "loc_a", "connections": ["loc_b"]},
            {"id": "loc_b", "connections": []},
        ]
    }
    issues = _check_location_graph(snap)
    assert any("not bidirectional" in i or "loc_a" in i for i in issues)


def test_check_location_graph_unknown_neighbor():
    snap = {
        "locations": [
            {"id": "loc_a", "connections": ["loc_ghost"]},
        ]
    }
    issues = _check_location_graph(snap)
    assert any("loc_ghost" in i for i in issues)


# ---------------------------------------------------------------------------
# _check_patch_monotonicity
# ---------------------------------------------------------------------------


def test_patch_monotonicity_arc_progress_decrease():
    before = {"arcs": [{"id": "arc_1", "progress": 0.8}]}
    patch = {
        "world_changes": [
            {"entity_type": "arc", "id": "arc_1", "field": "progress", "op": "set", "value": 0.3}
        ]
    }
    issues = _check_patch_monotonicity(patch, before)
    assert any("arc_1" in i and "decreases" in i for i in issues)


def test_patch_monotonicity_arc_progress_increase():
    before = {"arcs": [{"id": "arc_1", "progress": 0.3}]}
    patch = {
        "world_changes": [
            {"entity_type": "arc", "id": "arc_1", "field": "progress", "op": "set", "value": 0.7}
        ]
    }
    assert _check_patch_monotonicity(patch, before) == []


def test_patch_monotonicity_resurrection():
    before = {"characters": [{"id": "npc_mira", "condition": "dead"}]}
    patch = {
        "world_changes": [
            {"entity_type": "character", "id": "npc_mira", "field": "condition", "op": "set", "value": "ok"}
        ]
    }
    issues = _check_patch_monotonicity(patch, before)
    assert any("npc_mira" in i and "resurrected" in i for i in issues)


def test_patch_monotonicity_known_facts_remove():
    before = {}
    patch = {
        "world_changes": [
            {"entity_type": "player_progression", "id": "_", "field": "known_facts", "op": "remove", "value": "old"}
        ]
    }
    issues = _check_patch_monotonicity(patch, before)
    assert any("known_facts" in i for i in issues)


def test_patch_monotonicity_empty_patch():
    assert _check_patch_monotonicity({"world_changes": []}, {}) == []


# ---------------------------------------------------------------------------
# validate — full flow
# ---------------------------------------------------------------------------


def test_validate_clean_snapshot_ok():
    llm_resp = json.dumps({"ok": True, "issues": [], "fixed": []})
    client = _mock_client(llm_resp)
    with patch("worldsim_canon_keeper.agent.load_prompt", return_value="system"):
        result = validate({"mode": "init", "snapshot": CLEAN_SNAPSHOT}, client=client, model="m")
    assert result["ok"] is True
    assert result["issues"] == []


def test_validate_bad_references_no_llm_call():
    bad_snap = {
        "locations": [], "factions": [], "secrets": [], "arcs": [],
        "characters": [{"id": "pc", "name": "P", "location_id": "loc_nonexistent"}],
    }
    client = _mock_client("")
    with patch("worldsim_canon_keeper.agent.load_prompt", return_value="system"):
        result = validate({"mode": "init", "snapshot": bad_snap}, client=client, model="m")
    assert result["ok"] is False
    assert len(result["issues"]) > 0
    client.complete.assert_not_called()


def test_validate_llm_returns_issues():
    llm_resp = json.dumps({
        "ok": False,
        "issues": ["Мира всё ещё знает тайну, хотя её не должно быть"],
        "fixed": [],
    })
    client = _mock_client(llm_resp)
    with patch("worldsim_canon_keeper.agent.load_prompt", return_value="system"):
        result = validate({"mode": "init", "snapshot": CLEAN_SNAPSHOT}, client=client, model="m")
    assert result["ok"] is False
    assert len(result["issues"]) == 1


def test_validate_llm_invalid_json_returns_ok_with_warning():
    client = _mock_client("Not JSON at all.")
    with patch("worldsim_canon_keeper.agent.load_prompt", return_value="system"):
        result = validate({"mode": "init", "snapshot": CLEAN_SNAPSHOT}, client=client, model="m")
    assert result["ok"] is True
    assert any("invalid JSON" in i for i in result["issues"])


def test_validate_patch_mode_monotonicity():
    before = {"arcs": [{"id": "arc_1", "progress": 0.9}]}
    patch_data = {
        "world_changes": [
            {"entity_type": "arc", "id": "arc_1", "field": "progress", "op": "set", "value": 0.1}
        ]
    }
    client = _mock_client("")
    with patch("worldsim_canon_keeper.agent.load_prompt", return_value="system"):
        result = validate(
            {"mode": "patch", "snapshot": CLEAN_SNAPSHOT, "patch": patch_data, "snapshot_before": before},
            client=client, model="m"
        )
    assert result["ok"] is False
    assert any("arc_1" in i for i in result["issues"])


# ---------------------------------------------------------------------------
# MANIFEST contract
# ---------------------------------------------------------------------------


def test_manifest_exported():
    from worldsim_canon_keeper import MANIFEST
    from worldsim_schemas import AgentPhase
    assert MANIFEST.phase == AgentPhase.CANON_VALIDATE
    assert callable(getattr(__import__("worldsim_canon_keeper"), MANIFEST.entrypoint, None))

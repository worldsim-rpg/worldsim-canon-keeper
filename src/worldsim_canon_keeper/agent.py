"""
canon-keeper — валидатор инвариантов мира.

Два слоя: детерминированный (Python) + LLM (`consistency_check.md`).
Возвращает {"ok": bool, "issues": [str], "fixed": [PatchOp-dict]}.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from worldsim_prompts import AnthropicClient, extract_json, load_prompt

_PROMPTS = Path(__file__).parent.parent.parent / "prompts"


def validate(
    input: dict[str, Any], *, client: AnthropicClient, model: str
) -> dict[str, Any]:
    """
    input:
      mode: "init" | "patch"
      snapshot: {...}            # состояние после (или исходное для init)
      patch: {...}               # только для patch-mode
      snapshot_before: {...}     # только для patch-mode (опционально)
    """

    mode = input.get("mode", "init")
    snapshot = input.get("snapshot") or {}
    patch = input.get("patch")
    snapshot_before = input.get("snapshot_before")

    # --- слой 1: детерминированные проверки -----------------------------
    issues: list[str] = []
    fixed: list[dict[str, Any]] = []

    issues += _check_references(snapshot)
    issues += _check_location_graph(snapshot)

    if mode == "patch" and patch is not None:
        issues += _check_patch_monotonicity(patch, snapshot_before or {})

    if issues:
        return {"ok": False, "issues": issues, "fixed": fixed}

    # --- слой 2: LLM soft-check ----------------------------------------
    system = load_prompt(_PROMPTS / "consistency_check.md")
    user = json.dumps(
        {"mode": mode, "snapshot": snapshot, "patch": patch},
        ensure_ascii=False,
        indent=2,
    )
    raw = client.complete(
        model=model,
        system=system,
        user=user,
        max_tokens=1200,
        temperature=0.2,
    )
    try:
        parsed = extract_json(raw)
    except Exception as e:
        # LLM не выдал валидный JSON — это не фатально, считаем "ok" с
        # пометкой, чтобы не блокировать игру.
        return {
            "ok": True,
            "issues": [f"canon-keeper LLM returned invalid JSON: {e}"],
            "fixed": [],
        }

    return {
        "ok": bool(parsed.get("ok", True)),
        "issues": list(parsed.get("issues") or []),
        "fixed": list(parsed.get("fixed") or []),
    }


# -------------------------------------------------------------------------
# Детерминированные проверки
# -------------------------------------------------------------------------


def _as_list(snapshot: dict, key: str) -> list[dict]:
    v = snapshot.get(key)
    if v is None:
        return []
    if isinstance(v, dict):
        return list(v.values())
    return list(v)


def _ids(items: list[dict]) -> set[str]:
    return {it["id"] for it in items if "id" in it}


def _check_references(snapshot: dict) -> list[str]:
    issues: list[str] = []

    locations = _as_list(snapshot, "locations")
    characters = _as_list(snapshot, "characters")
    factions = _as_list(snapshot, "factions")
    secrets = _as_list(snapshot, "secrets")
    arcs = _as_list(snapshot, "arcs")

    loc_ids = _ids(locations)
    char_ids = _ids(characters)
    faction_ids = _ids(factions)

    # NPC → location
    for c in characters:
        loc = c.get("location_id")
        if loc and loc not in loc_ids:
            issues.append(
                f"character {c.get('id')} at unknown location {loc!r}"
            )
        for fid in c.get("faction_ids", []) or []:
            if fid not in faction_ids:
                issues.append(
                    f"character {c.get('id')} in unknown faction {fid!r}"
                )

    # secrets → known_by
    for s in secrets:
        for cid in s.get("known_by", []) or []:
            if cid not in char_ids:
                issues.append(
                    f"secret {s.get('id')} known_by unknown character {cid!r}"
                )

    # arcs → involved_entities
    for a in arcs:
        for ent in a.get("involved_entities", []) or []:
            if (
                ent not in char_ids
                and ent not in faction_ids
                and ent not in loc_ids
            ):
                issues.append(
                    f"arc {a.get('id')} references unknown entity {ent!r}"
                )

    return issues


def _check_location_graph(snapshot: dict) -> list[str]:
    issues: list[str] = []
    locations = _as_list(snapshot, "locations")
    by_id = {loc["id"]: loc for loc in locations if "id" in loc}

    for loc in locations:
        for neighbor in loc.get("connections", []) or []:
            if neighbor not in by_id:
                issues.append(
                    f"location {loc.get('id')} connects to unknown {neighbor!r}"
                )
                continue
            back = by_id[neighbor].get("connections", []) or []
            if loc["id"] not in back:
                issues.append(
                    f"location connection not bidirectional: "
                    f"{loc['id']} → {neighbor} (no return)"
                )

    return issues


def _check_patch_monotonicity(patch: dict, before: dict) -> list[str]:
    """
    Минимальный набор: нельзя двигать arc.progress вниз (кроме reversal),
    нельзя воскрешать (condition: dead → *), нельзя удалять known_fact.
    """
    issues: list[str] = []

    characters_before = {c["id"]: c for c in _as_list(before, "characters")}
    arcs_before = {a["id"]: a for a in _as_list(before, "arcs")}

    for op in patch.get("world_changes", []) or []:
        et = op.get("entity_type")
        oid = op.get("id")
        field = op.get("field", "")
        op_name = op.get("op", "set")
        value = op.get("value")

        if et == "arc" and field == "progress" and op_name == "set":
            old = (arcs_before.get(oid) or {}).get("progress")
            if old is not None and isinstance(value, (int, float)) and value < old:
                issues.append(
                    f"arc {oid}.progress decreases {old}→{value} "
                    f"(use reversal stage instead)"
                )

        if et == "character" and field == "condition" and op_name == "set":
            old = (characters_before.get(oid) or {}).get("condition")
            if old == "dead" and value != "dead":
                issues.append(
                    f"character {oid} resurrected (condition dead→{value!r})"
                )

        if field.startswith("known_facts") and op_name == "remove":
            issues.append(
                f"known_facts cannot be removed ({et} {oid}, op=remove)"
            )

    return issues

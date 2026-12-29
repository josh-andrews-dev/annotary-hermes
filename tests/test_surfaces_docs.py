"""Documented `## Surfaces` `follows:` examples stay accepted by `scripts/standard/surfaces.py`."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

from conftest import ROOT


def _load_surfaces():
    path = ROOT / "scripts" / "standard" / "surfaces.py"
    spec = importlib.util.spec_from_file_location("standard_surfaces", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _surface_names(surfaces) -> list[str]:
    declared, _, problems = surfaces.declarations(str(ROOT))
    assert problems == []
    names = surfaces.names(declared)
    assert len(names) >= 2
    return names


def _body(names: list[str], first_value: str) -> str:
    lines = ["## Surfaces", ""]
    for index, name in enumerate(names):
        value = first_value if index == 0 else "not affected: no change there"
        lines.append(f"- {name}: {value}")
    return "\n".join(lines)


def _documented_follows(path: Path) -> list[str]:
    found = re.findall(r"`(follows:\s*[^`]+)`", path.read_text(encoding="utf-8"))
    return [item for item in found if "<" not in item and ">" not in item]


def test_contributing_follows_examples_pass_surfaces_check():
    surfaces = _load_surfaces()
    names = _surface_names(surfaces)
    examples = _documented_follows(ROOT / "CONTRIBUTING.md")
    assert examples, "CONTRIBUTING.md should document a concrete `follows:` example"
    for example in examples:
        assert surfaces.check_pr("fix: example", _body(names, example), names) == [], example


def test_docs_surfaces_follows_examples_pass_surfaces_check():
    surfaces = _load_surfaces()
    names = _surface_names(surfaces)
    examples = _documented_follows(ROOT / "docs" / "surfaces.md")
    assert len(examples) >= 3, "docs/surfaces.md should document all three permitted `follows:` cases"
    for example in examples:
        assert surfaces.check_pr("fix: example", _body(names, example), names) == [], example


def test_unrelated_follows_deferrals_are_rejected():
    surfaces = _load_surfaces()
    names = _surface_names(surfaces)
    for bad in ("follows: later", "follows: next PR", "follows: todo"):
        problems = surfaces.check_pr("fix: example", _body(names, bad), names)
        assert problems, f"{bad!r} should be rejected"

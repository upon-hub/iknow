"""Tests for the behavioural-outcome lint."""

from __future__ import annotations

from pathlib import Path
from textwrap import dedent

import pytest

from outcome_lint import Violation, lint_pack, lint_statement


@pytest.mark.parametrize("statement", [
    "Explain why waves transfer energy without transferring matter",
    "Derive the period of a simple pendulum from first principles",
    "Apply Newton's second law to a two-body collision",
    "Judge whether a given proof is valid",
    "Compute the resultant of three coplanar forces",
    "Contrast longitudinal and transverse waves with a worked example",
    "Predict the trajectory of a projectile given initial conditions",
    "Construct a free-body diagram for a block on an incline",
    "Critique an argument about energy conservation in a real circuit",
    "Solve a quadratic by completing the square",
])
def test_behavioural_statements_pass(statement: str) -> None:
    assert lint_statement(statement) is None


@pytest.mark.parametrize("statement", [
    "Understand wave-particle duality",
    "Be familiar with Newton's laws",
    "Know about the structure of the atom",
    "Appreciate the elegance of Maxwell's equations",
    "Be aware of common pitfalls in unit conversion",
    "Grasp the concept of relative velocity",
    "Learn about quantum tunnelling",
])
def test_weasel_verbs_fail(statement: str) -> None:
    reason = lint_statement(statement)
    assert reason is not None
    assert "weasel" in reason or "behavioural verb" in reason


def test_unrecognised_first_verb_fails() -> None:
    # "Memorise" isn't a weasel verb but isn't on the approved list either —
    # the lint catches it as not-recognised, prompting the author to pick a
    # behavioural verb.
    reason = lint_statement("Memorise the periodic table")
    assert reason is not None
    assert "behavioural verb" in reason


def test_empty_statement_fails() -> None:
    assert lint_statement("") == "empty statement"
    assert lint_statement("   ") == "empty statement"


def test_lint_pack_collects_violations(tmp_path: Path) -> None:
    pack = tmp_path / "test-pack"
    pack.mkdir()
    (pack / "wave_basics.yaml").write_text(dedent("""\
        id: wave_basics
        mastery_items:
          - statement: Explain why waves carry energy
          - statement: Understand wave-particle duality
          - statement: Derive the wave equation from F=ma on a string
          - statement: Be familiar with Hooke's law
    """), encoding="utf-8")

    violations = lint_pack(pack)
    assert len(violations) == 2
    bad_statements = {v.statement for v in violations}
    assert "Understand wave-particle duality" in bad_statements
    assert "Be familiar with Hooke's law" in bad_statements


def test_lint_pack_skips_underscore_dirs(tmp_path: Path) -> None:
    pack = tmp_path / "test-pack"
    drafts = pack / "_drafts"
    drafts.mkdir(parents=True)
    (drafts / "wip.yaml").write_text(dedent("""\
        id: wip
        mastery_items:
          - statement: Understand things
    """), encoding="utf-8")

    assert lint_pack(pack) == []


def test_lint_pack_handles_yaml_parse_error(tmp_path: Path) -> None:
    pack = tmp_path / "test-pack"
    pack.mkdir()
    (pack / "broken.yaml").write_text("id: x\n  bad: indent: here", encoding="utf-8")

    violations = lint_pack(pack)
    assert len(violations) == 1
    assert "YAML parse error" in violations[0].reason


def test_lint_pack_flags_missing_statement(tmp_path: Path) -> None:
    pack = tmp_path / "test-pack"
    pack.mkdir()
    (pack / "concept.yaml").write_text(dedent("""\
        id: concept
        mastery_items:
          - notes: forgot to write a statement
    """), encoding="utf-8")

    violations = lint_pack(pack)
    assert len(violations) == 1
    assert "statement missing" in violations[0].reason


def test_violation_format() -> None:
    v = Violation(
        pack="packs/x",
        concept_id="wave",
        item_index=2,
        statement="Understand stuff",
        reason="starts with weasel verb 'understand'",
    )
    out = v.format()
    assert "packs/x::wave[2]" in out
    assert "Understand stuff" in out

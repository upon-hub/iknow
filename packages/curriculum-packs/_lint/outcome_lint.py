"""Behavioural-outcome lint for curriculum YAML packs.

Mastery item statements must describe a verifiable, behavioural ability —
not a knowledge state. Inspired by Bloom's syllabus discipline (see
``docs/10_INSPIRATION_WATCHLIST.md`` and Decision Log #16).

Use as a library (``lint_pack``/``lint_statement``) or as a CLI:

    python -m _lint.outcome_lint packages/curriculum-packs/ncea-l1-physics

Exits 0 on clean, 1 on any violations.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

import yaml

WEASEL_VERBS: frozenset[str] = frozenset({
    "understand",
    "understands",
    "be familiar with",
    "familiar with",
    "know about",
    "knows about",
    "appreciate",
    "appreciates",
    "be aware of",
    "aware of",
    "grasp",
    "grasps",
    "learn about",
    "learns about",
})

REQUIRED_VERBS: frozenset[str] = frozenset({
    "explain", "explains",
    "derive", "derives",
    "apply", "applies",
    "judge", "judges",
    "compute", "computes",
    "calculate", "calculates",
    "contrast", "contrasts",
    "compare", "compares",
    "predict", "predicts",
    "construct", "constructs",
    "critique", "critiques",
    "evaluate", "evaluates",
    "solve", "solves",
    "prove", "proves",
    "demonstrate", "demonstrates",
    "interpret", "interprets",
    "analyse", "analyses", "analyze", "analyzes",
    "classify", "classifies",
    "model", "models",
    "design", "designs",
})


@dataclass(frozen=True)
class Violation:
    pack: str
    concept_id: str
    item_index: int
    statement: str
    reason: str

    def format(self) -> str:
        return (
            f"{self.pack}::{self.concept_id}[{self.item_index}]: "
            f"{self.reason}\n  > {self.statement!r}"
        )


def _first_word_phrase(statement: str) -> str:
    return statement.strip().lower()


def lint_statement(statement: str) -> str | None:
    """Return a reason string if the statement violates the rule, else None."""
    normalised = _first_word_phrase(statement)
    if not normalised:
        return "empty statement"

    for weasel in WEASEL_VERBS:
        if re.match(rf"^{re.escape(weasel)}\b", normalised):
            return (
                f"starts with weasel verb '{weasel}' — "
                f"replace with a behavioural verb (e.g. explain, derive, apply, judge)"
            )

    first_token = re.split(r"[\s,;:]", normalised, maxsplit=1)[0]
    if first_token not in REQUIRED_VERBS:
        return (
            f"first word '{first_token}' is not a recognised behavioural verb — "
            f"start with one of: explain, derive, apply, judge, compute, contrast, "
            f"predict, construct, critique, evaluate, solve, prove, interpret, analyse"
        )

    return None


def _iter_concept_files(root: Path) -> Iterator[Path]:
    yield from root.rglob("*.yaml")
    yield from root.rglob("*.yml")


def lint_pack(pack_root: Path) -> list[Violation]:
    violations: list[Violation] = []
    for path in _iter_concept_files(pack_root):
        if path.parent.name.startswith("_"):
            continue
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            violations.append(Violation(
                pack=str(pack_root),
                concept_id=path.name,
                item_index=-1,
                statement="",
                reason=f"YAML parse error: {exc}",
            ))
            continue
        if not isinstance(data, dict):
            continue
        concept_id = str(data.get("id") or path.stem)
        items: Iterable = data.get("mastery_items") or []
        for idx, item in enumerate(items):
            statement = item.get("statement") if isinstance(item, dict) else None
            if not isinstance(statement, str):
                violations.append(Violation(
                    pack=str(pack_root),
                    concept_id=concept_id,
                    item_index=idx,
                    statement=str(statement),
                    reason="mastery_items[].statement missing or not a string",
                ))
                continue
            reason = lint_statement(statement)
            if reason:
                violations.append(Violation(
                    pack=str(pack_root),
                    concept_id=concept_id,
                    item_index=idx,
                    statement=statement,
                    reason=reason,
                ))
    return violations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lint curriculum pack mastery items.")
    parser.add_argument("paths", nargs="+", type=Path, help="Pack root directories")
    args = parser.parse_args(argv)

    all_violations: list[Violation] = []
    for path in args.paths:
        if not path.exists():
            print(f"error: path does not exist: {path}", file=sys.stderr)
            return 2
        all_violations.extend(lint_pack(path))

    if not all_violations:
        print("outcome_lint: 0 violations")
        return 0

    for v in all_violations:
        print(v.format(), file=sys.stderr)
    print(f"\noutcome_lint: {len(all_violations)} violation(s)", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

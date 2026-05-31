"""Curriculum pack loader.

Packs are data, not code (CLAUDE.md): versioned YAML under
``packages/curriculum-packs/<pack_id>/``. For the marking spike a pack needs four
files: pack.yaml (metadata + band descriptors), rubric.yaml (criteria),
exemplars.yaml (calibration anchors), gold_set.yaml (human-graded eval items).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel

from edututor_api.models.domain.marking import Exemplar, GoldItem, GradeBand, RubricCriterion


def _packs_root() -> Path:
    # apps/api/src/edututor_api/curriculum/pack.py -> repo root is 5 parents up.
    return Path(__file__).resolve().parents[5] / "packages" / "curriculum-packs"


def _load_yaml(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Missing pack file: {path}")
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


class CurriculumPack(BaseModel):
    pack_id: str
    cluster: str
    band_descriptors: dict[str, str]
    criteria: list[RubricCriterion]
    exemplars: list[Exemplar]
    gold_set: list[GoldItem]

    def criteria_for(self, concept: str) -> list[RubricCriterion]:
        scoped = [c for c in self.criteria if c.concept == concept]
        return scoped or self.criteria  # fall back to all criteria if concept unscoped

    def exemplars_for(self, concept: str) -> list[Exemplar]:
        scoped = [e for e in self.exemplars if e.concept == concept]
        return scoped or self.exemplars

    def concept_clusters(self) -> dict[str, str]:
        """concept_id -> cluster name. Phase-A packs are single-cluster, so every
        concept maps to the pack's cluster; multi-cluster packs override per concept."""
        return {c.concept: self.cluster for c in self.criteria}


def load_pack(pack_id: str, *, root: Path | None = None) -> CurriculumPack:
    base = (root or _packs_root()) / pack_id
    meta = _load_yaml(base / "pack.yaml")
    rubric = _load_yaml(base / "rubric.yaml")
    exemplars = _load_yaml(base / "exemplars.yaml")
    gold = _load_yaml(base / "gold_set.yaml")

    return CurriculumPack(
        pack_id=meta["pack_id"],
        cluster=str(meta.get("cluster", "general")),
        band_descriptors={str(k): str(v) for k, v in meta["band_descriptors"].items()},
        criteria=[RubricCriterion(**c) for c in rubric["criteria"]],
        exemplars=[
            Exemplar(
                id=e["id"],
                concept=e["concept"],
                band=GradeBand.from_str(str(e["band"])),
                question=e["question"],
                answer=e["answer"],
            )
            for e in exemplars["exemplars"]
        ],
        gold_set=[
            GoldItem(
                id=g["id"],
                concept=g["concept"],
                question=g["question"],
                student_answer=g["student_answer"],
                expected_band=GradeBand.from_str(str(g["expected_band"])),
                source=g.get("source", "placeholder"),
                notes=g.get("notes", ""),
            )
            for g in gold["gold_set"]
        ],
    )

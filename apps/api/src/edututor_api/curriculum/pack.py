"""Curriculum pack loader.

Packs are data, not code (CLAUDE.md): versioned YAML under
``packages/curriculum-packs/<pack_id>/``. A pack needs five files:
pack.yaml (metadata + band descriptors + credential schema), rubric.yaml
(criteria), exemplars.yaml (calibration anchors), gold_set.yaml
(human-graded eval items), questions.yaml (phase questions + sample answers).
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml
from pydantic import BaseModel, Field

from edututor_api.models.domain.concept_content import ConceptContent
from edututor_api.models.domain.marking import (
    CREDENTIAL_SCHEMAS,
    Exemplar,
    GoldItem,
    GradeBandDefinition,
    RubricCriterion,
)

if TYPE_CHECKING:
    from edututor_api.services.session_orchestrator import Phase


def _packs_root() -> Path:
    # apps/api/src/edututor_api/curriculum/pack.py -> repo root is 5 parents up.
    return Path(__file__).resolve().parents[5] / "packages" / "curriculum-packs"


def _load_yaml(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Missing pack file: {path}")
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _load_yaml_optional(path: Path) -> Any:
    """Return parsed YAML or None if the file does not exist (optional files)."""
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


class PackQuestion(BaseModel):
    """One graded-phase question with optional sample answers (strong/weak)."""

    question: str
    sample_answers: dict[str, str] = Field(default_factory=dict)


class PackQuestions(BaseModel):
    """Phase-keyed questions for a pack, loaded from questions.yaml."""

    anchor: PackQuestion | None = None
    standard_practice: PackQuestion | None = None
    transfer_challenge: PackQuestion | None = None

    def for_phase(self, phase: Phase) -> PackQuestion | None:
        # Use the phase's string value as the key to avoid a runtime import of
        # Phase (which would create a circular import with session_orchestrator).
        return {
            "anchor": self.anchor,
            "standard_practice": self.standard_practice,
            "transfer_challenge": self.transfer_challenge,
        }.get(str(phase))

    def question_for_phase(self, phase: Phase) -> str | None:
        pq = self.for_phase(phase)
        return pq.question if pq else None

    def samples_for_phase(self, phase: Phase) -> dict[str, str]:
        pq = self.for_phase(phase)
        return pq.sample_answers if pq else {}


class CurriculumPack(BaseModel):
    """A loaded curriculum pack: metadata + marking data + questions."""

    pack_id: str
    credential_schema: str
    band_definition: GradeBandDefinition
    cluster: str
    subject: str = "general"
    level: int | str = 0
    band_descriptors: dict[str, str]
    criteria: list[RubricCriterion]
    exemplars: list[Exemplar]
    gold_set: list[GoldItem]
    questions: PackQuestions = Field(default_factory=PackQuestions)
    concepts_content: dict[str, ConceptContent] = Field(default_factory=dict)
    title: str = ""
    description: str = ""
    source: str = ""
    last_updated: str = ""
    status: str = "draft"  # 'draft' | 'ready'; controlled by Phase 2a QC gate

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

    @property
    def concepts(self) -> list[str]:
        """Distinct concept ids covered by this pack's criteria, in declaration order."""
        seen: set[str] = set()
        out: list[str] = []
        for c in self.criteria:
            if c.concept and c.concept not in seen:
                seen.add(c.concept)
                out.append(c.concept)
        return out

    def concept_detail(self, concept_id: str) -> dict[str, Any] | None:
        """Lightweight concept metadata for the UI: description from the first matching
        criterion and any per-concept content declared in the pack."""
        scoped = [c for c in self.criteria if c.concept == concept_id]
        if not scoped:
            return None
        description = scoped[0].description or scoped[0].achieved or ""
        content = self.concepts_content.get(concept_id)
        detail: dict[str, Any] = {
            "concept_id": concept_id,
            "cluster": self.cluster,
            "description": description,
        }
        if content is not None:
            detail["explanation"] = content.explanation
            detail["worked_example"] = content.worked_example
            detail["your_turn_question"] = content.your_turn_question
            detail["verification_question"] = content.verification_question
            detail["hint_ladder"] = content.hint_ladder
            detail["source_ref"] = content.source_ref
            detail["standard_code"] = content.standard_code
            detail["verified_by"] = content.verified_by
            detail["verified_at"] = content.verified_at
        return detail

    def content_for(self, concept_id: str) -> ConceptContent | None:
        """Return the full micro-lesson content for a concept, if the pack provides it."""
        return self.concepts_content.get(concept_id)

    def question_for_phase(self, phase: Phase) -> str | None:
        return self.questions.question_for_phase(phase)

    def samples_for_phase(self, phase: Phase) -> dict[str, str]:
        return self.questions.samples_for_phase(phase)


def _resolve_band_definition(meta: dict[str, Any]) -> GradeBandDefinition:
    """Resolve the GradeBandDefinition from pack.yaml.

    If ``credential_schema`` matches a built-in schema name in CREDENTIAL_SCHEMAS,
    use that. Otherwise, if the pack defines a custom ``bands`` list inline,
    build a definition from it. Falls back to NCEA.
    """
    schema_name = str(meta.get("credential_schema", "ncea_v2024"))
    if schema_name in CREDENTIAL_SCHEMAS:
        return CREDENTIAL_SCHEMAS[schema_name]
    # Allow packs to define custom bands inline.
    if "bands" in meta:
        from edututor_api.models.domain.marking import BandEntry

        bands = [BandEntry(**b) for b in meta["bands"]]
        return GradeBandDefinition(schema_name=schema_name, bands=bands)
    # Unknown schema name -> default to NCEA but keep the declared name.
    fallback = CREDENTIAL_SCHEMAS["ncea_v2024"].model_copy(update={"schema_name": schema_name})
    return fallback


def _load_questions(base: Path) -> tuple[PackQuestions, dict[str, ConceptContent]]:
    """Load questions.yaml if present; return phase questions + optional concept content."""
    raw = _load_yaml_optional(base / "questions.yaml")
    if not raw:
        return PackQuestions(), {}
    phases = raw.get("phases", raw)
    anchor = PackQuestion(**phases["anchor"]) if phases.get("anchor") else None
    standard = (
        PackQuestion(**phases["standard_practice"])
        if phases.get("standard_practice")
        else None
    )
    transfer = (
        PackQuestion(**phases["transfer_challenge"])
        if phases.get("transfer_challenge")
        else None
    )
    questions = PackQuestions(
        anchor=anchor,
        standard_practice=standard,
        transfer_challenge=transfer,
    )
    concepts_content: dict[str, ConceptContent] = {}
    for concept_id, fields in (raw.get("concepts") or {}).items():
        concepts_content[concept_id] = ConceptContent(
            concept_id=concept_id,
            explanation=fields.get("explanation", ""),
            worked_example=fields.get("worked_example", ""),
            your_turn_question=fields.get("your_turn_question", ""),
            verification_question=fields.get("verification_question", ""),
            hint_ladder=fields.get("hint_ladder", []),
            source_ref=fields.get("source_ref"),
            standard_code=fields.get("standard_code"),
            verified_by=fields.get("verified_by"),
            verified_at=fields.get("verified_at"),
        )
    return questions, concepts_content


def load_pack(pack_id: str, *, root: Path | None = None) -> CurriculumPack:
    base = (root or _packs_root()) / pack_id
    meta = _load_yaml(base / "pack.yaml")
    rubric = _load_yaml(base / "rubric.yaml")
    exemplars = _load_yaml(base / "exemplars.yaml")
    gold = _load_yaml(base / "gold_set.yaml")
    questions, concepts_content = _load_questions(base)

    band_def = _resolve_band_definition(meta)

    return CurriculumPack(
        pack_id=meta["pack_id"],
        credential_schema=str(meta.get("credential_schema", "ncea_v2024")),
        band_definition=band_def,
        cluster=str(meta.get("cluster", "general")),
        subject=str(meta.get("subject", "general")),
        level=meta.get("level", 0),
        band_descriptors={str(k): str(v) for k, v in meta["band_descriptors"].items()},
        criteria=[RubricCriterion(**c) for c in rubric["criteria"]],
        exemplars=[
            Exemplar(
                id=e["id"],
                concept=e["concept"],
                band=band_def.from_str(str(e["band"])),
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
                expected_band=band_def.from_str(str(g["expected_band"])),
                source=g.get("source", "placeholder"),
                notes=g.get("notes", ""),
            )
            for g in gold["gold_set"]
        ],
        questions=questions,
        concepts_content=concepts_content,
        title=str(meta.get("title", "")),
        description=str(meta.get("description", "")),
        source=str(meta.get("source", "")),
        last_updated=str(meta.get("last_updated", "")),
        status=str(meta.get("status", "draft")),
    )


# ---------------------------------------------------------------------------
# Pack registry — loads all packs under packages/curriculum-packs/ at startup.
# ---------------------------------------------------------------------------
class PackRegistry:
    """In-memory catalogue of all loaded curriculum packs."""

    def __init__(self, *, root: Path | None = None) -> None:
        self._root = root or _packs_root()
        self._packs: dict[str, CurriculumPack] = {}
        self._load_all()

    def _load_all(self) -> None:
        if not self._root.exists():
            return
        for entry in sorted(self._root.iterdir()):
            if entry.is_dir() and (entry / "pack.yaml").exists():
                try:
                    pack = load_pack(entry.name, root=self._root)
                    self._packs[pack.pack_id] = pack
                except Exception:
                    # A broken pack should not prevent the app from starting.
                    # Log-and-skip; the catalogue endpoint simply omits it.
                    pass

    def reload(self) -> None:
        self._packs.clear()
        self._load_all()

    def get(self, pack_id: str) -> CurriculumPack | None:
        return self._packs.get(pack_id)

    def require(self, pack_id: str) -> CurriculumPack:
        pack = self._packs.get(pack_id)
        if pack is None:
            raise KeyError(f"Unknown pack_id: {pack_id!r}")
        return pack

    def list_ids(self) -> list[str]:
        return sorted(self._packs.keys())

    def all(self) -> list[CurriculumPack]:
        return [self._packs[k] for k in self.list_ids()]

    def catalogue(self) -> list[dict[str, Any]]:
        """Lightweight catalogue for the /api/packs endpoint.

        All loaded packs are exposed so students can freely browse subjects,
        curriculum paths, and year levels without a hardcoded visibility gate.
        """
        out: list[dict[str, Any]] = []
        for pack in self.all():
            out.append(
                {
                    "pack_id": pack.pack_id,
                    "title": pack.title or pack.pack_id,
                    "description": pack.description,
                    "subject": pack.subject,
                    "level": pack.level,
                    "cluster": pack.cluster,
                    "credential_schema": pack.credential_schema,
                    "bands": pack.band_definition.codes(),
                    "num_criteria": len(pack.criteria),
                    "num_exemplars": len(pack.exemplars),
                    "num_gold_items": len(pack.gold_set),
                    "source": pack.source,
                    "status": pack.status,
                    "last_updated": pack.last_updated,
                }
            )
        return out


def load_registry(*, root: Path | None = None) -> PackRegistry:
    return PackRegistry(root=root)

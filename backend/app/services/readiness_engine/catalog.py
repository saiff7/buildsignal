"""Rule catalogue primitives: definitions, detections and classification precedence."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.services.evidence.builder import EvidenceSpec

SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW")
EFFECTS = ("BLOCKING", "REVIEW", "WARNING", "INFORMATIONAL")
EFFECT_RANK = {"INFORMATIONAL": 0, "WARNING": 1, "REVIEW": 2, "BLOCKING": 3}
CLASSIFICATION_FOR_RANK = {3: "BLOCKED", 2: "NEEDS_REVIEW", 1: "AT_RISK", 0: "READY"}
CLASSIFICATIONS = ("BLOCKED", "NEEDS_REVIEW", "AT_RISK", "READY")
CATEGORIES = (
    "RFI",
    "SUBMITTAL",
    "MATERIAL",
    "INSPECTION",
    "OWNERSHIP",
    "DEPENDENCY",
    "DATA_INTEGRITY",
    "SCHEDULE",
    "CONFIGURATION",
)

PRECEDENCE_TEXT = (
    "BLOCKED if any active finding has effect BLOCKING; otherwise NEEDS_REVIEW if any has effect REVIEW; "
    "otherwise AT_RISK if any has effect WARNING; otherwise READY. INFORMATIONAL findings never change "
    "the classification. Human review status never changes the classification — only source data or "
    "versioned rule configuration can."
)


@dataclass
class Detection:
    rule_code: str
    activity_id: int | None
    subject_key: str
    title: str
    description: str
    evidence: list[EvidenceSpec]
    input_record_ids: list[str]
    confidence: float = 1.0


@dataclass(frozen=True)
class RuleDefinition:
    code: str
    category: str
    title: str
    description: str
    severity: str
    effect: str
    params: dict[str, Any] = field(default_factory=dict)
    param_choices: dict[str, list[str]] = field(default_factory=dict)
    locked: bool = False
    phase: str = "primary"  # primary | post | workflow
    scope: str = "activity"  # activity | project | record
    func: Callable[..., list[Detection]] | None = None

    def default_config(self) -> dict[str, Any]:
        return {"enabled": True, "severity": self.severity, "effect": self.effect, "params": dict(self.params)}


RULES: dict[str, RuleDefinition] = {}


def rule(
    code: str,
    category: str,
    title: str,
    description: str,
    severity: str,
    effect: str,
    *,
    params: dict[str, Any] | None = None,
    param_choices: dict[str, list[str]] | None = None,
    locked: bool = False,
    phase: str = "primary",
    scope: str = "activity",
):
    assert category in CATEGORIES and severity in SEVERITIES and effect in EFFECTS

    def deco(fn: Callable[..., list[Detection]] | None):
        RULES[code] = RuleDefinition(
            code,
            category,
            title,
            description,
            severity,
            effect,
            params or {},
            param_choices or {},
            locked,
            phase,
            scope,
            fn,
        )
        return fn

    return deco


def classify_from_effects(effects: list[str]) -> str:
    rank = max((EFFECT_RANK[e] for e in effects), default=0)
    return CLASSIFICATION_FOR_RANK[rank]

"""ORM models. Importing this package registers every table on ``Base.metadata``."""

from app.models.activity import (
    Activity,
    ActivityAssessment,
    ActivityDependency,
    ActivityInspection,
    ActivityMaterial,
    ActivityRfi,
    ActivitySubmittal,
    AssessmentRun,
)
from app.models.governance import (
    AiExtraction,
    AuditEvent,
    EvaluationRun,
    Finding,
    FindingEvidence,
    ReviewAction,
    RuleVersion,
)
from app.models.project import IdMapping, Project, RequirementProfile, TradePartner, User, WorkArea
from app.models.records import Delivery, Inspection, Material, Rfi, Submittal
from app.models.source import (
    DataQualitySnapshot,
    DeclaredReference,
    ImportBatch,
    ImportRowError,
    SourceFile,
    SourceRecord,
    UnresolvedReference,
)

__all__ = [
    "Activity",
    "ActivityAssessment",
    "ActivityDependency",
    "ActivityInspection",
    "ActivityMaterial",
    "ActivityRfi",
    "ActivitySubmittal",
    "AiExtraction",
    "AssessmentRun",
    "AuditEvent",
    "DataQualitySnapshot",
    "DeclaredReference",
    "Delivery",
    "EvaluationRun",
    "Finding",
    "FindingEvidence",
    "IdMapping",
    "ImportBatch",
    "ImportRowError",
    "Inspection",
    "Material",
    "Project",
    "RequirementProfile",
    "ReviewAction",
    "Rfi",
    "RuleVersion",
    "SourceFile",
    "SourceRecord",
    "Submittal",
    "TradePartner",
    "UnresolvedReference",
    "User",
    "WorkArea",
]

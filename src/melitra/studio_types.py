"""Public JSON responses from the Studio authoring API."""
from typing import Literal, TypedDict


class StudioWorkspace(TypedDict):
    id: str
    name: str
    created_at: int
    message: str
    evaluation_model: dict[str, str]


class StudioArtifact(TypedDict):
    id: str
    workspace_id: str
    name: str
    text: str
    revision: str
    annotations: list[dict[str, object]]
    message: str


BuildStatus = Literal["queued", "drafting", "awaiting_review", "evaluation_queued", "evaluating", "completed", "failed"]


class _BuildReviewFields(TypedDict, total=False):
    next_action: dict[str, str]
    draft_sequence: int
    approved_revision: str
    approved_at: int


class StudioBuild(_BuildReviewFields):
    id: str
    workspace_id: str
    artifact: StudioArtifact
    status: BuildStatus
    stage: str
    message: str
    updated_at: int
    revision: str | None
    draft: dict[str, object] | None
    scorecard: dict[str, object] | None
    events: list[dict[str, object]]


class ConstitutionDraft(TypedDict):
    workspace_id: str
    artifact_id: str | None
    revision: str | None
    fields: dict[str, str]


class _ConstitutionFieldFlags(TypedDict, total=False):
    first_run: bool


class ConstitutionField(_ConstitutionFieldFlags):
    id: str
    label: str
    instruction: str
    placeholder: str


class ConstitutionSection(TypedDict):
    id: str
    title: str
    guidance: str
    fields: list[ConstitutionField]


class ConstitutionTemplate(TypedDict):
    schema: str
    editable_in: list[str]
    supports_pinning: bool
    sections: list[ConstitutionSection]


class PinnedConstitution(TypedDict):
    workspace_id: str
    draft_revision: str
    constitution_id: str

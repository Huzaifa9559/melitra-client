"""Thin clients for the Studio Builder and role-scoped Workbench HTTP APIs."""
import re
from abc import ABC, abstractmethod
from typing import Literal, cast

from .response_style import style_prompt
from .studio_types import ConstitutionDraft, ConstitutionTemplate, PinnedConstitution, StudioArtifact, StudioBuild, StudioWorkspace


def _id(value: str) -> str:
    if not re.fullmatch(r"[a-z]+_[0-9a-f]{32}", value):
        raise ValueError("Invalid Studio ID")
    return value


def _constitution_path(workspace_id: str, artifact_id: str | None, *, pin: bool = False) -> str:
    path = f"/v1/builder/workspaces/{_id(workspace_id)}/constitution-draft"
    if pin:
        path += "/pin"
    return path if artifact_id is None else f"{path}?artifact_id={_id(artifact_id)}"


class MultiAuthoring(ABC):
    _name: str

    @abstractmethod
    def _request(self, method: str, path: str, payload: dict[str, object] | None = None) -> dict[str, object]: ...

    def scaffold(self) -> dict[str, object]:
        return self._request("POST", "/v1/builder/scaffold", {"name": self._name})

    def bootstrap(self) -> StudioWorkspace:
        """Create or reopen the named Studio workspace."""
        result = self._request("POST", "/v1/builder/workspaces", {"name": self._name})
        return cast(StudioWorkspace, result)

    def add_artifact(self, workspace_id: str, *, name: str, text: str, request_id: str) -> StudioArtifact:
        result = self._request("POST", f"/v1/builder/workspaces/{_id(workspace_id)}/artifacts",
                               {"name": name, "text": text, "request_id": request_id})
        return cast(StudioArtifact, result)

    def get_artifact(self, artifact_id: str) -> StudioArtifact:
        result = self._request("GET", f"/v1/builder/artifacts/{_id(artifact_id)}")
        return cast(StudioArtifact, result)

    def update_artifact(self, artifact_id: str, *, revision: str, name: str, text: str,
                        annotations: list[dict[str, object]]) -> StudioArtifact:
        result = self._request("PUT", f"/v1/builder/artifacts/{_id(artifact_id)}",
                               {"revision": revision, "name": name, "text": text, "annotations": annotations})
        return cast(StudioArtifact, result)

    def get_constitution_template(self) -> ConstitutionTemplate:
        return cast(ConstitutionTemplate, self._request("GET", "/v1/builder/constitution-template"))

    def get_constitution_draft(self, workspace_id: str, *, artifact_id: str | None = None) -> ConstitutionDraft:
        return cast(ConstitutionDraft, self._request("GET", _constitution_path(workspace_id, artifact_id)))

    def update_constitution_fields(self, workspace_id: str, *, revision: str | None,
                                   fields: dict[str, str | None], artifact_id: str | None = None) -> ConstitutionDraft:
        """Merge named changes into the reviewed draft. None clears a supplied field."""
        return cast(ConstitutionDraft, self._request("PATCH", _constitution_path(workspace_id, artifact_id),
                                                    {"revision": revision, "fields": fields}))

    def pin_constitution_draft(self, workspace_id: str, *, revision: str, artifact_id: str | None = None) -> PinnedConstitution:
        return cast(PinnedConstitution, self._request("POST", _constitution_path(workspace_id, artifact_id, pin=True),
                                                     {"revision": revision}))

    def register_constitution(self, workspace_id: str, text: str) -> dict[str, object]:
        return self._request("POST", f"/v1/builder/workspaces/{_id(workspace_id)}/constitutions", {"text": text})

    def build(self, workspace_id: str, artifact_id: str, *, artifact_revision: str, request_id: str, constitution_id: str | None = None) -> StudioBuild:
        result = self._request("POST", f"/v1/builder/workspaces/{_id(workspace_id)}/runs",
                               {"artifact_id": _id(artifact_id), "artifact_revision": artifact_revision, "request_id": request_id,
                                **({"constitution_id": _id(constitution_id)} if constitution_id is not None else {})})
        return cast(StudioBuild, result)

    def get_build(self, run_id: str) -> StudioBuild:
        result = self._request("GET", f"/v1/builder/runs/{_id(run_id)}")
        return cast(StudioBuild, result)

    def edit_build(self, run_id: str, *, revision: str, stage: Literal["rubrics", "draft"],
                   records: list[dict[str, object]]) -> StudioBuild:
        result = self._request("PATCH", f"/v1/builder/runs/{_id(run_id)}/draft",
                               {"revision": revision, "stage": stage, "records": records})
        return cast(StudioBuild, result)

    def approve_build(self, run_id: str, *, revision: str) -> StudioBuild:
        result = self._request("POST", f"/v1/builder/runs/{_id(run_id)}/approve", {"revision": revision})
        return cast(StudioBuild, result)

    def list_my_multis(self) -> dict[str, object]:
        result = self.list_my_amps()
        return {**result, "multis": result["amps"]}

    def publish_multi(self, multi_id: str, *, generation: int, run_id: str, revision: str) -> dict[str, object]:
        registry_id = _id(multi_id).replace("multi_", "amp_", 1)
        return self.publish_amp(registry_id, generation=generation, run_id=run_id, revision=revision)

    def invoke_multi(self, multi_id: str, prompt: str, *, version: str | None = None) -> dict[str, object]:
        return self._request("POST", f"/v1/multis/{_id(multi_id)}/invoke",
                             {"prompt": style_prompt(prompt), **({"version": version} if version else {})})

    def try_evaluated_multi(self, run_id: str, revision: str, prompt: str) -> dict[str, object]:
        return self.try_evaluated_amp(run_id, revision, prompt)

    def list_my_amps(self) -> dict[str, object]:
        return self._request("GET", "/v1/builder/amps")

    def publish_amp(self, amp_id: str, *, generation: int, run_id: str, revision: str) -> dict[str, object]:
        return self._request("POST", f"/v1/builder/amps/{_id(amp_id)}/versions", {"generation": generation, "run_id": run_id, "revision": revision})

    def invoke_amp(self, amp_id: str, prompt: str, *, version: str | None = None) -> dict[str, object]:
        return self._request("POST", f"/v1/builder/amps/{_id(amp_id)}/invoke", {"prompt": style_prompt(prompt), **({"version": version} if version else {})})

    def revise_build(self, run_id: str, revision: str) -> StudioBuild:
        return cast(StudioBuild, self._request("POST", f"/v1/builder/runs/{_id(run_id)}/revise", {"revision": revision}))

    def try_evaluated_amp(self, run_id: str, revision: str, prompt: str) -> dict[str, object]:
        return self._request("POST", f"/v1/builder/runs/{_id(run_id)}/try", {"revision": revision, "prompt": style_prompt(prompt)})

    def get_scorecard(self, run_id: str) -> dict[str, object]:
        return self._request("GET", f"/v1/builder/runs/{_id(run_id)}/scorecard")

    def calibrate(self, tenant: str, baseline: str, *, evidence_ids: list[str], request_id: str) -> dict[str, object]:
        """Submit selected evidence on a Workbench host with calibration intake enabled."""
        return self._request("POST", self._calibration_path(tenant, baseline), {"request_id": request_id, "selected": evidence_ids})

    @staticmethod
    def _calibration_path(tenant: str, baseline: str) -> str:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", tenant) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:@-]{0,127}", baseline):
            raise ValueError("Invalid tenant or baseline")
        return f"/v1/workbench/{tenant}/calibration/{baseline}"

    def get_calibration(self, tenant: str, job_id: str) -> dict[str, object]:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", tenant) or not re.fullmatch(r"[a-f0-9]{32}", job_id):
            raise ValueError("Invalid tenant or job ID")
        return self._request("GET", f"/v1/workbench/{tenant}/jobs/{job_id}")


AmpAuthoring = MultiAuthoring

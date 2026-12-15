"""Structured review results and revisioned feedback."""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, cast, get_args

from .chat import MelitraError

if TYPE_CHECKING:
    from .sdk import Multi

Classification = Literal[
    "policy_violation", "needs_improvement", "coachable_moment", "praise", "unknown"
]
_LEGACY_CLASSIFICATIONS = {
    "neutral": "coachable_moment",
    "needs_attention": "needs_improvement",
    "what_worked_well": "praise",
}


def _classification(item: dict[str, object]) -> Classification:
    value = item.get("classification", "coachable_moment")
    if isinstance(value, str):
        value = _LEGACY_CLASSIFICATIONS.get(value, value)
        if value in get_args(Classification):
            return cast(Classification, value)
    raise MelitraError("Invalid comment classification")


@dataclass(frozen=True)
class ReviewItem:
    id: str
    text: str
    anchor: dict[str, object] | None = None
    suggestion: dict[str, object] | None = None
    resolved: bool = False
    completed: bool = False
    classification: Classification = "coachable_moment"


class Report:
    """A saved private review; corrections record calibration without publishing a Multi."""

    def __init__(self, amp: Multi, data: dict[str, object]):
        if (
            not isinstance(data.get("id"), str)
            or not re.fullmatch(r"report_[a-f0-9]{32}", str(data["id"]))
            or type(data.get("revision")) is not int
        ):
            raise MelitraError("Invalid report identity")
        if (
            not isinstance(data.get("summary"), dict)
            or not isinstance(data.get("comments"), list)
            or not isinstance(data.get("next_steps"), list)
        ):
            raise MelitraError("Invalid report contents")
        self._amp = amp
        self._data = copy.deepcopy(data)
        comments = self._data["comments"]
        assert isinstance(comments, list)
        for comment in comments:
            if isinstance(comment, dict):
                comment["classification"] = _classification(comment)
        for item in [self.summary, *self.comments, *self.next_steps]:
            if not isinstance(item.id, str) or not isinstance(item.text, str):
                raise MelitraError("Invalid report item")

    @property
    def id(self) -> str:
        return str(self._data["id"])

    @property
    def summary(self) -> ReviewItem:
        return self._item(self._data["summary"])

    @staticmethod
    def _item(value: object) -> ReviewItem:
        if (
            not isinstance(value, dict)
            or not isinstance(value.get("id"), str)
            or not isinstance(value.get("text"), str)
        ):
            raise MelitraError("Invalid review item")
        return ReviewItem(
            value["id"],
            value["text"],
            value.get("anchor"),
            value.get("suggestion"),
            bool(value.get("resolved", False)),
            bool(value.get("completed", False)),
            _classification(value),
        )

    @property
    def comments(self) -> list[ReviewItem]:
        values = self._data["comments"]
        assert isinstance(values, list)
        return [self._item(x) for x in values]

    @property
    def next_steps(self) -> list[ReviewItem]:
        values = self._data["next_steps"]
        assert isinstance(values, list)
        return [self._item(x) for x in values]

    def __str__(self) -> str:
        lines = ["Summary", self.summary.text, "", "Comments"]
        for item in self.comments:
            if item.anchor:
                lines.append("> " + str(item.anchor["quote"]))
            label = {
                "policy_violation": "[Policy violation] ",
                "coachable_moment": "[Coachable moment] ",
                "needs_improvement": "[Needs improvement] ",
                "praise": "[Praise] ",
                "unknown": "[Unknown] ",
            }[item.classification]
            lines.append(label + ("[Resolved] " if item.resolved else "") + item.text)
            if item.suggestion:
                lines.append("Suggested replacement: " + str(item.suggestion["replacement"]))
        lines += [
            "",
            "Next steps",
            *[f"{'☑' if item.completed else '☐'} {item.text}" for item in self.next_steps],
        ]
        return "\n".join(lines)

    def to_dict(self) -> dict[str, object]:
        return copy.deepcopy(self._data)

    @property
    def submitted_at(self) -> str | None:
        return cast(str | None, self._data.get("submitted_at"))

    @property
    def bookmark_ids(self) -> list[str]:
        return list(cast(list[str], self._data.get("bookmark_ids", [])))

    @property
    def last_feedback(self) -> dict[str, str] | None:
        value = self._data.get("last_feedback")
        return dict(cast(dict[str, str], value)) if value else None

    @property
    def feedback_complete(self) -> bool:
        return self._data.get("submission_status") == "submitted_for_training"

    @property
    def feedback_completed_at(self) -> str | None:
        return cast(str | None, self._data.get("feedback_completed_at"))

    def calibrate(self, **changes: object) -> Report:
        result = self._amp._review_request(
            f"/v1/reviews/{self.id}/calibrations", {**changes, "revision": self._data["revision"]}
        )
        report = result.get("report")
        if not isinstance(report, dict):
            raise MelitraError("Invalid calibration response")
        validated = Report(self._amp, report)
        if validated.id != self.id:
            raise MelitraError("Calibration returned a different report")
        self._data = validated._data
        return self

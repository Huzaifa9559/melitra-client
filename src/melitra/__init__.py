"""Public Python interfaces for the Melitra client."""

from .automation import run
from .chat import MelitraError, Response
from .reports import Report, ReviewItem
from .sdk import Amp, Multi, multi
from .studio_types import BuildStatus, StudioArtifact, StudioBuild, StudioWorkspace

__all__ = [
    "Amp",
    "BuildStatus",
    "MelitraError",
    "Multi",
    "multi",
    "Report",
    "Response",
    "ReviewItem",
    "StudioArtifact",
    "StudioBuild",
    "StudioWorkspace",
    "run",
]


def __getattr__(name):
    if name == "Mentor":
        from ._legacy import LegacyChat
        return LegacyChat
    raise AttributeError(name)

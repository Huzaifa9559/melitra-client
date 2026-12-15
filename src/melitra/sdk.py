"""Public API client for Multi chat, structured reviews and authoring."""

from __future__ import annotations

import os
import re
from typing import Literal

import httpx

from .authoring import MultiAuthoring
from .chat import MelitraError, Response, _ChatClient
from .multi_names import SPONSORED_MULTI_NAME
from .reports import Report

MAX_REVIEW_SOURCE_CHARS = 4_000_000


class Multi(MultiAuthoring, _ChatClient):
    """Chat, review, and authoring operations on a Melitra Multi."""

    _use_saved_access = True

    def __init__(
        self,
        name: str,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 420,
        variant: Literal["multi", "amp", "vanilla"] = "multi",
    ):
        from . import share
        from .discovery import installed_multis, select_multi

        saved_id = None
        if api_key is None and self._use_saved_access and isinstance(name, str):
            key = name.strip().casefold()
            local = installed_multis()
            saved = any(entry.matches(key) for entry in local)
            pre_built = key in (SPONSORED_MULTI_NAME.casefold(), share.SPONSORED)
            if pre_built and not saved and not os.getenv("MELITRA_API_KEY"):
                raise MelitraError(share.PRE_BUILT)
            if saved or not os.getenv("MELITRA_API_KEY"):
                if base_url is not None or variant == "vanilla":
                    raise ValueError(
                        "Pass api_key explicitly to select an API origin or vanilla mode."
                    )
                saved_id = select_multi(name).identifier
        super().__init__(
            name,
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            variant=variant,
            saved_id=saved_id,
        )

    def _review_request(
        self, path: str, payload: dict[str, object] | None = None
    ) -> dict[str, object]:
        return self._request("GET" if payload is None else "POST", path, payload, poll=True)

    def list_multis(self) -> dict[str, object]:
        result = self._request("GET", "/v1/multis")
        if not isinstance(result.get("multis"), list):
            raise MelitraError("Invalid Multi discovery response.")
        return result

    def list_amps(self) -> dict[str, object]:
        try:
            result = self._request("GET", "/v1/amps")
            field = "amps"
        except MelitraError as error:
            if error.status_code != 404:
                raise
            result = self._request("GET", "/v1/mentors")
            field = "mentors"
        if not isinstance(result.get(field), list):
            raise MelitraError("Invalid Multi discovery response")
        if field == "mentors":
            result["amps"] = result.pop(field)
        return result

    def chat(self, prompt: str) -> Response:
        return self.ask(prompt)

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, object] | None = None,
        *,
        poll: bool = False,
    ) -> dict[str, object]:
        result = self._json_request(method, path, payload, poll=poll)
        if not isinstance(result, dict):
            raise MelitraError("Invalid service response")
        return result

    def _json_request(
        self,
        method: str,
        path: str,
        payload: dict[str, object] | None = None,
        *,
        poll: bool = False,
    ) -> object:
        with self._lock:
            if self._closed:
                raise MelitraError("This Multi is closed.")
            try:
                response = self._client.request(method, path, json=payload)
            except httpx.HTTPError:
                raise MelitraError("Request failed; no automatic retry was made.") from None
            if poll and response.status_code == 202:
                return self._wait_for_job(response)
            if not response.is_success:
                raise MelitraError(
                    f"Melitra returned HTTP {response.status_code}. Check access and service availability.",
                    status_code=response.status_code,
                    retry_after=response.headers.get("Retry-After"),
                )
            try:
                result = response.json()
            except ValueError:
                raise MelitraError("Invalid JSON response") from None
            return result

    def calibration_evidence(self, tenant: str, baseline: str) -> list[dict[str, str]]:
        result = self._json_request("GET", self._calibration_path(tenant, baseline))
        if not isinstance(result, list) or not all(
            isinstance(item, dict)
            and isinstance(item.get("id"), str)
            and isinstance(item.get("source"), str)
            for item in result
        ):
            raise MelitraError("Invalid calibration evidence")
        return [{"id": item["id"], "source": item["source"]} for item in result]

    def review(self, text: str, *, edit: bool = False) -> Report:
        if (
            not isinstance(text, str)
            or not text.strip()
            or len(text) > MAX_REVIEW_SOURCE_CHARS
            or type(edit) is not bool
        ):
            raise ValueError(
                f"Provide text of at most {MAX_REVIEW_SOURCE_CHARS} characters and a boolean edit option."
            )
        return Report(
            self,
            self._review_request(
                "/v1/reviews", {"multi_id": self._name, "input": text, "edit": edit}
            ),
        )

    def review_batch(
        self, calls: list[dict[str, str]], *, title: str = "Batch review", focus: str = ""
    ) -> Report:
        if (
            not isinstance(calls, list)
            or not 1 <= len(calls) <= 10
            or any(
                not isinstance(call, dict)
                or not isinstance(call.get("title"), str)
                or not call["title"].strip()
                or not isinstance(call.get("text"), str)
                or not call["text"].strip()
                for call in calls
            )
        ):
            raise ValueError("Provide 1–10 named artifacts.")
        return Report(
            self,
            self._review_request(
                "/v1/reviews/batch",
                {"multi_id": self._name, "calls": calls, "title": title, "focus": focus},
            ),
        )

    def get_review(self, report_id: str) -> Report:
        if not re.fullmatch(r"report_[a-f0-9]{32}", report_id):
            raise ValueError("Invalid report ID.")
        return Report(self, self._review_request(f"/v1/reviews/{report_id}"))

    def import_review(self, review: dict[str, object]) -> Report:
        return Report(
            self, self._review_request("/v1/reviews/import", {**review, "multi_id": self._name})
        )

    def __enter__(self) -> Multi:
        super().__enter__()
        return self


class Amp(Multi):
    """Compatibility name for the API-key client shipped before Multi."""

    _use_saved_access = False

    def __init__(self, name, *, api_key=None, base_url=None, timeout=420, variant="multi"):
        super().__init__(name, api_key=api_key, base_url=base_url, timeout=timeout,
                         variant="multi" if variant == "mentor" else variant)


def multi(
    name: str,
    *,
    api_key: str | None = None,
    base_url: str | None = None,
    timeout: float = 420,
    variant: Literal["multi", "vanilla"] = "multi",
) -> Multi:
    """Open a fresh Multi conversation using saved CLI access or an explicit API key."""
    return Multi(name, api_key=api_key, base_url=base_url, timeout=timeout, variant=variant)

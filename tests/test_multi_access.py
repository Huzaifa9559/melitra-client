"""Verify identity, credential selection, and revision pinning across CLI and Python."""

import json
import zipfile
from unittest.mock import Mock

import httpx
import pytest

from melitra import MelitraError, multi, share
from melitra.events import InputRequired

MULTI = "multi_" + "d" * 32
REVISION = "skill_" + "1" * 32
BROWSER = "mbc_" + "x" * 43
ENV_KEY = "synthetic-application-key"


def test_pre_built_multi_points_to_templates_and_never_spends_a_sponsor(tmp_path, monkeypatch):
    monkeypatch.setattr(share, "ROOT", tmp_path)
    monkeypatch.delenv("MELITRA_API_KEY", raising=False)
    monkeypatch.setattr(share, "request", Mock(side_effect=AssertionError("unexpected paid request")))
    for name in ("ChiefTechnicalMulti", share.SPONSORED):
        with pytest.raises(MelitraError, match="melitra templates ChiefTechnicalMulti"):
            multi(name)


def test_explicit_key_selects_developer_api(tmp_path, monkeypatch):
    monkeypatch.setattr(share, "ROOT", tmp_path)
    monkeypatch.setenv("MELITRA_API_KEY", ENV_KEY)

    def respond(req):
        assert req.url.path == "/v1/chat"
        assert req.headers["Authorization"] == "Bearer selected-key"
        assert json.loads(req.content)["variant"] == "multi"
        return httpx.Response(
            200,
            json={
                "response": "ok",
                "request_id": "test",
                "model": "test",
                "configuration_version": "v1",
            },
        )

    client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda **cfg: client(**cfg, transport=httpx.MockTransport(respond))
    )
    with multi("ChiefTechnicalMulti", api_key="selected-key") as reviewer:
        assert reviewer.ask("hello").text == "ok"


def test_ambiguous_saved_name_does_not_fall_back_to_api_key(tmp_path, monkeypatch):
    monkeypatch.setattr(share, "ROOT", tmp_path)
    monkeypatch.setenv("MELITRA_API_KEY", ENV_KEY)
    share.access(REVISION, "amp_trial_" + "x" * 43, name="Design")
    share.access("amp_" + "a" * 32, "amp_live_" + "w" * 43, name="Design")
    with pytest.raises(InputRequired, match="Multiple Multis"):
        multi("Design")


def test_pinned_zip_uses_workspace_and_revision_for_shared_invoke(tmp_path, monkeypatch):
    monkeypatch.setattr(share, "ROOT", tmp_path)
    trial = "amp_trial_" + "t" * 43
    path = tmp_path / "release.zip"
    with zipfile.ZipFile(path, "w") as zip_file:
        zip_file.writestr("demo/plugin/.plugin-access", trial)
        zip_file.writestr(
            "demo/plugin/scripts/invoke.py",
            f"https://api.melitra.com/v1/multis/{MULTI}/revisions/{REVISION}/invoke",
        )
    assert share.install(path, name="Design") == REVISION
    send = Mock(return_value={"response": "ok"})
    monkeypatch.setattr(share, "request", send)
    assert multi(MULTI).ask("hello").text == "ok"
    assert send.call_args.args[0] == f"/v1/multis/{MULTI}/revisions/{REVISION}/invoke"
    assert send.call_args.kwargs["token"] == trial


def test_legacy_studio_workspace_resumes_with_stable_identity_and_original_revision(monkeypatch):
    from melitra import builder

    ws = {"id": "ws_" + "d" * 32, "name": "Design"}
    artifact_id = "art_" + "c" * 32
    saved = {"stage": "preview", "buildId": ws["id"], "skillId": REVISION, "web": {}}
    send = Mock(side_effect=[
        [{"id": artifact_id, "name": "amp-companion.json"}],
        {"id": artifact_id, "text": json.dumps(saved), "revision": "original"},
        {"answer": "review"},
        {"revision": "next"},
    ])
    monkeypatch.setattr(builder, "api", send)
    monkeypatch.setattr(builder, "credits", lambda n=0: {"remaining": 20})
    build = builder.Build(ws)
    assert build.multi_id == MULTI
    assert build.data["revision_id"] == REVISION
    assert build.model("preview", "say hello", "test") == "review"
    assert send.call_args.args[0] == f"/v1/multis/{MULTI}/revisions/{REVISION}/invoke"
    build.save()
    _, body = send.call_args.args
    state = json.loads(body["text"])
    assert body["name"] == "amp-companion.json" and body["revision"] == "original"
    assert state["multi_id"] == MULTI and state["revision_id"] == state["skillId"] == REVISION

def test_registry_zip_recognizes_canonical_identity_without_legacy_comment(tmp_path, monkeypatch):
    monkeypatch.setattr(share, "ROOT", tmp_path)
    token = "amp_plugin_" + "a" * 43
    path = tmp_path / "registry.zip"
    with zipfile.ZipFile(path, "w") as package:
        package.writestr("demo/plugin/.plugin-access", token)
        package.writestr("demo/plugin/scripts/invoke.py", f"https://api.melitra.com/v1/multis/{MULTI}/invoke")
    assert share.install(path, name="Design") == MULTI.replace("multi_", "amp_", 1)
    send = Mock(return_value={"response": "ok"})
    monkeypatch.setattr(share, "request", send)
    assert multi(MULTI).ask("hello").text == "ok"
    assert send.call_args.args[0] == f"/v1/multis/{MULTI}/invoke"
    assert send.call_args.kwargs["token"] == token

"""Cross-command snapshot invariants with synthetic hosted boundaries."""
import json
import re
import sys
from unittest.mock import Mock

import pytest

from melitra import automation, builder, cli, evidence, share, snapshots
from melitra.events import InputRequired


@pytest.fixture
def preview(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(share, "ROOT", tmp_path / "local")
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "AGENTS.md").write_text("Prefer reversible changes.\nSeparate deployments from migrations.\n")
    monkeypatch.setattr(share, "request", Mock(side_effect=AssertionError("unexpected Amp call")))

    def command(*args):
        monkeypatch.setattr(sys, "argv", ["melitra", *args])
        cli.main()
        return capsys.readouterr()

    result = command("sources", "preview", "--project", "project", "--file", "AGENTS.md")
    key = re.search(r"Local snapshot ([a-f0-9]{16})", result.err)[1]
    return key, command, folder


def test_pinned_review_select_delete_and_integrity(preview):
    key, command, folder = preview
    (folder / "AGENTS.md").write_text("Changed since preview")
    result = command("sources", "select", key, "--lines", "1:2-2")
    excerpt = re.search(r"Local snapshot ([a-f0-9]{16})", result.err)[1]
    payload = json.loads(command("ask", "Check this", "--snapshot", excerpt, "--preview-only", "--json").out)
    assert "Separate deployments" in payload["prompt"] and str(folder) not in payload["prompt"]
    assert "Prefer reversible" not in payload["prompt"] and payload["cost"] == 0
    assert "Prefer reversible" in command("sources", "show", key).out
    command("sources", "delete", excerpt)
    assert excerpt not in command("sources", "list").out
    snapshots._path(key).write_text("{}")
    with pytest.raises(ValueError, match="changed"):
        snapshots.load(key)


def test_expiry_and_blocked_inputs(preview, monkeypatch):
    key, _, _ = preview
    row = snapshots.reviewed(key)[0]
    private = snapshots._save([dict(row, text="password=hidden")], None)
    with pytest.raises(ValueError, match="credential"):
        snapshots.attach(private, "review")
    monkeypatch.setattr(snapshots.time, "time", lambda: 10**10)
    with pytest.raises(ValueError, match="expired"):
        snapshots.load(key)
    assert not snapshots._path(key).exists()


def test_builder_retries_citations_and_held_out_revision(preview, monkeypatch):
    key, _, folder = preview
    obj = builder.Build.__new__(builder.Build)
    obj.web = {}
    obj.data = dict(sources=[], answers=[], stage="sources", name="Coach", web=obj.web)
    obj.record = {"interview": {"questions": [{"id": "decision", "question": "When?"}]}}
    obj.save = Mock()
    obj.save_source = Mock(side_effect=lambda title, text: dict(
        title=title, text=text, artifactId="artifact_1", state="queued"))
    monkeypatch.setattr(builder, "api", Mock())
    monkeypatch.setattr(builder, "credits", lambda _: {"remaining": 100})
    draft = dict(rule="Prefer reversible changes", quote="Prefer reversible changes.",
                 speaker="project", question="When is this unnecessary?", answers={"decision": "Split risky steps"})
    obj.model = Mock(side_effect=[TimeoutError(), json.dumps({"judgments": [
        draft, dict(draft, quote="fabricated quotation", rule="Fake rule")
    ]})])
    with pytest.raises(InputRequired):
        obj.import_snapshot(key, budget=0)
    obj.save_source.assert_not_called()
    with pytest.raises(TimeoutError):
        obj.import_snapshot(key, budget=1)
    assert obj.import_snapshot(key, budget=1)
    assert obj.import_snapshot(key, budget=0)
    obj.save_source.assert_called_once()
    assert str(folder) not in obj.save_source.call_args.args[1]
    assert obj.model.call_count == 2
    result = automation.interview_data(obj)
    assert result["answers"]["decision"] == "Split risky steps"
    assert "L1" in str(result["evidence"]) and "Fake rule" not in str(result["evidence"])
    with pytest.raises(ValueError, match="held-out"):
        obj.check_holdout(snapshots.reviewed(key))


def test_multibyte_passages_and_disclosure_detection(preview):
    row = snapshots.reviewed(preview[0])[0]
    text = "組" * 30000
    parts = evidence.passages([dict(row, text=text)])
    assert len(parts) == 2
    assert all(len(part.encode()) <= 64000 for part in parts.values())
    assert "".join(part.partition("\n")[2] for part in parts.values()) == text
    assert evidence.leakage_warnings("AGENTS.md", parts.values()) == ["source identifier"]

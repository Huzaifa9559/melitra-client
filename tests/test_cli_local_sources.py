import argparse
import hashlib
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from melitra import local_sources, source_sync


def options(project, **kwargs):
    args = dict(project=project, include=[], file=[], author=None, since=None, history=False, limit=5)
    return SimpleNamespace(**(args | kwargs))


def git(path, *args):
    return subprocess.check_output(["git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgSign=false",
                                    "-C", str(path), *args], text=True).strip()


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.name", "Alice")
    git(tmp_path, "config", "user.email", "alice@example.test")
    (tmp_path / "README.md").write_text("Policy")
    (tmp_path / ".gitignore").write_text("ignored.md\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "Initial project")
    return tmp_path


def test_tracked_picker_persists_selection(repo, monkeypatch, capsys):
    (repo / "AGENTS.md").write_text("Instructions")
    (repo / "ignored.md").write_text("ignored")
    (repo / "binary.md").write_bytes(b"\0data")
    (repo / "key.md").write_text("API_KEY=example")
    monkeypatch.setattr(sys, "stdin", Mock(isatty=Mock(return_value=True)))
    monkeypatch.setattr(local_sources, "prompt", lambda _: "1,2")
    args = options(repo)
    rows = local_sources.collect(args)
    assert args.include == ["README.md", "AGENTS.md"]
    assert {row["title"] for row in rows} == set(args.include)
    assert "ignored.md" not in capsys.readouterr().err
    args.refresh = True
    monkeypatch.setattr(local_sources, "prompt", lambda _: pytest.fail("prompted during refresh"))
    assert local_sources.collect(args) == rows
    args.include = []
    with pytest.raises(ValueError, match="include"):
        local_sources.collect(args)


@pytest.mark.parametrize("use_git", [True, False])
def test_select_directory_honors_ignored_sensitive_and_binary_paths(tmp_path, use_git):
    if use_git:
        git(tmp_path, "init", "-q")
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / ".gitignore").write_text("ignored.md\n")
    (docs / "ignored.md").write_text("ignored")
    (docs / "secrets.txt").write_text("secret")
    (docs / "binary.dat").write_bytes(b"\x00")
    (docs / "notes.md").write_text("password = private")
    (docs / "keep.md").write_text("keep")
    (docs / "link.md").symlink_to(docs / "keep.md")
    (docs / "dist").mkdir()
    (docs / "dist/generated.md").write_text("generated")
    rows = local_sources.collect(options(tmp_path, include=["docs"]))
    assert len(rows) == 1 and rows[0]["revision"] == hashlib.sha256(b"keep").hexdigest()
    for path in ("../outside", "docs/ignored.md", "docs/link.md", "docs/secrets.txt", "docs/notes.md"):
        with pytest.raises(ValueError):
            local_sources.collect(options(tmp_path, include=[path]))


def test_explicit_file_without_repository(tmp_path):
    path = tmp_path / "policy.txt"
    path.write_text("sample")
    row, = local_sources.collect(options(None, file=[path]))
    assert row["origin"] == str(path)
    assert row["text"] == "sample"
    with pytest.raises(ValueError):
        local_sources.collect(options(tmp_path, file=[tmp_path.parent / "other.txt"]))


def test_git_history_filters_preserve_provenance_and_exclude_secrets(repo):
    initial = git(repo, "rev-parse", "HEAD")
    (repo / "README.md").write_text("More")
    (repo / "secrets.env").write_text("must not appear")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "Second", "--author=Other <other@example.test>")
    rows = local_sources.collect(options(repo, history=True, author="me"))
    assert len(rows) == 1 and rows[0]["revision"] == initial
    assert "Alice" in rows[0]["author"] and "+Policy" in rows[0]["text"]
    latest, = local_sources.collect(options(repo, history=True, limit=1))
    assert "Second" in latest["text"] and "+More" in latest["text"]
    assert "must not appear" not in latest["text"]
    assert local_sources.collect(options(repo, history=True, since="2099-01-01")) == []


def test_foreground_sync_tracks_staged_snapshot_and_retries(monkeypatch):
    parser = argparse.ArgumentParser()
    source_sync.register_sync(parser.add_subparsers())
    args = parser.parse_args(["sync", "one", "--interval", "2"])
    refresh = Mock(side_effect=[RuntimeError("private detail"), "two", None])
    sleep = Mock(side_effect=[None, None, KeyboardInterrupt])
    monkeypatch.setattr(source_sync.time, "sleep", sleep)
    source_sync.sync_command(args, refresh)
    assert refresh.call_args_list == [call("one"), call("one"), call("two")]
    assert sleep.call_args_list == [call(2)] * 3
    source_sync.sync_command(parser.parse_args(["sync", "one", "--once"]), Mock(return_value=None))
    with pytest.raises(ValueError):
        source_sync.sync_command(parser.parse_args(["sync", "one", "--interval", "0"]), refresh)


def test_sync_rechecks_pinned_files_without_upload(tmp_path, monkeypatch, capsys):
    from melitra import share, snapshots

    monkeypatch.setattr(share, "ROOT", tmp_path / "profile")
    parser = argparse.ArgumentParser()
    snapshots.register_sources(parser.add_subparsers())
    project = tmp_path / "project"
    project.mkdir()
    file = project / "README.md"
    file.write_text("start")
    args = parser.parse_args(["sources", "preview", "--project", str(project), "--include", "README.md"])
    snapshots.sources_command(args)
    key, = [p.stem for p in (share.ROOT / "snapshots").glob("*.json")]
    sync = parser.parse_args(["sources", "sync", key, "--once"])
    snapshots.sources_command(sync)
    assert "unchanged" in capsys.readouterr().err
    file.write_text("revised")
    snapshots.sources_command(sync)
    assert snapshots.load(key)["rows"][0]["text"] == "start"
    assert snapshots.load(sync.id)["rows"][0]["text"] == "revised"
    project.rename(tmp_path / "old-project")
    project.symlink_to(tmp_path / "old-project", target_is_directory=True)
    with pytest.raises(ValueError, match="project path changed"):
        snapshots.sources_command(sync)


def test_non_git_explicit_file_respects_parent_ignores(tmp_path):
    (tmp_path / ".gitignore").write_text("personal/\n")
    folder = tmp_path / "personal"
    folder.mkdir()
    file = folder / "private.md"
    file.write_text("private")
    with pytest.raises(ValueError, match="ignored"):
        local_sources.collect(options(None, file=[file]))

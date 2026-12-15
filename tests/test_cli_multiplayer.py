"""Synthetic board calls exercise the real transport boundary without spending credits."""
import argparse
import json
from threading import Barrier
from unittest.mock import Mock

import pytest

from melitra import host, multiplayer, share
from melitra.events import InputRequired, listener
from melitra.settings import save_preferences

TRIAL = "skill_" + "a" * 32
LIVE = "amp_" + "b" * 32


@pytest.fixture
def group(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(share, "ROOT", tmp_path / "home")
    share.access(TRIAL, "amp_trial_" + "x" * 43, name="Coach")
    share.access(LIVE, "amp_live_" + "y" * 43, name="Designer")
    request = Mock(return_value={"response": "Test the prototype."})
    monkeypatch.setattr(share, "request", request)
    parser = argparse.ArgumentParser()
    multiplayer.register_multiplayer(parser.add_subparsers())

    def command(*args):
        multiplayer.multiplayer_command(parser.parse_args(["multiplayer", *args]))

    command("create", "Team", "Coach", "Designer")
    capsys.readouterr()
    return command, request


def test_local_board_lifecycle_and_duplicate_access(group, capsys):
    command, request = group
    command("list")
    assert "3 creator credits" in capsys.readouterr().out
    with pytest.raises(ValueError, match="distinct"):
        command("create", "pair", "Coach", TRIAL)
    with pytest.raises(ValueError, match="already exists"):
        command("create", "team", "Coach", "Designer")
    with pytest.raises(ValueError):
        command("create", "../x", "Coach", "Designer")
    command("remove", "team")
    with pytest.raises(ValueError, match="Unknown multiplayer session"):
        multiplayer.run_board("team", "Review", max_credits=5)
    assert (share.ROOT / "access" / TRIAL).exists()
    request.assert_not_called()


def test_preflight_all_members_and_synthesis_budget(group):
    _, request = group
    with pytest.raises(InputRequired, match="5 creator credits"):
        multiplayer.run_board("Team", "Review", max_credits=4, synthesize="Designer")
    with pytest.raises(ValueError):
        multiplayer.run_board("team", "Review", max_credits=5, synthesize="Missing")
    (share.ROOT / "access" / LIVE).write_text("invalid")
    with pytest.raises(ValueError):
        multiplayer.run_board("team", "Review", max_credits=3)
    request.assert_not_called()


def test_parallel_independent_answers_and_separate_synthesis(group, capsys):
    _, request = group
    barrier = Barrier(2, timeout=4)

    def reply(path, body, **kwargs):
        if "independent opinions" in body["prompt"]:
            assert "Try red" in body["prompt"] and "Try blue" in body["prompt"]
            assert TRIAL in path
            return {"response": "Compare the two."}
        barrier.wait()
        assert body["prompt"].startswith("Review\n\n[Melitra response guide")
        return {"response": "Try red" if TRIAL in path else "Try blue"}

    request.side_effect = reply
    events = []
    token = listener.set(events.append)
    try:
        result = multiplayer.run_board("team", "Review", max_credits=4, synthesize="Coach")
    finally:
        listener.reset(token)
    assert result["complete"] and result["credits_requested"] == 4
    assert [row["name"] for row in result["answers"]] == ["Coach", "Designer"]
    assert result["synthesis"]["response"] == "Compare the two."
    assert [event["credits"] for event in events if event["event"] == "request_started"] == [1, 2, 1]
    assert capsys.readouterr().out == ""
    assert request.call_count == 3


@pytest.mark.parametrize("partial", [True, False])
def test_skip_synthesis_on_failure_or_oversize(group, partial, capsys):
    _, request = group

    def reply(path, *args, **kwargs):
        if partial and TRIAL in path:
            raise TimeoutError("secret")
        return {"response": "a" * 6100}

    request.side_effect = reply
    result = multiplayer.run_board("team", "Review", max_credits=4, synthesize="Coach")
    assert request.call_count == 2 and not result["complete"]
    assert result["credits_requested"] == 3
    assert "error" in result["synthesis"] and "secret" not in json.dumps(result)
    assert "Designer" in capsys.readouterr().out


def test_hook_needs_explicit_board_and_budget_never_falls_back(group, tmp_path):
    _, request = group
    save_preferences(None, {"amp": TRIAL, "participation": "manual"})
    event = {"cwd": str(tmp_path), "hook_event_name": "UserPromptSubmit", "permission_mode": "plan"}
    for prompt in ["@Melitra --board team review", "@Melitra --board team --max-credits 2 review",
                   "@Melitra --board wrong --max-credits 5 feedback", "@Melitra --board team --max-credits 4 --synthesize Coach review",
                   "@Melitra --board team --max-credits 3 token=private"]:
        assert "hookSpecificOutput" not in host.contribution("claude", event | {"prompt": prompt})
    request.assert_not_called()
    event.update(prompt="@Melitra --multiplayer team --max-credits 3 check this plan", turn_id="turn")
    result = host.contribution("claude", event)
    assert "2/2 replies" in result["systemMessage"]
    assert "Stay in plan mode" in result["hookSpecificOutput"]["additionalContext"]
    assert host.contribution("claude", event) == {}
    save_preferences(None, {"participation": "off"})
    assert host.contribution("claude", event | {"turn_id": "next"}) == {}
    assert request.call_count == 2


@pytest.mark.parametrize("flag", ["--multiplayer", "--board"])
def test_board_cli_handles_scripted_output_and_previews(group, monkeypatch, capsys, tmp_path, flag):
    import sys
    from melitra import cli

    _, request = group
    source = tmp_path / "notes.txt"
    source.write_text("Review material")
    args = ["melitra", "ask", flag, "team", "--max-credits", "3", "--file", str(source), "Review"]
    monkeypatch.setattr(sys, "argv", [*args, "--preview-only", "--json"])
    cli.main()
    assert "Review material" in json.loads(capsys.readouterr().out)["prompt"]
    request.assert_not_called()
    monkeypatch.setattr(sys, "argv", [*args, "--events"])
    cli.main()
    result = capsys.readouterr()
    assert json.loads(result.out)["complete"] is True
    events = [json.loads(line)["event"] for line in result.err.splitlines()]
    assert events[0] == "started" and events[-1] == "completed"
    assert events.count("request_started") == 2
    assert request.call_count == 2
    assert all("Review material" in call.args[1]["prompt"] for call in request.call_args_list)

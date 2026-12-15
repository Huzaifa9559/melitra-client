import pytest

from melitra.participation import agent_prompt, decide
from melitra.response_style import MAX_PROMPT_CHARS


@pytest.mark.parametrize("message,topic", [
    ("Can you review PR 12?", "Review"),
    ("Let's plan the rollout", "Planning"),
    ("Design a more compact toolbar", "Design"),
    ("Should we use Redis?", "Decision"),
    ("What are the risks of doing this?", "Decision"),
    ("Implement keyboard navigation", "Implementation"),
])
def test_always_reports_local_reason_and_manual_waits(message, topic):
    decision = decide(message, "always", None)
    assert decision.contribute and not decision.explicit
    assert topic in decision.reason
    assert not decide(message, "manual", None).contribute


@pytest.mark.parametrize("message", [
    "Ask Melitra about this", "@melitra what do you think?", "please ask UI (v2)",
    "@UI (v2), is this okay?",
])
def test_explicit_requests_respect_mode_and_literal_names(message):
    for mode in ("always", "manual"):
        decision = decide(message, mode, "UI (v2)")
        assert decision.contribute and decision.explicit
    assert not decide(message, "off", "UI (v2)").contribute


@pytest.mark.parametrize("message", [
    " ", "hello!", "thanks", "git add .", "npm run build", "/plan fix this",
    "!git commit -m 'ask Melitra'", "What is a design pattern?", "Run the build",
    "please show me the diff", "please commit this fix", "Which version of Python?",
    "Fix it without Melitra", "Do not ask Melitra to review this", "Skip @WebDevMulti and review",
    "Don't share this. @Melitra check my PR", "no amps please, design a form",
    "Please review but keep this local", "ask MelitraBot", "alice@melitra.com",
])
def test_silence_for_routine_prompts_opt_outs_and_false_mentions(message):
    assert not decide(message, "always", "WebDevMulti").contribute


@pytest.mark.parametrize("credential", [
    "API_KEY=xyz", '"password": "sample"', "Authorization: Bearer xyz",
    "amp_trial_" + "x" * 43, "sk-proj-123456789", "ghp_abcdefghi",
    "-----BEGIN OPENSSH PRIVATE KEY-----", "postgres://user:pass@example.test",
])
def test_credential_hint_precedes_explicit_request_and_never_echoes_input(credential):
    result = decide("Ask Melitra to review this\n" + credential, "always", None)
    assert not result.contribute
    assert "credential" in result.reason and credential not in result.reason


def test_agent_prompt_preserves_message_and_limits_scope_and_size():
    prefix = agent_prompt("", "claude", "plan")
    assert "claude" in prefix and "plan mode" in prefix
    assert "Advice only" in prefix and "inspected the repository" in prefix
    message = "界" * (MAX_PROMPT_CHARS - len(prefix))
    assert agent_prompt(message, "claude", "plan") == prefix + message
    with pytest.raises(ValueError, match="12,000"):
        agent_prompt(message + "!", "claude", "plan")

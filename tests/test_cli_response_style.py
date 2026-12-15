"""Offline prompt contracts and optional evaluations with an installed engineering Amp.

Set MELITRA_LIVE_STYLE_EVAL_ID to a shared Amp ID to run all four live cases.
That spends four creator credits for trial access or eight for registry access.
"""
import os
import re

import pytest

from melitra.response_style import MAX_PROMPT_CHARS, style_prompt


def test_style_preserves_request_including_whitespace_and_unicode():
    request = "  Review this patch 🇫🇷\n\n+    return True\n"
    prompt = style_prompt(request)
    assert prompt.startswith(request)
    assert "latest user message" in prompt
    assert "requested format and length" in prompt


def test_style_yields_to_user_context_at_invoke_limit():
    capacity = MAX_PROMPT_CHARS - (len(style_prompt("界")) - 1)
    request = "界" * capacity
    assert len(style_prompt(request)) == MAX_PROMPT_CHARS
    assert style_prompt(request + "!") == request + "!"
    assert style_prompt("x" * MAX_PROMPT_CHARS) == "x" * MAX_PROMPT_CHARS


def test_guide_uses_latest_question_once_and_respects_requested_length():
    prompt = "Why?\n\nContext from stdin:\n" + "data " * 500
    guided = style_prompt(prompt)
    assert guided.startswith(prompt) and "about 15 words" in guided
    assert style_prompt(guided) == guided
    assert "about 15 words" in style_prompt("prior " * 300, "Why?")
    assert "about 200 words" in style_prompt("Give a detailed review")
    assert "about 500 characters" in style_prompt("Explain in 500 characters")


@pytest.mark.skipif(
    not os.environ.get("MELITRA_LIVE_STYLE_EVAL_ID"),
    reason="Requires an explicitly selected, creator-funded engineering Amp",
)
@pytest.mark.parametrize(
    "question, min_words, max_words, bullets",
    [
        ("Hello", 1, 20, None),
        ("Would you ship a commit that breaks login?", 2, 60, None),
        ("List three risks of skipping code review as bullets.", 3, 120, 3),
        (
            "Give a detailed review of a deployment without a rollback plan. "
            "Cover failure modes, mitigations, and how to test them in 150–250 words.",
            120, 300, None,
        ),
    ],
)
def test_live_reply_depth(question, min_words, max_words, bullets):
    from melitra.share import ask

    amp = os.environ["MELITRA_LIVE_STYLE_EVAL_ID"]
    answer = ask(amp, style_prompt(question))["response"]
    assert min_words <= len(answer.split()) <= max_words, answer
    if bullets is not None:
        assert len(re.findall(r"(?m)^[ \t]*[-*•+]\s+", answer)) == bullets, answer

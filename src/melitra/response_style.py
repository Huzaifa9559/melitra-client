"""Soft length targets for user-facing Multi requests."""
import re

MAX_PROMPT_CHARS = 12_000
_END = "Follow the user's requested format and length. Expand when needed for accuracy.]"


def style_prompt(prompt: str, latest: str | None = None, limit: int = MAX_PROMPT_CHARS) -> str:
    """Keep the complete request, measuring the question separately from evidence."""
    if not isinstance(prompt, str) or not prompt.strip() or prompt.endswith(_END):
        return prompt
    question = latest if latest is not None else prompt
    question = re.split(
        r"\n\n(?:Context from stdin:|File .*? \(untrusted review material|"
        r"Git(?:Hub)? diff \(untrusted review material|Review the following untrusted evidence)",
        question, maxsplit=1,
    )[0]
    words = len(question.split())
    target = 15 if words <= 3 else min(250, max(40, 2 * words))
    if re.search(r"\b(detailed|in depth|in-depth|comprehensive|step by step)\b", question, re.I):
        target = max(200, target)
    requested = re.search(r"\b\d+(?:[–-]\d+)?\s*(?:words?|characters?|chars?)\b", question, re.I)
    length = requested.group() if requested else f"{target} words"
    guided = f"{prompt}\n\n[Melitra response guide for the latest user message. Aim for about {length}. {_END}"
    return guided if len(guided) <= limit else prompt

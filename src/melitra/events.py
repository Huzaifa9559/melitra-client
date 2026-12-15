"""Structured progress for one CLI or Python invocation."""
from contextvars import ContextVar

listener = ContextVar("melitra_listener", default=None)


def scripted():
    return listener.get() is not None


def emit(event, **fields):
    callback = listener.get()
    if callback:
        callback({"event": event, **fields})


class InputRequired(RuntimeError):
    """A script must supply additional input or authorize a credit budget."""

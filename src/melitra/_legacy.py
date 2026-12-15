"""Support the chat class shipped in Studio downloads through 0.9.9."""
from .chat import _ChatClient


class LegacyChat(_ChatClient):
    def __init__(self, name, *, api_key=None, base_url=None, timeout=120, variant="mentor"):
        super().__init__(name, api_key=api_key, base_url=base_url, timeout=timeout,
                         variant="multi" if variant == "mentor" else variant)

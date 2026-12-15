import io
from unittest.mock import MagicMock

import pytest

from melitra import client
from melitra.updates import VERSION


@pytest.mark.parametrize("signed_in", [False, True])
@pytest.mark.parametrize("route", ["trial-amps", "amps"])
def test_invocation_credentials_and_client_metadata(tmp_path, monkeypatch, signed_in, route):
    monkeypatch.setattr(client, "ROOT", tmp_path)
    proof = "mbc_" + "s" * 43
    if signed_in:
        client.save_secret(tmp_path, tmp_path / "builder-token", proof)
    path = f"/{route}/example/invoke"
    token = "amp_trial_" + "t" * 43
    opener = MagicMock()
    opener.open.return_value.__enter__.return_value = io.BytesIO(b"{}")
    monkeypatch.setattr(client, "build_opener", lambda *args: opener)

    client.request(path, {"prompt": "example"}, token=token)
    headers = dict(opener.open.call_args.args[0].header_items())
    assert headers["Authorization"] == "Bearer " + token
    assert headers["User-agent"] == "Melitra-CLI/" + VERSION
    assert headers.get("X-melitra-caller-authorization") == ("Bearer " + proof if signed_in else None)

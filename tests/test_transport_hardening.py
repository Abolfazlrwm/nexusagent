"""Transport and adapter hardening (1.12.0).

- ``Retry-After`` HTTP-dates are covered in ``test_http_retries.py``.
- Gemini splices the model id into the request URL path; ids that would
  rewrite the query, fragment or path are rejected before any request.
- An API key sent over plain ``http://`` to a non-loopback host logs a
  one-time warning per host that never contains the key itself.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nexusagent import http_provider
from nexusagent.gemini_provider import GeminiProvider
from nexusagent.http_provider import post_json
from nexusagent.provider import ProviderConfig, ProviderConfigurationError, TextResponse

GEMINI_OK = {"candidates": [{"content": {"parts": [{"text": "hi"}]}}]}


# -- Gemini model id in the URL path -------------------------------------


@pytest.mark.parametrize(
    "model",
    [
        "gemini-pro?key=attacker",
        "gemini-pro#fragment",
        "../../v1/files/secret",
        "gemini/../../admin",
        "./gemini-pro",
        "gemini pro",
        "gemini-pro\n",
        "gemini\x00pro",
        "gemini%2F..%2Fadmin",
    ],
)
def test_gemini_rejects_model_ids_that_would_rewrite_the_url(model):
    provider = GeminiProvider(ProviderConfig(model=model, api_key="secret-key"))

    with patch("nexusagent.gemini_provider.post_json") as mock_post_json:
        with pytest.raises(ProviderConfigurationError, match="model must not contain"):
            provider.generate_response("hello")
        with pytest.raises(ProviderConfigurationError, match="model must not contain"):
            provider.stream_response("hello")

    mock_post_json.assert_not_called()


@pytest.mark.parametrize(
    "model",
    ["gemini-2.0-flash", "gemini-1.5-pro-001", "gemma-3-27b-it", "publishers/google/gemini"],
)
def test_gemini_accepts_ordinary_and_namespaced_model_ids(model):
    provider = GeminiProvider(ProviderConfig(model=model))

    with patch("nexusagent.gemini_provider.post_json", return_value=GEMINI_OK) as mock_post:
        response = provider.generate_response("hello")

    assert response == TextResponse("hi")
    assert f"/models/{model}:generateContent" in mock_post.call_args.args[0]


# -- plaintext credential warning ----------------------------------------


@pytest.fixture()
def warn_log(monkeypatch):
    monkeypatch.setattr(http_provider, "_plaintext_credential_warnings", set())
    logger = MagicMock()
    monkeypatch.setattr(http_provider, "_logger", logger)
    return logger


def _ok_response() -> MagicMock:
    response = MagicMock()
    response.read.return_value = b'{"output": "ok"}'
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    return response


@patch("nexusagent.http_provider.urllib.request.urlopen")
def test_api_key_over_plain_http_to_a_remote_host_warns_once(mock_urlopen, warn_log):
    mock_urlopen.side_effect = lambda *a, **k: _ok_response()
    headers = {"Authorization": "Bearer super-secret"}

    post_json("http://api.example.test/v1", {}, headers, 5.0)
    post_json("http://api.example.test/v1", {}, headers, 5.0)

    warn_log.warning.assert_called_once()
    rendered = warn_log.warning.call_args.args[0] % warn_log.warning.call_args.args[1:]
    assert "api.example.test" in rendered
    assert "super-secret" not in rendered


@pytest.mark.parametrize("header", ["Authorization", "x-api-key", "X-Goog-Api-Key"])
@patch("nexusagent.http_provider.urllib.request.urlopen")
def test_every_credential_header_triggers_the_warning(mock_urlopen, warn_log, header):
    mock_urlopen.return_value = _ok_response()

    post_json("http://10.0.0.5:8080/generate", {}, {header: "k"}, 5.0)

    warn_log.warning.assert_called_once()


@pytest.mark.parametrize(
    ("endpoint", "headers"),
    [
        ("https://api.example.test/v1", {"Authorization": "Bearer k"}),
        ("http://127.0.0.1:11434/v1", {"Authorization": "Bearer k"}),
        ("http://localhost:1234/v1", {"x-api-key": "k"}),
        ("http://[::1]:8000/v1", {"x-goog-api-key": "k"}),
        ("http://api.example.test/v1", {"Content-Type": "application/json"}),
    ],
)
@patch("nexusagent.http_provider.urllib.request.urlopen")
def test_no_warning_for_https_loopback_or_keyless_requests(
    mock_urlopen, warn_log, endpoint, headers
):
    mock_urlopen.return_value = _ok_response()

    post_json(endpoint, {}, headers, 5.0)

    warn_log.warning.assert_not_called()

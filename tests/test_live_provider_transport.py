"""Live transport tests against a loopback stub only — no external contact."""
import http.server
import json
import threading
import time

import pytest

from runtime.live_provider_transport import LiveProviderTransport
from runtime.provider_invocation import (
    ProviderCancelledError, ProviderTimeoutError, ProviderUnavailableError,
)

CREDENTIAL = "test-key-value-123"


class StubHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send_json(self, status, payload):
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        self.server.captured.append((self.path, dict(self.headers), body))
        behavior = getattr(self.server, "behavior", "ok")
        if behavior == "redirect":
            self.send_response(302)
            self.send_header("Location", "/elsewhere")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if behavior == "401":
            self._send_json(401, {"error": "SECRET_LEAK_MARKER upstream detail"})
            return
        if behavior == "slow":
            time.sleep(0.6)
        if behavior == "garbage":
            data = b"not json at all"
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if self.path.endswith("/chat/completions"):
            text = "" if behavior == "empty" else "stub openai reply"
            if behavior == "big":
                text = "x" * (1024 * 1024 + 100)
            self._send_json(200, {"choices": [{"message": {"content": text}}]})
        elif self.path.endswith("/v1/messages"):
            self._send_json(200, {"content": [{"type": "text", "text": "stub anthropic reply"}]})
        elif ":generateContent" in self.path:
            self._send_json(200, {"candidates": [{"content": {"parts": [{"text": "stub google reply"}]}}]})
        else:
            self._send_json(404, {"error": "unknown stub path"})


@pytest.fixture
def stub():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
    server.captured = []
    server.behavior = "ok"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server, f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def deadline(seconds=10):
    return time.monotonic() + seconds


def complete(transport, provider_id, **overrides):
    args = {
        "provider_id": provider_id,
        "prompt": "hello provider",
        "context_texts": ["context body"],
        "credential": CREDENTIAL,
        "deadline_monotonic": deadline(),
        "cancel_event": threading.Event(),
    }
    args.update(overrides)
    return transport.complete(**args)


@pytest.mark.parametrize("provider_id,expected_text,auth_header,path_suffix", [
    ("openai", "stub openai reply", "Authorization", "/v1/chat/completions"),
    ("anthropic", "stub anthropic reply", "x-api-key", "/v1/messages"),
    ("google", "stub google reply", "x-goog-api-key", ":generateContent"),
])
def test_live_transport_round_trips_against_stub(stub, provider_id, expected_text, auth_header, path_suffix):
    server, base = stub
    overrides = base + ("/v1" if provider_id == "openai" else "")
    transport = LiveProviderTransport(base_url_overrides={provider_id: overrides})
    text, model = complete(transport, provider_id)
    assert text == expected_text
    assert model
    assert len(server.captured) == 1
    path, headers, body = server.captured[0]
    assert path.endswith(path_suffix)
    expected_auth = CREDENTIAL if auth_header != "Authorization" else f"Bearer {CREDENTIAL}"
    lowered = {key.lower(): value for key, value in headers.items()}
    assert lowered.get(auth_header.lower()) == expected_auth
    assert CREDENTIAL not in path  # never in the URL
    payload = json.loads(body)
    assert "hello provider" in json.dumps(payload)
    assert "context body" in json.dumps(payload)
    assert CREDENTIAL not in text


def test_non_loopback_plaintext_and_credentialed_urls_refused():
    with pytest.raises(ProviderUnavailableError):
        LiveProviderTransport(base_url_overrides={"openai": "http://203.0.113.10/v1"})
    with pytest.raises(ProviderUnavailableError):
        LiveProviderTransport(base_url_overrides={"openai": "https://api.openai.com/v1?key=x"})
    with pytest.raises(ProviderUnavailableError):
        LiveProviderTransport(base_url_overrides={"openai": "https://user:pass@api.openai.com/v1"})
    with pytest.raises(ProviderUnavailableError):
        LiveProviderTransport(model_overrides={"openai": "bad/model"})
    with pytest.raises(ProviderUnavailableError):
        LiveProviderTransport(base_url_overrides={"unknown-provider": "https://example.invalid"})


def test_redirect_refused(stub):
    server, base = stub
    server.behavior = "redirect"
    transport = LiveProviderTransport(base_url_overrides={"openai": base + "/v1"})
    with pytest.raises(ProviderUnavailableError, match="redirect"):
        complete(transport, "openai")


def test_http_error_sanitized(stub):
    server, base = stub
    server.behavior = "401"
    transport = LiveProviderTransport(base_url_overrides={"openai": base + "/v1"})
    with pytest.raises(ProviderUnavailableError) as excinfo:
        complete(transport, "openai")
    assert "SECRET_LEAK_MARKER" not in str(excinfo.value)
    assert CREDENTIAL not in str(excinfo.value)
    assert "authentication" in str(excinfo.value)


@pytest.mark.parametrize("behavior", ["garbage", "empty", "big"])
def test_malformed_empty_and_oversized_responses_refused(stub, behavior):
    server, base = stub
    server.behavior = behavior
    transport = LiveProviderTransport(base_url_overrides={"openai": base + "/v1"})
    with pytest.raises(ProviderUnavailableError):
        complete(transport, "openai")


def test_slow_stub_times_out(stub):
    server, base = stub
    server.behavior = "slow"
    transport = LiveProviderTransport(base_url_overrides={"openai": base + "/v1"})
    with pytest.raises(ProviderTimeoutError):
        complete(transport, "openai", deadline_monotonic=deadline(0.05))


def test_preset_cancel_makes_no_request(stub):
    server, base = stub
    transport = LiveProviderTransport(base_url_overrides={"openai": base + "/v1"})
    event = threading.Event()
    event.set()
    with pytest.raises(ProviderCancelledError):
        complete(transport, "openai", cancel_event=event)
    assert server.captured == []


def test_missing_credential_refused_before_request(stub):
    server, base = stub
    transport = LiveProviderTransport(base_url_overrides={"openai": base + "/v1"})
    with pytest.raises(ProviderUnavailableError):
        complete(transport, "openai", credential="")
    assert server.captured == []

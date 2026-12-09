import base64
import http.client
import json
import os
import re
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from runtime.demo_contracts import (
    DEMO_WORKSPACE_REF_SCHEMA, DemoWorkspaceRef,
)
from runtime.demo_workspace import DemoWorkspace
from runtime.local_identity import (
    LocalIdentityCommitUncertainError, LocalIdentityConflictError,
    LocalIdentityStoreError,
)
import ui.server as ui_server
from ui.server import (
    DemoHTTPServer, DemoInstanceLockError, Handler, MAX_REQUEST_BODY_BYTES,
    validate_bind_host,
)
from runtime.demo_checkpoint import DemoCheckpointManager
from runtime.live_provider_transport import LiveProviderTransport
from runtime.provider_invocation import FakeEchoTransport
from runtime.secret_store import SecretStore


class FakeRuntime:
    def __init__(self):
        self.mainspace = type("Mainspace", (), {
            "metrics": type("Metrics", (), {"snapshot": lambda self: {"sample": 1}})()
        })()
        self.resmgr = type("ResMgr", (), {
            "list_events": lambda self: [{"event": "safe"}],
            "active_event_count": lambda self: 1,
            "why": lambda self: {"reason": "test"},
        })()
    def doctor(self):
        return {"critical_ok": True}


class FakeHost:
    def __init__(self, root):
        self.workspace_ref = DemoWorkspaceRef(
            DEMO_WORKSPACE_REF_SCHEMA, "demo-server-test", "user", 1
        )
        self.workspace_owner = DemoWorkspace(root, self.workspace_ref)
        self.bundled_descriptors = ()
        self.runtime_supervisor = FakeRuntime()
        self.closed = False
        self.profile_id = None
        self.profile_generation = None
        self.launched = []
        self.invoked = []
        self.stopped = []
        self.close_error = None
        self.close_clean = True
        self.close_calls = 0
    def start(self):
        return {"host_state": "ready"}
    def status(self):
        return {
            "host_state": "ready",
            "runtime_state": "READY",
            "registry_revision": 1,
            "application_count": 0,
            "workspace_namespace": "user",
            "workspace_generation": 1,
            "application_runtime": {
                "execution_mode": "in-process",
                "instance_count": 1,
                "running": 1,
                "failed": 0,
                "instances": [{
                    "instance_id": "i-1", "application_id": "app.test",
                    "application_version": "1", "state": "running",
                    "plan_hash": "a" * 64, "active_plan_hash": "a" * 64,
                    "active_node_count": 1, "loaded_node_count": 1,
                    "inflight": 0, "started_at": 1, "stopped_at": None,
                    "error": "SECRET_PATH_SHOULD_NOT_LEAK",
                }],
            },
        }
    def list_applications(self):
        return ()
    def launch_app(self, app_id, version=None):
        self.launched.append((app_id, version))
        return "instance-test"
    def invoke_app(self, instance_id, operation, payload):
        self.invoked.append((instance_id, operation, payload))
        return {"accepted": True}
    def stop_app(self, instance_id):
        self.stopped.append(instance_id)
    def close(self):
        from types import SimpleNamespace
        self.close_calls += 1
        if self.close_error is not None:
            raise self.close_error
        self.closed = True
        self.workspace_owner.close()
        return SimpleNamespace(clean=self.close_clean)



class FakeProviderVault:
    priority = 1
    def __init__(self):
        self.values = {}
    def get_password(self, service, username):
        return self.values.get((service, username))
    def set_password(self, service, username, password):
        self.values[(service, username)] = password
    def delete_password(self, service, username):
        self.values.pop((service, username), None)

def _authenticated_server(httpd):
    status, _, body = exchange(httpd, "GET", "/api/bootstrap")
    httpd.test_bootstrap_csrf = json.loads(body)["bootstrap_csrf_token"]
    status, _, body = exchange(httpd, "POST", "/api/auth/register", body={
        "display_name": "Test User", "password": "test-password-strong",
        "operation_id": "test-registration-1",
    })
    assert status == 201
    status, _, body = exchange(httpd, "GET", "/api/bootstrap")
    httpd.test_bootstrap_csrf = json.loads(body)["bootstrap_csrf_token"]
    status, headers, body = exchange(httpd, "POST", "/api/auth/login", body={
        "password": "test-password-strong",
    })
    assert status == 200, body
    httpd.test_set_cookie = headers["Set-Cookie"]
    assert f"Max-Age={httpd.session_ttl_seconds}" in httpd.test_set_cookie
    httpd.test_cookie = headers["Set-Cookie"].split(";", 1)[0]
    httpd.test_csrf = json.loads(body)["csrf_token"]


@pytest.fixture
def server(tmp_path):
    hosts = []
    def factory(snapshot):
        workspace_root = tmp_path / "profiles" / snapshot.profile.profile_id / str(snapshot.profile.generation) / "workspace"
        workspace_root.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        host = FakeHost(workspace_root)
        host.profile_id = snapshot.profile.profile_id
        host.profile_generation = snapshot.profile.generation
        hosts.append(host)
        return host
    httpd = DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=tmp_path, host_factory=factory)
    httpd.timeout = 2
    _authenticated_server(httpd)
    yield httpd, hosts[0]
    # Fixture teardown uses the same coordinator as production main(); an
    # unclean shutdown must fail loudly here, never fall back to closing a
    # leftover FakeHost directly (which would mask a lock-release defect).
    assert httpd.shutdown_and_release_instance_lock()


def exchange(server, method, path, *, body=None, headers=None):
    result = {}
    def client():
        connection = http.client.HTTPConnection(
            server.server_address[0], server.server_address[1], timeout=3
        )
        payload = None if body is None else json.dumps(body).encode("utf-8")
        request_headers = dict(headers or {})
        if getattr(server, "test_cookie", None):
            request_headers.setdefault("Cookie", server.test_cookie)
        if method == "POST":
            request_headers.setdefault("Content-Type", "application/json")
            request_headers.setdefault("Origin", server.expected_origin)
            if path in ("/api/auth/register", "/api/auth/login", "/api/auth/recovery/reset") and getattr(server, "test_bootstrap_csrf", None):
                request_headers.setdefault("X-Mainspace-Bootstrap-CSRF", server.test_bootstrap_csrf)
            if getattr(server, "test_csrf", None):
                request_headers.setdefault("X-Mainspace-CSRF", server.test_csrf)
        connection.request(method, path, body=payload, headers=request_headers)
        response = connection.getresponse()
        result["status"] = response.status
        result["headers"] = dict(response.getheaders())
        result["body"] = response.read()
        connection.close()
    thread = threading.Thread(target=client)
    thread.start()
    server.handle_request()
    thread.join(3)
    assert not thread.is_alive()
    return result["status"], result["headers"], result["body"]


def raw_exchange(server, request_bytes):
    result = {}
    def client():
        sock = socket.create_connection(server.server_address, timeout=3)
        sock.sendall(request_bytes)
        chunks = []
        while True:
            block = sock.recv(65536)
            if not block:
                break
            chunks.append(block)
        sock.close()
        result["raw"] = b"".join(chunks)
    thread = threading.Thread(target=client)
    thread.start()
    server.handle_request()
    thread.join(3)
    assert not thread.is_alive()
    return result["raw"]


def json_body(result):
    return json.loads(result[2].decode("utf-8"))


def test_bind_is_loopback_only():
    validate_bind_host("127.0.0.1")
    for value in ("0.0.0.0", "localhost", "::1", "192.0.2.1"):
        with pytest.raises(ValueError):
            validate_bind_host(value)


def test_server_rejects_non_loopback_listener(tmp_path):
    host = FakeHost(tmp_path / "workspace")
    try:
        with pytest.raises(ValueError):
            DemoHTTPServer(("0.0.0.0", 0), Handler, host=host)
    finally:
        host.close()


def test_session_and_index_apply_nonce_csp_and_security_headers(server):
    httpd, _ = server
    status, headers, body = exchange(httpd, "GET", "/api/session")
    session = json.loads(body)
    assert status == 200 and session["csrf_token"] == httpd.test_csrf

    status, headers, body = exchange(httpd, "GET", "/")
    html = body.decode("utf-8")
    csp = headers["Content-Security-Policy"]
    assert status == 200
    assert "__CSP_NONCE__" not in html
    assert "nonce-" in csp
    assert "script-src 'nonce-" in csp
    nonce = re.search(r'<script nonce="([^"]+)"', html).group(1)
    assert "nonce-" + nonce in csp
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["Cache-Control"] == "no-store"



def test_locked_bootstrap_does_not_construct_host_or_expose_private_routes(tmp_path):
    legacy_workspace = tmp_path / "workspace"
    legacy_workspace.mkdir(mode=0o700)
    legacy_file = legacy_workspace / "anonymous.txt"
    legacy_file.write_bytes(b"preserve legacy data")
    legacy_checkpoints = tmp_path / "checkpoints"
    legacy_checkpoints.mkdir(mode=0o700)
    legacy_checkpoint = legacy_checkpoints / "legacy.marker"
    legacy_checkpoint.write_bytes(b"old checkpoint marker")
    constructed = []
    def factory(snapshot):
        constructed.append(snapshot.profile.profile_id)
        raise AssertionError("host must remain lazy until authenticated private access")
    httpd = DemoHTTPServer(("127.0.0.1", 0), Handler,
                           state_root=tmp_path, host_factory=factory)
    httpd.timeout = 2
    try:
        status, _, body = exchange(httpd, "GET", "/api/bootstrap")
        bootstrap = json.loads(body)
        assert status == 200 and bootstrap["account_initialized"] is False
        assert bootstrap["legacy_data_available"] is True
        assert legacy_file.read_bytes() == b"preserve legacy data"
        assert legacy_checkpoint.read_bytes() == b"old checkpoint marker"
        private_gets = (
            "/api/session", "/api/checkpoint", "/api/status", "/api/apps",
            "/api/workspace", "/api/doctor", "/api/metrics", "/api/events", "/api/why",
            "/api/providers",
        )
        for route in private_gets:
            status, _, body = exchange(httpd, "GET", route)
            assert status == 401, (route, body)
        private_posts = (
            "/api/checkpoint/save", "/api/checkpoint/configure", "/api/apps/start",
            "/api/apps/invoke", "/api/apps/stop", "/api/workspace/list",
            "/api/workspace/read", "/api/workspace/write", "/api/workspace/create-file",
            "/api/workspace/create-directory", "/api/workspace/rename",
            "/api/workspace/delete", "/api/shutdown", "/api/auth/logout",
            "/api/providers/credential", "/api/providers/credential/delete",
        )
        for route in private_posts:
            status, _, body = exchange(httpd, "POST", route, body={})
            assert status == 401, (route, body)
        assert constructed == []
        assert httpd.demo_host is None
        assert legacy_file.read_bytes() == b"preserve legacy data"
        assert legacy_checkpoint.read_bytes() == b"old checkpoint marker"
    finally:
        assert httpd.shutdown_and_release_instance_lock()


def test_register_requires_process_bootstrap_csrf(tmp_path):
    httpd = DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=tmp_path)
    httpd.timeout = 2
    try:
        status, _, body = exchange(httpd, "POST", "/api/auth/register", body={
            "display_name": "No CSRF", "password": "test-password-strong",
            "operation_id": "no-csrf",
        }, headers={"X-Mainspace-Bootstrap-CSRF": "wrong"})
        assert status == 403
        assert json.loads(body)["error"] == "bootstrap_csrf_rejected"
        assert httpd.account_owner.initialized() is False
    finally:
        assert httpd.shutdown_and_release_instance_lock()



def test_login_cookie_is_httponly_and_session_token_is_not_in_json(server):
    httpd, _host = server
    status, headers, body = exchange(httpd, "GET", "/api/session")
    assert status == 200
    cookie = headers.get("Set-Cookie", "")
    # The browser receives the token only through the HttpOnly cookie, never JSON.
    assert "HttpOnly" in httpd.test_set_cookie or "HttpOnly" in cookie
    token = httpd.test_cookie.split("=", 1)[1]
    assert token not in body.decode("utf-8")
    assert "csrf_token" in json.loads(body)



def test_logout_revokes_all_active_browser_sessions(server):
    httpd, _host = server
    first_cookie = httpd.test_cookie
    first_csrf = httpd.test_csrf
    status, _, bootstrap = exchange(httpd, "GET", "/api/bootstrap")
    assert status == 200
    second_bootstrap_csrf = json.loads(bootstrap)["bootstrap_csrf_token"]
    status, headers, body = exchange(httpd, "POST", "/api/auth/login", body={
        "password": "test-password-strong",
    }, headers={"X-Mainspace-Bootstrap-CSRF": second_bootstrap_csrf, "Cookie": ""})
    assert status == 200
    second_cookie = headers["Set-Cookie"].split(";", 1)[0]
    status, _, body = exchange(httpd, "POST", "/api/auth/logout", body={}, headers={
        "Cookie": first_cookie, "X-Mainspace-CSRF": first_csrf,
    })
    assert status == 200
    status, _, body = exchange(httpd, "GET", "/api/status", headers={"Cookie": second_cookie})
    assert status == 401
    assert httpd.auth_sessions.active_count() == 0


def test_invalid_or_missing_cookie_cannot_close_another_live_session_host(server):
    httpd, host = server
    status, _, _ = exchange(httpd, "GET", "/api/status", headers={"Cookie": ""})
    assert status == 401
    assert host.closed is False
    assert httpd.demo_host is host
    status, _, body = exchange(httpd, "GET", "/api/status")
    assert status == 200, body


def test_logout_closes_profile_host_revokes_session_and_clears_cookie(server):
    httpd, host = server
    status, headers, body = exchange(httpd, "POST", "/api/auth/logout", body={})
    assert status == 200
    assert json.loads(body)["logged_out"] is True
    assert host.closed is True
    assert "Max-Age=0" in headers["Set-Cookie"]
    status, _, body = exchange(httpd, "GET", "/api/status")
    assert status == 401


def test_status_redacts_raw_application_error_and_host_paths(server):
    httpd, _ = server
    status, _, body = exchange(httpd, "GET", "/api/status")
    payload = json.loads(body)
    assert status == 200
    assert payload["runtime_state"] == "READY"
    assert "SECRET_PATH_SHOULD_NOT_LEAK" not in body.decode()
    assert "workspace" not in payload


def test_get_catalog_workspace_and_readonly_diagnostics(server):
    httpd, _ = server
    for route in ("/api/apps", "/api/workspace", "/api/doctor", "/api/metrics", "/api/events", "/api/why"):
        status, _, body = exchange(httpd, "GET", route)
        assert status == 200, (route, body)
        assert json.loads(body)["ok"] is True


def test_post_requires_exact_host_origin_and_csrf(server):
    httpd, _ = server
    status, _, body = exchange(httpd, "POST", "/api/shutdown", body={"confirm": True},
                               headers={"X-Mainspace-CSRF": ""})
    assert status == 403
    assert json.loads(body)["error"] == "origin_or_csrf_rejected"

    status, _, _ = exchange(httpd, "POST", "/api/shutdown", body={"confirm": True},
                            headers={"Origin": "http://evil.example"})
    assert status == 403

    status, _, _ = exchange(httpd, "POST", "/api/shutdown", body={"confirm": True},
                            headers={"Host": "evil.example"})
    assert status == 400


def test_post_requires_content_type_and_content_length(server):
    httpd, _ = server
    status, _, body = exchange(httpd, "POST", "/api/shutdown", body={"confirm": True},
                               headers={"Content-Type": "text/plain"})
    assert status == 400
    assert json.loads(body)["error"] == "invalid_json_request"

    raw = (
        f"POST /api/shutdown HTTP/1.0\r\nHost: {httpd.expected_host}\r\n"
        f"Origin: {httpd.expected_origin}\r\nX-Mainspace-CSRF: {httpd.test_csrf}\r\n"
        "Content-Type: application/json\r\nConnection: close\r\n\r\n{}"
    ).encode()
    response = raw_exchange(httpd, raw)
    assert b"400 Bad Request" in response
    assert b"invalid_json_request" in response


def test_post_rejects_oversized_body_before_reading(server):
    httpd, _ = server
    raw = (
        f"POST /api/shutdown HTTP/1.0\r\nHost: {httpd.expected_host}\r\n"
        f"Origin: {httpd.expected_origin}\r\nX-Mainspace-CSRF: {httpd.test_csrf}\r\n"
        "Content-Type: application/json\r\n"
        f"Content-Length: {MAX_REQUEST_BODY_BYTES + 1}\r\nConnection: close\r\n\r\n"
    ).encode()
    response = raw_exchange(httpd, raw)
    assert b"413 Request Entity Too Large" in response
    assert b"request_body_too_large" in response


def test_post_rejects_noncanonical_content_type_and_absolute_request_target(server):
    httpd, _ = server
    status, _, body = exchange(
        httpd, "POST", "/api/shutdown", body={"confirm": True},
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    assert status == 400
    assert json.loads(body)["error"] == "invalid_json_request"

    status, _, body = exchange(
        httpd, "GET", "http://evil.example/api/status",
        headers={"Host": httpd.expected_host},
    )
    assert status == 400
    assert json.loads(body)["error"] == "invalid_request_target"


def test_post_rejects_transfer_encoding_and_invalid_json(server):
    httpd, _ = server
    status, _, body = exchange(
        httpd, "POST", "/api/shutdown", body={"confirm": True},
        headers={"Transfer-Encoding": "chunked"},
    )
    assert status == 400
    assert json.loads(body)["error"] == "invalid_json_request"

    raw_body = b'{"confirm":'
    raw = (
        f"POST /api/shutdown HTTP/1.0\r\nHost: {httpd.expected_host}\r\n"
        f"Origin: {httpd.expected_origin}\r\nX-Mainspace-CSRF: {httpd.test_csrf}\r\n"
        "Content-Type: application/json\r\n"
        f"Content-Length: {len(raw_body)}\r\nConnection: close\r\n\r\n"
    ).encode() + raw_body
    response = raw_exchange(httpd, raw)
    assert b"400 Bad Request" in response
    assert b"invalid_json_request" in response


def test_get_rejects_wrong_host_and_query_parameters(server):
    httpd, _ = server
    status, _, body = exchange(httpd, "GET", "/api/status", headers={"Host": "evil.example"})
    assert status == 400 and json.loads(body)["error"] == "invalid_host"
    status, _, body = exchange(httpd, "GET", "/api/status?debug=1")
    assert status == 400 and json.loads(body)["error"] == "query_parameters_not_supported"


def test_post_rejects_malformed_duplicate_and_unknown_fields(server):
    httpd, _ = server
    raw = (
        f"POST /api/shutdown HTTP/1.0\r\nHost: {httpd.expected_host}\r\n"
        f"Origin: {httpd.expected_origin}\r\nX-Mainspace-CSRF: {httpd.test_csrf}\r\n"
        "Content-Type: application/json\r\nContent-Length: 27\r\nConnection: close\r\n\r\n"
        '{"confirm":true,"confirm":false}'
    ).encode()
    response = raw_exchange(httpd, raw)
    assert b"400 Bad Request" in response

    status, _, body = exchange(httpd, "POST", "/api/shutdown",
                               body={"confirm": True, "extra": "no"})
    assert status == 400
    assert json.loads(body)["error"] == "invalid_request"


def test_workspace_crud_routes_are_bounded_and_relative(server):
    httpd, _ = server
    def post(route, body):
        status, _, raw = exchange(httpd, "POST", route, body=body)
        return status, json.loads(raw)

    assert post("/api/workspace/create-directory", {"components": ["docs"]})[0] == 201
    assert post("/api/workspace/create-file", {"components": ["docs", "note.txt"]})[0] == 201
    payload = base64.b64encode("Mainspace 本機文件".encode()).decode()
    assert post("/api/workspace/write", {
        "components": ["docs", "note.txt"], "data_base64": payload
    })[0] == 200
    status, data = post("/api/workspace/read", {"components": ["docs", "note.txt"]})
    assert status == 200
    assert base64.b64decode(data["data_base64"]).decode() == "Mainspace 本機文件"
    status, data = post("/api/workspace/list", {"components": ["docs"]})
    assert status == 200 and data["entries"][0]["name"] == "note.txt"
    assert post("/api/workspace/rename", {
        "source_components": ["docs", "note.txt"],
        "target_components": ["docs", "renamed.txt"],
    })[0] == 200
    assert post("/api/workspace/delete", {"components": ["docs", "renamed.txt"]})[0] == 200
    assert post("/api/workspace/delete", {"components": ["docs"]})[0] == 200


def test_workspace_path_traversal_and_unknown_shell_routes_fail_closed(server):
    httpd, _ = server
    status, _, body = exchange(httpd, "POST", "/api/workspace/read",
                               body={"components": ["..", "outside"]})
    assert status == 400
    assert json.loads(body)["error"] == "invalid_request"
    status, _, body = exchange(httpd, "POST", "/api/shell",
                               body={"command": "id"})
    assert status == 404
    assert json.loads(body)["error"] == "route_not_found"


def test_app_routes_use_host_and_fixed_fields(server):
    httpd, host = server
    status, _, body = exchange(httpd, "POST", "/api/apps/start",
                               body={"application_id": "app.test", "version": "1"})
    assert status == 200 and json.loads(body)["instance_id"] == "instance-test"
    assert host.launched == [("app.test", "1")]

    status, _, body = exchange(httpd, "POST", "/api/apps/invoke",
                               body={"instance_id": "instance-test", "operation": "calculate",
                                     "payload": {"a": 2}})
    assert status == 200 and json.loads(body)["result"]["accepted"]
    assert host.invoked == [("instance-test", "calculate", {"a": 2})]

    status, _, _ = exchange(httpd, "POST", "/api/apps/stop",
                            body={"instance_id": "instance-test"})
    assert status == 200 and host.stopped == ["instance-test"]


def test_shutdown_route_only_requests_server_loop_exit(server):
    httpd, host = server
    status, _, body = exchange(httpd, "POST", "/api/shutdown", body={"confirm": True})
    assert status == 202
    assert json.loads(body)["shutdown"] == "accepted"
    assert httpd.shutdown_requested
    assert not host.closed


def test_unknown_routes_and_methods_return_json_not_default_html(server):
    httpd, _ = server
    status, headers, body = exchange(httpd, "GET", "/api/does-not-exist")
    assert status == 404
    assert headers["Content-Type"].startswith("application/json")
    assert json.loads(body)["error"] == "route_not_found"

    status, headers, body = exchange(httpd, "PUT", "/api/status")
    assert status == 501
    assert headers["Content-Type"].startswith("application/json")
    assert json.loads(body)["error"] == "http_error"



@pytest.fixture
def checkpoint_server(tmp_path):
    hosts = []
    def factory(snapshot):
        workspace_root = tmp_path / "profiles" / snapshot.profile.profile_id / str(snapshot.profile.generation) / "workspace"
        workspace_root.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        host = FakeHost(workspace_root)
        host.profile_id = snapshot.profile.profile_id
        host.profile_generation = snapshot.profile.generation
        hosts.append(host)
        return host
    httpd = DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=tmp_path, host_factory=factory)
    httpd.timeout = 2
    _authenticated_server(httpd)
    manager = httpd.checkpoint_manager
    yield httpd, hosts[0], manager
    assert httpd.shutdown_and_release_instance_lock()


def test_checkpoint_status_manual_save_and_interval_configuration(checkpoint_server):
    httpd, _host, manager = checkpoint_server
    profile = httpd.account_owner.verify_password("test-password-strong").profile
    expected_root = (httpd.state_root / "profiles" / profile.profile_id
                     / str(profile.generation) / "checkpoints")
    assert manager.store.root == expected_root
    assert not (httpd.state_root / "checkpoints").exists()
    status, _, body = exchange(httpd, "GET", "/api/checkpoint")
    assert status == 200
    assert json.loads(body)["checkpoint"]["generation"] == 1

    status, _, body = exchange(httpd, "POST", "/api/checkpoint/save", body={})
    assert status == 200
    assert json.loads(body)["checkpoint"]["generation"] == 2

    status, _, body = exchange(httpd, "POST", "/api/checkpoint/configure", body={
        "enabled": False, "interval_minutes": 45,
    })
    assert status == 200
    assert manager.enabled is False
    assert manager.interval_minutes == 45

    status, _, body = exchange(httpd, "GET", "/api/status")
    payload = json.loads(body)
    assert payload["checkpoint"]["enabled"] is False
    assert payload["checkpoint"]["interval_minutes"] == 45
    assert "not power-loss durable" in payload["checkpoint"]["guarantee"]


def test_successful_important_workspace_commit_publishes_checkpoint_immediately(checkpoint_server):
    httpd, host, manager = checkpoint_server
    before = manager.generation
    status, _, body = exchange(httpd, "POST", "/api/workspace/write", body={
        "components": ["important.txt"],
        "data_base64": base64.b64encode(b"saved immediately").decode("ascii"),
    })
    assert status == 200
    assert host.workspace_owner.read_file(
        __import__("runtime.demo_contracts", fromlist=["DemoWorkspacePath"]).DemoWorkspacePath(
            host.workspace_ref, ("important.txt",)
        )
    ) == b"saved immediately"
    assert manager.generation == before + 1
    assert manager.pending is False


def test_checkpoint_configuration_rejects_invalid_interval(checkpoint_server):
    httpd, _host, manager = checkpoint_server
    status, _, body = exchange(httpd, "POST", "/api/checkpoint/configure", body={
        "enabled": True, "interval_minutes": 61,
    })
    assert status == 400
    assert manager.interval_minutes == 30



def test_successful_mutating_graph_app_invocation_publishes_checkpoint(checkpoint_server):
    httpd, _host, manager = checkpoint_server
    before = manager.generation
    status, _, body = exchange(httpd, "POST", "/api/apps/invoke", body={
        "instance_id": "instance-test", "operation": "document.save",
        "payload": {"components": ["draft.txt"], "text": "saved"},
    })
    assert status == 200
    assert json.loads(body)["result"]["accepted"] is True
    assert manager.generation == before + 1

def test_new_server_instance_restarts_locked_with_account_preserved(tmp_path):
    hosts = []
    def factory(snapshot):
        workspace = tmp_path / "profiles" / snapshot.profile.profile_id / str(snapshot.profile.generation) / "workspace"
        workspace.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        host = FakeHost(workspace)
        host.profile_id = snapshot.profile.profile_id
        host.profile_generation = snapshot.profile.generation
        hosts.append(host)
        return host
    first = DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=tmp_path, host_factory=factory)
    first.timeout = 2
    _authenticated_server(first)
    # A new instance for the same root may start only after the first
    # server's unified shutdown completes (listener, Host, sessions, lock).
    with pytest.raises(DemoInstanceLockError):
        DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=tmp_path, host_factory=factory)
    assert first.shutdown_and_release_instance_lock()
    second = DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=tmp_path)
    second.timeout = 2
    try:
        status, _, body = exchange(second, "GET", "/api/bootstrap")
        assert status == 200 and json.loads(body)["account_initialized"] is True
        status, _, body = exchange(second, "GET", "/api/status")
        assert status == 401 and second.demo_host is None
    finally:
        assert second.shutdown_and_release_instance_lock()


def test_onboarding_and_settings_ui_contract_is_present_and_non_persistent():
    html = (Path(__file__).resolve().parents[1] / "ui" / "index.html").read_text(encoding="utf-8")
    for marker in (
        'id="auth-panel"', 'id="register-form"', 'id="login-form"',
        'id="app-shell"', 'id="settings-panel"', 'id="provider-key"',
        'type="password"', '/api/bootstrap', '/api/auth/register',
        '/api/auth/login', '/api/auth/logout', '/api/providers/credential',
        '/api/providers/credential/delete', 'live_roundtrip_verified',
        'id="consent-summary"', 'id="lang-toggle-btn"',
    ):
        assert marker in html
    lowered = html.lower()
    # localStorage may hold only the language preference and capsule layout
    # positions — never tokens, passwords, keys or other credentials.
    storage_keys = set(re.findall(r'localStorage\.(?:getItem|setItem)\("([^"]+)"', html))
    assert storage_keys <= {"mainspace-lang", "mainspace-canvas-layout-v1", "mainspace-ui-profile"}
    # No placeholder/notice-only UI remains in the shipped page.
    assert "尚未實作" not in html
    assert "sessionstorage" not in lowered
    assert "indexeddb" not in lowered
    assert "document.cookie" not in lowered


def test_provider_key_ui_is_write_only_and_gated_by_verified_vault():
    html = (Path(__file__).resolve().parents[1] / "ui" / "index.html").read_text(encoding="utf-8")
    assert 'id="provider-key" type="password"' in html
    assert 'autocomplete="new-password"' in html
    # Enablement is driven by the server-reported verified round-trip flag,
    # never by a hardcoded always-disabled constant.
    assert "live_roundtrip_verified" in html
    assert "const liveVaultAccepted = false;" not in html
    assert 'input.value = "";' in html
    assert "api_key: apiKey" in html
    assert "GET /api/providers" not in html
    for marker in (
        'id="consent-purpose"', 'id="consent-grant"', 'id="consent-list"',
        'id="provider-prompt"', 'id="provider-invoke"', 'id="provider-invoke-result"',
        '/api/providers/consents', '/api/providers/invoke',
        'id="provider-write-path"', 'id="provider-write-confirm"',
        '/api/providers/write-proposal',
        'id="lang-select"', 'id="ui-profile-select"', 'id="system-rail"', 'id="workspace-canvas"',
        'id="conversation-dock"', 'id="start-folder"', 'class="skip-link"',
        'mainspace-canvas-layout-v1', 'initSpatialShell',
    ):
        assert marker in html
    # Live transport copy: consent+credential gated, still no auto write-back.
    assert "不會自動寫入工作區" in html
    assert "本版未設定 live provider transport" not in html


# ---------------------------------------------------------------------------
# W7.10-D6.5.1 recovery HTTP route / failure-injection matrix
# (records/W7_10_D6_5_1_RECOVERY_OWNER_IMPLEMENTATION_PROGRESS_2026-12-09.md)
# ---------------------------------------------------------------------------

def _refresh_bootstrap(httpd):
    status, _, body = exchange(httpd, "GET", "/api/bootstrap")
    assert status == 200
    httpd.test_bootstrap_csrf = json.loads(body)["bootstrap_csrf_token"]
    return httpd.test_bootstrap_csrf


def _enroll_recovery(httpd, password="test-password-strong"):
    status, _, body = exchange(httpd, "POST", "/api/auth/recovery/enroll",
                               body={"current_password": password})
    assert status == 200, body
    payload = json.loads(body)
    assert payload["recovery_code"].startswith("MSR1-")
    return payload["recovery_code"]


def _reset_recovery(httpd, code, new_password="recovered-password-strong", **kwargs):
    return exchange(httpd, "POST", "/api/auth/recovery/reset",
                    body={"recovery_code": code, "new_password": new_password}, **kwargs)


def test_recovery_status_gate_and_enrollment_authorization(server):
    httpd, host = server
    # Unauthenticated status must not disclose recovery state.
    status, _, body = exchange(httpd, "GET", "/api/auth/recovery/status",
                               headers={"Cookie": ""})
    assert status == 401
    assert b"enabled" not in body
    assert not host.closed
    # Authenticated status before enrollment: disabled, generation 0 shape.
    status, _, body = exchange(httpd, "GET", "/api/auth/recovery/status")
    assert status == 200
    before = json.loads(body)
    assert before["enabled"] is False
    # Enrollment without a session is refused and changes nothing.
    status, _, body = exchange(httpd, "POST", "/api/auth/recovery/enroll",
                               body={"current_password": "test-password-strong"},
                               headers={"Cookie": ""})
    assert status == 401
    # Enrollment with a bad session CSRF is refused and changes nothing.
    status, _, body = exchange(httpd, "POST", "/api/auth/recovery/enroll",
                               body={"current_password": "test-password-strong"},
                               headers={"X-Mainspace-CSRF": "wrong"})
    assert status == 403
    # Enrollment with the wrong current password is refused.
    status, _, body = exchange(httpd, "POST", "/api/auth/recovery/enroll",
                               body={"current_password": "not-the-password-strong"})
    assert status == 401
    status, _, body = exchange(httpd, "GET", "/api/auth/recovery/status")
    assert json.loads(body)["generation"] == before["generation"]
    # Successful enrollment returns the one-time code exactly here.
    code = _enroll_recovery(httpd)
    status, _, body = exchange(httpd, "GET", "/api/auth/recovery/status")
    after = json.loads(body)
    assert after["enabled"] is True
    assert after["generation"] == before["generation"] + 1
    assert code.encode() not in body


def test_recovery_enrollment_rotation_invalidates_previous_code(server):
    httpd, host = server
    first_code = _enroll_recovery(httpd)
    second_code = _enroll_recovery(httpd)
    assert first_code != second_code
    generation = httpd.account_owner.recovery_status()["generation"]
    assert generation >= 2
    # The rotated-out code no longer works and causes no Host teardown.
    _refresh_bootstrap(httpd)
    status, _, body = _reset_recovery(httpd, first_code)
    assert status == 401
    assert json.loads(body)["error"] == "authentication_failed"
    assert not host.closed
    assert httpd.demo_host is host
    # The current code works (full lifecycle asserted in the reset test).
    status, _, body = _reset_recovery(httpd, second_code)
    assert status == 200, body


def test_recovery_reset_success_single_use_and_session_revocation(server):
    httpd, host = server
    # While this server owns the installation, no second server may start
    # against the same root (recovery/session guarantees are single-owner).
    with pytest.raises(DemoInstanceLockError):
        DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=httpd.state_root)
    code = _enroll_recovery(httpd)
    old_cookie = httpd.test_cookie
    old_generation = httpd.account_owner.verify_password(
        "test-password-strong").account.generation
    # Wrong bootstrap CSRF: refused before any account/Host effect.
    status, _, body = _reset_recovery(
        httpd, code, headers={"X-Mainspace-Bootstrap-CSRF": "wrong"})
    assert status == 403
    assert json.loads(body)["error"] == "bootstrap_csrf_rejected"
    assert not host.closed
    assert httpd.account_owner.verify_password(
        "test-password-strong").account.generation == old_generation
    # Malformed code: generic failure, no mutation, no Host teardown.
    _refresh_bootstrap(httpd)
    status, _, body = _reset_recovery(httpd, "not-a-recovery-code")
    assert status == 401
    assert json.loads(body)["error"] == "authentication_failed"
    assert not host.closed
    # Valid reset: 200, cookie cleared, Host closed first, sessions revoked.
    _refresh_bootstrap(httpd)
    status, headers, body = _reset_recovery(httpd, code)
    assert status == 200, body
    assert json.loads(body)["recovery_completed"] is True
    assert "Max-Age=0" in headers["Set-Cookie"]
    assert host.closed is True
    assert httpd.demo_host is None
    assert httpd.auth_sessions.active_count() == 0
    assert httpd.account_owner.recovery_status()["enabled"] is False
    assert httpd.account_owner.verify_password(
        "recovered-password-strong").account.generation == old_generation + 1
    # The pre-reset cookie no longer authenticates.
    status, _, body = exchange(httpd, "GET", "/api/status",
                               headers={"Cookie": old_cookie})
    assert status == 401
    # Single use: replaying the consumed code fails generically.
    _refresh_bootstrap(httpd)
    status, _, body = _reset_recovery(httpd, code, "another-password-strong")
    assert status == 401
    # Old password rejected, new password logs in and activates a fresh Host.
    _refresh_bootstrap(httpd)
    status, _, _ = exchange(httpd, "POST", "/api/auth/login",
                            body={"password": "test-password-strong"},
                            headers={"Cookie": ""})
    assert status == 401
    _refresh_bootstrap(httpd)
    status, headers, body = exchange(httpd, "POST", "/api/auth/login",
                                     body={"password": "recovered-password-strong"},
                                     headers={"Cookie": ""})
    assert status == 200, body
    httpd.test_cookie = headers["Set-Cookie"].split(";", 1)[0]
    httpd.test_csrf = json.loads(body)["csrf_token"]
    status, _, body = exchange(httpd, "GET", "/api/status")
    assert status == 200, body


def test_recovery_reset_host_checkpoint_failure_blocks_commit(server):
    httpd, host = server
    code = _enroll_recovery(httpd)
    generation = httpd.account_owner.verify_password(
        "test-password-strong").account.generation

    def failing_save(reason="manual"):
        raise RuntimeError("injected checkpoint failure")

    httpd.checkpoint_manager.save_now = failing_save
    try:
        _refresh_bootstrap(httpd)
        status, _, body = _reset_recovery(httpd, code)
        assert status == 503
        assert json.loads(body)["error"] == "host_cleanup_failed"
        # No commit: password and recovery verifier are unchanged.
        assert httpd.account_owner.verify_password(
            "test-password-strong").account.generation == generation
        assert httpd.account_owner.recovery_status()["enabled"] is True
        assert httpd.host_cleanup_failed is True
    finally:
        del httpd.checkpoint_manager.save_now
    # With checkpointing repaired, the same code completes exactly once.
    status, _, body = _reset_recovery(httpd, code)
    assert status == 200, body
    assert httpd.account_owner.verify_password(
        "recovered-password-strong").account.generation == generation + 1


@pytest.mark.parametrize("injected,status_code,error", [
    (LocalIdentityStoreError("injected store failure"), 503, "account_reset_not_completed"),
    (LocalIdentityCommitUncertainError("injected uncertain commit"), 503, "account_update_outcome_uncertain"),
    (LocalIdentityConflictError("injected stale plan"), 409, "account_state_changed"),
])
def test_recovery_reset_commit_failure_after_teardown_revokes_sessions(
        server, injected, status_code, error):
    httpd, host = server
    code = _enroll_recovery(httpd)
    old_cookie = httpd.test_cookie

    def failing_commit(plan):
        raise injected

    httpd.account_owner.commit_recovery_reset = failing_commit
    try:
        _refresh_bootstrap(httpd)
        status, headers, body = _reset_recovery(httpd, code)
        assert status == status_code, body
        assert json.loads(body)["error"] == error
        # Host teardown already happened, so every prior session is gone
        # and the browser cookie is cleared regardless of commit outcome.
        assert host.closed is True
        assert httpd.auth_sessions.active_count() == 0
        assert "Max-Age=0" in headers["Set-Cookie"]
        status, _, _ = exchange(httpd, "GET", "/api/status",
                                headers={"Cookie": old_cookie})
        assert status == 401
    finally:
        del httpd.account_owner.commit_recovery_reset
    # The injected failure did not consume the code or change the password:
    # recovery remains enabled and the old password still verifies. (For the
    # uncertain-commit injection the fake raises before any publication, so
    # this asserts the route contract, not durable-commit reconciliation,
    # which is covered at owner level in tests/test_local_identity.py.)
    assert httpd.account_owner.recovery_status()["enabled"] is True
    httpd.account_owner.verify_password("test-password-strong")


def test_recovery_private_gate_fails_closed_while_host_cleanup_failed(server):
    httpd, _host = server
    code = _enroll_recovery(httpd)
    generation = httpd.account_owner.recovery_status()["generation"]
    httpd.host_cleanup_failed = True
    try:
        status, _, body = exchange(httpd, "GET", "/api/auth/recovery/status")
        assert status == 503
        assert json.loads(body)["error"] == "host_cleanup_failed"
        status, _, body = exchange(httpd, "POST", "/api/auth/recovery/enroll",
                                   body={"current_password": "test-password-strong"})
        assert status == 503
    finally:
        httpd.host_cleanup_failed = False
    # No private operation ran while latched; normal service resumes after.
    assert httpd.account_owner.recovery_status()["generation"] == generation
    status, _, body = exchange(httpd, "GET", "/api/auth/recovery/status")
    assert status == 200
    assert json.loads(body)["generation"] == generation
    assert code  # enrollment from before the latch is still the live code


# ---------------------------------------------------------------------------
# W7.10-D6.5.1 installation instance lock + shutdown coordinator
# (docs/D6_5_1_INSTALLATION_INSTANCE_LOCK_DECISION.md sections 5, 8-10)
# ---------------------------------------------------------------------------

def _standalone_server(tmp_path, factory=None, root_name="state"):
    return DemoHTTPServer(("127.0.0.1", 0), Handler,
                          state_root=tmp_path / root_name,
                          host_factory=factory)


def test_second_server_same_root_rejected_other_root_allowed(tmp_path):
    first = _standalone_server(tmp_path)
    other = _standalone_server(tmp_path, root_name="other")
    try:
        assert first.lock_acquired and other.lock_acquired
        assert (first.state_root / ".mainspace-instance.lock").is_file()
        with pytest.raises(DemoInstanceLockError):
            _standalone_server(tmp_path)
        # The rejected attempt did not disturb the running owner.
        assert first.lock_acquired
        status, _, body = exchange(first, "GET", "/api/bootstrap")
        assert status == 200
    finally:
        assert other.shutdown_and_release_instance_lock()
    try:
        assert first.shutdown_and_release_instance_lock()
        # Clean shutdown is idempotent and frees the root for a new owner.
        assert first.shutdown_and_release_instance_lock()
        assert first.shutdown_complete and not first.lock_acquired
        restarted = _standalone_server(tmp_path)
        try:
            assert restarted.lock_acquired
        finally:
            assert restarted.shutdown_and_release_instance_lock()
    finally:
        if first.lock_acquired:
            first.shutdown_and_release_instance_lock()


def test_direct_server_close_does_not_release_instance_lock(tmp_path):
    httpd = _standalone_server(tmp_path)
    httpd.server_close()
    assert httpd.listener_closed
    assert httpd.lock_acquired
    assert not httpd.shutdown_complete
    with pytest.raises(DemoInstanceLockError):
        _standalone_server(tmp_path)
    assert httpd.shutdown_and_release_instance_lock()
    assert httpd.shutdown_complete and not httpd.lock_acquired
    restarted = _standalone_server(tmp_path)
    assert restarted.shutdown_and_release_instance_lock()


def test_symlink_and_relative_alias_of_same_root_are_rejected(tmp_path, monkeypatch):
    real = tmp_path / "real"
    real.mkdir(mode=0o700)
    alias = tmp_path / "alias"
    try:
        alias.symlink_to(real, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation unsupported on this platform")
    httpd = DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=alias)
    try:
        assert httpd.state_root == real.resolve()
        with pytest.raises(DemoInstanceLockError):
            DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=real)
        monkeypatch.chdir(tmp_path)
        with pytest.raises(DemoInstanceLockError):
            DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=Path("real"))
    finally:
        assert httpd.shutdown_and_release_instance_lock()


def test_cross_process_lock_excludes_then_crash_releases(tmp_path):
    root = tmp_path / "state"
    repo_root = Path(__file__).resolve().parents[1]
    child_code = (
        "import sys, time\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from ui.server import DemoHTTPServer, Handler\n"
        "DemoHTTPServer(('127.0.0.1', 0), Handler, state_root=sys.argv[2])\n"
        "print('READY', flush=True)\n"
        "time.sleep(60)\n"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", child_code, str(repo_root), str(root)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        ready = proc.stdout.readline().strip()
        assert ready == "READY", "child server did not acquire the instance lock"
        with pytest.raises(DemoInstanceLockError):
            DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=root)
    finally:
        proc.kill()
        proc.wait(timeout=5)
    # Crash/kill: the OS reclaims the advisory lock; the lock file remains.
    assert (root / ".mainspace-instance.lock").is_file()
    httpd = DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=root)
    assert httpd.lock_acquired
    assert httpd.shutdown_and_release_instance_lock()


def test_constructor_bind_failure_rolls_back_lock(tmp_path):
    root = tmp_path / "state"
    blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    blocker.bind(("127.0.0.1", 0))
    blocker.listen(1)
    try:
        with pytest.raises(OSError):
            DemoHTTPServer(("127.0.0.1", blocker.getsockname()[1]), Handler,
                           state_root=root)
    finally:
        blocker.close()
    httpd = DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=root)
    assert httpd.lock_acquired
    assert httpd.shutdown_and_release_instance_lock()


def test_constructor_owner_failure_rolls_back_lock(tmp_path):
    root = tmp_path / "state"
    original = ui_server.LocalAccountOwner

    def exploding_owner(*args, **kwargs):
        raise RuntimeError("injected owner construction failure")

    ui_server.LocalAccountOwner = exploding_owner
    try:
        with pytest.raises(RuntimeError, match="injected owner"):
            DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=root)
    finally:
        ui_server.LocalAccountOwner = original
    httpd = DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=root)
    assert httpd.lock_acquired
    assert httpd.shutdown_and_release_instance_lock()


def _authenticated_standalone(tmp_path, factory):
    httpd = DemoHTTPServer(("127.0.0.1", 0), Handler,
                           state_root=tmp_path / "state", host_factory=factory)
    httpd.timeout = 2
    _authenticated_server(httpd)
    return httpd


def _fake_factory(tmp_path, hosts, **host_attrs):
    def factory(snapshot):
        workspace_root = (tmp_path / "state" / "profiles" / snapshot.profile.profile_id
                          / str(snapshot.profile.generation) / "workspace")
        workspace_root.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        host = FakeHost(workspace_root)
        for key, value in host_attrs.items():
            setattr(host, key, value)
        host.profile_id = snapshot.profile.profile_id
        host.profile_generation = snapshot.profile.generation
        hosts.append(host)
        return host
    return factory


def test_host_close_exception_retains_lock_until_clean_retry(tmp_path):
    hosts = []
    httpd = _authenticated_standalone(tmp_path, _fake_factory(tmp_path, hosts))
    hosts[0].close_error = RuntimeError("injected host close failure")
    assert httpd.shutdown_and_release_instance_lock() is False
    assert httpd.shutdown_failed
    assert httpd.host_cleanup_failed is True
    assert httpd.lock_acquired
    assert not httpd.shutdown_complete
    with pytest.raises(DemoInstanceLockError):
        DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=tmp_path / "state")
    # Clearing the injection lets a repeated coordinator call finish cleanly
    # (FakeHost/real DemoHost close are safe to retry: FAILED-state close
    # returns the stored unclean result without repeating teardown).
    hosts[0].close_error = None
    assert httpd.shutdown_and_release_instance_lock() is True
    assert httpd.shutdown_complete and not httpd.lock_acquired


def test_unclean_host_close_result_retains_lock(tmp_path):
    hosts = []
    httpd = _authenticated_standalone(tmp_path, _fake_factory(tmp_path, hosts))
    hosts[0].close_clean = False
    assert httpd.shutdown_and_release_instance_lock() is False
    assert httpd.host_cleanup_failed is True
    assert httpd.lock_acquired
    # An unclean close result is latched: even a repeated coordinator call
    # must not release ownership (the real DemoHost keeps returning its
    # stored FAILED result). Ownership is retained until process exit; this
    # test's tmp_path is unique, so the retained claim cannot affect others.
    assert httpd.shutdown_and_release_instance_lock() is False
    assert httpd.lock_acquired
    with pytest.raises(DemoInstanceLockError):
        DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=tmp_path / "state")


def test_listener_close_failure_still_cleans_host_and_sessions(tmp_path):
    hosts = []
    httpd = _authenticated_standalone(tmp_path, _fake_factory(tmp_path, hosts))

    def failing_close():
        raise RuntimeError("injected listener close failure")

    httpd.server_close = failing_close
    try:
        assert httpd.shutdown_and_release_instance_lock() is False
        assert httpd.shutdown_failed
        assert not httpd.listener_closed
        # Independent cleanup still ran despite the listener failure.
        assert hosts[0].closed is True
        assert httpd.auth_sessions.active_count() == 0
        assert httpd.lock_acquired
    finally:
        del httpd.server_close
    assert httpd.shutdown_and_release_instance_lock() is True
    assert httpd.shutdown_complete


def test_session_revocation_failure_retains_lock(tmp_path):
    httpd = _standalone_server(tmp_path)

    def failing_revoke():
        raise RuntimeError("injected session revocation failure")

    httpd.auth_sessions.revoke_all = failing_revoke
    try:
        assert httpd.shutdown_and_release_instance_lock() is False
        assert httpd.lock_acquired
        with pytest.raises(DemoInstanceLockError):
            _standalone_server(tmp_path)
    finally:
        del httpd.auth_sessions.revoke_all
    assert httpd.shutdown_and_release_instance_lock() is True


def _startup_failure_server(tmp_path, monkeypatch, *, close_error):
    hosts = []
    httpd = DemoHTTPServer(
        ("127.0.0.1", 0), Handler, state_root=tmp_path / "state",
        host_factory=_fake_factory(tmp_path, hosts, close_error=close_error),
    )
    httpd.timeout = 2

    def exploding_manager(host, root):
        raise RuntimeError("injected checkpoint manager failure")

    monkeypatch.setattr(ui_server, "DemoCheckpointManager", exploding_manager)
    status, _, body = exchange(httpd, "GET", "/api/bootstrap")
    assert status == 200
    httpd.test_bootstrap_csrf = json.loads(body)["bootstrap_csrf_token"]
    status, _, body = exchange(httpd, "POST", "/api/auth/register", body={
        "display_name": "Startup Failure", "password": "test-password-strong",
        "operation_id": "startup-failure-1",
    })
    assert status == 201
    status, _, body = exchange(httpd, "GET", "/api/bootstrap")
    httpd.test_bootstrap_csrf = json.loads(body)["bootstrap_csrf_token"]
    status, _, body = exchange(httpd, "POST", "/api/auth/login",
                               body={"password": "test-password-strong"})
    assert status == 500, body
    return httpd, hosts


def test_startup_host_cleanup_failure_before_publication_retains_lock(
        tmp_path, monkeypatch):
    httpd, hosts = _startup_failure_server(
        tmp_path, monkeypatch, close_error=RuntimeError("injected startup cleanup failure"))
    # Host was started and cleanup attempted before publication; the latch
    # is set while demo_host remains None.
    assert hosts and hosts[0].close_calls >= 1
    assert httpd.demo_host is None
    assert httpd.host_cleanup_failed is True
    assert httpd.shutdown_and_release_instance_lock() is False
    assert httpd.lock_acquired
    # Repeated shutdown must not convert the latched failure into success.
    assert httpd.shutdown_and_release_instance_lock() is False
    with pytest.raises(DemoInstanceLockError):
        DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=tmp_path / "state")
    # Intentionally retained: ownership is held until process exit (this
    # test's tmp_path is unique, and the OS reclaims the flock at exit).


def test_startup_host_cleanup_success_before_publication_allows_release(
        tmp_path, monkeypatch):
    httpd, hosts = _startup_failure_server(tmp_path, monkeypatch, close_error=None)
    assert hosts and hosts[0].closed is True
    assert httpd.demo_host is None
    assert httpd.host_cleanup_failed is False
    assert httpd.shutdown_and_release_instance_lock() is True
    assert httpd.shutdown_complete and not httpd.lock_acquired


@pytest.mark.parametrize("clean,expected_code", [(True, 0), (False, 1)])
def test_main_finally_uses_shutdown_coordinator(monkeypatch, clean, expected_code):
    calls = []

    class FakeServer:
        def __init__(self, *args, **kwargs):
            self.server_address = ("127.0.0.1", 8765)
            self.shutdown_requested = True
            self.checkpoint_manager = None
            self._ui_package = None
            self.ui_package_status = "traditional:unresolved"
            calls.append("init")

        def handle_request(self):
            raise AssertionError("loop must not run when shutdown is already requested")

        def server_close(self):
            calls.append("server_close")

        def shutdown_and_release_instance_lock(self):
            calls.append("coordinator")
            return clean

    monkeypatch.setattr(ui_server, "DemoHTTPServer", FakeServer)
    assert ui_server.main(["--root", "unused", "--port", "8765"]) == expected_code
    # The old listener -> conditional-Host -> session sequence in main() is
    # gone: coordinator exactly once, no direct server_close() shortcut.
    assert calls == ["init", "coordinator"]


def test_lock_path_directory_fails_closed_then_recovers(tmp_path):
    root = tmp_path / "state"
    (root / ".mainspace-instance.lock").mkdir(parents=True)
    with pytest.raises(DemoInstanceLockError):
        DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=root)
    # Removing the abnormal path lets a later owner acquire normally; the
    # failed attempt must not have leaked a registry claim.
    (root / ".mainspace-instance.lock").rmdir()
    httpd = DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=root)
    assert httpd.lock_acquired
    assert httpd.shutdown_and_release_instance_lock()


def test_unsupported_lock_api_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(ui_server, "fcntl", None)
    monkeypatch.setattr(ui_server, "msvcrt", None)
    with pytest.raises(DemoInstanceLockError):
        DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=tmp_path / "state")


def test_constructor_rollback_release_failure_retains_ownership(tmp_path):
    root = tmp_path / "state"
    original_owner = ui_server.LocalAccountOwner
    original_release = ui_server._DemoInstanceLock.release

    def exploding_owner(*args, **kwargs):
        raise RuntimeError("injected owner construction failure")

    ui_server.LocalAccountOwner = exploding_owner
    ui_server._DemoInstanceLock.release = lambda self: False
    try:
        with pytest.raises(RuntimeError, match="injected owner"):
            DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=root)
    finally:
        ui_server.LocalAccountOwner = original_owner
        ui_server._DemoInstanceLock.release = original_release
    # Rollback could not prove release, so ownership is retained and a new
    # attempt for the same root is still refused (unique tmp_path; the OS
    # reclaims the flock when this test process eventually exits).
    with pytest.raises(DemoInstanceLockError):
        DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=root)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="platform lacks mkfifo")
def test_lock_path_fifo_fails_descriptor_validation(tmp_path):
    root = tmp_path / "state"
    root.mkdir(mode=0o700)
    os.mkfifo(root / ".mainspace-instance.lock")
    with pytest.raises(DemoInstanceLockError):
        DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=root)


@pytest.mark.skipif(not hasattr(os, "O_NOFOLLOW"), reason="platform lacks O_NOFOLLOW")
def test_lock_path_symlink_fails_closed(tmp_path):
    root = tmp_path / "state"
    root.mkdir(mode=0o700)
    target = tmp_path / "elsewhere"
    target.write_bytes(b"not a lock file")
    (root / ".mainspace-instance.lock").symlink_to(target)
    with pytest.raises(DemoInstanceLockError):
        DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=root)


# ---------------------------------------------------------------------------
# W7.10-D6.5.2 legacy workspace import HTTP routes
# ---------------------------------------------------------------------------

def _seed_legacy_workspace(tmp_path):
    legacy = tmp_path / "workspace"
    (legacy / "docs").mkdir(parents=True, mode=0o700)
    (legacy / "docs" / "note.txt").write_bytes(b"legacy note")
    (legacy / "top.txt").write_bytes(b"top level")
    checkpoints = tmp_path / "checkpoints"
    checkpoints.mkdir(mode=0o700)
    (checkpoints / "legacy.marker").write_bytes(b"old checkpoint marker")
    return legacy


def test_legacy_import_preview_gates_and_aggregate_only(server, tmp_path):
    httpd, _host = server
    # Unauthenticated preview is denied and discloses nothing.
    status, _, body = exchange(httpd, "GET", "/api/legacy-import/preview",
                               headers={"Cookie": ""})
    assert status == 401
    assert b"entry_count" not in body
    # Authenticated but no legacy workspace seeded yet: fail closed.
    status, _, body = exchange(httpd, "GET", "/api/legacy-import/preview")
    assert status == 404
    assert json.loads(body)["error"] == "legacy_import_source_not_available"
    _seed_legacy_workspace(tmp_path)
    status, _, body = exchange(httpd, "GET", "/api/legacy-import/preview")
    assert status == 200, body
    preview = json.loads(body)
    assert preview["entry_count"] == 3  # docs/, docs/note.txt, top.txt
    assert preview["total_bytes"] == len(b"legacy note") + len(b"top level")
    assert preview["manifest_sha256"]
    # Aggregate only: no file names, no absolute paths in the response.
    assert b"note.txt" not in body
    assert str(tmp_path).encode() not in body
    # Unauthenticated and bad-CSRF imports are refused without publishing.
    status, _, _ = exchange(httpd, "POST", "/api/legacy-import",
                            body={"preview_id": preview["preview_id"]},
                            headers={"Cookie": ""})
    assert status == 401
    status, _, body = exchange(httpd, "POST", "/api/legacy-import",
                               body={"preview_id": preview["preview_id"]},
                               headers={"X-Mainspace-CSRF": "wrong"})
    assert status == 403


def test_legacy_import_success_copies_checkpoints_and_preserves_source(server, tmp_path):
    httpd, _host = server
    legacy = _seed_legacy_workspace(tmp_path)
    marker_before = (tmp_path / "checkpoints" / "legacy.marker").read_bytes()
    status, _, body = exchange(httpd, "GET", "/api/legacy-import/preview")
    assert status == 200
    preview = json.loads(body)
    generation_before = httpd.checkpoint_manager.generation
    status, _, body = exchange(httpd, "POST", "/api/legacy-import",
                               body={"preview_id": preview["preview_id"]})
    assert status == 200, body
    receipt = json.loads(body)
    assert receipt["published"] is True
    assert receipt["destination_relative_path"] == f"legacy-imports/{preview['preview_id']}"
    assert receipt["manifest_sha256"] == preview["manifest_sha256"]
    assert str(tmp_path).encode() not in body
    # A checkpoint publishes the imported workspace content.
    assert httpd.checkpoint_manager.generation == generation_before + 1
    # Imported files are ordinary profile workspace files.
    status, _, body = exchange(httpd, "POST", "/api/workspace/read", body={
        "components": ["legacy-imports", preview["preview_id"], "docs", "note.txt"],
    })
    assert status == 200, body
    assert base64.b64decode(json.loads(body)["data_base64"]) == b"legacy note"
    # Source workspace and legacy checkpoints are byte-identical afterwards.
    assert (legacy / "docs" / "note.txt").read_bytes() == b"legacy note"
    assert (legacy / "top.txt").read_bytes() == b"top level"
    assert (tmp_path / "checkpoints" / "legacy.marker").read_bytes() == marker_before
    # Idempotent retry with the same preview returns the same receipt.
    status, _, body = exchange(httpd, "POST", "/api/legacy-import",
                               body={"preview_id": preview["preview_id"]})
    assert status == 200
    assert json.loads(body)["destination_relative_path"] == receipt["destination_relative_path"]
    # Cancel after success drops the preview record but keeps the tree.
    status, _, body = exchange(httpd, "POST", "/api/legacy-import/cancel",
                               body={"preview_id": preview["preview_id"]})
    assert status == 200
    status, _, body = exchange(httpd, "POST", "/api/workspace/read", body={
        "components": ["legacy-imports", preview["preview_id"], "top.txt"],
    })
    assert status == 200
    assert base64.b64decode(json.loads(body)["data_base64"]) == b"top level"


def test_legacy_import_cancel_before_import_publishes_nothing(server, tmp_path):
    httpd, _host = server
    _seed_legacy_workspace(tmp_path)
    status, _, body = exchange(httpd, "GET", "/api/legacy-import/preview")
    preview = json.loads(body)
    status, _, body = exchange(httpd, "POST", "/api/legacy-import/cancel",
                               body={"preview_id": preview["preview_id"]})
    assert status == 200 and json.loads(body)["cancelled"] is True
    status, _, body = exchange(httpd, "POST", "/api/legacy-import",
                               body={"preview_id": preview["preview_id"]})
    assert status == 409
    assert json.loads(body)["error"] == "legacy_import_preview_stale"
    status, _, body = exchange(httpd, "POST", "/api/workspace/list", body={"components": []})
    assert status == 200
    names = [entry["name"] for entry in json.loads(body)["entries"]]
    assert preview["preview_id"] not in names


def test_legacy_import_ui_contract_present_and_clears_preview_state():
    html = (Path(__file__).resolve().parents[1] / "ui" / "index.html").read_text(encoding="utf-8")
    for marker in (
        'id="legacy-import-status"', 'id="legacy-import-summary"',
        'id="legacy-import-preview"', 'id="legacy-import-run"',
        'id="legacy-import-cancel"', '/api/legacy-import/preview',
        '"/api/legacy-import"', '/api/legacy-import/cancel',
    ):
        assert marker in html
    # Preview-clearing is wired into lock/settings paths, not only defined once.
    assert html.count("clearLegacyImportPreview()") >= 3
    assert "legacyPreviewId = null" in html


def test_provider_consent_and_fake_invoke_http_flow(tmp_path):
    hosts = []
    def factory(snapshot):
        workspace_root = tmp_path / "profiles" / snapshot.profile.profile_id / str(snapshot.profile.generation) / "workspace"
        workspace_root.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        host = FakeHost(workspace_root)
        host.profile_id = snapshot.profile.profile_id
        host.profile_generation = snapshot.profile.generation
        hosts.append(host)
        return host
    store = SecretStore(backend=FakeProviderVault())
    httpd = DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=tmp_path,
                           host_factory=factory,
                           secret_store_factory=lambda: store,
                           provider_transport=FakeEchoTransport())
    httpd.timeout = 2
    try:
        _authenticated_server(httpd)
        # Unauthenticated consent listing is denied.
        status, _, body = exchange(httpd, "GET", "/api/providers/consents",
                                   headers={"Cookie": ""})
        assert status == 401
        # Injected fake backend: available but NOT live-roundtrip verified.
        status, _, body = exchange(httpd, "GET", "/api/providers")
        assert status == 200
        vault_status = json.loads(body)["secret_store"]
        assert vault_status["backend_available"] is True
        assert vault_status["live_roundtrip_verified"] is False
        # Credential save through the fake vault; the key is never echoed.
        status, _, body = exchange(httpd, "POST", "/api/providers/credential", body={
            "provider_id": "openai", "api_key": "test-key-value-123",
        })
        assert status == 200, body
        assert b"test-key-value-123" not in body
        # A context file for the invocation.
        status, _, body = exchange(httpd, "POST", "/api/workspace/write", body={
            "components": ["note.txt"],
            "data_base64": base64.b64encode(b"context body").decode("ascii"),
        })
        assert status == 200, body
        # Invoke without consent is denied before any transport call.
        status, _, body = exchange(httpd, "POST", "/api/providers/invoke", body={
            "provider_id": "openai", "purpose": "summarize", "prompt": "Summarize",
        })
        assert status == 403
        assert json.loads(body)["error"] == "consent_required"
        # Grant with a bad CSRF is denied.
        status, _, _ = exchange(httpd, "POST", "/api/providers/consents", body={
            "provider_id": "openai", "purpose": "summarize",
            "data_scopes": ["workspace.read"], "expires_in_seconds": 3600,
        }, headers={"X-Mainspace-CSRF": "wrong"})
        assert status == 403
        # Grant consent, then invoke with workspace context through the fake transport.
        status, _, body = exchange(httpd, "POST", "/api/providers/consents", body={
            "provider_id": "openai", "purpose": "summarize",
            "data_scopes": ["workspace.read"], "expires_in_seconds": 3600,
        })
        assert status == 200, body
        receipt = json.loads(body)["consent"]
        assert receipt["status"] == "active"
        status, _, body = exchange(httpd, "GET", "/api/providers/consents")
        assert status == 200
        assert [c["receipt_id"] for c in json.loads(body)["consents"]] == [receipt["receipt_id"]]
        status, _, body = exchange(httpd, "POST", "/api/providers/invoke", body={
            "provider_id": "openai", "purpose": "summarize", "prompt": "Summarize",
            "context_components": [["note.txt"]],
            "consent_receipt_id": receipt["receipt_id"],
        })
        assert status == 200, body
        payload = json.loads(body)
        assert payload["model"] == "fake-echo/1"
        assert payload["consent_receipt_id"] == receipt["receipt_id"]
        assert payload["context_refs"] == ["note.txt"]
        assert b"test-key-value-123" not in body
        assert b"context body" not in body
        # Revoke, then invocation is denied as revoked.
        status, _, body = exchange(httpd, "POST", "/api/providers/consents/revoke",
                                   body={"receipt_id": receipt["receipt_id"]})
        assert status == 200
        assert json.loads(body)["consent"]["status"] == "revoked"
        status, _, body = exchange(httpd, "POST", "/api/providers/invoke", body={
            "provider_id": "openai", "purpose": "summarize", "prompt": "Summarize",
            "consent_receipt_id": receipt["receipt_id"],
        })
        assert status == 403
        assert json.loads(body)["error"] == "consent_revoked"
    finally:
        assert httpd.shutdown_and_release_instance_lock()


def test_provider_live_transport_to_stub_http_flow(tmp_path):
    """Full HTTP chain (consent + fake vault credential) into the live
    transport pointed at a loopback stub — no external contact."""
    import http.server
    import threading

    captured = {}

    class StubHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            captured["path"] = self.path
            captured["authorization"] = self.headers.get("Authorization")
            captured["body"] = body
            data = json.dumps(
                {"choices": [{"message": {"content": "stub live reply"}}]}
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    stub_server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
    stub_thread = threading.Thread(target=stub_server.serve_forever, daemon=True)
    stub_thread.start()
    hosts = []
    def factory(snapshot):
        workspace_root = tmp_path / "profiles" / snapshot.profile.profile_id / str(snapshot.profile.generation) / "workspace"
        workspace_root.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        host = FakeHost(workspace_root)
        host.profile_id = snapshot.profile.profile_id
        host.profile_generation = snapshot.profile.generation
        hosts.append(host)
        return host
    store = SecretStore(backend=FakeProviderVault())
    transport = LiveProviderTransport(base_url_overrides={
        "openai": f"http://127.0.0.1:{stub_server.server_address[1]}/v1",
    })
    httpd = DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=tmp_path,
                           host_factory=factory,
                           secret_store_factory=lambda: store,
                           provider_transport=transport)
    httpd.timeout = 2
    try:
        _authenticated_server(httpd)
        status, _, body = exchange(httpd, "POST", "/api/providers/credential", body={
            "provider_id": "openai", "api_key": "test-key-value-123",
        })
        assert status == 200, body
        status, _, body = exchange(httpd, "POST", "/api/providers/consents", body={
            "provider_id": "openai", "purpose": "summarize",
            "data_scopes": ["workspace.read"], "expires_in_seconds": 3600,
        })
        assert status == 200, body
        receipt = json.loads(body)["consent"]
        status, _, body = exchange(httpd, "POST", "/api/providers/invoke", body={
            "provider_id": "openai", "purpose": "summarize", "prompt": "Summarize",
            "consent_receipt_id": receipt["receipt_id"],
        })
        assert status == 200, body
        payload = json.loads(body)
        assert payload["text"] == "stub live reply"
        assert payload["model"] == "gpt-4o-mini"
        assert payload["consent_receipt_id"] == receipt["receipt_id"]
        # The stub saw the credential only in the Authorization header, and
        # the HTTP response never contains it.
        assert captured["authorization"] == "Bearer test-key-value-123"
        assert captured["path"].endswith("/v1/chat/completions")
        assert b"test-key-value-123" not in body
    finally:
        assert httpd.shutdown_and_release_instance_lock()
        stub_server.shutdown()
        stub_server.server_close()


def test_provider_write_back_http_flow(tmp_path):
    hosts = []
    def factory(snapshot):
        workspace_root = tmp_path / "profiles" / snapshot.profile.profile_id / str(snapshot.profile.generation) / "workspace"
        workspace_root.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        host = FakeHost(workspace_root)
        host.profile_id = snapshot.profile.profile_id
        host.profile_generation = snapshot.profile.generation
        hosts.append(host)
        return host
    store = SecretStore(backend=FakeProviderVault())
    httpd = DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=tmp_path,
                           host_factory=factory,
                           secret_store_factory=lambda: store,
                           provider_transport=FakeEchoTransport())
    httpd.timeout = 2
    try:
        _authenticated_server(httpd)
        status, _, body = exchange(httpd, "POST", "/api/providers/credential", body={
            "provider_id": "openai", "api_key": "test-key-value-123",
        })
        assert status == 200, body
        status, _, body = exchange(httpd, "POST", "/api/providers/consents", body={
            "provider_id": "openai", "purpose": "summarize",
            "data_scopes": ["workspace.read", "workspace.write"],
            "expires_in_seconds": 3600,
        })
        assert status == 200, body
        receipt = json.loads(body)["consent"]
        status, _, body = exchange(httpd, "POST", "/api/providers/invoke", body={
            "provider_id": "openai", "purpose": "summarize", "prompt": "Draft a reply",
            "consent_receipt_id": receipt["receipt_id"],
        })
        assert status == 200, body
        invoked = json.loads(body)
        assert invoked["proposal_id"].startswith("proposal-")
        generation_before = httpd.checkpoint_manager.generation
        status, _, body = exchange(httpd, "POST", "/api/providers/write-proposal", body={
            "proposal_id": invoked["proposal_id"],
            "path_components": ["proposals", "reply.txt"],
        })
        assert status == 200, body
        outcome = json.loads(body)
        assert outcome["written"] is True
        assert outcome["destination_relative_path"] == "proposals/reply.txt"
        assert outcome["bytes_written"] == len(invoked["text"].encode("utf-8"))
        assert httpd.checkpoint_manager.generation == generation_before + 1
        status, _, body = exchange(httpd, "POST", "/api/workspace/read", body={
            "components": ["proposals", "reply.txt"],
        })
        assert status == 200
        assert base64.b64decode(json.loads(body)["data_base64"]).decode("utf-8") == invoked["text"]
        # Single-use: replaying the same proposal is rejected.
        status, _, body = exchange(httpd, "POST", "/api/providers/write-proposal", body={
            "proposal_id": invoked["proposal_id"],
            "path_components": ["proposals", "reply2.txt"],
        })
        assert status == 400
        assert json.loads(body)["error"] == "invalid_provider_request"
    finally:
        assert httpd.shutdown_and_release_instance_lock()


def test_packaged_ui_served_and_tamper_falls_back_to_traditional(tmp_path):
    from runtime.ui_resource_package import build_ui_package

    repo_index = Path(__file__).resolve().parents[1] / "ui" / "index.html"
    source = tmp_path / "packaged-source.html"
    source.write_bytes(repo_index.read_bytes() + b"\n<!-- packaged-ui-marker -->\n")
    package_dir = tmp_path / "pkg"
    build_ui_package(source, package_dir)

    packaged = DemoHTTPServer(("127.0.0.1", 0), Handler,
                              state_root=tmp_path / "s1", ui_package_dir=package_dir)
    packaged.timeout = 2
    try:
        assert packaged._ui_package is not None
        assert packaged.ui_package_status.startswith("packaged:")
        status, _, body = exchange(packaged, "GET", "/")
        assert status == 200
        assert b"packaged-ui-marker" in body
        assert b"__CSP_NONCE__" not in body  # nonce substituted in packaged serve too
    finally:
        assert packaged.shutdown_and_release_instance_lock()

    # Tamper with the asset: the server must fall back to Traditional serving.
    (package_dir / "assets" / "index.html").write_bytes(b"tampered")
    fallback = DemoHTTPServer(("127.0.0.1", 0), Handler,
                              state_root=tmp_path / "s2", ui_package_dir=package_dir)
    fallback.timeout = 2
    try:
        assert fallback._ui_package is None
        assert fallback.ui_package_status.startswith("traditional:")
        status, _, body = exchange(fallback, "GET", "/")
        assert status == 200
        assert b"packaged-ui-marker" not in body
        assert body.startswith(b"<!doctype html>")
    finally:
        assert fallback.shutdown_and_release_instance_lock()

    # Nonexistent package directory: Traditional fallback, not a startup failure.
    missing = DemoHTTPServer(("127.0.0.1", 0), Handler,
                             state_root=tmp_path / "s4", ui_package_dir=tmp_path / "absent-pkg")
    missing.timeout = 2
    try:
        assert missing._ui_package is None
        assert missing.ui_package_status == "traditional:UiPackageNotFoundError"
        status, _, body = exchange(missing, "GET", "/")
        assert status == 200
        assert body.startswith(b"<!doctype html>")
    finally:
        assert missing.shutdown_and_release_instance_lock()

    # No package configured: pure Traditional path.
    traditional = DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=tmp_path / "s3")
    traditional.timeout = 2
    try:
        assert traditional._ui_package is None
        status, _, body = exchange(traditional, "GET", "/")
        assert status == 200
        assert b"packaged-ui-marker" not in body
    finally:
        assert traditional.shutdown_and_release_instance_lock()


def test_shipped_css_variables_match_package_theme_tokens(tmp_path):
    """The packaged theme entry is the token snapshot of the shipped CSS:
    every palette hex in the stylesheet lives in a variable definition, and
    the theme entry's dark/light/high-contrast/density tokens match the
    corresponding CSS blocks exactly (no unused or drifted tokens)."""
    import re as _re

    from runtime.ui_resource_package import (
        TOKEN_VARIABLES, build_ui_package, resolve_ui_package, PackageRef,
    )

    repo_index = Path(__file__).resolve().parents[1] / "ui" / "index.html"
    html = repo_index.read_text(encoding="utf-8")
    style = _re.search(r"<style[^>]*>(.*?)</style>", html, _re.S).group(1)

    def var_block(selector):
        match = _re.search(re.escape(selector) + r"\s*\{(.*?)\}", style, _re.S)
        assert match, selector
        return dict(_re.findall(r"(--ms-[a-z-]+):\s*([^;]+);", match.group(1)))

    root_vars = var_block(":root")
    light_vars = var_block('[data-theme="light"]')
    hc_vars = var_block('[data-theme="high-contrast"]')
    compact_vars = var_block('[data-density="compact"]')

    package_dir = tmp_path / "pkg"
    ref = build_ui_package(repo_index, package_dir)
    theme_ref = PackageRef(ref.package_id, ref.version, ref.manifest_sha256, "theme")
    theme = json.loads(resolve_ui_package(package_dir, theme_ref).asset_bytes.decode("utf-8"))

    for role, variable in TOKEN_VARIABLES.items():
        assert theme["tokens"][role] == root_vars[variable], (role, variable)
        assert theme["profiles"]["light"][role] == light_vars[variable], (role, variable)
        assert theme["profiles"]["high-contrast"][role] == hc_vars[variable], (role, variable)
    assert theme["density"]["comfortable"]["panel_padding_px"] == int(root_vars["--ms-pad-panel"].removesuffix("px"))
    assert theme["density"]["compact"]["panel_padding_px"] == int(compact_vars["--ms-pad-panel"].removesuffix("px"))
    assert theme["density"]["compact"]["font_size_px"] == int(compact_vars["--ms-font-size"].removesuffix("px"))
    assert theme["density"]["compact"]["control_padding"] == " ".join(compact_vars["--ms-pad-control"].split())

    # No raw palette hex survives outside the variable-definition blocks.
    definitions = [root_vars, light_vars, hc_vars, compact_vars]
    rest = style
    for selector in (":root", '[data-theme="light"]', '[data-theme="high-contrast"]', '[data-density="compact"]'):
        block = _re.search(re.escape(selector) + r"\s*\{.*?\}", rest, _re.S)
        assert block, selector
        rest = rest[:block.start()] + rest[block.end():]
    assert _re.findall(r"#[0-9a-fA-F]{3,8}\b", rest) == []

    # Pointers entry mirrors the cursor keywords actually declared in CSS.
    pointers_ref = PackageRef(ref.package_id, ref.version, ref.manifest_sha256, "pointers")
    pointers = json.loads(resolve_ui_package(package_dir, pointers_ref).asset_bytes.decode("utf-8"))
    css_cursors = set(_re.findall(r"cursor:\s*([a-z-]+)", style))
    assert {"pointer", "grab", "grabbing", "text"} <= css_cursors
    assert set(pointers["cursors"].values()) <= css_cursors | {"default"}

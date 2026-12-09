import base64
import http.client
import json
import re
import socket
import threading
from pathlib import Path

import pytest

from runtime.demo_contracts import (
    DEMO_WORKSPACE_REF_SCHEMA, DemoWorkspaceRef,
)
from runtime.demo_workspace import DemoWorkspace
from ui.server import (
    DemoHTTPServer, Handler, MAX_REQUEST_BODY_BYTES, validate_bind_host,
)
from runtime.demo_checkpoint import DemoCheckpointManager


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
        self.closed = True
        self.workspace_owner.close()
        return SimpleNamespace(clean=True)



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
        workspace_root.parent.mkdir(parents=True, mode=0o700)
        host = FakeHost(workspace_root)
        host.profile_id = snapshot.profile.profile_id
        host.profile_generation = snapshot.profile.generation
        hosts.append(host)
        return host
    httpd = DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=tmp_path, host_factory=factory)
    httpd.timeout = 2
    _authenticated_server(httpd)
    yield httpd, hosts[0]
    httpd.server_close()
    for host in hosts:
        if not host.closed:
            host.close()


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
        httpd.server_close()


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
        httpd.server_close()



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
        workspace_root.parent.mkdir(parents=True, mode=0o700)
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
    httpd.server_close()
    for host in hosts:
        if not host.closed:
            host.close()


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
    closer = Handler.__new__(Handler)
    closer.server = first
    assert Handler._close_active_host(closer)
    first.auth_sessions.revoke_all()
    first.server_close()
    second = DemoHTTPServer(("127.0.0.1", 0), Handler, state_root=tmp_path)
    second.timeout = 2
    try:
        status, _, body = exchange(second, "GET", "/api/bootstrap")
        assert status == 200 and json.loads(body)["account_initialized"] is True
        status, _, body = exchange(second, "GET", "/api/status")
        assert status == 401 and second.demo_host is None
    finally:
        second.server_close()


def test_onboarding_and_settings_ui_contract_is_present_and_non_persistent():
    html = (Path(__file__).resolve().parents[1] / "ui" / "index.html").read_text(encoding="utf-8")
    for marker in (
        'id="auth-panel"', 'id="register-form"', 'id="login-form"',
        'id="app-shell"', 'id="settings-panel"', 'id="provider-key"',
        'type="password"', '/api/bootstrap', '/api/auth/register',
        '/api/auth/login', '/api/auth/logout', '/api/providers/credential',
        '/api/providers/credential/delete', 'liveVaultAccepted = false',
        '尚未實作：Canonical Consent', '尚未實作：App Permission Owner',
    ):
        assert marker in html
    lowered = html.lower()
    assert "localstorage" not in lowered
    assert "sessionstorage" not in lowered
    assert "indexeddb" not in lowered
    assert "document.cookie" not in lowered


def test_provider_key_ui_is_write_only_and_fail_closed_until_d6_3_acceptance():
    html = (Path(__file__).resolve().parents[1] / "ui" / "index.html").read_text(encoding="utf-8")
    assert 'id="provider-key" type="password"' in html
    assert 'autocomplete="new-password"' in html
    assert "const liveVaultAccepted = false;" in html
    assert 'input.value = "";' in html
    assert "api_key: apiKey" in html
    assert "GET /api/providers" not in html

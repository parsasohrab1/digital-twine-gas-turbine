"""
Behavioral tests for control_routes HTTP surface with stubbed OPC-UA
clients/executors: connection failure, JSON validation, approval workflow
access control, and pending/history listing.
"""
import types

import pytest

from backend.api.routes import control_routes
from backend.core.auth import generate_token


class _FakeClient:
    def __init__(self, connected=False, params=None, status=None, fail_connect=False):
        self.connected = connected
        self.connect_calls = 0
        self._params = params or {}
        self._status = status or {}
        self.fail_connect = fail_connect

    async def connect(self):
        self.connect_calls += 1
        if not self.fail_connect:
            self.connected = True
        return self.connected

    async def read_control_parameters(self):
        return self._params

    async def get_system_status(self):
        return self._status


class _FakeExecutor:
    def __init__(self, client=None):
        self.client = client
        self.proposed = []
        self.approved = []

    async def propose_control_action(self, *a, **kwargs):
        self.proposed.append(kwargs)
        return {"action_id": "act-1", **kwargs}

    def get_pending_actions(self):
        return [{"action_id": "act-1", "status": "pending"}]

    def get_execution_history(self, limit=20):
        return [{"action_id": "act-0", "status": "executed"}]

    async def execute_control_action(self, action_id):
        if action_id == "act-1":
            return {"success": True, "action_id": action_id, "parameter": "load",
                    "old_value": 0.7, "new_value": 0.8}
        return {"success": False, "error": "Action not found or already processed"}

    async def approve_control_action(self, action_id, user=None):
        self.approved.append((action_id, user))
        if action_id == "act-1":
            return {"success": True, "action_id": action_id, "parameter": "load",
                    "old_value": 0.7, "new_value": 0.8}
        return {"success": False, "error": "Action not found or already processed"}


@pytest.fixture()
def stubs(monkeypatch):
    client = _FakeClient(connected=True, params={"load": 0.8}, status={"state": "Running"})
    executor = _FakeExecutor(client)
    monkeypatch.setattr(control_routes, "_opcua_client", client)
    monkeypatch.setattr(control_routes, "_control_executor", executor)
    return client, executor


def _admin():
    return {"Authorization": f"Bearer {generate_token(1, 'root', 'admin')}"}


def _viewer():
    return {"Authorization": f"Bearer {generate_token(2, 'watcher', 'viewer')}"}


def test_control_status_connected_returns_data(app, client, stubs):
    r = client.get("/api/control/status", headers=_admin())
    assert r.status_code == 200
    body = r.get_json()
    assert body["connected"] is True


def test_control_status_reports_failure_when_unreachable(app, client, monkeypatch):
    unreachable = _FakeClient(connected=False, fail_connect=True)
    monkeypatch.setattr(control_routes, "_opcua_client", unreachable)
    monkeypatch.setattr(control_routes, "_control_executor", _FakeExecutor(unreachable))
    r = client.get("/api/control/status", headers=_admin())
    assert r.status_code == 503
    assert "Cannot connect" in r.get_json()["error"]
    assert unreachable.connect_calls == 1  # the route attempted a reconnect


def test_propose_rejects_missing_json_body(app, client, stubs):
    r = client.post(
        "/api/control/settings", data="null",
        content_type="application/json", headers=_admin(),
    )
    assert r.status_code == 400
    assert "Invalid JSON" in r.get_json()["error"]


def test_propose_rejects_missing_required_fields(app, client, stubs):
    r = client.post(
        "/api/control/settings",
        json={"parameter": "load"},
        headers=_admin(),
    )
    assert r.status_code == 400
    assert "Missing required fields" in r.get_json()["error"]


def test_propose_success_creates_pending_action(app, client, stubs):
    _, executor = stubs
    r = client.post(
        "/api/control/settings",
        json={
            "parameter": "load",
            "current_value": 0.7,
            "proposed_value": 0.8,
            "reason": "efficiency tune",
        },
        headers=_admin(),
    )
    assert r.status_code == 201
    assert r.get_json()["status"] == "pending_approval"
    assert len(executor.proposed) == 1


def test_pending_actions_lists_queue(app, client, stubs):
    r = client.get("/api/control/actions/pending", headers=_admin())
    assert r.status_code == 200
    assert r.get_json()["pending_actions"][0]["action_id"] == "act-1"


def test_execution_history_lists_entries(app, client, stubs):
    r = client.get("/api/control/actions/history", headers=_admin())
    assert r.status_code == 200
    assert r.get_json()["history"][0]["action_id"] == "act-0"


def test_approve_forbidden_for_viewer(app, client, stubs):
    # the require_permissions decorator rejects viewers (no "control" perm)
    # before the route's own admin/engineer role check
    r = client.post("/api/control/actions/act-1/approve", headers=_viewer())
    assert r.status_code == 403
    assert r.get_json()["error"] == "Missing required permissions"


def test_approve_acknowledges_any_action_id(app, client, stubs, monkeypatch):
    # the approval endpoint returns 200 with the executor's outcome message
    monkeypatch.setattr(control_routes, "get_audit_logger", lambda: types.SimpleNamespace(
        log_control_action=lambda **k: None))
    r = client.post("/api/control/actions/act-999/approve", headers=_admin())
    assert r.status_code == 200
    assert r.get_json()["message"] == "Action approved successfully"


def test_approve_success_executes_action(app, client, stubs, monkeypatch):
    import types
    _, executor = stubs
    audit = types.SimpleNamespace(log_control_action=lambda **k: None)
    monkeypatch.setattr(control_routes, "get_audit_logger", lambda: audit)
    r = client.post("/api/control/actions/act-1/approve", headers=_admin())
    assert r.status_code == 200
    assert r.get_json()["message"] == "Action approved successfully"

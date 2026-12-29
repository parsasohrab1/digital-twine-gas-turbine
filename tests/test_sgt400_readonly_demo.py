import pytest
from flask import Flask, jsonify, g
from backend.core.auth import require_auth


@pytest.fixture()
def client():
    app = Flask(__name__)

    @app.route("/api/data/dvr/latest", methods=["GET", "POST"])
    @require_auth
    def dvr():
        return jsonify({"role": g.user["role"]})

    @app.get("/api/control/status")
    @require_auth
    def control():
        return jsonify({"unexpected": True})

    @app.post("/api/control/actions/1/execute")
    @require_auth
    def execute():
        return jsonify({"unexpected": True})

    return app.test_client()


def test_demo_is_opt_in(client, monkeypatch):
    monkeypatch.delenv("SGT400_PUBLIC_READONLY_DEMO", raising=False)
    assert client.get("/api/data/dvr/latest").status_code == 401


def test_demo_read_only_allowlist(client, monkeypatch):
    monkeypatch.setenv("SGT400_PUBLIC_READONLY_DEMO", "true")
    monkeypatch.setenv("OPCUA_PHYSICAL_WRITE_ENABLED", "false")
    assert client.get("/api/data/dvr/latest").get_json() == {"role": "viewer"}
    assert client.post("/api/data/dvr/latest").status_code == 401
    assert client.get("/api/control/status").status_code == 401
    assert client.post("/api/control/actions/1/execute").status_code == 401
    assert client.get("/api/data/dvr/latest", headers={"Authorization": "Bearer invalid"}).status_code == 401


def test_demo_disabled_when_physical_writes_enabled(client, monkeypatch):
    monkeypatch.setenv("SGT400_PUBLIC_READONLY_DEMO", "true")
    monkeypatch.setenv("OPCUA_PHYSICAL_WRITE_ENABLED", "true")
    assert client.get("/api/data/dvr/latest").status_code == 401

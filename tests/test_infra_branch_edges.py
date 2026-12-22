"""
Behavioral edge tests for control-route singletons, the overview KPI
data-source selection, and MLflow tracker fail-closed guards.
"""
import asyncio
import sys
import types

import pytest

from backend.api.routes import control_routes
from backend.api.routes import overview_routes
from backend.core.mlflow_tracker import MLflowTracker


# ------------------------------------------------------------ OPC-UA singletons

class _FakeClient:
    def __init__(self):
        self.connected = False
        self.connect_calls = 0

    async def connect(self):
        self.connected = True
        self.connect_calls += 1


def test_get_opcua_client_creates_singleton(monkeypatch):
    monkeypatch.setattr(control_routes, "_opcua_client", None)
    c1 = control_routes.get_opcua_client()
    assert isinstance(c1, control_routes.OPCUAClient)
    c2 = control_routes.get_opcua_client()
    assert c2 is c1  # second call returns the existing instance


def test_get_control_executor_binds_the_client(monkeypatch):
    fake = _FakeClient()
    monkeypatch.setattr(control_routes, "_opcua_client", fake)
    monkeypatch.setattr(control_routes, "_control_executor", None)
    ex = control_routes.get_control_executor()
    assert ex is control_routes._control_executor
    assert ex.client is fake


def test_ensure_opcua_connection_connects_when_disconnected():
    fake = _FakeClient()
    connected = asyncio.run(control_routes.ensure_opcua_connection.__wrapped__(
    )) if hasattr(control_routes.ensure_opcua_connection, "__wrapped__") else None
    # call the real coroutine with a stubbed client
    async def run():
        orig = control_routes.get_opcua_client
        control_routes.get_opcua_client = lambda: fake
        try:
            return await control_routes.ensure_opcua_connection()
        finally:
            control_routes.get_opcua_client = orig
    assert asyncio.run(run()) is True
    assert fake.connect_calls == 1


def test_ensure_opcua_connection_skips_when_connected():
    fake = _FakeClient()
    fake.connected = True

    async def run():
        orig = control_routes.get_opcua_client
        control_routes.get_opcua_client = lambda: fake
        try:
            return await control_routes.ensure_opcua_connection()
        finally:
            control_routes.get_opcua_client = orig
    assert asyncio.run(run()) is True
    assert fake.connect_calls == 0


# ------------------------------------------------------------ overview KPI source

class _FakeTable:
    def __init__(self, records):
        self.records = records


class _FakeRecord:
    def __init__(self, field, value):
        self._field = field
        self._value = value

    def get_field(self):
        return self._field

    def get_value(self):
        return self._value


class _FakeQueryApi:
    def __init__(self, records):
        self._records = records

    def query(self, flux):
        return [_FakeTable(self._records)]


class _FakeInfluxClient:
    instances = []

    def __init__(self, url=None, token=None, org=None):
        self.query_api = lambda: _FakeQueryApi(
            [_FakeRecord("Efficiency", 0.88), _FakeRecord("Vibration", 0.9)]
        )
        _FakeInfluxClient.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _overview(client):
    return client.get("/api/status/overview")


def test_overview_uses_influx_kpis_when_configured(app, client, monkeypatch):
    fake_mod = types.SimpleNamespace(InfluxDBClient=_FakeInfluxClient)
    monkeypatch.setitem(sys.modules, "influxdb_client", fake_mod)
    monkeypatch.setenv("INFLUXDB_URL", "http://influx:8086")
    monkeypatch.setenv("INFLUXDB_TOKEN", "t")
    monkeypatch.setenv("INFLUXDB_ORG", "org")
    monkeypatch.setenv("INFLUXDB_BUCKET", "bucket")

    r = _overview(client)
    assert r.status_code == 200
    body = r.get_json()
    assert body.get("data_source") == "influxdb"
    assert body["efficiency"] == 0.88
    assert body["vibration"] == 0.9


def test_overview_ignores_influx_when_env_missing(app, client, monkeypatch):
    for k in ("INFLUXDB_URL", "INFLUXDB_TOKEN", "INFLUXDB_ORG", "INFLUXDB_BUCKET"):
        monkeypatch.delenv(k, raising=False)
    called = []
    monkeypatch.setitem(sys.modules, "influxdb_client", types.SimpleNamespace(
        InfluxDBClient=lambda **kw: called.append(kw) or _FakeInfluxClient(**kw)))

    r = _overview(client)
    assert r.status_code == 200
    assert called == []  # influx never queried without full configuration
    assert r.get_json().get("data_source") != "influxdb"


# ------------------------------------------------------------ MLflow guards

def test_mlflow_init_creates_missing_experiment(monkeypatch):
    import backend.core.mlflow_tracker as mt
    monkeypatch.setattr(mt.mlflow, "get_experiment_by_name", lambda name: None)
    created = {}
    monkeypatch.setattr(mt.mlflow, "create_experiment",
                        lambda name: created.setdefault("id", "exp-1"))
    t = MLflowTracker()
    assert t.experiment_id == "exp-1"


def test_mlflow_init_reuses_existing_experiment(monkeypatch):
    import backend.core.mlflow_tracker as mt
    monkeypatch.setattr(mt.mlflow, "get_experiment_by_name",
                        lambda name: types.SimpleNamespace(experiment_id="exp-9"))
    t = MLflowTracker()
    assert t.experiment_id == "exp-9"


def test_mlflow_init_failure_leaves_tracker_disabled(monkeypatch):
    import backend.core.mlflow_tracker as mt

    def boom(name):
        raise RuntimeError("tracking server down")

    monkeypatch.setattr(mt.mlflow, "get_experiment_by_name", boom)
    t = MLflowTracker()
    assert t.experiment_id is None  # fail-closed: no experiment, no logging


def test_mlflow_log_model_without_experiment_is_noop(monkeypatch):
    import backend.core.mlflow_tracker as mt

    def boom(name):
        raise RuntimeError("tracking server down")

    monkeypatch.setattr(mt.mlflow, "get_experiment_by_name", boom)
    t = MLflowTracker()
    result = t.log_model("RTM", "onnx", "/tmp/m.onnx", "v1", metrics={"a": 1})
    assert result is None


def test_mlflow_get_latest_version_without_experiment_is_none(monkeypatch):
    import backend.core.mlflow_tracker as mt

    def boom(name):
        raise RuntimeError("tracking server down")

    monkeypatch.setattr(mt.mlflow, "get_experiment_by_name", boom)
    t = MLflowTracker()
    assert t.get_latest_model_version("RTM") is None

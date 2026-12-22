"""
Safety and simulation tests for the OPC-UA client and control executor
(Phase 2, P0-D). All tests are pure mocks - no PLC, server or actuator is
ever contacted.
"""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import asyncio

import pytest

from backend.opcua.opcua_client import OPCUAClient, OPCUAControlExecutor


def _bare_client(control_nodes=None):
    """Build an OPCUAClient without __init__ (no network objects needed)."""
    client = OPCUAClient.__new__(OPCUAClient)
    client.control_nodes = control_nodes or {
        "load_factor": "ns=2;s=LoadFactor",
        "pressure_setpoint": "ns=2;s=PressureSetpoint",
        "temperature_setpoint": "ns=2;s=TemperatureSetpoint",
        "system_status": "ns=2;s=SystemStatus",
    }
    return client


class _RecordingWriteNode:
    def __init__(self, client, result=True, delay=0.0):
        self.client = client
        self.calls = []
        self.result = result
        self.delay = delay

    async def __call__(self, node_id, value, data_type=None):
        self.calls.append((node_id, value, data_type))
        if self.delay:
            await asyncio.sleep(self.delay)
        return self.result


# ---------------------------------------------------------------------------
# write_control_setpoint safety contract
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_physical_write_disabled_by_default(monkeypatch):
    monkeypatch.delenv("OPCUA_PHYSICAL_WRITE_ENABLED", raising=False)
    client = _bare_client()
    recorder = _RecordingWriteNode(client)
    client.write_node = recorder

    assert await client.write_control_setpoint("load_factor", 0.5) is False
    assert recorder.calls == []  # nothing reached the wire


@pytest.mark.asyncio
async def test_physical_write_requires_explicit_opt_in(monkeypatch):
    monkeypatch.setenv("OPCUA_PHYSICAL_WRITE_ENABLED", "TRUE")
    client = _bare_client()
    recorder = _RecordingWriteNode(client)
    client.write_node = recorder

    assert await client.write_control_setpoint("load_factor", 0.5) is True
    assert recorder.calls == [("ns=2;s=LoadFactor", 0.5, recorder.calls[0][2])]


@pytest.mark.asyncio
async def test_system_status_is_never_writable(monkeypatch):
    monkeypatch.setenv("OPCUA_PHYSICAL_WRITE_ENABLED", "true")
    client = _bare_client()
    recorder = _RecordingWriteNode(client)
    client.write_node = recorder

    for value in [1.0, 0.0, "RUNNING", float("nan")]:
        assert await client.write_control_setpoint("system_status", value) is False
    assert recorder.calls == []


@pytest.mark.asyncio
async def test_unknown_parameter_rejected(monkeypatch):
    monkeypatch.setenv("OPCUA_PHYSICAL_WRITE_ENABLED", "true")
    client = _bare_client()
    recorder = _RecordingWriteNode(client)
    client.write_node = recorder

    assert await client.write_control_setpoint("fuel_valve", 0.5) is False
    assert recorder.calls == []


@pytest.mark.asyncio
async def test_load_factor_bounds_enforced(monkeypatch):
    monkeypatch.setenv("OPCUA_PHYSICAL_WRITE_ENABLED", "true")
    client = _bare_client()
    recorder = _RecordingWriteNode(client)
    client.write_node = recorder

    assert await client.write_control_setpoint("load_factor", 0.19) is False
    assert await client.write_control_setpoint("load_factor", 0.96) is False
    assert await client.write_control_setpoint("load_factor", -1.0) is False
    assert recorder.calls == []

    assert await client.write_control_setpoint("load_factor", 0.20) is True
    assert await client.write_control_setpoint("load_factor", 0.95) is True
    assert await client.write_control_setpoint("load_factor", 0.55) is True
    assert len(recorder.calls) == 3


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), "abc", None, [0.5]])
async def test_non_finite_and_non_numeric_values_rejected(monkeypatch, bad):
    monkeypatch.setenv("OPCUA_PHYSICAL_WRITE_ENABLED", "true")
    client = _bare_client()
    recorder = _RecordingWriteNode(client)
    client.write_node = recorder

    assert await client.write_control_setpoint("load_factor", bad) is False
    assert recorder.calls == []


@pytest.mark.asyncio
async def test_pressure_temperature_require_explicit_bounds(monkeypatch):
    monkeypatch.setenv("OPCUA_PHYSICAL_WRITE_ENABLED", "true")
    monkeypatch.delenv("OPCUA_PRESSURE_SETPOINT_MIN", raising=False)
    monkeypatch.delenv("OPCUA_PRESSURE_SETPOINT_MAX", raising=False)
    client = _bare_client()
    recorder = _RecordingWriteNode(client)
    client.write_node = recorder

    assert await client.write_control_setpoint("pressure_setpoint", 3.5) is False
    assert recorder.calls == []

    monkeypatch.setenv("OPCUA_PRESSURE_SETPOINT_MIN", "3.0")
    monkeypatch.setenv("OPCUA_PRESSURE_SETPOINT_MAX", "4.0")
    assert await client.write_control_setpoint("pressure_setpoint", 3.5) is True
    assert await client.write_control_setpoint("pressure_setpoint", 4.5) is False
    assert len(recorder.calls) == 1


# ---------------------------------------------------------------------------
# Proposal validation
# ---------------------------------------------------------------------------


def _executor():
    return OPCUAControlExecutor(_bare_client())


@pytest.mark.asyncio
async def test_propose_rejects_duplicate_action_id():
    executor = _executor()
    await executor.propose_control_action("a1", "load_factor", 0.5, 0.6, "efficiency")
    with pytest.raises(ValueError):
        await executor.propose_control_action("a1", "load_factor", 0.5, 0.7, "again")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "kwargs",
    [
        {"action_id": "", "parameter": "load_factor", "current_value": 0.5, "proposed_value": 0.6, "reason": "x"},
        {"action_id": "a2", "parameter": "system_status", "current_value": 0.5, "proposed_value": 0.6, "reason": "x"},
        {"action_id": "a3", "parameter": "load_factor", "current_value": float("nan"), "proposed_value": 0.6, "reason": "x"},
        {"action_id": "a4", "parameter": "load_factor", "current_value": 0.5, "proposed_value": float("inf"), "reason": "x"},
        {"action_id": "a5", "parameter": "load_factor", "current_value": 0.5, "proposed_value": 0.6, "reason": "   "},
    ],
)
async def test_propose_rejects_invalid_input(kwargs):
    executor = _executor()
    with pytest.raises(ValueError):
        await executor.propose_control_action(**kwargs)


# ---------------------------------------------------------------------------
# One-time approval workflow
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_approve_rejects_non_pending_action():
    executor = _executor()
    await executor.propose_control_action("a1", "load_factor", 0.5, 0.6, "efficiency")
    assert await executor.approve_control_action("a1", "engineer") is True

    # A second approval attempt (already approved) must fail.
    assert await executor.approve_control_action("a1", "engineer") is False


@pytest.mark.asyncio
async def test_executed_action_cannot_be_reapproved_or_reexecuted():
    executor = _executor()
    client_mock_approval = _RecordingWriteNode(None, result=True)
    executor.client.write_node = client_mock_approval
    executor.client.write_control_setpoint = _RecordingWriteNode(None, result=True)

    await executor.propose_control_action("a1", "load_factor", 0.5, 0.6, "efficiency")
    await executor.approve_control_action("a1", "engineer")
    result = await executor.execute_control_action("a1")
    assert result["success"] is True

    # Re-execution is blocked.
    result2 = await executor.execute_control_action("a1")
    assert result2["success"] is False

    # Re-approval of an executed action is blocked.
    assert await executor.approve_control_action("a1", "engineer") is False


@pytest.mark.asyncio
async def test_execute_requires_approval():
    executor = _executor()
    recorder = _RecordingWriteNode(None, result=True)
    executor.client.write_control_setpoint = recorder

    await executor.propose_control_action("a1", "load_factor", 0.5, 0.6, "efficiency")
    result = await executor.execute_control_action("a1")
    assert result["success"] is False
    assert "not approved" in result["error"]
    assert recorder.calls == []  # nothing executed


@pytest.mark.asyncio
async def test_concurrent_execution_writes_once():
    """Two concurrent executions of the same action must write at most once."""
    executor = _executor()
    recorder = _RecordingWriteNode(None, result=True, delay=0.05)
    executor.client.write_control_setpoint = recorder

    await executor.propose_control_action("a1", "load_factor", 0.5, 0.6, "efficiency")
    await executor.approve_control_action("a1", "engineer")

    results = await asyncio.gather(
        executor.execute_control_action("a1"),
        executor.execute_control_action("a1"),
    )
    successes = [r["success"] for r in results]
    assert successes.count(True) == 1
    assert len(recorder.calls) == 1


@pytest.mark.asyncio
async def test_execution_failure_marks_action_failed():
    class FailingClient:
        async def write_control_setpoint(self, parameter, value):
            raise RuntimeError("connection lost")

    executor = _executor()
    executor.client = FailingClient()
    await executor.propose_control_action("a1", "load_factor", 0.5, 0.6, "efficiency")
    await executor.approve_control_action("a1", "engineer")

    result = await executor.execute_control_action("a1")
    assert result["success"] is False
    assert executor.pending_actions["a1"]["status"] == "failed"
    # Failed actions cannot be executed again without a fresh proposal.
    result2 = await executor.execute_control_action("a1")
    assert result2["success"] is False

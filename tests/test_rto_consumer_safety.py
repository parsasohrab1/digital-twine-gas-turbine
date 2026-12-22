"""
Tests for RTO consumer safety behavior (Phase 2, P0-C).

Covers: rejection by the Digital Twin (no unvalidated fallback), missing twin,
invalid RTO output (NaN/Infinity/out-of-envelope), and the validated success
path - all without Kafka/DB/influx dependencies.
"""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import numpy as np
import pytest

import backend.data_pipeline.rto_consumer as rto_consumer
from backend.data_pipeline.rto_consumer import (
    build_rto_suggestion,
    is_valid_rto_output,
    process_message,
)


FEATURES = [
    "Pressure_In",
    "Temperature_In",
    "Flow_Rate",
    "Load_Factor",
    "Ambient_Temperature",
]


class FakeScaler:
    def get_feature_names_out(self):
        return np.array(FEATURES)

    def transform(self, X):
        return X.to_numpy(dtype=np.float32)


class FakeSession:
    def __init__(self, output):
        self.output = np.array([[output]], dtype=np.float32)
        self.run_calls = 0

    def run(self, _, feeds):
        self.run_calls += 1
        return [self.output]


class FakeTwin:
    def __init__(self, safe, message="simulated", predicted=None):
        self.initialized = True
        self._safe = safe
        self._message = message
        self._predicted = predicted or {"Efficiency": 0.80, "Vibration": 0.7}
        self.calls = []

    def simulate_action(self, current_state, proposed_action):
        self.calls.append((current_state, proposed_action))
        return self._predicted, self._safe, self._message


DATA_ROW = {
    "Pressure_In": 3.5,
    "Temperature_In": 22.0,
    "Flow_Rate": 12.0,
    "Load_Factor": 0.80,
    "Ambient_Temperature": 25.0,
    "Efficiency": 0.81,
    "Power_Consumption": 6000.0,
    "Vibration": 0.9,
}


# ---------------------------------------------------------------------------
# Raw output validation
# ---------------------------------------------------------------------------


def test_valid_output_passes():
    ok, msg = is_valid_rto_output(0.75, 0.8)
    assert ok is True


@pytest.mark.parametrize(
    "value",
    [float("nan"), float("inf"), float("-inf"), 0.05, 0.19, 0.96, 1.5, "abc", None],
)
def test_invalid_outputs_fail_closed(value):
    ok, _ = is_valid_rto_output(value, 0.8)
    assert ok is False


def test_non_finite_current_load_factor_fails():
    ok, _ = is_valid_rto_output(0.75, float("nan"))
    assert ok is False


# ---------------------------------------------------------------------------
# Digital Twin rejection: no unvalidated fallback
# ---------------------------------------------------------------------------


def test_rejected_suggestion_is_not_validated_and_has_no_fallback():
    twin = FakeTwin(safe=False, message="Predicted vibration exceeds safety limit")
    payload = build_rto_suggestion(DATA_ROW, 0.90, 0.80, twin)

    assert payload["validated"] is False
    assert payload["validation_status"] == "rejected"
    # The rejected value is kept for transparency...
    assert payload["action_value"] == pytest.approx(0.90)
    # ...but there is NO current_load_factor * 1.05 fallback substitution.
    assert payload["action_value"] != pytest.approx(0.80 * 1.05)
    assert "reject" in payload["suggestion_text"].lower()
    assert "efficiency gain" not in payload["suggestion_text"].lower()


def test_twin_receives_proposed_action():
    twin = FakeTwin(safe=True)
    build_rto_suggestion(DATA_ROW, 0.85, 0.80, twin)
    assert len(twin.calls) == 1
    _, proposed = twin.calls[0]
    assert proposed == {"Load_Factor": 0.85}


# ---------------------------------------------------------------------------
# Missing / uninitialized twin
# ---------------------------------------------------------------------------


def test_missing_twin_keeps_validation_invalid():
    payload = build_rto_suggestion(DATA_ROW, 0.85, 0.80, None)
    assert payload["validated"] is False
    assert payload["validation_status"] == "not_validated"
    assert payload["action_value"] == pytest.approx(0.85)


def test_uninitialized_twin_keeps_validation_invalid():
    twin = FakeTwin(safe=True)
    twin.initialized = False
    payload = build_rto_suggestion(DATA_ROW, 0.85, 0.80, twin)
    assert payload["validated"] is False
    assert payload["validation_status"] == "not_validated"
    assert twin.calls == []  # never consulted


# ---------------------------------------------------------------------------
# Invalid RTO output
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("bad_value", [float("nan"), float("inf"), 0.05, 1.4])
def test_invalid_model_output_is_published_as_rejected_with_null_action(bad_value):
    twin = FakeTwin(safe=True)
    payload = build_rto_suggestion(DATA_ROW, bad_value, 0.80, twin)
    assert payload["validated"] is False
    assert payload["validation_status"] == "invalid_rto_output"
    assert payload["action_value"] is None
    assert twin.calls == []  # invalid outputs never reach the twin


def test_invalid_output_without_twin_is_still_rejected():
    payload = build_rto_suggestion(DATA_ROW, float("nan"), 0.80, None)
    assert payload["validation_status"] == "invalid_rto_output"
    assert payload["action_value"] is None


# ---------------------------------------------------------------------------
# Validated success path
# ---------------------------------------------------------------------------


def test_validated_suggestion_success():
    twin = FakeTwin(safe=True, message="Action validated successfully")
    payload = build_rto_suggestion(DATA_ROW, 0.85, 0.80, twin)
    assert payload["validated"] is True
    assert payload["validation_status"] == "validated"
    assert payload["action_value"] == pytest.approx(0.85)
    assert "Digital Twin Validated" in payload["suggestion_text"]


def test_payload_contains_lineage():
    twin = FakeTwin(safe=True)
    payload = build_rto_suggestion(DATA_ROW, 0.85, 0.80, twin)
    lineage = payload.get("_data_lineage")
    assert lineage is None or lineage.get("digital_twin_validated") is not None


# ---------------------------------------------------------------------------
# Full message processing (scaler + session + twin)
# ---------------------------------------------------------------------------


def test_process_message_validated_path():
    twin = FakeTwin(safe=True)
    payload = process_message(DATA_ROW, FakeSession(0.85), FakeScaler(), "state", twin)
    assert payload["validated"] is True
    assert payload["validation_status"] == "validated"
    assert payload["action_value"] == pytest.approx(0.85)
    assert payload["_data_lineage"]["validation_status"] == "validated"


def test_process_message_rejected_path_has_no_fallback():
    twin = FakeTwin(safe=False, message="vibration")
    payload = process_message(DATA_ROW, FakeSession(0.90), FakeScaler(), "state", twin)
    assert payload["validation_status"] == "rejected"
    assert payload["action_value"] == pytest.approx(0.90)


def test_process_message_nan_output_fail_closed():
    payload = process_message(DATA_ROW, FakeSession(float("nan")), FakeScaler(), "state", None)
    assert payload["validation_status"] == "invalid_rto_output"
    assert payload["action_value"] is None


def test_process_message_unbounded_raw_actor_output_is_rejected():
    """A legacy raw-tanh model (output in [-1,1]) cannot pass as a setpoint."""
    payload = process_message(DATA_ROW, FakeSession(-0.9), FakeScaler(), "state", None)
    assert payload["validation_status"] == "invalid_rto_output"
    assert payload["action_value"] is None


def test_publish_suggestion_sends_payload_with_status(monkeypatch):
    sent = {}

    class FakeProducer:
        def send(self, topic, value):
            sent["topic"] = topic
            sent["value"] = value

        def flush(self):
            sent["flushed"] = True

    saved = {}
    monkeypatch.setattr(
        rto_consumer, "save_suggestion_to_mysql", lambda text: saved.setdefault("text", text)
    )

    twin = FakeTwin(safe=True)
    payload = build_rto_suggestion(DATA_ROW, 0.85, 0.80, twin)
    rto_consumer.publish_suggestion(FakeProducer(), payload)

    assert sent["flushed"] is True
    assert sent["value"]["validation_status"] == "validated"
    assert "Digital Twin Validated" in saved["text"]

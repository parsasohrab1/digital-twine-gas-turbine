"""
Branch-behavior edge tests for backend.core.validators.
Each test asserts the REAL validation outcome (accept/reject + message),
not just code execution.
"""
import pytest
from flask import Flask, request, jsonify

from backend.core.validators import (
    Validator,
    ValidationError,
    validate_request,
)


@pytest.fixture()
def app():
    app = Flask(__name__)
    app.config["TESTING"] = True
    return app


# ---------------------------------------------------------------- string

def test_validate_string_rejects_non_string():
    with pytest.raises(ValidationError) as e:
        Validator.validate_string(123, field_name="sensor")
    assert "sensor must be a string" in str(e.value)


def test_validate_string_rejects_over_max_length():
    with pytest.raises(ValidationError) as e:
        Validator.validate_string("x" * 256, max_length=255)
    assert "must not exceed 255" in str(e.value)


def test_validate_string_accepts_within_bounds_and_strips():
    assert Validator.validate_string("  pump  ") == "pump"


# ---------------------------------------------------------------- password

def test_validate_password_rejects_non_string():
    with pytest.raises(ValidationError) as e:
        Validator.validate_password(None)
    assert "Password must be a string" in str(e.value)


def test_validate_password_rejects_over_128():
    with pytest.raises(ValidationError) as e:
        Validator.validate_password("Aa1" * 50)  # 150 chars, valid alphabet
    assert "must not exceed 128" in str(e.value)


def test_validate_password_accepts_strong_password():
    assert Validator.validate_password("Strong1Pass") == "Strong1Pass"


# ---------------------------------------------------------------- number / integer

def test_validate_number_rejects_below_minimum():
    with pytest.raises(ValidationError) as e:
        Validator.validate_number(5, min_value=10, field_name="flow")
    assert "flow must be at least 10" in str(e.value)


def test_validate_number_accepts_boundary_minimum():
    assert Validator.validate_number(10, min_value=10) == 10.0


def test_validate_integer_rejects_below_minimum():
    with pytest.raises(ValidationError) as e:
        Validator.validate_integer(-1, min_value=0, field_name="page")
    assert "page must be at least 0" in str(e.value)


def test_validate_integer_rejects_above_maximum():
    with pytest.raises(ValidationError) as e:
        Validator.validate_integer(200, max_value=150, field_name="age")
    assert "age must not exceed 150" in str(e.value)


def test_validate_integer_accepts_boundary_maximum():
    assert Validator.validate_integer(150, max_value=150) == 150


# ---------------------------------------------------------------- boolean

def test_validate_boolean_rejects_unsupported_type():
    with pytest.raises(ValidationError) as e:
        Validator.validate_boolean(42, field_name="enabled")
    assert "enabled must be a boolean" in str(e.value)


def test_validate_boolean_accepts_uppercase_true_string():
    assert Validator.validate_boolean("TRUE") is True


def test_validate_boolean_accepts_zero_string():
    assert Validator.validate_boolean("0") is False


# ---------------------------------------------------------------- decorator

def test_validate_request_reads_args_location(app):
    @app.route("/search")
    @validate_request({"q": {"type": "string", "required": True}}, location="args")
    def search():
        return {"ok": True, "q": request.args.get("q")}

    client = app.test_client()
    r = client.get("/search?q=turbine")
    assert r.status_code == 200
    assert r.get_json()["q"] == "turbine"

    r = client.get("/search")  # missing required arg
    assert r.status_code == 400
    assert "q is required" in r.get_json()["details"]["q"]


def test_validate_request_reads_form_location(app):
    @app.route("/submit", methods=["POST"])
    @validate_request({"level": {"type": "number", "min": 0}}, location="form")
    def submit():
        return {"ok": True}

    client = app.test_client()
    r = client.post("/submit", data={"level": "87.5"})
    assert r.status_code == 200


def test_validate_request_rejects_invalid_location(app):
    @app.route("/bad", methods=["POST"])
    @validate_request({"x": {"type": "string"}}, location="headers")
    def bad():
        return {"ok": True}

    r = app.test_client().post("/bad")
    assert r.status_code == 500
    assert r.get_json()["error"] == "Invalid validation location"


def test_validate_request_number_type_path(app):
    @app.route("/num", methods=["POST"])
    @validate_request({"power": {"type": "number", "min": 0, "max": 8000}})
    def num():
        return {"ok": True}

    client = app.test_client()
    assert client.post("/num", json={"power": 7500}).status_code == 200
    r = client.post("/num", json={"power": 9000})
    assert r.status_code == 400
    assert "power must not exceed 8000" in r.get_json()["details"]["power"]
    r = client.post("/num", json={"power": "not-a-number"})
    assert r.status_code == 400
    assert "must be a number" in r.get_json()["details"]["power"]


def test_validate_request_enum_and_boolean_paths(app):
    @app.route("/mix", methods=["POST"])
    @validate_request({
        "mode": {"type": "enum", "allowed": ["auto", "manual"]},
        "verbose": {"type": "boolean"},
    })
    def mix():
        return {"ok": True}

    client = app.test_client()
    assert client.post("/mix", json={"mode": "auto", "verbose": "yes"}).status_code == 200
    r = client.post("/mix", json={"mode": "turbo"})
    assert r.status_code == 400
    assert "mode must be one of" in r.get_json()["details"]["mode"]
    r = client.post("/mix", json={"verbose": 3.14})
    assert r.status_code == 400
    assert "verbose must be a boolean" in r.get_json()["details"]["verbose"]


def test_validate_request_optional_field_absent_passes(app):
    @app.route("/opt", methods=["POST"])
    @validate_request({"note": {"type": "string", "required": False}})
    def opt():
        return {"ok": True}

    assert app.test_client().post("/opt", json={}).status_code == 200


def test_validate_request_password_type_path(app):
    @app.route("/pw", methods=["POST"])
    @validate_request({"password": {"type": "password"}})
    def pw():
        return {"ok": True}

    client = app.test_client()
    assert client.post("/pw", json={"password": "Good1Pass"}).status_code == 200
    r = client.post("/pw", json={"password": "weak"})
    assert r.status_code == 400
    assert "at least 8" in r.get_json()["details"]["password"]

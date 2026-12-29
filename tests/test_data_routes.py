"""
Unit tests for data routes.
"""

import pytest
import json
from unittest.mock import patch, MagicMock
from influxdb_client import InfluxDBClient
from backend.core.database import CompressorDatabase


class TestDataRoutes:
    """Test suite for data endpoints."""

    def test_get_live_data_success(self, client, auth_headers, mock_influxdb):
        """Test successfully getting live data from InfluxDB."""
        # Mock InfluxDB query response
        mock_record = MagicMock()
        mock_record.get_time.return_value.isoformat.return_value = "2024-01-01T00:00:00"
        mock_record.get_field.return_value = "Pressure_In"
        mock_record.get_value.return_value = 3.5
        
        mock_table = MagicMock()
        mock_table.records = [mock_record]
        
        mock_influxdb["query_api"].query.return_value = [mock_table]
        
        headers = auth_headers()
        with patch("backend.api.routes.data_routes.InfluxDBClient") as mock_client:
            mock_instance = MagicMock()
            mock_instance.__enter__.return_value = mock_instance
            mock_instance.query_api.return_value.query.return_value = [mock_table]
            mock_client.return_value = mock_instance

            response = client.get("/api/data/get_live_data", headers=headers)
        
        assert response.status_code == 200
        data = json.loads(response.data)
        assert isinstance(data, list)

    def test_get_live_data_influxdb_error(self, client, auth_headers):
        """Test handling InfluxDB errors."""
        headers = auth_headers()
        with patch("backend.api.routes.data_routes.InfluxDBClient") as mock_client:
            mock_client.side_effect = Exception("Connection error")

            response = client.get("/api/data/get_live_data", headers=headers)
            
            assert response.status_code == 500
            data = json.loads(response.data)
            assert "error" in data

    def test_get_all_data_success(self, client, auth_headers, mock_db):
        """Test successfully getting all data from database."""
        mock_data = [
            {"Time": 1, "Pressure_In": 3.5, "Temperature_In": 20.0},
            {"Time": 2, "Pressure_In": 3.6, "Temperature_In": 21.0},
        ]
        
        with patch.object(CompressorDatabase, "connect") as mock_connect, \
             patch.object(CompressorDatabase, "load_data") as mock_load:
            mock_connect.return_value = True
            mock_load.return_value = True
            
            db = CompressorDatabase(
                host="localhost",
                port=3307,
                user="test",
                password="test",
                database="test",
            )
            db._data = mock_data
            
            with patch("backend.api.routes.data_routes.CompressorDatabase") as mock_db_class:
                mock_db_class.return_value = db
                
                response = client.get("/api/data/get_all_data", headers=auth_headers())
                
                assert response.status_code == 200
                data = json.loads(response.data)
                assert len(data) == 2

    def test_get_all_data_connection_error(self, client, auth_headers):
        """Test handling database connection errors."""
        with patch.object(CompressorDatabase, "connect") as mock_connect:
            mock_connect.return_value = False
            
            with patch("backend.api.routes.data_routes.CompressorDatabase") as mock_db_class:
                mock_db_class.return_value.connect.return_value = False
                
                response = client.get("/api/data/get_all_data", headers=auth_headers())
                
                assert response.status_code == 503

    def test_get_latest_validated_data_success(self, client, auth_headers, mock_influxdb):
        """Test getting latest validated DVR data."""
        mock_record = MagicMock()
        mock_record.values = {"_time": "2024-01-01T00:00:00", "Pressure_In": 3.5}
        
        mock_table = MagicMock()
        mock_table.records = [mock_record]
        
        mock_influxdb["query_api"].query.return_value = [mock_table]
        
        with patch("backend.api.routes.data_routes.InfluxDBClient") as mock_client:
            mock_instance = MagicMock()
            mock_instance.__enter__.return_value = mock_instance
            mock_instance.query_api.return_value.query.return_value = [mock_table]
            mock_client.return_value = mock_instance

            response = client.get("/api/data/dvr/latest?limit=10", headers=auth_headers())
        
        assert response.status_code == 200
        data = json.loads(response.data)
        assert isinstance(data, list)

    def test_get_latest_validated_data_custom_limit(self, client, auth_headers, mock_influxdb):
        """Test getting validated data with custom limit."""
        mock_table = MagicMock()
        mock_table.records = []
        mock_influxdb["query_api"].query.return_value = [mock_table]
        
        with patch("backend.api.routes.data_routes.InfluxDBClient") as mock_client:
            mock_instance = MagicMock()
            mock_instance.__enter__.return_value = mock_instance
            mock_instance.query_api.return_value.query.return_value = [mock_table]
            mock_client.return_value = mock_instance

            response = client.get("/api/data/dvr/latest?limit=50", headers=auth_headers())
        
        assert response.status_code == 200

    def test_get_latest_validated_data_invalid_limit(self, client, auth_headers, mock_influxdb):
        """Test handling invalid limit parameter."""
        mock_table = MagicMock()
        mock_table.records = []
        mock_influxdb["query_api"].query.return_value = [mock_table]
        
        with patch("backend.api.routes.data_routes.InfluxDBClient") as mock_client:
            mock_instance = MagicMock()
            mock_instance.__enter__.return_value = mock_instance
            mock_instance.query_api.return_value.query.return_value = [mock_table]
            mock_client.return_value = mock_instance

            response = client.get("/api/data/dvr/latest?limit=999", headers=auth_headers())
        
        assert response.status_code == 200  # Should default to 10

    def test_get_latest_validated_data_influxdb_error(self, client, auth_headers):
        """Test handling InfluxDB API errors."""
        from influxdb_client.rest import ApiException
        
        with patch("backend.api.routes.data_routes.InfluxDBClient") as mock_client:
            mock_instance = MagicMock()
            mock_instance.__enter__.return_value = mock_instance
            mock_instance.query_api.side_effect = ApiException(status=503)
            mock_client.return_value = mock_instance
            
            response = client.get("/api/data/dvr/latest", headers=auth_headers())
            
            assert response.status_code == 503

def test_replay_snapshot_only_finite_readings(client, monkeypatch):
    from datetime import datetime, timezone
    from unittest.mock import MagicMock, patch

    monkeypatch.setenv("SGT400_PUBLIC_READONLY_DEMO", "true")
    monkeypatch.setenv("OPCUA_PHYSICAL_WRITE_ENABLED", "false")
    now = datetime.now(timezone.utc)
    valid = MagicMock()
    valid.get_field.return_value = "Pressure_In"
    valid.get_time.return_value = now
    valid.get_value.return_value = 3.5
    missing = MagicMock()
    missing.get_field.return_value = "Temperature_In"
    missing.get_value.return_value = float("nan")
    table = MagicMock()
    table.records = [valid, missing]
    with patch("backend.api.routes.data_routes.InfluxDBClient") as influx:
        influx.return_value.__enter__.return_value.query_api.return_value.query.return_value = [table]
        result = client.get("/api/data/real-time")
    assert result.status_code == 200
    payload = result.get_json()
    assert payload["simulation"] is True
    assert payload["signals"] == {"Pressure_In": 3.5}
    assert payload["status"] == "available"


def test_replay_snapshot_empty_never_fabricates(client, monkeypatch):
    from unittest.mock import patch

    monkeypatch.setenv("SGT400_PUBLIC_READONLY_DEMO", "true")
    monkeypatch.setenv("OPCUA_PHYSICAL_WRITE_ENABLED", "false")
    with patch("backend.api.routes.data_routes.InfluxDBClient") as influx:
        influx.return_value.__enter__.return_value.query_api.return_value.query.return_value = []
        result = client.get("/api/data/real-time")
    assert result.status_code == 200
    assert result.get_json()["signals"] == {}
    assert result.get_json()["status"] == "unavailable"


def test_series_preserves_record_values_and_ignores_nan(client, monkeypatch):
    from datetime import datetime, timezone
    from unittest.mock import MagicMock, patch
    monkeypatch.setenv("SGT400_PUBLIC_READONLY_DEMO", "true")
    monkeypatch.setenv("OPCUA_PHYSICAL_WRITE_ENABLED", "false")
    valid = MagicMock()
    valid.get_value.return_value = 0.0
    valid.get_time.return_value = datetime.now(timezone.utc)
    missing = MagicMock()
    missing.get_value.return_value = float("nan")
    table = MagicMock(records=[valid, missing])
    with patch("backend.api.routes.data_routes.InfluxDBClient") as influx:
        influx.return_value.__enter__.return_value.query_api.return_value.query.return_value = [table]
        result = client.get("/api/data/series?field=Pressure_In")
    assert result.status_code == 200
    assert result.get_json()["simulation"] is True
    assert [r["value"] for r in result.get_json()["records"]] == [0.0]


def test_series_rejects_injection_and_auth_when_physical_enabled(client, monkeypatch):
    monkeypatch.setenv("SGT400_PUBLIC_READONLY_DEMO", "true")
    monkeypatch.setenv("OPCUA_PHYSICAL_WRITE_ENABLED", "false")
    assert client.get("/api/data/series?field=%22%29").status_code == 400
    monkeypatch.setenv("OPCUA_PHYSICAL_WRITE_ENABLED", "true")
    assert client.get("/api/data/series").status_code == 401
    assert client.get("/api/data/operations").status_code == 401

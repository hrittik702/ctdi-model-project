"""Unit tests for FastAPI dataset-backed endpoints in api.py."""

import pytest
from fastapi.testclient import TestClient

from api import app

client = TestClient(app)


def test_root_endpoint():
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["stations_loaded"] == 16
    assert data["windows_indexed"] == 418992
    assert data["calendar_windows_total"] == 420496
    assert data["default_configuration"] == "hk-b"
    assert data["models_implemented"] is False


def test_health_endpoint():
    response = client.get("/api/health?station=CW")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["station_code"] == "CW"
    assert data["total_stations"] == 16
    assert data["default_config_id"] == "hk-b"
    assert data["model_trained"] is False


def test_stations_catalog_endpoint():
    response = client.get("/api/stations")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["total"] == 16
    stations = data["stations"]
    assert len(stations) == 16

    codes = [s["code"] for s in stations]
    assert "CW" in codes
    assert "CB" in codes
    assert "TMN" in codes

    # Check structure of station item
    cw = next(s for s in stations if s["code"] == "CW")
    assert cw["name"] == "Central / Western"
    assert cw["type"] == "General"
    assert cw["station_id"] == 80
    assert abs(cw["lat"] - 22.2848) < 0.01
    assert "train_empirical_means" in cw
    assert cw["train_empirical_means"]["PM2.5"] > 0


def test_metadata_endpoint():
    # Default configuration is hk-b (11 active channels + 13 canonical source channels)
    res_cw = client.get("/api/metadata?station=CW")
    assert res_cw.status_code == 200
    data_cw = res_cw.json()
    assert data_cw["station_code"] == "CW"
    assert data_cw["station_type"] == "General"
    assert data_cw["active_config_id"] == "hk-b"
    assert len(data_cw["channels"]) == 11
    assert len(data_cw["canonical_source_channels"]) == 13

    # Roadside station CB under explicit 13-channel hk-c configuration
    res_cb = client.get("/api/metadata?station=CB&config_id=hk-c")
    assert res_cb.status_code == 200
    data_cb = res_cb.json()
    assert data_cb["station_code"] == "CB"
    assert data_cb["station_type"] == "Roadside"
    assert data_cb["district"] == "Wan Chai"
    assert data_cb["active_config_id"] == "hk-c"
    assert len(data_cb["channels"]) == 13


def test_samples_endpoint_station_specificity_and_nan_serialization():
    # Causeway Bay (CB) window 0 contains natural NaNs on PM2.5 -> must serialize cleanly as None/null!
    res_cb0 = client.get("/api/samples/0?station=CB")
    assert res_cb0.status_code == 200
    data_cb0 = res_cb0.json()
    cb0_pm25 = data_cb0["pollutants"]["PM2.5"]["actual"]
    cb0_mask = data_cb0["pollutants"]["PM2.5"]["observed_mask"]
    assert None in cb0_pm25
    for val, m in zip(cb0_pm25, cb0_mask):
        assert (val is None) == (m == 0)

    # Fetch window 1797 for Central / Western (CW) and Causeway Bay (CB)
    res_cw = client.get("/api/samples/1797?station=CW")
    assert res_cw.status_code == 200
    data_cw = res_cw.json()
    assert data_cw["station_code"] == "CW"
    assert data_cw["sample_idx"] == 1797
    assert data_cw["timezone"] == "Asia/Hong_Kong"
    assert data_cw["is_synthetic_preview"] is False
    assert len(data_cw["hours"]) == 24
    assert len(data_cw["timestamps"]) == 24
    assert "PM2.5" in data_cw["pollutants"]

    cw_pm25 = data_cw["pollutants"]["PM2.5"]["actual"]
    assert len(cw_pm25) == 24

    res_cb = client.get("/api/samples/1797?station=CB")
    assert res_cb.status_code == 200
    data_cb = res_cb.json()
    assert data_cb["station_code"] == "CB"
    cb_pm25 = data_cb["pollutants"]["PM2.5"]["actual"]
    assert len(cb_pm25) == 24
    assert cw_pm25 != cb_pm25, "Station CW and CB returned identical data! Data must be station-specific."


def test_samples_endpoint_buffer_boundary():
    # Window 18390 falls within purged leakage buffer (buffer_train_val):
    # Must NOT silently return adjacent train window 18384; must return explicit 404 client error!
    res_buf = client.get("/api/samples/18390?station=CW")
    assert res_buf.status_code == 404
    detail = res_buf.json()["detail"]
    assert detail["error_code"] == "PURGED_BUFFER_WINDOW"
    assert detail["temporal_split"] == "buffer_train_val"
    assert detail["nearest_retained_before"] == 18384
    assert detail["nearest_retained_after"] == 18432

    # Adjacent retained boundary windows must succeed with authoritative timestamps
    res_train_end = client.get("/api/samples/18384?station=CW")
    assert res_train_end.status_code == 200
    assert res_train_end.json()["temporal_split"] == "train"
    assert res_train_end.json()["window_start"] == "2021-02-05 00:00:00"

    res_val_start = client.get("/api/samples/18432?station=CW")
    assert res_val_start.status_code == 200
    assert res_val_start.json()["temporal_split"] == "val"
    assert res_val_start.json()["window_start"] == "2021-02-07 00:00:00"

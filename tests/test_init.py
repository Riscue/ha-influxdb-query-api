"""
Tests for resolving the InfluxDB connection settings.
"""
from unittest.mock import Mock

from custom_components.influxdb_query_api import resolve_influxdb_conf


def _hass(*entries):
    hass = Mock()
    hass.config_entries.async_entries.return_value = list(entries)
    return hass


def _entry(data, disabled_by=None):
    return Mock(data=data, disabled_by=disabled_by)


V2_ENTRY_DATA = {
    "api_version": "2",
    "url": "http://127.0.0.1:8086",
    "token": "entry-token",
    "organization": "home",
    "bucket": "homeassistant",
    "verify_ssl": False,
}

YAML_CONF = {"host": "127.0.0.1", "token": "yaml-token", "bucket": "yaml-bucket"}


class TestResolveInfluxDBConf:
    def test_prefers_v2_config_entry(self):
        hass = _hass(_entry(V2_ENTRY_DATA))

        assert resolve_influxdb_conf(hass, YAML_CONF) == V2_ENTRY_DATA
        hass.config_entries.async_entries.assert_called_once_with("influxdb")

    def test_skips_v1_and_disabled_entries(self):
        hass = _hass(
            _entry({"api_version": "1", "host": "x"}),
            _entry(V2_ENTRY_DATA, disabled_by="user"),
        )

        assert resolve_influxdb_conf(hass, YAML_CONF) == YAML_CONF

    def test_falls_back_to_legacy_yaml(self):
        assert resolve_influxdb_conf(_hass(), YAML_CONF) == YAML_CONF

    def test_yaml_with_connection_keys_stripped_is_ignored(self):
        """HA 2026.x removes connection keys from the YAML block, leaving only filters."""
        stripped = {"include": {"entity_globs": ["sensor.*"]}}

        assert resolve_influxdb_conf(_hass(), stripped) is None


class TestInfluxDBQueryView:
    async def test_invalid_time_value_returns_400(self):
        """Validation errors are reported as 400, not 500 (issue #2)."""
        from custom_components.influxdb_query_api import InfluxDBQueryView

        view = InfluxDBQueryView(_hass(_entry(V2_ENTRY_DATA)), {})
        request = Mock(query={"start": '-1h) |> to(bucket: "other"', "end": "now()"})

        response = await view.get(request, "sensor.x")

        assert response.status == 400
        assert b"Invalid time value" in response.body

    async def test_missing_config_returns_503(self):
        from custom_components.influxdb_query_api import InfluxDBQueryView

        view = InfluxDBQueryView(_hass(), {})

        response = await view.get(Mock(query={}), "sensor.x")

        assert response.status == 503

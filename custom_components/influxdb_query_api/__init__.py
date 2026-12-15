from http import HTTPStatus

import homeassistant.helpers.config_validation as cv
from homeassistant.components import http
from homeassistant.core import HomeAssistant
from homeassistant.helpers.typing import ConfigType

from .influxdb_service import run_flux_query

DOMAIN = "influxdb_query_api"
INFLUXDB_CONF_DOMAIN = "influxdb"

CONFIG_SCHEMA = cv.empty_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType):
    yaml_conf = config.get(INFLUXDB_CONF_DOMAIN) or {}
    hass.http.register_view(InfluxDBQueryView(hass, yaml_conf))
    return True


def resolve_influxdb_conf(hass: HomeAssistant, yaml_conf: dict) -> dict | None:
    """Return InfluxDB v2 connection settings.

    Since HA 2026.x the core InfluxDB integration keeps its connection settings
    in a config entry and strips them from the `influxdb:` YAML block. Prefer the
    entry and fall back to YAML for older HA versions.
    """
    for entry in hass.config_entries.async_entries(INFLUXDB_CONF_DOMAIN):
        if entry.disabled_by is None and entry.data.get("api_version") == "2":
            return dict(entry.data)

    if yaml_conf.get("token"):
        return yaml_conf

    return None


class InfluxDBQueryView(http.HomeAssistantView):
    url = f"/api/{DOMAIN}/query/{{entity_id}}"
    name = f"api:{DOMAIN}"
    requires_auth = True

    def __init__(self, hass: HomeAssistant, yaml_conf: dict):
        self.hass = hass
        self.yaml_conf = yaml_conf

    async def get(self, request, entity_id):
        conf = resolve_influxdb_conf(self.hass, self.yaml_conf)
        if conf is None:
            return self.json_message(
                "No InfluxDB v2 configuration found", HTTPStatus.SERVICE_UNAVAILABLE
            )

        start = request.query.get("start", "-1h")
        end = request.query.get("end", "now()")
        every = request.query.get("every")
        fn = request.query.get("fn")

        try:
            data = await run_flux_query(conf, entity_id, start, end, every, fn)
        except ValueError as e:
            return self.json_message(str(e), HTTPStatus.BAD_REQUEST)
        return self.json(data)

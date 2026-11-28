"""Sensors."""

from __future__ import annotations

from datetime import datetime, timezone

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .entity import SiteEntity, SummaryEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities) -> None:
    manager = entry.runtime_data
    entities: list = [ProblemsSensor(manager, entry.entry_id, "problems")]
    for site_id in manager.sites:
        entities += [
            LastReportSensor(manager, site_id, "last_report"),
            WordPressVersionSensor(manager, site_id, "wordpress_version"),
            LatestWordPressSensor(manager, site_id, "latest_wordpress"),
            PhpVersionSensor(manager, site_id, "php_version"),
            LatestPhpSensor(manager, site_id, "latest_php"),
            PhpSupportSensor(manager, site_id, "php_support"),
            UpdatesSensor(manager, site_id, "updates"),
        ]
    async_add_entities(entities)


class LastReportSensor(SiteEntity, SensorEntity):
    _attr_name = "Last report"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> datetime | None:
        seen = self.record.get("last_seen")
        return datetime.fromtimestamp(seen, tz=timezone.utc) if seen else None


class _RecordSensor(SiteEntity, SensorEntity):
    """A sensor that shows one stored value."""

    _key: str

    @property
    def native_value(self) -> str | None:
        return self.record.get(self._key)


class WordPressVersionSensor(_RecordSensor):
    _attr_name = "WordPress version"
    _attr_icon = "mdi:wordpress"
    _key = "wp"


class LatestWordPressSensor(_RecordSensor):
    _attr_name = "Latest WordPress"
    _attr_icon = "mdi:tag-arrow-up-outline"
    _key = "wp_latest"


class PhpVersionSensor(_RecordSensor):
    _attr_name = "PHP version"
    _attr_icon = "mdi:language-php"
    _key = "php"


class LatestPhpSensor(_RecordSensor):
    _attr_name = "Latest PHP patch"
    _attr_icon = "mdi:tag-arrow-up-outline"
    _key = "php_latest"


class PhpSupportSensor(_RecordSensor):
    _attr_name = "PHP support"
    _attr_icon = "mdi:shield-check-outline"
    _key = "php_status"


class UpdatesSensor(_RecordSensor):
    _attr_name = "Pending updates"
    _attr_icon = "mdi:update"
    _key = "updates"

    @property
    def extra_state_attributes(self) -> dict:
        return {k: self.record.get(k) for k in ("core_update", "plugin_updates", "theme_updates")}


class ProblemsSensor(SummaryEntity, SensorEntity):
    """Number of sites that are not reporting or run unsupported PHP."""

    _attr_name = "Problems"
    _attr_icon = "mdi:web"

    @property
    def native_value(self) -> int:
        return self.manager.summary()["problem_count"]

    @property
    def extra_state_attributes(self) -> dict:
        summary = self.manager.summary()
        summary.pop("problem_count")
        return summary

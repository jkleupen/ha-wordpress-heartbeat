"""Binary sensors."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .entity import SiteEntity
from .parser import has_php_problem, has_updates


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities) -> None:
    manager = entry.runtime_data
    entities: list = []
    for site_id in manager.sites:
        entities += [
            ReportingSensor(manager, site_id, "reporting"),
            UpdateAvailableSensor(manager, site_id, "update_available"),
            PhpProblemSensor(manager, site_id, "php_problem"),
        ]
    async_add_entities(entities)


class ReportingSensor(SiteEntity, BinarySensorEntity):
    _attr_name = "Reporting"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    @property
    def is_on(self) -> bool | None:
        return not self.record["offline"] if "offline" in self.record else None


class UpdateAvailableSensor(SiteEntity, BinarySensorEntity):
    _attr_name = "Update available"
    _attr_device_class = BinarySensorDeviceClass.UPDATE

    @property
    def is_on(self) -> bool | None:
        return has_updates(self.record) if "updates" in self.record else None


class PhpProblemSensor(SiteEntity, BinarySensorEntity):
    _attr_name = "PHP problem"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool | None:
        return has_php_problem(self.record) if "php_status" in self.record else None

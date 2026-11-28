"""Base entities."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, TITLE
from .manager import HeartbeatManager


class _ManagedEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, manager: HeartbeatManager) -> None:
        self.manager = manager

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.manager.async_add_listener(self.async_write_ha_state))


class SiteEntity(_ManagedEntity):
    """An entity that belongs to one site."""

    def __init__(self, manager: HeartbeatManager, site_id: str, key: str) -> None:
        super().__init__(manager)
        self.site_id = site_id
        self._attr_unique_id = f"{site_id}_{key}"
        domains = manager.sites[site_id].get("domains") or []
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, site_id)},
            name=manager.name(site_id),
            manufacturer="WordPress",
            configuration_url=f"https://{domains[0]}" if domains else None,
        )

    @property
    def record(self) -> dict:
        return self.manager.records.get(self.site_id, {})


class SummaryEntity(_ManagedEntity):
    """An entity that covers every site."""

    def __init__(self, manager: HeartbeatManager, entry_id: str, key: str) -> None:
        super().__init__(manager)
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry_id)}, name=TITLE)

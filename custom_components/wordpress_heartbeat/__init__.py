"""WordPress Site Heartbeat: monitor sites that post their status to a webhook."""

from __future__ import annotations

from http import HTTPStatus

from aiohttp import web
import voluptuous as vol

from homeassistant.components import webhook
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ConfigEntryNotReady, ServiceValidationError
from homeassistant.helpers import device_registry as dr

from .const import CONF_SITES, CONF_WEBHOOK_ID, DOMAIN, SERVICE_REPORT, TITLE
from .manager import HeartbeatManager

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]

REPORT_SCHEMA = vol.Schema({vol.Required("payload"): dict})


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    manager = HeartbeatManager(hass, entry)
    webhook_id = entry.options[CONF_WEBHOOK_ID]

    async def handle_webhook(
        hass: HomeAssistant, webhook_id: str, request: web.Request
    ) -> web.Response:
        try:
            payload = await request.json()
        except ValueError:
            return web.Response(status=HTTPStatus.BAD_REQUEST)
        if not await manager.async_process(payload):
            return web.Response(status=HTTPStatus.BAD_REQUEST)
        return web.Response(status=HTTPStatus.OK)

    await manager.async_start()
    try:
        webhook.async_register(
            hass,
            DOMAIN,
            TITLE,
            webhook_id,
            handle_webhook,
            local_only=False,
            allowed_methods=["POST"],
        )
    except ValueError as err:
        await manager.async_stop()
        raise ConfigEntryNotReady(
            "The webhook ID is already in use. Turn off the automation that uses it."
        ) from err

    entry.runtime_data = manager

    async def handle_report(call: ServiceCall) -> None:
        if not await manager.async_process(call.data["payload"]):
            raise ServiceValidationError("The payload has no usable 'site' field")

    hass.services.async_register(DOMAIN, SERVICE_REPORT, handle_report, schema=REPORT_SCHEMA)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    # Unregister using the ID that was registered, even if the options just changed.
    manager: HeartbeatManager = entry.runtime_data
    webhook.async_unregister(hass, manager.webhook_id)
    hass.services.async_remove(DOMAIN, SERVICE_REPORT)
    await manager.async_stop()
    return True


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: ConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Allow deleting a site from its device page."""
    ids = {ident for domain, ident in device.identifiers if domain == DOMAIN}
    if entry.entry_id in ids:
        return False  # the summary device stays
    sites = {k: v for k, v in entry.options.get(CONF_SITES, {}).items() if k not in ids}
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_SITES: sites}
    )
    return True

"""State, persistence, offline detection and events."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store

from .const import (
    CONF_OFFLINE_HOURS,
    CONF_SITES,
    CONF_WEBHOOK_ID,
    DEFAULT_OFFLINE_HOURS,
    DOMAIN,
    EVENT_NEW_SITE,
    EVENT_OFFLINE,
    EVENT_ONLINE,
    EVENT_PHP,
    EVENT_UPDATES,
    MAX_PENDING,
    PHP_BAD_STATUSES,
    STARTUP_GRACE_MINUTES,
)
from .parser import (
    domain_of,
    has_php_problem,
    has_updates,
    normalize_domain,
    parse_payload,
    updates_by_site,
)


class HeartbeatManager:
    """Keeps what every site last reported."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.webhook_id: str = entry.options[CONF_WEBHOOK_ID]
        self.sites: dict[str, dict] = dict(entry.options.get(CONF_SITES, {}))
        self.offline_hours = int(entry.options.get(CONF_OFFLINE_HOURS, DEFAULT_OFFLINE_HOURS))
        self.records: dict[str, dict] = {}
        self.pending: dict[str, dict] = {}
        self._store: Store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self._listeners: list[Callable[[], None]] = []
        self._unsub: Callable[[], None] | None = None
        self._started = time.time()

    async def async_start(self) -> None:
        data = await self._store.async_load() or {}
        self.records = {k: v for k, v in data.get("records", {}).items() if k in self.sites}
        self.pending = data.get("pending", {})
        # Apply reports from domains that have been approved since they arrived.
        for domain in list(self.pending):
            if (site_id := self.find(domain)) is not None:
                item = self.pending.pop(domain)
                self._apply(site_id, item["payload"], item["seen"])
        await self._async_save()
        self._unsub = async_track_time_interval(
            self.hass, self._async_check, timedelta(minutes=5)
        )

    async def async_stop(self) -> None:
        if self._unsub:
            self._unsub()
            self._unsub = None
        await self._async_save()

    async def async_dismiss(self, domain: str) -> None:
        """Forget a domain that is waiting for approval."""
        self.pending.pop(domain, None)
        await self._async_save()
        self._notify()

    async def _async_save(self) -> None:
        await self._store.async_save({"records": self.records, "pending": self.pending})

    @callback
    def async_add_listener(self, update: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(update)
        return lambda: self._listeners.remove(update)

    def _notify(self) -> None:
        for update in list(self._listeners):
            update()

    def find(self, domain: str) -> str | None:
        wanted = normalize_domain(domain)
        for site_id, site in self.sites.items():
            if wanted in (normalize_domain(d) for d in site.get("domains", [])):
                return site_id
        return None

    def name(self, site_id: str) -> str:
        return self.sites[site_id]["name"]

    async def async_process(self, payload: Any) -> bool:
        """Handle one report. Returns False if it is not usable."""
        domain = domain_of(payload)
        if not domain:
            return False
        now = time.time()
        if (site_id := self.find(domain)) is None:
            is_new = domain not in self.pending
            if is_new and len(self.pending) >= MAX_PENDING:
                return False
            self.pending[domain] = {"payload": payload, "seen": now}
            if is_new:
                self.hass.bus.async_fire(EVENT_NEW_SITE, {"domain": domain})
        else:
            self._apply(site_id, payload, now)
        await self._async_save()
        self._notify()
        return True

    def _apply(self, site_id: str, payload: dict, seen: float) -> None:
        old = self.records.get(site_id, {})
        new = {**old, **parse_payload(payload), "last_seen": seen, "offline": False}
        self.records[site_id] = new
        base = {"site_id": site_id, "name": self.name(site_id)}

        if old.get("offline"):
            minutes = int((seen - old["last_seen"]) // 60)
            self.hass.bus.async_fire(EVENT_ONLINE, {**base, "down_minutes": minutes})
        if has_php_problem(new) and new["php_status"] != old.get("php_status"):
            self.hass.bus.async_fire(
                EVENT_PHP,
                {
                    **base,
                    "status": new["php_status"],
                    "php_version": new.get("php"),
                    "php_latest": new.get("php_latest"),
                },
            )
        if has_updates(new) and new.get("updates") != old.get("updates"):
            self.hass.bus.async_fire(
                EVENT_UPDATES,
                {**base, "updates": new["updates"], "message": self.updates_message()},
            )

    async def _async_check(self, _now: Any = None) -> None:
        now = time.time()
        if now - self._started < STARTUP_GRACE_MINUTES * 60:
            return
        changed = False
        for site_id, record in self.records.items():
            if record.get("offline"):
                continue
            if now - record["last_seen"] <= self.offline_hours * 3600:
                continue
            record["offline"] = True
            changed = True
            self.hass.bus.async_fire(
                EVENT_OFFLINE,
                {"site_id": site_id, "name": self.name(site_id), "last_seen": record["last_seen"]},
            )
        if changed:
            await self._async_save()
            self._notify()

    def updates_message(self) -> str:
        return updates_by_site(
            [
                (self.name(site_id), record["updates"])
                for site_id, record in self.records.items()
                if has_updates(record)
            ]
        )

    def summary(self) -> dict:
        def names(test: Callable[[dict], bool]) -> list[str]:
            return sorted(self.name(i) for i, r in self.records.items() if test(r))

        offline = names(lambda r: bool(r.get("offline")))
        php_problem = names(lambda r: r.get("php_status") in PHP_BAD_STATUSES)
        return {
            "problem_count": len(set(offline) | set(php_problem)),
            "offline": offline,
            "php_problem": php_problem,
            "php_patch_available": names(lambda r: r.get("php_status") == "patch_available"),
            "updates": names(has_updates),
            "updates_message": self.updates_message(),
            "waiting_for_approval": sorted(self.pending),
        }

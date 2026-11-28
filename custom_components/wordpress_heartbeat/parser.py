"""Turn a site report into values. No Home Assistant imports."""

from __future__ import annotations

from typing import Any

from .const import PHP_ALERT_STATUSES


def _text(value: Any, limit: int = 100) -> str:
    return str(value or "").strip()[:limit]


def _items(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [text for item in value[:100] if (text := _text(item))]


def normalize_domain(value: Any) -> str:
    """Lower case, without "www."."""
    return str(value or "").strip().lower().removeprefix("www.")[:100]


def domain_of(payload: Any) -> str:
    """Return the site domain from a payload, or an empty string."""
    if not isinstance(payload, dict):
        return ""
    return normalize_domain(payload.get("site"))


def describe_updates(core: str, plugins: list[str], themes: list[str]) -> str:
    """One line describing pending updates, or "none"."""
    parts: list[str] = []
    if core:
        parts.append(f"WordPress {core}")
    for label, items in (("plugin", plugins), ("theme", themes)):
        if items:
            plural = "s" if len(items) > 1 else ""
            parts.append(f"{len(items)} {label}{plural}: {', '.join(items)}")
    return "; ".join(parts)[:250] or "none"


def parse_payload(payload: dict) -> dict:
    """Return the values carried by one report.

    Values the site could not look up are left out, so the previous value is
    kept and the same alert is not raised again after a failed check.
    """
    values: dict[str, Any] = {}
    for key, source in (
        ("wp", "wp"),
        ("php", "php"),
        ("wp_latest", "wp_latest"),
        ("php_latest", "php_latest"),
    ):
        if text := _text(payload.get(source)):
            values[key] = text
    if (status := _text(payload.get("php_status"))) and status != "unknown":
        values["php_status"] = status
    if "plugin_updates" in payload or "core_update" in payload:
        core = _text(payload.get("core_update"))
        plugins = _items(payload.get("plugin_updates"))
        themes = _items(payload.get("theme_updates"))
        values.update(
            core_update=core,
            plugin_updates=plugins,
            theme_updates=themes,
            updates=describe_updates(core, plugins, themes),
        )
    return values


def has_updates(record: dict) -> bool:
    return record.get("updates") not in (None, "none")


def has_php_problem(record: dict) -> bool:
    return record.get("php_status") in PHP_ALERT_STATUSES


def updates_by_site(items: list[tuple[str, str]]) -> str:
    """One line per site with pending updates."""
    return "\n".join(f"{name}: {updates}" for name, updates in sorted(items))

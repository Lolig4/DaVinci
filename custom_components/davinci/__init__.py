"""Integration for DaVinci Timetable information."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN

PLATFORMS = ["number", "sensor"]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Davinci from a config entry."""
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = entry.data

    # Register update listener so option changes (e.g. week_offset set by the
    # Number entity) will trigger the update flow defined in update_listener.
    entry.add_update_listener(update_listener)

    # Forward the setup to the sensor platform
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Handle options update.

    Instead of reloading the whole config entry (which can be heavy and may
    cause repeated reloads), request the timetable sensor to update its state
    immediately. We look up the sensor entity by its unique_id and call the
    `homeassistant.update_entity` service for that entity.
    """
    registry = er.async_get(hass)
    # The sensor's unique_id is set to f"{entry.entry_id}-timetable"
    entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}-timetable")
    if entity_id:
        # Call update_entity for the sensor; blocking=True to wait for completion
        await hass.services.async_call(
            "homeassistant",
            "update_entity",
            {"entity_id": entity_id},
            blocking=True,
        )

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
    return unload_ok

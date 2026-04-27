"""DaVinci Number platform to set week offset."""

from __future__ import annotations

import logging

from homeassistant.components.number import NumberEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    """Set up DaVinci number platform."""
    async_add_entities([DavinciNumber(hass, entry)])


class DavinciNumber(NumberEntity):
    """Representation of a number entity to set week offset."""

    def __init__(self, hass: HomeAssistant, config_entry: ConfigEntry) -> None:
        """Initialize the number entity."""
        self.hass = hass
        self._entry = config_entry

        self._attr_has_entity_name = True
        self._attr_name = "DaVinci Week Offset"
        self._attr_unique_id = f"{config_entry.entry_id}-week-offset"
        self._attr_native_value = int(self._entry.options.get("week_offset", 0))
        self._attr_native_min_value = -12
        self._attr_native_max_value = 12
        self._attr_native_step = 1
        self._attr_should_poll = False

    async def async_set_native_value(self, value: int) -> None:
        """Set new value from UI/service and persist it."""
        # Only persist when the value actually changes to avoid triggering
        # repeated update events / reloads.
        current = int(self._entry.options.get("week_offset", 0))
        new_value = int(value)
        if new_value == current:
            # Still update local state so the UI reflects the value immediately
            self._attr_native_value = new_value
            self.async_write_ha_state()
            return

        # Persist the week offset into the config entry options so other
        # platforms (the sensor) can read the value. This will trigger any
        # registered update listeners for this config entry.
        new_options = {**self._entry.options}
        new_options["week_offset"] = new_value

        # async_update_entry is a synchronous helper (returns None/bool), not a
        # coroutine — do not await it.
        self.hass.config_entries.async_update_entry(self._entry, options=new_options)

        # Update local state; the update listener will refresh the sensor.
        self._attr_native_value = new_value
        self.async_write_ha_state()

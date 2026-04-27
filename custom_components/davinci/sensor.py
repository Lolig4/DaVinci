"""DaVinci Timetable sensor platform."""

from __future__ import annotations

import hashlib
import logging
from typing import Any

import aiohttp

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_ATTRIBUTION
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import ATTRIBUTION, BLOCK_GROUP, HOST, PASS, USER

_LOGGER = logging.getLogger(__name__)

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    """Set up DaVinci sensor."""
    async_add_entities([TimetableData(hass, entry)])


async def async_get_davinci_data(hostname: str, username: str, password: str) -> dict[str, Any]:
    """Get station data from INSA API asynchronously."""
    payload = {
        "content": "json",
        "username": username,
        "key": hashlib.md5(password.encode()).hexdigest(),
    }

    url = f"http://{hostname}/daVinciIS.dll"

    async with aiohttp.ClientSession() as session, session.get(url, params=payload, timeout=5) as response:
        response.raise_for_status()
        return await response.json()


def get_current_timetable(data, block_group, week_offset, hide_changes):
    """Return the timetable for the current week."""

    today = dt_util.now().date()
    current_year, current_week, current_weekday = today.isocalendar()
    current_time = dt_util.now().strftime("%H%M")

    def time_in_block(start, end, now):
        return start <= now < end

    for timeframes in data["result"]["timeframes"]:
        if timeframes["code"] == "Standard":
            timeslots = timeframes["timeslots"]
            break
    blocks = []
    i = 0
    prev_end = None
    for slot in timeslots:
        if slot["startTime"] == prev_end:
            blocks[i-1]["endTime"] = slot["endTime"]
        else:
            blocks.append({
                "startTime": slot["startTime"],
                "endTime": slot["endTime"]
            })
            i += 1
        prev_end = slot["endTime"]

    timetable = {}
    important_changes = []
    is_tomorrow = True

    for lesson in data["result"]["displaySchedule"]["lessonTimes"]:
        cancelled = False
        teacher_code = None
        changed = False
        if "changes" in lesson and not hide_changes:
            if (lesson["dates"][0], lesson["startTime"]) in important_changes:
                continue
            if "cancelled" in lesson["changes"]:
                cancelled = True
            else:
                changed = True
                important_changes.append((lesson["dates"][0], lesson["startTime"]))
                if len(lesson["teacherCodes"]) > 1:
                    teacher_code = lesson["changes"]["newTeacherCodes"][0]

        for date in lesson["dates"]:
            formatted_date = f"{date[:4]}-{date[4:6]}-{date[6:8]}"
            dt = dt_util.parse_datetime(f"{formatted_date}T00:00:00").date()
            year, week, weekday = dt.isocalendar()
            for i, block in enumerate(blocks):
                if lesson["startTime"] == block["startTime"] and lesson["endTime"] == block["endTime"]:
                    idx = i
                    break
            else:
                _LOGGER.debug("Block not found for lesson: %s", lesson["subjectCode"])
                continue  # Skip if block not found
            is_current = False
            if year == current_year and week == current_week and weekday == current_weekday:
                is_current = time_in_block(blocks[i-1]["endTime"], lesson["endTime"], current_time)
                is_tomorrow = not is_current

            subject = lesson["subjectCode"]
            # Filter by block_group
            if (block_group == 1 and subject.endswith("/2")) or (block_group == 2 and subject.endswith("/1")):
                continue
            if year == current_year and week == current_week + week_offset:
                block_info = {
                    "subject": subject,
                    "date": date,
                    "room": lesson["roomCodes"][0],
                    "teacher": teacher_code if teacher_code else lesson["teacherCodes"][0],
                    "startTime": lesson["startTime"],
                    "endTime": lesson["endTime"],
                    "is_current": is_current,
                    "cancelled": cancelled,
                    "changed": changed
                }
                if weekday not in timetable:
                    timetable[weekday] = {}
                timetable[weekday][idx] = block_info
    if is_tomorrow and current_weekday < 5 and week_offset == 0 and timetable.get(current_weekday + 1):
        timetable[current_weekday + 1][1]["is_current"] = True # Set First Block of next Day

    # Convert block_dicts to block_lists
    list_len = max((max(day.keys()) for day in timetable.values()), default=0)
    for key, day in timetable.items():
        block_list = [{}] * (list_len)
        for i, block in day.items():
            block_list[i-1] = block
        timetable[key] = block_list

    # Ensure all days have entries
    for day in range(1, 6):
        if day not in timetable:
            block_info = {
                "subject": None,
                "teacher": None,
                "room": None,
            }
            timetable[day] = [block_info] * (4)

    return timetable


class TimetableData(SensorEntity):
    """Representation of a sensor that fetches timetable data."""

    def __init__(self, hass: HomeAssistant, config_entry: ConfigEntry) -> None:
        """Initialize the sensor."""
        self._entry = config_entry
        self._hostname = config_entry.data[HOST]
        self._username = config_entry.data[USER]
        self._password = config_entry.data[PASS]
        self._block_group = config_entry.data[BLOCK_GROUP]

        # Set entity properties
        self._attr_name = "DaVinci Timetable"
        self._attr_unique_id = f"{config_entry.entry_id}-timetable"
        self._attr_native_value = None
        self._attr_extra_state_attributes = {
            "latest_update": None,
            "data": {},
            ATTR_ATTRIBUTION: ATTRIBUTION,
        }

    async def async_update(self) -> None:
        """Fetch new timetable data."""
        try:
            data = await async_get_davinci_data(self._hostname, self._username, self._password)
        except (aiohttp.ClientError, TimeoutError) as err:
            _LOGGER.debug("Failed to update timetable data: %s", err)
            self._attr_native_value = None
            return

        week_offset = int(self._entry.options.get("week_offset", 0))

        timetable = get_current_timetable(data, self._block_group, week_offset, False)

        # Build final attributes
        attributes = timetable.copy()
        attributes["latest_update"] = dt_util.now().strftime("%H:%M:%S")
        attributes[ATTR_ATTRIBUTION] = ATTRIBUTION

        self._attr_native_value = "Updated"
        self._attr_extra_state_attributes.update(attributes)

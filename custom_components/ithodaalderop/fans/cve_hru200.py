"""Fan class for CVE/HRU200."""

import json

from homeassistant.components import mqtt
from homeassistant.components.fan import FanEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import callback

from ..const import (
    _LOGGER,
    CONF_ADDON_TYPE,
    MQTT_DEFAULT_QOS_PUBLISH,
    MQTT_DEFAULT_QOS_SUBSCRIBE,
)
from ..definitions.base_definitions import IthoFanEntityDescription
from ..utils import get_mqtt_command_topic, get_mqtt_state_topic
from .base_fans import IthoBaseFan

PRESET_MODES = {
    "Low": "low",
    "Medium": "medium",
    "High": "high",
    "Timer 10": "timer1",
    "Timer 20": "timer2",
    "Timer 30": "timer3",
}

# Thresholds on the ventilation setpoint, the same ones the add-on uses for
# the preset in its own MQTT discovery. The CVE only reports the setpoint, not
# the last command, so a running timer shows as High.
PRESET_HIGH_ABOVE = 90
PRESET_MEDIUM_ABOVE = 35


def preset_from_percentage(percentage: int) -> str | None:
    """Return the preset that matches a ventilation setpoint, None when off."""
    if percentage <= 0:
        return None
    if percentage > PRESET_HIGH_ABOVE:
        return "High"
    if percentage > PRESET_MEDIUM_ABOVE:
        return "Medium"
    return "Low"


def get_cve_hru200_fan(config_entry: ConfigEntry):
    """Create fan for CVE/HRU 200."""
    description = IthoFanEntityDescription(
        key="fan",
        supported_features=(
            FanEntityFeature.SET_SPEED
            | FanEntityFeature.PRESET_MODE
            | FanEntityFeature.TURN_ON
            | FanEntityFeature.TURN_OFF
        ),
        preset_modes=list(PRESET_MODES.keys()),
        command_topic=get_mqtt_command_topic(config_entry.data),
        state_topic=get_mqtt_state_topic(config_entry.data),
    )
    return [IthoFanCVE_HRU200(description, config_entry)]


class IthoFanCVE_HRU200(IthoBaseFan):
    """Representation of an MQTT-controlled fan."""

    def __init__(
        self, description: IthoFanEntityDescription, config_entry: ConfigEntry
    ) -> None:
        """Initialize the fan."""
        super().__init__(description, config_entry)
        # Only the CVE: the HRU 200 setpoints differ and are not verified.
        self._derive_preset = config_entry.data[CONF_ADDON_TYPE] == "cve"

    async def async_added_to_hass(self) -> None:
        """Subscribe to MQTT events."""
        await mqtt.async_subscribe(
            self.hass,
            self.entity_description.state_topic,
            self._message_received,
            MQTT_DEFAULT_QOS_SUBSCRIBE,
        )

    @callback
    def _message_received(self, msg):
        """Handle preset mode update via MQTT."""
        data = json.loads(msg.payload)
        percentage = max(
            int(data.get("Ventilation level (%)", -1)),
            int(data.get("Ventilation setpoint (%)", -1)),
        )

        # Only handle valid messages with percentages
        # Occasionally, the CVE/HRU200 sends messages without these keys, which should be ignored
        # https://github.com/jasperslits/haithowifi/issues/143
        if percentage >= 0:
            self._attr_percentage = percentage
            if self._derive_preset:
                self._attr_preset_mode = preset_from_percentage(percentage)

        self.async_write_ha_state()

    async def async_set_preset_mode(self, preset_mode):
        """Set the fan preset mode."""
        if preset_mode in PRESET_MODES:
            preset_command = PRESET_MODES[preset_mode]
            await mqtt.async_publish(
                self.hass,
                self.entity_description.command_topic,
                preset_command,
                MQTT_DEFAULT_QOS_PUBLISH,
            )
        else:
            _LOGGER.warning(f"Invalid preset mode: {preset_mode}")

    async def async_set_percentage(self, percentage: int) -> None:
        """Set the speed of the fan, as a percentage."""
        self._attr_percentage = percentage
        self.async_write_ha_state()

        percentage_cmd = round(percentage * 2.55)
        await mqtt.async_publish(
            self.hass,
            self.entity_description.command_topic,
            percentage_cmd,
        )

    async def async_turn_on(self, *args, **kwargs):
        """Turn on the fan."""
        await self.async_set_preset_mode("High")

    async def async_turn_off(self, **kwargs):
        """Turn off the fan."""
        await self.async_set_percentage(0)

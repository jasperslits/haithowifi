"""Config flow component for Itho Add-on."""

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers.selector import selector

from .const import (
    ADDON_TYPES,
    CONF_ADDON_TYPE,
    CONF_ADDON_URL,
    CONF_ADVANCED_CONFIG,
    CONF_AUTOTEMP_ROOM,
    CONF_AUTOTEMP_SPIDER,
    CONF_CUSTOM_BASETOPIC,
    CONF_CUSTOM_DEVICE_NAME,
    CONF_CUSTOM_ENTITY_PREFIX,
    CONF_ENTITIES_CREATION_MODE,
    CONF_NONCVE_MODEL,
    CONF_REMOTE_1,
    CONF_REMOTE_2,
    CONF_REMOTE_3,
    CONF_REMOTE_4,
    CONF_REMOTE_5,
    DOMAIN,
    ENTITIES_CREATION_MODES,
    MAX_ROOMS,
    NONCVE_DEVICES,
)
from .utils import (
    get_default_entity_prefix,
    get_default_mqtt_base_topic,
    get_device_model,
    get_entity_prefix,
    normalize_addon_url,
)


class IthoConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Itho Config flow."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the Itho Add-on flow."""
        self.config: dict[str, Any] = {}
        self.entry: config_entries.ConfigEntry

    def _get_reconfigure_value(self, param, default):
        """Get reconfigure value."""
        if param in self.config:
            return self.config[param]
        return default

    def _rooms_schema(self) -> vol.Schema:
        """Get the room and Spider name fields."""
        fields = {}
        for number in range(1, MAX_ROOMS + 1):
            room = CONF_AUTOTEMP_ROOM.format(number)
            spider = CONF_AUTOTEMP_SPIDER.format(number)
            field = vol.Required if number == 1 else vol.Optional
            fields[field(room, default=self.config.get(room, f"Room {number}"))] = str
            fields[vol.Optional(spider, default=self.config.get(spider, ""))] = str
        return vol.Schema(fields)

    def _validate_addon_url(self, user_input: dict[str, Any]) -> dict[str, str]:
        """Validate the optional add-on address and store it as a URL."""
        try:
            user_input[CONF_ADDON_URL] = normalize_addon_url(
                user_input.get(CONF_ADDON_URL, "")
            )
        except vol.Invalid:
            return {CONF_ADDON_URL: "invalid_url"}
        return {}

    async def _try_set_unique_id(self):
        await self.async_set_unique_id(
            f"itho_wifi_addon_{get_entity_prefix(self.config)}"
        )
        self._abort_if_unique_id_configured()

    def _get_entry_title(self):
        """Generete title for the entry."""

        addon_type = self.config[CONF_ADDON_TYPE]
        advanced_config = self.config[CONF_ADVANCED_CONFIG]

        title = "Itho WiFi Add-on for "
        if addon_type == "noncve":
            title = title + ADDON_TYPES[addon_type] + " - "

            if advanced_config:
                title = title + self.config[CONF_CUSTOM_DEVICE_NAME]
            else:
                title = title + NONCVE_DEVICES[self.config[CONF_NONCVE_MODEL]]

        elif advanced_config:
            title = title + self.config[CONF_CUSTOM_DEVICE_NAME]

        else:
            title = title + ADDON_TYPES[addon_type]

        return title

    async def async_step_user(self, user_input: Mapping[str, Any] | None = None):
        """Configure main step."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._validate_addon_url(user_input)

        if user_input is not None and not errors:
            self.config.update(user_input)
            if user_input[CONF_ADDON_TYPE] == "autotemp":
                return await self.async_step_rooms()
            if user_input[CONF_ADDON_TYPE] == "cve":
                return await self.async_step_remotes()
            if user_input[CONF_ADDON_TYPE] == "noncve":
                return await self.async_step_noncve_model()
            if user_input.get(CONF_ADVANCED_CONFIG, False):
                return await self.async_step_advanced_config()

            await self._try_set_unique_id()
            return self.async_create_entry(
                title=self._get_entry_title(),
                data=self.config,
            )

        itho_schema = vol.Schema(
            {
                vol.Required(CONF_ADDON_TYPE): selector(
                    {
                        "select": {
                            "options": list(ADDON_TYPES.keys()),
                            "multiple": False,
                            "translation_key": "addonselect",
                        }
                    }
                ),
                vol.Required(CONF_ENTITIES_CREATION_MODE): selector(
                    {
                        "select": {
                            "options": ENTITIES_CREATION_MODES,
                            "multiple": False,
                            "translation_key": "entities_creation_modes",
                        }
                    }
                ),
                vol.Required(CONF_ADVANCED_CONFIG): selector({"boolean": {}}),
                vol.Optional(CONF_ADDON_URL): str,
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                itho_schema, user_input or {}
            ),
            errors=errors,
        )

    async def async_step_rooms(self, user_input: Mapping[str, Any] | None = None):
        """Configure rooms for autotemp."""
        if user_input is not None:
            for key, value in user_input.items():
                user_input[key] = value.replace(" ", "_")
            self.config.update(user_input)
            if self.config[CONF_ADVANCED_CONFIG]:
                return await self.async_step_advanced_config()

            await self._try_set_unique_id()
            return self.async_create_entry(
                title=self._get_entry_title(),
                data=self.config,
            )

        return self.async_show_form(
            step_id="rooms",
            data_schema=self._rooms_schema(),
            last_step=(
                not self.config[CONF_ADVANCED_CONFIG]
            ),  # Display next (False) or submit (True or empty) button in frontend
        )

    async def async_step_noncve_model(
        self, user_input: Mapping[str, Any] | None = None
    ):
        """Configure Non-CVE (HRU) Device."""
        if user_input is not None:
            self.config.update(user_input)
            return await self.async_step_remotes()

        itho_schema = vol.Schema(
            {
                vol.Required(CONF_NONCVE_MODEL): selector(
                    {
                        "select": {
                            "options": list(NONCVE_DEVICES.keys()),
                            "multiple": False,
                            "translation_key": "noncve_model_select",
                        }
                    }
                ),
            }
        )

        return self.async_show_form(
            step_id="noncve_model",
            data_schema=itho_schema,
            last_step=False,  # Display next (False) or submit (True or empty) button in frontend
        )

    async def async_step_remotes(self, user_input: Mapping[str, Any] | None = None):
        """Configure up to 5 remotes."""
        if user_input is not None:
            for key, value in user_input.items():
                user_input[key] = value.replace(" ", "_")

            self.config.update(user_input)
            if self.config[CONF_ADVANCED_CONFIG]:
                return await self.async_step_advanced_config()

            await self._try_set_unique_id()
            return self.async_create_entry(
                title=self._get_entry_title(),
                data=self.config,
            )

        itho_schema = vol.Schema(
            {
                vol.Required(CONF_REMOTE_1, default="Remote 1"): str,
                vol.Optional(CONF_REMOTE_2, default="Remote 2"): str,
                vol.Optional(CONF_REMOTE_3, default="Remote 3"): str,
                vol.Optional(CONF_REMOTE_4, default="Remote 4"): str,
                vol.Optional(CONF_REMOTE_5, default="Remote 5"): str,
            }
        )
        return self.async_show_form(
            step_id="remotes",
            data_schema=itho_schema,
            last_step=(
                not self.config[CONF_ADVANCED_CONFIG]
            ),  # Display next (False) or submit (True or empty) button in frontend
        )

    async def async_step_advanced_config(
        self, user_input: Mapping[str, Any] | None = None
    ):
        """Advanced configuration for multiple devices that would use the same MQTT basetopic."""
        if user_input is not None:
            self.config.update(user_input)

            await self._try_set_unique_id()
            return self.async_create_entry(
                title=self._get_entry_title(),
                data=self.config,
            )

        itho_schema = vol.Schema(
            {
                vol.Required(
                    CONF_CUSTOM_BASETOPIC,
                    default=get_default_mqtt_base_topic(self.config),
                ): str,
                vol.Required(
                    CONF_CUSTOM_ENTITY_PREFIX,
                    default=get_default_entity_prefix(self.config),
                ): str,
                vol.Required(
                    CONF_CUSTOM_DEVICE_NAME,
                    default=get_device_model(self.config),
                ): str,
            }
        )
        return self.async_show_form(
            step_id="advanced_config",
            data_schema=itho_schema,
            last_step=True,  # Display next (False) or submit (True or empty) button in frontend
        )

    async def async_step_reconfigure(self, user_input: Mapping[str, Any] | None = None):
        """Reconfigure config flow."""
        entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        assert entry
        self.entry = entry
        self.config.update(self.entry.data)

        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._validate_addon_url(user_input)

        if user_input is not None and not errors:
            self.config.update(user_input)
            if self.entry.data[CONF_ADDON_TYPE] == "autotemp":
                return await self.async_step_rooms_reconfigure()
            if self.entry.data[CONF_ADDON_TYPE] in ["cve", "noncve"]:
                return await self.async_step_remotes_reconfigure()

            return self.async_update_reload_and_abort(
                self.entry, data=self.config, reason="reconfigure_successful"
            )

        itho_schema = vol.Schema(
            {
                vol.Required(CONF_ENTITIES_CREATION_MODE): selector(
                    {
                        "select": {
                            "options": ENTITIES_CREATION_MODES,
                            "multiple": False,
                            "translation_key": "entities_creation_modes",
                        }
                    }
                ),
                vol.Optional(CONF_ADDON_URL): str,
            }
        )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                itho_schema,
                user_input
                or {
                    CONF_ENTITIES_CREATION_MODE: self.config.get(
                        CONF_ENTITIES_CREATION_MODE
                    ),
                    CONF_ADDON_URL: self.config.get(CONF_ADDON_URL, ""),
                },
            ),
            errors=errors,
        )

    async def async_step_rooms_reconfigure(
        self, user_input: Mapping[str, Any] | None = None
    ):
        """Reconfigure rooms for autotemp."""
        if user_input is not None:
            for key, value in user_input.items():
                user_input[key] = value.replace(" ", "_")
            self.config.update(user_input)
            # Any other entry may hold a Spider that is now linked to a room here.
            for other in self.hass.config_entries.async_entries(DOMAIN):
                if other.entry_id != self.entry.entry_id:
                    self.hass.config_entries.async_schedule_reload(other.entry_id)
            return self.async_update_reload_and_abort(
                self.entry, data=self.config, reason="reconfigure_successful"
            )

        return self.async_show_form(
            step_id="rooms_reconfigure",
            data_schema=self._rooms_schema(),
            last_step=True,  # Display next (False) or submit (True or empty) button in frontend
        )

    async def async_step_remotes_reconfigure(
        self, user_input: Mapping[str, Any] | None = None
    ):
        """Reconfigure up to 5 remotes."""
        if user_input is not None:
            for key, value in user_input.items():
                user_input[key] = value.replace(" ", "_")

            self.config.update(user_input)
            return self.async_update_reload_and_abort(
                self.entry, data=self.config, reason="reconfigure_successful"
            )

        itho_schema = vol.Schema(
            {
                vol.Required(
                    CONF_REMOTE_1,
                    default=self._get_reconfigure_value(CONF_REMOTE_1, "Remote 1"),
                ): str,
                vol.Optional(
                    CONF_REMOTE_2,
                    default=self._get_reconfigure_value(CONF_REMOTE_2, "Remote 2"),
                ): str,
                vol.Optional(
                    CONF_REMOTE_3,
                    default=self._get_reconfigure_value(CONF_REMOTE_3, "Remote 3"),
                ): str,
                vol.Optional(
                    CONF_REMOTE_4,
                    default=self._get_reconfigure_value(CONF_REMOTE_4, "Remote 4"),
                ): str,
                vol.Optional(
                    CONF_REMOTE_5,
                    default=self._get_reconfigure_value(CONF_REMOTE_5, "Remote 5"),
                ): str,
            }
        )
        return self.async_show_form(
            step_id="remotes_reconfigure",
            data_schema=itho_schema,
            last_step=True,  # Display next (False) or submit (True or empty) button in frontend
        )

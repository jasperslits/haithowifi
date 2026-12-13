"""Internally used utilities."""

import json
from typing import Any

import voluptuous as vol
from yarl import URL

from homeassistant.helpers.device_registry import DeviceInfo

from .const import (
    ADDON_TYPES,
    CONF_ADDON_TYPE,
    CONF_ADVANCED_CONFIG,
    CONF_AUTOTEMP_ROOM,
    CONF_AUTOTEMP_SPIDER,
    CONF_CUSTOM_BASETOPIC,
    CONF_CUSTOM_DEVICE_NAME,
    CONF_CUSTOM_ENTITY_PREFIX,
    CONF_NONCVE_MODEL,
    DOMAIN,
    MANUFACTURER,
    MAX_ROOMS,
    MQTT_COMMAND_TOPIC,
    MQTT_DEFAULT_BASETOPIC,
    MQTT_DEVICEINFO_TOPIC,
    MQTT_STATETOPIC,
    NONCVE_DEVICES,
)


def get_default_mqtt_base_topic(config: dict[str, Any]) -> str:
    """Get the default MQTT base topic."""
    return MQTT_DEFAULT_BASETOPIC[config[CONF_ADDON_TYPE]]


def get_mqtt_base_topic(config: dict[str, Any]) -> str:
    """Get the MQTT base topic."""
    if config[CONF_ADVANCED_CONFIG]:
        return config[CONF_CUSTOM_BASETOPIC]

    return get_default_mqtt_base_topic(config)


def get_mqtt_command_topic(config: dict[str, Any]) -> str:
    """Get the MQTT command topic."""
    return f"{get_mqtt_base_topic(config)}/{MQTT_COMMAND_TOPIC}"


def get_mqtt_state_topic(config: dict[str, Any]) -> str:
    """Get the MQTT state topic."""
    return f"{get_mqtt_base_topic(config)}/{MQTT_STATETOPIC[config[CONF_ADDON_TYPE]]}"


def get_mqtt_remote_topic(config: dict[str, Any]) -> str:
    """Get the MQTT remote topic."""
    return f"{get_mqtt_base_topic(config)}/{MQTT_STATETOPIC["remote"]}"


def get_mqtt_deviceinfo_topic(config: dict[str, Any]) -> str:
    """Get the MQTT topic the add-on sends its device information to."""
    return f"{get_mqtt_base_topic(config)}/{MQTT_DEVICEINFO_TOPIC}"


def get_device_model(config: dict[str, Any]) -> str:
    """Get the device model."""
    if config[CONF_ADDON_TYPE] == "noncve":
        return NONCVE_DEVICES[config[CONF_NONCVE_MODEL]]

    return ADDON_TYPES[config[CONF_ADDON_TYPE]]


def get_device_name(config: dict[str, Any]) -> str:
    """Get the device name."""
    if config[CONF_ADVANCED_CONFIG]:
        return config[CONF_CUSTOM_DEVICE_NAME]

    return get_device_model(config)


def get_default_entity_prefix(config: dict[str, Any]) -> str:
    """Get the default entity prefix."""
    return f"itho_{ADDON_TYPES[config[CONF_ADDON_TYPE]]}".replace("-","_").lower()


def get_entity_prefix(config: dict[str, Any]) -> str:
    """Get the entity prefix."""
    if config[CONF_ADVANCED_CONFIG]:
        return config[CONF_CUSTOM_ENTITY_PREFIX].lower()

    return get_default_entity_prefix(config)


def get_device_info(config: dict[str, Any]) -> DeviceInfo:
    """Get the device of the add-on."""
    return DeviceInfo(
        identifiers={(DOMAIN, get_entity_prefix(config))},
        manufacturer=MANUFACTURER,
        model=get_device_model(config),
        name=get_device_name(config),
    )


def normalize_addon_url(value: str) -> str:
    """Turn an IP address, hostname or URL into the URL of the add-on's web interface.

    An empty value stays empty. A value without a scheme gets http://.
    Raises vol.Invalid for anything the device registry would not accept
    as a configuration URL.
    """
    value = value.strip()
    if not value:
        return ""
    if any(char.isspace() for char in value):
        raise vol.Invalid("invalid_url")
    if "://" not in value:
        value = f"http://{value}"
    try:
        url = URL(value)
    except ValueError as err:
        raise vol.Invalid("invalid_url") from err
    if url.scheme not in ("http", "https") or not url.host:
        raise vol.Invalid("invalid_url")
    return str(url)


def get_discovery_configuration_url(payload: str, base_topic: str) -> str | None:
    """Get the web interface URL from the add-on's own MQTT discovery message.

    With Home Assistant MQTT discovery enabled, the add-on announces itself
    with a device discovery message that holds the URL of its web interface.
    Returns None when the message is not from the add-on that uses base_topic,
    or has no valid URL.
    """
    if base_topic not in payload:
        return None
    try:
        config = json.loads(payload)
    except ValueError:
        return None
    if not isinstance(config, dict):
        return None

    tilde = config.get("~")
    own_topics = (f"{base_topic}/lwt", f"{base_topic}/ithostatus")
    for short, full in (("avty_t", "availability_topic"), ("stat_t", "state_topic")):
        topic = config.get(short, config.get(full))
        if isinstance(topic, str) and isinstance(tilde, str):
            if topic.startswith("~"):
                topic = tilde + topic[1:]
            elif topic.endswith("~"):
                topic = topic[:-1] + tilde
        if topic in own_topics:
            break
    else:
        return None

    device = config.get("dev", config.get("device"))
    if not isinstance(device, dict):
        return None
    url = device.get("cu", device.get("configuration_url"))
    if not isinstance(url, str):
        return None
    try:
        return normalize_addon_url(url) or None
    except vol.Invalid:
        return None


def get_device_versions(payload: str) -> tuple[str | None, str | None]:
    """Get the firmware and hardware version from the add-on's deviceinfo message.

    The firmware version is the one of the add-on, the part users update.
    The hardware version is the one of the Itho unit. A version that is
    missing or empty comes back as None.
    """
    try:
        info = json.loads(payload)
    except ValueError:
        return None, None
    if not isinstance(info, dict):
        return None, None
    return _get_version(info.get("add-on_fwversion")), _get_version(
        info.get("itho_hwversion")
    )


def _get_version(value: Any) -> str | None:
    """Turn a version from the deviceinfo message into a string."""
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        return None
    return str(value).strip() or None


def get_room_device_info(config: dict[str, Any], room: str) -> DeviceInfo:
    """Get the device of an autotemp room."""
    name = f"Spider {room.capitalize()}"
    if config[CONF_ADVANCED_CONFIG]:
        name = f"{config[CONF_CUSTOM_DEVICE_NAME]} - {name}"
    return DeviceInfo(
        identifiers={(DOMAIN, f"{get_entity_prefix(config)}_room_{room}".lower())},
        manufacturer=MANUFACTURER,
        model=f"{ADDON_TYPES[config[CONF_ADDON_TYPE]]} Spider",
        name=name,
    )


def get_rooms(config: dict[str, Any]) -> dict[int, tuple[str, str]]:
    """Get {number: (room name, Spider name)} for the autotemp rooms in use."""
    rooms = {}
    for number in range(1, MAX_ROOMS + 1):
        room = config.get(CONF_AUTOTEMP_ROOM.format(number), "")
        if room not in ("", f"Room_{number}"):
            rooms[number] = (room, config.get(CONF_AUTOTEMP_SPIDER.format(number), ""))
    return rooms

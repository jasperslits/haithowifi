"""Init package."""

from homeassistant.components import mqtt
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr

from .const import (
    CONF_ADDON_TYPE,
    CONF_ADDON_URL,
    CONF_ADVANCED_CONFIG,
    CONF_ENTITIES_CREATION_MODE,
    CONF_NONCVE_MODEL,
    DOMAIN,
    MQTT_DEFAULT_QOS_SUBSCRIBE,
)
from .utils import (
    get_device_versions,
    get_discovery_configuration_url,
    get_entity_prefix,
    get_mqtt_base_topic,
    get_mqtt_deviceinfo_topic,
)

PLATFORMS = [Platform.BINARY_SENSOR, Platform.CLIMATE, Platform.FAN, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up the Itho Wifi add-on integration."""

    # Migrate noncve config from < v2.2.0
    # < 2.2.0 Only 1 HRU was supported. This was the HRU ECO 350
    # So, if no hru_device is setup, this has to be the hru_eco_350
    if (
        entry.data[CONF_ADDON_TYPE] == "noncve"
        and entry.data.get(CONF_NONCVE_MODEL) is None
    ):
        new_data = {**entry.data}
        new_data[CONF_NONCVE_MODEL] = "hru_eco_350"
        hass.config_entries.async_update_entry(entry, data=new_data)

    # Migrate entities_creation_mode config from < v2.2.0
    if entry.data.get(CONF_ENTITIES_CREATION_MODE) is None:
        new_data = {**entry.data}
        new_data[CONF_ENTITIES_CREATION_MODE] = "only_selected"
        hass.config_entries.async_update_entry(entry, data=new_data)

    # Migrate advanced_config config from < 2.5.0
    if entry.data.get(CONF_ADVANCED_CONFIG) is None:
        new_data = {**entry.data}
        new_data[CONF_ADVANCED_CONFIG] = False
        hass.config_entries.async_update_entry(entry, data=new_data)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await _async_setup_configuration_url(hass, entry)
    await _async_setup_device_versions(hass, entry)
    return True


async def _async_setup_device_versions(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Show the firmware and hardware version on the device of the add-on.

    The add-on sends them in its deviceinfo message, every few seconds,
    so the device registry is only written when a version changes.
    """

    @callback
    def deviceinfo_received(message: mqtt.ReceiveMessage) -> None:
        """Pick up the versions from the deviceinfo message."""
        if not isinstance(message.payload, str) or not message.payload:
            return
        sw_version, hw_version = get_device_versions(message.payload)
        registry = dr.async_get(hass)
        identifier = (DOMAIN, get_entity_prefix(entry.data))
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
            if identifier not in device.identifiers:
                continue
            changes = {}
            if sw_version is not None and device.sw_version != sw_version:
                changes["sw_version"] = sw_version
            if hw_version is not None and device.hw_version != hw_version:
                changes["hw_version"] = hw_version
            if changes:
                registry.async_update_device(device.id, **changes)

    entry.async_on_unload(
        await mqtt.async_subscribe(
            hass,
            get_mqtt_deviceinfo_topic(entry.data),
            deviceinfo_received,
            MQTT_DEFAULT_QOS_SUBSCRIBE,
        )
    )


async def _async_setup_configuration_url(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    """Link the device to the web interface of the add-on.

    An address entered in the config flow wins. Without one, use the URL the
    add-on announces in its own MQTT discovery message, if it sends one.
    """
    manual_url = entry.data.get(CONF_ADDON_URL) or None
    _async_set_configuration_url(hass, entry, manual_url)
    if manual_url is not None:
        return

    base_topic = get_mqtt_base_topic(entry.data)
    matched_topics: set[str] = set()

    @callback
    def discovery_received(message: mqtt.ReceiveMessage) -> None:
        """Pick up the URL from the add-on's discovery message."""
        url = None
        if isinstance(message.payload, str) and message.payload:
            url = get_discovery_configuration_url(message.payload, base_topic)
        if url is not None:
            matched_topics.add(message.topic)
            _async_set_configuration_url(hass, entry, url)
        elif message.topic in matched_topics:
            # Discovery message removed or no longer ours
            matched_topics.discard(message.topic)
            _async_set_configuration_url(hass, entry, None)

    entry.async_on_unload(
        await mqtt.async_subscribe(
            hass,
            f"{_get_discovery_prefix(hass)}/device/+/config",
            discovery_received,
            MQTT_DEFAULT_QOS_SUBSCRIBE,
        )
    )


def _get_discovery_prefix(hass: HomeAssistant) -> str:
    """Get the MQTT discovery prefix Home Assistant listens to."""
    for mqtt_entry in hass.config_entries.async_entries("mqtt"):
        return mqtt_entry.options.get(
            "discovery_prefix", mqtt_entry.data.get("discovery_prefix", "homeassistant")
        )
    return "homeassistant"


@callback
def _async_set_configuration_url(
    hass: HomeAssistant, entry: ConfigEntry, url: str | None
) -> None:
    """Set the configuration URL on the device of the add-on."""
    registry = dr.async_get(hass)
    identifier = (DOMAIN, get_entity_prefix(entry.data))
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        if identifier in device.identifiers and device.configuration_url != url:
            registry.async_update_device(device.id, configuration_url=url)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the Itho Wifi add-on integration."""
    # no data stored in hass.data
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

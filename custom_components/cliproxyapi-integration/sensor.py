from homeassistant.components.sensor import SensorEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([DemoSensor(entry.entry_id)])


class DemoSensor(SensorEntity):
    _attr_name = "Demo Value"
    _attr_native_value = 43
    _attr_should_poll = False

    def __init__(self, entry_id):
        self._attr_unique_id = f"{entry_id}_value"

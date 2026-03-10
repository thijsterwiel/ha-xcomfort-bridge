"""Support for Xcomfort sensors."""
from __future__ import annotations

import logging
import math
import time
from typing import cast

from xcomfort.bridge import Room
from xcomfort.devices import RcTouch

from homeassistant.components.sensor import RestoreSensor, SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.components.sensor import SensorStateClass

from .hub import XComfortHub

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    hub = XComfortHub.get_hub(hass, entry)

    rooms = hub.rooms
    devices = hub.devices

    _LOGGER.info(f"Found {len(rooms)} xcomfort rooms")
    _LOGGER.info(f"Found {len(devices)} xcomfort devices")

    sensors = []

    for room in rooms:
        if room.state.value is not None:
            if room.state.value.power is not None:
                _LOGGER.info(f"Adding power sensor for room {room.name}")
                sensors.append(XComfortPowerSensor(room))
                sensors.append(XComfortEnergySensor(room))

    for device in devices:
        if isinstance(device, RcTouch):
            _LOGGER.info(f"Adding humidity sensor for device {device}")
            sensors.append(XComfortHumiditySensor(device))

    _LOGGER.info(f"Added {len(sensors)} sensors")
    async_add_entities(sensors)


class XComfortPowerSensor(SensorEntity):
    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, room: Room):
        self._room = room
        self._attr_name = f"{self._room.name} Power"
        self._attr_unique_id = f"power_{self._room.room_id}"
        self._state = None
        self._room.state.subscribe(lambda state: self._state_change(state))

    def _state_change(self, state):
        self._state = state
        if self._state is not None:
            self.async_write_ha_state()

    @property
    def native_value(self) -> StateType:
        if self._state is None:
            return None
        return self._state.power


class XComfortEnergySensor(RestoreSensor):
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, room: Room):
        self._room = room
        self._attr_name = f"{self._room.name} Energy"
        self._attr_unique_id = f"energy_kwh_{self._room.room_id}"
        self._state = None
        self._room.state.subscribe(lambda state: self._state_change(state))
        self._update_time = time.time()
        self._consumption = 0.0

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        savedstate = await self.async_get_last_sensor_data()
        if savedstate:
            self._consumption = cast(float, savedstate.native_value)

    def _state_change(self, state):
        self._state = state
        if self._state is not None:
            self.async_write_ha_state()

    def _calculate(self):
        if self._state is None or self._state.power is None:
            return

        timediff = math.floor(time.time() - self._update_time)
        self._consumption += (self._state.power / 3600 / 1000) * timediff
        self._update_time = time.time()

    @property
    def native_value(self) -> StateType:
        self._calculate()
        return round(self._consumption, 3)


class XComfortHumiditySensor(SensorEntity):
    _attr_device_class = SensorDeviceClass.HUMIDITY
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, device: RcTouch):
        self._device = device
        self._attr_name = f"{self._device.name} Humidity"
        self._attr_unique_id = f"humidity_{self._device.name}_{self._device.device_id}"
        self._state = None
        self._device.state.subscribe(lambda state: self._state_change(state))

    def _state_change(self, state):
        self._state = state
        if self._state is not None:
            self.async_write_ha_state()

    @property
    def native_value(self) -> StateType:
        if self._state is None:
            return None
        return self._state.humidity
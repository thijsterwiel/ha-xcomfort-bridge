import logging

from xcomfort.bridge import RctMode, RctState, Room
from xcomfort.connection import Messages

from homeassistant.components.climate import ClimateEntity
from homeassistant.components.climate.const import (
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, VERBOSE
from .hub import XComfortHub

_LOGGER = logging.getLogger(__name__)


def log(msg: str):
    if VERBOSE:
        _LOGGER.info(msg)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    hub = XComfortHub.get_hub(hass, entry)
    rooms = hub.rooms

    _LOGGER.info(f"Found {len(rooms)} xcomfort rooms")

    rcts = []
    for room in rooms:
        if room.state.value is not None and room.state.value.setpoint is not None:
            rcts.append(HASSXComfortRcTouch(hass, hub, room))

    _LOGGER.info(f"Added {len(rcts)} rc touch units")
    async_add_entities(rcts)


class HASSXComfortRcTouch(ClimateEntity):
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_hvac_modes = [HVACMode.AUTO]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.PRESET_MODE
    )

    def __init__(self, hass: HomeAssistant, hub: XComfortHub, room: Room):
        self.hass = hass
        self.hub = hub
        self._room = room
        self._name = room.name
        self._state = None

        self.rctpreset = RctMode.Comfort
        self.rctstate = RctState.Idle
        self.temperature = 20.0
        self.currentsetpoint = 20.0

        self._attr_preset_modes = ["Cool", "eco", "comfort"]

        self._unique_id = f"climate_{DOMAIN}_{hub.identifier}-{room.room_id}"

    async def async_added_to_hass(self):
        log(f"Added to hass {self._name}")
        if self._room.state is None:
            log(f"State is null for {self._name}")
        else:
            self._state = self._room.state.value
            self._room.state.subscribe(lambda state: self._state_change(state))

    def _state_change(self, state):
        self._state = state

        if self._state is not None:
            if "currentMode" in state.raw:
                self.rctpreset = RctMode(state.raw["currentMode"])
            elif "mode" in state.raw:
                self.rctpreset = RctMode(state.raw["mode"])

            self.temperature = state.temperature
            self.currentsetpoint = state.setpoint

            log(f"State changed {self._name} : {state}")
            self.schedule_update_ha_state()

    async def async_set_preset_mode(self, preset_mode):
        log(f"Set Preset mode {preset_mode}")

        mode = self.rctpreset

        if preset_mode == "Cool":
            mode = RctMode.Cool
        elif preset_mode == "eco":
            mode = RctMode.Eco
        elif preset_mode == "comfort":
            mode = RctMode.Comfort

        if self.rctpreset != mode:
            await self._room.set_mode(mode)
            self.rctpreset = mode
            self.schedule_update_ha_state()

    async def async_set_temperature(self, **kwargs):
        log(f"Set temperature {kwargs}")

        if "temperature" not in kwargs:
            return

        setpoint = kwargs["temperature"]
        setpointrange = self._room.bridge.rctsetpointallowedvalues[RctMode(self.rctpreset)]

        if setpointrange.Max < setpoint:
            setpoint = setpointrange.Max

        if setpoint < setpointrange.Min:
            setpoint = setpointrange.Min

        payload = {
            "roomId": self._room.room_id,
            "mode": self.rctpreset.value,
            "state": self._room.state.value.rctstate.value,
            "setpoint": setpoint,
            "confirmed": False,
        }

        await self._room.bridge.send_message(Messages.SET_HEATING_STATE, payload)
        self._room.modesetpoints[self.rctpreset] = setpoint
        self.currentsetpoint = setpoint
        self.schedule_update_ha_state()

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self.unique_id)},
            "name": self._name,
            "manufacturer": "Eaton",
            "model": "RC Touch",
            "via_device": self.hub.hub_id,
        }

    @property
    def name(self):
        return self._name

    @property
    def unique_id(self):
        return self._unique_id

    @property
    def should_poll(self) -> bool:
        return False

    @property
    def current_temperature(self):
        return self.temperature

    @property
    def hvac_mode(self):
        return HVACMode.AUTO

    @property
    def current_humidity(self):
        if self._state is None or getattr(self._state, "humidity", None) is None:
            return None
        return int(self._state.humidity)

    @property
    def hvac_action(self):
        if self._state is None:
            return HVACAction.IDLE
        if getattr(self._state, "power", 0) and self._state.power > 0:
            return HVACAction.HEATING
        return HVACAction.IDLE

    @property
    def max_temp(self):
        if self._state is None:
            return 40.0
        return self._room.bridge.rctsetpointallowedvalues[self.rctpreset].Max

    @property
    def min_temp(self):
        if self._state is None:
            return 5.0
        return self._room.bridge.rctsetpointallowedvalues[self.rctpreset].Min

    @property
    def target_temperature(self):
        return self.currentsetpoint

    @property
    def preset_mode(self):
        if self.rctpreset == RctMode.Cool:
            return "Cool"
        if self.rctpreset == RctMode.Eco:
            return "eco"
        if self.rctpreset == RctMode.Comfort:
            return "comfort"
        return None
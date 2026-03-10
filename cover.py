import logging

from xcomfort.devices import Shade

from homeassistant.components.cover import (
    ATTR_POSITION,
    CoverDeviceClass,
    CoverEntity,
    CoverEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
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
    devices = hub.devices

    _LOGGER.info(f"Found {len(devices)} xcomfort devices")

    shades = []
    for device in devices:
        if isinstance(device, Shade):
            _LOGGER.info(f"Adding {device}")
            shades.append(HASSXComfortShade(hass, hub, device))

    _LOGGER.info(f"Added {len(shades)} shades")
    async_add_entities(shades)


class HASSXComfortShade(CoverEntity):
    def __init__(self, hass: HomeAssistant, hub: XComfortHub, device: Shade):
        self.hass = hass
        self.hub = hub

        self._device = device
        self._name = device.name
        self._state = None
        self.device_id = device.device_id

        self._unique_id = f"shade_{DOMAIN}_{hub.identifier}-{device.device_id}"

    @property
    def device_class(self):
        return CoverDeviceClass.SHADE

    async def async_added_to_hass(self):
        log(f"Added to hass {self._name}")
        if self._device.state is None:
            log(f"State is null for {self._name}")
        else:
            self._state = self._device.state
            self._device.state.subscribe(lambda state: self._state_change(state))

    def _state_change(self, state):
        self._state = state

        if self._state is not None:
            log(f"State changed {self._name} : {state}")
            self.schedule_update_ha_state()

    @property
    def is_closed(self) -> bool | None:
        if self._state is None:
            return None
        return self._state.is_closed

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self.unique_id)},
            "name": self.name,
            "manufacturer": "Eaton",
            "model": "Shade",
            "sw_version": "Unknown",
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
    def supported_features(self):
        supported = (
            CoverEntityFeature.OPEN
            | CoverEntityFeature.CLOSE
            | CoverEntityFeature.STOP
        )
        if self._device.supports_go_to:
            supported |= CoverEntityFeature.SET_POSITION
        return supported

    @property
    def current_cover_position(self) -> int | None:
        if self._state is None:
            return None
        if self._state.position is None:
            return None

        return 100 - self._state.position

    async def async_open_cover(self, **kwargs):
        await self._device.move_up()

    async def async_close_cover(self, **kwargs):
        await self._device.move_down()

    async def async_stop_cover(self, **kwargs):
        await self._device.move_stop()

    async def async_set_cover_position(self, **kwargs) -> None:
        if (position := kwargs.get(ATTR_POSITION)) is not None:
            position = 100 - position
            await self._device.move_to_position(position)

    def update(self):
        pass
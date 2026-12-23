
import logging
import math

from homeassistant.components.number import NumberEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import DOMAIN, CZ_VAT_RATE, HIGH_FEE_SPOT_PRICE_INDEX

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
        hass: HomeAssistant,
        entry: ConfigEntry,
        async_add_entities: AddEntitiesCallback,
    ) -> None:
    """Set up the price fee number."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        PriceFeePerKwhNumber(coordinator, entry),
        PriceHighFeePerKwhNumber(coordinator, entry)
    ])


class PriceFeePerKwhNumber(RestoreEntity, NumberEntity):
    """User-configurable price fee per kWh with VAT."""

    def __init__(self, coordinator:DataUpdateCoordinator, entry: ConfigEntry):
        super().__init__()
        self.coordinator = coordinator
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="DeltaGreen",
            model="Spot market prices",
        )
        self._attr_name = "Poplatky za nižší tarif (s DPH)"
        self._attr_unique_id = f"{entry.entry_id}_price_fee_per_kwh"
        self._attr_native_unit_of_measurement = "Kč/kWh"
        self._attr_icon = "mdi:cash-clock"
        self._attr_native_min_value = 0.0
        self._attr_native_max_value = 1000.0
        self._attr_native_step = 0.01
        self._attr_native_value = 0.0

    async def async_added_to_hass(self) -> None:
        """Restore the configured fee and apply it to available prices."""
        await super().async_added_to_hass()
        if last_state := await self.async_get_last_state():
            try:
                value = float(last_state.state)
            except ValueError:
                _LOGGER.warning("Unable to restore invalid price fee: %s", last_state.state)
            else:
                if self._attr_native_min_value <= value <= self._attr_native_max_value:
                    self._attr_native_value = value
                else:
                    _LOGGER.warning("Ignoring out-of-range restored price fee: %s", value)

        self._apply_fee()

    async def async_set_native_value(self, value: float) -> None:
        """Set a new value for the number entity."""
        if (
            not math.isfinite(value)
            or not self._attr_native_min_value <= value <= self._attr_native_max_value
        ):
            raise ValueError(f"Price fee must be between {self._attr_native_min_value} and {self._attr_native_max_value} Kč/kWh.")

        self._attr_native_value = value
        self._apply_fee()
        self.async_write_ha_state()

    def _apply_fee(self) -> None:
        """Update stored price records and notify dependent sensors."""
        for key in ("today_prices", "tomorrow_prices"):
            for index, item in enumerate(self.coordinator.data.get(key, [])):
                if index not in HIGH_FEE_SPOT_PRICE_INDEX:
                    item["spot_price_vat_and_fee"] = round(item["spot_price"] * (100 + CZ_VAT_RATE)/100 + self._attr_native_value, 2)

        self.coordinator.async_set_updated_data(self.coordinator.data)

class PriceHighFeePerKwhNumber(PriceFeePerKwhNumber):
    """User-configurable higher price fee per kWh with VAT."""

    def __init__(self, coordinator: DataUpdateCoordinator, entry: ConfigEntry):
        super().__init__(coordinator, entry)
        self._attr_name = "Poplatky za vyšší tarif (s DPH)"
        self._attr_unique_id = f"{entry.entry_id}_price_high_fee_per_kwh"


    def _apply_fee(self) -> None:
        """Update stored price records and notify dependent sensors."""
        for key in ("today_prices", "tomorrow_prices"):
            for index, item in enumerate(self.coordinator.data.get(key, [])):
                if index in HIGH_FEE_SPOT_PRICE_INDEX:
                    item["spot_price_vat_and_fee"] = round(item["spot_price"] * (100 + CZ_VAT_RATE)/100 + self._attr_native_value, 2)

        self.coordinator.async_set_updated_data(self.coordinator.data)

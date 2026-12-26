from datetime import timedelta

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_point_in_time
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN

async def async_setup_entry(
        hass: HomeAssistant,
        entry: ConfigEntry,
        async_add_entities: AddEntitiesCallback,
    ) -> None:
    """Set up spot price sensors."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        SpotPriceCurrentSensor(coordinator, entry),
        SpotPriceCurrentVatFeeSensor(coordinator, entry)
    ])

class _SpotPriceBaseSensor(CoordinatorEntity, SensorEntity):
    """Base class for sensors that change with the current price period."""

    def __init__(self, coordinator, entry: ConfigEntry):
        super().__init__(coordinator)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="DeltaGreen",
            model="Spot market prices",
        )
        self._cancel_next_update = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._schedule_next_update()

    async def async_will_remove_from_hass(self) -> None:
        if self._cancel_next_update:
            self._cancel_next_update()
            self._cancel_next_update = None
        await super().async_will_remove_from_hass()

    def _handle_coordinator_update(self) -> None:
        self._schedule_next_update()
        super()._handle_coordinator_update()

    def _schedule_next_update(self) -> None:
        if self._cancel_next_update:
            self._cancel_next_update()
            self._cancel_next_update = None

        prices = self.coordinator.data.get("today_prices", [])
        spot_interval = self.coordinator.data.get("spot_interval")
        if not prices:
            return

        now = dt_util.now()
        next_price_update_time = now.replace(
            hour=0, minute=0, second=0, microsecond=0
        ) + timedelta(minutes=((now.hour * 60 + now.minute) // spot_interval + 1) * spot_interval)

        self._cancel_next_update = async_track_point_in_time(
            self.hass,
            self._handle_price_period_change,
            next_price_update_time,
        )

    @callback
    def _handle_price_period_change(self, _now) -> None:
        self.async_write_ha_state()
        self._schedule_next_update()

class SpotPriceCurrentSensor(_SpotPriceBaseSensor):
    """Current spot price sensor."""

    def __init__(self, coordinator, entry: ConfigEntry):
        super().__init__(coordinator, entry)
        self._attr_name = "Spotová cena aktuální (bez DPH a poplatků)"
        self._attr_unique_id = f"{entry.entry_id}_current_czk"
        self._attr_native_unit_of_measurement = "Kč/kWh"
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_icon = "mdi:cash-clock"

    @property
    def native_value(self):
        if today_prices := self.coordinator.data.get("today_prices", []):
            spot_interval = self.coordinator.data.get("spot_interval", 60)
            now = dt_util.now()
            price_index = int((now.hour * 60 + now.minute) // spot_interval)
            price_index = min(price_index, len(today_prices) - 1)
            return today_prices[price_index].get("spot_price")
        return None

    @property
    def extra_state_attributes(self):
        """Return additional attributes."""
        now = dt_util.now()
        if today_prices := self.coordinator.data.get("today_prices", []):
            spot_interval = self.coordinator.data.get("spot_interval", 60)
            current_price_index = int((now.hour * 60 + now.minute) // spot_interval)
            current_price_index = min(current_price_index, len(today_prices) - 1)
            current_price_info = today_prices[current_price_index]
            return {
                "spot_price_vat_and_fee": current_price_info.get("spot_price_vat_and_fee"),
                "current_price_index": current_price_index,
                "time_start": current_price_info.get("time_start"),
                "time_end": current_price_info.get("time_end"),
                "spot_interval": spot_interval,
                "today_prices": today_prices,
                "tomorrow_prices": self.coordinator.data.get("tomorrow_prices", [])
            }
        return None

class SpotPriceCurrentVatFeeSensor(_SpotPriceBaseSensor):
    """Current spot price sensor with VAT and fee."""

    def __init__(self, coordinator, entry: ConfigEntry):
        super().__init__(coordinator, entry)
        self._attr_name = "Spotová cena aktuální (s DPH a poplatky)"
        self._attr_unique_id = f"{entry.entry_id}_current_vat_fee_czk"
        self._attr_native_unit_of_measurement = "Kč/kWh"
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_icon = "mdi:cash-clock"

    @property
    def native_value(self):
        if today_prices := self.coordinator.data.get("today_prices", []):
            spot_interval = self.coordinator.data.get("spot_interval", 60)
            now = dt_util.now()
            price_index = int((now.hour * 60 + now.minute) // spot_interval)
            price_index = min(price_index, len(today_prices) - 1)
            return today_prices[price_index].get("spot_price_vat_and_fee")
        return None

    @property
    def extra_state_attributes(self):
        """Return additional attributes."""
        now = dt_util.now()
        if today_prices := self.coordinator.data.get("today_prices", []):
            spot_interval = self.coordinator.data.get("spot_interval", 60)
            current_price_index = int((now.hour * 60 + now.minute) // spot_interval)
            current_price_index = min(current_price_index, len(today_prices) - 1)
            current_price_info = today_prices[current_price_index]
            today_min_price = min((p["spot_price_vat_and_fee"] for p in today_prices), default=None)
            today_max_price = max((p["spot_price_vat_and_fee"] for p in today_prices), default=None)

            first_quantile_treshold = (today_max_price - today_min_price)/3 + today_min_price
            second_quantile_treshold = 2*(today_max_price - today_min_price)/3 + today_min_price

            today_cheap_price_indexes = [i for i, p in enumerate(today_prices) if p["spot_price_vat_and_fee"] <= first_quantile_treshold]
            today_middle_price_indexes = [i for i, p in enumerate(today_prices) if first_quantile_treshold < p["spot_price_vat_and_fee"] <= second_quantile_treshold]
            today_expensive_price_indexes = [i for i, p in enumerate(today_prices) if p["spot_price_vat_and_fee"] > second_quantile_treshold]

            if tomorrow_prices := self.coordinator.data.get("tomorrow_prices", []):
                tomorrow_min_price = min((p["spot_price_vat_and_fee"] for p in tomorrow_prices), default=None)
                tomorrow_max_price = max((p["spot_price_vat_and_fee"] for p in tomorrow_prices), default=None)

                first_quantile_treshold = (tomorrow_max_price - tomorrow_min_price)/3 + tomorrow_min_price
                second_quantile_treshold = 2*(tomorrow_max_price - tomorrow_min_price)/3 + tomorrow_min_price

                tomorrow_cheap_price_indexes = [i for i, p in enumerate(tomorrow_prices) if p["spot_price_vat_and_fee"] <= first_quantile_treshold]
                tomorrow_middle_price_indexes = [i for i, p in enumerate(tomorrow_prices) if first_quantile_treshold < p["spot_price_vat_and_fee"] <= second_quantile_treshold]
                tomorrow_expensive_price_indexes = [i for i, p in enumerate(tomorrow_prices) if p["spot_price_vat_and_fee"] > second_quantile_treshold]

            return {
                "spot_price": current_price_info.get("spot_price"),
                "current_price_index": current_price_index,
                "time_start": current_price_info.get("time_start"),
                "time_end": current_price_info.get("time_end"),
                "spot_interval": spot_interval,
                "today_min_price": today_min_price,
                "today_max_price": today_max_price,
                "today_cheap_price_indexes": today_cheap_price_indexes,
                "today_middle_price_indexes": today_middle_price_indexes,
                "today_expensive_price_indexes": today_expensive_price_indexes,
                "tomorrow_min_price": tomorrow_min_price if tomorrow_prices else None,
                "tomorrow_max_price": tomorrow_max_price if tomorrow_prices else None,
                "tomorrow_cheap_price_indexes": tomorrow_cheap_price_indexes if tomorrow_prices else None,
                "tomorrow_middle_price_indexes": tomorrow_middle_price_indexes if tomorrow_prices else None,
                "tomorrow_expensive_price_indexes": tomorrow_expensive_price_indexes if tomorrow_prices else None,
                "today_prices": today_prices,
                "tomorrow_prices": tomorrow_prices
            }
        return None

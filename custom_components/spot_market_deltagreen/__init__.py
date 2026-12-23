from datetime import timedelta, datetime
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import DOMAIN, DELTA_GREEN_API_URL, CZ_VAT_RATE

_LOGGER = logging.getLogger(__name__)

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Nastavení integrace z konfiguračního vstupu."""

    async def fetch_prices_delta_green():
        session = async_get_clientsession(hass)
        async with session.get(DELTA_GREEN_API_URL, timeout=10) as resp:
            resp.raise_for_status()  # Vyvolá výjimku, pokud je status kód chybný
            response_data = await resp.json()

            spot_interval = 60
            today_prices = []
            if raw_today_prices := response_data.get("todayHourlyPrices", []):
                spot_interval = 24 * 60 / len(raw_today_prices)
                current_time = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
                for spot_price in raw_today_prices:
                    today_prices.append({
                        "time_start": current_time,
                        "time_end": (current_time + timedelta(minutes=spot_interval-1, seconds=59)),
                        "spot_price": spot_price,
                        "spot_price_vat_and_fee": spot_price * (100 + CZ_VAT_RATE)/100
                    })
                    current_time += timedelta(minutes=spot_interval)

            tomorrow_prices = []
            if raw_tomorrow_prices := response_data.get("tomorrowHourlyPrices", []):
                spot_interval = 24 * 60 / len(raw_tomorrow_prices)
                current_time = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
                for spot_price in raw_tomorrow_prices:
                    tomorrow_prices.append({
                        "time_start": current_time,
                        "time_end": (current_time + timedelta(minutes=spot_interval-1, seconds=59)),
                        "spot_price": spot_price,
                        "spot_price_vat_and_fee": spot_price * (100 + CZ_VAT_RATE)/100
                    })
                    current_time += timedelta(minutes=spot_interval)

            return {
                "today_prices": today_prices,
                "tomorrow_prices": tomorrow_prices,
                "spot_interval": spot_interval          # Minutes per price interval
            }

    coordinator = DataUpdateCoordinator(
        hass,
        _LOGGER,
        name="spot_prices_coordinator",
        update_method=fetch_prices_delta_green,
        update_interval=timedelta(minutes=60)
    )

    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, ["sensor", "number"])

    return True

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Odebrání integrace."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, ["sensor", "number"])
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
    return unload_ok

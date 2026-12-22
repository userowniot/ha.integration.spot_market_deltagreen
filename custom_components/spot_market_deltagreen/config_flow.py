from homeassistant import config_entries
import voluptuous as vol
from .const import DOMAIN

class SpotPricesConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Konfigurační průvodce pro spotové ceny."""
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="Spotové Ceny DeltaGreen", data=user_input)

        # Zde můžete popřípadě přidat formulářové vstupy (např. výběr měny/oblasti)
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({})
        )

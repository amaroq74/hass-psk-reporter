"""Setup and options forms."""

from typing import Any

import probatio
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
)

from .const import (
    CONF_GRID,
    CONF_POLL_INTERVAL,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
    MAX_POLL_INTERVAL,
    MIN_POLL_INTERVAL,
)
from .psk import (
    InvalidGrid,
    PskReporterError,
    fetch_activity,
    grid_from_location,
    normalize_grid,
)


class PskReporterConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a grid square."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the grid square and check PSK Reporter answers."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                grid = normalize_grid(user_input[CONF_GRID])
            except InvalidGrid as err:
                errors[CONF_GRID] = err.error_key
            else:
                await self.async_set_unique_id(grid)
                self._abort_if_unique_id_configured()
                try:
                    await fetch_activity(async_get_clientsession(self.hass), grid)
                except PskReporterError:
                    errors["base"] = "cannot_connect"
                else:
                    return self.async_create_entry(
                        title=f"PSK Reporter {grid}", data={CONF_GRID: grid}
                    )

        default = grid_from_location(
            self.hass.config.latitude, self.hass.config.longitude
        )
        if user_input is not None:
            default = user_input[CONF_GRID]
        schema = {probatio.Required(CONF_GRID, default=default): TextSelector()}
        return self.async_show_form(
            step_id="user", data_schema=probatio.Schema(schema), errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> PskReporterOptionsFlow:
        """Return the form for changing the poll interval."""
        return PskReporterOptionsFlow()


class PskReporterOptionsFlow(OptionsFlowWithReload):
    """Change how often PSK Reporter is polled."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the poll interval for editing."""
        if user_input is not None:
            return self.async_create_entry(
                data={CONF_POLL_INTERVAL: int(user_input[CONF_POLL_INTERVAL])}
            )
        current = self.config_entry.options.get(
            CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL
        )
        schema = {
            probatio.Required(CONF_POLL_INTERVAL, default=current): NumberSelector(
                NumberSelectorConfig(
                    min=MIN_POLL_INTERVAL,
                    max=MAX_POLL_INTERVAL,
                    step=1,
                    mode=NumberSelectorMode.BOX,
                    unit_of_measurement="min",
                )
            )
        }
        return self.async_show_form(step_id="init", data_schema=probatio.Schema(schema))

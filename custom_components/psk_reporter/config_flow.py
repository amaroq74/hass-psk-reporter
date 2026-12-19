"""Config flow for PSK Reporter."""

from homeassistant.config_entries import ConfigFlow

from .const import DOMAIN


class PskReporterConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a grid square."""

    VERSION = 1

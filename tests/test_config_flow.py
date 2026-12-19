"""Tests for the setup and options forms."""

from datetime import timedelta

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType, InvalidData

from custom_components.psk_reporter.const import CONF_GRID, DOMAIN
from tests.conftest import make_entry, serve, setup_entry


async def open_form(hass):
    """Open the setup form from a made-up home location in EN00."""
    hass.config.latitude, hass.config.longitude = 40.5, -99.5
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )


def default_of(result, key):
    """Return a form field's default value."""
    for field in result["data_schema"].schema:
        if field == key:
            return field.default()
    raise KeyError(key)


async def test_form_defaults_to_home_grid(hass):
    result = await open_form(hass)
    assert result["type"] is FlowResultType.FORM
    assert default_of(result, CONF_GRID) == "EN00"


async def test_create_entry(hass, mock_busy):
    result = await open_form(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_GRID: " cm87 "}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "PSK Reporter CM87"
    assert result["data"] == {"grid": "CM87"}
    assert result["result"].unique_id == "CM87"


@pytest.mark.parametrize(
    ("grid", "key"), [("ZZ99", "invalid_grid"), ("CM87ux", "grid_too_precise")]
)
async def test_invalid_grid(hass, aioclient_mock, grid, key):
    result = await open_form(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_GRID: grid}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"grid": key}
    assert aioclient_mock.call_count == 0


async def test_cannot_connect(hass, aioclient_mock):
    serve(aioclient_mock, status=500)
    result = await open_form(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_GRID: "CM87"}
    )
    assert result["errors"] == {"base": "cannot_connect"}
    serve(aioclient_mock, text="# grid CM87, 5 mins\n")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_GRID: "CM87"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_non_summary_reply_cannot_connect(hass, aioclient_mock):
    serve(aioclient_mock, text="<html>Service Unavailable</html>")
    result = await open_form(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_GRID: "CM87"}
    )
    assert result["errors"] == {"base": "cannot_connect"}


async def test_duplicate_grid_any_case(hass, mock_busy):
    make_entry("CM87").add_to_hass(hass)
    result = await open_form(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_GRID: "cm87"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_options_flow_sets_interval_and_reloads(hass, mock_busy):
    entry = await setup_entry(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"poll_interval": 5}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"poll_interval": 5}
    assert entry.runtime_data.update_interval == timedelta(minutes=5)


@pytest.mark.parametrize("minutes", [4, 61])
async def test_options_flow_rejects_out_of_range(hass, mock_busy, minutes):
    entry = await setup_entry(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    with pytest.raises(InvalidData):
        await hass.config_entries.options.async_configure(
            result["flow_id"], {"poll_interval": minutes}
        )

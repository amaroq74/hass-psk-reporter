"""Tests for the coordinator and the band score sensors."""

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType

from custom_components.psk_reporter.const import DOMAIN
from custom_components.psk_reporter.psk import BANDS
from tests.conftest import advance, serve, setup_entry

SAMPLE = "7070000 10 2 1 3\n14074000 7 4 2 2\n# grid CM87, 5 mins\n"
FORTY = "sensor.psk_reporter_cm87_40m_score"


async def test_twelve_sensors_with_expected_ids(hass, aioclient_mock):
    serve(aioclient_mock, text=SAMPLE)
    await setup_entry(hass)
    for band in BANDS:
        assert hass.states.get(f"sensor.psk_reporter_cm87_{band}_score")
    state = hass.states.get(FORTY)
    assert state.state == "10"
    assert state.attributes["spots"] == 2
    assert state.attributes["tx"] == 1
    assert state.attributes["rx"] == 3
    assert state.attributes["state_class"] == "measurement"
    assert state.attributes["icon"] == "mdi:gauge"
    assert hass.states.get("sensor.psk_reporter_cm87_80m_score").state == "0"


async def test_device(hass, aioclient_mock):
    serve(aioclient_mock, text=SAMPLE)
    entry = await setup_entry(hass)
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert len(devices) == 1
    device = devices[0]
    assert device.identifiers == {(DOMAIN, entry.entry_id)}
    assert device.name == "PSK Reporter CM87"
    assert device.manufacturer == "PSK Reporter"
    assert device.entry_type is DeviceEntryType.SERVICE
    entities = er.async_entries_for_device(er.async_get(hass), device.id)
    assert len(entities) == 12


async def test_setup_retries_when_down(hass, aioclient_mock):
    serve(aioclient_mock, status=500)
    entry = await setup_entry(hass)
    assert entry.state is ConfigEntryState.SETUP_RETRY


@pytest.mark.parametrize("failure", [{"status": 500}, {"exc": TimeoutError()}])
async def test_unavailable_then_recovers(hass, aioclient_mock, freezer, failure):
    serve(aioclient_mock, text=SAMPLE)
    await setup_entry(hass)
    serve(aioclient_mock, **failure)
    await advance(hass, freezer, 10)
    assert hass.states.get(FORTY).state == STATE_UNAVAILABLE
    serve(aioclient_mock, text=SAMPLE)
    await advance(hass, freezer, 10)
    assert hass.states.get(FORTY).state == "10"


async def test_parse_failure_makes_unavailable(hass, aioclient_mock, freezer):
    serve(aioclient_mock, text=SAMPLE)
    await setup_entry(hass)
    serve(aioclient_mock, text="<html>oops</html>")
    await advance(hass, freezer, 10)
    assert hass.states.get(FORTY).state == STATE_UNAVAILABLE


async def test_poll_interval_option(hass, aioclient_mock, freezer):
    serve(aioclient_mock, text=SAMPLE)
    await setup_entry(hass, poll_interval=5)
    calls = aioclient_mock.call_count
    await advance(hass, freezer, 5)
    assert aioclient_mock.call_count == calls + 1


async def test_default_poll_interval(hass, aioclient_mock, freezer):
    serve(aioclient_mock, text=SAMPLE)
    await setup_entry(hass)
    calls = aioclient_mock.call_count
    await advance(hass, freezer, 5)
    assert aioclient_mock.call_count == calls
    await advance(hass, freezer, 5)
    assert aioclient_mock.call_count == calls + 1


async def test_unload(hass, aioclient_mock):
    serve(aioclient_mock, text=SAMPLE)
    entry = await setup_entry(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED

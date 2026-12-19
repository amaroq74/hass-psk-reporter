# PSK Reporter Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A HACS-installable Home Assistant integration that polls PSK Reporter's per-grid activity summary and exposes 12 band score sensors.

**Architecture:** A pure client module (`psk.py`, aiohttp only, no HA imports) fetches and parses the summary. One `DataUpdateCoordinator` per config entry polls it, and 12 `CoordinatorEntity` sensors read from the coordinator. Config flow takes the grid square; options flow takes the poll interval.

**Tech Stack:** Python 3.14, Home Assistant 2026.10.4+, aiohttp (HA's shared session), pytest + `pytest-homeassistant-custom-component==0.13.375`, ruff.

**Spec:** `docs/superpowers/specs/2026-12-18-psk-reporter-design.md`

## Global Constraints

- Repo root: `/amaroq/home/ryan/projects/hass-psk-reporter` (branch `main`). All paths below are relative to it.
- Domain `psk_reporter`; name `PSK Reporter`; integration code in `custom_components/psk_reporter/`.
- Home Assistant 2026.10.4 or later; Python 3.14; no third-party `requirements` in the manifest.
- Follow `~/projects/hass-satpasses` conventions (tooling, test helpers, `entry.runtime_data`, `has_entity_name`). Copy from it when in doubt.
- Endpoint: `https://pskreporter.info/cgi-bin/psk-freq.pl?grid=<GRID>` (not `www.`). Timeout 30 s. HA's shared aiohttp session, default User-Agent.
- No real network in tests; everything goes through `aioclient_mock`.
- Never commit the owner's coordinates or callsign. The 4-character grid `CM87` may appear in tests and examples.
- Run all commands from the repo root with the venv active (`source .venv/bin/activate`).
- Delivery ends at local commits. Do not push or tag.
- Every commit message ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **HA home location at a boundary or unset (0,0; latitude 90; longitude 180):** the grid default must still be a valid 4-character square, not an exception or an out-of-range letter. Tested in Task 1 (`test_grid_from_location_edges`).
2. **PSK Reporter returns 200 with an HTML error page:** the poll must fail and the sensors go unavailable, not show all zeros. Tested in Task 1 (`test_parse_rejects_html`).
3. **Whitespace variation (CRLF line endings, repeated spaces, trailing blank line):** must parse the same as clean input. Tested in Task 1 (`test_parse_tolerates_whitespace`).
4. **A user types ` cm87 ` when `CM87` is already configured:** must abort as `already_configured`, not create a duplicate. Tested in Task 3 (`test_duplicate_grid_any_case`).
5. **Request timeout during a scheduled poll:** sensors go unavailable, then recover on the next good poll. Tested in Task 2 (`test_unavailable_then_recovers`, parametrized over a timeout and HTTP 500).

---

### Task 1: Repo tooling and the PSK Reporter client

**Files:**
- Create: `pyproject.toml`, `requirements_test.txt`, `.gitignore`, `LICENSE` (GPLv3, copied from hass-satpasses), `hacs.json`, `.github/workflows/ci.yml`, `.github/workflows/release.yml`
- Create: `custom_components/psk_reporter/__init__.py` (docstring only for now), `custom_components/psk_reporter/manifest.json`, `custom_components/psk_reporter/const.py`, `custom_components/psk_reporter/psk.py`
- Create: `tests/__init__.py`, `tests/conftest.py`, `tests/test_psk.py`, `tests/fixtures/busy.txt`, `tests/fixtures/quiet.txt`

**Interfaces:**
- Produces (`const.py`): `DOMAIN = "psk_reporter"`, `CONF_GRID = "grid"`, `CONF_POLL_INTERVAL = "poll_interval"`, `DEFAULT_POLL_INTERVAL = 10`, `MIN_POLL_INTERVAL = 5`, `MAX_POLL_INTERVAL = 60` (minutes).
- Produces (`psk.py`, no `homeassistant` imports):
  - `ACTIVITY_URL = "https://pskreporter.info/cgi-bin/psk-freq.pl"`
  - `BANDS: dict[str, tuple[int, int]]`: the 12 bands in spec order (`"160m"` … `"2m"`), inclusive Hz edges copied from the spec table.
  - `@dataclass(frozen=True) class BandActivity: score: int = 0; spots: int = 0; tx: int = 0; rx: int = 0`
  - `class PskReporterError(Exception)`, with subclasses `PskConnectionError` and `PskParseError`.
  - `class InvalidGrid(ValueError)` with attribute `error_key: str`, either `"invalid_grid"` or `"grid_too_precise"`.
  - `def normalize_grid(value: str) -> str`: strips and uppercases, then accepts `^[A-R]{2}([0-9]{2})?$`. A valid 6-character subsquare (`^[A-R]{2}[0-9]{2}[A-X]{2}$`) raises `InvalidGrid("grid_too_precise")`. Anything else raises `InvalidGrid("invalid_grid")`.
  - `def grid_from_location(latitude: float, longitude: float) -> str`: the 4-character Maidenhead square, with latitude clamped to [-90, 89.999999] and longitude to [-180, 179.999999].
  - `def parse(text: str) -> dict[str, BandActivity]`: all 12 bands, in `BANDS` order.
  - `async def fetch(session: aiohttp.ClientSession, grid: str) -> str`: GET `ACTIVITY_URL` with `params={"grid": grid}` and `ClientTimeout(total=30)`. Raises `PskConnectionError` on `aiohttp.ClientError`, `TimeoutError` or non-200.
  - `async def fetch_activity(session: aiohttp.ClientSession, grid: str) -> dict[str, BandActivity]`: `parse(await fetch(...))`.
- Produces (`tests/conftest.py`): autouse `_custom_integrations(enable_custom_integrations)` fixture; `FIXTURES = Path(__file__).parent / "fixtures"`; `def fixture_text(name: str) -> str`.

- [ ] **Step 1: Tooling**

Create a Python 3.14 venv (`python3.14 -m venv .venv`). Copy `pyproject.toml` and `.gitignore` from `~/projects/hass-satpasses` unchanged. Copy `requirements_test.txt` without the `skyfield` line. Copy both workflows, replacing `satpasses` with `psk_reporter` in `release.yml`. Write `hacs.json` as `{"name": "PSK Reporter", "homeassistant": "2026.10.4", "render_readme": true}`. Write the manifest from the spec's Packaging section, with `version` set to `0.1.0`. Run `pip install -r requirements_test.txt`.

- [ ] **Step 2: Record fixtures**

```bash
curl -sL --max-time 30 'https://pskreporter.info/cgi-bin/psk-freq.pl?grid=CM87' > tests/fixtures/busy.txt
curl -sL --max-time 30 'https://pskreporter.info/cgi-bin/psk-freq.pl?grid=ZZ99' > tests/fixtures/quiet.txt
```

Expected: `busy.txt` has at least 5 data lines and ends with the two `#` lines. `quiet.txt` is only `# frequency score #spots #tx #rx` and `# grid ZZ99, 5 mins` (the minutes figure may differ). If CM87 is quiet when recorded, use `grid=CM` instead. Tests below must not depend on the recorded values except through the checks named.

- [ ] **Step 3: Write the failing tests in `tests/test_psk.py`**

- `test_parse_sums_by_band`: inline text with `"7070000 10 2 1 3\n7080000 5 1 0 1\n14074000 7 4 2 2\n# frequency score #spots #tx #rx\n"` → `result["40m"] == BandActivity(15, 3, 1, 4)`, `result["20m"] == BandActivity(7, 4, 2, 2)`, `result["80m"] == BandActivity()`, `list(result) == list(BANDS)`.
- `test_parse_band_edges_inclusive_and_out_of_band_ignored`: lines at `1800000`, `2000000` (both 160m), `2000001` and `5000000` (neither) → `result["160m"].score` is the sum of the first two; the total score over all bands excludes the others.
- `test_parse_quiet_fixture`: `parse(fixture_text("quiet.txt"))` → every band equals `BandActivity()`.
- `test_parse_busy_fixture`: the sum of all scores > 0, and every value is non-negative.
- `test_parse_rejects_malformed_line`: `"7070000 10 2 1\n"` (4 fields) and `"7070000 ten 2 1 3\n"` → `pytest.raises(PskParseError)`.
- `test_parse_rejects_html`: `"<html><body>Service Unavailable</body></html>"` → `PskParseError`.
- `test_parse_tolerates_whitespace`: `"7070000  10 2 1 3\r\n\r\n14074000 7 4 2 2  \r\n"` parses to the same 40m and 20m values as clean input.
- `test_normalize_grid`: `" cm87 "` → `"CM87"`, `"cm"` → `"CM"`. `"CM87ux"` raises `InvalidGrid` with `error_key == "grid_too_precise"`. `"ZZ99"`, `"C"`, `"CM8"`, `"CM87u"`, `""` and `"12AB"` raise with `error_key == "invalid_grid"`.
- `test_grid_from_location`: `(37.5, -122.5)` → `"CM87"`; `(40.5, -99.5)` → `"EN00"`; `(-33.9, 151.2)` → `"QF56"`.
- `test_grid_from_location_edges`: `(0, 0)`, `(90, 180)`, `(-90, -180)`; each result passes `normalize_grid` unchanged.
- `test_fetch_returns_text(aioclient_mock)`: register `ACTIVITY_URL` with `params={"grid": "CM87"}` and the busy text; `await fetch(async_get_clientsession(hass), "CM87")` returns it. Uses the `hass` fixture.
- `test_fetch_errors(aioclient_mock)`, parametrized over `status=500`, `exc=TimeoutError()` and `exc=aiohttp.ClientError()` → `PskConnectionError`.

- [ ] **Step 4: Run and see them fail**

Run: `pytest tests/test_psk.py -v`
Expected: FAIL at import (`psk` not defined).

- [ ] **Step 5: Implement `const.py` and `psk.py` per the Interfaces block**

`parse`: skip lines that are blank after `strip()` or that start with `#`. Every other line must `split()` into exactly 5 integers, or raise `PskParseError` naming the line. Add each line's four counts to every band whose range contains the frequency.

- [ ] **Step 6: Run and see them pass, then lint**

Run: `pytest tests/test_psk.py -v && ruff check . && ruff format --check .`
Expected: all pass, no ruff findings.

- [ ] **Step 7: Commit**

```bash
git add -A && git commit -m "feat: PSK Reporter activity client and repo tooling"
```

---

### Task 2: Coordinator and band sensors

**Files:**
- Modify: `custom_components/psk_reporter/__init__.py`
- Create: `custom_components/psk_reporter/coordinator.py`, `custom_components/psk_reporter/sensor.py`
- Modify: `tests/conftest.py`
- Test: `tests/test_sensor.py`

**Interfaces:**
- Consumes: `fetch_activity`, `BandActivity`, `BANDS`, `PskReporterError` from Task 1; the `const.py` names.
- Produces:
  - `coordinator.py`: `type PskConfigEntry = ConfigEntry[PskCoordinator]`. `class PskCoordinator(DataUpdateCoordinator[dict[str, BandActivity]])` with `__init__(self, hass: HomeAssistant, entry: PskConfigEntry)`. Its name is the entry title. `update_interval = timedelta(minutes=entry.options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL))`. `_async_update_data` calls `fetch_activity(async_get_clientsession(hass), entry.data[CONF_GRID])` and turns a `PskReporterError` into `UpdateFailed`.
  - `__init__.py`: `PLATFORMS = [Platform.SENSOR]`. `async_setup_entry` creates the coordinator, calls `await coordinator.async_config_entry_first_refresh()`, sets `entry.runtime_data`, forwards platforms, and registers `entry.add_update_listener` to reload the entry on options change. `async_unload_entry` unloads platforms.
  - `sensor.py`: `class BandScoreSensor(CoordinatorEntity[PskCoordinator], SensorEntity)` with:
    - `_attr_has_entity_name = True`, `_attr_name = f"{band} score"`, `_attr_unique_id = f"{entry.entry_id}_{band}_score"`
    - `_attr_state_class = SensorStateClass.MEASUREMENT`, `_attr_icon = "mdi:gauge"`
    - `_unrecorded_attributes = frozenset({"spots", "tx", "rx"})`
    - `native_value = data[band].score`, `extra_state_attributes = {"spots", "tx", "rx"}` taken from the same `BandActivity`
    - `DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name=entry.title, manufacturer="PSK Reporter", entry_type=DeviceEntryType.SERVICE)`
  - `tests/conftest.py` adds: `def make_entry(grid: str = "CM87", **options) -> MockConfigEntry` (title `f"PSK Reporter {grid}"`, `data={CONF_GRID: grid}`, `unique_id=grid`); `async def setup_entry(hass, **options) -> MockConfigEntry`; `async def advance(hass, freezer, minutes: int) -> None` (moves the clock and fires time changed, as in hass-satpasses); and a `mock_busy(aioclient_mock)` fixture serving `busy.txt` for `grid=CM87`.

- [ ] **Step 1: Write the failing tests in `tests/test_sensor.py`**

Use an inline response for exact values: `SAMPLE = "7070000 10 2 1 3\n14074000 7 4 2 2\n# grid CM87, 5 mins\n"`.

- `test_twelve_sensors_with_expected_ids`: after setup, entity IDs `sensor.psk_reporter_cm87_{band}_score` exist for every band in `BANDS`. `sensor.psk_reporter_cm87_40m_score` has state `"10"` and attributes `spots == 2`, `tx == 1`, `rx == 3`, `state_class == "measurement"`, `icon == "mdi:gauge"`. `sensor.psk_reporter_cm87_80m_score` has state `"0"`.
- `test_device`: one device with identifier `(DOMAIN, entry.entry_id)`, name `"PSK Reporter CM87"`, manufacturer `"PSK Reporter"`, `entry_type == DeviceEntryType.SERVICE`; all 12 entities belong to it.
- `test_setup_retries_when_down`: the first fetch returns 500 → `entry.state is ConfigEntryState.SETUP_RETRY`.
- `test_unavailable_then_recovers`, parametrized over `{"status": 500}` and `{"exc": TimeoutError()}`. Set up with `SAMPLE`, then swap the mock to fail (`aioclient_mock.clear_requests()` then re-register) and `advance(10)`: the 40m state is `"unavailable"`. Swap back to `SAMPLE` and `advance(10)`: state `"10"`.
- `test_parse_failure_makes_unavailable`: after setup, serve `"<html>oops</html>"`, `advance(10)` → `"unavailable"`.
- `test_poll_interval_option`: `setup_entry(hass, poll_interval=5)`; after `advance(5)`, the mock's `call_count` went up by 1. With the default, `advance(5)` makes no new call and `advance(10)` does.
- `test_unload`: `hass.config_entries.async_unload(entry.entry_id)` returns True, and the state becomes `NOT_LOADED`.

- [ ] **Step 2: Run and see them fail**

Run: `pytest tests/test_sensor.py -v`
Expected: FAIL (integration has no `async_setup_entry`).

- [ ] **Step 3: Implement `coordinator.py`, `sensor.py` and `__init__.py` per the Interfaces block**

- [ ] **Step 4: Run all tests and lint**

Run: `pytest -v && ruff check . && ruff format --check .`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: polling coordinator and band score sensors"
```

---

### Task 3: Config and options flows

**Files:**
- Create: `custom_components/psk_reporter/config_flow.py`, `custom_components/psk_reporter/strings.json`, `custom_components/psk_reporter/translations/en.json` (identical to `strings.json`)
- Test: `tests/test_config_flow.py`

**Interfaces:**
- Consumes: `normalize_grid`, `InvalidGrid`, `grid_from_location`, `fetch`, `PskReporterError` from Task 1; `make_entry` and `setup_entry` from Task 2's conftest.
- Produces:
  - `class PskReporterConfigFlow(ConfigFlow, domain=DOMAIN)`, `VERSION = 1`. Step `user` has one field, `CONF_GRID` (string), defaulting to `grid_from_location(hass.config.latitude, hass.config.longitude)`. On submit:
    1. Run `normalize_grid`; an `InvalidGrid` becomes `errors[CONF_GRID] = err.error_key`.
    2. `await self.async_set_unique_id(grid)` and `self._abort_if_unique_id_configured()`.
    3. `await fetch(...)`; a `PskReporterError` becomes `errors["base"] = "cannot_connect"`.
    4. Otherwise `async_create_entry(title=f"PSK Reporter {grid}", data={CONF_GRID: grid})`.
  - `async_get_options_flow` returns `PskReporterOptionsFlow(OptionsFlow)`. Step `init` has `CONF_POLL_INTERVAL` as `vol.All(vol.Coerce(int), vol.Range(min=MIN_POLL_INTERVAL, max=MAX_POLL_INTERVAL))`, defaulting to the current option or `DEFAULT_POLL_INTERVAL`, and saves it as `options`.
  - Text in `strings.json`: user step title `"Add a grid square"` with description `"Band activity is reported for stations in this grid square."`. Field label `"Grid square"`; field description `"2 or 4 characters, such as CM or CM87."`. Errors:
    - `invalid_grid`: `"Enter a 2 or 4 character Maidenhead grid, such as CM or CM87."`
    - `grid_too_precise`: `"PSK Reporter only supports 2 or 4 character grids. Use the first 4 characters."`
    - `cannot_connect`: `"Could not reach PSK Reporter. Try again."`
    - abort `already_configured`: `"This grid square is already set up."`

    Options step title `"Polling"`, field label `"Poll interval (minutes)"`, field description `"PSK Reporter summarises the last 5 minutes. 5 sees all activity; 10 sees half with half the requests."`

- [ ] **Step 1: Write the failing tests in `tests/test_config_flow.py`**

Set `hass.config.latitude, hass.config.longitude = 40.5, -99.5` where a default matters.

- `test_form_defaults_to_home_grid`: the user step form's `CONF_GRID` default is `"EN00"`.
- `test_create_entry`: submit `" cm87 "` with `mock_busy` → `type == FlowResultType.CREATE_ENTRY`, `title == "PSK Reporter CM87"`, `data == {"grid": "CM87"}`, `result["result"].unique_id == "CM87"`.
- `test_invalid_grid`, parametrized over `("ZZ99", "invalid_grid")` and `("CM87ux", "grid_too_precise")` → form shown again with `errors == {"grid": key}`, and no HTTP call made.
- `test_cannot_connect`: fetch returns 500 → `errors == {"base": "cannot_connect"}`. Retrying with the mock fixed creates the entry.
- `test_duplicate_grid_any_case`: `make_entry("CM87").add_to_hass(hass)`; submit `"cm87"` → `type == FlowResultType.ABORT`, `reason == "already_configured"`.
- `test_options_flow_sets_interval_and_reloads`: set up an entry, open the options flow, submit `{"poll_interval": 5}`. Then `entry.options == {"poll_interval": 5}`, and `entry.runtime_data.update_interval == timedelta(minutes=5)` after `async_block_till_done`.
- `test_options_flow_rejects_out_of_range`: `4` and `61` raise `vol.Invalid`/`InvalidData` on submit.

- [ ] **Step 2: Run and see them fail**

Run: `pytest tests/test_config_flow.py -v`
Expected: FAIL (no config flow).

- [ ] **Step 3: Implement `config_flow.py`, `strings.json` and `translations/en.json`**

- [ ] **Step 4: Run all tests and lint**

Run: `pytest -v && ruff check . && ruff format --check .`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: config flow for grid square and options flow for poll interval"
```

---

### Task 4: README

**Files:**
- Create: `README.md`

**Interfaces:**
- Consumes: entity naming from Task 2; the flow text from Task 3.

- [ ] **Step 1: Write `README.md`**

Sections, in order:
1. **What it does:** one paragraph.
2. **Installation:** HACS custom repository `https://github.com/amaroq74/hass-psk-reporter`, category Integration, then Settings → Devices & services → Add integration → PSK Reporter.
3. **Configuration:** grid square (2 or 4 characters, pre-filled from home location; 6 characters not supported by PSK Reporter). Poll interval (5–60 minutes, default 10, with the 5-minute window note).
4. **Entities:** a table of the 12 bands and their edges from the spec, the example ID `sensor.psk_reporter_cm87_20m_score`, and the attributes `spots`, `tx`, `rx` (named after PSK Reporter's column header, not recorded in history).
5. **Data source:** the undocumented endpoint, no published rate limit, and why polling more often than every 5 minutes isn't offered.
6. **Replacing existing sensors (optional):** generic instructions for keeping old entity IDs and their history:
   - Stop whatever wrote the old states.
   - Remove the old registry entries that hold the IDs.
   - Rename each new entity to the old ID in its entity settings.
   - Long-term statistics are stored by entity ID, so history carries on.

   Use `sensor.20m_score` as the example. No owner-specific paths.
7. **License:** GPLv3.

- [ ] **Step 2: Check links and lint**

Run: `ruff check . && ruff format --check . && pytest -q`
Expected: all pass. Read the README once against the spec for wrong numbers (band edges, interval range, timeout).

- [ ] **Step 3: Commit**

```bash
git add README.md && git commit -m "docs: README"
```

---

## After the build (not part of this plan)

These steps from the spec run against the live HA install, only with the owner's go-ahead:
- pushing to GitHub and tagging `v0.1.0`
- the switchover in `/amaroq/hass`: retire `psk_poll.py`, add the CM87 entry, remove the 11 orphaned MQTT registry entries, and rename the 12 entities to `sensor.<band>_score`

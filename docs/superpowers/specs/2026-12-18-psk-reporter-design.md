# PSK Reporter for Home Assistant: Design

Status: approved 2026-12-18. Items marked **(call)** were decided by the author,
not requested by the owner.

## Intent

A Home Assistant custom integration that shows current amateur radio band
activity around a Maidenhead grid square, using PSK Reporter's per-grid
activity summary. It replaces the owner's pyscript `psk_poll.py`
(`/amaroq/hass/config/pyscript/psk_poll.py`), which polls the same data every
10 minutes and writes untracked `sensor.<band>_score` states.

Understood purpose (the owner's reading was not contradicted): an at-a-glance
answer to "which bands are open around here right now", on a dashboard and
possibly in automations.

## Goals

- One sensor per band, 160m through 2m (the same 12 bands as the pyscript),
  whose state is the band's summed activity score.
- Real entities: unique IDs, grouped under a device, editable in the UI,
  long-term statistics (`state_class: measurement`).
- Sensors go `unavailable` when PSK Reporter cannot be reached or returns
  something unparseable, and recover on the next successful poll.
- Requests never hang: every request has a timeout.
- Set up entirely in the Home Assistant UI (config flow), no YAML.
- Installable through HACS as a custom repository, published at
  `github.com/amaroq74/hass-psk-reporter`.

## Non-goals for this version

- Reception reports for the owner's callsign ("who is hearing me"). Discussed
  and deliberately deferred by the owner. If it comes back, the owner chose
  polling the official query API (`retrieve.pskreporter.info/query`, at most
  once every 5 minutes) over the MQTT feed. Nothing in this version needs to
  prepare for it beyond keeping the fetch/parse code separate from entities.
- The live MQTT feed.
- Per-mode breakdowns, maps, a custom card, notifications, blueprints.
- Bands beyond the existing 12.

## Anti-goals

- Loading PSK Reporter more than the pyscript does today.
- Silently showing stale numbers as if current.
- Committing the owner's location or callsign. The owner's grid (CM87) is a
  4-character square, roughly 100 x 200 km, and already public on their
  station; it may appear in examples and tests. **(call)**

## The data source (verified 2026-12-18)

`GET https://pskreporter.info/cgi-bin/psk-freq.pl?grid=<GRID>`

- The pyscript uses `www.pskreporter.info`, which now 301-redirects to
  `pskreporter.info`. Use `pskreporter.info` directly.
- Plain text (`text/plain; charset=utf-8`). One line per active frequency:
  `frequency score spots tx rx`, all integers, space-separated, frequency in Hz.
  Example: `7080000 2317 327 5 8`.
- Comment lines start with `#`. The response ends with
  `# frequency score #spots #tx #rx` and `# grid CM87, 5 mins`. The summary
  covers the last 5 minutes. A `mins=` parameter is accepted but ignored.
- Grid is case-insensitive and is matched as a prefix. 2-character fields
  (`CM`) and 4-character squares (`CM87`) return data. A 6-character subsquare
  (`CM87ux`) returns only comment lines, as does a valid but quiet grid
  (`ZZ99`). An empty result is therefore normal, not an error.
- Accepts a Home Assistant-style User-Agent (`HomeAssistant/... aiohttp/...`).
  The pyscript's fake `Wget` User-Agent is not needed.
- Undocumented endpoint: PSK Reporter's developer page does not mention it. No
  rate limit is published.

## Approaches considered

1. **Custom integration with one polling coordinator (chosen).** A
   `DataUpdateCoordinator` fetches the summary for the configured grid on an
   interval, and 12 sensor entities read from it. Standard HA pattern for a
   polled web service; same shape as the owner's `hass-satpasses`.
2. **YAML REST or multiscrape sensor.** No new code, but summing per band in a
   Jinja template is awkward and the owner asked for a proper integration.
3. **PSK Reporter MQTT feed.** Carries individual reception reports, not the
   per-grid activity summary, so it cannot produce these numbers.

## Design

### Packaging and tooling

Mirror `~/projects/hass-satpasses`:

- `custom_components/psk_reporter/` with `manifest.json`
  (`domain: psk_reporter`, `name: PSK Reporter`, `config_flow: true`,
  `integration_type: service`, `iot_class: cloud_polling`, `codeowners:
  ["@amaroq74"]`, documentation and issue tracker on the GitHub repo, no
  `requirements`, starting `version: 0.1.0`) **(call)**.
- `hacs.json` with the same minimum Home Assistant version as hass-satpasses
  (2026.10.4) **(call)**.
- `pyproject.toml` (pytest `asyncio_mode = "auto"`, ruff `py314`),
  `requirements_test.txt` (`pytest-homeassistant-custom-component` at the same
  pin as hass-satpasses, plus `ruff`), `.gitignore`, GPLv3 `LICENSE` (changed from MIT during the build to match the owner's other repos), `README.md`.
- `.github/workflows/ci.yml` (ruff check, ruff format check, pytest, hassfest,
  HACS action ignoring brands) and `release.yml` (tag must match manifest
  version), copied from hass-satpasses with the domain changed.
- Translations in `translations/en.json` (and `strings.json` if hassfest
  requires it).

### Configuration

Config flow, one step:

- **Grid square**, required. Pre-filled with the 4-character Maidenhead square
  computed from HA's home latitude and longitude. Accepts a 2-character field
  or a 4-character square (letters A–R, then digits 0–9), case-insensitive,
  stored uppercase. A 6-character entry is rejected with a message saying
  PSK Reporter only supports 2 or 4 characters.
- Before creating the entry, fetch once to confirm PSK Reporter is reachable.
  On failure, show `cannot_connect` and let the user retry.
- Unique ID is the uppercase grid. Adding the same grid twice aborts with
  `already_configured`. Several grids may be configured as separate entries.
- Entry title: `PSK Reporter <GRID>`.

Options flow:

- **Poll interval** in minutes, default 10, range 5–60 **(call)**. Default 10
  matches today's load. Because the server summarises only the last 5 minutes,
  a 10-minute interval sees half of all activity; the owner can set 5 to see
  all of it. Changing it reloads the entry.

### Fetching and parsing

Kept in a module with no Home Assistant imports **(call)**, so it can be tested
on its own and reused if the callsign feature returns:

- `async fetch(session, grid) -> str` using HA's shared aiohttp session, 30 s
  timeout **(call)**, raising a module-specific error on network failure,
  timeout, or non-200.
- `parse(text) -> dict[band, BandActivity]` where `BandActivity` holds the
  summed `score`, `spots`, `tx`, `rx`. All 12 bands are always present, zero
  when quiet. Lines that are blank or start with `#` are skipped. A non-comment
  line that is not exactly 5 integers raises a parse error (the whole poll
  fails rather than showing partial numbers) **(call)**. Frequencies outside
  every band are ignored.
- Band edges are the pyscript's, unchanged (Hz, inclusive):

  | Band | Min | Max |
  |------|-----|-----|
  | 160m | 1 800 000 | 2 000 000 |
  | 80m | 3 500 000 | 4 000 000 |
  | 60m | 5 335 000 | 5 405 000 |
  | 40m | 7 000 000 | 7 300 000 |
  | 30m | 10 000 000 | 10 150 000 |
  | 20m | 14 000 000 | 14 350 000 |
  | 17m | 18 068 000 | 18 168 000 |
  | 15m | 21 000 000 | 21 450 000 |
  | 12m | 24 890 000 | 24 990 000 |
  | 10m | 28 000 000 | 29 700 000 |
  | 6m | 50 000 000 | 54 000 000 |
  | 2m | 144 000 000 | 148 000 000 |

### Coordinator

- `DataUpdateCoordinator` per config entry, interval from options.
- First refresh in `async_setup_entry` via
  `async_config_entry_first_refresh`, so a failure at startup raises
  `ConfigEntryNotReady` and HA retries setup.
- Fetch or parse errors raise `UpdateFailed`. Entities then report
  unavailable until the next success.

### Entities

- One device per entry: name `PSK Reporter <GRID>`, manufacturer
  `PSK Reporter`, entry type service.
- 12 sensors, `has_entity_name = True`, name `<band> score` (e.g. `20m score`),
  so entity IDs come out as `sensor.psk_reporter_cm87_20m_score`. Unique ID
  `<entry_id>_<band>_score`.
- State: summed score (integer). `state_class: measurement`, no unit, no
  device class, icon `mdi:gauge` (as today).
- Attributes: `spots`, `tx`, `rx` (summed, integers), named after the
  server's own column header. Attributes are excluded from the recorder
  **(call)**: they change every poll and the owner has not asked to graph them.

### Diagnostics

Not in this version **(call)**.

### Tests

pytest with `pytest-homeassistant-custom-component`, network mocked
(aioclient_mock or equivalent), fixtures saved from real responses: a busy
grid, a quiet grid (comments only), and a malformed line. Cover at least:
parsing and band summing including edges and out-of-band frequencies; the grid
validator and the home-location default; config flow success,
`cannot_connect`, `already_configured`, invalid grid; options changing the
interval; entities present with correct IDs, state and attributes; going
unavailable on a failed poll and recovering. Tests and fixtures use made-up
locations except the 4-character CM87 noted above.

### Owner's switchover in the hass repo (not part of this repo)

The owner decided the new sensors take over the existing
`sensor.<band>_score` entity IDs, keeping history and every consumer
unchanged. The integration itself still uses the standard IDs above; the
takeover is a one-time step in the owner's install, documented in the README
as an optional "replacing existing sensors" section **(call)**.

Facts from the owner's install (checked 2026-12-18):

- 11 of the 12 IDs (`sensor.160m_score` … `sensor.6m_score`, not 2m) are
  still registered to the `mqtt` platform with unique IDs `psk_<band>_score`,
  left over from a removed MQTT setup. They block the names.
- Consumers: `esphome/office-display.yaml` (80m–10m), 9 references in the
  main dashboard (`lovelace.lovelace`), and the voice-assistant exposure list.
- Long-term statistics are stored by entity ID under the old IDs.

Steps, in order:

1. Disable or remove `config/pyscript/psk_poll.py`, so nothing writes the old
   states any more.
2. Install via HACS, add the CM87 entry.
3. Remove the 11 orphaned MQTT registry entries.
4. Rename the 12 new entities to `sensor.<band>_score`.
5. Check that the office display, dashboard and history graphs show the new
   data.

These steps are not part of building the integration. They run against the
live install afterwards, with the owner's go-ahead.

### Delivery

The build ends with local commits in this repo. Pushing to GitHub and tagging
`v0.1.0` are left to the owner, or done only after asking **(call)**.

## Left to the builder

File layout within the integration, naming of internal modules and classes,
exact README wording, and anything else not specified above, following
hass-satpasses' conventions where in doubt.

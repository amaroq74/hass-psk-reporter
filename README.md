# PSK Reporter for Home Assistant

[Project page](https://n6amq.com/psk-reporter/), with a write-up and a screenshot.

Shows current amateur radio band activity around a Maidenhead grid square, using
[PSK Reporter](https://pskreporter.info/)'s activity summary. Each band from
160m to 2m gets a sensor whose state is the band's activity score, so a dashboard
or an automation can tell which bands are open near you right now.

This is an unofficial, community-made integration. It is not affiliated with or
endorsed by PSK Reporter.

## Installation

1. Open **Settings → Marketplace** (Home Assistant 2026.11 or newer) or
   [HACS](https://hacs.xyz/) (older versions), search for **PSK Reporter**,
   download it and restart Home Assistant.
2. If it doesn't show up, open the menu there, choose **Custom repositories**,
   add `https://github.com/amaroq74/hass-psk-reporter` with category
   **Integration**, and search again.
3. Go to **Settings → Devices & services → Add integration → PSK Reporter**.

## Configuration

- **Grid square.** 2 characters (`CM`) or 4 characters (`CM87`). The form is
  pre-filled with the 4-character square of your Home Assistant home location.
  PSK Reporter does not support 6-character subsquares. Each grid square can be
  added once. Add more entries to follow several squares.
- **Poll interval** (Configure on the entry). 5 to 60 minutes, default 10.
  PSK Reporter summarises the last 5 minutes, so polling every 5 minutes sees
  all activity. Every 10 minutes sees half of it, with half the requests.

## Entities

One device per grid square, named `PSK Reporter <grid>`, with a score sensor
for each band, such as `sensor.psk_reporter_cm87_20m_score`.

| Band | From (Hz) | To (Hz) |
|------|-----------|---------|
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

- **State:** the summed activity score of every frequency PSK Reporter lists
  within the band. It is recorded as a measurement, so long-term statistics and
  history graphs work.
- **Attributes:** `spots`, `tx` and `rx`, summed the same way. They are named
  after the columns of PSK Reporter's summary (`#spots #tx #rx`), which PSK
  Reporter does not document further. They are not stored in history.

If PSK Reporter can't be reached, or sends something that isn't an activity
summary, the sensors show as unavailable until the next successful poll. Each
request gives up after 30 seconds.

## Data source

The integration reads
`https://pskreporter.info/cgi-bin/psk-freq.pl?grid=<grid>`, the summary
behind PSK Reporter's own frequency suggestions. It is not part of PSK
Reporter's documented API, and no rate limit is published for it. Since the
summary only changes over a 5-minute window, polling more often than every
5 minutes isn't offered.

## Replacing existing sensors (optional)

If you already have sensors for this data, for example `sensor.20m_score` from
a script, you can keep their entity IDs and history:

1. Stop whatever wrote the old states, and restart Home Assistant.
2. If the old IDs are still in the entity registry (**Settings → Entities**),
   delete those entries so the IDs are free.
3. Open each new sensor's settings and change its entity ID to the old one,
   for example `sensor.psk_reporter_cm87_20m_score` → `sensor.20m_score`.

Long-term statistics are stored by entity ID, so history graphs carry on, and
dashboards and automations using the old IDs keep working.

## Compared with other software

- **[PSKReporter HA Bridge](https://github.com/pentafive/pskr-ha-bridge)** is a
  Home Assistant integration that follows one callsign, or the whole network,
  over PSK Reporter's live MQTT feed. It has much more detail, such as signal
  reports, distances, countries, modes and alerts for wanted countries. If you
  want to know how your own station is doing, use it. This one follows a grid
  square instead, so it shows which bands are active in an area even when your
  station is off the air, needs no callsign, and can follow several areas. The
  two can run together.
- **[HAM Radio Propagation](https://github.com/emics/ham_radio_propagation)** is
  a Home Assistant integration that brings in propagation data from hamqsl.com
  and kc2g.com. This one shows the activity stations are actually reporting in
  your grid square.

## License

GNU General Public License v3.0. See [LICENSE](LICENSE).

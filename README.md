<p align="center">
  <img src="web/public/favicon.svg" width="88" alt="Smuha logo">
</p>

<h1 align="center">Smuha: radio interference from orbit</h1>

<p align="center">
  Finding foreign radio signals in free Sentinel-1 radar data over Crimea, eastern Ukraine and western Russia.
</p>

<p align="center">
  <a href="https://sent-rfi-map.vercel.app/?lang=en"><b>Open the live site</b></a>
  &nbsp;·&nbsp;
  <a href="https://sent-rfi-map.vercel.app/">Українською</a>
  &nbsp;·&nbsp;
  <a href="https://huggingface.co/datasets/VoGnNk/sent-rfi-data">Dataset</a>
</p>

![Smuha showing a bright band of interference over the Crimean Bridge on 21 November 2026](docs/site.jpg)

Sentinel-1 is a European radar satellite. It sends radio waves to the ground at 5.405 GHz and records the echo. If a transmitter on the ground works near the same frequency, the satellite hears it too, and the signal leaves a bright band across the image. *Smuha* (смуга) is Ukrainian for "band" or "stripe".

This project collects those traces for 21 places, measures how strong they are, looks inside the raw antenna recording to see what kind of signal it is, and shows the result on a website anyone can read.

> **What this is not.** Interference is not proof of electronic warfare. The data does not show who owns a transmitter, what model it is, or exactly where it stands. It covers one narrow slice of the radio spectrum near 5.4 GHz, so GPS jamming, for example, is invisible here.

## Contents

- [What we found](#what-we-found)
- [What the site shows](#what-the-site-shows)
- [How it works](#how-it-works)
- [Data](#data)
- [Quick start](#quick-start)
- [Reproducing the analysis](#reproducing-the-analysis)
- [Publishing the site](#publishing-the-site)
- [Project layout](#project-layout)
- [Limitations](#limitations)
- [Security](#security)
- [Credits](#credits)

## What we found

![Map of how often a sweeping signal is heard, darkest around Crimea, the Kerch Strait and Rostov](docs/heatmap.png)

The map is built from 652 images taken on 314 satellite passes between 4 January 2025 and 21 December 2026.

| Finding | Evidence | Confidence |
|---|---|---|
| **Two main zones: western Crimea and the Kerch Strait** | A sweeping signal is heard 26–28% of the time near Sevastopol, Belbek and Saky, and 19% near the Crimean Bridge, in both years | High |
| **Rostov is nearly as loud as Crimea** | 16% of the time since June 2025. Over the same months: Saky 24%, Sevastopol 23%, the bridge 19% | Medium, 39 passes |
| **The signal over Donetsk is growing** | 0.9% of the time in 2025, 3.4% in 2026 (p < 0.001). Two satellites show the rise separately | High |
| **Something may have changed over the northern Sea of Azov** | Passes with a signal over 20% of the time: 2 of 92 before August 2026, 8 of 23 since | A hint. After correcting for testing several places, p ≈ 0.1 |
| **Deeper inside Russia it is mostly quiet** | Moscow, Engels, Kursk and Belgorod: 0.1–0.7% of the time over full images. Louder images (3% or more): 4 of 35 near Engels, up to 8%, and 2 of 36 near Moscow, up to 7% | Medium, 35–38 images each |
| **A change near Volgograd is not confirmed** | A weak signal is noticeable in 2 of 27 images before mid-July 2026, in 9 of 11 since | Low. The set of satellites changed at the same time, and July 2025 has a loud image too |
| **No link with strikes on the Crimean Bridge** | Images near strike nights are not noticeably different from other days | Weak test: the satellite passes once every few days, strikes last minutes |

As a check, the same analysis was run on 51 recordings over western Ireland, where no such signal is expected. The result there is 0.0%, so the effect is not a satellite fault.

The recordings for Rostov, Tuapse, Morozovsk, Volgograd, Belgorod, Kursk, Engels and Moscow are still being collected and for now start in summer 2025 (Tuapse in early 2025).

## What the site shows

- **Images.** Every radar image of a place with one number for the interference level, zoom, a slider through time, playback, weather at that moment and a side-by-side comparison with a calm day.
- **Full image analysis.** What the antenna heard second by second: signal types, frequencies, a waterfall chart, real spectrograms and which kinds of transmitter the signal resembles.
- **Map.** The 40 by 40 km area we check, the outline of each full image, and a map of where the signal is heard most often.
- **Strike nights.** For the Crimean Bridge, 13 manually checked nights of attacks, 6 of them confirmed strikes on the bridge itself.
- **Glossary and guided tour.** Every technical word is explained in plain language, in English and Ukrainian.

## How it works

```mermaid
flowchart LR
  A[Copernicus Data Space] --> B[Processed images, GRD]
  A --> C[Raw recordings, L0]
  B --> D[Interference level in dB]
  C --> E[Signal type and frequency]
  F[Weather, fires, events] --> G[Compact site data]
  D --> G
  E --> G
  G --> H[Hugging Face dataset]
  H --> I[Website on Vercel]
```

### 1. Interference level from images

For each block of a processed image (GRD) we estimate the noise floor: the 10th percentile of brightness, meaning the darkest parts such as calm water. A transmitter lifts even those dark parts. The level is compared with the quietest stretches along the same track, and the difference is reported in decibels. On calm scenes it stays around 1–2 dB; 3 dB means twice the usual power, 10 dB means ten times.

### 2. Signal type from raw recordings

An image only shows that something was there. The raw recording (level 0) shows what it was. Every eighth echo line, about 0.4 ms long, is turned into a spectrogram and sorted into one of four classes:

| Class | What it looks like | What transmits this way |
|---|---|---|
| **Sweeping frequency** | A zigzag: the frequency keeps running up and down | Simple jammers, some continuous-wave radars |
| **Steady frequency** | A straight horizontal line | A transmitter that stays on one channel |
| **Radar pulse** | A short burst, 5–120 µs, then silence | Ordinary pulsed radars |
| **Broadband noise** | Everything is lit evenly, no pattern | Noise jamming, or many signals mixed together |

![Four real spectrograms: a sawtooth sweep, a triangular sweep, a steady line and a short pulse](docs/signals.png)

Echoes of the satellite's own pulse are recognised by their slope and discarded. The frequency axis was checked against the satellite's metadata and its calibration pulse.

### 3. Separating interference from land

Land reflects more than water, so the receiver level rises by 5–10 dB over a coast with no interference at all. We subtract the usual level of the same spot, taken from other passes on the same track, and count broadband noise only when it is at least 8 dB above that. The threshold was chosen on the quiet Irish recordings, where it gives false noise 0.1% of the time.

### 4. Fair statistics

- Neighbouring places often share the same image, so each image is counted once. The unit is one satellite pass, not one picture.
- "Heard near a place" uses only the moments when the satellite was looking at that place.
- Trends are tested by random shuffling, and the site says so when a result could be chance.
- Places with fewer than 30 recordings get no verdict about trends.

## Data

| Source | Used for | Access |
|---|---|---|
| [Copernicus Data Space](https://dataspace.copernicus.eu) | Sentinel-1 images, raw recordings, ESA interference reports | Free account |
| [NASA FIRMS](https://firms.modaps.eosdis.nasa.gov) | Heat anomalies: fires, explosions, gas flares | Free key |
| [ACLED](https://acleddata.com) | Conflict events, older than 12 months on the free tier | Free account |
| [Open-Meteo](https://open-meteo.com) | Wind and rain at the time of each image | No key |
| Telegram channels | Candidate strike nights, checked by hand against published reports | Your own API key |

The processed data for the site (about 750 MB) is kept in the Hugging Face dataset [`VoGnNk/sent-rfi-data`](https://huggingface.co/datasets/VoGnNk/sent-rfi-data), not in this repository.

| Path in the dataset | Contents |
|---|---|
| `scenes.json`, `regions.json` | List of places and images; cells and findings for the interference map |
| `images/<place>/` | Radar cut-outs and `index.json` with the interference level of each |
| `raw/<place>/` | Signal analysis of each recording and `summary.json` for the whole place |
| `signals/<place>/` | Example spectrograms |
| `events/`, `weather/`, `strikes/` | Heat anomalies and events, weather, checked strike nights |

## Quick start

### Run the website

You need Node.js 18 or newer. The site can read the published dataset, so there is nothing else to download.

```powershell
cd web
npm install
$env:VITE_DATA_URL = "https://huggingface.co/datasets/VoGnNk/sent-rfi-data/resolve/main/"
npm run dev
```

Without `VITE_DATA_URL` the site reads local files from `web/public/data`.

### Set up the Python tools

You need Python 3.10 or newer. Commands are for PowerShell, run from the repository root.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pip install -e .
Copy-Item .env.example .env
.venv\Scripts\python.exe -m pytest
```

Then fill in `.env`:

| Variable | Needed for |
|---|---|
| `CDSE_USERNAME`, `CDSE_PASSWORD` | Downloading anything from Copernicus |
| `FIRMS_MAP_KEY` | Heat anomalies |
| `ACLED_USERNAME`, `ACLED_PASSWORD` | Conflict events |
| `TG_API_ID`, `TG_API_HASH` | Collecting Telegram posts |
| `RFI_DATA_DIR` | Optional: another folder for data |

Some steps need extra packages: `sentinel1decoder` for raw recordings (it may have to be compiled), `telethon` for Telegram and `huggingface_hub` for publishing data.

If the console cannot print Ukrainian text, run `$env:PYTHONIOENCODING = "utf-8"` first.

## Reproducing the analysis

> Raw recordings are about 0.9 GB each and processed images up to 1 GB. Large files are deleted as soon as they are analysed, and finished work is skipped, so any step can be interrupted and started again.

**1. Images: download, measure, clean up**

```powershell
.venv\Scripts\rfi-probe.exe check-env
.venv\Scripts\rfi-probe.exe run-all --location saky
.venv\Scripts\rfi-probe.exe export
```

Without `--location`, `run-all` processes every place in `config/locations.json`. By default it takes one morning image every 14 days; `--start`, `--end` and `--step-days` change that.

**2. Weather and events**

```powershell
.venv\Scripts\rfi-probe.exe fetch-weather
.venv\Scripts\rfi-probe.exe fetch-events --location kerch_bridge --start 2025-01-01 --end 2026-12-10
```

**3. Raw recordings: download and classify**

```powershell
.venv\Scripts\python.exe -X utf8 analysis\signals_collect.py saky novorossiysk --net 3 --procs 3
```

`--net` sets the number of downloads at once, `--procs` the number of processes, and `--minutes` stops starting new recordings after that time. The special place `control` is western Ireland.

**4. Build the data for the site**

```powershell
.venv\Scripts\python.exe -X utf8 analysis\export_site.py saky
.venv\Scripts\python.exe -X utf8 analysis\export_regions.py
.venv\Scripts\python.exe -X utf8 analysis\readme_figures.py
```

Run `export_site.py` for each place you updated, then `export_regions.py` once. It always comes last, because it adds results to the files the first script writes. `readme_figures.py` redraws the map and spectrograms on this page.

**5. Strike nights from Telegram (optional)**

```powershell
.venv\Scripts\python.exe analysis\telegram_posts.py --since 2025-01-01
.venv\Scripts\python.exe -X utf8 analysis\telegram_events.py
```

The first run asks for a phone number and a code. Nights are selected by keywords, which is only a starting point: each one has to be checked by hand before it is used.

### Adding a place

Add an entry to `config/locations.json`:

```json
{"id": "my_place", "name": "My place", "lat": 45.0, "lon": 34.0, "kind": "target"}
```

Then run steps 1–4 for `my_place`. To include it in the interference map, add its id to `PLACES` in `analysis/export_regions.py`. For an English name, add it to `PLACES` in `web/src/i18n.js`.

## Publishing the site

The code is deployed by Vercel from the `web` folder, and the data comes from Hugging Face. In Vercel, set **Root Directory** to `web` and add the `VITE_DATA_URL` variable shown above.

**Upload the data first, then push the code.** New code may expect fields that older data does not have.

```powershell
.venv\Scripts\python.exe -X utf8 analysis\upload_hf.py VoGnNk/sent-rfi-data
.venv\Scripts\python.exe -X utf8 analysis\upload_hf.py VoGnNk/sent-rfi-data --go
```

The first command only shows what would be uploaded. The token is read from the `HF_TOKEN` environment variable.

## Project layout

```
config/locations.json      the 21 places
src/rfi_probe/             the library
  cli.py, pipeline.py        commands and the image pipeline
  catalogue.py, download.py  search and download from Copernicus
  imagery.py                 cut-outs and the interference level
  features.py, signals.py    raw recordings: features and signal types
  ground.py                  the usual echo of land
  events.py                  FIRMS, ACLED and weather
analysis/                  collection, export and research scripts
  signals_collect.py         raw recordings for any place
  export_site.py             data for the full analysis
  export_regions.py          interference map and findings
  upload_hf.py               publishing data
tests/                     tests, no network needed
web/                       React, Vite and Leaflet site
docs/                      pictures for this page
data/                      local working files, not in git
```

The remaining `analysis/raw_*.py` and `analysis/slc_*.py` scripts are earlier experiments, kept to show how the method was reached. Code comments are in Ukrainian.

## Limitations

- **Location is rough.** The satellite hears signals from a wide area. A dark cell on the map means the satellite was looking there, to within about 80 km. It does not mark a transmitter.
- **Only a few moments are seen.** A satellite passes once every few days for about half a minute, almost always around 03:00 UTC. Only 7 of the 314 passes were in the evening.
- **One frequency band.** Anything outside a window of roughly 5.38–5.43 GHz is not visible.
- **No transmitter names.** The shape and frequency narrow down the kind of transmitter, never the exact model or owner.
- **Constant interference can be undercounted.** If broadband noise is there on every pass, part of it looks like normal ground echo and is subtracted.
- **Satellites differ.** Sentinel-1A, 1C and 1D have slightly different noise of their own, so it is fairest to compare images from the same satellite.
- **A coincidence is not a cause.** Interference close in time to an event does not mean one led to the other.

## Security

- Secrets are read only from `.env` or environment variables, and `.env` is never committed.
- A Telegram session file gives full access to an account. It stays in `data/telegram/`, which git ignores. Never share it.
- Downloads go only to allowed hosts over HTTPS, and file names received from the network are validated before anything is written to disk.
- The site ships with a Content Security Policy in `web/vercel.json`.

## Credits

- Contains modified Copernicus Sentinel data, 2025–2026, processed by this project.
- Map tiles on the site: © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors.
- Heat anomalies: NASA FIRMS. Weather: Open-Meteo, based on ERA5. Conflict events: ACLED.
- Raw data decoding: [`sentinel1decoder`](https://pypi.org/project/sentinel1decoder/).

This is an independent research project. It is not affiliated with ESA, NASA or any other organisation named here.

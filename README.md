# DMD Media Showcase Server

🇬🇧 English | 🇫🇷 [Français](README_FR.md) | 🇪🇸 [Español](README_ES.md)

[![Latest Release](https://img.shields.io/badge/Download-Windows%20%7C%20macOS%20%7C%20Linux%20%7C%20Docker-00E5FF?style=for-the-badge)](https://github.com/red77290/dmd_media_showcase/releases/latest)
[![Telegram Community](https://img.shields.io/badge/Telegram-Community-2CA5E0?style=for-the-badge&logo=telegram&logoColor=white)](https://t.me/+DrSdAO8UMUViNmE0)
[![Ko-fi](https://img.shields.io/badge/Ko--fi-Support-FF5E5B?style=for-the-badge&logo=ko-fi&logoColor=white)](https://ko-fi.com/red1l)

**Zero-configuration** companion app for **[ArcadeMatrix (ESP32 / ESP32-S3)](https://github.com/red77290/ArcadeMatrix)** and **[ArcadeMatrix_RPi](https://github.com/red77290/ArcadeMatrix_RPI)**: streams **Retro Games, Movies, TV Series, and Anime** live (or builds offline SD packs) with zero repeats, and enriches **Recalbox / Batocera / RetroPie** game launches.

> [!IMPORTANT]
> ### 🚀 First time here? Get started in 2 minutes (0 config, 0 account required)
> 1. **Download and run** 👉 **[Latest GitHub Release](https://github.com/red77290/dmd_media_showcase/releases/latest)**: **`dmd-media-showcase.exe`** (Windows), **`DMD Media Showcase.app`** (macOS), `./start_showcase.sh` (Linux), or **Docker**. Everything is bundled (Python, FFmpeg, MQTT, and encrypted API keys).
> 2. **Enable on your DMD**: in ArcadeMatrix Web UI → **`System → MQTT & API → 🎬 DMD Media Showcase`**, turn it **Enabled**, click **🔄 Test** (`🟢 Communication OK`) then **Save**, and add a Showcase engine in **`Display`**.
>
> 👉 **[📖 Read the Step-by-Step Beginner Tutorial — Online, Offline & Batch Scraper (`docs/TUTORIAL_ONLINE_OFFLINE_SCRAPING.md`)](docs/TUTORIAL_ONLINE_OFFLINE_SCRAPING.md)**

---

## Table of Contents

- [Online Mode vs Offline Mode vs Hybrid Mode — Which One Should I Choose?](#online-mode-vs-offline-mode-vs-hybrid-mode--which-one-should-i-choose)
- [Quick Installation (PC / Mac / Linux / Docker)](#quick-installation-pc--mac--linux--docker)
- [Live LED Matrix Output & Web UI](#live-led-matrix-output--web-ui)
- [Documentation Index](#documentation-index)
- [Acknowledgments](#acknowledgments)

---

## Online Mode vs Offline Mode vs Hybrid Mode — Which One Should I Choose?

Zero technical knowledge needed — **DMD Media Showcase** lets you pick between **live Wi-Fi streaming** and **100% standalone MicroSD packs** (or combine both automatically):

| Your situation | Recommended mode | What to do |
| :--- | :--- | :--- |
| 🌐 **"I have Wi-Fi and a PC / Mac / NAS: I want zero SD card file copying"** | **100% ONLINE Mode** *(Live Stream)* | Start Showcase and enable **Showcase Server** on your DMD (`🟢 Communication OK`). Everything streams live with zero repeats. |
| 🕰️ **"I want 500 or 1,000 GIFs sorted by console/genre for my Clock with my PC turned off"** | **OFFLINE Mode — Clock Playlists** | Open **Tab `7. Batch Scraper`**, pick your filters + à-la-carte preset, and drop the generated folders (`snes_platformer`, `neogeo_run&gun`... + `playlists.json`) into `/gifs/` on your SD card. |
| 🕹️ **"I have a Recalbox / Batocera cabinet with no PC server or Internet"** | **OFFLINE Mode — In-Game Sync** | Import your `gamelist.xml` file(s) in **Tab `7. Batch Scraper`**, then copy `showcase/` and `pixelcade/` to the root of your SD card: Info Card + Gameplay Video launch in **`0 ms`** every time you start a game! |
| ⚡ **"I want instant `0 ms` SD packs for my favorites AND endless live discovery when my PC is on"** | **HYBRID Mode** *(Automatic)* | Keep `showcase/` on your SD card **and** leave **Showcase Server** enabled: your DMD always plays local SD GIFs first (`0` network traffic) and queries the server only for games missing from the SD card. |

👉 **[📖 Read the Complete Step-by-Step Beginner Tutorial (PC, Docker/NAS & Smartphone): `docs/TUTORIAL_ONLINE_OFFLINE_SCRAPING.md`](docs/TUTORIAL_ONLINE_OFFLINE_SCRAPING.md)**

---

## Quick Installation (PC / Mac / Linux / Docker)

### Turnkey Desktop Apps *(Recommended — 0 setup)*
Download the package for your OS from **[GitHub Releases](https://github.com/red77290/dmd_media_showcase/releases/latest)**:
- **Windows (`x64`)**: extract `DMD_Media_Showcase_Windows_x64.zip` and run **`dmd-media-showcase.exe`** (or `Start_Showcase_Windows.bat`).
- **macOS (`arm64`)**: open `DMD_Media_Showcase_macOS_arm64.dmg`, drag **`DMD Media Showcase.app`** to *Applications*, and launch it *(first launch unsigned app: Right-click → **Open** or `xattr -cr "/Applications/DMD Media Showcase.app"`)*.
- **Linux (`x64`)**: extract `DMD_Media_Showcase_Linux_x64.tar.gz` and run `./start_showcase.sh`.

### Docker Compose *(NAS / Raspberry Pi / Home-Lab)*
```bash
curl -fsSLO https://raw.githubusercontent.com/red77290/dmd_media_showcase/main/docker-compose.yml
docker compose up -d
```

Open **`http://localhost:8890/`** (or **`http://dmdmediashowcase.local:8890/`** on your LAN) for live monitoring, the Card Studio, and the Offline Batch Scraper.  
👉 *`docker run` commands, Portainer volumes, detailed DMD connection & mDNS troubleshooting: **[QuickStart Guide (`docs/QUICKSTART.md`)](docs/QUICKSTART.md)**.*

---

## Live LED Matrix Output & Web UI

### 🕹️ Real 128×32 HUB75 LED Matrix Sequences (Generated Live via the Showcase API)

Every title automatically assembles a complete multi-chapter RGB565 broadcast tailored to your panel geometry (`128×32` classic `4:1` DMD shown below):
**`1. Animated Info Card`** (boxart, system badge, auto-scrolling year/rating & smooth ticker) $\to$ **`2. Zoom-to-Cover Boxart & Marquee Panoramas`** $\to$ **`3. In-Game Screenshot Scan`** $\to$ **`4. AI-Framed Gameplay / Trailer Video`**.

| **Garou: Mark of the Wolves (`Neo Geo` • `128×32`)** | **Super Street Fighter II X / Turbo (`CPS2` • `128×32`)** | **Metal Slug X (`Neo Geo` • `128×32`)** |
| :---: | :---: | :---: |
| ![Garou: Mark of the Wolves 128x32 HUB75 DMD Demo](demo/dmd_garou_motw_neogeo.gif) | ![Super Street Fighter II X CPS2 128x32 HUB75 DMD Demo](demo/dmd_ssf2x_cps2.gif) | ![Metal Slug X Neo Geo 128x32 HUB75 DMD Demo](demo/dmd_metal_slug_x_neogeo.gif) |
| `Classic Split` • `Tinted` • `auto_action` + `pixel_art` | `Badge Header` • `Neon Border` • `auto_action` + `pixel_art` | `Classic Split` • `Poster Wash` • `auto_action` + `pixel_art` |

### Multilingual Web UI (`EN` / `FR` / `ES`)

| **1. Live Overview** | **2. Card Studio & LED Simulator** |
| :---: | :---: |
| [![Live Overview](demo/ui_overview_live.png)](demo/ui_overview_live.png) | [![Card Studio](demo/ui_card_studio.png)](demo/ui_card_studio.png) |
| Live status of connected matrices, ready slots, and active sources. | 5 pixel-art layouts (YOKO & TATE) with real-time LED preview. |
| **3. Multi-Catalog Search & Queue** | **4. DMD Profiles & Visual Tags** |
| [![Search & Queue](demo/ui_ondemand_search.png)](demo/ui_ondemand_search.png) | [![Profiles & Tags](demo/ui_passive_rotation.png)](demo/ui_passive_rotation.png) |
| Search games (`sf2x`, `kof98`…), movies, series, anime and play immediately. | Visual filtering by systems, genres, and decades. |
| **5. Batch Scraper & Offline Packs** | **6. Mobile UI (iPhone / Android)** |
| [![Batch Scraper](demo/ui_batch_scraper.png)](demo/ui_batch_scraper.png) | [![Mobile Mode](demo/demo_batch_scraper_live.gif)](demo/ui_batch_scraper_mobile.png) |
| Export GIF playlists or Recalbox/Batocera (`gamelist.xml`) SD packs. | Non-blocking scraping and 1-tap `.zip` download ([full mobile view](demo/ui_batch_scraper_mobile.png)). |

---

## Documentation Index

| What you are looking for | Documentation |
| :--- | :--- |
| **Choose Online / Offline / Hybrid and create SD packs (beginner)** | [Online, Offline & Batch Scraper Tutorial (`docs/TUTORIAL_ONLINE_OFFLINE_SCRAPING.md`)](docs/TUTORIAL_ONLINE_OFFLINE_SCRAPING.md) |
| **Install via Docker / Portainer / `.exe` / `.dmg` and connect a DMD** | [QuickStart Guide (`docs/QUICKSTART.md`)](docs/QUICKSTART.md) |
| **Read full technical feature details & health check examples** | [Features Reference (`docs/FEATURES_REFERENCE.md`)](docs/FEATURES_REFERENCE.md) |
| **Configure the 11 API sources, encrypted vault, ScreenScraper & merging** | [Sources & Aggregation (`docs/SOURCES_AND_AGGREGATION.md`)](docs/SOURCES_AND_AGGREGATION.md) |
| **Integrate ESP32 / ESP32-S3 / RPi or passive UDP receivers (`DMDZ v2` / `DMDF`)** | [ESP32 & Receiver Integration (`docs/ESP32_INTEGRATION.md`)](docs/ESP32_INTEGRATION.md) |
| **Understand internal architecture or add a scraper** | [Architecture (`docs/ARCHITECTURE.md`)](docs/ARCHITECTURE.md) · [Developer Guide (`docs/DEVELOPER.md`)](docs/DEVELOPER.md) |
| **Inspect REST & MQTT/UDP API specifications** | [OpenAPI 3.1 (`docs/openapi.yaml`)](docs/openapi.yaml) · [AsyncAPI 2.6 (`docs/asyncapi.yaml`)](docs/asyncapi.yaml) |

---

## Acknowledgments

Special thanks to the independent preservation projects, community-maintained databases, and volunteer contributors who keep arcade, console, cinema, television, and anime history open and accessible through developer APIs:

- **[ScreenScraper.fr](https://www.screenscraper.fr/)** — Community-driven retro-gaming preservation database and volunteer contributors providing developer API access, détouré arcade marquees/wheels, pixel-art captures, localized synopses, and gameplay video snaps *(please consider creating a free player account or supporting their server infrastructure on Tipeee/Patreon)*.
- **[Arcade Database — ArcadeItalia (ADB)](http://adb.arcadeitalia.net/)** (*Motoschifo* & the ArcadeItalia community) — Authoritative open MAME and arcade cabinet archive preserving original flyers, marquees, hardware history, and attract-mode media.
- **[Libretro Thumbnails](https://thumbnails.libretro.com/)**, **[Wikidata](https://www.wikidata.org/) / [Wikipedia](https://www.wikipedia.org/)** & **[Internet Archive](https://archive.org/)** — Open community preservation repositories providing verified regional console/handheld artwork, structured taxonomy, and historical video archives.
- **[The Movie Database (TMDB)](https://www.themoviedb.org/)**, **[TheTVDB](https://thetvdb.com/)** & **[TVMaze](https://www.tvmaze.com/)** — Community-curated cinema and television metadata databases providing developer API access and multilingual artwork/translations.
- **[Jikan API](https://jikan.moe/)**, **[AnimeThemes.moe](https://animethemes.moe/)** & **[AniList](https://anilist.co/)** — Independent open-source and community anime preservation projects providing structured catalogs and creditless `OP`/`ED` streams.

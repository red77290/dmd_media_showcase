# QuickStart & Deployment Guide — DMD Media Showcase Server

🇬🇧 English | 🇫🇷 [Français](QUICKSTART_FR.md) | 🇪🇸 [Español](QUICKSTART_ES.md)

[![Telegram Community](https://img.shields.io/badge/Telegram-Join%20Community-2CA5E0?style=for-the-badge&logo=telegram&logoColor=white)](https://t.me/+DrSdAO8UMUViNmE0)
[![Ko-fi](https://img.shields.io/badge/Ko--fi-Support%20Project-FF5E5B?style=for-the-badge&logo=ko-fi&logoColor=white)](https://ko-fi.com/red1l)

---

## Table of Contents

- [1. Deployment Modes](#1-deployment-modes)
- [2. Web Admin Dashboard (`http://dmdmediashowcase.local:8890/`)](#2-web-admin-dashboard-httpdmdmediashowcaselocal8890)
- [3. Connecting Your DMD (`ArcadeMatrix`, Passive ESP32 Receivers & `ArcadeMatrix_RPi`)](#3-connecting-your-dmd-arcadematrix-passive-esp32-receivers--arcadematrix_rpi)
- [4. Standalone Offline Mode & Batch Scraper (`7. Batch Scraper & Offline Packs`)](#4-standalone-offline-mode--batch-scraper-7-batch-scraper--offline-packs)

---

## 1. Deployment Modes

### Mode A: Official Multi-Arch Docker Image (Linux / Raspberry Pi 4 & 5 / NAS)

#### Option 1 — `docker-compose.yml` (Recommended)

```yaml
services:
  dmd-media-showcase:
    image: ghcr.io/red77290/dmd_media_showcase:latest
    pull_policy: always
    container_name: dmd-media-showcase
    restart: unless-stopped
    ports:
      - "8890:8890"       # FastAPI REST + Lossless HTTP DMDZ v2 / DMDS Streams + Web Admin + Swagger UI
      - "1883:1883"       # Embedded MQTT 3.1.1 Control Plane Broker
      - "5353:5353/udp"   # Local Network mDNS Auto-Discovery (dmdmediashowcase.local)
    volumes:
      - ${DMD_DATA_PATH:-./data}:/app/data  # Persistent server_config.json, dmd_profiles.json, seen_history.json & referentials/
    tmpfs:
      - /tmp/dmd_media_showcase_cache:size=256m,mode=1777
```

Launch directly using the repository's [`docker-compose.yml`](../docker-compose.yml):
```bash
curl -fsSLO https://raw.githubusercontent.com/red77290/dmd_media_showcase/main/docker-compose.yml
docker compose up -d
docker logs -f dmd-media-showcase
```

> **Local Source Build (`git clone` + `docker-compose.override.yml`)**: When running inside a local Git checkout, [`docker-compose.override.yml`](../docker-compose.override.yml) is loaded automatically so `docker compose up -d --build` builds `dmd-media-showcase:local` from your working tree (plus the latest `dmd_gif_converter >= 8.0.4`) instead of pulling `ghcr.io/red77290/dmd_media_showcase:latest`.

#### Option 2 — Direct `docker run` Command (Host Bind Mount or Portainer Named Volume)

```bash
# Option 2A: Host bind mount (./data — protected against `docker compose down -v`)
docker run -d \
  --name dmd-media-showcase \
  --restart unless-stopped \
  -p 8890:8890 \
  -p 1883:1883 \
  -p 5353:5353/udp \
  -v ./data:/app/data \
  --tmpfs /tmp/dmd_media_showcase_cache:size=256m,mode=1777 \
  ghcr.io/red77290/dmd_media_showcase:latest

# Option 2B: Named Docker volume (`dmd_showcase_data` — ideal for Portainer / standalone hosts)
docker run -d \
  --name dmd-media-showcase \
  --restart unless-stopped \
  -p 8890:8890 \
  -p 1883:1883 \
  -p 5353:5353/udp \
  -v dmd_showcase_data:/app/data \
  --tmpfs /tmp/dmd_media_showcase_cache:size=256m,mode=1777 \
  ghcr.io/red77290/dmd_media_showcase:latest
```

#### Persistent State & Volume Protection (`/app/data`)

All persistent server state is stored under `/app/data`:
- `server_config.json`: User scraper credential overrides, per-domain multi-source policies (`source_policies`: `ordered_sources`, `disabled_sources`, `aggregation_mode`), worker concurrency, and video ceilings.
- `dmd_profiles.json`: Server-managed DMD profiles (`config_source: "server"`), playlists, filters, and broadcast content language (`lang`).
- `seen_history.json`: Per-domain Consume-Once playback history (zero title repetition).
- `referentials/*.json`: Cached upstream scraper category referentials.

Using **`${DMD_DATA_PATH:-./data}:/app/data`** in `docker-compose.yml` mounts a real host directory (overrideable via `DMD_DATA_PATH=/mnt/nas/dmd_showcase` in `.env`), which is **100% immune to `docker compose down -v`** (`-v` only removes named Docker volumes, never host bind mounts). For **Portainer** or standalone setups without host directory paths, mount a named volume (`-v dmd_showcase_data:/app/data`) and avoid passing `-v` when tearing down stacks.

> [!TIP]
> **Why `MQTT + TCP` (`:8890`) is Default Across Docker & Desktop VMs**: Model 1 (`ArcadeMatrix` ESP32 / ESP32-S3 / `ArcadeMatrix_RPi`) and Model 2A (`supports_local_card: true`) pair **MQTT `:1883`** (`config`, `ready`, `start_card`, `stop_stream`, with automatic same-turn HTTP `/config + /next` fallback) with a unified lossless HTTP `1.1` `Content-Length` data plane (`GET /api/v1/{domain}/stream/{item_id}.rgb565.stream?purge={true|false}&codec=dmdz2`, plus idempotent `DELETE` cleanup) — **zero Docker Desktop / Rancher Desktop VM UDP NAT loss** and compact collision-free `item_id`s (`pkg_<domain>_<12hex>`, `<= 24` chars). On **`esp32dev` (`0 KB` PSRAM)**, clients stage lossless `.dmdz2.stream` onto the `25 MHz` SD card (`/cache/showcase_live.dmdz`, opened with `O_TRUNC`) during the Card intro, close the TCP socket for `0` Wi-Fi traffic during playback, decode via an `8,448–9,216 B` SPSC ring with consumer top-up signaling into the Zero-Copy `SRAM1` Canvas, hold the final frame in `StreamEndHold`, and delete `/cache/showcase_live.dmdz` via `sd.remove` on exit/abort; on **`ESP32-S3` (`8 MB` PSRAM, strictly `0` SD card I/O)**, clients preload lossless `.dmdz2.stream` (`<= 4 MB`) into PSRAM during the Card intro (`0` Wi-Fi traffic during playback) or stream larger `256x64` HD clips through a `1 MB` PSRAM SPSC ring; on **`ArcadeMatrix_RPi`**, Linux clients preload lossless `.dmdz2.stream` (`~12x–20x` smaller in RAM, with automatic raw `DMDS` fallback) across both Showcase rotation and `FrontendSync`. For optional **Model 2B** passive UDP `:4210` receivers (`UDP-PASSIVE`, `supports_local_card: false`) or legacy `mqtt_udp` (`MQTT+UDP`), clients declare their real LAN IP (`client_ip` / `udp_ip`) so `DMDF` UDP datagrams bypass Linux Docker bridge NAT (`172.18.0.1`).

---

### Mode B: Native Desktop Installers & Portable Bundles (macOS `.dmg`, Windows `.zip`, Linux `.tar.gz`)

1. **macOS (Apple Silicon `arm64`)**:
   - Download **`DMD_Media_Showcase_macOS_arm64.dmg`** from GitHub Releases, open it, and drag **`DMD Media Showcase.app`** to **`Applications`**.
   - Launch **`DMD Media Showcase.app`**: the `▣ DMD` icon appears in your macOS Menu Bar, automatically opens `http://localhost:8890/`, and stores persistent data in `~/Library/Application Support/DMDMediaShowcase/data/`.
   - *First launch Gatekeeper note (open-source ad-hoc signed build)*: Right-click `DMD Media Showcase.app` → **Open** (or **System Settings → Privacy & Security → Open Anyway**, or run `xattr -cr "/Applications/DMD Media Showcase.app"` once).
2. **Windows 10/11 (`x64`)**:
   - Download **`DMD_Media_Showcase_Windows_x64.zip`**, extract anywhere (e.g. `C:\DMD_Media_Showcase\`), and run `Start_Showcase_Windows.bat` (or `dmd-media-showcase.exe`). Persistent state is stored in `./data/`.
3. **Linux (`x64`)**:
   - Download **`DMD_Media_Showcase_Linux_x64.tar.gz`**, extract (`tar -xzf ...`), and run `./start_showcase.sh`.

---

## 2. Web Admin Dashboard (`http://dmdmediashowcase.local:8890/`)

Open `http://dmdmediashowcase.local:8890/` (or `http://<server-ip>:8890/`) in your browser to:
- **Hot-Reorder Multi-Source Scraper Chains & Aggregation Policy** (editable live under both **1. Live Overview** and **5. API Keys & Scrapers**, persisted in `./data/server_config.json`):
  - Reorder priority per domain (`ordered_sources`: `#1 Primary -> #2 Secondary -> #3 Tertiary -> ...`) and toggle individual sources (`disabled_sources`, with a built-in guard keeping at least one active source per domain). Whenever Primary returns `0` results, times out, enters rate-limit/quota cooldown, or doesn't support the requested system, discovery deterministically falls through to the next enabled source.
  - Select per-domain `aggregation_mode`:
    - **`enrich_missing` (Multi-Source Aggregation, default)**: Primary resolves canonical identity, fuzzy/alias search, and metadata (e.g., `IGDB` resolving `"sf2x"` on `cps2` $\to$ `"Super Street Fighter II Turbo"` / `ssf2t`), and `CandidateAggregator` runs a fast bounded secondary pass (`<= 3.0s`) on enabled secondary sources (`ScreenScraper`, `ArcadeItalia`, `Apple iTunes`, `AnimeThemes`, etc.) to pull missing DMD assets (clean détouré marquees/wheels, pixel-art snaps, direct `.mp4`/`.webm`/`.m4v` streams, localized synopses). Enriched items display composite attribution badges (`🔗 igdb+screenscraper`, `🔗 igdb+arcadeitalia`, `🔗 tmdb_movies+itunes_movies`) across live DMD slots (`playing_source`, `ready_source`, `standby_source`, `preparing_source`) and priority queues (`source_used`).
    - **`fallback_only` (Strict Fallback)**: Secondary sources are queried strictly when Primary returns `0` results or fails.
- **Hot-Tune Runtime, Workers & Video Limits in Real Time** (`2. Runtime, Workers & Video Limits`, persisted in `./data/server_config.json` with zero server restart):
  - Resize concurrent transcode workers (`max_concurrent_jobs`: `0 = Auto CPU-bounded` or `1..16`), executor isolation (`ProcessPoolExecutor` vs `ThreadPoolExecutor`), FFmpeg threads per job (`1..8`), OS CPU `nice` priority (`0..19`), queue capacity (`10..1000`), and live server `log_level`.
  - Enforce global ceilings on maximum video duration (`video_max_duration_limit_s`), master clip target (`server_master_clip_max_s`), max frame rate (`video_max_fps_limit`), source trailer download size (`ytdlp_max_filesize_mb`), deterministic zoom-to-cover panorama scroll duration (`panorama_duration_s` — top-to-bottom on YOKO panels, left-to-right on TATE panels), default AI framing/colorimetry (`default_video_mode`, `default_color_boost`), cache directory, and session/batch TTLs.
  - **Enable Persistent On-Demand Conversion Cache**: Toggle **Persistent On-Demand Conversion Cache** ON (and optionally set a max MB quota). Games requested on demand (such as from Recalbox / Batocera / RetroPie `FrontendSync`) are saved by `(System + Game + Panel Resolution + Card Style)` so relaunching a previously played game starts **instantly (`0 ms`)** without re-scraping or re-converting. Click **🗑 Evict On-Demand Cache** anytime to clear cached conversions in one click.
- **Configure Optional Scraper Credentials** (`5. API Keys & Scrapers` or `.env` — resolved via 3-tier priority `server_config.json` $\to$ `.env` / OS env $\to$ compiled native C vault `_prod_vault`, with `SecretRedactingLogFilter` + `httpx`/`httpcore` `WARNING` level scrubbing all query/OAuth secrets from logs):
  - **IGDB v4 (Twitch Developer Portal)**: `igdb_client_id` & `igdb_client_secret` (`IGDB_CLIENT_ID` / `IGDB_CLIENT_SECRET`, free app at `https://dev.twitch.tv/console/apps`) for `games` across 66 canonical retro & arcade systems (`55+` platforms), acronym/alias matching (`alternative_names`), and random offset discovery.
  - **ScreenScraper** (`screenscraper_user`, `screenscraper_pass`, `screenscraper_dev_id`, `screenscraper_dev_pass`) for `games` (détouré marquees/wheels, pixel-art snaps, `.mp4` video snaps, with automatic HTTP-200 plaintext quota/overload detection & cooldown circuit-breaker). Without credentials, keyless **`ArcadeItalia`** (MAME/CPS/Neo-Geo/NAOMI HTTPS + player shorthands `sf2x`, `3s`, `kof98`, `garou`) and **`Libretro+Wikidata`** (Console/Handheld/Computer SPARQL + `libretro-thumbnails` + Archive.org snaps) operate automatically with zero configuration.
  - **TMDB API Key / v4 Read Access Token** (`tmdb_api_key` / `TMDB_API_KEY`) and **TheTVDB v4 API Key** (`tvdb_api_key` / `TVDB_API_KEY`) for `movies`, `series`, and `anime`. Without keys, `Apple iTunes`, `TVMaze`, `Jikan + AnimeThemes`, and `AniList` operate automatically.
  - 👉 *See the full 11-source matrix, encrypted Vault defaults, ScreenScraper player account rules, role inversion, and cross-source merge behavior in **[SOURCES_AND_AGGREGATION.md](SOURCES_AND_AGGREGATION.md)**.*
- Choose **Embedded MQTT Broker** (`:1883`, default) or connect to an **External MQTT Broker** (e.g. Mosquitto / Home Assistant).
- **Manage Server-Driven DMD Profiles (`./data/dmd_profiles.json`)**: Configure domain playlists (`games`, `movies`, `series`, `anime`), scraper filters (`systems`, `genres`, `decades`), framing/color presets, and broadcast content language (`lang`) centrally for thin/passive ESP32 receivers (`PUT /api/v1/clients/{dmd_id}/profile`).
- **Search Catalog & Trigger On-Demand Queue / Live Controls**: Search localized titles (`GET /api/v1/{domain}/search`), enqueue items onto any DMD with **`enqueue_next`** or **`play_now`** (`POST /api/v1/clients/{dmd_id}/queue`, including `FrontendSync` with `mark_seen: false` and `fallback_query`), abort all pending jobs and active `1..N` conversion worker process trees for a DMD (`DELETE /api/v1/clients/{dmd_id}/queue`), and trigger live **`Skip` / `Pause` / `Resume` / `Stop`** (`POST /api/v1/clients/{dmd_id}/control`).
- View per-domain **Seen History counters** and reset `seen_history.json` per domain or globally.
- Trigger a live **Scraper Referential Sync** (`POST /api/v1/admin/referentials/sync`).

---

## 3. Connecting Your DMD (`ArcadeMatrix`, Passive ESP32 Receivers & `ArcadeMatrix_RPi`)

### 3.1 Client-Driven Multi-Engine DMDs (`ArcadeMatrix` ESP32 & `ArcadeMatrix_RPi`)

1. Open your DMD WebUI (`http://arcadematrix.local/` on ESP32 or `http://arcadematrix.local:8080/` on Raspberry Pi).
2. Navigate to **`System -> 🔄 MQTT & API -> 🎬 DMD Media Showcase`** (`#mqtt-subtab-showcase` — *tucked inside network sub-tabs because Showcase is an optional companion feature*):
   - On the Showcase server side (`http://localhost:8890/`), **nothing needs to be configured** and you do not need to manually add your matrix: the Dashboard is strictly for live monitoring (your DMD registers there automatically) and optional customization.
   - The **Showcase Server URL** is pre-filled as `http://dmdmediashowcase.local:8890` and **disabled by default** (`⚪ Disabled`) so the DMD makes zero network requests if `dmd_media_showcase` is not installed.
   - Set **Enable DMD Media Showcase** to **Enabled** and click **🔄 Test** (if your Wi-Fi router filters `.local` multicast across 2.4 / 5 GHz bands, enter your PC's LAN IP directly as `http://192.168.1.XX:8890`).
   - Verify **`🟢 Communication OK`**, then click **Save Showcase Settings** at the bottom *(until saved, Showcase engines display "Configure Server URL" on the matrix)*.
3. Open the **`Display`** tab, click **➕ Add to Loop** on any of the 4 Showcase engines (**Retro Games Showcase** `retro_games`, **Movie Showcase** `movie_showcase`, **Series Showcase** `series_showcase`, **Anime Showcase** `anime_showcase`), set the number of **Media** items per turn, and click **Save Rotation Playlist** (or **👁️ Preview Live** to launch immediately).
4. Inside **⚙️ Configure** on a Showcase screen, click **🔄 Sync** to refresh the **Systems** (`55+` platforms), **Genres**, and **Decades** lists from `GET /api/v1/{domain}/filters?lang={ui_lang}` (leave empty to browse everything at random).
5. Adjust **Synopsis Scroll Speed** (`1 = Slow` to `10 = Turbo`, up to `160 px/s`) and click **💾 Save Screen Configuration** — the DMD automatically streams via **`MQTT+TCP`** (MQTT `:1883` + plain-HTTP `1.1` `Content-Length` lossless `DMDZ` v2 on `:8890`: `25 MHz` self-cleaning SD staging on `esp32dev`, `100% PSRAM` preload / `1 MB` PSRAM SPSC ring with `0` SD on `ESP32-S3`, and RAM preload with raw `DMDS` fallback on `ArcadeMatrix_RPi`; stateless `HTTP` polling and optional `MQTT+UDP` are also supported).

### 3.2 Server-Managed Hybrid (Model 2A) & Passive UDP (Model 2B) ESP32 Receivers (`config_source: "server"`)

For dedicated marquee/topper builds on `ESP32_STD` (no PSRAM) or `ESP32-S3` without a local WebUI — either **Model 2A Hybrid** (`supports_local_card: true`, local 60 FPS Info Card + `MQTT+TCP` plain-HTTP `1.1` lossless `DMDZ` v2 / `DMDS` `:8890` stream) or **Model 2B Passive** (`supports_local_card: false`, ~180 lines of C++ listening on `UDP-PASSIVE` `:4210` `DMDF`):
1. Flash the reference firmware from **[ESP32 Integration & Passive Receiver Guide](ESP32_INTEGRATION.md)** (announces geometry & LAN IP via MQTT `dmd_showcase/clients/{dmd_id}/hello` or `POST /api/v1/clients/hello`).
2. Open `http://dmdmediashowcase.local:8890/`, select the discovered DMD board, choose its broadcast content language (`lang`), enable domains/categories, and save its profile to `./data/dmd_profiles.json` — Model 2A streams lossless `DMDZ` v2 over plain HTTP `1.1` on `:8890` (`25 MHz` SD staging + `sd.remove` on `esp32dev`, `100% PSRAM` on `ESP32-S3`), while Model 2B renders even Phase 1 Info Cards directly into the RGB565 UDP `DMDF` (`:4210`) stream!

### 3.3 Pairing Showcase with Recalbox / Batocera / RetroPie (`FrontendSync` In-Game Showcase)

When your DMD (`ArcadeMatrix` ESP32 or `ArcadeMatrix_RPi`) is paired with a retro console, Showcase automatically enriches game launches without slowing down menu browsing:
1. **Install the Console Sync Script Once**: Point your Recalbox, Batocera (`v33+`), or RetroPie sync script to **your DMD's IP address**. The console asks the DMD dynamically which MQTT broker to use — so you never need to reinstall scripts when turning Showcase ON or OFF.
2. **Enable In-Game Showcase on the DMD**: In your DMD WebUI (`System -> MQTT & API -> 🎮 FrontendSync`), enable **Share Showcase MQTT Broker** (frees local RAM on the DMD by sharing Showcase's `:1883` broker) and **In-Game Showcase (Card + Gameplay Video)**.
3. **Choose Your Cycle & Card Design**:
   - **Menu Browsing (`0 ms`)**: Scrolling games displays local Pixelcade marquees immediately with `0` HTTP requests to Showcase.
   - **Launching & Exiting a Game**: Your DMD displays the classic marquee immediately while Showcase prepares the game's **Animated Info Card + Panoramas + Gameplay Video** on an isolated `{dmd_id}_sync` slot (matching human title first, then ROM slug via `fallback_query`) and smoothly takes over once ready (`Play Once`, `Alternate Marquee & Showcase`, or `Loop`). Exiting a game triggers `DELETE /api/v1/clients/{dmd_id}_sync/queue` to immediately terminate any active `1..N` `dmd_show_converter` / `ffmpeg` / `yt-dlp` worker processes on the server.
   - **Card Style**: Either keep **Inherit DMD Profile from Showcase Studio** (configure your Games card once in Showcase's Card Studio) or select **Custom Override on DMD** directly inside `FrontendSync`.
4. **Instant Replay Cache**: Turn on **Persistent On-Demand Conversion Cache** in Showcase (`2. Runtime, Workers & Video Limits`) so previously played games launch instantaneously on future sessions, and use **🗑️ Evict Showcase Cache** (in Showcase or on the DMD) anytime you want to refresh cached card styles.

---

## 4. Standalone Offline Mode & Batch Scraper (`7. Batch Scraper & Offline Packs`)

Want to run your ArcadeMatrix Clock or Recalbox / Batocera cabinet **with zero PC/NAS left running and zero Internet**? Open **Tab `7. Batch Scraper & Offline Packs`**:
- **Clock Playlists (`random_filter`)**: Generates `1..10,000` à-la-carte 24-bit `RGB888` `.gif` files (`Full Showcase`, `Video Only`, `Poster Only`, `Marquee Only`, `Card + Description`, `Screenshot Only`, `2s` up to `120s` max) neatly sorted into flat folders (`snes_platformer`, `megadrive_fighting`, `neogeo_run&gun`) with `index.txt` and `playlists.json` ready to drop into `/gifs/` (or `/gifs_tate/`).
- **Recalbox / Batocera Offline Sync (`recalbox_gamelist`)**: Imports your `gamelist.xml` file(s) and exports `showcase/<system>/<rom>.gif` (`showcase_tate/` in TATE) + `pixelcade/<system>/<rom>.png` to copy to the root of your SD card for instant `0 ms` in-game sync (and in **Hybrid Mode**, local SD `.gif` files always take instant priority with automatic live server fallback for unscraped games).
- **Local PC, Docker/NAS & Smartphone Ready**: Direct-to-folder/SD streaming on local Chrome/Edge (continues across background tabs), zero-RAM `.zip` stream on Docker/Firefox/Safari, and dedicated **Mobile Mode** on iPhone/iPad/Android (Screen Wake Lock, non-blocking server build, and 1-tap `.zip` download straight to *Files* / *Downloads*).
- 👉 **[Complete Beginner Step-by-Step Tutorial: Online Mode, Offline Mode & Batch Scraper](TUTORIAL_ONLINE_OFFLINE_SCRAPING.md)**


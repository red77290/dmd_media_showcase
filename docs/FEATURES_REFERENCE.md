# Complete Features & Technical Capabilities — DMD Media Showcase

🇬🇧 English | 🇫🇷 [Français](FEATURES_REFERENCE_FR.md) | 🇪🇸 [Español](FEATURES_REFERENCE_ES.md)

## Table of Contents

- [✨ Key Features](#-key-features)
- [Quick Verification Example](#quick-verification-example)

---

## ✨ Key Features

- **4 Showcase Domains & Configurable Multi-Source Chains (`games`, `movies`, `series`, `anime`)**:
  - **Retro & Arcade Games (`55+` / `66` Canonical Systems)**: Arcade boards (`MAME`, `CPS-1/2/3`, `Neo-Geo`, `NAOMI`, `Atomiswave`, `Model 2/3`), Consoles, Handhelds, and Classic Computers powered by **4 independent selectable sources**:
    1. **`igdb`** (`IGDB API v4` via free Twitch OAuth2 — 200+ platforms, instant acronym/alias search via `alternative_names`, random offset discovery, covers/artworks & trailers).
    2. **`screenscraper`** (`ScreenScraper` — clean détouré wheels/marquees, pixel-art snaps, short `.mp4` video snaps, with automatic HTTP-200 plaintext quota/overload detection & cooldown circuit-breaker).
    3. **`arcadeitalia`** (keyless authoritative MAME/CPS/Neo-Geo/NAOMI HTTPS scraper with built-in shorthand aliases resolving `sf2x`, `3s`, `kof98`, `garou` in a single request).
    4. **`libretro_wikidata`** (first-class keyless console/handheld/computer source combining Wikidata SPARQL, verified `libretro-thumbnails`, localized Wikipedia synopses, and Archive.org video snaps).
  - **Movies**: Classic & Blockbuster Cinema (`tmdb_movies` $\to$ `itunes_movies` keyless).
  - **TV Series**: Cult & Modern TV Shows (`tmdb_series` $\to$ `tvdb_series` $\to$ `tvmaze` keyless).
  - **Anime / Manga**: Creditless Openings (`OP`), Endings (`ED`), and Trailers (`jikan` + `AnimeThemes` $\to$ `anilist` keyless).
- **Hot-Configurable Source Priority & Cross-Source Aggregation (`source_policies`)**:
  - Reorder priority (`#1 Primary -> #2 Secondary -> #3 Tertiary -> ...`) and toggle individual sources per domain live in the Web Admin Dashboard (**Overview** and **API Keys & Scrapers**), persisted in `./data/server_config.json`. Whenever a source returns `0` results, times out, enters rate-limit cooldown, or doesn't support a target system, discovery deterministically falls through to the next enabled source.
  - Choose per domain between **`enrich_missing` (Multi-Source Aggregation, default)** — where Primary resolves canonical identity & aliases (e.g., `IGDB` resolving `"sf2x"` on `cps2` $\to$ `"Super Street Fighter II Turbo"` / `ssf2t`) and `CandidateAggregator` runs a bounded (`<= 3.0s`) secondary pass to pull missing DMD marquees/wheels, pixel-art snaps, direct `.mp4`/`.webm`/`.m4v` streams, and localized synopses with transparent composite attribution (`source_used="igdb+screenscraper"`, `"igdb+arcadeitalia"`, `"tmdb_movies+itunes_movies"`) — and **`fallback_only` (Strict Fallback)**.
- **Dynamic Consolidated Referentials**: Exposes localized (`fr`, `en`, `es`, `de`, `it`), source-agnostic category referentials (`GET /api/v1/{domain}/filters?lang=fr` & MQTT `dmd_showcase/catalog/{domain}/referential`) with relational `System -> Supported Genres & Decades` mapping so DMD WebUIs never hardcode scraper categories.
- **Primary `MQTT + TCP` (Lossless HTTP `DMDZ` v2 / `DMDS` `:8890`) + Passive UDP `DMDF` (`:4210`) Support**:
  - **MQTT (`:1883`) Control Plane + Unified Lossless `:8890` Data Plane (`MQTT+TCP` Default, `codec=dmdz2`)**: Model 1 (`ArcadeMatrix` ESP32 / ESP32-S3 / `ArcadeMatrix_RPi`) and Model 2A (`supports_local_card: true`) pair the zero-config embedded MQTT 3.1.1 broker (`config`, `ready`, `start_card`, `stop_stream` with `retain=True` + `LWT` and automatic same-turn HTTP `/config + /next` fallback) with plain-HTTP `1.1` `Content-Length` streaming (`GET /api/v1/{domain}/stream/{item_id}.rgb565.stream?purge={true|false}&codec=dmdz2`, plus idempotent `DELETE` cleanup) — **`esp32dev`** (`0` PSRAM: stages lossless `.dmdz2.stream` onto its `25 MHz` SD card `/cache/showcase_live.dmdz` opened with `O_TRUNC` during the Phase 1 Info Card, closes the TCP socket for `0` Wi-Fi traffic during playback, decodes locally via an `8,448–9,216 B` SPSC ring with consumer top-up signaling into the Zero-Copy `SRAM1` Canvas, holds the final frame in `StreamEndHold`, and deterministically deletes `/cache/showcase_live.dmdz` via `sd.remove` on exit/abort), **`ESP32-S3`** (`8 MB` PSRAM, strictly `0` SD card I/O even without an SD card inserted: preloads lossless `.dmdz2.stream` `<= 4 MB` into PSRAM during the Info Card for `0` Wi-Fi traffic during playback, or streams larger `256x64` HD clips through a `1 MB` PSRAM SPSC ring), and **`ArcadeMatrix_RPi`** (preloads lossless `.dmdz2.stream` directly into RAM).
  - **Why Lossless `DMDZ` v2 + `MQTT + TCP` is Default & Recommended**: Preserves 100% lossless `16-bit` True-RGB565 HUB75 LED colorimetry (`dmd_gif_converter` `>= 8.0.13`) across every hardware tier with zero lossy palette quantization or temporal blur; eliminates Wi-Fi / `lwIP` contention during playback via Card-parallel SD queueing (`esp32dev`) and PSRAM preloading (`ESP32-S3`); avoids Docker Desktop / Rancher Desktop VM UDP NAT packet loss; and uses compact collision-free `item_id`s (`pkg_<domain>_<12hex>`, `<= 24` chars). Live transport badges (`MQTT+TCP`, `HTTP`, `UDP-PASSIVE`, optional legacy `MQTT+UDP`) and per-slot source telemetry (`playing_source`, `ready_source`, `standby_source`, `preparing_source`) are surfaced in the Admin UI.
- **Strict Consume-Once & `N+1` Background Pipelining**:
  - Tracks every presented title in `./data/seen_history.json` (zero repetition until catalog exhaustion).
  - Pre-builds item `N+1` in the background as soon as item `N` starts displaying its Info Card (`start_card`), and purges item `N` from disk immediately when the HTTP `DMDZ`/`DMDS` stream completes (`?purge=true`), via `DELETE /api/v1/{domain}/stream/{item_id}.rgb565.stream`, or on `stop_stream` / `stream_eof`.
- **Server-Managed Passive ESP32 Profiles (`dmd_profiles.json`) & Live On-Demand Queue**:
  - Supports full multi-engine DMDs (`ArcadeMatrix`, Model 1) and hybrid server-managed receivers (Model 2A, `MQTT+TCP`) **plus** optional ultra-minimal ~180-line zero-UI/zero-PSRAM `ESP32_STD` passive UDP `:4210` `DMDF` receivers (**Model 2B**, `supports_local_card: false`, `UDP-PASSIVE`, where even Phase 1 Info Cards are composited into the RGB565 stream) configured centrally in `./data/dmd_profiles.json`.
  - Localized catalog search (`GET /api/v1/{domain}/search`), asynchronous per-DMD priority queue (`POST /api/v1/clients/{dmd_id}/queue/async`, `enqueue_next` / `play_now` with optional `fallback_query`), live `Skip` / `Pause` / `Resume` / `Stop` controls, and **`FrontendSync`** (`{dmd_id}_sync` slot isolation, `mark_seen: false`, and instant `DELETE /api/v1/clients/{dmd_id}/queue` `1..N` worker process-tree termination on game exit for Recalbox / Batocera / RetroPie / RetroBat / LaunchBox / Playnite).
- **Persistent On-Demand Conversion Cache & 1-Click Eviction**:
  - Optional persistent disk cache (`Admin Dashboard -> 2. Runtime, Workers & Video Limits -> Persistent On-Demand Conversion Cache`) indexed by **`(System + Game + Panel Resolution + Card/Video Style)`** with configurable disk quota (MB) for `0 ms` instant replays (`POST /api/v1/cache/on-demand/evict` to clear in one click).
- **Powered by `dmd_gif_converter` (`>= 8.0.13`)**: Orthogonal video framing (`auto_action` Let Me Handle It AI motion saliency, `panorama` scan, `center_crop`), HUB75 LED colorimetry (`auto` Smart Color Boost AI, `pixel_art`, `anime`, `cinema`), Lanczos + unsharp downscaling, and **deterministic uniform zoom-to-cover panoramas** with zero black bars — **YOKO** (`128x32`, `128x64`, `256x64`) scrolling smoothly **top-to-bottom**, and **TATE** (`64x128`, `32x128`) scrolling smoothly **left-to-right**.
- **3-Tier Credential Vault & Automatic HTTP Log Redaction**: Resolves credentials across `1. WebUI server_config.json` $\to$ `2. .env / docker-compose` $\to$ `3. CI/CD compiled native C vault (_prod_vault)`, while `SecretRedactingLogFilter` (`httpx`/`httpcore` clamped to `WARNING`) guarantees API keys, OAuth secrets, and query-string passwords never leak into container stdout logs.
- **OS-Aware Release Update Notification**: Built-in non-intrusive release checker (`GET /api/v1/system/update-check`) that notifies you in the Web UI whenever a newer version is published on GitHub for your runtime platform (`macOS .dmg`, `Windows .zip`, `Linux .tar.gz`, or `Docker`).
- **Streaming `RGB888` GIF Batch Scraper & Offline ArcadeMatrix Packs (Tab #7)**:
  - **Random Filter Clock Playlists (`random_filter`)**: Scrape `1..10,000` unique titles across `games`, `movies`, `series`, and `anime` using **1-click selectable filter bubbles** (Systems, dynamically filtered Genres & Decades) and **Studio visual DMD wireframe rendering icons** for both **à-la-carte** compositions (`Full Showcase`, `Video Only`, `Poster Only`, `Marquee Only`, `Card + Description`, `Description Only`, `Screenshot Only`, `Custom`) and the 5 pixel-art Card Layouts, configurable video duration (`2s` up to **`120s` max**), and `LetMeHandle` AI framing + LED color boost. Automatically sorts 24-bit `RGB888` `.gif` files into flat folders (`<system>_<genre>`, e.g., `snes_platformer`, `megadrive_fighting`, `neogeo_run&gun`) with ready-to-use `index.txt` and `playlists.json`.
  - **Recalbox / Batocera Offline In-Game Sync (`recalbox_gamelist`)**: Drop one or multiple `gamelist.xml` files to export `showcase/<system>/<rom>.gif` (`showcase_tate/<system>/<rom>.gif` in TATE) plus optional non-interlaced `pixelcade/<system>/<rom>.png` marquees for `0 ms` zero-server Offline In-Game Showcase synchronization on `ArcadeMatrix` (ESP32/S3) and `ArcadeMatrix_RPi`.
  - **Direct-to-Folder Background Streaming (`0` Server Storage / `0` Docker `tmpfs` Saturation)**: Streams completed `.gif` files directly into your selected PC / SD card folder via a dedicated background `Web Worker` + `SSE` + sub-audible `AudioContext` keep-alive (continues uninterrupted when switching browser tabs, with automatic `O(1)`-RAM `ZIP_STORED` `stream.zip` fallback) and immediately `unlink()`s staged files on `ACK`.

---

## Quick Verification Example

```bash
# 1. Check server health, active multi-source chains, worker pool, and MQTT broker port
curl -s http://localhost:8890/api/v1/health | jq .

# 2. Fetch consolidated French referential for Retro Games (55+ Systems -> Genres & Decades)
curl -s "http://localhost:8890/api/v1/games/filters?lang=fr" | jq '.systems[0], .genres[:3]'
```

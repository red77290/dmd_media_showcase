# DMD Media Showcase Server

🇬🇧 [English](README.md) | 🇫🇷 [Français](README_FR.md) | 🇪🇸 Español

[![Última Release](https://img.shields.io/badge/Descargar-Windows%20%7C%20macOS%20%7C%20Linux%20%7C%20Docker-00E5FF?style=for-the-badge)](https://github.com/red77290/dmd_media_showcase/releases/latest)
[![Comunidad Telegram](https://img.shields.io/badge/Telegram-Comunidad-2CA5E0?style=for-the-badge&logo=telegram&logoColor=white)](https://t.me/+DrSdAO8UMUViNmE0)
[![Ko-fi](https://img.shields.io/badge/Ko--fi-Apoyar-FF5E5B?style=for-the-badge&logo=ko-fi&logoColor=white)](https://ko-fi.com/red1l)

Aplicación complementaria **sin configuración** para **[ArcadeMatrix (ESP32 / ESP32-S3)](https://github.com/red77290/ArcadeMatrix)** y **[ArcadeMatrix_RPi](https://github.com/red77290/ArcadeMatrix_RPI)**: transmite **Juegos Retro, Películas, Series de TV y Anime** en directo (o crea packs offline para tarjeta SD) sin repeticiones, y enriquece los lanzamientos de juegos en **Recalbox / Batocera / RetroPie**.

> [!IMPORTANT]
> ### 🚀 ¿Primera vez aquí? Empieza en 2 minutos (0 config, 0 cuentas)
> 1. **Descarga y ejecuta** 👉 **[Última Release en GitHub](https://github.com/red77290/dmd_media_showcase/releases/latest)**: **`dmd-media-showcase.exe`** (Windows), **`DMD Media Showcase.app`** (macOS), `./start_showcase.sh` (Linux) o **Docker**. Todo viene incluido (Python, FFmpeg, MQTT y claves API cifradas).
> 2. **Actívalo en tu DMD**: en la Web UI de ArcadeMatrix → **`Sistema → MQTT y API → 🎬 DMD Media Showcase`**, pásalo a **Activado**, pulsa **🔄 Probar** (`🟢 Communication OK`), luego **Guardar**, y añade un motor Showcase en **`Pantalla`**.
>
> 👉 **[📖 Leer el Tutorial Completo para Principiantes — Modo Online, Offline y Batch Scraper (`docs/TUTORIAL_ONLINE_OFFLINE_SCRAPING_ES.md`)](docs/TUTORIAL_ONLINE_OFFLINE_SCRAPING_ES.md)**

---

## Índice

- [Modo Online vs Modo Offline vs Modo Híbrido — ¿Cuál elegir?](#modo-online-vs-modo-offline-vs-modo-híbrido--cuál-elegir)
- [Instalación rápida (PC / Mac / Linux / Docker)](#instalación-rápida-pc--mac--linux--docker)
- [Demostración en matriz LED e interfaz Web](#demostración-en-matriz-led-e-interfaz-web)
- [Índice de documentación](#índice-de-documentación)
- [Agradecimientos](#agradecimientos)

---

## Modo Online vs Modo Offline vs Modo Híbrido — ¿Cuál elegir?

Sin necesidad de conocimientos informáticos, **DMD Media Showcase** le permite elegir entre **streaming en directo por Wi-Fi** y **autonomía total en tarjeta MicroSD** (o combinar ambos automáticamente):

| Su situación | Modo recomendado | Qué debe hacer |
| :--- | :--- | :--- |
| 🌐 **« Tengo Wi-Fi y un PC / Mac / NAS: no quiero copiar ningún archivo »** | **Modo 100 % ONLINE** *(Streaming Directo)* | Inicie Showcase y active **Showcase Server** en su DMD (`🟢 Communication OK`). Todo llega en directo sin repeticiones. |
| 🕰️ **« Quiero 500 o 1 000 GIFs ordenados por consola/género para el Reloj con el PC apagado »** | **Modo OFFLINE — Playlists Clock** | Abra la pestaña **`7. Batch Scraper`**, elija filtros + composición a la carta y copie las carpetas (`snes_platformer`, `neogeo_run&gun`... + `playlists.json`) en `/gifs/` de la tarjeta SD. |
| 🕹️ **« Tengo una recreativa Recalbox / Batocera sin PC servidor ni Internet »** | **Modo OFFLINE — Sincro In-Game** | Importe sus `gamelist.xml` en **`7. Batch Scraper`** y copie `showcase/` y `pixelcade/` en la raíz de la tarjeta SD: ¡ficha + vídeo arrancan en **`0 ms`** al lanzar cada juego! |
| ⚡ **« Quiero mis favoritos en `0 ms` en la SD Y descubrimiento infinito cuando mi PC está encendido »** | **Modo HÍBRIDO** *(Automático)* | Copie `showcase/` en la SD **y** deje **Showcase Server** activado: el DMD lee siempre primero la SD (`0` tráfico de red) y consulta al servidor solo para juegos que no estén en la SD. |

👉 **[📖 Leer el Tutorial Completo Paso a Paso (Principiantes, PC, Docker/NAS y Móvil): `docs/TUTORIAL_ONLINE_OFFLINE_SCRAPING_ES.md`](docs/TUTORIAL_ONLINE_OFFLINE_SCRAPING_ES.md)**

---

## Instalación rápida (PC / Mac / Linux / Docker)

### Aplicaciones listas para usar *(Recomendado — 0 instalación)*
Descarga el paquete de tu sistema desde **[GitHub Releases](https://github.com/red77290/dmd_media_showcase/releases/latest)**:
- **Windows (`x64`)**: descomprime `DMD_Media_Showcase_Windows_x64.zip` y ejecuta **`dmd-media-showcase.exe`** (o `Start_Showcase_Windows.bat`).
- **macOS (`arm64`)**: abre `DMD_Media_Showcase_macOS_arm64.dmg`, arrastra **`DMD Media Showcase.app`** a *Aplicaciones* y ábrela *(1.er inicio app sin notarizar: Clic derecho → **Abrir** o `xattr -cr "/Applications/DMD Media Showcase.app"`)*.
- **Linux (`x64`)**: descomprime `DMD_Media_Showcase_Linux_x64.tar.gz` y ejecuta `./start_showcase.sh`.

### Docker Compose *(NAS / Raspberry Pi / Home-Lab)*
```bash
curl -fsSLO https://raw.githubusercontent.com/red77290/dmd_media_showcase/main/docker-compose.yml
docker compose up -d
```

Abre **`http://localhost:8890/`** (o **`http://dmdmediashowcase.local:8890/`** en tu red local) para el monitoreo en directo, el Card Studio y el Batch Scraper Offline.  
👉 *Comandos `docker run`, volúmenes Portainer, conexión detallada del DMD y solución de mDNS: **[Guía QuickStart (`docs/QUICKSTART_ES.md`)](docs/QUICKSTART_ES.md)**.*

---

## Demostración en matriz LED e interfaz Web

### 🕹️ Secuencias Reales en Matriz LED HUB75 128×32 (Generadas en Vivo mediante la API Showcase)

Cada título ensambla automáticamente una emisión RGB565 multicapítulo adaptada a la resolución exacta de su panel (`128×32` DMD clásico `4:1` abajo):
**`1. Ficha Informativa Animada`** (carátula, insignia de sistema, desplazamiento automático de año/puntuación y texto deslizante) $\to$ **`2. Panoramas Zoom-to-Cover de Carátula y Marquee`** $\to$ **`3. Barrido de Captura In-Game`** $\to$ **`4. Vídeo de Gameplay / Tráiler Encuadrado por IA`**.

| **Garou: Mark of the Wolves (`Neo Geo` • `128×32`)** | **Super Street Fighter II X / Turbo (`CPS2` • `128×32`)** | **Metal Slug X (`Neo Geo` • `128×32`)** |
| :---: | :---: | :---: |
| ![Garou: Mark of the Wolves Demo DMD HUB75 128x32](demo/dmd_garou_motw_neogeo.gif) | ![Super Street Fighter II X CPS2 Demo DMD HUB75 128x32](demo/dmd_ssf2x_cps2.gif) | ![Metal Slug X Neo Geo Demo DMD HUB75 128x32](demo/dmd_metal_slug_x_neogeo.gif) |
| `Classic Split` • `Tinted` • `auto_action` + `pixel_art` | `Badge Header` • `Neon Border` • `auto_action` + `pixel_art` | `Classic Split` • `Poster Wash` • `auto_action` + `pixel_art` |

### Interfaz Web multilingüe (`ES` / `EN` / `FR`)

| **1. Vista General Live** | **2. Card Studio y Simulador LED** |
| :---: | :---: |
| [![Vista General](demo/ui_overview_live.png)](demo/ui_overview_live.png) | [![Card Studio](demo/ui_card_studio.png)](demo/ui_card_studio.png) |
| Estado en vivo de matrices conectadas, ranuras listas y fuentes activas. | 5 diseños pixel-art (YOKO y TATE) con vista previa LED en tiempo real. |
| **3. Búsqueda y Cola On-Demand** | **4. Perfiles DMD y Etiquetas Visuales** |
| [![Búsqueda](demo/ui_ondemand_search.png)](demo/ui_ondemand_search.png) | [![Perfiles y Etiquetas](demo/ui_passive_rotation.png)](demo/ui_passive_rotation.png) |
| Busca juegos (`sf2x`, `kof98`…), películas, series, anime y reproduce al instante. | Filtrado visual por sistemas, géneros y décadas. |
| **5. Batch Scraper y Packs Offline** | **6. Interfaz Móvil (iPhone / Android)** |
| [![Batch Scraper](demo/ui_batch_scraper.png)](demo/ui_batch_scraper.png) | [![Modo Móvil](demo/demo_batch_scraper_live.gif)](demo/ui_batch_scraper_mobile.png) |
| Exporta playlists GIF o packs Recalbox/Batocera (`gamelist.xml`) a la SD. | Scraping sin bloqueos y descarga `.zip` en 1 toque ([vista móvil completa](demo/ui_batch_scraper_mobile.png)). |

---

## Índice de documentación

| Qué estás buscando | Documentación |
| :--- | :--- |
| **Elegir Online / Offline / Híbrido y crear packs SD (principiante)** | [Tutorial Online, Offline y Batch Scraper (`docs/TUTORIAL_ONLINE_OFFLINE_SCRAPING_ES.md`)](docs/TUTORIAL_ONLINE_OFFLINE_SCRAPING_ES.md) |
| **Instalar con Docker / Portainer / `.exe` / `.dmg` y conectar un DMD** | [Guía QuickStart (`docs/QUICKSTART_ES.md`)](docs/QUICKSTART_ES.md) |
| **Ver el detalle técnico de todas las funciones y ejemplos de verificación** | [Referencia de Características (`docs/FEATURES_REFERENCE_ES.md`)](docs/FEATURES_REFERENCE_ES.md) |
| **Configurar las 11 fuentes API, bóveda cifrada, ScreenScraper y fusión** | [Fuentes y Agregación (`docs/SOURCES_AND_AGGREGATION_ES.md`)](docs/SOURCES_AND_AGGREGATION_ES.md) |
| **Integrar ESP32 / ESP32-S3 / RPi o receptores pasivos UDP (`DMDZ v2` / `DMDF`)** | [Integración ESP32 y Receptores (`docs/ESP32_INTEGRATION_ES.md`)](docs/ESP32_INTEGRATION_ES.md) |
| **Entender la arquitectura interna o desarrollar un scraper** | [Arquitectura (`docs/ARCHITECTURE_ES.md`)](docs/ARCHITECTURE_ES.md) · [Guía del Desarrollador (`docs/DEVELOPER_ES.md`)](docs/DEVELOPER_ES.md) |
| **Consultar especificaciones API REST y MQTT/UDP** | [OpenAPI 3.1 (`docs/openapi.yaml`)](docs/openapi.yaml) · [AsyncAPI 2.6 (`docs/asyncapi.yaml`)](docs/asyncapi.yaml) |

---

## Agradecimientos

Un agradecimiento especial a los proyectos independientes de preservación, bases de datos comunitarias y colaboradores voluntarios que mantienen abierta y accesible la historia del arcade, las consolas, el cine, la televisión y el anime mediante sus APIs para desarrolladores:

- **[ScreenScraper.fr](https://www.screenscraper.fr/)** — Base de datos comunitaria de preservación retrogaming y sus voluntarios por el acceso API de desarrollador, marquees/wheels recortados, capturas pixel-art, sinopsis localizadas y vídeos de gameplay *(le animamos a crear una cuenta gratuita de jugador o apoyar sus servidores en Tipeee/Patreon)*.
- **[Arcade Database — ArcadeItalia (ADB)](http://adb.arcadeitalia.net/)** (*Motoschifo* y la comunidad de ArcadeItalia) — Archivo abierto de referencia para MAME y máquinas recreativas que preserva flyers originales, marquees, historia del hardware y vídeos attract-mode.
- **[Libretro Thumbnails](https://thumbnails.libretro.com/)**, **[Wikidata](https://www.wikidata.org/) / [Wikipedia](https://es.wikipedia.org/)** e **[Internet Archive](https://archive.org/)** — Repositorios comunitarios abiertos que preservan carátulas regionales verificadas de consolas/portátiles, taxonomía estructurada y archivos históricos de vídeo.
- **[The Movie Database (TMDB)](https://www.themoviedb.org/)**, **[TheTVDB](https://thetvdb.com/)** y **[TVMaze](https://www.tvmaze.com/)** — Bases comunitarias de cine y televisión que ofrecen acceso API para desarrolladores, pósteres y traducciones multilingües.
- **[Jikan API](https://jikan.moe/)**, **[AnimeThemes.moe](https://animethemes.moe/)** y **[AniList](https://anilist.co/)** — Proyectos independientes y de código abierto dedicados al anime que ofrecen catálogos estructurados y streams `OP`/`ED` sin créditos.

# Referencia Completa de Características y Capacidades Técnicas — DMD Media Showcase

🇬🇧 [English](FEATURES_REFERENCE.md) | 🇫🇷 [Français](FEATURES_REFERENCE_FR.md) | 🇪🇸 Español

## Índice

- [✨ Características Principales](#-características-principales)
- [Ejemplo Rápido de Verificación](#ejemplo-rápido-de-verificación)

---

## ✨ Características Principales

- **4 Dominios Showcase y Cadenas Multifuente Configurables (`games`, `movies`, `series`, `anime`)**:
  - **Retro & Arcade Games (`55+` / `66` Sistemas Canónicos)**: Placas Arcade (`MAME`, `CPS-1/2/3`, `Neo-Geo`, `NAOMI`, `Atomiswave`, `Model 2/3`), Consolas, Portátiles y Microordenadores impulsados por **4 fuentes independientes seleccionables**:
    1. **`igdb`** (`IGDB API v4` mediante OAuth2 gratuito de Twitch — más de 200 plataformas, búsqueda instantánea por acrónimos/alias con `alternative_names`, muestreo aleatorio por offset, carátulas/artworks y tráilers).
    2. **`screenscraper`** (`ScreenScraper` — wheels/marquees recortados, capturas pixel-art, vídeos cortos `.mp4`, con detección automática de cuota/sobrecarga HTTP-200 en texto plano y disyuntor de enfriamiento).
    3. **`arcadeitalia`** (scraper HTTPS sin clave de referencia para MAME/CPS/Neo-Geo/NAOMI con alias integrados que resuelven `sf2x`, `3s`, `kof98`, `garou` en una sola petición).
    4. **`libretro_wikidata`** (fuente principal sin clave para consolas/portátiles/microordenadores que combina Wikidata SPARQL, `libretro-thumbnails` verificados, sinopsis localizadas de Wikipedia y vídeos de Archive.org).
  - **Movies**: Cine Clásico y Taquillazos (`tmdb_movies` $\to$ `itunes_movies` sin clave).
  - **TV Series**: Series de Culto y Modernas (`tmdb_series` $\to$ `tvdb_series` $\to$ `tvmaze` sin clave).
  - **Anime / Manga**: Openings (`OP`), Endings (`ED`) sin créditos y Tráilers (`jikan` + `AnimeThemes` $\to$ `anilist` sin clave).
- **Prioridad Multifuente en Caliente y Agregación Cruzada (`source_policies`)**:
  - Reordene la prioridad (`#1 Primaria -> #2 Secundaria -> #3 Terciaria -> ...`) y active/desactive fuentes por dominio en vivo desde el Panel Web (**Vista General** y **Claves API y Scrapers**), persistido en `./data/server_config.json`. Cuando una fuente devuelve `0` resultados, agota el tiempo de espera, entra en enfriamiento o no soporta el sistema solicitado, la búsqueda pasa de forma determinista a la siguiente fuente habilitada.
  - Elija por dominio entre **`enrich_missing` (Agregación Multifuente, por defecto)** — donde la fuente Primaria resuelve la identidad canónica y los alias (p. ej. `IGDB` resolviendo `"sf2x"` en `cps2` $\to$ `"Super Street Fighter II Turbo"` / `ssf2t`) y `CandidateAggregator` ejecuta un enriquecimiento secundario acotado (`<= 3.0s`) para obtener marquees/wheels DMD, capturas pixel-art, flujos directos `.mp4`/`.webm`/`.m4v` y sinopsis localizadas con atribución combinada transparente (`source_used="igdb+screenscraper"`, `"igdb+arcadeitalia"`, `"tmdb_movies+itunes_movies"`) — y **`fallback_only` (Respaldo Estricto)**.
- **Referenciales Dinámicos Consolidados**: Expone catálogos de categorías localizados (`fr`, `en`, `es`, `de`, `it`) e independientes del scraper (`GET /api/v1/{domain}/filters?lang=es` y MQTT `dmd_showcase/catalog/{domain}/referential`) con relación `Sistema -> Géneros y Décadas compatibles`.
- **Streaming Principal `MQTT + TCP` (HTTP `DMDZ` v2 / `DMDS` Sin Pérdidas `:8890`) y Soporte UDP Pasivo `DMDF` (`:4210`)**:
  - **Plano de Control MQTT (`:1883`) + Plano de Datos `:8890` Unificado Sin Pérdidas (`MQTT+TCP` por defecto, `codec=dmdz2`)**: Los Modelos 1 (`ArcadeMatrix` ESP32 / ESP32-S3 / `ArcadeMatrix_RPi`) y 2A (`supports_local_card: true`) combinan el broker MQTT 3.1.1 integrado sin configuración (`config`, `ready`, `start_card`, `stop_stream` con `retain=True` + `LWT` y conmutación automática HTTP `/config + /next` en el mismo turno) con streaming HTTP `1.1` `Content-Length` (`GET /api/v1/{domain}/stream/{item_id}.rgb565.stream?purge={true|false}&codec=dmdz2` + limpieza idempotente `DELETE`) — **`esp32dev`** (`0` PSRAM: descarga `.dmdz2.stream` sin pérdidas en su tarjeta SD `25 MHz` `/cache/showcase_live.dmdz` abierta con `O_TRUNC` durante la Ficha Informativa de la Fase 1, cierra el socket TCP para `0` tráfico Wi-Fi en reproducción, decodifica localmente mediante un anillo SPSC de `8.448–9.216 B` con señalización del consumidor hacia el lienzo `SRAM1` Cero-Copia, mantiene el último cuadro en `StreamEndHold` y elimina `/cache/showcase_live.dmdz` con `sd.remove` al salir/interrumpirse), **`ESP32-S3`** (`8 MB` PSRAM, estrictamente `0` E/S en tarjeta SD incluso sin tarjeta SD insertada: precarga `.dmdz2.stream` `<= 4 MB` en PSRAM durante la Ficha Informativa para `0` tráfico Wi-Fi en reproducción, o transmite flujos HD `256x64` extensos por un anillo SPSC PSRAM de `1 MB`), y **`ArcadeMatrix_RPi`** (precarga `.dmdz2.stream` sin pérdidas directamente en RAM).
  - **Por qué `DMDZ` v2 Sin Pérdidas + `MQTT + TCP` es el Transporte Recomendado por Defecto**: Conserva al 100 % la colorimetría True-RGB565 `16 bits` HUB75 (`dmd_gif_converter` `>= 8.0.13`) sin cuantización con pérdida ni desenfoque temporal; elimina toda contención Wi-Fi / `lwIP` durante la reproducción mediante cola SD paralela a la Ficha (`esp32dev`) y precarga PSRAM (`ESP32-S3`); evita las pérdidas NAT UDP en VMs de Docker Desktop / Rancher Desktop; y utiliza identificadores `item_id` compactos sin colisiones (`pkg_<domain>_<12hex>`, `<= 24` caracteres). Telemetría en vivo de transporte (`MQTT+TCP`, `HTTP`, `UDP-PASSIVE`, `MQTT+UDP` heredado opcional) y fuente por ranura (`playing_source`, `ready_source`, `standby_source`, `preparing_source`).
- **Protocolo Consume-Once Estricto y Pipelining `N+1` en Segundo Plano**:
  - Registra cada título mostrado en `./data/seen_history.json` (cero repeticiones hasta agotar el catálogo).
  - Prepara el elemento `N+1` en segundo plano en cuanto el elemento `N` muestra su ficha (`start_card`) y elimina del disco los archivos consumidos al completarse el stream HTTP `DMDZ`/`DMDS` (`?purge=true`), mediante `DELETE /api/v1/{domain}/stream/{item_id}.rgb565.stream`, o con `stop_stream` / `stream_eof`.
- **Perfiles ESP32 Pasivos Gestionados en el Servidor (`dmd_profiles.json`) y Cola Bajo Demanda**:
  - Soporta DMDs multimotores completos (`ArcadeMatrix`, Modelo 1) y receptores híbridos gestionados en el servidor (Modelo 2A, `MQTT+TCP`) **además de** receptores pasivos UDP `:4210` `DMDF` ultramínimos opcionales (**Modelo 2B**, ~180 líneas C++, cero UI, cero PSRAM en `ESP32_STD`, `supports_local_card: false`, `UDP-PASSIVE` donde incluso la Ficha Informativa de la Fase 1 se renderiza en el stream RGB565) configurados en `./data/dmd_profiles.json`.
  - Búsqueda de catálogo localizada (`GET /api/v1/{domain}/search`), cola prioritaria asíncrona por DMD (`POST /api/v1/clients/{dmd_id}/queue/async`, `enqueue_next` / `play_now` con `fallback_query` opcional), controles en vivo `Skip` / `Pause` / `Resume` / `Stop` e integración **`FrontendSync`** (aislamiento `{dmd_id}_sync`, `mark_seen: false` y terminación instantánea de los `1..N` árboles de procesos de conversión mediante `DELETE /api/v1/clients/{dmd_id}/queue` al salir del juego en Recalbox / Batocera / RetroPie / RetroBat / LaunchBox / Playnite).
- **Caché Persistente de Conversiones On-Demand y Vaciado en 1 Clic**:
  - Caché en disco persistente opcional (`Panel de Administración -> 2. Runtime, Workers y Límites de Vídeo -> Caché Persistente de Conversiones On-Demand`) indexada por **`(Sistema + Juego + Resolución del Panel + Estilo de Tarjeta/Vídeo)`** con cuota máxima configurable (MB) para arranque instantáneo (`0 ms`, vaciado en 1 clic con `POST /api/v1/cache/on-demand/evict`).
- **Impulsado por `dmd_gif_converter` (`>= 8.0.13`)**: Encuadre de vídeo ortogonal (`auto_action` IA Let Me Handle It, `panorama`, `center_crop`), colorimetría LED HUB75 (`auto` Smart Color Boost IA, `pixel_art`, `anime`, `cinema`), reescalado Lanczos + `unsharp` y **panoramas zoom-to-cover uniformes deterministas** sin bandas negras — **YOKO** (`128x32`, `128x64`, `256x64`) desplazándose de **arriba a abajo**, y **TATE** (`64x128`, `32x128`) desplazándose de **izquierda a derecha**.
- **Bóveda de Credenciales de 3 Niveles y Redacción Automática de Logs HTTP**: Resuelve credenciales en `1. Panel Web server_config.json` $\to$ `2. .env / docker-compose` $\to$ `3. Bóveda nativa C compilada en CI/CD (_prod_vault)`, protegida por `SecretRedactingLogFilter` (`httpx`/`httpcore` fijados en `WARNING`) para que claves API, secretos OAuth y contraseñas en URL nunca se filtren a los logs del contenedor.
- **Notificación de Nuevas Versiones según el Sistema Operativo**: Comprobación integrada ligera (`GET /api/v1/system/update-check`) que muestra un aviso discreto en la Web UI cuando existe una nueva versión oficial en GitHub Releases para su entorno activo (`macOS .dmg`, `Windows .zip`, `Linux .tar.gz` o `Docker`).
- **Batch Scraper GIF `RGB888` en Streaming y Paquetes Offline ArcadeMatrix (Pestaña #7)**:
  - **Listas de Reloj por Filtros Aleatorios (`random_filter`)**: Extraiga `1..10.000` títulos únicos en `games`, `movies`, `series` y `anime` mediante **burbujas seleccionables con 1 clic** (Sistemas, Géneros y Décadas filtrados dinámicamente) y los **iconos visuales de renderizado DMD del Studio** tanto para la composición **a la carta** (`Full Showcase`, `Video Only`, `Poster Only`, `Marquee Only`, `Card + Description`, `Description Only`, `Screenshot Only` o `Custom`) como para los 5 diseños de Card pixel-art, duración máxima de vídeo configurable entre `2s` y **`120s` máx.**, y encuadre IA `LetMeHandle` + realce de color LED. Clasifica automáticamente los `.gif` `RGB888` de 24 bits en carpetas planas (`<system>_<genre>`, p. ej. `snes_platformer`, `megadrive_fighting`, `neogeo_run&gun`) generando `index.txt` y `playlists.json`.
  - **Sincronización In-Game Offline Recalbox / Batocera (`recalbox_gamelist`)**: Cargue uno o varios archivos `gamelist.xml` para exportar `showcase/<system>/<rom>.gif` (`showcase_tate/<system>/<rom>.gif` en TATE) junto con marquees `pixelcade/<system>/<rom>.png` no entrelazados para una sincronización Showcase In-Game Offline en `0 ms` sobre `ArcadeMatrix` (ESP32/S3) y `ArcadeMatrix_RPi`.
  - **Streaming Directo a Carpeta en Segundo Plano (`0` Almacenamiento en Servidor / `0` Saturación `tmpfs` Docker)**: Escribe cada `.gif` directamente en la carpeta de PC / tarjeta SD elegida mediante un `Web Worker` dedicado + `SSE` + `AudioContext` subaudible (continúa sin pausas al cambiar de pestaña del navegador, con respaldo universal `stream.zip` `ZIP_STORED` en `O(1)` RAM) y elimina (`unlink`) cada archivo temporal tras recibir su `ACK`.

---

## Ejemplo Rápido de Verificación

```bash
# 1. Comprobar el estado del servidor, cadenas multifuente activas, workers y puerto MQTT
curl -s http://localhost:8890/api/v1/health | jq .

# 2. Obtener el referencial consolidado en español para Retro Games (55+ Sistemas -> Géneros y Décadas)
curl -s "http://localhost:8890/api/v1/games/filters?lang=es" | jq '.systems[0], .genres[:3]'
```

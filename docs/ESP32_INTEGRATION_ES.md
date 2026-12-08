# Guía de Integración ESP32 y Receptor Pasivo — DMD Media Showcase Server

🇬🇧 [English](ESP32_INTEGRATION.md) | 🇫🇷 [Français](ESP32_INTEGRATION_FR.md) | 🇪🇸 Español

[![Telegram Community](https://img.shields.io/badge/Telegram-Join%20Community-2CA5E0?style=for-the-badge&logo=telegram&logoColor=white)](https://t.me/+DrSdAO8UMUViNmE0)
[![Ko-fi](https://img.shields.io/badge/Ko--fi-Support%20Project-FF5E5B?style=for-the-badge&logo=ko-fi&logoColor=white)](https://ko-fi.com/red1l)

---

**DMD Media Showcase Server** soporta tres topologías complementarias de integración para paneles LED HUB75 basados en **ESP32 y ESP32-S3**. El **Modelo 1** (DMD Multimotor controlado por el cliente, ej. `ArcadeMatrix` ESP32 / ESP32-S3 / `ArcadeMatrix_RPi`) y el **Modelo 2A** (Receptor Híbrido gestionado por el servidor, `supports_local_card: true`) combinan el **plano de control MQTT `:1883`** (`config`/`hello`, `ready` retenido, `start_card` — con recuperación automática en el mismo turno **`MQTT -> HTTP (/config + /next)`** y carátulas binarias HTTP `.rgb565`) con **Streaming Unificado 100 % Sin Pérdida True-RGB565 de 16 Bits `DMDZ` v2 (`codec=dmdz2`) por HTTP `1.1` `Content-Length` en `:8890` (`MQTT+TCP` por defecto)**: `GET /api/v1/{domain}/stream/{item_id}.rgb565.stream?purge={true|false}&codec=dmdz2` (+ limpieza `DELETE`), puesto en cola en la tarjeta SD local de `25 MHz` (`/cache/showcase_live.dmdz`) durante la Ficha Informativa en placas `esp32dev` sin PSRAM (`0` tráfico Wi-Fi durante la reproducción + anillo SPSC de `8.448 B` + lienzo `SRAM1` Cero-Copia) y transmitido 100 % en PSRAM Octal (`<= 4 MB` precargados durante la Ficha, o anillo SPSC PSRAM de `1 MB` para clips HD `256x64`) en `ESP32-S3`, mientras que el **Modelo 2B** (`supports_local_card: false`) ofrece un receptor opcional ultramínimo (~180 líneas de C++) **100 % Pasivo UDP `:4210` `DMDF`** (`UDP-PASSIVE`).

> [!IMPORTANT]
> **Por Qué `MQTT + TCP` con Streaming HTTP `Content-Length` `DMDZ` v2 Sin Pérdida (`codec=dmdz2`) y Recuperación Unificada 1:1 en Paridad RPi es la Arquitectura por Defecto y Recomendada para los Modelos 1 y 2A**
> 1. **Cero Pérdidas NAT UDP en VMs de Docker / Rancher Desktop, IPs Candidatas de Pares y Respaldo `MQTT -> HTTP` en el Mismo Turno**: El tráfico entrante TCP `:8890` atraviesa de forma nativa todos los puentes de contenedores y el NAT de la VM anfitriona sin bloqueos de retorno UDP, entregando un único stream HTTP `1.1` `Content-Length` determinista (`GET /api/v1/{domain}/stream/{item_id}.rgb565.stream?purge={true|false}&codec=dmdz2`). Las IPs candidatas de pares de la WebUI resuelven discrepancias NAT en puentes Docker/Rancher Desktop, y si MQTT `:1883` falla o expira, Core 0 recurre de forma transparente a `POST /api/v1/{domain}/config` + `GET /api/v1/{domain}/next` **dentro del mismo turno de rotación**.
> 2. **Protocolo de Recuperación Unificado 1:1 en Paridad RPi, JSON Filtrado en Flujo sin Límite y Carátula Binaria `.rgb565`**: La puerta `turn_evaluated` (`800 ms` activo / `250 ms` tibio) cede limpiamente el turno de rotación multimotor (`0` pantalla negra, manteniendo brevemente el estado si se reprodujeron `0` elementos en el turno), analiza cargas MQTT `ready` retenidas mediante un parser JSON filtrado en flujo con **cero límite de tamaño de payload MQTT**, y descarga la minicarátula por HTTP binario `GET /api/v1/{domain}/poster/{item_id}.rgb565` en Core 0 (liberada justo tras `StreamBlank` al entrar en la Fase 2).
> 3. **Auditoría Exacta de Memoria en `esp32dev` (`0 KB` PSRAM — `>= 20 KB` de DRAM Libre para Wi-Fi/LwIP y HUB75 CIE-1931 de 8 Bits Preservado)**: En placas `esp32dev` sin PSRAM (`128x32` con profundidad completa **HUB75 CIE-1931 de 8 bits**), **`36,0 KB` de DRAM interna 8-bit libre + `8,0 KB` de `CanvasBufferedSurface` en `SRAM1` = `44,2 KB` totales**. Al descargar `.dmdz2.stream` en `/cache/showcase_live.dmdz` sobre la tarjeta SD de `25 MHz` durante la Ficha (`4,5–17 s`), cerrar el socket TCP (`0` `pbuf`s `lwIP` durante la reproducción) y decodificar **cero-copia en sitio en Core 1 mediante `ScopedCanvasGuard`** desde un **anillo SPSC de `8.448 B` (`> 8.195 B` máx. `FRAME_RAW`)**, se preservan **`>= 20 KB` de DRAM interna libre** permanentemente para `esp_wifi` / `lwIP` con cero fluctuaciones Wi-Fi.
> 4. **Un Único Archivo Servidor `.dmdz2.stream` Pre-Codificado y 2 Rutas Cliente Limpias (Cola SD en `esp32dev` vs 100 % PSRAM en `ESP32-S3`)**:
>    - **En el Servidor (`dmd_gif_converter` `v8.0.13` + `DMDZ` v2)**: Restaura el realce de colorimetría y nitidez LED HUB75 original (`STREAM_PIPELINE_VERSION = "led_boost_dmdz_v2"`) y pre-codifica **un único** archivo `.dmdz2.stream` True-RGB565 de 16 bits 100 % sin pérdida (`FRAME_DELTA`, `FRAME_SCROLL`, `FRAME_KEY`, `FRAME_SCROLL_2D`, `FRAME_RAW` — `0` cuantización de paleta, `0` desenfoque por dithering temporal, `0` aplazamientos de preparación en segundo plano).
>    - **`esp32dev` (`0` PSRAM — Cola SD `25 MHz` Autolimpiable)**: Core 0 abre `/cache/showcase_live.dmdz` (`MediaShowcaseBase`) o `/cache/showcase_sync.dmdz` (`FrontendSyncEngine`) con `O_TRUNC` (`ScopedSdCacheFile`), descarga `.dmdz2.stream` (`?purge=false&codec=dmdz2`) durante la Ficha (en bloques `SdLockGuard` de `2 KB`), cierra el socket TCP al completarse (`0` tráfico Wi-Fi durante la reproducción; o alterna `4 KB` TCP->SD / `2 KB` SD->SPSC en clips gigantes), alimenta bloques SD de `1.024 B` hacia un anillo SPSC de `8.448–9.216 B` con señalización lock-free de recarga del consumidor (`shouldRefillSpscRing()` + watchdog de progreso de `5.000 ms`), congela el último fotograma en `Phase::StreamEndHold` (`0` destello de Card vacía sin carátula), elimina de forma determinista (`sd.remove`) el archivo `.dmdz` al finalizar, ante errores, cesión `WebUiYield` o rotación (`0` archivos residuales en microSD), y purga en el servidor mediante `DELETE /api/v1/{domain}/stream/{item_id}.rgb565.stream` (mostrando limpiamente solo la Ficha si no hay tarjeta SD montada).
>    - **`ESP32-S3` (`8 MB` PSRAM Octal — 100 % PSRAM, Estrictamente `0` E/S Tarjeta SD)**: Jamás toca la tarjeta microSD (opera de forma idéntica incluso sin tarjeta SD insertada), igual que `ArcadeMatrix_RPi` y `GifEngine` — precarga `.dmdz2.stream` (`<= min(4 MB, freePsram - 1,5 MB)`) directamente en PSRAM durante la Ficha (+ hasta `1.200 ms` de margen final), cierra el socket TCP (`0` Wi-Fi durante la reproducción a `24–30 FPS`, memoria liberada al salir), o reserva un **anillo SPSC PSRAM de `1 MB`** (`MALLOC_CAP_SPIRAM`) prellenado durante la Ficha desde el socket HTTP ya abierto para clips HD `256x64` gigantes (`> 4 MB` hasta `16+ MB`).
> 5. **Sockets LwIP Puros Cero-`TIME_WAIT` (`SO_LINGER {1, 0}`) e Identificadores `item_id` Compactos sin Colisión (`<= 24` caracteres)**: Tanto la sesión MQTT `:1883` como los sockets `:8890` cierran con `SO_LINGER {1, 0}` (`0` acumulación de PCB `TIME_WAIT` de 120 s), y cada paquete preparado emplea `pkg_<domain>_<12hex>` (`<= 24` caracteres).

---

## Índice

- [1. Visión General y Comparación de las 3 Topologías de Integración ESP32](#1-visión-general-y-comparación-de-las-3-topologías-de-integración-esp32)
- [2. Coreografía FreeRTOS de Doble Núcleo e Invariantes DMA HUB75](#2-coreografía-freertos-de-doble-núcleo-e-invariantes-dma-hub75)
- [3. Secuenciación Completa de Tareas, Estados de Espera y Recuperación por Watchdog](#3-secuenciación-completa-de-tareas-estados-de-espera-y-recuperación-por-watchdog)
- [4. Implementaciones C++ ESP32 de Referencia (`MQTT+TCP` por defecto y UDP Pasivo `DMDF`)](#4-implementaciones-c-esp32-de-referencia-mqtttcp-por-defecto-y-udp-pasivo-dmdf)
- [5. Referencia API REST y MQTT: Idioma (`lang`), Búsqueda Filtrada, Cola Bajo Demanda y `FrontendSync`](#5-referencia-api-rest-y-mqtt-idioma-lang-búsqueda-filtrada-cola-bajo-demanda-y-frontendsync)

---

## 1. Visión General y Comparación de las 3 Topologías de Integración ESP32

### Modelo 1 — DMD Multimotor Controlado por el Cliente (`config_source: "client"`, `MQTT+TCP` por defecto)

Diseñado para firmwares avanzados donde el ESP32 gestiona su propia rotación local de pantallas (`Clock`, `Weather`, `Scoreboard`, `AudioSpectrum`, `RetroGames`, `Movies`, `Series`, `Anime`), su pila de preempción (`DisplayArbiter`) y su propia WebUI integrada.

- **Autoridad de Configuración e IPs Candidatas de Pares**: La WebUI del ESP32 consulta dinámicamente `GET /api/v1/{domain}/filters?lang={ui_lang}` para poblar sus listas desplegables localizadas, guarda los filtros localmente, registra IPs candidatas de pares para entornos NAT Docker/Rancher Desktop y publica su configuración retenida en `dmd_showcase/clients/{dmd_id}/config` (`retain=True`).
- **Recuperación Unificada 1:1 en Paridad RPi y Streaming `DMDZ` v2 Sin Pérdida**: Core 0 (`ShowcaseWkr`) evalúa el slot `ready` retenido dentro de una puerta `turn_evaluated` de `800 ms / 250 ms` usando un parser JSON filtrado en flujo sin límite de tamaño (con respaldo automático en el mismo turno a `POST /api/v1/{domain}/config` + `GET /api/v1/{domain}/next`, enviando `include_poster: showPoster`, si MQTT `:1883` no responde), reclama el título (`start_card`), cierra MQTT con `SO_LINGER {1, 0}` y descarga `GET /api/v1/{domain}/poster/{item_id}.rgb565` (liberado en Core 0 tras `StreamBlank`). La Fase 2 se adapta automáticamente a la arquitectura de memoria compartiendo el 100 % del reproductor (`ShowcaseStreamPlayer`) con `FrontendSyncEngine`:
  - **`esp32dev` (`0` PSRAM — Cola SD `25 MHz`)**: Descarga `GET /api/v1/{domain}/stream/{item_id}.rgb565.stream?purge=false&codec=dmdz2` en `/cache/showcase_live.dmdz` durante la Fase 1 Card, cierra TCP (`0` tráfico Wi-Fi durante la reproducción) e inyecta bloques SD de `1 KB` en un anillo SPSC sin bloqueo de `8.448 B`, mientras Core 1 decodifica `DMDZ` v2 sin pérdida cero-copia en sitio dentro de `CanvasBufferedSurface` bajo `ScopedCanvasGuard`.
  - **`ESP32-S3` (PSRAM Octal — 100 % PSRAM, `0` Tarjeta SD)**: Precarga `.dmdz2.stream` (`<= 4 MB`) en PSRAM Octal durante la Fase 1 Card (`?purge=false&codec=dmdz2` -> `0` tráfico Wi-Fi durante la reproducción a `24–30 FPS`), o reserva un **anillo SPSC PSRAM de `1 MB`** (`MALLOC_CAP_SPIRAM`) prellenado durante la Card para clips HD `256x64` gigantes (`> 4 MB`), purgando después vía MQTT `stop_stream` o HTTP `DELETE`.
- **Comportamiento en Rotación**: Cuando llega el turno de un motor Showcase y `ready` es `false`, los sistemas multimotor mantienen brevemente el estado (`2,5 s` preparando / `1,5 s` desconectado cuando se reprodujeron `0` elementos en el turno, interrumpible en `50 ms`) antes de ceder limpiamente el turno al siguiente motor local (`Clock`, `Weather`, etc.), eliminando ciclos frenéticos de `720 ms` y pantallas negras.
- **Implementación de Referencia en Producción (`ArcadeMatrix` — Diseño Modular de Responsabilidad Única)**:
  - Orquestador de Motores Showcase y Descriptores: [`src/engines/MediaShowcaseEngines.h`](https://github.com/red77290/ArcadeMatrix/blob/main/src/engines/MediaShowcaseEngines.h) / [`src/engines/MediaShowcaseEngines.cpp`](https://github.com/red77290/ArcadeMatrix/blob/main/src/engines/MediaShowcaseEngines.cpp)
  - Fuente Píxel UTF-8 en Core 1, Pixel-Art de Espera y Diseños Adaptativos de Card: [`src/engines/showcase/ShowcaseCardRenderer.h`](https://github.com/red77290/ArcadeMatrix/blob/main/src/engines/showcase/ShowcaseCardRenderer.h) / [`src/engines/showcase/ShowcaseCardRenderer.cpp`](https://github.com/red77290/ArcadeMatrix/blob/main/src/engines/showcase/ShowcaseCardRenderer.cpp)
  - Orquestador de Streaming Core 0 Unificado (Cola SD `esp32dev` + 100 % PSRAM `ESP32-S3`) y Presentador Core 1 Zero-Copy `ScopedCanvasGuard` (compartidos 1:1 por `MediaShowcaseBase` y `FrontendSyncEngine` / `InGameShowcaseEngine`): [`src/engines/showcase/ShowcaseStreamPlayer.h`](https://github.com/red77290/ArcadeMatrix/blob/main/src/engines/showcase/ShowcaseStreamPlayer.h) / [`src/engines/showcase/ShowcaseStreamPlayer.cpp`](https://github.com/red77290/ArcadeMatrix/blob/main/src/engines/showcase/ShowcaseStreamPlayer.cpp)
  - Lector HTTP `1.1` `Content-Length` `DMDZ` v2 Cero-Heap y Limpieza `DELETE`: [`src/core/net/DmdzStreamClient.h`](https://github.com/red77290/ArcadeMatrix/blob/main/src/core/net/DmdzStreamClient.h) / [`src/core/net/DmdzStreamClient.cpp`](https://github.com/red77290/ArcadeMatrix/blob/main/src/core/net/DmdzStreamClient.cpp)
  - Socket MQTT 3.1.1 LwIP con Filtrado en Flujo y Cierre `SO_LINGER {1, 0}`: [`src/core/net/RawMqttSocket.h`](https://github.com/red77290/ArcadeMatrix/blob/main/src/core/net/RawMqttSocket.h) / [`src/core/net/RawMqttSocket.cpp`](https://github.com/red77290/ArcadeMatrix/blob/main/src/core/net/RawMqttSocket.cpp)
  - Decodificador en Sitio True-RGB565 de 16 Bits `DMDZ` v2 100 % Sin Pérdida: [`src/core/drawing/DmdzStreamDecoder.h`](https://github.com/red77290/ArcadeMatrix/blob/main/src/core/drawing/DmdzStreamDecoder.h) / [`src/core/drawing/DmdzStreamDecoder.cpp`](https://github.com/red77290/ArcadeMatrix/blob/main/src/core/drawing/DmdzStreamDecoder.cpp)

---

### Modelo 2A — Receptor Híbrido Gestionado por el Servidor (`config_source: "server"`, `supports_local_card: true`, `MQTT+TCP` por defecto)

Diseñado para paneles Showcase dedicados que desean mantener el desplazamiento de texto local a 60 FPS en el ESP32 **sin** incorporar WebUI local, lógica de catálogos ni esquemas de filtros en NVS.

- **Anuncio de Hardware Ligero**: Al arrancar, el ESP32 publica un mensaje retenido mínimo en `dmd_showcase/clients/{dmd_id}/hello` (`retain=True`) anunciando únicamente su geometría e IP LAN (`width`, `height`, `config_source: "server"`, `supports_local_card: true` e idioma base `lang`).
- **Perfiles Centralizados Persistentes (`./data/dmd_profiles.json`)**: Todas las listas de reproducción (`games`, `movies`, `series`, `anime`), categorías (`systems`, `genres`, `decades`), ajustes de encuadre/colorimetría IA (`video_mode`, `color_boost`) y el idioma del contenido emitido (`lang`) se configuran en el **Panel Web de Showcase** (`http://dmdmediashowcase.local:8890/`) y se guardan en `./data/dmd_profiles.json`.
- **Renderizado Híbrido**: El ESP32 dibuja localmente la **Fase 1 (Ficha Informativa)** a 60 FPS (minicarátula desde `/api/v1/{domain}/poster/{item_id}.rgb565` + insignia de color + sinopsis fluida recibida vía `ready` o `dmd_showcase/clients/{dmd_id}/command` `play_card`, confirmada con `start_card`) y reproduce la **Fase 2 (Panoramas + Vídeo)** mediante HTTP `1.1` `Content-Length` `DMDZ` v2 sin pérdida (`GET /api/v1/{domain}/stream/{item_id}.rgb565.stream?purge=true&codec=dmdz2`, o `?purge=false&codec=dmdz2` al precargar durante la Card + `stop_stream` / `DELETE`, con soporte opcional `mqtt_udp` `start_stream`).

---

### Modelo 2B — Receptor Framebuffer 100 % Pasivo Gestionado por el Servidor (`config_source: "server"`, `supports_local_card: false`, `UDP-PASSIVE`)

Diseñado para montajes ultramínimos y sin mantenimiento (`ESP32_STD` WROOM-32 **sin PSRAM** o `ESP32-S3`) en **~180 líneas de C++** — **cero WebUI, cero fuentes tipográficas, cero parser JSON y cero librería MQTT necesaria**.

- **Descubrimiento Cero-Configuración**: El ESP32 se anuncia mediante un heartbeat HTTP periódico `POST /api/v1/clients/hello` (o MQTT `dmd_showcase/clients/{dmd_id}/hello`), o incluso **sin ningún tráfico saliente** configurando una IP LAN estática con `always_stream_udp: true` en `./data/dmd_profiles.json`.
- **Stream 100 % Renderizado en el Servidor**: Con `supports_local_card: false`, el servidor Showcase renderiza **incluso la Ficha Informativa de la Fase 1** (minicarátula + insignia coloreada + título + año + puntuación + sinopsis localizada en desplazamiento) directamente dentro del stream RGB565 y envía fragmentos UDP `DMDF` (`<= 1408 B` útiles) hacia el puerto `:4210`.
- **Control en Vivo Instantáneo**: Las acciones `Skip`, `Pause`, `Resume`, `Stop` y `Play Now` (`FrontendSync`) se ejecutan **100 % en el servidor**, conmutando el hilo `FfmpegUdpClockStreamer` hacia `:4210` en `< 50 ms`.

---

### Tabla Comparativa de las 3 Topologías

| Criterio | Modelo 1: Controlado por Cliente (`ArcadeMatrix`) | Modelo 2A: Híbrido Gestionado por Servidor | Modelo 2B: Receptor UDP 100 % Pasivo |
| :--- | :--- | :--- | :--- |
| **Anuncio y Transporte** | `config_source: "client"` (`MQTT+TCP` + respaldo HTTP `/config+/next` en el mismo turno) | `config_source: "server"`, `supports_local_card: true` (`MQTT+TCP` por defecto) | `config_source: "server"`, `supports_local_card: false` (`UDP-PASSIVE` `:4210`) |
| **Almacenamiento de Filtros** | Flash ESP32 (`config.json`) | Servidor (`./data/dmd_profiles.json`) | Servidor (`./data/dmd_profiles.json`) |
| **Complejidad Firmware / UI** | OS Multimotor completo + WebUI | ~300 líneas C++ (MQTT puro + HTTP `DMDZ` v2 + Fuente) | **~120–180 líneas C++** (Cero UI, Cero Fuentes, Cero JSON) |
| **Fase 1 (Ficha Informativa)** | Local 60 FPS en Core 1 + carátula binaria HTTP `.rgb565` | Local 60 FPS en Core 1 + carátula binaria HTTP `.rgb565` | **Renderizada por el servidor en el stream UDP RGB565** |
| **Fase 2 (Panoramas + Vídeo)** | **`DMDZ` v2 sin pérdida (`esp32dev` cola SD `25 MHz`; `ESP32-S3` precarga PSRAM `<= 4 MB` / anillo PSRAM `1 MB`)** | **HTTP `1.1` `Content-Length` `DMDZ` v2 sin pérdida (`?purge=true&codec=dmdz2`)** | **UDP Pasivo `DMDF` (`:4210`)** |
| **Consumo RAM (`128x32`)** | **`esp32dev`: Lienzo `SRAM1` Cero-Copia + anillo SPSC `8.448 B` (`>= 20 KB` DRAM Wi-Fi libre); `S3`: PSRAM `<= 4 MB` / anillo `1 MB`** | `2–6 KB` carátula + `8 KB` lienzo / decodificación `DMDZ` v2 | **`8 KB` simple (`16 KB` ping-pong) — `0 B` carátula/JSON** |
| **Soporte `ESP32_STD` (`esp32dev` Sin PSRAM)** | **Cualificado (`128x32` a profundidad HUB75 CIE-1931 de 8 bits, `20–25 FPS` desde SD, `64x64`, `128x64`)** | Cualificado (`128x32` a `128x64`) | **Cualificado (`128x32` hasta `256x64` buffer simple)** |
| **Carga CPU Core 0 / Core 1** | Mínima (`0` RX Wi-Fi en lectura SD o PSRAM precargada; decodificación en sitio Core 1) | Baja (decodificación HTTP `DMDZ` v2) | **Mínima (puro `memcpy` UDP no bloqueante)** |
| **Respuesta `Skip` / `Pause` / `Play Now`** | Cola prioritaria (`N+1`) o MQTT `.../command` | Vía MQTT `.../command` (`play_card` / `skip`) | **Instantánea (`< 50 ms`) directo en el streamer `DMDF`** |

---

## 2. Coreografía FreeRTOS de Doble Núcleo e Invariantes DMA HUB75

Los paneles LED HUB75 carecen de controlador de memoria propio: el periférico I2S/LCD DMA del ESP32 debe barrer continuamente los planos de bits PWM desde la SRAM interna. Cualquier ráfaga de interrupciones Wi-Fi, reserva dinámica de memoria o bloqueo por mutex en el núcleo de renderizado provoca parpadeos visibles.

Para garantizar **60 FPS constantes** (`16,67 ms` por fotograma), la arquitectura impone un aislamiento estricto entre ambos núcleos:

- **Core 0 (`PRO_CPU` — Worker de Red y Almacenamiento `ShowcaseWkr`)**:
  - Ejecuta la pila Wi-Fi / LwIP, la resolución mDNS (`dmdmediashowcase.local`), las IPs candidatas de pares de la WebUI y las E/S SPI SD `25 MHz` con bloqueos cortos (`esp32dev` únicamente).
  - **Modelos 1 y 2A (`MQTT+TCP` por defecto + Recuperación HTTP en el Mismo Turno)**: Lanza `ShowcaseWkr` task-first, evalúa `ready` retenido mediante un parser JSON MQTT filtrado en flujo sin límite de tamaño (o recurre en el mismo turno a `POST /api/v1/{domain}/config` + `GET /api/v1/{domain}/next`), publica `start_card`, cierra MQTT con `SO_LINGER {1, 0}` y descarga `GET /api/v1/{domain}/poster/{item_id}.rgb565` (liberado en Core 0 justo tras `StreamBlank`). Durante la Fase 1/2:
    - **`esp32dev` (`0` PSRAM — Cola SD Local `25 MHz`)**: Abre `GET /api/v1/{domain}/stream/{item_id}.rgb565.stream?purge=false&codec=dmdz2` al inicio de la Card, escribe bloques de `2 KB` en `/cache/showcase_live.dmdz` bajo `SdLockGuard` breves mientras se desplaza la Card, **cierra de inmediato el socket TCP en cuanto alcanza `Content-Length`** (`0` tráfico Wi-Fi y `0` `pbuf`s `lwIP` durante la reproducción de vídeo), y alimenta bloques SD de `1.024 B` hacia un **anillo SPSC sin bloqueo de `8.448 B`** (o alterna `4 KB` TCP->SD / `2 KB` SD->SPSC si un clip gigante supera la duración de la Card).
    - **`ESP32-S3` (PSRAM Octal — 100 % PSRAM, `0` Tarjeta SD)**: Abre `GET /api/v1/{domain}/stream/{item_id}.rgb565.stream?purge=false&codec=dmdz2` al inicio de la Card: si `Content-Length <= min(4 MB, freePsram - 1,5 MB)`, precarga todo el `.dmdz2.stream` en PSRAM durante la Card (+ hasta `1.200 ms` de margen final) y cierra el socket TCP (`0` tráfico Wi-Fi durante la Fase 2); si `Content-Length > maxPreloadPsram` (`256x64` HD / clips gigantes hasta `16+ MB`), reserva un **anillo SPSC PSRAM de `1 MB`** (`MALLOC_CAP_SPIRAM`), prellena `1 MB` durante la Card desde el socket HTTP ya abierto y transmite el resto conforme Core 1 decodifica.
  - **Modelo 2B (`UDP-PASSIVE :4210`)**: Ejecuta el heartbeat HTTP `POST /api/v1/clients/hello` y reensambla datagramas **UDP `DMDF`** no bloqueantes (cabecera `<4sHBBH` de `10 bytes` + fragmento `<= 1408 bytes` RGB565LE = `<= 1418 bytes` por paquete UDP, cero fragmentación IP bajo el MTU Wi-Fi de `1500 bytes`).
- **Core 1 (`APP_CPU` — Bucle de Renderizado HUB75 a 60 FPS)**:
  - Controla exclusivamente `IDrawingSurface` / DMA HUB75 a 60 FPS.
  - **Cero Asignación Dinámica, Cero Mutex y Cero E/S de Red o SD**: Jamás invoca `malloc`/`new`/`String`, jamás adquiere `SdLockGuard` ni mutex compartidos con Core 0, y jamás accede a sockets ni archivos SD.
  - **Decodificación Atómica en 1 Tick `ScopedCanvasGuard` Cero-Copia en Sitio (`esp32dev`) / Reproducción desde PSRAM (`ESP32-S3`)**: Como el anillo SPSC de `8.448 B` en `esp32dev` siempre supera el tamaño máximo de un `FRAME_RAW` `128x32` (`8.195 B`), Core 1 decodifica cada fotograma `DMDZ` v2 True-RGB565 de 16 bits sin pérdida de forma atómica en un único tick **directamente en sitio dentro del `CanvasBufferedSurface` `SRAM1` de `8 KB` existente** antes de `blitCanvas565()`, eliminando cualquier segunda asignación `frame565` y cualquier escritura parcial del lienzo.

### Transferencia Lock-Free entre Núcleos: Anillo SPSC Cero-Copia + `ScopedCanvasGuard` vs Ping-Pong

Dos patrones sin mutex conectan de forma segura Core 0 (`HTTP DMDZ` / `SD DMDZ` / `UDP DMDF`) y Core 1 (`60 FPS HUB75`):

1. **`ScopedCanvasGuard` Cero-Copia + Anillo SPSC de Bytes Lock-Free (`ArcadeMatrix` en Producción y Referencia Autónoma en la Sección 4.A)**:
   - Core 0 inyecta bytes secuenciales de `.dmdz2.stream` (desde `/cache/showcase_live.dmdz` autolimpiable abierto con `O_TRUNC` + `sd.remove` en `esp32dev` hacia un anillo SPSC DRAM de `8.448–9.216 B` con señalización de recarga `shouldRefillSpscRing()`, o desde HTTP TCP hacia un anillo SPSC PSRAM de `1 MB` en `ESP32-S3` para clips HD; los clips `<= 4 MB` en `ESP32-S3` se leen directamente desde un búfer PSRAM contiguo con `0` E/S en tarjeta SD).
   - Core 1 marca el ritmo de presentación monotónicamente (`20–30 FPS`), ejecuta `DmdzStreamDecoder` `DMDZ` v2 100 % sin pérdida **en sitio dentro de `CanvasBufferedSurface` (`SRAM1`) / `offscreenCanvas565`**, ahorrando `8.192 B` de DRAM interna en `esp32dev`, y congela el último fotograma de vídeo en `StreamEndHold` durante la purga HTTP `DELETE` y los cambios de motor.
2. **Doble Buffer Ping-Pong `frame565[2]` (`std::atomic<uint8_t> frontIdx` — Modelo 2B UDP `DMDF` en la Sección 4.B)**:
   - Core 0 reensambla los fragmentos `DMDF` en `frame565[backIdx]` mediante `chunkMask` de 64 bits y publica atómicamente `frontIdx` solo cuando llegan todos los fragmentos.

### Auditoría Exacta de Memoria en `esp32dev` (`0 KB` PSRAM) y Matriz de Streaming Cliente

En una placa multimotor **`esp32dev` (`128x32`, `0 KB` PSRAM)** ejecutando **profundidad completa HUB75 CIE-1931 de 8 bits** junto a Wi-Fi, AsyncWebServer, tarjeta SD `25 MHz` y `CanvasBufferedSurface`:
- **Reserva Base**: **`36,0 KB` de DRAM interna 8-bit libre + `8,0 KB` de `CanvasBufferedSurface` en `SRAM1` = `44,2 KB` totales**.
- **Huella del Motor Showcase**: `ScopedCanvasGuard` Cero-Copia (`0 KB` de `frame565` adicional en `128x32` sin rotar) + **`MediaShowcaseBase` compacto de `~1,2 KB`** + pila task-first de **`ShowcaseWkr`** = **`~30 KB` restantes**.
- **Asignación de Streaming**: **Anillo SPSC sin bloqueo de `8.448 B` (`8,25 KB`, `> 8.195 B` máx. `FRAME_RAW`)** + socket TCP cerrado durante la lectura SD -> **`>= 20 KB` de DRAM interna libre preservados permanentemente para los búferes RX de `esp_wifi` / `lwIP`** (`0` bloqueos `pcb->ooseq`, `0` caídas Wi-Fi, `0` fragmentación de heap, `0` degradación de los 8 bits HUB75).

| Destino Cliente | Hardware y Geometría | Contenedor y Códec Servidor | Transporte y Estrategia de Búfer | Presupuesto RAM Cliente | Cadencia y Fidelidad |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Cola SD `esp32dev`** | **`esp32dev` (`0 KB` PSRAM + SD `25 MHz`)**, `128x32` / `64x64` | **`.dmdz2.stream`** (`DMDZ` v2 True-RGB565 16 bits 100 % sin pérdida, realce LED `v8.0.13`) | `GET .rgb565.stream?purge=false&codec=dmdz2` -> `/cache/showcase_live.dmdz` durante la Card -> cierra TCP -> `DELETE` / `stop_stream` | **Lienzo `SRAM1` `8 KB` Cero-Copia + anillo SPSC `8.448 B` (`>= 20 KB` DRAM Wi-Fi libre)** | **`20–25 FPS`**, **HUB75 CIE-1931 8 bits**, **True-RGB565 100 % sin pérdida**, `0` cortes Wi-Fi |
| **Precarga PSRAM `ESP32-S3`** | **`ESP32-S3` (`8 MB` OPI PSRAM)**, clips `<= 4 MB` (`128x32`, `128x64`, `256x64` estándar) | **`.dmdz2.stream`** (`DMDZ` v2 True-RGB565 16 bits 100 % sin pérdida) | `GET .rgb565.stream?purge=false&codec=dmdz2` -> PSRAM durante la Card (`0` tarjeta SD) -> cierra TCP -> `DELETE` / `stop_stream` | **Precarga PSRAM `<= 4 MB`** (`1,5 MB` PSRAM libres reservados) | **`24–30 FPS`** True-RGB565 (**`0` tráfico Wi-Fi durante la reproducción**) |
| **Anillo HD PSRAM `ESP32-S3`** | **`ESP32-S3` (`8 MB` OPI PSRAM)**, clips HD `256x64+` gigantes (`> 4 MB` hasta `16+ MB`) | **`.dmdz2.stream`** (`DMDZ` v2 True-RGB565 16 bits 100 % sin pérdida) | Prellena un **anillo SPSC PSRAM de `1 MB`** durante la Card desde el socket HTTP abierto, y transmite el resto en Core 0 (`0` tarjeta SD) | **Anillo SPSC PSRAM `1 MB`** | **`24–30 FPS` HD** True-RGB565 |
| **Modelo 2B `DMDF`** | `esp32dev` / `ESP32-S3`, `128x32` hasta `256x64` (`<= 64` fragmentos) | `DMDF` `<4sHBBH` en vivo (`<= 1.408 B` por fragmento) | UDP Pasivo `:4210` (`supports_local_card: false`) | Lienzo `8 KB` + ping-pong `16 KB` (`128x32`) | `15–25 FPS` receptor pasivo cero-JSON |

### Pipeline de Visualización HUB75 Recomendado: `Single DMA Buffer + Offscreen RGB565 Canvas` (`canvas_single`)

En todos los firmwares ESP32 HUB75 (incluido [`ArcadeMatrix`](https://github.com/red77290/ArcadeMatrix)), el pipeline **`Single DMA Buffer + Offscreen RGB565 Canvas` (`canvas_single`)** sobre [`mrfaptastic/ESP32-HUB75-MatrixPanel-I2S-DMA`](https://github.com/mrfaptastic/ESP32-HUB75-MatrixPanel-I2S-DMA) es **la arquitectura de referencia recomendada**:

1. **Ahorro del 50 % en SRAM Interna Compatible con DMA (`mxconfig.double_buff = false`)**:
   - En `ESP32_STD` (sin PSRAM), los descriptores DMA I2S y los planos de bits BCM deben residir en DRAM interna contigua (`MALLOC_CAP_DMA`), exactamente el mismo recurso demandado por la pila Wi-Fi + LwIP TCP/UDP.
   - Desactivar el doble buffer DMA por hardware (`mxconfig.double_buff = false`) reduce a la mitad la memoria de planos de bits, mientras que el lienzo lineal RGB565 fuera de pantalla (`CanvasBufferedSurface` en `SRAM1` o `GFXcanvas16`) solo requiere `2 bytes/píxel` (`8 KB` en `128x32`, `16 KB` en `128x64`, y reside en PSRAM en `ESP32-S3`).
2. **Profundidad de Color HUB75 CIE-1931 Completa de 8 Bits en `esp32dev` mediante `ScopedCanvasGuard` Cero-Copia y Preempción `WEBUI_SYNC`**:
   - Los firmwares multimotor (`ArcadeMatrix`) mantienen **la profundidad completa HUB75 BCM de 8 bits** en paneles `128x32` sobre placas `esp32dev` sin PSRAM durante rotaciones indefinidas de Showcase: `PipelineSelectionPolicy` aplica una histéresis de retención de `3,5 KB` una vez asignado el DMA de 8 bits, mientras que `ScopedCanvasGuard` Cero-Copia + anillo SPSC `8.448 B` + `SO_LINGER {1, 0}` preservan `>= 20 KB` de DRAM interna libre — bajando a `4 bits` **únicamente** en paneles mayores (`128x64` sin PSRAM).
   - Al cargar inicialmente la SPA WebUI integrada (`GET /`), `ArcadeMatrix` activa temporalmente una fuente de visualización prioritaria cero-heap **`WEBUI_SYNC`** ([`WebUiSyncEngine`](https://github.com/red77290/ArcadeMatrix/blob/main/src/engines/WebUiSyncEngine.h)) en `PreemptionStack`. Desalojar el motor activo (`deactivate()`) libera al instante la SRAM interna (anillo `SPSC`, carátula `.rgb565`, pila del worker y búferes TCP) para servir la SPA comprimida sin errores de memoria, reanudando automáticamente la rotación Showcase a 8 bits en cuanto termina la carga.
3. **Cero Parpadeo Negro al Limpiar (Sobrescritura de Planos de Bits en Sitio)**:
   - Dibujar directamente sobre un único buffer DMA (`direct_single`) invocando `clearScreen()` apaga los planos de bits en pleno barrido activo, produciendo un parpadeo negro visible.
   - Con un **Lienzo RGB565 Fuera de Pantalla**, todo borrado, trazado `Adafruit_GFX` (texto, HUD, puntuación), animación de espera y actualización en sitio de fotogramas `DMDZ` v2 sin pérdida / `DMDF` ocurre exclusivamente en RAM fuera de pantalla. `blitCanvas565()` sobrescribe después cada palabra de plano de bits HUB75 **en sitio** (`(dmaRow[ax] & ~0x003F) | rgb12`) en **`~300 µs`** (`128x32`) sin pasar jamás por un borrado previo en negro.
4. **Activación por Bandera `Dirty` (`frameSeq != lastPresentedSeq`)**:
   - Core 1 opera a `60 Hz` (`16,6 ms`) mientras que el vídeo `DMDZ` v2 (`20–30 FPS`) / `DMDF` (`15–25 FPS`) se actualiza a cadencia de fotograma.
   - Al volcar el lienzo a `frame_buffer[0]` **únicamente cuando un nuevo fotograma ha modificado realmente el lienzo**, Core 1 evita cualquier escritura DMA redundante entre fotogramas de vídeo, eliminando la contención del bus SRAM durante el barrido I2S.
5. **Codificación Burst BCM Multiplexada + Gamma Perceptual CIE 1931 + Ajuste FIFO I2S en ESP32 Clásico**:
   - Codifica simultáneamente la semifila superior `(y)` y la inferior `(y + H/2)` en `R1G1B1R2G2B2` usando tablas **gamma CIE 1931** escaladas a la profundidad activa, aplica el intercambio de palabras de 16 bits del FIFO I2S del ESP32 original (`MATRIX_TX_ADJUST(x)`) y vuelca las líneas de caché de CPU (`Cache_WriteBack_Addr`) cuando `SPIRAM_DMA_BUFFER` está habilitado en `ESP32-S3`.

| Modo de Pipeline | `mxconfig.double_buff` | Lienzo RGB565 Fuera de Pantalla | Margen DRAM DMA (`ESP32_STD`) | Parpadeo / Tearing | Recomendación |
| :--- | :---: | :---: | :--- | :--- | :--- |
| **`canvas_single`** | **`false`** | **Sí (`GFXcanvas16`)** | **Óptimo (-50 % DRAM DMA)** | **Cero parpadeo (burst `~300 µs` en sitio + dirty gating)** | **Recomendado (`ESP32_STD` y `ESP32-S3`)** |
| `canvas_double` | `true` | Sí (`GFXcanvas16`) | Alto consumo RAM (`2x` DMA + Lienzo) | Intercambio sin tearing | Opcional en `ESP32-S3` Octal PSRAM |
| `direct_double` | `true` | No | Alta presión DRAM (`2x` planos) | `drawPixel()` lento en vídeo | Solo sketches GFX heredados |
| `direct_single` | `false` | No | Máxima RAM libre | Parpadeo visible con `clearScreen()` | Solo emergencia de ultra baja RAM |

---

## 3. Secuenciación Completa de Tareas, Estados de Espera y Recuperación por Watchdog

### Diagrama de Secuencia de Extremo a Extremo

```mermaid
sequenceDiagram
    participant C1 as ESP32 Core 1 (60 FPS HUB75 + ScopedCanvasGuard)
    participant C0 as ESP32 Core 0 (ShowcaseWkr: MQTT/HTTP + SD/PSRAM)
    participant SRV as Servidor Showcase (:1883 MQTT / :8890 HTTP)
    participant UDP as FfmpegUdpClockStreamer (Modo 2B :4210)

    Note over C1,C0: 1. ARRANQUE, IPs CANDIDATAS DE PARES Y MQTT FILTRADO / RESPALDO HTTP
    C1->>C1: Animacion pixel-art procedimental 60 FPS no bloqueante
    C0->>SRV: Resolucion host / IP par + Raw LwIP MQTT CONNECT (LWT) -> respaldo HTTP /config+/next mismo turno
    C0->>SRV: PUBLISH clients/{id}/config O clients/{id}/hello (retain=True)

    Note over C1,SRV: 2. PUERTA TURN_EVALUATED (800 ms / 250 ms) Y PREPARACION (ready=false)
    SRV-->>C0: Retained ready=false (preparando pkg_{domain}_{12hex} + unico .dmdz2.stream sin perdida)
    alt DMD Multimotor (ArcadeMatrix, rotationSlots > 1)
        C0->>C1: Mantiene brevemente el estado si 0 elementos jugados, luego cede limpiamente a Reloj/Clima
    else Receptor Dedicado / Pasivo (Modelos 2A y 2B)
        C1->>C1: Mantiene animacion fluida a 60 FPS (cero pantalla negra)
    end

    Note over C1,SRV: 3. FASE 1 — CLAIM, CARATULA BINARIA HTTP .rgb565 Y DESCARGA PARALELA DEL STREAM
    SRV-->>C0: Entrega ready=true + Ficha N (parser JSON filtrado en flujo sin limite)
    C0->>SRV: PUBLISH {domain}/events {action: start_card, item_id: N} + SO_LINGER {1,0} close MQTT
    C0->>SRV: GET /api/v1/{domain}/poster/{N}.rgb565 (liberado en Core 0 tras StreamBlank)
    SRV->>SRV: Bloquea N en seen_history.json + inicia preparacion inmediata Standby N+1
    C0->>SRV: GET /api/v1/{domain}/stream/{N}.rgb565.stream?purge=false&codec=dmdz2 (en paralelo a la Card!)
    C1->>C1: Desplazamiento sinopsis localizada 60 FPS y minicaratula (5-12 s) -> StreamBlank

    Note over C1,UDP: 4. FASE 2 — REPRODUCCION DMDZ v2 SIN PERDIDA (COLA SD / 100% PSRAM) O UDP DMDF
    alt ESP32-S3 100% PSRAM (Precarga <= 4 MB O Anillo SPSC PSRAM 1 MB en 256x64 HD)
        SRV-->>C0: Content-Length .dmdz2.stream en PSRAM (0 tarjeta SD; cierra TCP al terminar precarga!)
        C1->>C1: Decodifica DMDZ v2 sin perdida a 24-30 FPS -> MQTT stop_stream o HTTP DELETE
    else esp32dev Sin PSRAM (Cola SD 25 MHz /cache/showcase_live.dmdz)
        SRV-->>C0: Content-Length .dmdz2.stream -> /cache/showcase_live.dmdz -> cierra TCP (0 Wi-Fi en Fase 2!)
        loop Lecturas SD secuenciales 1 KB -> Anillo SPSC 8.448 B (> 8.195 B max FRAME_RAW)
            C0->>C1: Core 1 decodificacion atomica 1-tick cero-copia ScopedCanvasGuard en SRAM1 (20-25 FPS)
        end
        C0->>SRV: MQTT stop_stream O DELETE /api/v1/{domain}/stream/{N}.rgb565.stream -> purge(N)
    else Modelo 2B Pasivo (UDP-PASSIVE :4210, supports_local_card=false)
        UDP-->>C0: UDP DMDF (Cabecera 10B + <= 1408 B RGB565LE) hacia :4210
        C0->>C1: Intercambio Ping-Pong al completar chunkMask (watchdog 2500 ms)
    end

    Note over C1,SRV: 5. DESACTIVACION / PREEMPCION (CIERRE QUIESCENTE < 250 ms)
    C0->>SRV: SO_LINGER {1,0} + lwip_close(sock) -> 0 TIME_WAIT y limpieza en servidor
```

### Máquina de Estados Determinista en el ESP32

```mermaid
stateDiagram-v2
    state "1. ARRANQUE Y DESCUBRIMIENTO (IPs Pares + mDNS + MQTT / Respaldo HTTP Mismo Turno)" as BootDiscovery
    state "2. PUERTA TURN_GATE (800/250 ms) Y ESPERA (ready == false)" as WarmingWait
    state "Ceder Turno Limpiamente (Rotacion Multimotor)" as SkipClean
    state "3. FASE 1 - FICHA INFO + Caratula .rgb565 + Descarga HTTP .dmdz2 Paralela" as Phase1Card
    state "4. FASE 2 - DMDZ v2 SIN PERDIDA (SD esp32dev / PSRAM S3) O UDP DMDF" as Phase2Stream
    state "5. DESACTIVACION QUIESCENTE (SO_LINGER {1,0}, drenaje SPSC, 0 fragmentacion)" as QuiescentStop

    [*] --> BootDiscovery

    BootDiscovery --> WarmingWait : Conectado (slot preparandose)
    BootDiscovery --> Phase1Card : ready == true (MQTT o HTTP /next), start_card, descarga .rgb565
    BootDiscovery --> Phase2Stream : Llega primer frame UDP DMDF (Modelo 2B)

    WarmingWait --> SkipClean : turn_evaluated && cesion multimotor tras breve retencion de estado
    WarmingWait --> Phase1Card : ready == true / comando play_card
    WarmingWait --> Phase2Stream : Inicio stream UDP DMDF (Modelo 2B)

    Phase1Card --> Phase2Stream : StreamBlank libera caratula -> reproduce cola SD (esp32dev) o PSRAM (ESP32-S3)
    Phase1Card --> Phase1Card : comando pause / resume
    Phase1Card --> WarmingWait : comando skip

    Phase2Stream --> WarmingWait : EOF / totalFrames alcanzado + stop_stream o DELETE (Modelos 1 y 2A)
    Phase2Stream --> WarmingWait : Inactividad socket > 3500 ms O silencio UDP > 2500 ms
    Phase2Stream --> WarmingWait : Tiempo > maxStreamCeilingMs (Techo de seguridad)
    Phase2Stream --> Phase1Card : Elemento N+1 ya listo

    Phase1Card --> QuiescentStop : deactivate() / Preempcion WEBUI_SYNC
    Phase2Stream --> QuiescentStop : deactivate() / Preempcion WEBUI_SYNC
    SkipClean --> [*]
    QuiescentStop --> [*]
```

### Detalle de Cada Estado y Recuperación ante Fallos

1. **`ARRANQUE, IPs CANDIDATAS DE PARES Y RECUPERACIÓN UNIFICADA MQTT / HTTP EN EL MISMO TURNO`**:
   - Core 1 muestra de inmediato una animación pixel-art procedimental a 60 FPS antes incluso de conectar al Wi-Fi.
   - Core 0 (`ShowcaseWkr`, lanzado task-first antes de los búferes temporales) resuelve `dmdmediashowcase.local` o utiliza las IPs candidatas de pares de la WebUI (esenciales en puentes NAT de Docker Desktop / Rancher Desktop) y abre sesión MQTT `:1883` (`RawMqttSocket` con `LWT` `{"online": false}`). Si MQTT `:1883` no responde o expira, Core 0 ejecuta de forma transparente `POST /api/v1/{domain}/config` (con `include_poster` coherente) + `GET /api/v1/{domain}/next` **dentro del mismo turno de rotación**.
2. **`PUERTA TURN_EVALUATED (800 ms / 250 ms) Y ESPERA` (`ready: false`)**:
   - Las cargas retenidas se analizan mediante un **parser JSON filtrado en flujo** (`0` límite de tamaño de payload MQTT — las sinopsis extensas jamás se descartan).
   - **DMDs Multimotores (`ArcadeMatrix` — Modelo 1)**: Una vez completado `turn_evaluated` (`<= 800 ms` en frío / `<= 250 ms` tibio) con `ready: false`, los sistemas multimotor mantienen brevemente el estado (`2,5 s` preparando / `1,5 s` desconectado si se jugaron `0` elementos en el turno, evitando ciclos frenéticos de `720 ms`) antes de ceder limpiamente el paso a `Clock` / `Weather` / `Scoreboard` con **cero pantalla negra**.
3. **`FASE 1 — CLAIM, CARÁTULA BINARIA HTTP .rgb565, DESCARGA PARALELA Y PIPELINING N+1`**:
   - Al reclamar el elemento `N` (`pkg_<domain>_<12hex>`) mediante `start_card`, Core 0 cierra de inmediato MQTT con `SO_LINGER {1, 0}`, descarga la minicarátula binaria `GET /api/v1/{domain}/poster/{item_id}.rgb565` (liberada justo tras `StreamBlank`) y lanza en el servidor **la preparación inmediata en segundo plano de `N+1`** (codificando un único archivo `.dmdz2.stream` sin pérdida y sin aplazamiento de slot). En paralelo al desplazamiento de la Card, Core 0 descarga `GET /api/v1/{domain}/stream/{item_id}.rgb565.stream?purge=false&codec=dmdz2` en `/cache/showcase_live.dmdz` (`esp32dev`) o en PSRAM Octal (`ESP32-S3`).
4. **`FASE 2 — REPRODUCCIÓN DMDZ v2 SIN PÉRDIDA O UDP PASIVO DMDF`**:
   - **`esp32dev` (`0` PSRAM — Cola SD `25 MHz` Autolimpiable)**: Abre `/cache/showcase_live.dmdz` con `O_TRUNC`, cierra el socket HTTP TCP en cuanto finaliza `Content-Length` (`0` `pbuf`s `lwIP` durante la reproducción; o alterna `4 KB` TCP->SD / `2 KB` SD->SPSC en clips gigantes), alimenta bloques SD de `1.024 B` al anillo SPSC de `8.448–9.216 B` con señalización lock-free de recarga (`shouldRefillSpscRing()` + watchdog de progreso de `5.000 ms`, `>= 20 KB` de DRAM libres para `esp_wifi`/`lwIP`), decodifica True-RGB565 sin pérdida cero-copia en sitio en Core 1 (`ScopedCanvasGuard`, `20–25 FPS`), mantiene limpio el último fotograma en `Phase::StreamEndHold`, elimina `/cache/showcase_live.dmdz` mediante `sd.remove`, y purga en el servidor mediante `DELETE /api/v1/{domain}/stream/{item_id}.rgb565.stream`.
   - **`ESP32-S3` (`8 MB` PSRAM Octal — 100 % PSRAM, `0` E/S Tarjeta SD)**: Jamás toca la tarjeta microSD — reproduce directamente desde la precarga PSRAM (`<= 4 MB`) a `24–30 FPS` con **`0` tráfico Wi-Fi y `0` acceso a tarjeta SD**, o transmite clips HD `256x64` gigantes (`> 4 MB`) mediante un **anillo SPSC PSRAM de `1 MB`** prellenado durante la Card, libera la PSRAM y purga vía HTTP `DELETE`.
   - **Modelo 2B (`UDP-PASSIVE :4210`)**: `FfmpegUdpClockStreamer` envía fragmentos UDP `DMDF` (`<= 1408 B`) hacia `:4210` (watchdog de silencio UDP de `2.500 ms`).
5. **`DESACTIVACIÓN, PREEMPCIÓN WEBUI_SYNC Y RECUPERACIÓN TRAS REINICIO`**:
   - **Desactivación Quiescente (`< 250 ms`)**: Al marcar `m_wantActive = false`, `SO_RCVTIMEO` despierta en `<= 250 ms`, cierra cualquier socket activo con `SO_LINGER {1, 0}` (`0` PCB `TIME_WAIT`), elimina de inmediato cualquier archivo `.dmdz` temporal en SD mediante `ScopedSdCacheFile::closeAndRemove()` (`0` archivos SD residuales), drena limpiamente `ScopedCanvasGuard` / el anillo SPSC y une `ShowcaseWkr` (`0` fragmentación de heap), incluida la preempción `WEBUI_SYNC`.

---

## 4. Implementaciones C++ ESP32 de Referencia (`MQTT+TCP` por defecto y UDP Pasivo `DMDF`)

### A. Modelos 1 y 2A — Streamer Dual-Target (`esp32dev` SD `25 MHz` Autolimpiable + `ESP32-S3` 100 % PSRAM) MQTT Puro y `DMDZ` v2 Sin Pérdida

Esta implementación C++17 autónoma demuestra el pipeline completo cero-heap **`MQTT LwIP puro (:1883) + HTTP 1.1 Content-Length DMDZ v2 sin pérdida (:8890, codec=dmdz2)`** para **ambas** arquitecturas de hardware (en paridad con [`ShowcaseStreamPlayer.cpp`](https://github.com/red77290/ArcadeMatrix/blob/main/src/engines/showcase/ShowcaseStreamPlayer.cpp)):

1. **Paso 1 — Claim MQTT LwIP Puro Cero-Heap (`0` Sockets y `0` `TIME_WAIT` Durante la Ficha)**: Core 0 conecta a `:1883` por `lwip_socket`, publica `config` (Modelo 1) o `hello` (`supports_local_card: true`, Modelo 2A), extrae la ficha `ready` retenida (`pkg_<domain>_<12hex>`), publica `start_card` y cierra de inmediato con **`SO_LINGER {1, 0}`**.
2. **Paso 2 — Decodificador `DMDZ` v2 Sin Pérdida, Anillo SPSC con Señalización de Recarga y Guardia RAII SD Autolimpiable**:
   - `DmdzStreamDecoder`: Decodificador en sitio True-RGB565 de 16 bits `DMDZ` v2 (`hdr[4] == 2U`) 100 % sin pérdida (`FRAME_DELTA`, `FRAME_SCROLL`, `FRAME_KEY`, `FRAME_SCROLL_2D`, `FRAME_RAW`).
   - `DmdzSpscByteRing`: Anillo de bytes lock-free Core 0 -> Core 1 con señalización explícita de recarga del consumidor (`consumerNeedsTopUp` + `shouldRefill(batchMin)`), evitando cualquier interbloqueo a `0 FPS` cuando un `FRAME_RAW` de `8.195 B` dentro de un anillo de `8.448 B` requiere `< 1.024 B` finales (`847 B` libres).
   - `ScopedSdCacheFile` (solo `esp32dev`): Abre `/cache/showcase_live.dmdz` con truncamiento (`O_TRUNC`) y garantiza `SD.remove()` al finalizar, ante errores o preempción de rotación (`0` archivos residuales en microSD).
3. **Paso 3 — Orquestador Core 0 Dual-Target (`ESP32-S3` `100 % PSRAM` / `0` SD vs `esp32dev` Cola SD `25 MHz`)**:
   - **`ESP32-S3` (`psramFound() == true`, Estrictamente `0` E/S microSD)**: Precarga clips `<= min(4 MB, freePsram - 1,5 MB)` en PSRAM Octal y cierra TCP antes del fotograma 0 (`0` tráfico Wi-Fi durante la reproducción), o recurre en el mismo socket HTTP abierto a un **anillo SPSC PSRAM de `1 MB`** para clips HD `256x64` gigantes (`> 4 MB`), purgando después vía HTTP `DELETE`.
   - **`esp32dev` (`!psramFound()`, `0 KB` PSRAM)**: Almacena temporalmente `.dmdz2.stream` en `/cache/showcase_live.dmdz` (SD SPI `25 MHz`), cierra TCP antes del fotograma 0 (`0` tráfico Wi-Fi y `>= 20 KB` de DRAM interna libre), inyecta bloques SD de `1.024 B` en un **anillo SPSC DRAM de `8.448 B`** (watchdog de progreso de `5.000 ms`), elimina `/cache/showcase_live.dmdz` y purga vía HTTP `DELETE`.
4. **Paso 4 — Presentador Core 1 a 60 Hz Cero-Copia en Sitio y `StreamEndHold`**: Decodifica `DMDZ` v2 sin pérdida **directamente en sitio dentro de `offscreenCanvas565`** (`0` segundo búfer `frame565` de `8 KB`, `0` heap, `0` mutex) y congela limpiamente el último fotograma (`StreamEndHold`) durante el `DELETE` en servidor y el cambio de motor.

```cpp
#include <Arduino.h>
#include <SD.h>
#include <WiFi.h>
#include <esp_heap_caps.h>
#include <esp_timer.h>
#include <fcntl.h>
#include <lwip/netdb.h>
#include <lwip/sockets.h>
#include <unistd.h>
#include <atomic>
#include <cstring>

static constexpr uint16_t PANEL_W                     = 128;
static constexpr uint16_t PANEL_H                     = 32;
static constexpr size_t   SRAM_SPSC_RING_BYTES        = 8448U;    // > 8,195 B max 128x32 FRAME_RAW
static constexpr size_t   PSRAM_MAX_PRELOAD_BYTES     = 4194304U; // 4.0 MB contiguous PSRAM preload ceiling
static constexpr size_t   PSRAM_MIN_RESERVE_BYTES     = 1572864U; // Keep >= 1.5 MB PSRAM free for system
static constexpr size_t   PSRAM_HD_SPSC_RING_BYTES    = 1048576U; // 1.0 MB PSRAM SPSC ring for > 4 MB 256x64 HD
static constexpr const char* kLiveSdStagePath         = "/cache/showcase_live.dmdz";

enum class StreamExecMode : uint8_t { Idle = 0, SpscRing = 1, PsramPreload = 2 };

static uint8_t               g_ioScratch[2048]{};
static char                  g_itemId[28]{}; // Compact "pkg_<domain>_<12hex>" (<= 24 chars)
static std::atomic<bool>     g_wantActive{true};
static std::atomic<uint8_t>  g_execMode{static_cast<uint8_t>(StreamExecMode::Idle)};
static std::atomic<bool>     g_streamFinished{false};
static std::atomic<uint32_t> g_presentedFrames{0};

// Immediately reclaim LwIP TCP PCB without accumulating 120s TIME_WAIT sockets across rotations
static void closeSocketZeroTimeWait(int& sock) {
    if (sock >= 0) {
        struct linger sl{1, 0};
        lwip_setsockopt(sock, SOL_SOCKET, SO_LINGER, &sl, sizeof(sl));
        lwip_close(sock);
        sock = -1;
    }
}

static bool sendAllBounded(int sock, const uint8_t* buf, size_t len) {
    size_t sent = 0;
    while (sent < len && g_wantActive.load(std::memory_order_relaxed)) {
        const int w = lwip_send(sock, buf + sent, len - sent, 0);
        if (w > 0) {
            sent += static_cast<size_t>(w);
        } else if (w < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR)) {
            vTaskDelay(pdMS_TO_TICKS(1));
        } else {
            return false;
        }
    }
    return sent == len;
}

// -----------------------------------------------------------------------------------------
// STEP 1 (CORE 0): ZERO-HEAP RAW LWIP MQTT CLAIM -> CLOSE SOCKET WITH 0 TIME_WAIT!
// -----------------------------------------------------------------------------------------
static size_t encodeMqttRemainingLen(uint8_t out[4], size_t remLen) {
    size_t i = 0;
    do {
        uint8_t b = static_cast<uint8_t>(remLen & 0x7FU);
        remLen >>= 7;
        if (remLen > 0U) b |= 0x80U;
        out[i++] = b;
    } while (remLen > 0U && i < 4U);
    return i;
}

static bool sendMqttPacket(int sock, uint8_t fixedHdr, const uint8_t* body, size_t bodyLen) {
    uint8_t hdr[5]{fixedHdr};
    const size_t hdrLen = 1U + encodeMqttRemainingLen(hdr + 1, bodyLen);
    return sendAllBounded(sock, hdr, hdrLen) && (bodyLen == 0U || sendAllBounded(sock, body, bodyLen));
}

static bool sendMqttPublish(int sock, const char* topic, const char* json, bool retain) {
    const uint16_t tLen = static_cast<uint16_t>(strlen(topic));
    const size_t   pLen = strlen(json);
    if (2U + tLen + pLen > sizeof(g_ioScratch)) return false;
    g_ioScratch[0] = static_cast<uint8_t>(tLen >> 8);
    g_ioScratch[1] = static_cast<uint8_t>(tLen & 0xFFU);
    memcpy(g_ioScratch + 2, topic, tLen);
    memcpy(g_ioScratch + 2 + tLen, json, pLen);
    return sendMqttPacket(sock, static_cast<uint8_t>(0x30U | (retain ? 0x01U : 0x00U)), g_ioScratch, 2U + tLen + pLen);
}

bool claimReadyCardZeroHeapMqtt(const char* host, const char* dmdId, const char* domain, bool isModel2A) {
    IPAddress srvIp;
    if (!WiFi.hostByName(host, srvIp)) return false;

    int sock = lwip_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (sock < 0) return false;
    int one = 1;
    lwip_setsockopt(sock, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));
    struct timeval tv{0, 200000};
    lwip_setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    lwip_setsockopt(sock, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));

    struct sockaddr_in addr{};
    addr.sin_family      = AF_INET;
    addr.sin_port        = htons(1883);
    addr.sin_addr.s_addr = static_cast<uint32_t>(srvIp);
    if (lwip_connect(sock, reinterpret_cast<struct sockaddr*>(&addr), sizeof(addr)) != 0) {
        closeSocketZeroTimeWait(sock);
        return false;
    }

    // Minimal MQTT 3.1.1 CONNECT with LWT {"online":false} (zero WiFiClientRxBuffer heap!)
    char lwtTopic[96];
    snprintf(lwtTopic, sizeof(lwtTopic), "dmd_showcase/clients/%s/status", dmdId);
    static constexpr const char* kLwtMsg = "{\"online\":false}";
    const uint16_t idLen  = static_cast<uint16_t>(strlen(dmdId));
    const uint16_t lwTLen = static_cast<uint16_t>(strlen(lwtTopic));
    const uint16_t lwMLen = static_cast<uint16_t>(strlen(kLwtMsg));
    size_t pos = 0;
    const uint8_t varHdr[10] = {0, 4, 'M', 'Q', 'T', 'T', 4, 0x26, 0, 30}; // CleanSession + WillFlag + WillRetain
    memcpy(g_ioScratch + pos, varHdr, sizeof(varHdr)); pos += sizeof(varHdr);
    g_ioScratch[pos++] = static_cast<uint8_t>(idLen >> 8);  g_ioScratch[pos++] = static_cast<uint8_t>(idLen & 0xFFU);
    memcpy(g_ioScratch + pos, dmdId, idLen); pos += idLen;
    g_ioScratch[pos++] = static_cast<uint8_t>(lwTLen >> 8); g_ioScratch[pos++] = static_cast<uint8_t>(lwTLen & 0xFFU);
    memcpy(g_ioScratch + pos, lwtTopic, lwTLen); pos += lwTLen;
    g_ioScratch[pos++] = static_cast<uint8_t>(lwMLen >> 8); g_ioScratch[pos++] = static_cast<uint8_t>(lwMLen & 0xFFU);
    memcpy(g_ioScratch + pos, kLwtMsg, lwMLen); pos += lwMLen;
    if (!sendMqttPacket(sock, 0x10U, g_ioScratch, pos)) {
        closeSocketZeroTimeWait(sock);
        return false;
    }

    const IPAddress ip = WiFi.localIP();
    char topic[128], msg[256];
    if (isModel2A) {
        snprintf(topic, sizeof(topic), "dmd_showcase/clients/%s/hello", dmdId);
        snprintf(msg, sizeof(msg),
            "{\"dmd_id\":\"%s\",\"config_source\":\"server\",\"supports_local_card\":true,"
            "\"transport\":\"mqtt_tcp\",\"width\":%u,\"height\":%u,\"client_ip\":\"%u.%u.%u.%u\",\"lang\":\"es\"}",
            dmdId, PANEL_W, PANEL_H, ip[0], ip[1], ip[2], ip[3]);
    } else {
        snprintf(topic, sizeof(topic), "dmd_showcase/clients/%s/config", dmdId);
        snprintf(msg, sizeof(msg),
            "{\"dmd_id\":\"%s\",\"config_source\":\"client\",\"transport\":\"mqtt_tcp\","
            "\"width\":%u,\"height\":%u,\"client_ip\":\"%u.%u.%u.%u\",\"lang\":\"es\"}",
            dmdId, PANEL_W, PANEL_H, ip[0], ip[1], ip[2], ip[3]);
    }
    sendMqttPublish(sock, topic, msg, /*retain=*/true);

    snprintf(topic, sizeof(topic), "dmd_showcase/clients/%s/%s/ready", dmdId, domain);
    const uint16_t subTLen = static_cast<uint16_t>(strlen(topic));
    g_ioScratch[0] = 0x00; g_ioScratch[1] = 0x01;
    g_ioScratch[2] = static_cast<uint8_t>(subTLen >> 8);
    g_ioScratch[3] = static_cast<uint8_t>(subTLen & 0xFFU);
    memcpy(g_ioScratch + 4, topic, subTLen);
    g_ioScratch[4 + subTLen] = 0x00;
    sendMqttPacket(sock, 0x82U, g_ioScratch, 5U + subTLen);

    bool claimed = false;
    size_t rxUsed = 0;
    const uint32_t waitStart = millis();
    while (g_wantActive.load(std::memory_order_relaxed) && (millis() - waitStart) < 600U) {
        const int r = lwip_recv(sock, g_ioScratch + rxUsed, sizeof(g_ioScratch) - 1U - rxUsed, 0);
        if (r > 0) {
            rxUsed += static_cast<size_t>(r);
            g_ioScratch[rxUsed] = '\0';
            if (memmem(g_ioScratch, rxUsed, "\"ready\":true", 12) != nullptr ||
                memmem(g_ioScratch, rxUsed, "\"ready\": true", 13) != nullptr) {
                const char* idKey = static_cast<const char*>(memmem(g_ioScratch, rxUsed, "\"item_id\":\"", 11));
                if (idKey) {
                    idKey += 11;
                    const char* endQ = static_cast<const char*>(memchr(idKey, '"', 27));
                    if (endQ) {
                        const size_t n = static_cast<size_t>(endQ - idKey);
                        memcpy(g_itemId, idKey, n);
                        g_itemId[n] = '\0';
                        claimed = true;
                        break;
                    }
                }
            }
        }
    }

    if (claimed) {
        snprintf(topic, sizeof(topic), "dmd_showcase/clients/%s/%s/events", dmdId, domain);
        snprintf(msg, sizeof(msg),
            "{\"action\":\"start_card\",\"item_id\":\"%s\",\"client_ip\":\"%u.%u.%u.%u\"}",
            g_itemId, ip[0], ip[1], ip[2], ip[3]);
        sendMqttPublish(sock, topic, msg, /*retain=*/false);
    }
    const uint8_t discPkt[2] = {0xE0U, 0x00U};
    lwip_send(sock, discPkt, sizeof(discPkt), 0);
    closeSocketZeroTimeWait(sock); // <--- 0 sockets & 0 TIME_WAIT PCBs during Phase 1 Card scroll!
    return claimed;
}

// -----------------------------------------------------------------------------------------
// STEP 2: LOSSLESS `DMDZ` v2 DECODER, TOP-UP SPSC BYTE RING & SELF-CLEANING SD CACHE GUARD
// -----------------------------------------------------------------------------------------
struct DmdzStreamDecoder {
    uint16_t cache[64]{};
    uint32_t numPx = 0, pos = 0;
    uint16_t w = 0, h = 0, rem = 0, last = 0;
    uint8_t  litRem = 0, lo = 0, b0 = 0, state = 0;
    int8_t   sdx = 0;
    bool     err = false;

    static inline uint8_t hashPx(uint16_t p) {
        return static_cast<uint8_t>(((((p >> 11) & 0x1FU) * 3U) + (((p >> 5) & 0x3FU) * 5U) + ((p & 0x1FU) * 7U)) & 63U);
    }
    static inline uint16_t addRgb(uint16_t base, int dr, int dg, int db) {
        const uint16_t r  = static_cast<uint16_t>((static_cast<int>((base >> 11) & 0x1FU) + dr) & 0x1F);
        const uint16_t g  = static_cast<uint16_t>((static_cast<int>((base >> 5)  & 0x3FU) + dg) & 0x3F);
        const uint16_t bl = static_cast<uint16_t>((static_cast<int>( base        & 0x1FU) + db) & 0x1F);
        return static_cast<uint16_t>((r << 11) | (g << 5) | bl);
    }
    bool applyScroll2d(uint16_t* fb, int dx, int dy) {
        const uint16_t ay = static_cast<uint16_t>(dy >= 0 ? dy : -dy);
        const uint16_t ax = static_cast<uint16_t>(dx >= 0 ? dx : -dx);
        if (ay >= h || ax >= w) { err = true; return false; }
        if (dy > 0) memmove(fb, fb + static_cast<size_t>(ay) * w, static_cast<size_t>(h - ay) * w * 2U);
        else if (dy < 0) memmove(fb + static_cast<size_t>(ay) * w, fb, static_cast<size_t>(h - ay) * w * 2U);
        if (dx != 0) {
            for (uint16_t y = 0; y < h; ++y) {
                uint16_t* row = fb + static_cast<size_t>(y) * w;
                if (dx > 0) memmove(row, row + ax, static_cast<size_t>(w - ax) * 2U);
                else memmove(row + ax, row, static_cast<size_t>(w - ax) * 2U);
            }
        }
        return true;
    }
    void init(uint16_t width, uint16_t height) {
        w = width; h = height; numPx = static_cast<uint32_t>(w) * h; err = (numPx == 0U);
    }
    bool beginFrame(uint16_t payloadLen) {
        if (numPx == 0U || payloadLen == 0U) { err = true; return false; }
        memset(cache, 0, sizeof(cache));
        pos = 0; rem = payloadLen; last = 0; litRem = 0; state = 0; err = false;
        return true;
    }
    bool feed(const uint8_t* src, size_t len, uint16_t* fb) {
        static const int8_t kTdiff[8][3] = {
            {-1, -2, -1}, {-1, -1, -1}, {0, -1, 0}, {0, 1, 0},
            {1, 1, 1}, {1, 2, 1}, {0, -2, 0}, {0, 2, 0}
        };
        if (err || !fb || len > rem) { err = true; return false; }
        for (size_t i = 0; i < len; ++i) {
            const uint8_t b = src[i];
            --rem;
            if (state == 0) { // FrameType: 0=delta, 1=scroll_dy, 2=key, 3=scroll_2d, 4=raw
                if (b == 0U || b == 2U) state = 2;
                else if (b == 1U) state = 1;
                else if (b == 3U) state = 7;
                else if (b == 4U && rem == numPx * 2U) state = 9;
                else { err = true; return false; }
            } else if (state == 1) {
                if (!applyScroll2d(fb, 0, static_cast<int8_t>(b))) return false;
                state = 2;
            } else if (state == 7) { sdx = static_cast<int8_t>(b); state = 8; }
            else if (state == 8) {
                if (!applyScroll2d(fb, sdx, static_cast<int8_t>(b))) return false;
                state = 2;
            } else if (state == 9) { lo = b; state = 10; }
            else if (state == 10) {
                fb[pos++] = static_cast<uint16_t>(lo | (static_cast<uint16_t>(b) << 8));
                state = (pos == numPx) ? 2 : 9;
            } else if (state == 2) { // Lossless 16-bit True-RGB565 DMDZ v2 opcode stream
                if (b < 0x40U) {
                    const uint32_t n = static_cast<uint32_t>(b) + 1U;
                    if (pos + n > numPx) { err = true; return false; }
                    pos += n; last = fb[pos - 1U]; cache[hashPx(last)] = last;
                } else if (b < 0x80U) {
                    const uint32_t n = static_cast<uint32_t>(b & 0x3FU) + 1U;
                    if (pos + n > numPx) { err = true; return false; }
                    for (uint32_t k = 0; k < n; ++k) fb[pos++] = last;
                } else if (b < 0xC0U) {
                    if (pos >= numPx) { err = true; return false; }
                    last = cache[b & 0x3FU]; fb[pos++] = last;
                } else if (b <= 0xDAU) {
                    const uint8_t x = static_cast<uint8_t>(b & 0x1FU);
                    if (pos >= numPx) { err = true; return false; }
                    last = addRgb(last, static_cast<int>(x / 9U) - 1, static_cast<int>((x / 3U) % 3U) - 1, static_cast<int>(x % 3U) - 1);
                    fb[pos++] = last; cache[hashPx(last)] = last;
                } else if (b >= 0xDCU && b <= 0xDFU) { b0 = b; state = 11; }
                else if (b >= 0xE0U && b <= 0xEFU) {
                    litRem = static_cast<uint8_t>((b & 0x0FU) + 1U);
                    if (pos + litRem > numPx) { err = true; return false; }
                    state = 3;
                } else if (b == 0xF0U) { state = 5; }
                else if (b >= 0xF1U && b <= 0xF4U) { b0 = b; state = 11; }
                else if (b == 0xF6U || b == 0xF7U) { b0 = b; state = 12; }
                else if (b >= 0xF8U && pos < numPx) {
                    const int8_t* v = kTdiff[b & 0x07U];
                    last = addRgb(fb[pos], v[0], v[1], v[2]);
                    fb[pos++] = last; cache[hashPx(last)] = last;
                } else { err = true; return false; }
            } else if (state == 3) { lo = b; state = 4; }
            else if (state == 4) {
                last = static_cast<uint16_t>(lo | (static_cast<uint16_t>(b) << 8));
                fb[pos++] = last; cache[hashPx(last)] = last;
                state = (--litRem > 0U) ? 3 : 2;
            } else if (state == 5) { lo = b; state = 6; }
            else if (state == 6) {
                const uint32_t n = static_cast<uint32_t>(lo) | (static_cast<uint32_t>(b) << 8);
                if (n == 0U || pos + n > numPx) { err = true; return false; }
                pos += n; last = fb[pos - 1U]; cache[hashPx(last)] = last; state = 2;
            } else if (state == 11) {
                const bool isT = (b0 >= 0xF1U);
                const int dg = static_cast<int>((((isT ? (b0 - 0xF1U) : (b0 & 0x03U)) << 2) | (b >> 6))) - 8;
                const int dgrb = dg >> 1;
                if (pos >= numPx) { err = true; return false; }
                last = addRgb(isT ? fb[pos] : last, dgrb + static_cast<int>((b >> 3) & 0x07U) - 4, dg, dgrb + static_cast<int>(b & 0x07U) - 4);
                fb[pos++] = last; cache[hashPx(last)] = last; state = 2;
            } else if (state == 12) { lo = b; state = 13; }
            else {
                const uint32_t p17 = (static_cast<uint32_t>(b0 & 1U) << 16) | lo | (static_cast<uint32_t>(b) << 8);
                const uint32_t cnt = ((p17 >> 11) & 0x3FU) + 3U, dist = (p17 & 0x7FFU) + 1U;
                if (dist > pos || pos + cnt > numPx) { err = true; return false; }
                const uint32_t sIdx = pos - dist;
                for (uint32_t k = 0; k < cnt; ++k) fb[pos++] = fb[sIdx + k];
                last = fb[pos - 1U]; cache[hashPx(last)] = last; state = 2;
            }
        }
        return true;
    }
    bool finishFrame() const { return !err && rem == 0U && state == 2U && pos == numPx; }
};

struct DmdzSpscByteRing {
    uint8_t*            buf = nullptr;
    size_t              cap = 0U; // Usable bytes = cap - 1
    std::atomic<size_t> head{0U};
    std::atomic<size_t> tail{0U};
    std::atomic<bool>   eof{false};
    std::atomic<bool>   consumerNeedsTopUp{false};

    void attach(uint8_t* storage, size_t storageBytes) {
        buf = storage; cap = storageBytes;
        head.store(0U, std::memory_order_relaxed);
        tail.store(0U, std::memory_order_relaxed);
        eof.store(false, std::memory_order_relaxed);
        consumerNeedsTopUp.store(false, std::memory_order_relaxed);
    }
    size_t availableToRead() const {
        const size_t h = head.load(std::memory_order_acquire);
        const size_t t = tail.load(std::memory_order_acquire);
        return (h >= t) ? (h - t) : (cap - t + h);
    }
    size_t availableToWrite() const { return (cap > 1U) ? ((cap - 1U) - availableToRead()) : 0U; }

    // Prevents 0 FPS deadlock when an 8,195 B FRAME_RAW needs < 1,024 B tail top-up inside an 8,448 B ring!
    bool shouldRefill(size_t batchMinFree) const {
        const size_t freeB = availableToWrite();
        return freeB > 0U && (freeB >= batchMinFree || consumerNeedsTopUp.load(std::memory_order_acquire));
    }
    size_t write(const uint8_t* src, size_t len) {
        const size_t canWrite = (len < availableToWrite()) ? len : availableToWrite();
        size_t h = head.load(std::memory_order_relaxed);
        for (size_t i = 0; i < canWrite; ++i) {
            buf[h] = src[i];
            if (++h == cap) h = 0U;
        }
        if (canWrite > 0U) consumerNeedsTopUp.store(false, std::memory_order_release);
        head.store(h, std::memory_order_release);
        return canWrite;
    }
    size_t peek(uint8_t* dst, size_t len) const {
        const size_t avail = availableToRead();
        const size_t n = (len < avail) ? len : avail;
        size_t t = tail.load(std::memory_order_relaxed);
        for (size_t i = 0; i < n; ++i) {
            dst[i] = buf[t];
            if (++t == cap) t = 0U;
        }
        return n;
    }
    void consume(size_t len) {
        size_t t = tail.load(std::memory_order_relaxed);
        t = (t + len) % cap;
        tail.store(t, std::memory_order_release);
    }
};

// Self-cleaning RAII SD staging guard for esp32dev (O_TRUNC on open + SD.remove on every exit/abort)
struct ScopedSdCacheFile {
    File        f{};
    const char* path = nullptr;

    bool openTruncate(const char* p) {
        path = p;
        SD.mkdir("/cache");
        if (SD.exists(path)) SD.remove(path); // Equivalent to O_TRUNC clean start
        f = SD.open(path, FILE_WRITE);
        return static_cast<bool>(f);
    }
    bool reopenRead() {
        if (f) f.close();
        f = SD.open(path, FILE_READ);
        return static_cast<bool>(f);
    }
    void closeAndRemove() {
        if (f) f.close();
        if (path && SD.exists(path)) SD.remove(path); // 0 residual .dmdz files on SD card!
        path = nullptr;
    }
    ~ScopedSdCacheFile() { closeAndRemove(); }
};

static DmdzStreamDecoder    g_decoder{};
static DmdzSpscByteRing     g_spscRing{};
static const uint8_t*       g_psramPreloadPtr   = nullptr;
static std::atomic<size_t>  g_psramPreloadBytes{0U};
static uint16_t             g_streamTotalFrames = 0U;
static uint32_t             g_frameIntervalUs   = 50000U;
static size_t               g_c1PreloadOff      = 16U;
static uint16_t             g_c1FrameIdx        = 0U;
static uint32_t             g_c1NextDueUs       = 0U;

// -----------------------------------------------------------------------------------------
// STEP 3 (CORE 0): DUAL-TARGET RUNNER (`ESP32-S3` 100% PSRAM / 0 SD vs `esp32dev` 25 MHz SD)
// -----------------------------------------------------------------------------------------
static int openHttpStreamOrDelete(
    const IPAddress& srvIp, const char* host, uint16_t port, const char* method,
    const char* pathAndQuery, size_t& outBodyOff, size_t& outUsed, size_t& outContentLen
) {
    int sock = lwip_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (sock < 0) return -1;
    int one = 1;
    lwip_setsockopt(sock, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));
    struct timeval tv{0, 250000};
    lwip_setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    lwip_setsockopt(sock, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));

    struct sockaddr_in addr{};
    addr.sin_family = AF_INET; addr.sin_port = htons(port); addr.sin_addr.s_addr = static_cast<uint32_t>(srvIp);
    if (lwip_connect(sock, reinterpret_cast<struct sockaddr*>(&addr), sizeof(addr)) != 0) {
        closeSocketZeroTimeWait(sock);
        return -1;
    }

    const int reqLen = snprintf(reinterpret_cast<char*>(g_ioScratch), sizeof(g_ioScratch),
        "%s %s HTTP/1.1\r\nHost: %s:%u\r\nConnection: close\r\n\r\n", method, pathAndQuery, host, port);
    if (!sendAllBounded(sock, g_ioScratch, static_cast<size_t>(reqLen))) {
        closeSocketZeroTimeWait(sock);
        return -1;
    }

    outUsed = 0; outBodyOff = 0; outContentLen = 0;
    while (outUsed + 1U < sizeof(g_ioScratch) && g_wantActive.load(std::memory_order_relaxed)) {
        const int r = lwip_recv(sock, g_ioScratch + outUsed, sizeof(g_ioScratch) - 1U - outUsed, 0);
        if (r <= 0) {
            if (r < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) continue;
            break;
        }
        outUsed += static_cast<size_t>(r);
        g_ioScratch[outUsed] = '\0';
        const char* hdrEnd = strstr(reinterpret_cast<const char*>(g_ioScratch), "\r\n\r\n");
        if (hdrEnd) {
            outBodyOff = static_cast<size_t>((hdrEnd + 4) - reinterpret_cast<const char*>(g_ioScratch));
            for (const char* p = reinterpret_cast<const char*>(g_ioScratch); p < hdrEnd; ++p) {
                if (strncasecmp(p, "Content-Length:", 15) == 0) {
                    outContentLen = static_cast<size_t>(strtoul(p + 15, nullptr, 10));
                    break;
                }
            }
            break;
        }
    }
    return sock;
}

static void purgeServerStreamZeroTimeWait(const IPAddress& srvIp, const char* host, uint16_t port, const char* domain, const char* itemId, const char* dmdId) {
    char delPath[160];
    snprintf(delPath, sizeof(delPath), "/api/v1/%s/stream/%s.rgb565.stream?client_id=%s", domain, itemId, dmdId);
    size_t bOff = 0, used = 0, cLen = 0;
    int delSock = openHttpStreamOrDelete(srvIp, host, port, "DELETE", delPath, bOff, used, cLen);
    closeSocketZeroTimeWait(delSock);
}

bool streamShowcasePhase2(const char* host, uint16_t port, const char* domain, const char* itemId, const char* dmdId) {
    IPAddress srvIp;
    if (!WiFi.hostByName(host, srvIp)) return false;

    char getPath[192];
    snprintf(getPath, sizeof(getPath), "/api/v1/%s/stream/%s.rgb565.stream?purge=false&codec=dmdz2&client_id=%s", domain, itemId, dmdId);
    size_t bodyOff = 0, rxUsed = 0, contentLen = 0;
    int sock = openHttpStreamOrDelete(srvIp, host, port, "GET", getPath, bodyOff, rxUsed, contentLen);
    if (sock < 0 || bodyOff == 0U || memmem(g_ioScratch, bodyOff, " 200 ", 5) == nullptr || contentLen < 18U) {
        closeSocketZeroTimeWait(sock);
        return false;
    }

    size_t rawLeft = rxUsed - bodyOff, rawOff = bodyOff, totalNetRead = 0;
    auto pullNetBytes = [&](uint8_t* dst, size_t want) -> int {
        size_t got = 0;
        uint32_t lastProgressMs = millis();
        while (got < want && totalNetRead < contentLen && g_wantActive.load(std::memory_order_relaxed)) {
            if (rawLeft == 0U) {
                const int r = lwip_recv(sock, g_ioScratch, sizeof(g_ioScratch), 0);
                if (r > 0) { rawLeft = static_cast<size_t>(r); rawOff = 0; lastProgressMs = millis(); }
                else if (r == 0) break;
                else {
                    if (errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR) return -1;
                    if ((millis() - lastProgressMs) > 3500U) return -1;
                    continue;
                }
            }
            const size_t remContent = contentLen - totalNetRead;
            size_t take = (rawLeft < (want - got)) ? rawLeft : (want - got);
            if (take > remContent) take = remContent;
            memcpy(dst + got, g_ioScratch + rawOff, take);
            rawOff += take; rawLeft -= take; got += take; totalNetRead += take;
        }
        return static_cast<int>(got);
    };

    uint8_t hdr[16]{};
    if (pullNetBytes(hdr, 16U) != 16 || memcmp(hdr, "DMDZ", 4) != 0 || hdr[4] != 2U) {
        closeSocketZeroTimeWait(sock);
        return false;
    }
    const uint8_t  fps         = (hdr[5] > 0U) ? hdr[5] : 20U;
    const uint16_t w           = static_cast<uint16_t>(hdr[6]  | (hdr[7]  << 8));
    const uint16_t h           = static_cast<uint16_t>(hdr[8]  | (hdr[9]  << 8));
    const uint16_t totalFrames = static_cast<uint16_t>(hdr[10] | (hdr[11] << 8));
    const uint16_t frameDurMs  = static_cast<uint16_t>(hdr[12] | (hdr[13] << 8));
    if (w != PANEL_W || h != PANEL_H || totalFrames == 0U) {
        closeSocketZeroTimeWait(sock);
        return false;
    }

    g_decoder.init(w, h);
    g_streamTotalFrames = totalFrames;
    g_frameIntervalUs   = (frameDurMs > 0U) ? (static_cast<uint32_t>(frameDurMs) * 1000U) : (1000000U / fps);
    g_c1PreloadOff      = 16U;
    g_c1FrameIdx        = 0U;
    g_c1NextDueUs       = 0U;
    g_presentedFrames.store(0U, std::memory_order_release);
    g_streamFinished.store(false, std::memory_order_release);

    const bool hasPsram = psramFound();

    // =====================================================================================
    // PATH A — ESP32-S3 (Octal PSRAM): 100% PSRAM Preload (<= 4 MB) or 1 MB PSRAM SPSC Ring
    // Strictly ZERO microSD card I/O (operates identically even with no SD card inserted!)
    // =====================================================================================
    if (hasPsram) {
        const size_t freePsram = heap_caps_get_free_size(MALLOC_CAP_SPIRAM);
        const size_t maxPreload = (freePsram > PSRAM_MIN_RESERVE_BYTES)
            ? ((freePsram - PSRAM_MIN_RESERVE_BYTES < PSRAM_MAX_PRELOAD_BYTES)
                ? (freePsram - PSRAM_MIN_RESERVE_BYTES) : PSRAM_MAX_PRELOAD_BYTES)
            : 0U;

        if (contentLen <= maxPreload) {
            uint8_t* preload = static_cast<uint8_t*>(heap_caps_malloc(contentLen, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
            if (!preload) { closeSocketZeroTimeWait(sock); return false; }
            memcpy(preload, hdr, 16U);
            while (totalNetRead < contentLen && g_wantActive.load(std::memory_order_relaxed)) {
                const size_t step = (contentLen - totalNetRead < 4096U) ? (contentLen - totalNetRead) : 4096U;
                if (pullNetBytes(preload + totalNetRead, step) <= 0) break;
            }
            closeSocketZeroTimeWait(sock); // <--- 0 Wi-Fi traffic during entire Phase 2 playback!

            if (totalNetRead == contentLen) {
                g_psramPreloadPtr = preload;
                g_psramPreloadBytes.store(contentLen, std::memory_order_release);
                g_execMode.store(static_cast<uint8_t>(StreamExecMode::PsramPreload), std::memory_order_release);
                while (g_wantActive.load(std::memory_order_relaxed) && !g_streamFinished.load(std::memory_order_acquire)) {
                    vTaskDelay(pdMS_TO_TICKS(5));
                }
            }
            g_execMode.store(static_cast<uint8_t>(StreamExecMode::Idle), std::memory_order_release);
            g_psramPreloadPtr = nullptr;
            heap_caps_free(preload);
            purgeServerStreamZeroTimeWait(srvIp, host, port, domain, itemId, dmdId);
            return g_streamFinished.load(std::memory_order_acquire);
        }

        // Giant > 4 MB 256x64 HD clip: stream through a 1 MB PSRAM SPSC ring from the SAME open HTTP socket
        uint8_t* ringMem = static_cast<uint8_t*>(heap_caps_malloc(PSRAM_HD_SPSC_RING_BYTES, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
        if (!ringMem) { closeSocketZeroTimeWait(sock); return false; }
        g_spscRing.attach(ringMem, PSRAM_HD_SPSC_RING_BYTES);
        g_execMode.store(static_cast<uint8_t>(StreamExecMode::SpscRing), std::memory_order_release);

        uint8_t netChunk[4096];
        while (totalNetRead < contentLen && g_wantActive.load(std::memory_order_relaxed) && !g_streamFinished.load(std::memory_order_acquire)) {
            if (g_spscRing.shouldRefill(sizeof(netChunk))) {
                const size_t want = (g_spscRing.availableToWrite() < sizeof(netChunk)) ? g_spscRing.availableToWrite() : sizeof(netChunk);
                const int got = pullNetBytes(netChunk, want);
                if (got <= 0) break;
                g_spscRing.write(netChunk, static_cast<size_t>(got));
            } else {
                vTaskDelay(pdMS_TO_TICKS(2));
            }
        }
        g_spscRing.eof.store(true, std::memory_order_release);
        closeSocketZeroTimeWait(sock);
        while (g_wantActive.load(std::memory_order_relaxed) && !g_streamFinished.load(std::memory_order_acquire)) {
            vTaskDelay(pdMS_TO_TICKS(5));
        }
        g_execMode.store(static_cast<uint8_t>(StreamExecMode::Idle), std::memory_order_release);
        heap_caps_free(ringMem);
        purgeServerStreamZeroTimeWait(srvIp, host, port, domain, itemId, dmdId);
        return g_streamFinished.load(std::memory_order_acquire);
    }

    // =====================================================================================
    // PATH B — esp32dev (0 PSRAM): Self-Cleaning 25 MHz SD Staging + 8,448 B DRAM SPSC Ring
    // Closes TCP before Frame 0 (0 lwIP pbufs during playback, >= 20 KB free internal DRAM)
    // =====================================================================================
    ScopedSdCacheFile sdStage; // RAII: O_TRUNC on open + automatic SD.remove() on every exit!
    if (!sdStage.openTruncate(kLiveSdStagePath)) {
        closeSocketZeroTimeWait(sock);
        return false;
    }
    sdStage.f.write(hdr, 16U);
    uint8_t stageChunk[2048];
    while (totalNetRead < contentLen && g_wantActive.load(std::memory_order_relaxed)) {
        const size_t step = (contentLen - totalNetRead < sizeof(stageChunk)) ? (contentLen - totalNetRead) : sizeof(stageChunk);
        const int got = pullNetBytes(stageChunk, step);
        if (got <= 0 || sdStage.f.write(stageChunk, static_cast<size_t>(got)) != static_cast<size_t>(got)) break;
    }
    closeSocketZeroTimeWait(sock); // <--- TCP closed BEFORE SPSC allocation & playback (0 Wi-Fi RX jitter!)

    if (totalNetRead != contentLen || !sdStage.reopenRead() || !sdStage.f.seek(16U)) {
        return false; // ScopedSdCacheFile destructor auto-unlinks /cache/showcase_live.dmdz
    }

    uint8_t* sramRing = static_cast<uint8_t*>(heap_caps_malloc(SRAM_SPSC_RING_BYTES, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT));
    if (!sramRing) return false;
    g_spscRing.attach(sramRing, SRAM_SPSC_RING_BYTES);

    uint8_t sdBlock[1024];
    size_t sdRemaining = contentLen - 16U;
    while (sdRemaining > 0U && g_spscRing.availableToWrite() >= sizeof(sdBlock)) {
        const size_t toRead = (sdRemaining < sizeof(sdBlock)) ? sdRemaining : sizeof(sdBlock);
        const size_t n = sdStage.f.read(sdBlock, toRead);
        if (n == 0U) break;
        g_spscRing.write(sdBlock, n);
        sdRemaining -= n;
    }
    if (sdRemaining == 0U) g_spscRing.eof.store(true, std::memory_order_release);

    g_execMode.store(static_cast<uint8_t>(StreamExecMode::SpscRing), std::memory_order_release);
    uint32_t lastPresented = 0U;
    uint32_t lastProgressMs = millis();

    while (g_wantActive.load(std::memory_order_relaxed) && !g_streamFinished.load(std::memory_order_acquire)) {
        const uint32_t curPresented = g_presentedFrames.load(std::memory_order_relaxed);
        if (curPresented != lastPresented) {
            lastPresented = curPresented;
            lastProgressMs = millis();
        } else if ((millis() - lastProgressMs) > 5000U) {
            break; // 5,000 ms Core 1 progress watchdog prevents any 0 FPS stall until turn end!
        }

        if (sdRemaining > 0U && g_spscRing.shouldRefill(sizeof(sdBlock))) {
            const size_t maxFit = g_spscRing.availableToWrite();
            const size_t want   = (maxFit < sizeof(sdBlock)) ? maxFit : sizeof(sdBlock);
            const size_t toRead = (sdRemaining < want) ? sdRemaining : want;
            const size_t n      = sdStage.f.read(sdBlock, toRead);
            if (n == 0U) { sdRemaining = 0U; g_spscRing.eof.store(true, std::memory_order_release); }
            else {
                g_spscRing.write(sdBlock, n);
                sdRemaining -= n;
                if (sdRemaining == 0U) g_spscRing.eof.store(true, std::memory_order_release);
            }
        } else {
            vTaskDelay(pdMS_TO_TICKS(2));
        }
    }

    g_execMode.store(static_cast<uint8_t>(StreamExecMode::Idle), std::memory_order_release);
    heap_caps_free(sramRing);
    sdStage.closeAndRemove(); // Explicitly unlinks /cache/showcase_live.dmdz before HTTP DELETE
    purgeServerStreamZeroTimeWait(srvIp, host, port, domain, itemId, dmdId);
    return g_streamFinished.load(std::memory_order_acquire);
}

// -----------------------------------------------------------------------------------------
// STEP 4 (CORE 1): ZERO-COPY IN-PLACE 60 HZ PRESENTER + `StreamEndHold` (0 HEAP / 0 MUTEX)
// -----------------------------------------------------------------------------------------
bool renderStreamFrameOnCore1(uint16_t* offscreenCanvas565) {
    const auto mode = static_cast<StreamExecMode>(g_execMode.load(std::memory_order_acquire));
    if (mode == StreamExecMode::Idle || g_streamFinished.load(std::memory_order_relaxed)) {
        return false; // StreamEndHold: keep last decoded video frame cleanly on HUB75 (0 redraw / 0 empty Card flash)
    }

    const uint32_t nowUs = static_cast<uint32_t>(esp_timer_get_time());
    if (g_c1NextDueUs != 0U && static_cast<int32_t>(nowUs - g_c1NextDueUs) < 0) {
        return false; // Frame not due yet
    }

    if (mode == StreamExecMode::PsramPreload) {
        const size_t totalBytes = g_psramPreloadBytes.load(std::memory_order_acquire);
        if (!g_psramPreloadPtr || g_c1PreloadOff + 2U > totalBytes) {
            g_streamFinished.store(true, std::memory_order_release);
            return false;
        }
        const uint16_t payloadLen = static_cast<uint16_t>(
            g_psramPreloadPtr[g_c1PreloadOff] | (g_psramPreloadPtr[g_c1PreloadOff + 1U] << 8));
        if (g_c1PreloadOff + 2U + payloadLen > totalBytes ||
            !g_decoder.beginFrame(payloadLen) ||
            !g_decoder.feed(g_psramPreloadPtr + g_c1PreloadOff + 2U, payloadLen, offscreenCanvas565) ||
            !g_decoder.finishFrame()) {
            g_streamFinished.store(true, std::memory_order_release);
            return false;
        }
        g_c1PreloadOff += 2U + payloadLen;
    } else { // StreamExecMode::SpscRing (esp32dev 8,448 B DRAM ring OR ESP32-S3 1 MB PSRAM HD ring)
        uint8_t lenHdr[2]{};
        const size_t avail = g_spscRing.availableToRead();
        if (avail < 2U) {
            if (g_spscRing.eof.load(std::memory_order_acquire)) g_streamFinished.store(true, std::memory_order_release);
            else g_spscRing.consumerNeedsTopUp.store(true, std::memory_order_release);
            return false;
        }
        g_spscRing.peek(lenHdr, 2U);
        const uint16_t payloadLen = static_cast<uint16_t>(lenHdr[0] | (lenHdr[1] << 8));
        if (avail < static_cast<size_t>(2U) + payloadLen) {
            if (g_spscRing.eof.load(std::memory_order_acquire)) g_streamFinished.store(true, std::memory_order_release);
            else g_spscRing.consumerNeedsTopUp.store(true, std::memory_order_release); // Wake sub-1KB tail refill!
            return false;
        }
        g_spscRing.consume(2U);
        if (!g_decoder.beginFrame(payloadLen)) {
            g_streamFinished.store(true, std::memory_order_release);
            return false;
        }
        uint8_t scratch[256];
        uint16_t rem = payloadLen;
        while (rem > 0U) {
            const size_t step = (rem < sizeof(scratch)) ? rem : sizeof(scratch);
            g_spscRing.peek(scratch, step);
            g_spscRing.consume(step);
            if (!g_decoder.feed(scratch, step, offscreenCanvas565)) {
                g_streamFinished.store(true, std::memory_order_release);
                return false;
            }
            rem = static_cast<uint16_t>(rem - step);
        }
        if (!g_decoder.finishFrame()) {
            g_streamFinished.store(true, std::memory_order_release);
            return false;
        }
    }

    g_c1NextDueUs = (g_c1NextDueUs == 0U) ? (nowUs + g_frameIntervalUs) : (g_c1NextDueUs + g_frameIntervalUs);
    if (static_cast<int32_t>(nowUs - g_c1NextDueUs) > static_cast<int32_t>(g_frameIntervalUs)) {
        g_c1NextDueUs = nowUs;
    }
    g_presentedFrames.fetch_add(1U, std::memory_order_relaxed);
    if (++g_c1FrameIdx >= g_streamTotalFrames) {
        g_streamFinished.store(true, std::memory_order_release); // Enters StreamEndHold on last video frame
    }
    // Caller now bursts offscreenCanvas565 to Single HUB75 DMA Buffer via blitCanvas565()
    return true;
}
```

> [!TIP]
> **Control en Vivo Modelo 2A (`dmd_showcase/clients/{dmd_id}/command`)**: Los paneles dedicados Modelo 2A que mantienen una escucha ligera MQTT en `command` gestionan `"skip"`, `"stop"`, `"pause"`, `"resume"` y `"play_card"` (`FrontendSync` / `play_now`) poniendo `g_wantActive = false`, lo que cierra el socket HTTP `DMDZ` v2 con `SO_LINGER {1, 0}` y pasa de inmediato a la nueva ficha.

---

### B. Modelo 2B — Firmware Monolítico ~180 Líneas UDP Pasivo `:4210` `DMDF` (`platformio.ini` + `src/main.cpp`)

Para montajes ultramínimos `supports_local_card: false` (`UDP-PASSIVE` `:4210`), este firmware C++ monolítico y autónomo implementa el pipeline **`Single DMA Buffer (`mxconfig.double_buff = false`) + Lienzo Fuera de Pantalla `GFXcanvas16` + Codificador Bitplane Burst CIE 1931 (`blitCanvas565`) + Dirty-Frame Gating`** usando [`mrfaptastic/ESP32-HUB75-MatrixPanel-I2S-DMA`](https://github.com/mrfaptastic/ESP32-HUB75-MatrixPanel-I2S-DMA). Compila directamente en **ESP32 Clásico (`esp32dev`, sin PSRAM)** y **ESP32-S3 (`esp32-s3-devkitc-1` / Waveshare RGB Matrix con PSRAM)**:

#### `platformio.ini`

```ini
[platformio]
default_envs = esp32dev

[env]
platform = espressif32
framework = arduino
monitor_speed = 115200
lib_deps =
    mrfaptastic/ESP32 HUB75 LED MATRIX PANEL DMA Display @ ^3.0.11
    adafruit/Adafruit GFX Library @ ^1.11.9

; Target 1: Standard ESP32 (WROOM-32 / DevKitC without PSRAM)
[env:esp32dev]
board = esp32dev
build_flags =
    -D CORE_DEBUG_LEVEL=1
    -O2

; Target 2: ESP32-S3 with Octal PSRAM (e.g. Waveshare ESP32-S3-RGB-Matrix / N16R8)
[env:esp32s3]
board = esp32-s3-devkitc-1
board_build.arduino.memory_type = qio_opi
build_flags =
    -D BOARD_HAS_PSRAM
    -D SPIRAM_DMA_BUFFER
    -D CORE_DEBUG_LEVEL=1
    -O2
```

#### `src/main.cpp` (Implementación Monolítica Completa)

```cpp
/**
 * @file main.cpp
 * @brief Monolithic ESP32 / ESP32-S3 HUB75 Receiver for DMD Media Showcase (Mode 2B)
 *        using the "Single DMA Buffer + Offscreen RGB565 Canvas" (`canvas_single`) pipeline.
 *
 * Architectural Highlights (Proven in Production on ArcadeMatrix):
 *  1. Single HUB75 DMA Buffer (`mxconfig.double_buff = false`):
 *     Cuts scarce internal DMA-capable SRAM (`MALLOC_CAP_DMA`) usage by 50% compared to
 *     DMA double-buffering, leaving ample contiguous heap for Wi-Fi + LwIP + UDP on
 *     standard ESP32 boards without PSRAM (`ESP32_STD`).
 *  2. Offscreen Linear RGB565 Canvas (`Adafruit_GFX` / `GFXcanvas16`):
 *     All drawing (idle 60 FPS procedural animation, local HUD overlays, or incoming UDP
 *     frames) happens exclusively in offscreen memory (`2 bytes/pixel`). `clearScreen()` is
 *     NEVER called on the live DMA scanout buffer, eliminating black-frame strobe/flicker.
 *  3. In-Place Multiplexed BCM Bitplane Burst Encoder (`blitCanvas565`):
 *     Encodes upper `(y)` and lower `(y + H/2)` HUB75 scan halves simultaneously with
 *     perceptual CIE 1931 gamma LUTs directly into `frame_buffer[0]` (`~300 us` for 128x32),
 *     bypassing thousands of per-pixel virtual `drawPixel()` calls.
 *  4. Dirty-Frame Gating (`s_completedUdpSeq != s_lastPresentedUdpSeq`):
 *     Core 1 only bursts the offscreen canvas into DMA memory when a brand-new frame is
 *     actually ready, preventing redundant bus contention while I2S scans the panel.
 *  5. Strict Dual-Core Isolation:
 *     - Core 0 (`PRO_CPU`): Wi-Fi, mDNS, periodic HTTP `hello`, lock-free UDP `DMDF` assembly.
 *     - Core 1 (`APP_CPU`): Zero-allocation, zero-mutex 60 Hz canvas composition & DMA commit.
 */

#include <Arduino.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <HTTPClient.h>
#include <ESPmDNS.h>
#include <esp_heap_caps.h>
#include <Adafruit_GFX.h>
#include <atomic>
#include <cstring>
#include <memory>
#include <vector>

#if defined(SPIRAM_DMA_BUFFER)
#include "rom/cache.h"
#endif

// Expose `MatrixPanel_I2S_DMA` internal `frame_buffer` row-plane pointers to our subclass
// for direct in-place BCM bitplane burst encoding (must come AFTER STL headers).
#define private protected
#include <ESP32-HUB75-MatrixPanel-I2S-DMA.h>
#undef private

// =========================================================================================
// STEP 1: PANEL GEOMETRY, NETWORK CONFIGURATION & HARDWARE PIN PROFILES
// =========================================================================================

static constexpr uint16_t MODULE_W     = 64;   // Single HUB75 panel width (typically 64)
static constexpr uint16_t MODULE_H     = 32;   // Single HUB75 panel height (32 or 64)
static constexpr uint16_t CHAIN_LEN    = 2;    // Number of chained panels (2 x 64x32 = 128x32)
static constexpr uint16_t PANEL_W      = MODULE_W * CHAIN_LEN;
static constexpr uint16_t PANEL_H      = MODULE_H;
static constexpr size_t   FRAME_PIXELS = static_cast<size_t>(PANEL_W) * PANEL_H;
static constexpr size_t   FRAME_BYTES  = FRAME_PIXELS * sizeof(uint16_t); // 8,192 B for 128x32

static constexpr uint16_t UDP_PORT          = 4210;
static constexpr uint32_t HELLO_INTERVAL_MS = 15000U;
static constexpr uint32_t UDP_WATCHDOG_MS   = 2500U;

static const char* WIFI_SSID    = "YOUR_WIFI_SSID";
static const char* WIFI_PASS    = "YOUR_WIFI_PASSWORD";
static const char* DMD_ID       = "esp32_passive_128x32";
static const char* CONTENT_LANG = "es"; // Broadcast language ("fr", "en", "es", "de", "it", "pt", "ja")
static const char* SHOWCASE_HELLO_URL = "http://dmdmediashowcase.local:8890/api/v1/clients/hello";

// Classic ESP32 (Xtensa LX6) I2S TX FIFO transmits 16-bit words swapped within each 32-bit pair.
// ESP32-S3 LCD_CAM transmits 16-bit words in natural sequential order.
#ifndef MATRIX_TX_ADJUST
#if defined(CONFIG_IDF_TARGET_ESP32) && !defined(CONFIG_IDF_TARGET_ESP32S3)
#define MATRIX_TX_ADJUST(x) (((x) & 1U) ? ((x) - 1U) : ((x) + 1U))
#else
#define MATRIX_TX_ADJUST(x) (x)
#endif
#endif

// Default GPIO mapping per target architecture (adjust to match your shield/wiring).
// Note: On ESP32-S3 with Octal PSRAM, NEVER assign GPIO 32..37 to HUB75!
static void populateHub75Pins(HUB75_I2S_CFG::i2s_pins& pins) {
#if defined(CONFIG_IDF_TARGET_ESP32S3)
    // Waveshare ESP32-S3-RGB-Matrix / Generic ESP32-S3 PSRAM-safe pinout
    pins.r1 = 4;  pins.g1 = 5;  pins.b1 = 6;
    pins.r2 = 7;  pins.g2 = 15; pins.b2 = 16;
    pins.a  = 18; pins.b  = 8;  pins.c  = 3;
    pins.d  = 42; pins.e  = (PANEL_H >= 64) ? 9 : -1;
    pins.lat = 40; pins.oe = 2; pins.clk = 41;
#else
    // Standard ESP32 (WROOM-32 / DevKitC) HUB75 pinout
    pins.r1 = 25; pins.g1 = 26; pins.b1 = 27;
    pins.r2 = 14; pins.g2 = 12; pins.b2 = 13;
    pins.a  = 33; pins.b  = 32; pins.c  = 22;
    pins.d  = 17; pins.e  = (PANEL_H >= 64) ? 21 : -1;
    pins.lat = 4; pins.oe = 15; pins.clk = 16;
#endif
}

// =========================================================================================
// STEP 2: SINGLE-DMA-BUFFER PANEL SUBCLASS WITH IN-PLACE CIE 1931 BITPLANE BURST ENCODER
// =========================================================================================

// Preserves HUB75 control bits (LAT/OE/address in bits 6..15) while clearing R1G1B1R2G2B2 (bits 0..5).
static constexpr uint16_t HUB75_RGB12_CLEAR_MASK = 0b1111111111000000U;

// Perceptual CIE 1931 lightness curve (8-bit, gamma ~2.2) for silky dark gradients on LEDs.
static const uint8_t kCie1931Lut8[256] = {
      0,   0,   0,   0,   0,   0,   0,   0,   0,   0,   1,   1,   1,   1,   1,   1,
      1,   1,   2,   2,   2,   2,   2,   2,   3,   3,   3,   3,   4,   4,   4,   4,
      5,   5,   5,   5,   6,   6,   6,   7,   7,   7,   8,   8,   8,   9,   9,  10,
     10,  10,  11,  11,  12,  12,  13,  13,  14,  14,  15,  15,  16,  16,  17,  18,
     18,  19,  19,  20,  21,  21,  22,  23,  23,  24,  25,  25,  26,  27,  28,  28,
     29,  30,  31,  32,  32,  33,  34,  35,  36,  37,  38,  38,  39,  40,  41,  42,
     43,  44,  45,  46,  47,  48,  49,  51,  52,  53,  54,  55,  56,  57,  58,  60,
     61,  62,  63,  65,  66,  67,  68,  70,  71,  72,  74,  75,  77,  78,  79,  81,
     82,  84,  85,  87,  88,  90,  91,  93,  94,  96,  98,  99, 101, 103, 104, 106,
    108, 110, 111, 113, 115, 117, 119, 120, 122, 124, 126, 128, 130, 132, 134, 136,
    138, 140, 142, 144, 146, 148, 150, 153, 155, 157, 159, 162, 164, 166, 168, 171,
    173, 175, 178, 180, 183, 185, 188, 190, 193, 195, 198, 201, 203, 206, 208, 211,
    214, 216, 219, 222, 225, 227, 230, 233, 236, 239, 242, 245, 247, 250, 253, 255,
    255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255,
    255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255,
    255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255
};

class SingleBufferCanvasPanel : public MatrixPanel_I2S_DMA {
public:
    using MatrixPanel_I2S_DMA::MatrixPanel_I2S_DMA;

    // Precompute channel LUTs scaled to the configured BCM bit depth (e.g. 6-bit on ESP32_STD, 8-bit on S3).
    void initGammaLuts(uint8_t depth) {
        if (depth < 2) depth = 2;
        if (depth > 8) depth = 8;
        m_depth = depth;
        const uint8_t  shift  = static_cast<uint8_t>(8U - depth);
        const uint16_t round  = (shift > 0U) ? static_cast<uint16_t>(1U << (shift - 1U)) : 0U;
        const uint16_t maxVal = static_cast<uint16_t>((1U << depth) - 1U);

        for (uint16_t r = 0; r < 32; ++r) {
            uint8_t r8 = static_cast<uint8_t>((r << 3) | (r >> 2));
            uint16_t v = static_cast<uint16_t>((kCie1931Lut8[r8] + round) >> shift);
            m_lutR[r]  = static_cast<uint8_t>((v > maxVal) ? maxVal : v);
        }
        for (uint16_t g = 0; g < 64; ++g) {
            uint8_t g8 = static_cast<uint8_t>((g << 2) | (g >> 4));
            uint16_t v = static_cast<uint16_t>((kCie1931Lut8[g8] + round) >> shift);
            m_lutG[g]  = static_cast<uint8_t>((v > maxVal) ? maxVal : v);
        }
        for (uint16_t b = 0; b < 32; ++b) {
            uint8_t b8 = static_cast<uint8_t>((b << 3) | (b >> 2));
            uint16_t v = static_cast<uint16_t>((kCie1931Lut8[b8] + round) >> shift);
            m_lutB[b]  = static_cast<uint8_t>((v > maxVal) ? maxVal : v);
        }
    }

    // Burst-encode a linear RGB565 offscreen canvas directly into the single active DMA buffer (`frame_buffer[0]`).
    // Because every bitplane word is overwritten in-place without clearing first, there is zero black strobe.
    void blitCanvas565(const uint16_t* canvas, uint16_t canvasW, uint16_t canvasH) {
        if (!canvas || !initialized) return;
        const uint16_t w   = static_cast<uint16_t>(PIXELS_PER_ROW);
        const uint16_t rpf = static_cast<uint16_t>(ROWS_PER_FRAME); // PANEL_H / 2 (1/16 or 1/32 scan)
        if (canvasW != w || canvasH != static_cast<uint16_t>(m_cfg.mx_height)) return;

        auto& dmaFb = frame_buffer[0]; // Single DMA buffer (`double_buff == false`)
        if (dmaFb.rowBits.size() < rpf) return;

        for (uint16_t y = 0; y < rpf; ++y) {
            const uint16_t* upperRow = canvas + (static_cast<size_t>(y) * w);
            const uint16_t* lowerRow = canvas + (static_cast<size_t>(y + rpf) * w);

            for (uint8_t p = 0; p < m_depth; ++p) {
                uint16_t* dmaRow = dmaFb.rowBits[y]->getDataPtr(p);
                if (!dmaRow) continue;

                for (uint16_t x = 0; x < w; ++x) {
                    const uint16_t c1 = upperRow[x];
                    const uint16_t c2 = lowerRow[x];

                    const uint16_t r1 = (m_lutR[(c1 >> 11) & 0x1FU] >> p) & 1U;
                    const uint16_t g1 = (m_lutG[(c1 >> 5)  & 0x3FU] >> p) & 1U;
                    const uint16_t b1 = (m_lutB[ c1        & 0x1FU] >> p) & 1U;

                    const uint16_t r2 = (m_lutR[(c2 >> 11) & 0x1FU] >> p) & 1U;
                    const uint16_t g2 = (m_lutG[(c2 >> 5)  & 0x3FU] >> p) & 1U;
                    const uint16_t b2 = (m_lutB[ c2        & 0x1FU] >> p) & 1U;

                    const uint16_t rgb12 = static_cast<uint16_t>(
                        r1 | (g1 << 1) | (b1 << 2) | (r2 << 3) | (g2 << 4) | (b2 << 5)
                    );
                    const uint16_t ax = MATRIX_TX_ADJUST(x);
                    dmaRow[ax] = static_cast<uint16_t>((dmaRow[ax] & HUB75_RGB12_CLEAR_MASK) | rgb12);
                }

#if defined(SPIRAM_DMA_BUFFER)
                // Flush CPU dcache line to SPIRAM so LCD_CAM DMA observes updated bitplanes immediately.
                Cache_WriteBack_Addr(reinterpret_cast<uint32_t>(dmaRow), static_cast<uint32_t>(w * sizeof(uint16_t)));
#endif
            }
        }
    }

private:
    uint8_t m_depth = 6;
    uint8_t m_lutR[32]{};
    uint8_t m_lutG[64]{};
    uint8_t m_lutB[32]{};
};

// =========================================================================================
// STEP 3: LOCK-FREE DUAL-CORE BUFFERS (UDP STAGING ON CORE 0 -> OFFSCREEN CANVAS ON CORE 1)
// =========================================================================================

static SingleBufferCanvasPanel* g_panel  = nullptr;
static GFXcanvas16*             g_canvas = nullptr; // Core 1 private offscreen canvas (full Adafruit_GFX API)

// Ping-pong RGB565 buffers for tear-free UDP `DMDF` packet reassembly on Core 0.
// Allocated in PSRAM when present, otherwise in internal SRAM (`2 x 8 KB = 16 KB` for 128x32).
static uint16_t*             g_udpSlots[2]        = {nullptr, nullptr};
static std::atomic<uint8_t>  s_frontUdpIdx{0};
static std::atomic<uint32_t> s_completedUdpSeq{0};
static std::atomic<uint32_t> s_lastUdpPacketMs{0};
static std::atomic<bool>     s_streamActive{false};

static uint16_t* allocRgb565Buffer(size_t bytes) {
    uint16_t* buf = nullptr;
    if (psramFound()) {
        buf = static_cast<uint16_t*>(heap_caps_malloc(bytes, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
    }
    if (!buf) {
        buf = static_cast<uint16_t*>(heap_caps_malloc(bytes, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT));
    }
    if (buf) {
        memset(buf, 0, bytes);
    }
    return buf;
}

// =========================================================================================
// STEP 4: CORE 0 NETWORK WORKER (WIFI + HTTP HELLO + LOCK-FREE UDP `DMDF` REASSEMBLER)
// =========================================================================================

static void netWorkerTask(void*) {
    WiFi.mode(WIFI_STA);
    // CRITICAL: Disable Wi-Fi modem power-save sleep so 100 ms DTIM intervals never stall UDP packets!
    WiFi.setSleep(false);
#if defined(CONFIG_IDF_TARGET_ESP32) && !defined(CONFIG_IDF_TARGET_ESP32S3)
    // Cap RF TX bursts on classic ESP32 to prevent transient USB 5V rail voltage dips during HUB75 scanout.
    WiFi.setTxPower(WIFI_POWER_17dBm);
#endif
    WiFi.begin(WIFI_SSID, WIFI_PASS);
    while (WiFi.status() != WL_CONNECTED) {
        vTaskDelay(pdMS_TO_TICKS(250));
    }
    MDNS.begin(DMD_ID);

    WiFiUDP udp;
    udp.begin(UDP_PORT);

    uint8_t  pkt[1440]; // 10-byte `<4sHBBH` header + up to 1408-byte RGB565LE slice (<= 1418 B < Wi-Fi MTU)
    uint8_t  backIdx      = 1;
    uint16_t curFrameSeq  = 0xFFFFU;
    uint64_t chunkMask    = 0ULL;
    uint32_t lastHelloMs  = 0U;

    for (;;) {
        const uint32_t now = millis();

        // 4.1 Periodic non-blocking HTTP Hello announcement (registers IP + geometry in `./data/dmd_profiles.json`).
        // Skip HTTP heartbeat while UDP packets are actively streaming so socket read latency stays < 1 ms.
        const bool activelyReceiving = s_streamActive.load(std::memory_order_relaxed) &&
                                       ((now - s_lastUdpPacketMs.load(std::memory_order_relaxed)) < 1200U);
        if (!activelyReceiving && WiFi.status() == WL_CONNECTED &&
            (lastHelloMs == 0U || (now - lastHelloMs) >= HELLO_INTERVAL_MS)) {
            lastHelloMs = now;
            HTTPClient http;
            http.setTimeout(1200);
            if (http.begin(SHOWCASE_HELLO_URL)) {
                http.addHeader("Content-Type", "application/json");
                char body[256];
                const IPAddress ip = WiFi.localIP();
                snprintf(
                    body, sizeof(body),
                    "{\"dmd_id\":\"%s\",\"config_source\":\"server\",\"supports_local_card\":false,"
                    "\"width\":%u,\"height\":%u,\"udp_ip\":\"%u.%u.%u.%u\",\"udp_port\":%u,\"lang\":\"%s\"}",
                    DMD_ID, PANEL_W, PANEL_H, ip[0], ip[1], ip[2], ip[3], UDP_PORT, CONTENT_LANG
                );
                http.POST(reinterpret_cast<uint8_t*>(body), strlen(body));
                http.end();
            }
        }

        // 4.2 Drain all pending UDP `DMDF` datagrams in a tight burst before yielding.
        int pktSize = udp.parsePacket();
        if (pktSize > 10 && pktSize <= static_cast<int>(sizeof(pkt))) {
            while (pktSize > 10 && pktSize <= static_cast<int>(sizeof(pkt))) {
                const int len = udp.read(pkt, sizeof(pkt));
                if (len > 10 && memcmp(pkt, "DMDF", 4) == 0) {
                    const uint16_t seq         = static_cast<uint16_t>(pkt[4] | (pkt[5] << 8));
                    const uint8_t  chunkIdx    = pkt[6];
                    const uint8_t  totalChunks = (pkt[7] > 0U) ? pkt[7] : 1U;
                    const uint16_t byteOff     = static_cast<uint16_t>(pkt[8] | (pkt[9] << 8));
                    const size_t   payloadLen  = static_cast<size_t>(len - 10);

                    if (seq != curFrameSeq) {
                        curFrameSeq = seq;
                        chunkMask   = 0ULL;
                    }

                    if (chunkIdx < totalChunks && totalChunks <= 64U && (byteOff + payloadLen) <= FRAME_BYTES) {
                        memcpy(reinterpret_cast<uint8_t*>(g_udpSlots[backIdx]) + byteOff, pkt + 10, payloadLen);
                        chunkMask |= (1ULL << chunkIdx);

                        const uint64_t expectedMask = (totalChunks == 64U) ? ~0ULL : ((1ULL << totalChunks) - 1ULL);
                        if (chunkMask == expectedMask) {
                            chunkMask = 0ULL;
                            // Publish completed frame lock-free to Core 1 and swap Core 0 staging slot.
                            const uint8_t prevFront = s_frontUdpIdx.load(std::memory_order_relaxed);
                            s_frontUdpIdx.store(backIdx, std::memory_order_release);
                            backIdx = prevFront;
                            s_completedUdpSeq.fetch_add(1U, std::memory_order_release);
                            s_streamActive.store(true, std::memory_order_release);
                            // Pre-seed next back buffer with the just-completed frame so any single lost
                            // UDP slice in a future frame preserves prior pixels instead of black tearing.
                            memcpy(g_udpSlots[backIdx], g_udpSlots[s_frontUdpIdx.load(std::memory_order_relaxed)], FRAME_BYTES);
                        }
                        s_lastUdpPacketMs.store(millis(), std::memory_order_release);
                    }
                }
                pktSize = udp.parsePacket();
            }
        } else {
            // 4.3 Local 2,500 ms UDP inactivity watchdog: smoothly return to idle animation on EOF or server reboot.
            const uint32_t lastPkt = s_lastUdpPacketMs.load(std::memory_order_acquire);
            if (s_streamActive.load(std::memory_order_relaxed) && (millis() - lastPkt) > UDP_WATCHDOG_MS) {
                s_streamActive.store(false, std::memory_order_release);
            }
            vTaskDelay(pdMS_TO_TICKS(1));
        }
    }
}

// =========================================================================================
// STEP 5: CORE 1 REAL-TIME 60 HZ RENDER LOOP (OFFSCREEN CANVAS -> DIRTY-GATED SINGLE DMA)
// =========================================================================================

// Non-blocking procedural waiting animation rendered strictly into the offscreen `GFXcanvas16`.
static void renderWaitingAnimationToCanvas(GFXcanvas16& canvas, uint32_t nowMs) {
    uint16_t* dst = canvas.getBuffer();
    const uint32_t t = nowMs >> 4;
    for (uint16_t y = 0; y < PANEL_H; ++y) {
        uint16_t* row = dst + (static_cast<size_t>(y) * PANEL_W);
        for (uint16_t x = 0; x < PANEL_W; ++x) {
            const uint8_t  v = static_cast<uint8_t>((x * 5U + y * 9U + t) & 0x3FU);
            const uint16_t r = static_cast<uint16_t>((v >> 2) & 0x1FU);
            const uint16_t g = static_cast<uint16_t>((v >> 1) & 0x3FU);
            const uint16_t b = static_cast<uint16_t>((v >> 1) & 0x1FU);
            row[x] = static_cast<uint16_t>((r << 11) | (g << 5) | b);
        }
    }
}

void setup() {
    Serial.begin(115200);

    // 5.1 Allocate offscreen `GFXcanvas16` + lock-free UDP staging buffers BEFORE Wi-Fi fragments heap.
    g_canvas      = new GFXcanvas16(PANEL_W, PANEL_H);
    g_udpSlots[0] = allocRgb565Buffer(FRAME_BYTES);
    g_udpSlots[1] = allocRgb565Buffer(FRAME_BYTES);
    if (!g_canvas || !g_canvas->getBuffer() || !g_udpSlots[0] || !g_udpSlots[1]) {
        Serial.println("[FATAL] Failed to allocate offscreen RGB565 buffers!");
        for (;;) { delay(1000); }
    }

    // 5.2 Configure HUB75 with SINGLE DMA BUFFER (`mxconfig.double_buff = false`).
    HUB75_I2S_CFG::i2s_pins pins{};
    populateHub75Pins(pins);
    HUB75_I2S_CFG mxconfig(MODULE_W, MODULE_H, CHAIN_LEN, pins);

    // 6-bit BCM depth (64 perceptual CIE levels/channel) fits comfortably in internal DMA SRAM on ESP32_STD;
    // upgrade automatically to 8-bit BCM depth when PSRAM is available (e.g. ESP32-S3).
    const uint8_t colorDepth = psramFound() ? 8U : 6U;
    mxconfig.setPixelColorDepthBits(colorDepth);
    mxconfig.double_buff      = false; // <--- CRITICAL: Single DMA Buffer saves 50% internal DMA DRAM!
    mxconfig.min_refresh_rate = 90;
    mxconfig.latch_blanking   = 4;
    mxconfig.clkphase         = false;
    mxconfig.driver           = HUB75_I2S_CFG::SHIFTREG; // Or FM6126A / ICN2038S depending on your LED panels

    g_panel = new SingleBufferCanvasPanel(mxconfig);
    if (!g_panel->begin()) {
        Serial.println("[FATAL] HUB75 Single-Buffer DMA allocation failed!");
        for (;;) { delay(1000); }
    }
    g_panel->initGammaLuts(colorDepth);
    g_panel->setBrightness8(96); // 0..255 safe cabinet brightness

    // Commit clean black Frame 0 once at boot via the offscreen canvas.
    g_canvas->fillScreen(0x0000);
    g_panel->blitCanvas565(g_canvas->getBuffer(), PANEL_W, PANEL_H);

    // 5.3 Launch network & UDP reassembly worker strictly pinned to Core 0 (`PRO_CPU`).
    xTaskCreatePinnedToCore(netWorkerTask, "ShowcaseUdpNet", 6144, nullptr, 1, nullptr, 0);
}

void loop() {
    // Runs on Core 1 (`APP_CPU`): strictly ZERO heap allocation and ZERO mutex!
    static uint32_t s_lastPresentedUdpSeq = 0U;
    static uint32_t s_lastFrameTickMs     = 0U;

    const uint32_t now = millis();
    if ((now - s_lastFrameTickMs) < 16U) { // Pace Core 1 composition loop at ~60 Hz (16.6 ms)
        vTaskDelay(pdMS_TO_TICKS(1));
        return;
    }
    s_lastFrameTickMs = now;

    bool canvasDirty = false;

    if (s_streamActive.load(std::memory_order_acquire)) {
        const uint32_t latestSeq = s_completedUdpSeq.load(std::memory_order_acquire);
        // Dirty-Frame Gating: ONLY touch the offscreen canvas & Single DMA Buffer when a new UDP frame arrived!
        if (latestSeq != s_lastPresentedUdpSeq) {
            const uint8_t frontIdx = s_frontUdpIdx.load(std::memory_order_acquire);
            memcpy(g_canvas->getBuffer(), g_udpSlots[frontIdx], FRAME_BYTES);

            // Optional hook for custom firmwares: draw local Adafruit_GFX HUD / score / clock overlays here
            // into `g_canvas` (e.g. `g_canvas->setCursor(...); g_canvas->print(...);`) before DMA burst!

            s_lastPresentedUdpSeq = latestSeq;
            canvasDirty = true;
        }
    } else {
        // Boot / Warming / Idle state: compose smooth 60 FPS animation in offscreen canvas.
        renderWaitingAnimationToCanvas(*g_canvas, now);
        canvasDirty = true;
    }

    // Commit offscreen canvas to Single HUB75 DMA Buffer ONLY when dirty (in-place burst, zero black clear).
    if (canvasDirty) {
        g_panel->blitCanvas565(g_canvas->getBuffer(), PANEL_W, PANEL_H);
    }
}
```

---

### C. Callback Opcional de Comandos en Vivo Modelo 2A (`dmd_showcase/clients/{dmd_id}/command`)

Cuando un panel dedicado Modelo 2A (`ESP32-S3` o `ESP32_STD` sin WebUI local) mantiene un suscriptor ligero MQTT abierto para recibir `Skip` / `Pause` / `Play Now` en `< 50 ms` mientras reproduce por HTTP `1.1` `DMDZ` v2 sin pérdida:

```cpp
void onHybridCommandMessage(const char* topic, const char* jsonPayload) {
    if (strstr(topic, "/command") == nullptr) return;
    // action: "play_card" | "skip" | "pause" | "resume" | "stop"
    if (strstr(jsonPayload, "\"skip\"") || strstr(jsonPayload, "\"stop\"")) {
        // Exits streamShowcasePhase2() -> closes HTTP TCP socket (SO_LINGER {1,0}), unlinks SD cache & purges item!
        g_wantActive.store(false, std::memory_order_release);
    } else if (strstr(jsonPayload, "\"pause\"")) {
        g_paused.store(true, std::memory_order_release);
    } else if (strstr(jsonPayload, "\"resume\"")) {
        g_paused.store(false, std::memory_order_release);
    } else if (strstr(jsonPayload, "\"play_card\"")) {
        // Immediate play_now preemption pushed by WebUI or FrontendSync
        g_wantActive.store(false, std::memory_order_release);
        parseCardIntoState(jsonPayload);
        g_preemptWithNewCard.store(true, std::memory_order_release);
    }
}
```

---

## 5. Referencia API REST y MQTT: Idioma (`lang`), Búsqueda Filtrada, Cola Bajo Demanda y `FrontendSync`

Todos los perfiles DMD gestionados en el servidor, controles en vivo, búsquedas multilingües e integraciones con frontends arcade (`FrontendSync`) se exponen mediante la API REST FastAPI (`:8890`) y se sincronizan por MQTT (`:1883`).

### 5.1 Búsqueda Filtrada, Referenciales y Cadenas de Fuentes Configurables (`GET /api/v1/{domain}/search`, `/filters`)

Consulta la cadena multifuente configurable (`source_policies` en `/api/v1/admin/config`: `IGDB v4`, `ScreenScraper`, `ArcadeItalia`, `Libretro/Wikidata` para `games`; `TMDB` + `iTunes` para `movies`; `TMDB` + `TheTVDB v4` + `TVMaze` para `series`; `Jikan/AnimeThemes` + `AniList` para `anime`) en el idioma de emisión solicitado (`lang`) con filtros opcionales.

- **Enriquecimiento entre Fuentes (`enrich_missing`) y Procedencia (`source_used`)**: Cuando a la fuente primaria le falta una marquesina arcade, carátula HD o tráiler/gameplay, `CandidateAggregator` completa automáticamente los activos faltantes desde las fuentes secundarias sin sobrescribir los metadatos primarios, informando la procedencia simple o compuesta (ej. `"source_used": "igdb+arcadeitalia"`). Si la fuente primaria no devuelve resultados o está en enfriamiento de cuota, pasa de inmediato a la fuente secundaria.
- **Referencial Relacional de 66 Sistemas (`GET /api/v1/games/filters`)**: Expone **66 sistemas retro, arcade, portátiles y microordenadores canónicos** (`cps1`, `cps2`, `cps3`, `neogeo`, `mame`, `megadrive`, `snes`, `pcengine`, `saturn`, `dreamcast`, `psx`, ...), cada uno con `supported_genres` y `supported_decades` (más alias `genres`/`decades`) para el filtrado dinámico por etiquetas en `ArcadeMatrix` (ESP32) y `ArcadeMatrix_RPi`.

```bash
curl -s "http://dmdmediashowcase.local:8890/api/v1/games/search?q=sf2x&lang=es&systems=cps2&genres=fighting&limit=8" | jq .
```

| Parámetro | Tipo | Descripción |
| :--- | :--- | :--- |
| `q` | `string` | Texto del título o alias de ROM arcade (`sf2x`, `streets of rage`, `akira`, `blade runner`). |
| `lang` | `string` | Idioma objetivo para título, sinopsis y carátulas regionales (`fr`, `en`, `es`, `de`, `it`, `ja`). |
| `systems` | `string` | IDs canónicos de sistemas entre las 66 plataformas (`cps2`, `neogeo`, `megadrive`, `snes`, `mame`, ...). |
| `genres` | `string` | IDs canónicos de géneros separados por comas (`fighting`, `shmup`, `platform`, `scifi`, ...). |
| `decades` | `string` | Filtro de décadas separado por comas (`1970s`, `1980s`, `1990s`, `2000s`, ...). |
| `limit` | `int` | Número máximo de candidatos devueltos (`1..25`, por defecto `8`). |

---

### 5.2 Clientes DMD Conectados y Perfiles Persistentes (`./data/dmd_profiles.json`)

- **`GET /api/v1/clients`** — Lista todos los paneles DMD descubiertos y configurados (`client` y `server`), su estado en línea, `config_source`, `supports_local_card`, geometría, `udp_ip:udp_port`, título activo y cola bajo demanda.
- **`POST /api/v1/clients/hello`** — Endpoint HTTP de anuncio / heartbeat (`ClientHelloPayload`) para receptores pasivos Modelo 2B sin MQTT.
- **`GET /api/v1/clients/{dmd_id}/profile`** y **`DELETE /api/v1/clients/{dmd_id}/profile`** — Consulta o elimina un perfil DMD guardado.
- **`PUT /api/v1/clients/{dmd_id}/profile`** — Guarda el perfil gestionado en el servidor y su `playlist` de rotación dentro de `./data/dmd_profiles.json`, recargando al instante su preparación `N+1`:

```bash
curl -X PUT "http://dmdmediashowcase.local:8890/api/v1/clients/esp32_passive_128x32/profile" \
  -H "Content-Type: application/json" \
  -d '{
    "display_name": "Topper Bartop 128x32",
    "config_source": "server",
    "supports_local_card": false,
    "always_stream_udp": true,
    "udp_ip": "192.168.1.60",
    "udp_port": 4210,
    "width": 128,
    "height": 32,
    "lang": "es",
    "inter_item_gap_s": 1.0,
    "playlist": [
      {
        "enabled": true,
        "domain": "games",
        "count": 2,
        "systems": ["neogeo", "cps2", "megadrive", "snes"],
        "genres": ["fighting", "shmup", "beatemup"],
        "decades": ["1990s"],
        "video_mode": "auto_action",
        "color_boost": "pixel_art",
        "jacket_panorama": true,
        "include_video": true,
        "video_max_duration_s": 10.0,
        "video_fps": 20,
        "text_scroll_speed": "6"
      },
      {
        "enabled": true,
        "domain": "anime",
        "count": 1,
        "video_type": "opening",
        "video_mode": "auto_action",
        "color_boost": "anime"
      }
    ]
  }'
```

---

### 5.3 Cola Prioritaria Bajo Demanda (`GET / POST / DELETE /api/v1/clients/{dmd_id}/queue`, `POST /queue/async`, `POST /api/v1/{domain}/on-demand`)

Consulta (`GET` — incluyendo la procedencia `source_used` de cada elemento), envía (`POST /queue` síncrono o `POST /queue/async` no bloqueante `< 3 ms` `202 Accepted`), elimina una entrada individual (`DELETE /api/v1/clients/{dmd_id}/queue/{queue_id}`) o **vacía toda la cola e interrumpe los procesos de conversión activos (`DELETE /api/v1/clients/{dmd_id}/queue`)** — ya sea mediante el `candidate_id` devuelto por `/search` o mediante `{domain, query, fallback_query, systems, genres, decades, lang}` (también soportado en `POST /api/v1/{domain}/on-demand`):

- **`mode: "enqueue_next"`** *(Por defecto)*: Transcodifica el elemento con prioridad alta (`HIGH_ON_DEMAND`) y lo reproduce justo al terminar el elemento actual.
- **`mode: "play_now"`**: Interrumpe de inmediato la emisión en curso (`stop`/`play_card` por MQTT + corte del stream UDP `ffmpeg -re`) y lanza el título solicitado en cuanto termina su transcodificación.
- **`POST /api/v1/clients/{dmd_id}/queue/async`** *(Recomendado para firmware embebido y `FrontendSync`)*: Registra de inmediato un marcador `preparing` y planifica el scraping + transcodificación en segundo plano devolviendo `202 Accepted` en `< 3 ms` sin bloquear sockets HTTP. Devuelve `media_signature` (SHA-256 `12-hex` sobre los ajustes efectivos de Card, capítulos, duración de vídeo y geometría) y `target_relpath` (`showcase[_tate]/<system>/<rom>.dmdz`).
- **`if_none_match_sig`** *(Comprobación condicional `12-hex` opcional para Actualización Inteligente en MicroSD)*: Cuando un DMD ya tiene `/showcase[_tate]/<system>/<rom>.{dmdz,gif}` en su tarjeta MicroSD y desea comprobar si cambió el diseño/tema de Card, capítulos, idioma o duración máx. de vídeo (incluidos los perfiles de Estudio `domain_styles` del servidor), enviar `if_none_match_sig` evalúa la firma efectiva en `< 0,5 ms`: si coincide, Showcase responde `{"status": "not_modified", "item": {"status": "not_modified", "up_to_date": true, "media_signature": "..."}}` con **cero búsquedas en scrapers y cero transcodificación**; en caso contrario, programa la regeneración normalmente.
- **`fallback_query`** *(Título legible de respaldo opcional)*: Consulta secundaria (ej. `"Metal Slug X - Super Vehicle-001"` extraída de `Game=` en Recalbox o `$5` en Batocera) utilizada automáticamente cuando el nombre corto de ROM MAME/FBNeo/consola en `query` (ej. `"mslugx"`) no obtiene coincidencia directa.
- **`DELETE /api/v1/clients/{dmd_id}/queue`** *(Vaciado Total de Cola + Corte de `1..N` Árboles de Procesos del SO)*: Elimina todos los elementos en cola/listos para `dmd_id`, cancela la tarea `asyncio` en curso y **mata de inmediato los `1..N` árboles de procesos de conversión activos** (`dmd_show_converter` / `dmd_gif_converter`, `ffmpeg`, `yt-dlp`) registrados bajo `dmd_id` (`os.killpg` en POSIX / `taskkill /F /T` en Windows), sin afectar al `ProcessPoolExecutor` de la rotación autónoma `N+1`.
- **`mark_seen: true | false`**: Controla si la reproducción se registra en `./data/seen_history.json`.

```bash
# Encolar por candidate_id obtenido en /api/v1/{domain}/search
curl -X POST "http://dmdmediashowcase.local:8890/api/v1/clients/esp32_passive_128x32/queue" \
  -H "Content-Type: application/json" \
  -d '{
    "domain": "movies",
    "candidate_id": "tmdb:movie:78",
    "lang": "es",
    "mode": "enqueue_next",
    "mark_seen": true
  }'

# Abortar todas las conversiones activas (1..N árboles de procesos del SO) y vaciar la cola de un DMD
curl -X DELETE "http://dmdmediashowcase.local:8890/api/v1/clients/esp32_ABCDEF_games_128x32_sync/queue"
```

---

### 5.4 Control de Reproducción en Vivo (`POST /api/v1/clients/{dmd_id}/control`)

Controla cualquier DMD activo en tiempo real desde la WebUI de Showcase, Home Assistant o scripts externos (enrutado hacia MQTT `dmd_showcase/clients/{dmd_id}/command` y directamente sobre `FfmpegUdpClockStreamer` para receptores pasivos):

```bash
# Acciones soportadas: "skip" | "pause" | "resume" | "stop"
curl -X POST "http://dmdmediashowcase.local:8890/api/v1/clients/esp32_passive_128x32/control" \
  -H "Content-Type: application/json" \
  -d '{"action": "skip"}'
```

---

### 5.5 Protocolo de Integración `FrontendSync` y Corte de Procesos de Conversión (Recalbox / Batocera / RetroPie / RetroBat / LaunchBox / Playnite)

En máquinas recreativas, consolas o HTPC con **Recalbox**, **Batocera**, **RetroPie**, **RetroBat**, **LaunchBox / BigBox** o **Playnite**, **`FrontendSync`** convierte su DMD HUB75 en una marquesina/topper reactivo sincronizado con el juego explorado o iniciado por el jugador, regresando automáticamente a la rotación Showcase sin repetición en reposo:

1. **Ranura Aislada `{dmd_id}_sync` y Doble Búsqueda (`query` + `fallback_query`, `mark_seen: false`)**:
   - `FrontendSync` (tanto en `ArcadeMatrix` ESP32 como en `ArcadeMatrix_RPi`) apunta a un identificador de cliente efímero dedicado con sufijo **`_sync`** (ej. `esp32_ABCDEF_games_128x32_sync` o `rpi_<serial>_games_128x32_sync`). En el servidor, las ranuras `*_sync` quedan aisladas del `DualSlotPipeline` de rotación autónoma (`0` precalentamiento `N+1`, ocultas de las listas persistentes e ignoradas por los oyentes `/command` de rotación).
   - Invoca `POST /api/v1/clients/{sync_id}/queue/async` con `query` (nombre base de ROM, ej. `"mslugx"`), `fallback_query` opcional (título legible de `Game=` en Recalbox o `$5` en Batocera, ej. `"Metal Slug X"`), `mode: "play_now"` y **`mark_seen: false`** (`202 Accepted` en `< 3 ms`), sin contaminar `./data/seen_history.json`.
2. **Transporte del Stream en Juego (`ShowcaseStreamPlayer` + `DmdzStreamClient`, `purge=false`)**:
   - En `ArcadeMatrix` ESP32, `FrontendSyncEngine` + `InGameShowcaseEngine` (`allowsOverlay() == false`) comparten el 100 % de `engines::showcase::ShowcaseStreamPlayer`, `net::DmdzStreamClient` y `net::RawMqttSocket`: cuando `/queue` indica `ready` (dentro de un margen de preparación de `120 s` para cold-starts de `yt-dlp` + `ffmpeg` + `dmd_show_converter`), Core 0 descarga `GET /api/v1/games/stream/{item_id}.rgb565.stream?purge=false&codec=dmdz2` (incluyendo `X-DMD-Media-Sig` y el tráiler de metadatos `DMDM` `[u16 0x0000] + "DMDMETA:{...}" + [u16 len] + "DMDM"`) en `/cache/showcase_sync.dmdz` autolimpiable (`esp32dev` cola SD `25 MHz` abierta con `O_TRUNC` + anillo SPSC `8.448–9.216 B`) o en PSRAM Octal (`ESP32-S3` precarga `<= 4 MB` o anillo SPSC PSRAM `1 MB` en `256x64` HD) con **Late Preemption** (`waitFirstFrameBeforeLive = true`), manteniendo `purge=false` durante los ciclos `once` / `loop` / `alternating`.
3. **Guardado Progresivo en MicroSD (`ingame_save_to_sd`) y Actualización Inteligente por Metadatos (`ingame_override_existing`)**:
   - **Resolución Offline `.dmdz` Prioritaria + Compatibilidad `.gif`**: `ArcadeMatrix` y `ArcadeMatrix_RPi` buscan primero `/showcase[_tate]/<system>/<rom>.dmdz` (`DMDZ` v2 True-RGB565 de 16 bits sin pérdidas, idéntico a la salida Recalbox `.dmdz` del Batch Scraper) manteniendo soporte completo para `.gif`.
   - **Guardado Atómico Sin Copia en MicroSD**: Cuando `ingame_save_to_sd` está activado y la descarga HTTP alcanza el **100 % de `Content-Length`** sin errores, `esp32dev` ejecuta un `sd.rename("/cache/showcase_sync.dmdz", "/showcase[_tate]/<system>/<rom>.dmdz")` atómico en $O(1)$ (`0` escrituras flash extra), mientras que `ESP32-S3` y `ArcadeMatrix_RPi` confirman atómicamente `.dmdz.tmp` -> `.dmdz` (eliminando cualquier `.gif` antiguo sustituido). Nunca se guardan descargas incompletas.
   - **Comparación Inteligente de Firma (`if_none_match_sig`)**: Cuando `ingame_override_existing` está activado y existe un archivo en la MicroSD, el cliente lee su firma `sig` (`12-hex`) en $O(1)$ (`<= 384 B` finales en `.dmdz` o `<= 1.024 B` iniciales `GIF89a 0x21 0xFE` en `.gif`) y envía `if_none_match_sig` en `POST /queue/async`. Si recibe `"not_modified"` (o si Showcase está apagado/inalcanzable), reproduce de inmediato el archivo local de la SD (`0` descargas, `0` reescrituras SD); si cambió el formato de Card o la duración de vídeo, reproduce el nuevo stream y actualiza atómicamente la MicroSD.
4. **Protocolo Obligatorio de Corte de Procesos al Salir del Juego (`DELETE /api/v1/clients/{sync_id}/queue`)**:
   - **Por qué el corte de procesos forma parte del protocolo**: Si el jugador sale de un juego (`status: "browsing"` o `"stopped"`) o lanza otro título mientras `yt-dlp` / `ffmpeg` / `dmd_show_converter` sigue transcodificando, dejar conversiones huérfanas satura CPU/RAM/red y bloquea los lanzamientos siguientes.
   - **Aislamiento en Servidor por Grupos de Procesos del SO (`1..N` procesos por `dmd_id`)**: Para clientes `*_sync`, el servidor ejecuta la conversión en grupos de procesos del SO aislados (`start_new_session=True` en POSIX / `CREATE_NEW_PROCESS_GROUP` en Windows) fuera del `ProcessPoolExecutor`, indexando `1..N` PIDs activos por `dmd_id`. Llamar a **`DELETE /api/v1/clients/{sync_id}/queue`** cancela las tareas pendientes y mata **todos** los árboles de procesos activos (`os.killpg(pgid, SIGKILL)` / `taskkill /F /T`) de `{sync_id}` en `< 20 ms`, dejando el `ProcessPoolExecutor` 100 % intacto.
   - **Guardia Cliente `remoteSyncDispatched` / `remote_sync_dirty`**: El firmware activa este indicador únicamente cuando se envió un `POST /queue/async` para una sesión `playing`, y emite `DELETE /api/v1/clients/{sync_id}/queue` (`SO_LINGER {1, 0}`) **estrictamente una vez** al salir del juego (`browsing`/`stopped`), cambiar de juego, completar un ciclo `once` o agotar los `120 s` — garantizando **cero peticiones HTTP `DELETE`** al desplazarse por los menús.

```mermaid
sequenceDiagram
    participant CON as Consola (Recalbox / Batocera / RetroPie)
    participant MQTT as Broker MQTT (:1883 system/playing/#)
    participant DMD as Cliente DMD (ESP32 Core 0 / RPi FrontendSync)
    participant SRV as API Showcase (:8890 OnDemandQueueService)
    participant PROC as Grupo Procesos SO Aislado (1..N dmd_show_converter / ffmpeg)

    Note over CON,DMD: 1. NAVEGACIÓN DE MENÚS (remoteSyncDispatched == false -> ¡0 HTTP DELETE!)
    CON->>MQTT: {"status":"browsing", "game":"sf2x", "system":"cps2"}
    MQTT->>DMD: Muestra marquee Pixelcade local en 0 ms (sin llamada HTTP a Showcase)

    Note over CON,PROC: 2. INICIO DE JUEGO -> RANURA AISLADA *_sync Y PREPARACIÓN ASÍNCRONA
    CON->>MQTT: {"status":"playing", "game":"mslugx", "title":"Metal Slug X", "system":"neogeo"}
    MQTT->>DMD: Muestra marquee (0 ms) + activa remoteSyncDispatched = true
    DMD->>SRV: POST /api/v1/clients/{dmd_id}_sync/queue/async (query="mslugx", fallback_query="Metal Slug X", mark_seen=false)
    SRV-->>DMD: 202 Accepted (queue_id, status="preparing" o cache_hit inmediato)
    SRV->>PROC: Lanza grupo(s) de procesos SO aislados registrados bajo {dmd_id}_sync (1..N PIDs)

    alt Preparación completada en < 120s durante la partida
        PROC-->>SRV: .rgb565.stream + .dmdz2.stream sin pérdidas listos
        SRV-->>DMD: Comando MQTT play_card / GET /queue -> status="ready", item_id
        DMD->>SRV: GET /api/v1/games/stream/{item_id}.rgb565.stream?purge=false&codec=dmdz2
        Note over DMD: Late Preemption: Fotograma 0 listo -> ¡reproduce Ficha + Panoramas + Vídeo Gameplay!
    else Salida del juego (browsing / stopped), cambio de juego o timeout de 120s
        CON->>MQTT: {"status":"browsing"} O {"status":"stopped"}
        MQTT->>DMD: Restaura menú/attract al instante + consume remoteSyncDispatched (true -> false)
        DMD->>SRV: DELETE /api/v1/clients/{dmd_id}_sync/queue (SO_LINGER {1,0})
        SRV->>PROC: Cancela tarea asyncio + mata los 1..N árboles de procesos (os.killpg SIGKILL / taskkill /F /T)
        Note over SRV,PROC: ¡Procesos dmd_show_converter / ffmpeg / yt-dlp eliminados en < 20 ms; ProcessPoolExecutor intacto!
    end
```

#### Ejemplo A — Hooks Autónomos de EmulationStation (`game-start` + Corte de Procesos en `game-end`)

```bash
# 1) /userdata/system/configs/emulationstation/scripts/game-start/dmd_sync_start.sh
#!/bin/sh
SYSTEM="$1"     # ej. "cps2", "megadrive", "neogeo", "mame"
ROM_PATH="$2"
GAME_STEM=$(basename "$ROM_PATH" | sed 's/\.[^.]*$//') # ej. "mslugx"
GAME_TITLE="$3" # Título legible de EmulationStation, ej. "Metal Slug X"
SYNC_ID="esp32_passive_128x32_sync"

curl -fsS -m 2 -X POST "http://dmdmediashowcase.local:8890/api/v1/clients/${SYNC_ID}/queue/async" \
  -H "Content-Type: application/json" \
  -d "{
    \"domain\": \"games\",
    \"query\": \"${GAME_STEM}\",
    \"fallback_query\": \"${GAME_TITLE}\",
    \"systems\": [\"${SYSTEM}\"],
    \"lang\": \"es\",
    \"mode\": \"play_now\",
    \"mark_seen\": false
  }" >/dev/null 2>&1 &
```

```bash
# 2) /userdata/system/configs/emulationstation/scripts/game-end/dmd_sync_stop.sh
#!/bin/sh
SYNC_ID="esp32_passive_128x32_sync"

# ¡Vacía de inmediato la cola sync Y mata los 1..N procesos dmd_show_converter / ffmpeg / yt-dlp en ejecución!
curl -fsS -m 2 -X DELETE "http://dmdmediashowcase.local:8890/api/v1/clients/${SYNC_ID}/queue" >/dev/null 2>&1 &

# Opcional en receptores pasivos UDP Modelo 2B: retomar de inmediato la rotación autónoma N+1
curl -fsS -m 2 -X POST "http://dmdmediashowcase.local:8890/api/v1/clients/esp32_passive_128x32/control" \
  -H "Content-Type: application/json" \
  -d '{"action": "skip"}' >/dev/null 2>&1 &
```

#### Ejemplo B — Helper C++ ESP32 Core 0 de Corte de Cola (`SO_LINGER {1, 0}` + Guardia `remoteSyncDispatched`)

```cpp
static std::atomic<bool> g_remoteSyncDispatched{false};

// Invocado en Core 0 estrictamente cuando g_remoteSyncDispatched.exchange(false) == true
// (salida del juego "browsing"/"stopped", inicio de otro juego, fin de ciclo "once" o timeout de 120s):
static bool abortRemoteShowcaseSyncQueue(const char* host, uint16_t port, const char* syncClientId) {
    struct addrinfo hints{}, *res = nullptr;
    hints.ai_family   = AF_INET;
    hints.ai_socktype = SOCK_STREAM;
    char portStr[8];
    snprintf(portStr, sizeof(portStr), "%u", static_cast<unsigned>(port));
    if (lwip_getaddrinfo(host, portStr, &hints, &res) != 0 || !res) return false;

    int sock = lwip_socket(AF_INET, SOCK_STREAM, 0);
    if (sock < 0) { lwip_freeaddrinfo(res); return false; }

    struct timeval tv{2, 0};
    lwip_setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    lwip_setsockopt(sock, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));

    bool ok = false;
    if (lwip_connect(sock, res->ai_addr, res->ai_addrlen) == 0) {
        char req[256];
        const int n = snprintf(
            req, sizeof(req),
            "DELETE /api/v1/clients/%s/queue HTTP/1.1\r\n"
            "Host: %s:%u\r\n"
            "Connection: close\r\n\r\n",
            syncClientId, host, static_cast<unsigned>(port)
        );
        ok = (n > 0 && lwip_send(sock, req, static_cast<size_t>(n), 0) > 0);
    }
    lwip_freeaddrinfo(res);
    closeSocketZeroTimeWait(sock); // SO_LINGER {1, 0} -> 0 acumulación de sockets TIME_WAIT
    return ok;
}
```

---

### 5.6 Estudio Card Modo 2B, Simulador LED HUB75 y Promoción 0 ms en Cola

La pestaña **`4. Estudio Card y Sim DMD (2B)`** de la WebUI (`http://dmdmediashowcase.local:8890/`) ofrece un estudio interactivo de diseño y simulación para las Cards del Modo 2B y secuencias completas en formatos horizontales (**YOKO**: `64×32`, `128×32`, `64×64`, `128×64`, `256×64`) y verticales (**TATE**: `32×64`, `32×128`, `64×128`, `64×256`):

- **5 Diseños Pixel-Art (`card_layout`)**: `classic_split`, `poster_right`, `badge_header`, `hero_banner`, `minimal_arcade` (con adaptación automática en TATE).
- **5 Temas Visuales (`card_theme`)**: `tinted`, `pure_black`, `neon_border`, `poster_wash`, `amber_dmd` (monocromo plasma pinball `#FF7300`), junto con `card_font` (`arcade_pixel` 1-bit nítido con soporte CJK automático, o `clean_sans`), `text_scroll_speed` (`1..10`) y `card_hold_s`.
- **Endpoints Binarios `DMDS` de Doble Velocidad**:
  - `POST /api/v1/studio/card-preview`: Vista previa rápida de Card (`< 100 ms`) fuera del semáforo pesado de vídeo.
  - `POST /api/v1/studio/full-preview`: Secuencia completa `Card + Panoramas + 0..5 Capturas + Vídeo` con cabeceras `X-DMD-Preview-Id` y `X-DMD-Chapters`.
- **Perfiles de Estudio por Dominio (`domain_styles`) y Etiquetas Visuales de Rotación**: Cada perfil DMD en `./data/dmd_profiles.json` conserva 4 perfiles de estudio independientes (`domain_styles.games`, `domain_styles.movies`, `domain_styles.series`, `domain_styles.anime`) con su diseño de Card, tema, panoramas, capturas, encuadre (`video_mode`), `color_boost`, `video_max_duration_s` y `video_type`. La tabla de rotación pasiva (Pestaña 1) utiliza selectores visuales multietiqueta (`systems`, `genres`, `decades` desde `/api/v1/{domain}/filters`) con acceso directo **`🎨 Estudio [DOMINIO] →`** a la Pestaña 4.
- **Promoción en 0 ms a la Cola del DMD Activo**: Pasar `preview_id` (`sim_...`) a `POST /api/v1/clients/{dmd_id}/queue` inyecta la simulación ya renderizada en la cola del DMD activo en **`0 ms` sin recodificación** cuando coinciden las dimensiones, o guarda `domain_styles` permanentemente mediante `PUT /api/v1/clients/{dmd_id}/profile`.

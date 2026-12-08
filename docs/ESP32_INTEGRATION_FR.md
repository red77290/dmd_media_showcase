# Guide d'Intégration ESP32 & Récepteur Passif — DMD Media Showcase Server

🇬🇧 [English](ESP32_INTEGRATION.md) | 🇫🇷 Français | 🇪🇸 [Español](ESP32_INTEGRATION_ES.md)

[![Telegram Community](https://img.shields.io/badge/Telegram-Join%20Community-2CA5E0?style=for-the-badge&logo=telegram&logoColor=white)](https://t.me/+DrSdAO8UMUViNmE0)
[![Ko-fi](https://img.shields.io/badge/Ko--fi-Support%20Project-FF5E5B?style=for-the-badge&logo=ko-fi&logoColor=white)](https://ko-fi.com/red1l)

---

**DMD Media Showcase Server** prend en charge trois topologies complémentaires d'intégration pour les matrices LED HUB75 **ESP32 et ESP32-S3**. Le **Modèle 1** (DMD Multi-Moteurs piloté par le client, ex. `ArcadeMatrix` ESP32 / ESP32-S3 / `ArcadeMatrix_RPi`) et le **Modèle 2A** (Récepteur Hybride piloté par le serveur, `supports_local_card: true`) associent le **plan de contrôle MQTT `:1883`** (`config`/`hello`, `ready` retenu, `start_card` — avec bascule automatique **`MQTT -> HTTP (/config + /next)`** dans le même tour et posters binaires HTTP `.rgb565`) au **Streaming Unifié 100 % Sans Perte True-RGB565 16 bits `DMDZ` v2 (`codec=dmdz2`) sur HTTP `1.1` `Content-Length` (`:8890`, `MQTT+TCP` par défaut)** : `GET /api/v1/{domain}/stream/{item_id}.rgb565.stream?purge={true|false}&codec=dmdz2` (+ nettoyage `DELETE`), mis en file sur la carte SD locale `25 MHz` (`/cache/showcase_live.dmdz`) pendant la Fiche Info sur `esp32dev` sans PSRAM (`0` trafic Wi-Fi durant la lecture + anneau SPSC `8 448 o` + canevas `SRAM1` Zéro-Copie) et diffusé 100 % en PSRAM Octale (`<= 4 Mo` pré-chargés pendant la Fiche, ou anneau SPSC PSRAM `1 Mo` pour les clips HD `256x64`) sur `ESP32-S3`, tandis que le **Modèle 2B** (`supports_local_card: false`) offre un récepteur optionnel ultra-minimal (~180 lignes C++) **100 % Passif UDP `:4210` `DMDF`** (`UDP-PASSIVE`).

> [!IMPORTANT]
> **Pourquoi `MQTT + TCP` avec Streaming HTTP `Content-Length` `DMDZ` v2 Sans Perte (`codec=dmdz2`) & Récupération Unifiée 1:1 (Parité RPi) est l'Architecture par Défaut & Recommandée pour les Modèles 1 & 2A**
> 1. **Zéro Perte NAT UDP VM Docker / Rancher Desktop, IPs Pairs Candidates & Repli `MQTT -> HTTP` dans le Même Tour** : Le trafic entrant TCP `:8890` traverse nativement les ponts conteneurs et NAT des VMs hôtes sans expiration de trou NAT UDP retour, en délivrant un flux HTTP `1.1` `Content-Length` unique et déterministe (`GET /api/v1/{domain}/stream/{item_id}.rgb565.stream?purge={true|false}&codec=dmdz2`). Les IPs candidates issues du WebUI résolvent les écarts NAT hôte/pont de Docker/Rancher Desktop, et si MQTT `:1883` échoue ou expire, Core 0 bascule automatiquement sur `POST /api/v1/{domain}/config` + `GET /api/v1/{domain}/next` **au sein du même tour de rotation**.
> 2. **Protocole de Récupération Unifié 1:1 (Parité RPi), JSON Filtré en Flux Sans Plafond & Poster Binaire `.rgb565`** : La barrière `turn_evaluated` (`800 ms` à froid / `250 ms` à chaud) cède proprement le tour en multi-moteurs (`0` écran noir, avec maintien bref du statut si `0` œuvre jouée dans le tour), analyse les messages MQTT `ready` retenus via un parseur JSON filtré en flux **sans aucune limite de taille**, et télécharge la mini-jaquette binaire `GET /api/v1/{domain}/poster/{item_id}.rgb565` sur Core 0 (libérée juste après `StreamBlank` à l'entrée en Phase 2).
> 3. **Audit Mémoire Exact `esp32dev` (`0 Ko` PSRAM) (`>= 20 Ko` DRAM Libre Wi-Fi/LwIP & HUB75 8 Bits CIE-1931 Préservé)** : Sur `esp32dev` sans PSRAM (`128x32` en pleine profondeur **HUB75 8 bits CIE-1931**), **`36,0 Ko` de DRAM interne 8 bits libre + `8,0 Ko` `SRAM1` `CanvasBufferedSurface` = `44,2 Ko` au total**. En téléchargeant `.dmdz2.stream` sur `/cache/showcase_live.dmdz` via la carte SD `25 MHz` pendant la Fiche Info (`4,5–17 s`), en fermant la socket TCP (`0` `pbuf` `lwIP` pendant la lecture !), puis en décodant **zéro-copie sur place sur Core 1 via `ScopedCanvasGuard`** depuis un **anneau SPSC de `8 448 o` (`> 8 195 o` max `FRAME_RAW`)**, il reste **`>= 20 Ko` de DRAM interne libre** en permanence pour `esp_wifi` / `lwIP` avec zéro gigue Wi-Fi.
> 4. **Un Seul Fichier Serveur `.dmdz2.stream` Pré-Encodé & 2 Chemins Clients Épurés (File SD `esp32dev` vs 100 % PSRAM `ESP32-S3`)** :
>    - **Côté Serveur (`dmd_gif_converter` `v8.0.13` + `DMDZ` v2)** : Restaure la colorimétrie et la netteté LED HUB75 d'origine (`STREAM_PIPELINE_VERSION = "led_boost_dmdz_v2"`) et pré-encode **un unique** fichier `.dmdz2.stream` True-RGB565 16 bits 100 % sans perte (`FRAME_DELTA`, `FRAME_SCROLL`, `FRAME_KEY`, `FRAME_SCROLL_2D`, `FRAME_RAW` — `0` quantification palette, `0` flou de dithering temporel, `0` report de préparation en arrière-plan).
>    - **`esp32dev` (`0` PSRAM — File SD `25 MHz` Auto-Nettoyante)** : Core 0 ouvre `/cache/showcase_live.dmdz` (`MediaShowcaseBase`) ou `/cache/showcase_sync.dmdz` (`FrontendSyncEngine`) avec `O_TRUNC` (`ScopedSdCacheFile`), télécharge `.dmdz2.stream` (`?purge=false&codec=dmdz2`) pendant la Fiche Info (par blocs `SdLockGuard` de `2 Ko`), ferme la socket TCP une fois complet (`0` trafic Wi-Fi durant la lecture ; ou alterne `4 Ko` TCP->SD / `2 Ko` SD->SPSC sur clips géants), injecte des blocs SD de `1 024 o` dans un anneau SPSC de `8 448–9 216 o` avec signalisation lock-free d'appoint consommateur (`shouldRefillSpscRing()` + watchdog de progression de `5 000 ms`), fige la dernière trame vidéo dans `Phase::StreamEndHold` (`0` flash de Card vide sans jaquette), supprime de façon déterministe (`sd.remove`) le fichier `.dmdz` en fin de lecture, sur erreur, préemption `WebUiYield` ou rotation (`0` fichier résiduel sur microSD), et purge sur le serveur via `DELETE /api/v1/{domain}/stream/{item_id}.rgb565.stream` (avec repli propre Fiche-seule si aucune carte SD n'est montée).
>    - **`ESP32-S3` (`8 Mo` PSRAM Octale — 100 % PSRAM, Strictement `0` E/S Carte SD)** : Ne touche jamais à la carte microSD (fonctionne à l'identique même sans carte SD insérée), comme `ArcadeMatrix_RPi` et `GifEngine` — pré-charge `.dmdz2.stream` (`<= min(4 Mo, freePsram - 1,5 Mo)`) directement en PSRAM pendant la Fiche Info (+ jusqu'à `1 200 ms` de budget de fin), ferme la socket TCP (`0` Wi-Fi durant la lecture à `24–30 FPS`, mémoire libérée à la sortie), ou alloue un **anneau SPSC PSRAM de `1 Mo`** (`MALLOC_CAP_SPIRAM`) pré-rempli pendant la Fiche depuis la socket HTTP déjà ouverte pour les clips HD `256x64` géants (`> 4 Mo` jusqu'à `16+ Mo`).
> 5. **Sockets LwIP Brutes Zéro-`TIME_WAIT` (`SO_LINGER {1, 0}`) & Identifiants `item_id` Compacts (`<= 24` caractères)** : Les sockets MQTT `:1883` et `:8890` se ferment avec `SO_LINGER {1, 0}` (`0` accumulation PCB `TIME_WAIT` de 120 s), et chaque package préparé utilise `pkg_<domain>_<12hex>` (`<= 24` caractères).

---

## Sommaire

- [1. Vue d'Ensemble & Comparaison des 3 Topologies d'Intégration ESP32](#1-vue-densemble--comparaison-des-3-topologies-dintégration-esp32)
- [2. Chorégraphie FreeRTOS Dual-Core & Invariants DMA HUB75](#2-chorégraphie-freertos-dual-core--invariants-dma-hub75)
- [3. Séquencement Complet des Tâches, États d'Attente & Watchdog de Récupération](#3-séquencement-complet-des-tâches-états-dattente--watchdog-de-récupération)
- [4. Implémentations C++ ESP32 de Référence (`MQTT+TCP` par défaut & UDP Passif `DMDF`)](#4-implémentations-c-esp32-de-référence-mqtttcp-par-défaut--udp-passif-dmdf)
- [5. Référence API REST & MQTT : Langue (`lang`), Recherche Filtrée, File à la Demande & `FrontendSync`](#5-référence-api-rest--mqtt--langue-lang-recherche-filtrée-file-à-la-demande--frontendsync)

---

## 1. Vue d'Ensemble & Comparaison des 3 Topologies d'Intégration ESP32

### Modèle 1 — DMD Multi-Moteurs Piloté par le Client (`config_source: "client"`, `MQTT+TCP` par défaut)

Conçu pour les firmwares riches multi-écrans où l'ESP32 orchestre sa propre rotation locale (`Clock`, `Weather`, `Scoreboard`, `AudioSpectrum`, `RetroGames`, `Movies`, `Series`, `Anime`), sa pile de préemption (`DisplayArbiter`) et son propre WebUI embarqué.

- **Autorité de Configuration & IPs Pairs Candidates** : Le WebUI de l'ESP32 interroge dynamiquement `GET /api/v1/{domain}/filters?lang={ui_lang}`, sauvegarde les filtres en flash locale, mémorise les IPs candidates des pairs WebUI pour les ponts NAT Docker/Rancher Desktop, et publie sa configuration retenue sur `dmd_showcase/clients/{dmd_id}/config` (`retain=True`).
- **Récupération Unifiée 1:1 (Parité RPi) & Streaming `DMDZ` v2 Sans Perte** : Core 0 (`ShowcaseWkr`) évalue le slot `ready` retenu dans une fenêtre `turn_evaluated` de `800 ms / 250 ms` via un parseur JSON filtré en flux sans plafond (avec repli automatique dans le même tour vers `POST /api/v1/{domain}/config` + `GET /api/v1/{domain}/next`, propageant `include_poster: showPoster`, si MQTT `:1883` est injoignable), réclame l'œuvre (`start_card`), ferme MQTT avec `SO_LINGER {1, 0}` et télécharge `GET /api/v1/{domain}/poster/{item_id}.rgb565` (libéré sur Core 0 après `StreamBlank`). La Phase 2 s'adapte automatiquement à l'architecture mémoire tout en partageant 100 % de sa brique de lecture (`ShowcaseStreamPlayer`) avec `FrontendSyncEngine` :
  - **`esp32dev` (`0` PSRAM — File SD `25 MHz`)** : Télécharge `GET /api/v1/{domain}/stream/{item_id}.rgb565.stream?purge=false&codec=dmdz2` vers `/cache/showcase_live.dmdz` pendant la Fiche Info, ferme TCP (`0` trafic Wi-Fi durant la lecture) et lit des blocs SD de `1 Ko` dans un anneau SPSC sans verrou de `8 448 o` pendant que Core 1 décode `DMDZ` v2 sans perte zéro-copie sur place dans `CanvasBufferedSurface` via `ScopedCanvasGuard`.
  - **`ESP32-S3` (PSRAM Octale — 100 % PSRAM, `0` Carte SD)** : Pré-charge `.dmdz2.stream` (`<= 4 Mo`) en PSRAM Octale pendant la Fiche Info (`?purge=false&codec=dmdz2` -> `0` trafic Wi-Fi durant la lecture à `24–30 FPS`), ou alloue un **anneau SPSC PSRAM de `1 Mo`** (`MALLOC_CAP_SPIRAM`) pré-rempli pendant la Fiche pour les clips HD `256x64` géants (`> 4 Mo`), puis purge via MQTT `stop_stream` ou HTTP `DELETE`.
- **Comportement en Rotation** : Lorsque le tour d'un moteur Showcase arrive et que `ready` vaut `false`, les configurations multi-moteurs maintiennent brièvement le statut (`2,5 s` en préparation / `1,5 s` hors-ligne si `0` œuvre jouée durant le tour, interruptible en `50 ms`) avant de céder proprement la main au moteur local suivant (`Clock`, `Weather`, etc.), éliminant tout emballement de rotation à `720 ms` et tout écran noir.
- **Implémentation de Référence en Production (`ArcadeMatrix` — Découpe Modulaire à Responsabilité Unique)** :
  - Orchestrateur des Moteurs Showcase & Descripteurs : [`src/engines/MediaShowcaseEngines.h`](https://github.com/red77290/ArcadeMatrix/blob/main/src/engines/MediaShowcaseEngines.h) / [`src/engines/MediaShowcaseEngines.cpp`](https://github.com/red77290/ArcadeMatrix/blob/main/src/engines/MediaShowcaseEngines.cpp)
  - Police Pixel UTF-8 Core 1, Pixel-Art d'Attente & Dispositions Card Adaptatives : [`src/engines/showcase/ShowcaseCardRenderer.h`](https://github.com/red77290/ArcadeMatrix/blob/main/src/engines/showcase/ShowcaseCardRenderer.h) / [`src/engines/showcase/ShowcaseCardRenderer.cpp`](https://github.com/red77290/ArcadeMatrix/blob/main/src/engines/showcase/ShowcaseCardRenderer.cpp)
  - Orchestrateur de Flux Core 0 Unifié (File SD `esp32dev` + 100 % PSRAM `ESP32-S3`) & Présentateur Core 1 Zero-Copy `ScopedCanvasGuard` (partagés 1:1 par `MediaShowcaseBase` & `FrontendSyncEngine` / `InGameShowcaseEngine`) : [`src/engines/showcase/ShowcaseStreamPlayer.h`](https://github.com/red77290/ArcadeMatrix/blob/main/src/engines/showcase/ShowcaseStreamPlayer.h) / [`src/engines/showcase/ShowcaseStreamPlayer.cpp`](https://github.com/red77290/ArcadeMatrix/blob/main/src/engines/showcase/ShowcaseStreamPlayer.cpp)
  - Lecteur HTTP `1.1` `Content-Length` `DMDZ` v2 Zéro-Heap & Nettoyage `DELETE` : [`src/core/net/DmdzStreamClient.h`](https://github.com/red77290/ArcadeMatrix/blob/main/src/core/net/DmdzStreamClient.h) / [`src/core/net/DmdzStreamClient.cpp`](https://github.com/red77290/ArcadeMatrix/blob/main/src/core/net/DmdzStreamClient.cpp)
  - Socket MQTT 3.1.1 LwIP Filtrée en Flux & Fermeture `SO_LINGER {1, 0}` : [`src/core/net/RawMqttSocket.h`](https://github.com/red77290/ArcadeMatrix/blob/main/src/core/net/RawMqttSocket.h) / [`src/core/net/RawMqttSocket.cpp`](https://github.com/red77290/ArcadeMatrix/blob/main/src/core/net/RawMqttSocket.cpp)
  - Décodeur Sur Place True-RGB565 16 Bits `DMDZ` v2 100 % Sans Perte : [`src/core/drawing/DmdzStreamDecoder.h`](https://github.com/red77290/ArcadeMatrix/blob/main/src/core/drawing/DmdzStreamDecoder.h) / [`src/core/drawing/DmdzStreamDecoder.cpp`](https://github.com/red77290/ArcadeMatrix/blob/main/src/core/drawing/DmdzStreamDecoder.cpp)

---

### Modèle 2A — Récepteur Hybride Piloté par le Serveur (`config_source: "server"`, `supports_local_card: true`, `MQTT+TCP` par défaut)

Conçu pour les afficheurs Showcase dédiés souhaitant conserver un rendu texte local ultra-net à 60 FPS sur l'ESP32 **sans** embarquer de WebUI, de logique de référentiels scrapers ni de schémas NVS complexes.

- **Annonce Matérielle Légère** : Au démarrage, l'ESP32 publie un court message retenu sur `dmd_showcase/clients/{dmd_id}/hello` (`retain=True`) déclarant uniquement sa géométrie et son adresse LAN (`width`, `height`, `config_source: "server"`, `supports_local_card: true` et langue par défaut `lang`).
- **Profil Centralisé Persisté (`./data/dmd_profiles.json`)** : Toutes les playlists de domaines (`games`, `movies`, `series`, `anime`), catégories (`systems`, `genres`, `decades`), préréglages de cadrage/colorimétrie IA (`video_mode`, `color_boost`) et la langue de diffusion du contenu (`lang`) sont configurés dans le **Dashboard Web Showcase** (`http://dmdmediashowcase.local:8890/`) et sauvegardés dans `./data/dmd_profiles.json`.
- **Rendu Hybride** : L'ESP32 affiche localement la **Phase 1 (Fiche Info)** à 60 FPS (mini-jaquette `/api/v1/{domain}/poster/{item_id}.rgb565` + badge coloré + défilement fluide du synopsis poussé via `ready` ou `dmd_showcase/clients/{dmd_id}/command` `play_card`, acquitté par `start_card`), puis lit la **Phase 2 (Panoramas + Vidéo)** en HTTP `1.1` `Content-Length` `DMDZ` v2 sans perte (`GET /api/v1/{domain}/stream/{item_id}.rgb565.stream?purge=true&codec=dmdz2`, ou `?purge=false&codec=dmdz2` en pré-chargement pendant la Fiche + `stop_stream` / `DELETE`, et support `mqtt_udp` `start_stream` optionnel).

---

### Modèle 2B — Récepteur Framebuffer 100 % Passif Piloté par le Serveur (`config_source: "server"`, `supports_local_card: false`, `UDP-PASSIVE`)

Conçu pour des montages matériels ultra-légers et sans maintenance (`ESP32_STD` WROOM-32 **sans PSRAM** ou `ESP32-S3`) en **~180 lignes de C++** — **zéro WebUI, zéro police de caractères, zéro parseur JSON et zéro bibliothèque MQTT requise**.

- **Découverte Zéro-Configuration** : L'ESP32 s'annonce via un simple heartbeat HTTP périodique `POST /api/v1/clients/hello` (ou MQTT `dmd_showcase/clients/{dmd_id}/hello`), voire **sans aucun appel sortant** s'il possède une IP LAN fixe déclarée avec `always_stream_udp: true` dans `./data/dmd_profiles.json`.
- **Flux 100 % Composité par le Serveur** : Avec `supports_local_card: false`, le serveur Showcase génère **y compris la Fiche Info de Phase 1** (mini-jaquette + badge système/domaine coloré + titre + année + note + synopsis localisé défilant) directement dans le flux binaire RGB565 et cadence l'envoi des tranches UDP `DMDF` (`<= 1408 o` utiles) vers le port `:4210`.
- **Contrôle Temps Réel Instantané** : Les actions `Skip`, `Pause`, `Resume`, `Stop` et `Play Now` (`FrontendSync`) s'exécutent **100 % côté serveur** en commutant le flux `FfmpegUdpClockStreamer` vers `:4210` en `< 50 ms`.

---

### Tableau Comparatif des 3 Topologies

| Critère | Modèle 1 : Piloté Client (`ArcadeMatrix`) | Modèle 2A : Hybride Piloté Serveur | Modèle 2B : Récepteur UDP 100 % Passif |
| :--- | :--- | :--- | :--- |
| **Annonce & Transport** | `config_source: "client"` (`MQTT+TCP` + repli HTTP `/config+/next` même tour) | `config_source: "server"`, `supports_local_card: true` (`MQTT+TCP` par défaut) | `config_source: "server"`, `supports_local_card: false` (`UDP-PASSIVE` `:4210`) |
| **Stockage Playlists & Filtres** | Flash ESP32 (`config.json`) | Serveur (`./data/dmd_profiles.json`) | Serveur (`./data/dmd_profiles.json`) |
| **Complexité Firmware / UI** | OS Multi-Moteurs complet + WebUI | ~300 lignes C++ (MQTT brut + HTTP `DMDZ` v2 + Police) | **~120–180 lignes C++** (Zéro UI, Zéro Police, Zéro JSON) |
| **Rendu Phase 1 (Fiche Info)** | Local 60 FPS sur Core 1 ESP32 + poster HTTP `.rgb565` | Local 60 FPS sur Core 1 ESP32 + poster HTTP `.rgb565` | **Rendu par le serveur dans le flux UDP RGB565** |
| **Rendu Phase 2 (Panoramas + Vidéo)** | **`DMDZ` v2 sans perte (`esp32dev` file SD `25 MHz` ; `ESP32-S3` pré-chargement PSRAM `<= 4 Mo` / anneau PSRAM `1 Mo`)** | **HTTP `1.1` `Content-Length` `DMDZ` v2 sans perte (`?purge=true&codec=dmdz2`)** | **UDP Passif `DMDF` (`:4210`)** |
| **Empreinte Mémoire (`128x32`)** | **`esp32dev` : Canevas `SRAM1` Zéro-Copie + anneau SPSC `8 448 o` (`>= 20 Ko` DRAM Wi-Fi libre) ; `S3` : PSRAM `<= 4 Mo` / anneau `1 Mo`** | `2–6 Ko` poster + canevas `8 Ko` / décodage `DMDZ` v2 | **`8 Ko` simple (`16 Ko` ping-pong) — `0 o` jaquette/JSON** |
| **Qualification `ESP32_STD` (`esp32dev`, Sans PSRAM)** | **Qualifié (`128x32` en HUB75 8 bits CIE-1931, `20–25 FPS` depuis SD, `64x64`, `128x64`)** | Qualifié (`128x32` à `128x64`) | **Qualifié (`128x32` jusqu'à `256x64` simple buffer)** |
| **Charge CPU Core 0 / Core 1** | Minimale (`0` RX Wi-Fi durant lecture SD ou PSRAM pré-chargée ; décodage sur place Core 1) | Faible (décodage HTTP `DMDZ` v2) | **Minimale (pur `memcpy` UDP non-bloquant)** |
| **Réactivité `Skip` / `Pause` / `Play Now`** | File prioritaire (`N+1`) ou MQTT `.../command` | Via MQTT `.../command` (`play_card` / `skip`) | **Instantanée (`< 50 ms`) directement dans le streamer `DMDF`** |

---

## 2. Chorégraphie FreeRTOS Dual-Core & Invariants DMA HUB75

Les dalles LED HUB75 ne possèdent pas de mémoire vidéo interne : le périphérique I2S/LCD DMA de l'ESP32 doit balayer en permanence les plans de bits PWM depuis la SRAM interne. Toute tempête d'interruptions Wi-Fi, allocation dynamique ou contention de mutex sur le cœur de rendu provoque immédiatement du scintillement ou des lignes fantômes.

Pour garantir un rafraîchissement irréprochable à **60 FPS** (`16,67 ms` par trame), l'architecture impose une séparation matérielle stricte entre les deux cœurs :

- **Core 0 (`PRO_CPU` — Worker Réseau & Stockage `ShowcaseWkr`)** :
  - Exécute la pile Wi-Fi / LwIP, la résolution mDNS (`dmdmediashowcase.local`), le repli vers les IPs candidates pairs du WebUI et les E/S SPI SD `25 MHz` à verrous courts (`esp32dev` uniquement).
  - **Modèles 1 & 2A (`MQTT+TCP` + Repli HTTP Même Tour)** : Démarre `ShowcaseWkr` en priorité (task-first), analyse `ready` retenu via un parseur JSON filtré en flux sans plafond (ou bascule dans le même tour vers `POST /api/v1/{domain}/config` + `GET /api/v1/{domain}/next`), publie `start_card`, ferme MQTT avec `SO_LINGER {1, 0}` et télécharge `GET /api/v1/{domain}/poster/{item_id}.rgb565` (libéré sur Core 0 dès `StreamBlank`). En Phase 1/2 :
    - **`esp32dev` (`0` PSRAM — File SD Locale `25 MHz`)** : Ouvre `GET /api/v1/{domain}/stream/{item_id}.rgb565.stream?purge=false&codec=dmdz2` dès le début de la Fiche, écrit par tranches de `2 Ko` dans `/cache/showcase_live.dmdz` sous `SdLockGuard` courts pendant le défilement de la Fiche, **ferme immédiatement la socket TCP dès que `Content-Length` est atteint** (`0` trafic Wi-Fi et `0` `pbuf` `lwIP` pendant la lecture vidéo !), puis pousse des blocs SD de `1 024 o` dans un **anneau SPSC sans verrou de `8 448 o`** (ou alterne `4 Ko` TCP->SD / `2 Ko` SD->SPSC si un clip géant dépasse la durée de la Fiche).
    - **`ESP32-S3` (PSRAM Octale — 100 % PSRAM, `0` Carte SD)** : Ouvre `GET /api/v1/{domain}/stream/{item_id}.rgb565.stream?purge=false&codec=dmdz2` au début de la Fiche : si `Content-Length <= min(4 Mo, freePsram - 1,5 Mo)`, pré-charge l'intégralité de `.dmdz2.stream` en PSRAM pendant la Fiche (+ jusqu'à `1 200 ms` de budget de fin) et ferme la socket TCP (`0` trafic Wi-Fi durant la lecture Phase 2 !) ; si `Content-Length > maxPreloadPsram` (`256x64` HD / clips géants jusqu'à `16+ Mo`), alloue un **anneau SPSC PSRAM de `1 Mo`** (`MALLOC_CAP_SPIRAM`), pré-remplit `1 Mo` pendant la Fiche depuis la socket HTTP déjà ouverte, et alimente le reste en flux continu pendant que Core 1 décode.
  - **Modèle 2B (`UDP-PASSIVE :4210`)** : Assure le heartbeat HTTP `POST /api/v1/clients/hello` et réassemble les datagrammes **UDP `DMDF`** non-bloquants (en-tête `<4sHBBH` de `10 octets` + tranche `<= 1408 octets` RGB565LE = `<= 1418 octets` par paquet UDP).
- **Core 1 (`APP_CPU` — Boucle Temps Réel HUB75 à 60 FPS)** :
  - Pilote exclusivement `IDrawingSurface` / le DMA HUB75 à 60 FPS, avec **zéro allocation dynamique**, **zéro mutex** et **zéro E/S réseau ou SD**.
  - **Décodage Atomique 1-Tick `ScopedCanvasGuard` Zéro-Copie Sur Place (`esp32dev`) / Lecture PSRAM (`ESP32-S3`)** : Comme l'anneau SPSC de `8 448 o` sur `esp32dev` dépasse toujours la taille maximale d'une trame `FRAME_RAW` `128x32` (`8 195 o`), Core 1 décode chaque trame `DMDZ` v2 True-RGB565 16 bits sans perte de manière atomique en un seul tick **directement sur place dans le `CanvasBufferedSurface` `SRAM1` de `8 Ko`** avant `blitCanvas565()`, éliminant tout second buffer `frame565` et toute écriture partielle du canevas.

### Passage de Trames Lock-Free : Anneau SPSC + `ScopedCanvasGuard` Zéro-Copie vs Ping-Pong

1. **`ScopedCanvasGuard` Zéro-Copie + Anneau SPSC d'Octets Lock-Free (`ArcadeMatrix` Production & Référence Autonome Section 4.A)** :
   - Core 0 alimente séquentiellement les octets `.dmdz2.stream` (depuis `/cache/showcase_live.dmdz` auto-nettoyant ouvert avec `O_TRUNC` + `sd.remove` sur `esp32dev` vers un anneau SPSC DRAM de `8 448–9 216 o` avec signalisation d'appoint consommateur `shouldRefillSpscRing()`, ou depuis HTTP TCP vers un anneau SPSC PSRAM de `1 Mo` sur `ESP32-S3` pour les clips HD ; les clips `<= 4 Mo` sur `ESP32-S3` sont lus directement depuis un tampon PSRAM contigu avec `0` E/S carte SD).
   - Core 1 cadence la présentation (`20–30 FPS`), exécute `DmdzStreamDecoder` `DMDZ` v2 100 % sans perte **sur place dans `CanvasBufferedSurface` (`SRAM1`) / `offscreenCanvas565`**, économisant `8 192 o` de DRAM interne sur `esp32dev`, et fige la dernière trame vidéo dans `StreamEndHold` pendant la purge HTTP `DELETE` et les transitions de rotation.
2. **Double-Buffer Ping-Pong `frame565[2]` (`std::atomic<uint8_t> frontIdx` — Modèle 2B UDP `DMDF` en Section 4.B)** :
   - Core 0 réassemble les fragments `DMDF` dans `frame565[backIdx]` via `chunkMask` 64 bits et permute atomiquement `frontIdx` lorsque la trame est complète.

### Audit Mémoire Exact `esp32dev` (`0 Ko` PSRAM) & Matrice de Streaming Client

Sur un **`esp32dev` (`128x32`, `0 Ko` PSRAM)** multi-moteurs en production exécutant le **HUB75 8 bits CIE-1931 complet** avec Wi-Fi, AsyncWebServer, carte SD `25 MHz` et `CanvasBufferedSurface` :
- **Réserve de Base** : **`36,0 Ko` de DRAM interne 8 bits libre + `8,0 Ko` `SRAM1` `CanvasBufferedSurface` = `44,2 Ko` au total**.
- **Empreinte Moteur Showcase** : `ScopedCanvasGuard` Zéro-Copie (`0 Ko` `frame565` additionnel en `128x32` non pivoté !) + **`~1,2 Ko` `MediaShowcaseBase`** + pile **`ShowcaseWkr`** task-first = **`~30 Ko` disponibles**.
- **Allocation Streaming** : **Anneau SPSC sans verrou de `8 448 o` (`8,25 Ko`, `> 8 195 o` max `FRAME_RAW`)** + socket TCP fermée durant la lecture SD -> **`>= 20 Ko` de DRAM interne libre conservés en permanence pour `esp_wifi` / `lwIP`** (`0` saturation `pcb->ooseq`, `0` chute d'airtime Wi-Fi, `0` fragmentation heap, `0` rétrogradation HUB75 8 bits !).

| Cible Client | Matériel & Géométrie | Conteneur & Codec Serveur | Transport & Stratégie de Cache | Budget Mémoire Client | Cadence & Fidélité |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **File SD `esp32dev`** | **`esp32dev` (`0 Ko` PSRAM + SD `25 MHz`)**, `128x32` / `64x64` | **`.dmdz2.stream`** (True-RGB565 16 bits `DMDZ` v2 100 % sans perte, boost LED `v8.0.13`) | `GET .rgb565.stream?purge=false&codec=dmdz2` -> `/cache/showcase_live.dmdz` pendant la Fiche -> fermeture TCP -> `DELETE` / `stop_stream` | **Canevas `SRAM1` `8 Ko` Zéro-Copie + anneau SPSC `8 448 o` (`>= 20 Ko` DRAM Wi-Fi libre)** | **`20–25 FPS`**, **HUB75 8 bits CIE-1931**, **True-RGB565 100 % sans perte**, `0` gel Wi-Fi |
| **Pré-chargement PSRAM `ESP32-S3`** | **`ESP32-S3` (`8 Mo` OPI PSRAM)**, clips `<= 4 Mo` (`128x32`, `128x64`, `256x64` standard) | **`.dmdz2.stream`** (True-RGB565 16 bits `DMDZ` v2 100 % sans perte) | `GET .rgb565.stream?purge=false&codec=dmdz2` -> PSRAM pendant la Fiche (`0` carte SD) -> fermeture TCP -> `DELETE` / `stop_stream` | **Pré-chargement PSRAM `<= 4 Mo`** (`1,5 Mo` PSRAM réservés libres) | **`24–30 FPS`** True-RGB565 (**`0` trafic Wi-Fi en lecture**) |
| **Anneau HD PSRAM `ESP32-S3`** | **`ESP32-S3` (`8 Mo` OPI PSRAM)**, clips HD `256x64+` géants (`> 4 Mo` jusqu'à `16+ Mo`) | **`.dmdz2.stream`** (True-RGB565 16 bits `DMDZ` v2 100 % sans perte) | Pré-remplit un **anneau SPSC PSRAM de `1 Mo`** pendant la Fiche depuis la socket HTTP ouverte, puis flux continu sur Core 0 (`0` carte SD) | **Anneau SPSC PSRAM `1 Mo`** | **`24–30 FPS` HD** True-RGB565 |
| **Modèle 2B `DMDF`** | `esp32dev` / `ESP32-S3`, `128x32` à `256x64` (`<= 64` chunks) | `DMDF` `<4sHBBH` live (`<= 1 408 o` par tranche) | UDP Passif `:4210` (`supports_local_card: false`) | Canevas `8 Ko` + ping-pong `16 Ko` (`128x32`) | `15–25 FPS` récepteur passif zéro-JSON |

### Pipeline d'Affichage HUB75 Préconisé : `Single DMA Buffer + Offscreen RGB565 Canvas` (`canvas_single`)

Sur l'ensemble des firmwares ESP32 HUB75 (dont [`ArcadeMatrix`](https://github.com/red77290/ArcadeMatrix)), le pipeline **`Single DMA Buffer + Offscreen RGB565 Canvas` (`canvas_single`)** adossé à [`mrfaptastic/ESP32-HUB75-MatrixPanel-I2S-DMA`](https://github.com/mrfaptastic/ESP32-HUB75-MatrixPanel-I2S-DMA) constitue **l'architecture de référence préconisée** :

1. **Économie de 50 % sur la SRAM Interne Compatible DMA (`mxconfig.double_buff = false`)** :
   - Sur `ESP32_STD` (sans PSRAM), les descripteurs DMA I2S et les bitplanes BCM doivent résider en DRAM interne contiguë (`MALLOC_CAP_DMA`), partagée avec Wi-Fi + LwIP.
   - Désactiver le double-buffering DMA matériel (`mxconfig.double_buff = false`) divise par deux l'empreinte des bitplanes, tandis que le canevas linéaire RGB565 hors-écran (`CanvasBufferedSurface` en `SRAM1` ou `GFXcanvas16`) ne consomme que `2 octets/pixel` (`8 Ko` en `128x32`, `16 Ko` en `128x64`, logeable en PSRAM sur `ESP32-S3`).
2. **Maintien du HUB75 8 Bits CIE-1931 sur `esp32dev` via `ScopedCanvasGuard` Zéro-Copie & Préemption `WEBUI_SYNC`** :
   - Les firmwares multi-moteurs (`ArcadeMatrix`) conservent **la pleine profondeur couleur HUB75 BCM 8 bits** sur dalle `128x32` sur `esp32dev` sans PSRAM sur un nombre illimité de rotations : `PipelineSelectionPolicy` applique une hystérésis de maintien de `3,5 Ko` une fois le DMA 8 bits alloué, tandis que `ScopedCanvasGuard` + l'anneau SPSC `8 448 o` + `SO_LINGER {1, 0}` préservent `>= 20 Ko` de DRAM interne libre — ne descendant à `4 bits` **que** sur `128x64` sans PSRAM.
   - Lors du chargement initial de la SPA WebUI embarquée (`GET /`), `ArcadeMatrix` active **`WEBUI_SYNC`** ([`WebUiSyncEngine`](https://github.com/red77290/ArcadeMatrix/blob/main/src/engines/WebUiSyncEngine.h)) sur `PreemptionStack` : `deactivate()` libère immédiatement l'anneau SPSC, le poster `.rgb565`, la pile worker et les buffers TCP afin de servir la SPA compressée sans erreur mémoire, puis reprend automatiquement la diffusion Showcase 8 bits.
3. **Zéro Scintillement Noir & Zéro Effet Stroboscopique (Écrasement Bitplane Sur Place)** :
   - Tous les tracés `Adafruit_GFX`, animations d'attente et décodages sur place `DMDZ` v2 sans perte / `DMDF` s'effectuent à 100 % en mémoire hors-écran. `blitCanvas565()` réécrit ensuite chaque mot de bitplane HUB75 **sur place** (`(dmaRow[ax] & ~0x003F) | rgb12`) en **`~300 µs`** (`128x32`) sans jamais passer par un `clearScreen()` noir préalable.
4. **Gating par Compteur d'État `Dirty` (`frameSeq != lastPresentedSeq`)** :
   - Core 1 (`60 Hz`) ne déclenche le burst vers `frame_buffer[0]` **que lorsqu'une nouvelle trame a modifié le canevas**, supprimant toute contention sur le bus SRAM pendant le balayage I2S.
5. **Encodage Burst BCM Multiplexé + Gamma Perceptif CIE 1931 + Swap FIFO I2S ESP32 Classique** :
   - Encode simultanément `(y)` et `(y + H/2)` dans `R1G1B1R2G2B2` via des tables **gamma CIE 1931**, applique `MATRIX_TX_ADJUST(x)` sur ESP32 classique et vide le cache (`Cache_WriteBack_Addr`) lorsque `SPIRAM_DMA_BUFFER` est actif sur `ESP32-S3`.

| Mode Pipeline | `mxconfig.double_buff` | Canevas RGB565 Hors-Écran | Marge DRAM DMA (`ESP32_STD`) | Scintillement / Tearing | Préconisation |
| :--- | :---: | :---: | :--- | :--- | :--- |
| **`canvas_single`** | **`false`** | **Oui (`GFXcanvas16`)** | **Optimale (-50 % DRAM DMA)** | **Zéro scintillement (burst `~300 µs` sur place + dirty gating)** | **Préconisé (`ESP32_STD` & `ESP32-S3`)** |
| `canvas_double` | `true` | Oui (`GFXcanvas16`) | Coût RAM élevé (`2x` DMA + Canvas) | Swap sans déchirement | Optionnel sur `ESP32-S3` Octal PSRAM |
| `direct_double` | `true` | Non | Forte pression DRAM (`2x` bitplanes) | `drawPixel()` unitaire lent en vidéo | Sketches GFX legacy uniquement |
| `direct_single` | `false` | Non | RAM libre maximale | Scintillement visible sur `clearScreen()` | Repli d'urgence très basse RAM uniquement |

---

## 3. Séquencement Complet des Tâches, États d'Attente & Watchdog de Récupération

### Diagramme de Séquence de Bout en Bout

```mermaid
sequenceDiagram
    participant C1 as ESP32 Core 1 (60 FPS HUB75 + ScopedCanvasGuard)
    participant C0 as ESP32 Core 0 (ShowcaseWkr : MQTT/HTTP + SD/PSRAM)
    participant SRV as Serveur Showcase (:1883 MQTT / :8890 HTTP)
    participant UDP as FfmpegUdpClockStreamer (Mode 2B :4210)

    Note over C1,C0: 1. BOOT, IPs PAIRS CANDIDATES & RECUPERATION MQTT / HTTP MEME TOUR
    C1->>C1: Animation pixel-art procedurale 60 FPS non-bloquante
    C0->>SRV: Resolution mDNS / IP pair + MQTT CONNECT (LWT) -> repli HTTP /config+/next meme tour
    C0->>SRV: PUBLISH clients/{id}/config OU clients/{id}/hello (retain=True)

    Note over C1,SRV: 2. BARRIERE TURN_EVALUATED (800 ms / 250 ms) & WARMING (ready=false)
    SRV-->>C0: Retained ready=false (preparation pkg_{domain}_{12hex} + unique .dmdz2.stream sans perte)
    alt DMD Multi-Moteurs (ArcadeMatrix, rotationSlots > 1)
        C0->>C1: Maintien bref du statut si 0 oeuvre jouee, puis passage propre vers Horloge/Meteo
    else Recepteur Dedie / Passif (Modeles 2A & 2B)
        C1->>C1: Maintien de l'animation d'attente fluide a 60 FPS (zero ecran noir)
    end

    Note over C1,SRV: 3. PHASE 1 — CLAIM, POSTER HTTP .rgb565 & TELECHARGEMENT PARALLELE DU FLUX
    SRV-->>C0: Delivre ready=true + Carte N (parseur JSON filtre en flux sans plafond)
    C0->>SRV: PUBLISH {domain}/events {action: start_card, item_id: N} + fermeture MQTT SO_LINGER {1,0}
    C0->>SRV: GET /api/v1/{domain}/poster/{N}.rgb565 (libere sur Core 0 des StreamBlank)
    SRV->>SRV: Verrouille N dans seen_history.json + lance preparation immediate Standby N+1
    C0->>SRV: GET /api/v1/{domain}/stream/{N}.rgb565.stream?purge=false&codec=dmdz2 (en parallele de la Fiche !)
    C1->>C1: Defilement synopsis localise 60 FPS & mini-jaquette (5-12 s) -> StreamBlank

    Note over C1,UDP: 4. PHASE 2 — LECTURE DMDZ v2 SANS PERTE (FILE SD / 100% PSRAM) OU UDP DMDF
    alt ESP32-S3 100% PSRAM (Pre-chargement <= 4 Mo OU Anneau SPSC PSRAM 1 Mo en 256x64 HD)
        SRV-->>C0: Content-Length .dmdz2.stream en PSRAM (0 carte SD ; ferme TCP des fin de preload !)
        C1->>C1: Lecture DMDZ v2 sans perte a 24-30 FPS -> MQTT stop_stream ou HTTP DELETE
    else esp32dev Sans PSRAM (File SD 25 MHz /cache/showcase_live.dmdz)
        SRV-->>C0: Content-Length .dmdz2.stream -> /cache/showcase_live.dmdz -> ferme TCP (0 Wi-Fi en Phase 2 !)
        loop Lectures SD sequentielles 1 Ko -> Anneau SPSC 8 448 o (> 8 195 o max FRAME_RAW)
            C0->>C1: Decodage atomique 1-tick zero-copie Core 1 ScopedCanvasGuard dans SRAM1 (20-25 FPS)
        end
        C0->>SRV: MQTT stop_stream OU DELETE /api/v1/{domain}/stream/{N}.rgb565.stream -> purge(N)
    else Modele 2B Passif (UDP-PASSIVE :4210, supports_local_card=false)
        UDP-->>C0: UDP DMDF (En-tete 10o + <= 1408 o RGB565LE) vers :4210
        C0->>C1: Permutation Ping-Pong sur chunkMask complet (watchdog 2500 ms)
    end

    Note over C1,SRV: 5. DESACTIVATION / PREEMPTION (EXTINCTION QUIESCENTE < 250 ms)
    C0->>SRV: SO_LINGER {1,0} + lwip_close(sock) -> 0 TIME_WAIT & purge propre sur serveur
```

### Machine à États Déterministe du Récepteur ESP32

```mermaid
stateDiagram-v2
    state "1. BOOT & DECOUVERTE (IPs Pairs + mDNS + MQTT / Repli HTTP Meme Tour)" as BootDiscovery
    state "2. BARRIERE TOUR (800/250 ms) & WARMING (ready == false)" as WarmingWait
    state "Passage Propre au Moteur Suivant (Rotation Multi-Moteurs)" as SkipClean
    state "3. PHASE 1 - FICHE INFO + Poster .rgb565 + Telechargement HTTP .dmdz2 Parallele" as Phase1Card
    state "4. PHASE 2 - DMDZ v2 SANS PERTE (SD esp32dev / PSRAM S3) OU UDP DMDF" as Phase2Stream
    state "5. DESACTIVATION QUIESCENTE (SO_LINGER {1,0}, purge SPSC, 0 fragmentation)" as QuiescentStop

    [*] --> BootDiscovery

    BootDiscovery --> WarmingWait : Connecte (slot en preparation)
    BootDiscovery --> Phase1Card : ready == true (MQTT ou HTTP /next), start_card, poster .rgb565
    BootDiscovery --> Phase2Stream : Premiere trame UDP DMDF recue (Modele 2B)

    WarmingWait --> SkipClean : turn_evaluated && passage multi-moteurs apres maintien bref du statut
    WarmingWait --> Phase1Card : ready == true / commande play_card
    WarmingWait --> Phase2Stream : Demarrage flux UDP DMDF (Modele 2B)

    Phase1Card --> Phase2Stream : StreamBlank libere poster -> lecture file SD (esp32dev) ou PSRAM (ESP32-S3)
    Phase1Card --> Phase1Card : commande pause / resume
    Phase1Card --> WarmingWait : commande skip

    Phase2Stream --> WarmingWait : EOF du flux / totalFrames atteint + stop_stream ou DELETE (Modeles 1 & 2A)
    Phase2Stream --> WarmingWait : Inactivite socket > 3500 ms OU silence UDP > 2500 ms
    Phase2Stream --> WarmingWait : Duree > maxStreamCeilingMs (Plafond de securite)
    Phase2Stream --> Phase1Card : Oeuvre N+1 deja prete

    Phase1Card --> QuiescentStop : deactivate() / Preemption WEBUI_SYNC
    Phase2Stream --> QuiescentStop : deactivate() / Preemption WEBUI_SYNC
    SkipClean --> [*]
    QuiescentStop --> [*]
```

### Analyse Détaillée des 5 États & Garanties de Résilience

1. **`BOOT, IPs PAIRS CANDIDATES & RÉCUPÉRATION UNIFIÉE MQTT / HTTP MÊME TOUR`** :
   - Dès la mise sous tension, Core 1 affiche une animation procédurale pixel-art à 60 FPS sans attendre la connexion Wi-Fi.
   - Core 0 (`ShowcaseWkr`, alloué en priorité task-first) résout `dmdmediashowcase.local` ou utilise les IPs candidates pairs du WebUI (indispensables sous ponts NAT Docker Desktop / Rancher Desktop) et ouvre la session MQTT `:1883` (`RawMqttSocket` avec `LWT` `{"online": false}`). Si MQTT `:1883` échoue ou expire, Core 0 exécute de façon transparente `POST /api/v1/{domain}/config` (avec `include_poster` cohérent) + `GET /api/v1/{domain}/next` **au sein du même tour**.
2. **`BARRIÈRE TURN_EVALUATED (800 ms / 250 ms) & WARMING` (`ready: false`)** :
   - Les messages retenus sont lus par un **parseur JSON filtré en flux sans aucune limite de taille** (`0` rejet de synopsis localisé long).
   - **DMD Multi-Moteurs (`ArcadeMatrix` — Modèle 1)** : Dès que `turn_evaluated` s'achève (`<= 800 ms` à froid / `<= 250 ms` à chaud) avec `ready: false`, les configurations multi-moteurs maintiennent brièvement le statut (`2,5 s` warming / `1,5 s` offline si `0` œuvre jouée durant le tour, évitant tout emballement de rotation à `720 ms`) avant de céder proprement la main à `Clock` / `Weather` / `Scoreboard` avec **zéro écran noir**.
3. **`PHASE 1 — CLAIM, POSTER BINAIRE HTTP .rgb565, TÉLÉCHARGEMENT PARALLÈLE & PIPELINING N+1`** :
   - Le claim de l'œuvre `N` (`pkg_<domain>_<12hex>`) via `start_card` ferme immédiatement MQTT avec `SO_LINGER {1, 0}`, télécharge le poster binaire `GET /api/v1/{domain}/poster/{item_id}.rgb565` sur Core 0 (libéré dès `StreamBlank`) et déclenche la **préparation immédiate en arrière-plan du slot `N+1`** (encodant un unique fichier `.dmdz2.stream` sans perte et sans report de slot). En parallèle du défilement de la Fiche, Core 0 télécharge `GET /api/v1/{domain}/stream/{item_id}.rgb565.stream?purge=false&codec=dmdz2` vers `/cache/showcase_live.dmdz` (`esp32dev`) ou en PSRAM Octale (`ESP32-S3`) !
4. **`PHASE 2 — LECTURE DMDZ v2 SANS PERTE OU UDP PASSIF DMDF`** :
   - **`esp32dev` (`0` PSRAM — File SD `25 MHz` Auto-Nettoyante)** : Ouvre `/cache/showcase_live.dmdz` avec `O_TRUNC`, ferme la socket HTTP TCP dès que `Content-Length` est téléchargé (`0` `pbuf` `lwIP` pendant la lecture ; ou alterne `4 Ko` TCP->SD / `2 Ko` SD->SPSC sur clips géants), injecte des blocs SD de `1 024 o` dans l'anneau SPSC de `8 448–9 216 o` avec signalisation lock-free d'appoint consommateur (`shouldRefillSpscRing()` + watchdog de progression de `5 000 ms`, `>= 20 Ko` DRAM libre pour `esp_wifi`/`lwIP`), décode True-RGB565 sans perte zéro-copie sur place sur Core 1 (`ScopedCanvasGuard`, `20–25 FPS`), maintient proprement la dernière trame dans `Phase::StreamEndHold`, supprime `/cache/showcase_live.dmdz` via `sd.remove`, et purge sur le serveur via `DELETE /api/v1/{domain}/stream/{item_id}.rgb565.stream`.
   - **`ESP32-S3` (`8 Mo` PSRAM Octale — 100 % PSRAM, `0` E/S Carte SD)** : Ne touche jamais à la carte microSD — lit directement depuis la PSRAM pré-chargée (`<= 4 Mo`) à `24–30 FPS` avec **`0` trafic Wi-Fi et `0` accès carte SD**, ou diffuse les clips HD `256x64` géants (`> 4 Mo`) via un **anneau SPSC PSRAM de `1 Mo`** pré-rempli pendant la Fiche, libère la PSRAM et purge via HTTP `DELETE`.
   - **Modèle 2B (`UDP-PASSIVE :4210`)** : `FfmpegUdpClockStreamer` cadence les tranches UDP `DMDF` (`<= 1408 o`) vers `:4210` (watchdog UDP de `2 500 ms`).
5. **`DÉSACTIVATION, PRÉEMPTION WEBUI_SYNC & REPRISE APRÈS REBOOT`** :
   - **Désactivation Propre & Quiescente (`< 250 ms`)** : `m_wantActive = false` réveille `SO_RCVTIMEO` en `<= 250 ms`, ferme la socket avec `SO_LINGER {1, 0}` (`0` PCB `TIME_WAIT`), supprime immédiatement tout fichier `.dmdz` temporaire sur SD via `ScopedSdCacheFile::closeAndRemove()` (`0` fichier SD résiduel), draine proprement `ScopedCanvasGuard` / l'anneau SPSC et joint `ShowcaseWkr` (`0` fragmentation heap), y compris lors d'une préemption `WEBUI_SYNC`.

---

## 4. Implémentations C++ ESP32 de Référence (`MQTT+TCP` par défaut & UDP Passif `DMDF`)

### A. Modèles 1 & 2A — Streamer Dual-Target (`esp32dev` SD `25 MHz` Auto-Nettoyante + `ESP32-S3` 100 % PSRAM) MQTT Brut & `DMDZ` v2 Sans Perte

Cette référence C++17 autonome implémente le pipeline complet zéro-heap **`MQTT LwIP brut (:1883) + HTTP 1.1 Content-Length DMDZ v2 sans perte (:8890, codec=dmdz2)`** pour **les deux** architectures matérielles (conforme à [`ShowcaseStreamPlayer.cpp`](https://github.com/red77290/ArcadeMatrix/blob/main/src/engines/showcase/ShowcaseStreamPlayer.cpp)) :

1. **Étape 1 — Claim MQTT LwIP Brut Zéro-Heap (`0` Socket & `0` `TIME_WAIT` Pendant la Fiche)** : Core 0 se connecte à `:1883` via `lwip_socket`, publie `config` (Modèle 1) ou `hello` (`supports_local_card: true`, Modèle 2A), extrait la fiche `ready` retenue (`pkg_<domain>_<12hex>`), publie `start_card` et ferme immédiatement avec **`SO_LINGER {1, 0}`**.
2. **Étape 2 — Décodeur `DMDZ` v2 Sans Perte, Anneau SPSC à Signalisation d'Appoint & Garde RAII SD Auto-Nettoyante** :
   - `DmdzStreamDecoder` : Décodeur sur place True-RGB565 16 bits `DMDZ` v2 (`hdr[4] == 2U`) 100 % sans perte (`FRAME_DELTA`, `FRAME_SCROLL`, `FRAME_KEY`, `FRAME_SCROLL_2D`, `FRAME_RAW`).
   - `DmdzSpscByteRing` : Anneau d'octets lock-free Core 0 -> Core 1 avec signalisation explicite d'appoint consommateur (`consumerNeedsTopUp` + `shouldRefill(batchMin)`), éliminant tout interblocage à `0 FPS` lorsqu'une trame `FRAME_RAW` de `8 195 o` dans un anneau de `8 448 o` attend un appoint `< 1 024 o` (`847 o` libres).
   - `ScopedSdCacheFile` (`esp32dev` uniquement) : Ouvre `/cache/showcase_live.dmdz` en troncature (`O_TRUNC`) et garantit `SD.remove()` en fin de lecture, sur erreur ou lors d'une préemption (`0` fichier résiduel sur microSD).
3. **Étape 3 — Orchestrateur Core 0 Dual-Target (`ESP32-S3` `100 % PSRAM` / `0` SD vs `esp32dev` File SD `25 MHz`)** :
   - **`ESP32-S3` (`psramFound() == true`, Strictement `0` E/S microSD)** : Pré-charge les clips `<= min(4 Mo, freePsram - 1,5 Mo)` en PSRAM Octale et ferme TCP avant la trame 0 (`0` trafic Wi-Fi en lecture), ou bascule sur la socket HTTP déjà ouverte vers un **anneau SPSC PSRAM de `1 Mo`** pour les clips HD `256x64` géants (`> 4 Mo`), puis purge via HTTP `DELETE`.
   - **`esp32dev` (`!psramFound()`, `0 Ko` PSRAM)** : Met en scène `.dmdz2.stream` sur `/cache/showcase_live.dmdz` (SD SPI `25 MHz`), ferme TCP avant la trame 0 (`0` trafic Wi-Fi & `>= 20 Ko` DRAM interne libre), injecte des blocs SD de `1 024 o` dans un **anneau SPSC DRAM de `8 448 o`** (watchdog de progression de `5 000 ms`), supprime `/cache/showcase_live.dmdz` et purge via HTTP `DELETE`.
4. **Étape 4 — Présentateur Core 1 60 Hz Zéro-Copie Sur Place & `StreamEndHold`** : Décode `DMDZ` v2 sans perte **directement sur place dans `offscreenCanvas565`** (`0` second tampon `frame565` de `8 Ko`, `0` heap, `0` mutex) et fige proprement la dernière trame vidéo (`StreamEndHold`) pendant le `DELETE` serveur et le changement de moteur.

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
            "\"transport\":\"mqtt_tcp\",\"width\":%u,\"height\":%u,\"client_ip\":\"%u.%u.%u.%u\",\"lang\":\"fr\"}",
            dmdId, PANEL_W, PANEL_H, ip[0], ip[1], ip[2], ip[3]);
    } else {
        snprintf(topic, sizeof(topic), "dmd_showcase/clients/%s/config", dmdId);
        snprintf(msg, sizeof(msg),
            "{\"dmd_id\":\"%s\",\"config_source\":\"client\",\"transport\":\"mqtt_tcp\","
            "\"width\":%u,\"height\":%u,\"client_ip\":\"%u.%u.%u.%u\",\"lang\":\"fr\"}",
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
> **Contrôle Temps Réel Modèle 2A (`dmd_showcase/clients/{dmd_id}/command`)** : Les afficheurs dédiés Modèle 2A qui maintiennent une écoute MQTT légère sur `command` traitent `"skip"`, `"stop"`, `"pause"`, `"resume"` et `"play_card"` (`FrontendSync` / `play_now`) en basculant `g_wantActive = false`, ce qui ferme la socket HTTP `DMDZ` v2 avec `SO_LINGER {1, 0}` et enchaîne immédiatement sur la nouvelle fiche.

---

### B. Modèle 2B — Firmware Monolithique ~180 Lignes UDP Passif `:4210` `DMDF` (`platformio.ini` + `src/main.cpp`)

Pour les montages ultra-légers `supports_local_card: false` (`UDP-PASSIVE` `:4210`), ce firmware C++ monolithique et auto-suffisant implémente le pipeline **`Single DMA Buffer (`mxconfig.double_buff = false`) + Canevas Hors-Écran `GFXcanvas16` + Encodeur Bitplane Burst CIE 1931 (`blitCanvas565`) + Dirty-Frame Gating`** sur [`mrfaptastic/ESP32-HUB75-MatrixPanel-I2S-DMA`](https://github.com/mrfaptastic/ESP32-HUB75-MatrixPanel-I2S-DMA). Il compile tel quel sur **ESP32 Classique (`esp32dev`, sans PSRAM)** et **ESP32-S3 (`esp32-s3-devkitc-1` / Waveshare RGB Matrix avec PSRAM)** :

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

#### `src/main.cpp` (Implémentation Monolithique Complète)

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
static const char* CONTENT_LANG = "fr"; // Broadcast language ("fr", "en", "es", "de", "it", "pt", "ja")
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

### C. Callback Optionnel de Commandes Live Modèle 2A (`dmd_showcase/clients/{dmd_id}/command`)

Lorsqu'un afficheur dédié Modèle 2A (`ESP32-S3` ou `ESP32_STD` sans WebUI locale) garde un écouteur MQTT léger ouvert pour recevoir les commandes `Skip` / `Pause` / `Play Now` en `< 50 ms` pendant un flux HTTP `1.1` `DMDZ` v2 sans perte :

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

## 5. Référence API REST & MQTT : Langue (`lang`), Recherche Filtrée, File à la Demande & `FrontendSync`

Tous les profils DMD gérés par le serveur, les contrôles live, la recherche multilingue et l'intégration avec les frontends d'arcade (`FrontendSync`) sont exposés via l'API REST FastAPI (`:8890`) et synchronisés en temps réel sur MQTT (`:1883`).

### 5.1 Recherche Catalogue Filtrée, Référentiels & Chaînes de Sources Configurables (`GET /api/v1/{domain}/search`, `/filters`)

Interroge la chaîne de scrapers multi-sources configurable (`source_policies` dans `/api/v1/admin/config` : `IGDB v4`, `ScreenScraper`, `ArcadeItalia`, `Libretro/Wikidata` pour `games` ; `TMDB` + `iTunes` pour `movies` ; `TMDB` + `TheTVDB v4` + `TVMaze` pour `series` ; `Jikan/AnimeThemes` + `AniList` pour `anime`) dans la langue de diffusion souhaitée (`lang`) avec filtrage optionnel par système, genre ou décennie.

- **Enrichissement Inter-Sources (`enrich_missing`) & Provenance (`source_used`)** : Lorsque la source primaire renvoie une fiche à laquelle il manque un marquee d'arcade, une jaquette HD ou un extrait vidéo, `CandidateAggregator` enrichit automatiquement les médias manquants auprès des sources secondaires configurées sans écraser les métadonnées primaires, et remonte la provenance simple ou composite (ex. `"source_used": "igdb+arcadeitalia"`). Si la source primaire ne trouve aucun résultat ou est en refroidissement de quota, la chaîne bascule immédiatement sur la source suivante.
- **Référentiel Relationnel 66 Systèmes (`GET /api/v1/games/filters`)** : Expose **66 systèmes rétro, arcade, portables et micro-ordinateurs canoniques** (`cps1`, `cps2`, `cps3`, `neogeo`, `mame`, `megadrive`, `snes`, `pcengine`, `saturn`, `dreamcast`, `psx`, ...), chacun muni de `supported_genres` et `supported_decades` (ainsi que des alias `genres`/`decades`) pour le filtrage dynamique par tags dans les WebUI `ArcadeMatrix` (ESP32) et `ArcadeMatrix_RPi`.

```bash
curl -s "http://dmdmediashowcase.local:8890/api/v1/games/search?q=sf2x&lang=fr&systems=cps2&genres=fighting&limit=8" | jq .
```

| Paramètre | Type | Description |
| :--- | :--- | :--- |
| `q` | `string` | Titre ou nom court de ROM arcade (`sf2x`, `streets of rage`, `akira`, `blade runner`). |
| `lang` | `string` | Langue cible du titre, du synopsis et des jaquettes régionales (`fr`, `en`, `es`, `de`, `it`, `ja`). |
| `systems` | `string` | Identifiants systèmes canoniques séparés par virgule parmi les 66 plateformes (`cps2`, `neogeo`, `megadrive`, `snes`, `mame`, ...). |
| `genres` | `string` | Identifiants genres canoniques séparés par virgule (`fighting`, `shmup`, `platform`, `scifi`, ...). |
| `decades` | `string` | Filtre décennies séparé par virgule (`1970s`, `1980s`, `1990s`, `2000s`, ...). |
| `limit` | `int` | Nombre maximal de candidats retournés (`1..25`, défaut `8`). |

---

### 5.2 Clients DMD Connectés & Profils Serveur Persistés (`./data/dmd_profiles.json`)

- **`GET /api/v1/clients`** — Liste l'ensemble des panneaux DMD découverts et configurés (`client` et `server`), leur état en direct, `config_source`, `supports_local_card`, leur géométrie, `udp_ip:udp_port`, l'œuvre en cours et la file d'attente à la demande.
- **`POST /api/v1/clients/hello`** — Endpoint HTTP d'annonce / heartbeat (`ClientHelloPayload`) pour les récepteurs passifs Modèle 2B sans MQTT.
- **`GET /api/v1/clients/{dmd_id}/profile`** & **`DELETE /api/v1/clients/{dmd_id}/profile`** — Lecture ou suppression d'un profil DMD persisté.
- **`PUT /api/v1/clients/{dmd_id}/profile`** — Sauvegarde le profil serveur et la `playlist` de rotation d'un DMD dans `./data/dmd_profiles.json` et recharge immédiatement son pipeline `N+1` :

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
    "lang": "fr",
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

### 5.3 File d'Attente Prioritaire à la Demande (`GET / POST / DELETE /api/v1/clients/{dmd_id}/queue`, `POST /queue/async`, `POST /api/v1/{domain}/on-demand`)

Consulte (`GET` — incluant la provenance `source_used` de chaque élément), injecte (`POST /queue` synchrone ou `POST /queue/async` non-bloquant `< 3 ms` `202 Accepted`), retire une entrée unitaire (`DELETE /api/v1/clients/{dmd_id}/queue/{queue_id}`) ou **vide intégralement la file et interrompt les processus de conversion actifs (`DELETE /api/v1/clients/{dmd_id}/queue`)** — soit via un `candidate_id` issu de `/search`, soit directement par `{domain, query, fallback_query, systems, genres, decades, lang}` (également supporté sur `POST /api/v1/{domain}/on-demand`) :

- **`mode: "enqueue_next"`** *(Défaut)* : Transcode l'œuvre en priorité haute (`HIGH_ON_DEMAND`) et la diffuse juste après la fin de l'élément en cours.
- **`mode: "play_now"`** : Préempte immédiatement la diffusion actuelle (`stop`/`play_card` MQTT + arrêt du flux UDP `ffmpeg -re` actif) et lance l'œuvre dès la fin du transcodage.
- **`POST /api/v1/clients/{dmd_id}/queue/async`** *(Recommandé pour le firmware embarqué & `FrontendSync`)* : Enregistre immédiatement un placeholder `preparing` et planifie le scraping + transcodage en arrière-plan en retournant `202 Accepted` en `< 3 ms` sans bloquer les sockets HTTP clientes. Retourne `media_signature` (SHA-256 `12-hex` sur les paramètres effectifs de Card, chapitres, durée vidéo et géométrie) ainsi que `target_relpath` (`showcase[_tate]/<system>/<rom>.dmdz`).
- **`if_none_match_sig`** *(Vérification conditionnelle `12-hex` optionnelle pour l'Override Intelligent MicroSD)* : Lorsqu'un DMD dispose déjà d'un média `/showcase[_tate]/<system>/<rom>.{dmdz,gif}` sur sa carte MicroSD et souhaite vérifier si le format/thème de la Card, les chapitres, la langue ou la durée max de vidéo ont changé (y compris dans les profils Studio `domain_styles` côté serveur), l'envoi de `if_none_match_sig` évalue la signature effective en `< 0,5 ms` : si elle est identique, Showcase retourne `{"status": "not_modified", "item": {"status": "not_modified", "up_to_date": true, "media_signature": "..."}}` avec **zéro appel scraper et zéro transcodage** ; sinon il lance la régénération normalement.
- **`fallback_query`** *(Titre lisible de repli optionnel)* : Requête secondaire (ex. `"Metal Slug X - Super Vehicle-001"` issue de `Game=` sous Recalbox ou `$5` sous Batocera) automatiquement tentée lorsqu'un nom court de ROM MAME/FBNeo/console dans `query` (ex. `"mslugx"`) ne renvoie aucun résultat direct.
- **`DELETE /api/v1/clients/{dmd_id}/queue`** *(Purge Complète de la File + Arrêt des `1..N` Arbres de Processus OS)* : Vide tous les éléments en attente/prêts pour `dmd_id`, annule la tâche `asyncio` en cours et **tue immédiatement l'ensemble des `1..N` arbres de processus OS de conversion** (`dmd_show_converter` / `dmd_gif_converter`, `ffmpeg`, `yt-dlp`) enregistrés sous `dmd_id` (`os.killpg` sous POSIX / `taskkill /F /T` sous Windows), sans jamais corrompre le `ProcessPoolExecutor` dédié à la rotation passive `N+1`.
- **`mark_seen: true | false`** : Détermine si la lecture doit inscrire l'œuvre dans `./data/seen_history.json`.

```bash
# Ajout par candidate_id issu de /api/v1/{domain}/search
curl -X POST "http://dmdmediashowcase.local:8890/api/v1/clients/esp32_passive_128x32/queue" \
  -H "Content-Type: application/json" \
  -d '{
    "domain": "movies",
    "candidate_id": "tmdb:movie:78",
    "lang": "fr",
    "mode": "enqueue_next",
    "mark_seen": true
  }'

# Interrompre toutes les conversions en cours (1..N arbres de processus OS) et vider la file d'un DMD
curl -X DELETE "http://dmdmediashowcase.local:8890/api/v1/clients/esp32_ABCDEF_games_128x32_sync/queue"
```

---

### 5.4 Contrôle de Lecture en Direct (`POST /api/v1/clients/{dmd_id}/control`)

Pilote instantanément n'importe quel DMD depuis le WebUI Showcase, Home Assistant ou un script externe (relayé sur MQTT `dmd_showcase/clients/{dmd_id}/command` et directement sur `FfmpegUdpClockStreamer` pour les récepteurs passifs) :

```bash
# Actions supportees : "skip" | "pause" | "resume" | "stop"
curl -X POST "http://dmdmediashowcase.local:8890/api/v1/clients/esp32_passive_128x32/control" \
  -H "Content-Type: application/json" \
  -d '{"action": "skip"}'
```

---

### 5.5 Protocole d'Intégration `FrontendSync` & Arrêt des Processus de Conversion (Recalbox / Batocera / RetroPie / RetroBat / LaunchBox / Playnite)

Sur une borne d'arcade, une console ou un PC de salon exécutant **Recalbox**, **Batocera**, **RetroPie**, **RetroBat**, **LaunchBox / BigBox** ou **Playnite**, **`FrontendSync`** transforme votre DMD HUB75 en topper/marquee dynamique synchronisé avec le jeu parcouru ou lancé par le joueur, tout en revenant automatiquement au mode Showcase sans répétition au repos :

1. **Slot Isolé `{dmd_id}_sync` & Double Recherche (`query` + `fallback_query`, `mark_seen: false`)** :
   - `FrontendSync` (sur `ArcadeMatrix` ESP32 comme sur `ArcadeMatrix_RPi`) cible un identifiant client éphémère dédié suffixé par **`_sync`** (ex. `esp32_ABCDEF_games_128x32_sync` ou `rpi_<serial>_games_128x32_sync`). Côté serveur, les slots `*_sync` sont strictement isolés du pipeline `DualSlotPipeline` de rotation autonome (`0` pré-chauffage `N+1`, masqués de la liste des écrans persistants, et ignorés par les écouteurs `/command` de rotation).
   - Appelle `POST /api/v1/clients/{sync_id}/queue/async` avec `query` (nom de ROM, ex. `"mslugx"`), `fallback_query` optionnel (titre lisible issu de `Game=` sous Recalbox ou `$5` sous Batocera, ex. `"Metal Slug X"`), `mode: "play_now"` et **`mark_seen: false`** (`202 Accepted` en `< 3 ms`), sans jamais polluer `./data/seen_history.json`.
2. **Transport du Flux En Jeu (`ShowcaseStreamPlayer` + `DmdzStreamClient`, `purge=false`)** :
   - Sur `ArcadeMatrix` ESP32, `FrontendSyncEngine` + `InGameShowcaseEngine` (`allowsOverlay() == false`) partagent 100 % de `engines::showcase::ShowcaseStreamPlayer`, `net::DmdzStreamClient` et `net::RawMqttSocket` : dès que `/queue` passe à `ready` (budget de préparation de `120 s` couvrant un cold-start `yt-dlp` + `ffmpeg` + `dmd_show_converter`), Core 0 télécharge `GET /api/v1/games/stream/{item_id}.rgb565.stream?purge=false&codec=dmdz2` (accompagnée de `X-DMD-Media-Sig` et d'un trailer de métadonnées `DMDM` en fin de fichier `[u16 0x0000] + "DMDMETA:{...}" + [u16 len] + "DMDM"`) vers `/cache/showcase_sync.dmdz` auto-nettoyant (`esp32dev` file SD `25 MHz` ouverte en `O_TRUNC` + anneau SPSC `8 448–9 216 o`) ou en PSRAM Octale (`ESP32-S3` pré-chargement `<= 4 Mo` ou anneau SPSC PSRAM `1 Mo` en `256x64` HD) avec **Late Preemption** (`waitFirstFrameBeforeLive = true`), en conservant `purge=false` durant les cycles `once` / `loop` / `alternating`.
3. **Enregistrement MicroSD Progressif (`ingame_save_to_sd`) & Override Intelligent par Métadonnées (`ingame_override_existing`)** :
   - **Résolution Offline `.dmdz` Prioritaire + Rétrocompatibilité `.gif`** : `ArcadeMatrix` et `ArcadeMatrix_RPi` recherchent prioritairement `/showcase[_tate]/<system>/<rom>.dmdz` (`DMDZ` v2 True-RGB565 16 bits sans perte, identique au mode Recalbox `.dmdz` du Batch Scraper) tout en conservant le repli `.gif`.
   - **Sauvegarde MicroSD Atomique Sans Copie** : Lorsque `ingame_save_to_sd` est activé et que le flux HTTP a atteint **100 % de `Content-Length`** sans erreur, `esp32dev` exécute un simple `sd.rename("/cache/showcase_sync.dmdz", "/showcase[_tate]/<system>/<rom>.dmdz")` en $O(1)$ (`0` réécriture flash !), tandis qu'`ESP32-S3` et `ArcadeMatrix_RPi` valident atomiquement `.dmdz.tmp` -> `.dmdz` (et purgent l'éventuel ancien `.gif` remplacé). Aucun téléchargement interrompu n'est jamais sauvegardé.
   - **Comparaison Intelligente de Signature (`if_none_match_sig`)** : Lorsque `ingame_override_existing` est activé et qu'un fichier existe sur la MicroSD, le client lit sa signature `sig` (`12-hex`) en $O(1)$ (`<= 384 o` de fin sur `.dmdz` ou `<= 1 024 o` d'en-tête `GIF89a 0x21 0xFE` sur `.gif`) et transmet `if_none_match_sig` à `POST /queue/async`. Sur `"not_modified"` (ou si Showcase est éteint/injoignable), le fichier local SD est lu immédiatement (`0` téléchargement, `0` réécriture SD) ; si le format de Card ou la durée vidéo a changé, la nouvelle version est streamée puis remplace atomiquement le fichier MicroSD.
4. **Protocole Obligatoire d'Arrêt des Processus à la Sortie du Jeu (`DELETE /api/v1/clients/{sync_id}/queue`)** :
   - **Pourquoi l'arrêt des processus fait partie intégrante du protocole** : Lorsqu'un joueur quitte un jeu (`status: "browsing"` ou `"stopped"`) ou change rapidement de jeu pendant que `yt-dlp` / `ffmpeg` / `dmd_show_converter` transcode encore, laisser tourner des conversions orphelines sature le CPU/RAM/réseau et bloque les jeux suivants.
   - **Isolation Serveur par Groupes de Processus OS (`1..N` processus par `dmd_id`)** : Pour tout client `*_sync`, le serveur exécute la conversion dans des groupes de processus OS dédiés (`start_new_session=True` sous POSIX / `CREATE_NEW_PROCESS_GROUP` sous Windows) hors du `ProcessPoolExecutor`, en indexant `1..N` PIDs actifs par `dmd_id`. L'appel **`DELETE /api/v1/clients/{sync_id}/queue`** annule les tâches en file et tue **tous** les arbres de processus actifs (`os.killpg(pgid, SIGKILL)` / `taskkill /F /T`) associés à `{sync_id}` en `< 20 ms`, en laissant le `ProcessPoolExecutor` 100 % sain.
   - **Garde Client `remoteSyncDispatched` / `remote_sync_dirty`** : Le firmware arme ce drapeau uniquement lorsqu'un `POST /queue/async` a été émis pour un jeu en `playing`, et n'envoie `DELETE /api/v1/clients/{sync_id}/queue` (`SO_LINGER {1, 0}`) **qu'une seule fois** à la sortie du jeu (`browsing`/`stopped`), au lancement d'un nouveau jeu, à la fin d'un cycle `once` ou après `120 s` de timeout — garantissant **zéro requête HTTP `DELETE`** lors de la simple navigation dans les menus.

```mermaid
sequenceDiagram
    participant CON as Console (Recalbox / Batocera / RetroPie)
    participant MQTT as Broker MQTT (:1883 system/playing/#)
    participant DMD as Client DMD (ESP32 Core 0 / RPi FrontendSync)
    participant SRV as API Showcase (:8890 OnDemandQueueService)
    participant PROC as Groupe Processus OS Isolé (1..N dmd_show_converter / ffmpeg)

    Note over CON,DMD: 1. NAVIGATION MENUS (remoteSyncDispatched == false -> 0 HTTP DELETE !)
    CON->>MQTT: {"status":"browsing", "game":"sf2x", "system":"cps2"}
    MQTT->>DMD: Affiche le marquee Pixelcade local en 0 ms (aucun appel HTTP Showcase)

    Note over CON,PROC: 2. LANCEMENT JEU -> SLOT ISOLÉ *_sync & PRÉPARATION ASYNCHRONE
    CON->>MQTT: {"status":"playing", "game":"mslugx", "title":"Metal Slug X", "system":"neogeo"}
    MQTT->>DMD: Affiche marquee (0 ms) + arme remoteSyncDispatched = true
    DMD->>SRV: POST /api/v1/clients/{dmd_id}_sync/queue/async (query="mslugx", fallback_query="Metal Slug X", mark_seen=false)
    SRV-->>DMD: 202 Accepted (queue_id, status="preparing" ou cache_hit immédiat)
    SRV->>PROC: Démarre groupe(s) de processus OS isolés indexés sous {dmd_id}_sync (1..N PIDs)

    alt Préparation terminée en < 120s pendant la partie
        PROC-->>SRV: .rgb565.stream + .dmdz2.stream sans perte prêts
        SRV-->>DMD: Commande MQTT play_card / GET /queue -> status="ready", item_id
        DMD->>SRV: GET /api/v1/games/stream/{item_id}.rgb565.stream?purge=false&codec=dmdz2
        Note over DMD: Late Preemption : Trame 0 prête -> lecture Fiche + Panoramas + Vidéo Gameplay !
    else Sortie du jeu (browsing / stopped), changement de jeu ou timeout 120s
        CON->>MQTT: {"status":"browsing"} OU {"status":"stopped"}
        MQTT->>DMD: Retour menu/attract immédiat + consomme remoteSyncDispatched (true -> false)
        DMD->>SRV: DELETE /api/v1/clients/{dmd_id}_sync/queue (SO_LINGER {1,0})
        SRV->>PROC: Annule tâche asyncio + tue les 1..N arbres de processus (os.killpg SIGKILL / taskkill /F /T)
        Note over SRV,PROC: Processus dmd_show_converter / ffmpeg / yt-dlp stoppés en < 20 ms ; ProcessPoolExecutor intact !
    end
```

#### Exemple A — Hooks EmulationStation Autonomes (`game-start` + Arrêt des Processus sur `game-end`)

```bash
# 1) /userdata/system/configs/emulationstation/scripts/game-start/dmd_sync_start.sh
#!/bin/sh
SYSTEM="$1"     # ex. "cps2", "megadrive", "neogeo", "mame"
ROM_PATH="$2"
GAME_STEM=$(basename "$ROM_PATH" | sed 's/\.[^.]*$//') # ex. "mslugx"
GAME_TITLE="$3" # Titre lisible EmulationStation, ex. "Metal Slug X"
SYNC_ID="esp32_passive_128x32_sync"

curl -fsS -m 2 -X POST "http://dmdmediashowcase.local:8890/api/v1/clients/${SYNC_ID}/queue/async" \
  -H "Content-Type: application/json" \
  -d "{
    \"domain\": \"games\",
    \"query\": \"${GAME_STEM}\",
    \"fallback_query\": \"${GAME_TITLE}\",
    \"systems\": [\"${SYSTEM}\"],
    \"lang\": \"fr\",
    \"mode\": \"play_now\",
    \"mark_seen\": false
  }" >/dev/null 2>&1 &
```

```bash
# 2) /userdata/system/configs/emulationstation/scripts/game-end/dmd_sync_stop.sh
#!/bin/sh
SYNC_ID="esp32_passive_128x32_sync"

# Vide immédiatement la file sync ET tue tous les 1..N processus dmd_show_converter / ffmpeg / yt-dlp en cours !
curl -fsS -m 2 -X DELETE "http://dmdmediashowcase.local:8890/api/v1/clients/${SYNC_ID}/queue" >/dev/null 2>&1 &

# Optionnel sur récepteur passif UDP Modèle 2B : reprise immédiate de la rotation N+1 autonome
curl -fsS -m 2 -X POST "http://dmdmediashowcase.local:8890/api/v1/clients/esp32_passive_128x32/control" \
  -H "Content-Type: application/json" \
  -d '{"action": "skip"}' >/dev/null 2>&1 &
```

#### Exemple B — Helper C++ ESP32 Core 0 d'Arrêt de Queue (`SO_LINGER {1, 0}` + Garde `remoteSyncDispatched`)

```cpp
static std::atomic<bool> g_remoteSyncDispatched{false};

// Appelé sur Core 0 exclusivement lorsque g_remoteSyncDispatched.exchange(false) == true
// (sortie de jeu "browsing"/"stopped", lancement d'un autre jeu, fin de cycle "once" ou timeout 120s) :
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
    closeSocketZeroTimeWait(sock); // SO_LINGER {1, 0} -> 0 accumulation de sockets TIME_WAIT
    return ok;
}
```

---

### 5.6 Studio Card Mode 2B, Simulateur LED HUB75 & Injection 0 ms dans la Queue

L'onglet **`4. Studio Card & Sim DMD (2B)`** du WebUI (`http://dmdmediashowcase.local:8890/`) offre un atelier interactif de personnalisation et de simulation des Cards Mode 2B et séquences complètes en orientation horizontale (**YOKO** : `64×32`, `128×32`, `64×64`, `128×64`, `256×64`) et verticale (**TATE** : `32×64`, `32×128`, `64×128`, `64×256`) :

- **5 Dispositions Pixel-Art (`card_layout`)** : `classic_split`, `poster_right`, `badge_header`, `hero_banner`, `minimal_arcade` (avec adaptation automatique en TATE).
- **5 Thèmes Visuels (`card_theme`)** : `tinted`, `pure_black`, `neon_border`, `poster_wash`, `amber_dmd` (monochrome plasma flipper `#FF7300`), ainsi que `card_font` (`arcade_pixel` 1-bit net avec repli CJK automatique, ou `clean_sans`), `text_scroll_speed` (`1..10`) et `card_hold_s`.
- **Endpoints Binaires `DMDS` à Deux Vitesses** :
  - `POST /api/v1/studio/card-preview` : Aperçu Card ultra-rapide (`< 100 ms`) hors sémaphore vidéo lourd.
  - `POST /api/v1/studio/full-preview` : Séquence complète `Card + Panoramas + 0..5 Screenshots + Vidéo` renvoyant `X-DMD-Preview-Id` et `X-DMD-Chapters`.
- **Profils Studio par Domaine (`domain_styles`) & Tags Visuels de Rotation** : Chaque profil DMD dans `./data/dmd_profiles.json` persiste 4 profils Studio dédiés (`domain_styles.games`, `domain_styles.movies`, `domain_styles.series`, `domain_styles.anime`) regroupant disposition Card, thème, panoramas, nombre de screenshots, cadrage (`video_mode`), `color_boost`, `video_max_duration_s` et `video_type`. Le tableau de rotation passive (Onglet 1) se concentre exclusivement sur l'ordre de passage et la sélection visuelle par tags multi-choix (`systems`, `genres`, `decades` issus de `/api/v1/{domain}/filters`) avec un bouton direct **`🎨 Studio [DOMAINE] →`** vers le sélecteur de profils de l'Onglet 4.
- **Promotion 0 ms dans la Queue du DMD en Cours** : Envoyer `preview_id` (`sim_...`) à `POST /api/v1/clients/{dmd_id}/queue` injecte la simulation déjà calculée dans la file du DMD actif en **`0 ms` sans aucun re-transcodage** lorsque la géométrie correspond, ou sauvegarde `domain_styles` de façon persistante via `PUT /api/v1/clients/{dmd_id}/profile`.

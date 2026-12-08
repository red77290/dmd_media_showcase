# Référence Complète des Fonctionnalités & Capacités Techniques — DMD Media Showcase

🇬🇧 [English](FEATURES_REFERENCE.md) | 🇫🇷 Français | 🇪🇸 [Español](FEATURES_REFERENCE_ES.md)

## Sommaire

- [✨ Fonctionnalités Clés](#-fonctionnalités-clés)
- [Exemple Rapide de Vérification](#exemple-rapide-de-vérification)

---

## ✨ Fonctionnalités Clés

- **4 Domaines Showcase & Chaînes Multi-Sources Configurables (`games`, `movies`, `series`, `anime`)** :
  - **Retro & Arcade Games (`55+` / `66` Systèmes Canoniques)** : Systèmes Arcade (`MAME`, `CPS-1/2/3`, `Neo-Geo`, `NAOMI`, `Atomiswave`, `Model 2/3`), Consoles, Portables et Micro-ordinateurs propulsés par **4 sources indépendantes sélectionnables** :
    1. **`igdb`** (`IGDB API v4` via OAuth2 Twitch gratuit — 200+ plateformes, recherche instantanée par acronyme/alias via `alternative_names`, tirage aléatoire par offset, jaquettes/artworks & trailers).
    2. **`screenscraper`** (`ScreenScraper` — wheels/marquees détourés, captures pixel-art, extraits vidéo `.mp4`, avec détection automatique de quota/surcharge HTTP-200 en texte brut et disjoncteur de cooldown).
    3. **`arcadeitalia`** (scraper HTTPS sans clé de référence MAME/CPS/Neo-Geo/NAOMI avec table d'alias intégrée résolvant `sf2x`, `3s`, `kof98`, `garou` en une seule requête).
    4. **`libretro_wikidata`** (source console/portable/micro de premier plan sans clé combinant Wikidata SPARQL, `libretro-thumbnails` vérifiés, synopsis Wikipédia localisés et vidéos Archive.org).
  - **Movies** : Cinéma Classique & Blockbusters (`tmdb_movies` $\to$ `itunes_movies` sans clé).
  - **TV Series** : Séries TV Cultes & Modernes (`tmdb_series` $\to$ `tvdb_series` $\to$ `tvmaze` sans clé).
  - **Anime / Manga** : Openings (`OP`), Endings (`ED`) sans crédits et Trailers (`jikan` + `AnimeThemes` $\to$ `anilist` sans clé).
- **Priorité Multi-Sources à Chaud & Agrégation Inter-Sources (`source_policies`)** :
  - Réordonnez la priorité (`#1 Primaire -> #2 Secondaire -> #3 Tertiaire -> ...`) et activez/désactivez chaque source par domaine en direct depuis le Dashboard Web (**Vue d'Ensemble** et **Clés API & Scrapers**), persisté dans `./data/server_config.json`. Dès qu'une source renvoie `0` résultat, expire, entre en cooldown ou ne couvre pas le système demandé, l'exécution bascule de manière déterministe vers la source active suivante.
  - Choisissez par domaine entre **`enrich_missing` (Agrégation Multi-Sources, par défaut)** — où la source Primaire résout l'identité canonique et les alias (ex. `IGDB` résolvant `"sf2x"` sur `cps2` $\to$ `"Super Street Fighter II Turbo"` / `ssf2t`) tandis que `CandidateAggregator` exécute une passe secondaire bornée (`<= 3.0s`) pour récupérer les assets DMD manquants (marquees/wheels détourés, snaps pixel-art, flux directs `.mp4`/`.webm`/`.m4v`, synopsis localisés) avec attribution combinée transparente (`source_used="igdb+screenscraper"`, `"igdb+arcadeitalia"`, `"tmdb_movies+itunes_movies"`) — et **`fallback_only` (Fallback Strict)**.
- **Référentiels Dynamiques Consolidés** : Expose des référentiels de catégories localisés (`fr`, `en`, `es`, `de`, `it`) et indépendants des sources (`GET /api/v1/{domain}/filters?lang=fr` & MQTT `dmd_showcase/catalog/{domain}/referential`) avec filtrage relationnel `Système -> Genres & Décennies supportés` afin que le WebUI du DMD n'ait jamais de listes figées en dur.
- **Streaming Principal `MQTT + TCP` (HTTP `DMDZ` v2 / `DMDS` Sans Perte `:8890`) & Support UDP Passif `DMDF` (`:4210`)** :
  - **Plan de Contrôle MQTT (`:1883`) + Plan de Données `:8890` Unifié Sans Perte (`MQTT+TCP` par défaut, `codec=dmdz2`)** : Les Modèles 1 (`ArcadeMatrix` ESP32 / ESP32-S3 / `ArcadeMatrix_RPi`) et 2A (`supports_local_card: true`) associent le broker MQTT 3.1.1 embarqué zéro-configuration (`config`, `ready`, `start_card`, `stop_stream` avec `retain=True` + `LWT` et bascule automatique HTTP `/config + /next` dans le même tour) au flux HTTP `1.1` `Content-Length` (`GET /api/v1/{domain}/stream/{item_id}.rgb565.stream?purge={true|false}&codec=dmdz2` + nettoyage idempotent `DELETE`) — **`esp32dev`** (`0` PSRAM : télécharge `.dmdz2.stream` sans perte sur sa carte SD `25 MHz` `/cache/showcase_live.dmdz` ouverte en `O_TRUNC` pendant la Fiche Info de Phase 1, ferme le socket TCP pour `0` trafic Wi-Fi durant la lecture, décode localement via un anneau SPSC de `8 448–9 216 o` avec signalement consommateur dans le canevas `SRAM1` Zéro-Copie, fige la dernière trame en `StreamEndHold` et supprime `/cache/showcase_live.dmdz` via `sd.remove` dès la sortie/interruption), **`ESP32-S3`** (`8 Mo` PSRAM, strictement `0` accès carte SD même sans carte SD insérée : pré-charge `.dmdz2.stream` `<= 4 Mo` en PSRAM pendant la Fiche Info pour `0` trafic Wi-Fi en lecture, ou diffuse les longs flux HD `256x64` via un anneau SPSC PSRAM de `1 Mo`), et **`ArcadeMatrix_RPi`** (pré-charge `.dmdz2.stream` sans perte directement en RAM).
  - **Pourquoi `DMDZ` v2 Sans Perte + `MQTT + TCP` est Recommandé par Défaut** : Préserve à 100 % la colorimétrie True-RGB565 `16 bits` HUB75 (`dmd_gif_converter` `>= 8.0.13`) sans quantification de palette ni flou temporel ; élimine toute contention Wi-Fi / `lwIP` pendant la lecture grâce au pré-téléchargement SD parallèle à la Fiche (`esp32dev`) et au pré-chargement PSRAM (`ESP32-S3`) ; évite les pertes NAT UDP sous Docker Desktop / Rancher Desktop ; et utilise des `item_id` compacts sans collision (`pkg_<domain>_<12hex>`, `<= 24` caractères). Télémétrie en direct du transport (`MQTT+TCP`, `HTTP`, `UDP-PASSIVE`, `MQTT+UDP` legacy optionnel) et de la source par slot (`playing_source`, `ready_source`, `standby_source`, `preparing_source`).
- **Protocole Consume-Once Strict & Pipelining `N+1` en Tâche de Fond** :
  - Mémorise chaque œuvre présentée dans `./data/seen_history.json` (zéro répétition jusqu'à épuisement du catalogue).
  - Prépare l'œuvre suivante (`N+1`) en tâche de fond dès que l'œuvre `N` commence l'affichage de sa fiche (`start_card`), et purge les fichiers de `N` dès la fin du flux HTTP `DMDZ`/`DMDS` (`?purge=true`), via `DELETE /api/v1/{domain}/stream/{item_id}.rgb565.stream`, ou sur `stop_stream` / `stream_eof`.
- **Profils ESP32 Passifs Gérés par le Serveur (`dmd_profiles.json`) & File d'Attente à la Demande** :
  - Supporte les DMD multi-moteurs complets (`ArcadeMatrix`, Modèle 1) et les récepteurs hybrides gérés par le serveur (Modèle 2A, `MQTT+TCP`) **ainsi que** les récepteurs passifs UDP `:4210` `DMDF` ultra-légers optionnels (**Modèle 2B**, ~180 lignes C++, zéro UI, zéro PSRAM sur `ESP32_STD`, `supports_local_card: false`, `UDP-PASSIVE` où même la Fiche Info de Phase 1 est rendue dans le flux RGB565) configurés centralement dans `./data/dmd_profiles.json`.
  - Recherche catalogue localisée (`GET /api/v1/{domain}/search`), file prioritaire asynchrone par DMD (`POST /api/v1/clients/{dmd_id}/queue/async`, `enqueue_next` / `play_now` avec `fallback_query` optionnel), contrôles temps réel `Skip` / `Pause` / `Resume` / `Stop` et intégration **`FrontendSync`** (isolation `{dmd_id}_sync`, `mark_seen: false`, et arrêt instantané des `1..N` arbres de processus de conversion via `DELETE /api/v1/clients/{dmd_id}/queue` à la sortie d'un jeu sur Recalbox / Batocera / RetroPie / RetroBat / LaunchBox / Playnite).
- **Cache Persistant des Conversions On-Demand & Purge en 1 Clic** :
  - Cache disque persistant optionnel (`Dashboard Admin -> 2. Runtime, Workers & Limites Vidéo -> Cache Persistant des Conversions On-Demand`) indexé par **`(Système + Jeu + Résolution du Panneau + Style Carte/Vidéo)`** avec quota disque configurable (Mo) pour une relance instantanée (`0 ms`, purge en 1 clic via `POST /api/v1/cache/on-demand/evict`).
- **Propulsé par `dmd_gif_converter` (`>= 8.0.13`)** : Cadrage vidéo orthogonal (`auto_action` IA Let Me Handle It, `panorama`, `center_crop`), colorimétrie LED HUB75 (`auto` Smart Color Boost IA, `pixel_art`, `anime`, `cinema`), redimensionnement Lanczos + `unsharp`, et **panoramas zoom-to-cover uniformes déterministes** sans bandes noires — **YOKO** (`128x32`, `128x64`, `256x64`) défilant de **haut en bas**, et **TATE** (`64x128`, `32x128`) défilant de **gauche à droite**.
- **Coffre-Fort d'Identifiants à 3 Niveaux & Caviardage Automatique des Logs HTTP** : Résolution `1. Surcharges WebUI server_config.json` $\to$ `2. Variables .env / docker-compose` $\to$ `3. Coffre natif C compilé en CI/CD (_prod_vault)`, protégée par `SecretRedactingLogFilter` (`httpx`/`httpcore` bridés à `WARNING`) garantissant qu'aucun secret API ou mot de passe URL ne fuite dans les logs conteneur.
- **Notification de Mise à Jour Sensible à l'OS** : Vérification légère intégrée (`GET /api/v1/system/update-check`) affichant une bannière discrète dans la Web UI dès qu'une nouvelle release GitHub officielle est disponible pour votre environnement actif (`macOS .dmg`, `Windows .zip`, `Linux .tar.gz` ou `Docker`).
- **Batch Scraper GIF `RGB888` en Streaming & Packs Offline ArcadeMatrix (Onglet #7)** :
  - **Playlists Horloge par Filtres Aléatoires (`random_filter`)** : Scrapez `1..10 000` titres uniques sur `games`, `movies`, `series` et `anime` via des **bulles cliquables à sélection directe** (Systèmes, Genres & Décennies filtrés dynamiquement, zéro `Ctrl+Clic`) et les **icônes visuelles filaires DMD du Studio** pour la composition **à la carte** (`Full Showcase`, `Video Only`, `Poster Only`, `Marquee Only`, `Card + Description`, `Description Only`, `Screenshot Only` ou `Custom`) ainsi que les 5 dispositions de Card pixel-art, durée vidéo réglable de `2s` jusqu'à **`120s` max**, et cadrage IA `LetMeHandle` + boost couleur LED. Trie automatiquement les `.gif` `RGB888` 24 bits dans des dossiers plats (`<system>_<genre>`, ex. `snes_platformer`, `megadrive_fighting`, `neogeo_run&gun`) avec génération automatique de `index.txt` et `playlists.json`.
  - **Synchro In-Game Offline Recalbox / Batocera (`recalbox_gamelist`)** : Chargez un ou plusieurs fichiers `gamelist.xml` pour exporter `showcase/<system>/<rom>.gif` (`showcase_tate/<system>/<rom>.gif` en TATE) ainsi que les marquees compagnons non-entrelacés `pixelcade/<system>/<rom>.png` pour une synchronisation Showcase In-Game `0 ms` 100 % autonome hors-ligne sur `ArcadeMatrix` (ESP32/S3) et `ArcadeMatrix_RPi`.
  - **Streaming Direct vers Dossier Utilisateur en Arrière-Plan (`0` Stockage Serveur / `0` Saturation `tmpfs` Docker)** : Écrit les `.gif` au fil de l'eau directement dans le dossier PC / carte SD sélectionné via un `Web Worker` dédié + `SSE` + maintien actif `AudioContext` sub-audible (continue sans ralentir même en changeant d'onglet, avec repli universel `stream.zip` `ZIP_STORED` en `O(1)` RAM) et supprime (`unlink`) chaque fichier serveur dès réception de l'`ACK`.

---

## Exemple Rapide de Vérification

```bash
# 1. Vérifier l'état du serveur, les chaînes multi-sources actives, les workers et le port MQTT
curl -s http://localhost:8890/api/v1/health | jq .

# 2. Récupérer le référentiel consolidé en français pour Retro Games (55+ Systèmes -> Genres & Décennies)
curl -s "http://localhost:8890/api/v1/games/filters?lang=fr" | jq '.systems[0], .genres[:3]'
```

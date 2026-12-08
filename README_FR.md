# DMD Media Showcase Server

🇬🇧 [English](README.md) | 🇫🇷 Français | 🇪🇸 [Español](README_ES.md)

[![Dernière Release](https://img.shields.io/badge/T%C3%A9l%C3%A9charger-Windows%20%7C%20macOS%20%7C%20Linux%20%7C%20Docker-00E5FF?style=for-the-badge)](https://github.com/red77290/dmd_media_showcase/releases/latest)
[![Communauté Telegram](https://img.shields.io/badge/Telegram-Communaut%C3%A9-2CA5E0?style=for-the-badge&logo=telegram&logoColor=white)](https://t.me/+DrSdAO8UMUViNmE0)
[![Ko-fi](https://img.shields.io/badge/Ko--fi-Soutenir-FF5E5B?style=for-the-badge&logo=ko-fi&logoColor=white)](https://ko-fi.com/red1l)

Application compagnon **zéro configuration** pour **[ArcadeMatrix (ESP32 / ESP32-S3)](https://github.com/red77290/ArcadeMatrix)** et **[ArcadeMatrix_RPi](https://github.com/red77290/ArcadeMatrix_RPI)** : diffuse automatiquement (en direct ou en packs hors-ligne sur carte SD) des **Jeux Rétro, Films, Séries TV et Animes** sans jamais se répéter, et enrichit les lancements de jeux sur **Recalbox / Batocera / RetroPie**.

> [!IMPORTANT]
> ### 🚀 Première utilisation ? Démarrez en 2 minutes (0 config, 0 compte requis)
> 1. **Téléchargez et lancez** 👉 **[Dernière Release GitHub](https://github.com/red77290/dmd_media_showcase/releases/latest)** : **`dmd-media-showcase.exe`** (Windows), **`DMD Media Showcase.app`** (macOS), `./start_showcase.sh` (Linux) ou **Docker**. Tout est inclus (Python, FFmpeg, MQTT et clés API chiffrées).
> 2. **Activez sur votre DMD** : dans la Web UI d'ArcadeMatrix → **`Système → MQTT & API → 🎬 DMD Media Showcase`**, passez sur **Activé**, cliquez sur **🔄 Tester** (`🟢 Communication OK`) puis **Enregistrer**, et ajoutez un moteur Showcase dans **`Affichage`**.
>
> 👉 **[📖 Lire le Tutoriel Complet Débutant — Mode Online, Offline & Batch Scraper (`docs/TUTORIAL_ONLINE_OFFLINE_SCRAPING_FR.md`)](docs/TUTORIAL_ONLINE_OFFLINE_SCRAPING_FR.md)**

---

## Sommaire

- [Mode Online vs Offline vs Hybride — Que choisir ?](#mode-online-vs-offline-vs-hybride--que-choisir-)
- [Installation rapide (PC / Mac / Linux / Docker)](#installation-rapide-pc--mac--linux--docker)
- [Aperçu sur matrice LED et interface Web](#aperçu-sur-matrice-led-et-interface-web)
- [Index de la documentation](#index-de-la-documentation)
- [Remerciements](#remerciements)

---

## Mode Online vs Offline vs Hybride — Que choisir ?

Pas besoin d'être informaticien : **DMD Media Showcase** vous laisse choisir librement entre le **streaming en direct** et l'**autonomie totale sur carte MicroSD** (ou les deux à la fois) :

| Votre besoin | Mode recommandé | Ce que vous avez à faire |
| :--- | :--- | :--- |
| 🌐 **« J'ai le Wi-Fi et un PC / Mac / NAS : je ne veux copier aucun fichier »** | **Mode 100 % ONLINE** *(Streaming Direct)* | Lancez Showcase et activez le bouton **Showcase Server** sur votre DMD (`🟢 Communication OK`). Tout arrive en direct sans jamais se répéter. |
| 🕰️ **« Je veux 500 ou 1 000 GIFs triés par console/genre pour l'Horloge, PC éteint »** | **Mode OFFLINE — Playlists Clock** | Ouvrez l'onglet **`7. Batch Scraper`**, choisissez vos filtres + style à la carte, et copiez les dossiers (`snes_platformer`, `neogeo_run&gun`... + `playlists.json`) dans `/gifs/` sur la carte SD. |
| 🕹️ **« J'ai une borne Recalbox / Batocera sans serveur PC ni Internet »** | **Mode OFFLINE — Synchro In-Game** | Importez vos fichiers `gamelist.xml` dans l'onglet **`7. Batch Scraper`**, puis copiez `showcase/` et `pixelcade/` à la racine de la carte SD : fiche + vidéo démarrent en **`0 ms`** à chaque jeu lancé ! |
| ⚡ **« Je veux mes favoris en `0 ms` sur la SD ET la découverte infinie quand mon PC est allumé »** | **Mode HYBRIDE** *(Automatique)* | Copiez votre pack `showcase/` sur la SD **et** laissez **Showcase Server** activé : le DMD lit toujours la carte SD en priorité (`0` trafic réseau) et interroge le serveur uniquement pour les jeux absents de la SD. |

👉 **[📖 Lire le Tutoriel Complet Pas-à-Pas (Débutants, PC, Docker/NAS & Smartphone) : `docs/TUTORIAL_ONLINE_OFFLINE_SCRAPING_FR.md`](docs/TUTORIAL_ONLINE_OFFLINE_SCRAPING_FR.md)**

---

## Installation rapide (PC / Mac / Linux / Docker)

### Applications clé en main *(Recommandé — 0 installation)*
Téléchargez le paquet de votre OS depuis **[GitHub Releases](https://github.com/red77290/dmd_media_showcase/releases/latest)** :
- **Windows (`x64`)** : décompressez `DMD_Media_Showcase_Windows_x64.zip` et lancez **`dmd-media-showcase.exe`** (ou `Start_Showcase_Windows.bat`).
- **macOS (`arm64`)** : ouvrez `DMD_Media_Showcase_macOS_arm64.dmg`, glissez **`DMD Media Showcase.app`** dans *Applications* et lancez-la *(1er lancement app non notarisée : Clic droit → **Ouvrir** ou `xattr -cr "/Applications/DMD Media Showcase.app"`)*.
- **Linux (`x64`)** : décompressez `DMD_Media_Showcase_Linux_x64.tar.gz` et lancez `./start_showcase.sh`.

### Docker Compose *(NAS / Raspberry Pi / Home-Lab)*
```bash
curl -fsSLO https://raw.githubusercontent.com/red77290/dmd_media_showcase/main/docker-compose.yml
docker compose up -d
```

L'interface Web s'ouvre sur **`http://localhost:8890/`** (ou **`http://dmdmediashowcase.local:8890/`** sur le réseau local) pour le monitoring en direct, le Studio de cartes et le Batch Scraper Offline.  
👉 *Commandes `docker run`, volumes Portainer, connexion DMD détaillée et dépannage mDNS : **[Guide QuickStart (`docs/QUICKSTART_FR.md`)](docs/QUICKSTART_FR.md)**.*

---

## Aperçu sur matrice LED et interface Web

### 🕹️ Séquences Réelles sur Matrice LED HUB75 128×32 (Générées en Direct via l'API Showcase)

Chaque œuvre assemble automatiquement une diffusion RGB565 multi-chapitres adaptée à la géométrie exacte de votre panneau (`128×32` DMD classique `4:1` ci-dessous) :
**`1. Fiche Info Animée`** (jaquette, badge système, défilement auto année/note & synopsis fluide) $\to$ **`2. Panoramas Zoom-to-Cover Jaquette & Marquee`** $\to$ **`3. Balayage Capture In-Game`** $\to$ **`4. Vidéo Gameplay / Trailer Cadrée par IA`**.

| **Garou: Mark of the Wolves (`Neo Geo` • `128×32`)** | **Super Street Fighter II X / Turbo (`CPS2` • `128×32`)** | **Metal Slug X (`Neo Geo` • `128×32`)** |
| :---: | :---: | :---: |
| ![Garou: Mark of the Wolves Démo DMD HUB75 128x32](demo/dmd_garou_motw_neogeo.gif) | ![Super Street Fighter II X CPS2 Démo DMD HUB75 128x32](demo/dmd_ssf2x_cps2.gif) | ![Metal Slug X Neo Geo Démo DMD HUB75 128x32](demo/dmd_metal_slug_x_neogeo.gif) |
| `Classic Split` • `Tinted` • `auto_action` + `pixel_art` | `Badge Header` • `Neon Border` • `auto_action` + `pixel_art` | `Classic Split` • `Poster Wash` • `auto_action` + `pixel_art` |

### Interface Web multilingue (`FR` / `EN` / `ES`)

| **1. Vue d'Ensemble Live** | **2. Studio Card & Simulateur LED** |
| :---: | :---: |
| [![Vue d'ensemble](demo/ui_overview_live.png)](demo/ui_overview_live.png) | [![Studio Card](demo/ui_card_studio.png)](demo/ui_card_studio.png) |
| Suivi en direct des matrices connectées, files prêtes et sources actives. | 5 mises en page pixel-art (YOKO & TATE) avec aperçu LED temps réel. |
| **3. Recherche & File On-Demand** | **4. Profils DMD & Tags Visuels** |
| [![Recherche Catalogue](demo/ui_ondemand_search.png)](demo/ui_ondemand_search.png) | [![Rotation et Tags](demo/ui_passive_rotation.png)](demo/ui_passive_rotation.png) |
| Recherche jeux (`sf2x`, `kof98`…), films, séries, anime et envoi immédiat. | Sélection visuelle par systèmes, genres et décennies. |
| **5. Batch Scraper & Packs Offline** | **6. Interface Mobile (iPhone / Android)** |
| [![Batch Scraper](demo/ui_batch_scraper.png)](demo/ui_batch_scraper.png) | [![Mode Mobile](demo/demo_batch_scraper_live.gif)](demo/ui_batch_scraper_mobile.png) |
| Export de playlists GIF ou packs Recalbox/Batocera (`gamelist.xml`) vers la SD. | Scraping sans blocage et téléchargement `.zip` en 1 tap ([capture complète](demo/ui_batch_scraper_mobile.png)). |

---

## Index de la documentation

| Ce que vous cherchez | Documentation |
| :--- | :--- |
| **Choisir entre Online / Offline / Hybride et créer des packs SD (débutant)** | [Tutoriel Online, Offline & Batch Scraper (`docs/TUTORIAL_ONLINE_OFFLINE_SCRAPING_FR.md`)](docs/TUTORIAL_ONLINE_OFFLINE_SCRAPING_FR.md) |
| **Installer via Docker / Portainer / `.exe` / `.dmg` et connecter un DMD** | [Guide QuickStart (`docs/QUICKSTART_FR.md`)](docs/QUICKSTART_FR.md) |
| **Voir le détail technique de toutes les fonctionnalités et commandes de test** | [Référence des Fonctionnalités (`docs/FEATURES_REFERENCE_FR.md`)](docs/FEATURES_REFERENCE_FR.md) |
| **Gérer les 11 sources API, le coffre chiffré, ScreenScraper et la fusion** | [Sources & Agrégation (`docs/SOURCES_AND_AGGREGATION_FR.md`)](docs/SOURCES_AND_AGGREGATION_FR.md) |
| **Intégrer un ESP32 / ESP32-S3 / RPi ou récepteur passif UDP (`DMDZ v2` / `DMDF`)** | [Intégration ESP32 & Récepteurs (`docs/ESP32_INTEGRATION_FR.md`)](docs/ESP32_INTEGRATION_FR.md) |
| **Comprendre l'architecture interne ou développer un scraper** | [Architecture (`docs/ARCHITECTURE_FR.md`)](docs/ARCHITECTURE_FR.md) · [Guide Développeur (`docs/DEVELOPER_FR.md`)](docs/DEVELOPER_FR.md) |
| **Consulter les spécifications API REST & MQTT/UDP** | [OpenAPI 3.1 (`docs/openapi.yaml`)](docs/openapi.yaml) · [AsyncAPI 2.6 (`docs/asyncapi.yaml`)](docs/asyncapi.yaml) |

---

## Remerciements

Un grand merci aux projets indépendants de préservation, aux bases de données communautaires et aux contributeurs bénévoles qui maintiennent ce patrimoine arcade, console, cinéma, séries et japanimation ouvert et accessible via leurs APIs développeurs :

- **[ScreenScraper.fr](https://www.screenscraper.fr/)** — Base communautaire francophone de préservation rétrogaming et ses contributeurs bénévoles pour l'accès API développeur, les marquees/wheels détourés, captures pixel-art, synopsis localisés et vidéos de gameplay *(n'hésitez pas à y créer un compte joueur gratuit ou à soutenir leurs serveurs sur Tipeee/Patreon)*.
- **[Arcade Database — ArcadeItalia (ADB)](http://adb.arcadeitalia.net/)** (*Motoschifo* & la communauté ArcadeItalia) — Archive ouverte de référence MAME et bornes d'arcade préservant flyers d'époque, marquees, historique matériel et vidéos d'attract-mode.
- **[Libretro Thumbnails](https://thumbnails.libretro.com/)**, **[Wikidata](https://www.wikidata.org/) / [Wikipédia](https://fr.wikipedia.org/)** & **[Internet Archive](https://archive.org/)** — Dépôts communautaires ouverts assurant la préservation des boîtes régionales consoles/portables, de la taxonomie structurée et des archives vidéo.
- **[The Movie Database (TMDB)](https://www.themoviedb.org/)**, **[TheTVDB](https://thetvdb.com/)** & **[TVMaze](https://www.tvmaze.com/)** — Bases communautaires cinéma et télévision mettant à disposition un accès API développeur ainsi que leurs visuels et traductions multilingues.
- **[Jikan API](https://jikan.moe/)**, **[AnimeThemes.moe](https://animethemes.moe/)** & **[AniList](https://anilist.co/)** — Projets indépendants et open-source dédiés à l'animation japonaise fournissant catalogues structurés et génériques `OP`/`ED` sans crédits.

"""
Unit & API tests for direct Recalbox / Batocera / RetroPie console gamelist scanning,
ROM-extension auto-detection, system selection filtering, and Sega 32X / console candidate resolution.
"""

from __future__ import annotations

import io
import stat
import tarfile
from types import SimpleNamespace
from typing import Any, List, Optional
from unittest.mock import AsyncMock

import httpx
import pytest

from app.application.batch_scraper_service import BatchScraperService
from app.domain.batch_scraper_specs import BatchScrapeConfig
from app.domain.entities import FilterCriteria, MediaCandidate
from app.domain.gamelist_catalog import (
    GamelistGameEntry,
    apply_gamelist_candidate_overrides,
    build_gamelist_fallback_candidate,
    build_gamelist_search_queries,
    clean_gamelist_search_title,
    infer_system_from_gamelist_context,
    infer_system_from_rom_extension,
    parse_recalbox_gamelist_xml,
    summarize_gamelist_systems,
)
from app.infrastructure.console_gamelist_fetcher import (
    ConsoleFetchError,
    ConsoleFetchResult,
    FetchedGamelistFile,
    _build_credential_attempts,
    _extract_tar_gz_gamelists,
    fetch_console_gamelists_sync,
    validate_console_host,
)


def _make_tar_gz(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for name, data in entries.items():
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def test_rom_extension_inference_and_gamelist_probe():
    assert infer_system_from_rom_extension("./Knuckles Chaotix (Japan, USA).32x") == "sega32x"
    assert infer_system_from_rom_extension("./Super Mario World.sfc") == "snes"
    assert infer_system_from_rom_extension("./Sonic the Hedgehog.md") == "megadrive"
    assert infer_system_from_rom_extension("./Metroid Fusion.gba") == "gba"
    assert infer_system_from_rom_extension("./Super Mario 64.z64") == "n64"
    assert infer_system_from_rom_extension("./ssf2t.zip") == ""

    assert (
        infer_system_from_gamelist_context(
            source_relpath="gamelist.xml",
            first_rom_path="./Virtua Racing Deluxe (Europe).32x",
        )
        == "sega32x"
    )

    xml = """<?xml version="1.0"?>
    <gameList>
        <game>
            <path>./Doom (Europe).zip</path>
            <name>Doom</name>
        </game>
        <game>
            <path>./Knuckles' Chaotix (Japan, USA).32x</path>
            <name>Knuckles' Chaotix</name>
            <desc>Jeu de plateforme 32X avec Knuckles.</desc>
        </game>
    </gameList>
    """
    parsed = parse_recalbox_gamelist_xml(xml, source_relpath="gamelist.xml")
    assert len(parsed) == 2
    assert all(e.system == "sega32x" for e in parsed)

    details = summarize_gamelist_systems(parsed, is_tate=False, lang="fr")
    assert details == [
        {
            "system": "sega32x",
            "label": "Sega 32X",
            "count": 2,
            "target_dir": "showcase/sega32x",
            "pixelcade_dir": "pixelcade/sega32x",
        }
    ]


def test_clean_title_queries_and_sega32x_media_defaults():
    assert clean_gamelist_search_title("Virtua Racing Deluxe (Europe) [!]") == "Virtua Racing Deluxe"
    assert clean_gamelist_search_title("After Burner Complete ~ After Burner (Japan, USA)") == "After Burner Complete"
    assert clean_gamelist_search_title("Legend of Zelda, The (USA)") == "The Legend of Zelda"

    console_entry = GamelistGameEntry(
        system="sega32x",
        rom_path="./Virtua Racing Deluxe (Europe).32x",
        rom_stem="Virtua Racing Deluxe (Europe)",
        title="Virtua Racing Deluxe (Europe)",
        synopsis="Course 3D sur Sega 32X.",
    )
    queries = build_gamelist_search_queries(console_entry, "sega32x")
    assert queries[0] == "Virtua Racing Deluxe"

    arcade_entry = GamelistGameEntry(
        system="neogeo",
        rom_path="./mslugx.zip",
        rom_stem="mslugx",
        title="Metal Slug X",
    )
    arc_queries = build_gamelist_search_queries(arcade_entry, "neogeo")
    assert arc_queries[0] == "mslugx"
    assert "Metal Slug X" in arc_queries

    # Fallback uses canonical Sega 32X blue (#0D47A1, NEVER #FF6D00 orange) + YouTube gameplay search
    fb = build_gamelist_fallback_candidate(console_entry, "sega32x", "fr")
    assert fb.badge == "32X"
    assert fb.badge_color == "#0D47A1"
    assert fb.theme_palette == (13, 71, 161)
    assert fb.youtube_url == "ytsearch1:Virtua Racing Deluxe Sega 32X gameplay"

    # Matched candidate without video_url (e.g. libretro on sega32x) gets automatic youtube_url
    matched = MediaCandidate(
        id="games_libretro_sega32x_virtua",
        domain="games",
        title="Virtua Racing Deluxe",
        year="1994",
        badge="32X",
        badge_color="#0D47A1",
        subtitle="Racing",
        rating="8.8",
        synopsis="Default",
        poster_url="https://example.com/boxart.png",
        video_url=None,
        youtube_url=None,
    )
    enriched = apply_gamelist_candidate_overrides(matched, console_entry, "sega32x")
    assert enriched.synopsis == "Course 3D sur Sega 32X."
    assert enriched.youtube_url == "ytsearch1:Virtua Racing Deluxe Sega 32X gameplay"


@pytest.mark.asyncio
async def test_resolve_gamelist_candidate_retries_clean_title_and_cross_platform():
    seen_calls: List[tuple[str, List[str]]] = []

    async def fake_search_on_demand(
        domain: str,
        query: str,
        lang: str = "fr",
        criteria: Optional[FilterCriteria] = None,
    ) -> Optional[MediaCandidate]:
        sys_list = list(criteria.systems) if criteria else []
        seen_calls.append((query, sys_list))
        # Simulate strict sega32x search missing, then cross-platform succeeding on clean title
        if query == "Doom" and sys_list == []:
            return MediaCandidate(
                id="games_igdb_doom",
                domain="games",
                title="Doom",
                year="1994",
                badge="DOS",
                badge_color="#555555",
                subtitle="FPS",
                rating="9.0",
                synopsis="Classic FPS",
                poster_url="https://images.igdb.com/doom.jpg",
            )
        return None

    chain = SimpleNamespace(search_on_demand=AsyncMock(side_effect=fake_search_on_demand))
    svc = BatchScraperService(chain_service=chain)
    entry = GamelistGameEntry(
        system="32x",
        rom_path="./Doom (Europe).32x",
        rom_stem="Doom (Europe)",
        title="Doom (Europe)",
        synopsis="Version Sega 32X du celebre FPS.",
    )
    cand = await svc._resolve_gamelist_candidate(entry, BatchScrapeConfig(mode="recalbox_gamelist", lang="fr"))

    assert seen_calls[0] == ("Doom", ["sega32x"])
    assert ("Doom", []) in seen_calls
    assert cand.poster_url == "https://images.igdb.com/doom.jpg"
    assert cand.badge == "32X"
    assert cand.badge_color == "#0D47A1"
    assert cand.extra_meta["system"] == "sega32x"
    assert cand.youtube_url == "ytsearch1:Doom Sega 32X gameplay"


def test_console_host_validation_and_credential_order():
    assert validate_console_host("192.168.1.42") == "192.168.1.42"
    assert validate_console_host("http://recalbox.local/") == "recalbox.local"
    assert validate_console_host(r"\\batocera.local\share") == "batocera.local"

    for bad in ("", "   ", "192.168.1.1; rm -rf /", "root@192.168.1.1", "bad host"):
        with pytest.raises(ConsoleFetchError) as ei:
            validate_console_host(bad)
        assert ei.value.code == "invalid_host"

    auto_rb = _build_credential_attempts("recalbox.local", "auto")
    assert auto_rb[0] == ("recalbox", "root", "recalboxroot")

    auto_bt = _build_credential_attempts("batocera.local", "auto")
    assert auto_bt[0] == ("batocera", "root", "linux")

    custom = _build_credential_attempts("192.168.1.50", "auto", username="admin", password="secret")
    assert custom == [("recalbox", "admin", "secret")]


def test_extract_tar_gz_gamelists_security_and_filtering():
    raw_gz = _make_tar_gz(
        {
            "sega32x/gamelist.xml": b"<gameList><game><path>./Doom.32x</path><name>Doom</name></game></gameList>",
            "snes/gamelist.xml": b"<gameList><game><path>./smw.sfc</path><name>SMW</name></game></gameList>",
            "empty_sys/gamelist.xml": b"<gameList></gameList>",
            "xxe_sys/gamelist.xml": b"<!DOCTYPE x [<!ENTITY a 'b'>]><gameList><game><path>./a.zip</path></game></gameList>",
            "../escape/gamelist.xml": b"<gameList><game><path>./x.zip</path></game></gameList>",
            "snes/not_gamelist.xml": b"<gameList><game><path>./x.sfc</path></game></gameList>",
        }
    )
    files = _extract_tar_gz_gamelists(raw_gz)
    assert [f.system for f in files] == ["sega32x", "snes"]
    assert files[0].relpath == "roms/sega32x/gamelist.xml"


def test_fetch_console_gamelists_sync_ssh_tar_and_sftp_fallback(monkeypatch):
    import paramiko

    tar_bytes = _make_tar_gz(
        {
            "sega32x/gamelist.xml": b"<gameList><game><path>./Knuckles.32x</path><name>Knuckles Chaotix</name></game></gameList>",
            "snes/gamelist.xml": b"<gameList><game><path>./SMW.sfc</path><name>Super Mario World</name></game></gameList>",
        }
    )

    class _FakeSSHClientTar:
        def set_missing_host_key_policy(self, _policy: Any) -> None:
            pass

        def connect(self, **_kwargs: Any) -> None:
            pass

        def exec_command(self, cmd: str, timeout: float = 20.0) -> tuple[Any, Any, Any]:
            if "/recalbox/share/roms" in cmd:
                return None, io.BytesIO(tar_bytes), io.BytesIO(b"")
            return None, io.BytesIO(b""), io.BytesIO(b"")

        def close(self) -> None:
            pass

    monkeypatch.setattr(paramiko, "SSHClient", _FakeSSHClientTar)
    res = fetch_console_gamelists_sync("192.168.1.42", preset="recalbox")
    assert res.detected_os == "recalbox"
    assert res.method == "ssh_tar"
    assert [f.system for f in res.files] == ["sega32x", "snes"]

    # Now verify SFTP fallback when tar stream is empty
    class _FakeSftp:
        def listdir_attr(self, path: str) -> list[Any]:
            if path == "/userdata/roms":
                return [SimpleNamespace(filename="naomi", st_mode=stat.S_IFDIR | 0o755)]
            raise FileNotFoundError(path)

        def stat(self, _path: str) -> Any:
            return SimpleNamespace(st_size=120)

        def open(self, _path: str, _mode: str = "rb") -> io.BytesIO:
            return io.BytesIO(b"<gameList><game><path>./ikaruga.zip</path><name>Ikaruga</name></game></gameList>")

        def close(self) -> None:
            pass

    class _FakeSSHClientSftp:
        def set_missing_host_key_policy(self, _policy: Any) -> None:
            pass

        def connect(self, **_kwargs: Any) -> None:
            pass

        def exec_command(self, _cmd: str, timeout: float = 20.0) -> tuple[Any, Any, Any]:
            return None, io.BytesIO(b""), io.BytesIO(b"")

        def open_sftp(self) -> _FakeSftp:
            return _FakeSftp()

        def close(self) -> None:
            pass

    monkeypatch.setattr(paramiko, "SSHClient", _FakeSSHClientSftp)
    res_sftp = fetch_console_gamelists_sync("batocera.local", preset="batocera")
    assert res_sftp.detected_os == "batocera"
    assert res_sftp.method == "ssh_sftp"
    assert [f.system for f in res_sftp.files] == ["naomi"]

    # Verify auth failure raises 401
    class _FakeSSHClientAuthFail:
        def set_missing_host_key_policy(self, _policy: Any) -> None:
            pass

        def connect(self, **_kwargs: Any) -> None:
            raise paramiko.AuthenticationException("bad password")

        def close(self) -> None:
            pass

    monkeypatch.setattr(paramiko, "SSHClient", _FakeSSHClientAuthFail)
    with pytest.raises(ConsoleFetchError) as auth_err:
        fetch_console_gamelists_sync("192.168.1.42", username="root", password="wrong")
    assert auth_err.value.code == "auth_failed"
    assert auth_err.value.status_code == 401


@pytest.mark.asyncio
async def test_http_fetch_console_and_selected_systems_filtering(monkeypatch):
    from app.infrastructure.http.routers import batch_scraper as router_mod
    from app.main import app

    fake_res = ConsoleFetchResult(
        host="192.168.1.42",
        detected_os="recalbox",
        method="ssh_tar",
        files=(
            FetchedGamelistFile(
                relpath="roms/sega32x/gamelist.xml",
                system="sega32x",
                xml_content="<gameList><game><path>./Doom.32x</path><name>Doom</name></game></gameList>",
            ),
            FetchedGamelistFile(
                relpath="roms/snes/gamelist.xml",
                system="snes",
                xml_content="<gameList><game><path>./SMW.sfc</path><name>Super Mario World</name></game></gameList>",
            ),
        ),
    )
    monkeypatch.setattr(router_mod, "fetch_console_gamelists_sync", lambda *a, **kw: fake_res)

    captured_entries: List[GamelistGameEntry] = []

    async def fake_start_job(_cfg: Any, gamelist_entries: Any = None) -> dict[str, Any]:
        captured_entries.extend(gamelist_entries or [])
        return {
            "job_id": "job_filtered_test",
            "status": "running",
            "total_target": len(captured_entries),
            "planned_directories": ["showcase/sega32x"],
        }

    monkeypatch.setattr(router_mod.batch_scraper_service, "start_job", fake_start_job)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r_scan = await client.post(
            "/api/v1/batch-scraper/gamelist/fetch-console",
            json={"host": "192.168.1.42", "preset": "auto", "lang": "fr"},
        )
        assert r_scan.status_code == 200
        scan_data = r_scan.json()
        assert scan_data["detected_os"] == "recalbox"
        assert scan_data["total_games"] == 2
        assert scan_data["systems"] == ["sega32x", "snes"]
        assert len(scan_data["system_details"]) == 2
        assert scan_data["system_details"][0]["target_dir"] == "showcase/sega32x"

        # Start job selecting ONLY sega32x
        r_job = await client.post(
            "/api/v1/batch-scraper/jobs",
            json={
                "mode": "recalbox_gamelist",
                "gamelist_files": scan_data["files"],
                "selected_systems": ["sega32x"],
            },
        )
        assert r_job.status_code == 200
        assert len(captured_entries) == 1
        assert captured_entries[0].system == "sega32x"
        assert captured_entries[0].rom_stem == "Doom"

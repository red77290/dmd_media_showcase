"""
Read-Only Console Gamelist Fetcher (`app/infrastructure/console_gamelist_fetcher.py`).

Connects to a Recalbox, Batocera, or RetroPie console on the local network (via SSH or
Windows SMB share) and fetches ONLY `*/gamelist.xml` metadata files — never transferring
any ROMs — while preserving the console's exact system folder names (`sega32x`, `naomi`,
`snes`, `megadrive`, ...).
"""

from __future__ import annotations

from dataclasses import dataclass
import io
import logging
from pathlib import Path
import re
import socket
import stat
import sys
import tarfile
from typing import Dict, List, Literal, Optional, Tuple

from app.domain.batch_scraper_specs import FolderNamingPolicy
from app.domain.marquee_pack_specs import parse_recalbox_conf_manufacturers

logger = logging.getLogger("dmd_showcase.console_fetcher")

ConsolePreset = Literal["auto", "recalbox", "batocera", "retropie"]

MAX_GAMELIST_FILES = 128
MAX_SINGLE_XML_BYTES = 10 * 1024 * 1024
MAX_TOTAL_XML_BYTES = 32 * 1024 * 1024
SSH_CONNECT_TIMEOUT_S = 5.0
SSH_CMD_TIMEOUT_S = 20.0

_HOST_CLEAN_PREFIX_RE = re.compile(r"^(?:https?|ssh|sftp|smb)://", re.IGNORECASE)
_VALID_HOSTNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,252}$")
_ENTITY_GUARD_RE = re.compile(r"<!ENTITY\b", re.IGNORECASE)
_GAME_TAG_RE = re.compile(r"<game(?:\s|>)", re.IGNORECASE)

_DEFAULT_CREDENTIALS: Dict[str, List[Tuple[str, str]]] = {
    "recalbox": [("root", "recalboxroot"), ("root", "")],
    "batocera": [("root", "linux"), ("root", "")],
    "retropie": [("pi", "raspberry")],
}

# Strictly hardcoded read-only console roots (never interpolated from user input)
_CONSOLE_GAMELIST_ROOTS: Tuple[Tuple[str, str], ...] = (
    ("recalbox", "/recalbox/share/roms"),
    ("batocera", "/userdata/roms"),
    ("retropie", "/home/pi/RetroPie/roms"),
    ("retropie", "/opt/retropie/configs/all/emulationstation/gamelists"),
)


class ConsoleFetchError(Exception):
    """Structured error raised when scanning a retro console for gamelist.xml files fails."""

    def __init__(self, code: str, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class FetchedGamelistFile:
    relpath: str
    system: str
    xml_content: str


@dataclass(frozen=True)
class ConsoleFetchResult:
    host: str
    detected_os: str
    method: str
    files: Tuple[FetchedGamelistFile, ...]
    manufacturers: Tuple[str, ...] = ()


def validate_console_host(raw_host: str) -> str:
    """Validate and normalize a LAN console hostname or IPv4/IPv6 address."""
    cleaned = (raw_host or "").strip()
    cleaned = _HOST_CLEAN_PREFIX_RE.sub("", cleaned)
    cleaned = cleaned.lstrip("\\/").split("/", 1)[0].split("\\", 1)[0].strip()
    if cleaned.startswith("[") and cleaned.endswith("]"):
        cleaned = cleaned[1:-1].strip()
    if not cleaned or len(cleaned) > 253:
        raise ConsoleFetchError("invalid_host", "Please enter a valid console IP address or hostname.", 400)
    if any(ch in cleaned for ch in (" ", "\t", "\r", "\n", "@", ";", "|", "&", "$", "`", "'", '"')):
        raise ConsoleFetchError("invalid_host", "Invalid characters in console host.", 400)
    if not _VALID_HOSTNAME_RE.match(cleaned):
        raise ConsoleFetchError("invalid_host", "Invalid console hostname or IP address.", 400)
    return cleaned


def _ordered_presets(host: str, preset: ConsolePreset) -> List[str]:
    if preset in ("recalbox", "batocera", "retropie"):
        return [preset]
    low = host.lower()
    if "batocera" in low:
        return ["batocera", "recalbox", "retropie"]
    if "retropie" in low or "raspberry" in low:
        return ["retropie", "recalbox", "batocera"]
    return ["recalbox", "batocera", "retropie"]


def _build_credential_attempts(
    host: str,
    preset: ConsolePreset,
    username: str = "",
    password: str = "",
) -> List[Tuple[str, str, str]]:
    """
    Build ordered `(os_hint, username, password)` tuples without ever logging secrets.
    If the user supplied explicit credentials, try them first (exclusively if both are set).
    """
    user = (username or "").strip()
    pwd = password or ""
    presets = _ordered_presets(host, preset)

    attempts: List[Tuple[str, str, str]] = []
    seen: set[Tuple[str, str]] = set()

    def _add(os_hint: str, u: str, p: str) -> None:
        key = (u, p)
        if u and key not in seen:
            seen.add(key)
            attempts.append((os_hint, u, p))

    if user and pwd:
        _add(presets[0], user, pwd)
        return attempts

    if user and not pwd:
        _add(presets[0], user, "")
        for p_name in presets:
            for _, def_pwd in _DEFAULT_CREDENTIALS[p_name]:
                _add(p_name, user, def_pwd)
        return attempts

    if pwd and not user:
        for p_name in presets:
            def_user = _DEFAULT_CREDENTIALS[p_name][0][0]
            _add(p_name, def_user, pwd)
        _add(presets[0], "root", pwd)
        _add("retropie", "pi", pwd)
        return attempts

    for p_name in presets:
        for def_user, def_pwd in _DEFAULT_CREDENTIALS[p_name]:
            _add(p_name, def_user, def_pwd)
    return attempts


def _ordered_roots(preset: ConsolePreset, os_hint: str) -> List[Tuple[str, str]]:
    preferred = preset if preset != "auto" else os_hint
    front = [r for r in _CONSOLE_GAMELIST_ROOTS if r[0] == preferred]
    rest = [r for r in _CONSOLE_GAMELIST_ROOTS if r[0] != preferred]
    return front + rest


def _sanitize_xml_bytes(raw_bytes: bytes) -> Optional[str]:
    if not raw_bytes or len(raw_bytes) > MAX_SINGLE_XML_BYTES:
        return None
    text = raw_bytes.decode("utf-8", errors="replace").lstrip("\ufeff").strip()
    if not text or not _GAME_TAG_RE.search(text):
        return None
    if _ENTITY_GUARD_RE.search(text):
        return None
    return text


def _extract_tar_gz_gamelists(raw_gz: bytes) -> List[FetchedGamelistFile]:
    """Safely extract `<sys>/gamelist.xml` entries from a gzip-compressed tar stream."""
    if not raw_gz:
        return []
    files: List[FetchedGamelistFile] = []
    seen_sys: set[str] = set()
    total_bytes = 0
    try:
        with tarfile.open(fileobj=io.BytesIO(raw_gz), mode="r:gz") as tf:
            for member in tf.getmembers():
                if len(files) >= MAX_GAMELIST_FILES:
                    break
                if not member.isfile():
                    continue
                if member.size <= 0 or member.size > MAX_SINGLE_XML_BYTES:
                    continue
                raw_norm = member.name.replace("\\", "/")
                if raw_norm.startswith("/") or ".." in raw_norm.split("/"):
                    continue
                while raw_norm.startswith("./"):
                    raw_norm = raw_norm[2:]
                parts = [p for p in raw_norm.split("/") if p]
                if len(parts) != 2 or parts[1].lower() != "gamelist.xml":
                    continue
                sys_dir = parts[0].strip()
                if not sys_dir or sys_dir in (".", "..") or sys_dir.startswith("."):
                    continue
                if total_bytes + member.size > MAX_TOTAL_XML_BYTES:
                    break
                fobj = tf.extractfile(member)
                if fobj is None:
                    continue
                raw = fobj.read(MAX_SINGLE_XML_BYTES + 1)
                if len(raw) > MAX_SINGLE_XML_BYTES:
                    continue
                xml_text = _sanitize_xml_bytes(raw)
                if not xml_text:
                    continue
                total_bytes += len(raw)
                canonical_sys = FolderNamingPolicy.resolve_showcase_system_folder(sys_dir)
                dedup_key = f"{sys_dir.lower()}:{canonical_sys}"
                if dedup_key in seen_sys:
                    continue
                seen_sys.add(dedup_key)
                files.append(
                    FetchedGamelistFile(
                        relpath=f"roms/{sys_dir}/gamelist.xml",
                        system=canonical_sys,
                        xml_content=xml_text,
                    )
                )
    except (tarfile.TarError, EOFError, OSError):
        return []
    files.sort(key=lambda item: (item.system, item.relpath))
    return files


def _try_fetch_windows_smb(
    host: str,
    preset: ConsolePreset,
) -> Optional[ConsoleFetchResult]:
    """Fast zero-SSH fallback on Windows when `\\\\<host>\\share\\roms` SMB share is mounted/open."""
    if sys.platform != "win32":
        return None
    share_roms = Path(f"\\\\{host}\\share\\roms")
    try:
        if not share_roms.is_dir():
            return None
    except OSError:
        return None

    files: List[FetchedGamelistFile] = []
    total_bytes = 0
    try:
        children = sorted(share_roms.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return None

    for child in children:
        if len(files) >= MAX_GAMELIST_FILES:
            break
        if child.name.startswith("."):
            continue
        gl_path = child / "gamelist.xml"
        try:
            if not gl_path.is_file():
                continue
            size = gl_path.stat().st_size
            if size <= 0 or size > MAX_SINGLE_XML_BYTES or total_bytes + size > MAX_TOTAL_XML_BYTES:
                continue
            raw = gl_path.read_bytes()
        except OSError:
            continue
        xml_text = _sanitize_xml_bytes(raw)
        if not xml_text:
            continue
        total_bytes += len(raw)
        sys_dir = child.name.strip()
        files.append(
            FetchedGamelistFile(
                relpath=f"roms/{sys_dir}/gamelist.xml",
                system=FolderNamingPolicy.resolve_showcase_system_folder(sys_dir),
                xml_content=xml_text,
            )
        )

    if not files:
        return None
    detected_os = _ordered_presets(host, preset)[0]
    manufacturers: Tuple[str, ...] = ()
    try:
        conf_path = Path(f"\\\\{host}\\share\\system\\recalbox.conf")
        if conf_path.is_file():
            manufacturers = tuple(parse_recalbox_conf_manufacturers(conf_path.read_text(encoding="utf-8", errors="replace")))
    except OSError:
        manufacturers = ()
    return ConsoleFetchResult(
        host=host,
        detected_os=detected_os,
        method="smb_share",
        files=tuple(files),
        manufacturers=manufacturers,
    )


def _fetch_recalbox_manufacturers_ssh(client: object) -> Tuple[str, ...]:
    """Read-only extraction of `emulationstation.arcade.manufacturers` from `/recalbox/share/system/recalbox.conf`."""
    cmd = 'if [ -f "/recalbox/share/system/recalbox.conf" ]; then grep -i "^emulationstation\\.arcade\\.manufacturers" /recalbox/share/system/recalbox.conf 2>/dev/null || true; fi'
    try:
        _, stdout, _ = client.exec_command(cmd, timeout=5.0)  # type: ignore[attr-defined]
        raw = stdout.read(65536).decode("utf-8", errors="replace")
        return tuple(parse_recalbox_conf_manufacturers(raw))
    except Exception:
        return ()


def _fetch_via_ssh_tar(client: object, root_dir: str) -> List[FetchedGamelistFile]:
    """Stream all `*/gamelist.xml` files under a hardcoded root via read-only `tar | gzip`."""
    # `root_dir` is strictly validated against the hardcoded whitelist tuple
    allowed = {r for _, r in _CONSOLE_GAMELIST_ROOTS}
    if root_dir not in allowed:
        return []
    cmd = f'if [ -d "{root_dir}" ]; then cd "{root_dir}" && tar -czf - */gamelist.xml 2>/dev/null; fi'
    try:
        _, stdout, _ = client.exec_command(cmd, timeout=SSH_CMD_TIMEOUT_S)  # type: ignore[attr-defined]
        chunks: List[bytes] = []
        collected = 0
        while True:
            chunk = stdout.read(65536)
            if not chunk:
                break
            collected += len(chunk)
            if collected > MAX_TOTAL_XML_BYTES:
                break
            chunks.append(chunk)
        return _extract_tar_gz_gamelists(b"".join(chunks))
    except Exception:
        return []


def _fetch_via_sftp(client: object, root_dir: str) -> List[FetchedGamelistFile]:
    """Pure SFTP directory walk fallback (executes zero remote shell commands)."""
    files: List[FetchedGamelistFile] = []
    total_bytes = 0
    sftp = None
    try:
        sftp = client.open_sftp()  # type: ignore[attr-defined]
        entries = sftp.listdir_attr(root_dir)
    except Exception:
        if sftp is not None:
            try:
                sftp.close()
            except Exception:
                pass
        return []

    try:
        for entry in sorted(entries, key=lambda e: str(getattr(e, "filename", "")).lower()):
            if len(files) >= MAX_GAMELIST_FILES:
                break
            sys_dir = str(getattr(entry, "filename", "") or "").strip()
            if not sys_dir or sys_dir.startswith("."):
                continue
            st_mode = getattr(entry, "st_mode", 0) or 0
            if not (stat.S_ISDIR(st_mode) or stat.S_ISLNK(st_mode)):
                continue
            remote_xml = f"{root_dir}/{sys_dir}/gamelist.xml"
            try:
                fstat = sftp.stat(remote_xml)
                fsize = int(getattr(fstat, "st_size", 0) or 0)
                if fsize <= 0 or fsize > MAX_SINGLE_XML_BYTES or total_bytes + fsize > MAX_TOTAL_XML_BYTES:
                    continue
                with sftp.open(remote_xml, "rb") as rf:
                    raw = rf.read(MAX_SINGLE_XML_BYTES + 1)
            except Exception:
                continue
            xml_text = _sanitize_xml_bytes(raw)
            if not xml_text:
                continue
            total_bytes += len(raw)
            files.append(
                FetchedGamelistFile(
                    relpath=f"roms/{sys_dir}/gamelist.xml",
                    system=FolderNamingPolicy.resolve_showcase_system_folder(sys_dir),
                    xml_content=xml_text,
                )
            )
    finally:
        try:
            sftp.close()
        except Exception:
            pass
    files.sort(key=lambda item: (item.system, item.relpath))
    return files


def fetch_console_gamelists_sync(
    host: str,
    preset: ConsolePreset = "auto",
    username: str = "",
    password: str = "",
    port: int = 22,
) -> ConsoleFetchResult:
    """
    Connect to a Recalbox / Batocera / RetroPie console and extract all non-empty
    `*/gamelist.xml` files (read-only, zero ROMs transferred).
    """
    clean_host = validate_console_host(host)
    eff_port = max(1, min(65535, int(port or 22)))

    # 1. Windows SMB share shortcut when no custom SSH credentials were supplied
    if not (username or "").strip() and not (password or "") and eff_port == 22:
        smb_res = _try_fetch_windows_smb(clean_host, preset)
        if smb_res is not None:
            logger.info(
                "Fetched %d gamelist.xml files from %s via Windows SMB (%s)",
                len(smb_res.files),
                clean_host,
                smb_res.detected_os,
            )
            return smb_res

    try:
        import paramiko
    except ImportError as exc:
        raise ConsoleFetchError(
            "ssh_unavailable",
            "SSH client library (paramiko) is not installed on this server.",
            500,
        ) from exc

    attempts = _build_credential_attempts(clean_host, preset, username=username, password=password)
    auth_errors = 0
    connected_client = None
    matched_os_hint = "recalbox"

    for os_hint, user, pwd in attempts:
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            client.connect(
                hostname=clean_host,
                port=eff_port,
                username=user,
                password=pwd,
                timeout=SSH_CONNECT_TIMEOUT_S,
                auth_timeout=SSH_CONNECT_TIMEOUT_S,
                banner_timeout=SSH_CONNECT_TIMEOUT_S,
                look_for_keys=False,
                allow_agent=False,
            )
            connected_client = client
            matched_os_hint = os_hint
            break
        except paramiko.AuthenticationException:
            auth_errors += 1
            client.close()
            continue
        except (socket.timeout, TimeoutError, OSError, paramiko.SSHException) as exc:
            client.close()
            raise ConsoleFetchError(
                "unreachable",
                f"Cannot reach console at {clean_host}:{eff_port} ({exc}). "
                "Verify the IP address, that the console is powered on, and that SSH is enabled.",
                502,
            ) from exc

    if connected_client is None:
        if auth_errors > 0:
            raise ConsoleFetchError(
                "auth_failed",
                f"SSH authentication failed on {clean_host}. "
                "Enter your custom SSH username and password if changed from defaults "
                "(Recalbox: root/recalboxroot, Batocera: root/linux, RetroPie: pi/raspberry).",
                401,
            )
        raise ConsoleFetchError("unreachable", f"Unable to connect to {clean_host}:{eff_port}.", 502)

    try:
        for root_os, root_dir in _ordered_roots(preset, matched_os_hint):
            fetched = _fetch_via_ssh_tar(connected_client, root_dir)
            method = "ssh_tar"
            if not fetched:
                fetched = _fetch_via_sftp(connected_client, root_dir)
                method = "ssh_sftp"
            if fetched:
                manufacturers = _fetch_recalbox_manufacturers_ssh(connected_client) if root_os == "recalbox" else ()
                logger.info(
                    "Fetched %d gamelist.xml files (+%d publishers) from %s (%s) via %s",
                    len(fetched),
                    len(manufacturers),
                    clean_host,
                    root_os,
                    method,
                )
                return ConsoleFetchResult(
                    host=clean_host,
                    detected_os=root_os,
                    method=method,
                    files=tuple(fetched),
                    manufacturers=manufacturers,
                )
    finally:
        try:
            connected_client.close()
        except Exception:
            pass

    raise ConsoleFetchError(
        "no_gamelists",
        f"Connected to {clean_host}, but no non-empty gamelist.xml files were found in standard ROM folders.",
        404,
    )

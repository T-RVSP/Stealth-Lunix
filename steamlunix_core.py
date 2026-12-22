#!/usr/bin/env python3
"""Stealth Lunix core - Linux adaptation of Stealth Luma.

The Windows Stealth Luma deploys InsaneFamilyPatch (InsaneFamily.dll +
xinput1_4.dll) into Steam and writes config/lua/steamluma.lua.  Those DLLs
are Windows x64 PE files and cannot load into the Linux Steam client.  This
version uses the bundled 64-bit Linux engine instead: slsteam-moon-x64, an
LD_AUDIT-injected x86_64 engine for the steamrt64 Steam client.  It reads
<Steam>/config/stplug-in/*.lua (addappid/...) and enables Lua-owned apps.

Files are placed in:
    <Steam>/config/stplug-in/steamlunix.lua   (read by the 64-bit engine)
    <Steam>/config/lua/steamlunix.lua         (same list, OST path)
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.parse
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional

APP_NAME = "Stealth Lunix"
CURRENT_VERSION = "1.0.2"
LUA_FILENAME = "steamlunix.lua"
ENGINE_REPO = "https://github.com/IPedrax/SteamFlipper"
STORE_API = "https://store.steampowered.com/api/appdetails"
# Inside the Flatpak sandbox Steam must run on the host, not in the sandbox.
IN_FLATPAK = os.path.exists("/.flatpak-info")


def _host_argv(argv: list[str]) -> list[str]:
    if IN_FLATPAK and shutil.which("flatpak-spawn"):
        return ["flatpak-spawn", "--host"] + argv
    return argv
APPLIST_MAX_ENTRIES = 1000

# Non-game Steam apps (runtimes, compatibility tools, redistributables).
STEAM_SKIP_APPIDS = {
    "228980",   # Steamworks Common Redistributables
    "1070560",  # Steam Linux Runtime
    "1391110",  # Steam Linux Runtime - Soldier
    "1628350",  # Steam Linux Runtime - Sniper
    "4183110",  # Steam Linux Runtime 4.0
    "1493710",  # Proton Experimental
    "961940",   # Proton 3.16
    "1054830",  # Proton 4.11
    "1245040",  # Proton 5.13
    "1580130",  # Proton 6.3
    "1887720",  # Proton 7.0
    "2180100",  # Proton Hotfix
    "2230260",  # Proton Next
    "2348590",  # Proton 8.0
    "2805730",  # Proton 9.0
}
STEAM_SKIP_NAME_PARTS = (
    "steamworks",
    "proton",
    "steam linux runtime",
    "steamlinuxruntime",
    "directx",
    "redistributable",
    "vcredist",
)
STEAM_GAME_TYPES = ("game", "demo", "beta")


def version_tuple(version: str) -> tuple[int, ...]:
    parts = re.split(r"[.\-+]", str(version).strip().lstrip("v"))
    values: list[int] = []
    for part in parts:
        digits = "".join(ch for ch in part if ch.isdigit())
        values.append(int(digits) if digits else 0)
    return tuple(values)


def _xdg_dir(env_name: str, fallback: str) -> str:
    return os.environ.get(env_name) or os.path.expanduser(fallback)


BASE_PATH = os.environ.get("STEALTHLUNIX_HOME") or os.path.join(
    _xdg_dir("XDG_CONFIG_HOME", "~/.config"), "stealthlunix"
)
PROFILES_PATH = os.path.join(BASE_PATH, "profiles")
CONFIG_PATH = os.path.join(BASE_PATH, "config.json")
APP_CACHE_PATH = os.path.join(BASE_PATH, "app_cache.json")
SESSION_MARKER = os.path.join(BASE_PATH, "session.json")
LOG_PATH = os.path.join(BASE_PATH, "stealthlunix.log")

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
ENGINE_DIR = os.path.join(REPO_ROOT, "engine", "slssteam-x64")
ENGINE_INSTALL_DIR = os.path.expanduser("~/.local/share/SLSsteam")
ENGINE_MODULE = os.path.join(ENGINE_INSTALL_DIR, "SLSsteam.so")
ENGINE_INJECT = os.path.join(ENGINE_INSTALL_DIR, "library-inject.so")
ENGINE_WRAPPER = os.path.join(ENGINE_INSTALL_DIR, "steam-x64.sh")
SLS_CONFIG_DIR = os.path.expanduser("~/.config/SLSsteam")
SLS_CONFIG_PATH = os.path.join(SLS_CONFIG_DIR, "config.yaml")
SLS_LOG_PATH = os.path.expanduser("~/.SLSsteam.log")


def log(message: str) -> None:
    line = "[%s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), message)
    try:
        os.makedirs(BASE_PATH, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError:
        pass


# --------------------------------------------------------------------------
# Data model (adapted from Stealth Luma core.py)
# --------------------------------------------------------------------------

@dataclass
class Game:
    id: str
    name: str
    type: str = "Game"

    def to_dict(self) -> dict:
        return {"id": str(self.id), "name": self.name, "type": self.type}

    @staticmethod
    def from_dict(data: dict) -> "Game":
        return Game(str(data.get("id", "")), data.get("name", ""), data.get("type", "Game"))


@dataclass
class Profile:
    name: str
    games: list[Game] = field(default_factory=list)
    steam_id: str = ""
    source_app_id: str = ""
    linked_game_profiles: list[str] = field(default_factory=list)
    excluded_game_profiles: list[str] = field(default_factory=list)

    def add_game(self, game: Game) -> bool:
        if any(g.id == game.id for g in self.games):
            return False
        self.games.append(game)
        return True

    def remove_game(self, appid: str) -> bool:
        before = len(self.games)
        self.games = [g for g in self.games if g.id != str(appid)]
        return len(self.games) != before

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "games": [g.to_dict() for g in self.games],
            "steam_id": self.steam_id,
            "source_app_id": self.source_app_id,
            "linked_game_profiles": list(self.linked_game_profiles),
            "excluded_game_profiles": list(self.excluded_game_profiles),
        }

    @staticmethod
    def from_dict(data: dict) -> "Profile":
        return Profile(
            name=data.get("name", "default"),
            games=[Game.from_dict(item) for item in data.get("games", [])],
            steam_id=str(data.get("steam_id", "")),
            source_app_id=str(data.get("source_app_id", "")),
            linked_game_profiles=[str(x) for x in data.get("linked_game_profiles", [])],
            excluded_game_profiles=[str(x) for x in data.get("excluded_game_profiles", [])],
        )

    def _file_path(self) -> str:
        safe = urllib.parse.quote(self.name, safe="") + ".json"
        return os.path.join(PROFILES_PATH, safe)

    def export(self) -> None:
        os.makedirs(PROFILES_PATH, exist_ok=True)
        tmp = self._file_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2, ensure_ascii=False)
        os.replace(tmp, self._file_path())

    def export_profile(self) -> None:
        self.export()


class ProfileManager:
    def __init__(self) -> None:
        self.profiles: dict[str, Profile] = {}
        self.load()

    def load(self) -> None:
        os.makedirs(PROFILES_PATH, exist_ok=True)
        for filename in sorted(os.listdir(PROFILES_PATH)):
            if not filename.endswith(".json"):
                continue
            path = os.path.join(PROFILES_PATH, filename)
            try:
                with open(path, "r", encoding="utf-8") as handle:
                    profile = Profile.from_dict(json.load(handle))
            except (OSError, json.JSONDecodeError) as err:
                log("Profil illisible %s: %s" % (path, err))
                continue
            self.profiles[profile.name] = profile
    def create_profile(self, name: str, games: Optional[list[Game]] = None,
                       steam_id: str = "", source_app_id: str = "") -> Optional[Profile]:
        name = (name or "").strip()
        if not name:
            return None
        if name in self.profiles:
            return self.profiles[name]
        profile = Profile(name, list(games or []), str(steam_id or ""), str(source_app_id or ""))
        self.profiles[name] = profile
        profile.export()
        return profile

    def get(self, name: str) -> Optional[Profile]:
        return self.profiles.get(name)

    def delete(self, name: str) -> bool:
        profile = self.profiles.pop(name, None)
        if not profile:
            return False
        try:
            os.remove(profile._file_path())
        except OSError:
            pass
        return True

    def profile_exists(self, name: str) -> bool:
        return name in self.profiles

    def unique_profile_name(self, desired: str) -> str:
        base = desired.strip() or "Profil"
        if base not in self.profiles:
            return base
        index = 2
        while "%s (%d)" % (base, index) in self.profiles:
            index += 1
        return "%s (%d)" % (base, index)

    def rename_profile(self, old_name: str, new_name: str) -> bool:
        profile = self.profiles.get(old_name)
        if not profile or not new_name or new_name in self.profiles:
            return False
        old_path = profile._file_path()
        profile.name = new_name
        try:
            os.remove(old_path)
        except OSError:
            pass
        del self.profiles[old_name]
        self.profiles[new_name] = profile
        profile.export()
        return True

    def remove_profile(self, name: str) -> bool:
        return self.delete(name)

    def first_or_default(self, preferred: str = "") -> Optional[Profile]:
        if preferred and preferred in self.profiles:
            return self.profiles[preferred]
        return self.profiles.get("default") or next(iter(self.profiles.values()), None)


# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------

class Config:
    def __init__(self) -> None:
        self.steam_path = ""
        self.last_profile = "default"
        self.language = "fr"
        self.check_update = True
        self.manager_msg = False
        self.onlinefix_appids: list[str] = []

    @staticmethod
    def load() -> "Config":
        cfg = Config()
        if os.path.isfile(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                cfg.steam_path = data.get("steam_path", "")
                cfg.last_profile = data.get("last_profile", "default")
                cfg.language = data.get("language", "fr")
                cfg.check_update = bool(data.get("check_update", True))
                cfg.manager_msg = bool(data.get("manager_msg", False))
                cfg.onlinefix_appids = [
                    str(appid).strip() for appid in data.get("onlinefix_appids", [])
                    if str(appid).strip()
                ]
            except (OSError, json.JSONDecodeError) as err:
                log("Config illisible: %s" % err)
        if not is_valid_steam_path(cfg.steam_path):
            detected = detect_steam_path()
            if detected:
                cfg.steam_path = detected
        cfg.save()
        return cfg

    def save(self) -> None:
        os.makedirs(BASE_PATH, exist_ok=True)
        tmp = CONFIG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(
                {"steam_path": self.steam_path, "last_profile": self.last_profile,
                 "language": self.language, "check_update": self.check_update,
                 "manager_msg": self.manager_msg,
                 "onlinefix_appids": list(self.onlinefix_appids)},
                handle, indent=2,
            )
        os.replace(tmp, CONFIG_PATH)


# --------------------------------------------------------------------------
# Steam detection / process control
# --------------------------------------------------------------------------

def steam_candidates() -> list[str]:
    candidates = [
        os.environ.get("SF_STEAM_DIR", ""),
        os.environ.get("STEAM_ROOT", ""),
        os.path.expanduser("~/.local/share/Steam"),
        os.path.expanduser("~/.steam/steam"),
        os.path.expanduser("~/.steam/root"),
        os.path.expanduser("~/.var/app/com.valvesoftware.Steam/.local/share/Steam"),
    ]
    seen: set[str] = set()
    result: list[str] = []
    for path in candidates:
        if not path:
            continue
        real = os.path.realpath(os.path.expanduser(path))
        if real in seen or not is_valid_steam_path(real):
            continue
        seen.add(real)
        result.append(real)
    return result


def is_valid_steam_path(path: str) -> bool:
    if not path or not os.path.isdir(path):
        return False
    return os.path.isfile(os.path.join(path, "ubuntu12_32", "steamclient.so")) or os.path.isdir(
        os.path.join(path, "steamapps")
    )


def detect_steam_path() -> str:
    candidates = steam_candidates()
    return candidates[0] if candidates else ""


def get_steam_binary(steam_path: str) -> str:
    binary = shutil.which("steam") or ""
    if binary:
        return binary
    for candidate in (
        os.path.join(steam_path, "steam.sh"),
        os.path.expanduser("~/.steam/steam/steam.sh"),
    ):
        if os.path.isfile(candidate):
            return candidate
    return ""


def _signal_pid(pid: int, sig: signal.Signals) -> None:
    if IN_FLATPAK and shutil.which("flatpak-spawn"):
        try:
            subprocess.run(
                ["flatpak-spawn", "--host", "kill", "-" + sig.name.replace("SIG", ""), str(pid)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=4, check=False,
            )
        except (OSError, subprocess.SubprocessError):
            pass
        return
    try:
        os.kill(pid, sig)
    except OSError:
        pass


def steam_pids(steam_path: str = "") -> list[int]:
    if IN_FLATPAK and shutil.which("flatpak-spawn"):
        # The Flatpak sandbox has its own PID namespace: ask the host.
        try:
            out = subprocess.run(
                ["flatpak-spawn", "--host", "pgrep", "-x", "steam|steamwebhelper|steamservice"],
                capture_output=True, text=True, timeout=4, check=False,
            ).stdout
            return sorted({int(x) for x in out.split() if x.isdigit() and int(x) != os.getpid()})
        except (OSError, subprocess.SubprocessError):
            return []
    pids: list[int] = []
    proc = "/proc"
    if not os.path.isdir(proc):
        return pids
    for entry in os.listdir(proc):
        if not entry.isdigit():
            continue
        pid = int(entry)
        if pid == os.getpid():
            continue
        try:
            with open(os.path.join(proc, entry, "comm"), "r", encoding="utf-8", errors="ignore") as h:
                comm = h.read().strip()
        except OSError:
            continue
        if comm in ("steam", "steamwebhelper", "steamservice") or comm.startswith("steamwebhelper"):
            pids.append(pid)
    return pids


def is_steam_running(steam_path: str = "") -> bool:
    return bool(steam_pids(steam_path))


def stop_steam(steam_path: str = "", timeout: float = 25.0, force: bool = False) -> bool:
    """Ask Steam to shut down, then bound the wait. Returns True when gone."""
    if not is_steam_running(steam_path):
        return True
    binary = get_steam_binary(steam_path)
    if binary:
        try:
            subprocess.run(_host_argv([binary, "-shutdown"]), stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=8, check=False)
        except (OSError, subprocess.SubprocessError):
            pass
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not is_steam_running(steam_path):
            return True
        time.sleep(0.5)
    # Bounded escalation: SIGTERM first, SIGKILL only with force=True.
    for pid in steam_pids(steam_path):
        _signal_pid(pid, signal.SIGTERM)
    deadline = time.monotonic() + 8.0
    while time.monotonic() < deadline:
        if not is_steam_running(steam_path):
            return True
        time.sleep(0.5)
    if force:
        for pid in steam_pids(steam_path):
            _signal_pid(pid, signal.SIGKILL)
        time.sleep(0.5)
    return not is_steam_running(steam_path)


def running_client_kind() -> str:
    """Return '32', '64' or '' by inspecting running steam process cmdlines."""
    kinds: set[str] = set()
    for entry in os.listdir("/proc") if os.path.isdir("/proc") else []:
        if not entry.isdigit():
            continue
        try:
            with open("/proc/%s/cmdline" % entry, "rb") as handle:
                cmdline = handle.read().decode("utf-8", "ignore")
        except OSError:
            continue
        if "steamrt64/steam" in cmdline:
            kinds.add("64")
        elif "ubuntu12_32/steam" in cmdline:
            kinds.add("32")
    if "32" in kinds:
        return "32"
    if "64" in kinds:
        return "64"
    return ""


def launch_steam(steam_path: str) -> subprocess.Popen:
    if not os.path.isfile(ENGINE_WRAPPER):
        raise RuntimeError("Moteur 64 bits non installe: %s" % ENGINE_WRAPPER)
    # The engine is injected by LD_AUDIT through its wrapper, with the
    # 64-bit steamrt64 client forced.
    env = os.environ.copy()
    env["STEAM_FORCE_CLIENT"] = "steamrt64"
    env.pop("LD_PRELOAD", None)
    process = subprocess.Popen(
        _host_argv([ENGINE_WRAPPER]), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True, env=env if not IN_FLATPAK else None,
    )
    log("Steam lance via %s (pid %s)" % (ENGINE_WRAPPER, process.pid))
    return process


# --------------------------------------------------------------------------
# Lua manifest generation
# --------------------------------------------------------------------------

LUA_MARKER = "-- Stealth Lunix"


def get_stplugin_dir(steam_dir: str) -> str:
    return os.path.join(steam_dir, "config", "stplug-in")


def get_steam_lua_paths(steam_dir: str) -> list[str]:
    """Legacy aggregate manifests (kept for tools that expect a single file)."""
    return [
        os.path.join(get_stplugin_dir(steam_dir), LUA_FILENAME),
        os.path.join(steam_dir, "config", "lua", LUA_FILENAME),
    ]


def _valid_lua_appids(games: Iterable[Game]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for game in games:
        appid = str(game.id).strip()
        if not appid.isdigit() or appid in seen or int(appid) <= 0:
            continue
        seen.add(appid)
        result.append(appid)
        if len(result) >= APPLIST_MAX_ENTRIES:
            break
    return result


def build_lua(games: Iterable[Game], profile_name: str = "") -> str:
    lines = [
        "%s %s" % (LUA_MARKER, CURRENT_VERSION),
        "-- Profil: %s" % profile_name if profile_name else "-- Profil actif",
        "-- Moteur: slsteam-moon-x64 (steamrt64) - Famille Steam: DisableFamilyShareLock",
    ]
    for appid in _valid_lua_appids(games):
        lines.append("addappid(%s)" % appid)
    return "\n".join(lines) + "\n"


def _is_ours_lua(path: str) -> bool:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as handle:
            return handle.read(256).find(LUA_MARKER) >= 0
    except OSError:
        return False


def write_lua(games: Iterable[Game], steam_dir: str, profile_name: str = "") -> list[str]:
    if not is_valid_steam_path(steam_dir):
        raise RuntimeError("Chemin Steam invalide: %s" % steam_dir)
    appids = _valid_lua_appids(games)
    stplug = get_stplugin_dir(steam_dir)
    os.makedirs(stplug, exist_ok=True)
    # slsteam-moon-x64 discovers main apps by numeric filename stem
    # (<appid>.lua); one script per app is the format it reads and watches.
    wanted = set(appids)
    for appid in appids:
        path = os.path.join(stplug, appid + ".lua")
        content = "%s %s\n-- Profil: %s\naddappid(%s)\n" % (
            LUA_MARKER, CURRENT_VERSION, profile_name or "actif", appid)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(tmp, path)
    removed = []
    for name in os.listdir(stplug):
        if not name.endswith(".lua"):
            continue
        stem = name[:-4]
        path = os.path.join(stplug, name)
        ours = name == LUA_FILENAME or _is_ours_lua(path)
        if ours and ((stem.isdigit() and stem not in wanted) or name == LUA_FILENAME):
            try:
                os.remove(path)
                removed.append(path)
            except OSError:
                pass
    legacy_path = os.path.join(steam_dir, "config", "lua", LUA_FILENAME)
    os.makedirs(os.path.dirname(legacy_path), exist_ok=True)
    tmp = legacy_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(build_lua([Game(a, "") for a in appids], profile_name))
    os.replace(tmp, legacy_path)
    written = [os.path.join(stplug, a + ".lua") for a in appids] + [legacy_path]
    log("Lua ecrit (%d entrees): %s" % (len(appids), ", ".join(written)))
    return written


def remove_lua(steam_dir: str) -> list[str]:
    removed: list[str] = []
    if not steam_dir or not os.path.isdir(steam_dir):
        return removed
    stplug = get_stplugin_dir(steam_dir)
    candidates = list(get_steam_lua_paths(steam_dir))
    if os.path.isdir(stplug):
        for name in os.listdir(stplug):
            if name.endswith(".lua") and name[:-4].isdigit():
                candidates.append(os.path.join(stplug, name))
    for path in dict.fromkeys(candidates):
        if not os.path.isfile(path):
            continue
        if path.endswith(LUA_FILENAME) or _is_ours_lua(path):
            try:
                os.remove(path)
                removed.append(path)
            except OSError as err:
                log("Suppression Lua impossible %s: %s" % (path, err))
    return removed


def lua_status(steam_dir: str) -> dict:
    paths: list[str] = []
    count = 0
    if steam_dir:
        stplug = get_stplugin_dir(steam_dir)
        if os.path.isdir(stplug):
            for name in sorted(os.listdir(stplug)):
                if name.endswith(".lua") and name[:-4].isdigit():
                    path = os.path.join(stplug, name)
                    if _is_ours_lua(path):
                        paths.append(path)
                        count += 1
        legacy_path = os.path.join(steam_dir, "config", "lua", LUA_FILENAME)
        if os.path.isfile(legacy_path):
            paths.append(legacy_path)
    return {"paths": paths, "present": paths, "entries": count}


# --------------------------------------------------------------------------
# Steam app cache purge and Spacewar -onlinefix launch options (Luma 1.7.8)
# --------------------------------------------------------------------------

STEAM_ACCOUNT_ID_OFFSET = 76561197960265728
ONLINEFIX_OPTION = "-onlinefix"
# -realappid replies with the real AppID when the game asks for it: without it,
# some games launched as Spacewar 480 stop at startup with error 86.
ONLINEFIX_REALAPPID_OPTION = "-realappid"
ONLINEFIX_LAUNCH_OPTIONS = (ONLINEFIX_OPTION, ONLINEFIX_REALAPPID_OPTION)
VDF_APPS_PATH = ("UserLocalConfigStore", "Software", "Valve", "Steam", "apps")


def get_onlinefix_appids() -> list[str]:
    raw = Config.load().onlinefix_appids or []
    return [str(appid).strip() for appid in raw if str(appid).strip()]


def is_onlinefix_enabled(appid: str) -> bool:
    return str(appid).strip() in get_onlinefix_appids()


def set_onlinefix_enabled(appid: str, enabled: bool) -> bool:
    appid = str(appid).strip()
    if not appid.isdigit():
        return False
    cfg = Config.load()
    values = [str(value).strip() for value in cfg.onlinefix_appids if str(value).strip()]
    if enabled and appid not in values:
        values.append(appid)
    elif not enabled and appid in values:
        values.remove(appid)
    cfg.onlinefix_appids = values
    cfg.save()
    return enabled


def get_steam_account_id(steam_dir: str, steam_id: str = "") -> str:
    """Local Steam account (SteamID3) from the SteamID64 or loginusers.vdf."""
    steam_id = str(steam_id or "").strip()
    if steam_id.isdigit():
        account_id = int(steam_id) - STEAM_ACCOUNT_ID_OFFSET
        if 0 < account_id <= 0xFFFFFFFF:
            return str(account_id)
    for account in get_steam_saved_accounts(steam_dir):
        if not account.get("most_recent"):
            continue
        raw = str(account.get("steam_id", "")).strip()
        if raw.isdigit():
            account_id = int(raw) - STEAM_ACCOUNT_ID_OFFSET
            if 0 < account_id <= 0xFFFFFFFF:
                return str(account_id)
    userdata = os.path.join(steam_dir, "userdata")
    if os.path.isdir(userdata):
        candidates = sorted(
            name for name in os.listdir(userdata)
            if name.isdigit() and os.path.isdir(os.path.join(userdata, name))
        )
        if candidates:
            return candidates[-1]
    return ""


def get_steam_localconfig_path(steam_dir: str, account_id: str = "") -> str:
    account_id = str(account_id or "").strip() or get_steam_account_id(steam_dir)
    if not account_id:
        return ""
    return os.path.join(steam_dir, "userdata", account_id, "config", "localconfig.vdf")


def _vdf_quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _vdf_tokens(text: str):
    tokens = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == '"':
            j = i + 1
            chars = []
            while j < n:
                ch = text[j]
                if ch == "\\" and j + 1 < n:
                    chars.append(text[j + 1])
                    j += 2
                    continue
                if ch == '"':
                    break
                chars.append(ch)
                j += 1
            if j >= n:
                return None
            tokens.append(("str", "".join(chars), i, j + 1))
            i = j + 1
        elif c in "{}":
            tokens.append((c, c, i, i + 1))
            i += 1
        elif c == "/" and i + 1 < n and text[i + 1] == "/":
            end = text.find("\n", i)
            i = n if end < 0 else end + 1
        else:
            i += 1
    return tokens


def _vdf_block_end(tokens, open_index: int) -> int:
    depth = 0
    for index in range(open_index, len(tokens)):
        kind = tokens[index][0]
        if kind == "{":
            depth += 1
        elif kind == "}":
            depth -= 1
            if depth == 0:
                return index
    return -1


def _vdf_entries(tokens, start: int, end: int):
    entries = []
    index = start
    while index < end:
        kind, key, _, _ = tokens[index]
        if kind != "str" or index + 1 >= end:
            return None
        next_kind = tokens[index + 1][0]
        if next_kind == "{":
            close = _vdf_block_end(tokens, index + 1)
            if close < 0 or close >= end:
                return None
            entries.append({"key": key, "block": (index + 1, close)})
            index = close + 1
        elif next_kind == "str":
            entries.append({"key": key, "value_tok": index + 1})
            index += 2
        else:
            return None
    return entries


def _vdf_find_block(tokens, path):
    if tokens is None:
        return None
    open_index, close_index = -1, len(tokens)
    for position, name in enumerate(path):
        start = 0 if position == 0 else open_index + 1
        entries = _vdf_entries(tokens, start, close_index)
        if entries is None:
            return None
        match = next(
            (entry for entry in entries if entry["key"] == name and "block" in entry),
            None,
        )
        if match is None:
            return None
        open_index, close_index = match["block"]
    return open_index, close_index


def _vdf_line_indent(text: str, pos: int) -> str:
    line_start = text.rfind("\n", 0, pos) + 1
    prefix = text[line_start:pos]
    return prefix if not prefix.strip() else ""


def _set_launch_option_in_text(text: str, appid: str, option: str, enabled: bool):
    """Add or remove `option` in the AppID LaunchOptions (localconfig.vdf text)."""
    tokens = _vdf_tokens(text)
    if tokens is None:
        return text, False
    apps = _vdf_find_block(tokens, VDF_APPS_PATH)
    if apps is None:
        return text, False
    entries = _vdf_entries(tokens, apps[0] + 1, apps[1])
    if entries is None:
        return text, False
    app_entry = next(
        (entry for entry in entries if entry["key"] == str(appid) and "block" in entry),
        None,
    )
    if app_entry is None:
        if not enabled:
            return text, False
        close_pos = tokens[apps[1]][2]
        close_indent = _vdf_line_indent(text, close_pos)
        insert_at = close_pos - len(close_indent)
        block = (
            close_indent + "\t" + _vdf_quote(str(appid)) + "\n"
            + close_indent + "\t{\n"
            + close_indent + "\t\t\"LaunchOptions\"\t\t" + _vdf_quote(option) + "\n"
            + close_indent + "\t}\n"
        )
        return text[:insert_at] + block + text[insert_at:], True
    open_tok, close_tok = app_entry["block"]
    children = _vdf_entries(tokens, open_tok + 1, close_tok)
    if children is None:
        return text, False
    launch_entry = next(
        (entry for entry in children if entry["key"] == "LaunchOptions" and "value_tok" in entry),
        None,
    )
    if launch_entry is not None:
        value_index = launch_entry["value_tok"]
        current = tokens[value_index][1]
        parts = current.split()
        if enabled:
            if option in parts:
                return text, False
            new_value = " ".join(parts + [option])
        else:
            if option not in parts:
                return text, False
            new_value = " ".join(part for part in parts if part != option)
        replacement = _vdf_quote(new_value)
        start = tokens[value_index][2]
        end = tokens[value_index][3]
        return text[:start] + replacement + text[end:], True
    if not enabled:
        return text, False
    brace_pos = tokens[open_tok][2]
    next_line = text.find("\n", brace_pos)
    if next_line < 0:
        return text, False
    line_start = next_line + 1
    indent_end = line_start
    while indent_end < len(text) and text[indent_end] in "\t ":
        indent_end += 1
    child_indent = text[line_start:indent_end]
    if not child_indent:
        child_indent = _vdf_line_indent(text, brace_pos) + "\t"
    line = child_indent + '"LaunchOptions"\t\t' + _vdf_quote(option) + "\n"
    return text[:line_start] + line + text[line_start:], True


def sync_onlinefix_launch_options(steam_dir: str, account_id: str = "") -> bool:
    """Write -onlinefix -realappid to enabled AppIDs and remove them from others."""
    path = get_steam_localconfig_path(steam_dir, account_id)
    if not path or not os.path.isfile(path):
        log("localconfig.vdf introuvable: %s" % path)
        return False
    try:
        with open(path, "r", encoding="utf-8", errors="ignore", newline="") as handle:
            text = handle.read()
    except OSError as err:
        log("Lecture localconfig.vdf impossible: %s" % err)
        return False
    enabled = set(get_onlinefix_appids())
    tokens = _vdf_tokens(text)
    apps = _vdf_find_block(tokens, VDF_APPS_PATH) if tokens else None
    if apps is None:
        log("Bloc apps introuvable dans %s" % path)
        return False
    app_ids = set(enabled)
    entries = _vdf_entries(tokens, apps[0] + 1, apps[1]) or []
    for entry in entries:
        if "block" not in entry or not entry["key"].isdigit():
            continue
        open_tok, close_tok = entry["block"]
        children = _vdf_entries(tokens, open_tok + 1, close_tok) or []
        for child in children:
            if child["key"] != "LaunchOptions" or "value_tok" not in child:
                continue
            parts = tokens[child["value_tok"]][1].split()
            if any(option in parts for option in ONLINEFIX_LAUNCH_OPTIONS):
                app_ids.add(entry["key"])
    new_text = text
    for appid in sorted(app_ids):
        for option in ONLINEFIX_LAUNCH_OPTIONS:
            new_text, _changed = _set_launch_option_in_text(
                new_text, appid, option, appid in enabled)
    if new_text == text:
        log("Options -onlinefix deja a jour (%d active(s))" % len(enabled))
        return True
    try:
        tmp_path = path + ".steamlunix.tmp"
        with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(new_text)
        os.replace(tmp_path, path)
    except OSError as err:
        log("Ecriture localconfig.vdf impossible (Steam ouvert ?): %s" % err)
        return False
    log("Options -onlinefix appliquees dans localconfig.vdf (%d active(s))" % len(enabled))
    return True


# --------------------------------------------------------------------------
# Engine (SteamFlipper + InsaneFamilyPatch family-share port)
# --------------------------------------------------------------------------

def _is_elf64(path: str) -> bool:
    try:
        with open(path, "rb") as handle:
            head = handle.read(5)
        return len(head) == 5 and head[:4] == b"\x7fELF" and head[4] == 2
    except OSError:
        return False


def engine_installed(steam_path: str) -> bool:
    return (os.path.isfile(ENGINE_MODULE) and _is_elf64(ENGINE_MODULE)
            and os.path.isfile(ENGINE_WRAPPER) and os.access(ENGINE_WRAPPER, os.X_OK))


def ensure_engine_installed(steam_path: str) -> bool:
    """Install the bundled 64-bit engine into ~/.local/share/SLSsteam if missing.

    The .deb, AppImage and Flatpak ship the prebuilt module; copying it on
    first use removes the old "Install engine" prompt.
    """
    if engine_installed(steam_path):
        return True
    if not _is_elf64(os.path.join(ENGINE_DIR, "bin", "SLSsteam.so")):
        return False
    try:
        if install_engine(steam_path or "", no_build=True) != 0:
            return False
    except (OSError, RuntimeError) as err:
        log("auto-install moteur: %s" % err)
        return False
    return engine_installed(steam_path)


def _steam_has_audit() -> bool:
    if not os.path.isdir("/proc"):
        return False
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open("/proc/%s/cmdline" % entry, "rb") as handle:
                if b"steamrt64/steam" not in handle.read():
                    continue
            with open("/proc/%s/environ" % entry, "rb") as handle:
                env = handle.read()
        except OSError:
            continue
        if b"SLSsteam.so" in env:
            return True
    return False


def engine_log_loaded() -> bool:
    try:
        with open(SLS_LOG_PATH, "r", encoding="utf-8", errors="ignore") as handle:
            return "Loaded successfully" in handle.read()
    except OSError:
        return False


def engine_status(steam_path: str) -> dict:
    return {
        "source_dir": ENGINE_DIR,
        "source_present": (os.path.isfile(os.path.join(ENGINE_DIR, "Makefile"))
                           or _is_elf64(os.path.join(ENGINE_DIR, "bin", "SLSsteam.so"))),
        "module": ENGINE_MODULE,
        "module_present": os.path.isfile(ENGINE_MODULE),
        "module_elf64": _is_elf64(ENGINE_MODULE) if os.path.isfile(ENGINE_MODULE) else False,
        "wrapper": ENGINE_WRAPPER,
        "wrapper_present": os.path.isfile(ENGINE_WRAPPER),
        "config": SLS_CONFIG_PATH,
        "injected": _steam_has_audit(),
        "log_path": SLS_LOG_PATH,
        "log_loaded": engine_log_loaded(),
        "installed": engine_installed(steam_path),
    }


def _emit(on_output: Optional[Callable[[str], None]], line: str) -> None:
    log("engine: " + line)
    if on_output:
        on_output(line)


def install_engine(steam_path: str, no_build: bool = False, container: bool = False,
                   on_output: Optional[Callable[[str], None]] = None) -> int:
    binary = os.path.join(ENGINE_DIR, "bin", "SLSsteam.so")
    # Packaged builds (PyInstaller AppImage / Flatpak) ship the prebuilt module
    # and no Makefile, so they never try to compile.
    if not no_build and not getattr(sys, "frozen", False):
        makefile = os.path.join(ENGINE_DIR, "Makefile")
        if not os.path.isfile(makefile):
            raise RuntimeError("Moteur introuvable: %s" % ENGINE_DIR)
        jobs = str(os.cpu_count() or 2)
        _emit(on_output, "Compilation slsteam-moon-x64 (%s jobs)..." % jobs)
        process = subprocess.Popen(
            ["make", "-j" + jobs], cwd=ENGINE_DIR, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, bufsize=1,
        )
        assert process.stdout is not None
        for line in process.stdout:
            _emit(on_output, line.rstrip("\n"))
        code = process.wait()
        if code != 0:
            _emit(on_output, "Echec de compilation (code %d)" % code)
            return code
    if not os.path.isfile(binary) or not _is_elf64(binary):
        _emit(on_output, "Module 64 bits introuvable ou invalide: %s" % binary)
        return 1
    os.makedirs(ENGINE_INSTALL_DIR, exist_ok=True)
    shutil.copy2(binary, ENGINE_MODULE)
    inject = os.path.join(ENGINE_DIR, "bin", "library-inject.so")
    if os.path.isfile(inject):
        shutil.copy2(inject, ENGINE_INJECT)
    os.makedirs(SLS_CONFIG_DIR, exist_ok=True)
    if not os.path.isfile(SLS_CONFIG_PATH):
        default_cfg = os.path.join(ENGINE_DIR, "res", "config.yaml")
        content = ""
        if os.path.isfile(default_cfg):
            with open(default_cfg, "r", encoding="utf-8") as handle:
                content = handle.read()
        with open(SLS_CONFIG_PATH, "w", encoding="utf-8") as handle:
            handle.write(content)
    steam_sh = os.path.join(steam_path, "steam.sh") if steam_path else ""
    if not steam_sh or not os.path.isfile(steam_sh):
        steam_sh = os.path.expanduser("~/.local/share/Steam/steam.sh")
    wrapper = (
        "#!/bin/bash\n"
        "# Stealth Lunix - injection LD_AUDIT de slsteam-moon-x64 dans steamrt64.\n"
        "export STEAM_FORCE_CLIENT=steamrt64\n"
        "export LD_AUDIT=\"%s\"\n"
        "unset LD_PRELOAD\n"
        "exec \"%s\" \"$@\"\n"
    ) % (ENGINE_MODULE, steam_sh)
    tmp = ENGINE_WRAPPER + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(wrapper)
    os.chmod(tmp, 0o755)
    os.replace(tmp, ENGINE_WRAPPER)
    _emit(on_output, "Module 64 bits installe: %s" % ENGINE_MODULE)
    _emit(on_output, "Wrapper: %s -> %s" % (ENGINE_WRAPPER, steam_sh))
    _emit(on_output, "Config: %s" % SLS_CONFIG_PATH)
    return 0


def uninstall_engine(steam_path: str, on_output: Optional[Callable[[str], None]] = None) -> int:
    removed = 0
    for path in (ENGINE_WRAPPER, ENGINE_MODULE, ENGINE_INJECT):
        if os.path.isfile(path):
            try:
                os.remove(path)
                removed += 1
                _emit(on_output, "Retire: %s" % path)
            except OSError as err:
                _emit(on_output, "Suppression impossible %s: %s" % (path, err))
                return 1
    if removed == 0:
        _emit(on_output, "Aucun moteur 64 bits installe.")
    return 0


def mark_session(steam_path: str) -> None:
    os.makedirs(BASE_PATH, exist_ok=True)
    with open(SESSION_MARKER, "w", encoding="utf-8") as handle:
        json.dump({"steam_path": os.path.abspath(steam_path),
                   "started": int(time.time())}, handle)


def cleanup_session(steam_path: str = "") -> list[str]:
    """Remove the lua manifests deployed for this session."""
    marker_path = steam_path
    if os.path.isfile(SESSION_MARKER):
        try:
            with open(SESSION_MARKER, "r", encoding="utf-8") as handle:
                marker_path = json.load(handle).get("steam_path", marker_path)
        except (OSError, json.JSONDecodeError):
            pass
        try:
            os.remove(SESSION_MARKER)
        except OSError:
            pass
    return remove_lua(marker_path) if marker_path else []


def restore_steam(steam_path: str, on_output: Optional[Callable[[str], None]] = None) -> int:
    """Stop Steam, uninstall the engine, remove Lua. Returns engine uninstall code."""
    stop_steam(steam_path)
    code = uninstall_engine(steam_path, on_output=on_output)
    remove_lua(steam_path)
    cleanup_session(steam_path)
    return code


def stealth_launch(steam_path: str, profile: Profile,
                   games: Optional[list[Game]] = None) -> None:
    """Stop Steam, apply options, deploy Lua, launch Steam."""
    stop_steam(steam_path)
    sync_onlinefix_launch_options(steam_path)
    write_lua(games if games is not None else profile.games, steam_path, profile.name)
    mark_session(steam_path)
    launch_steam(steam_path)


# --------------------------------------------------------------------------
# Installed apps + Steam store metadata (DLC lists)
# --------------------------------------------------------------------------

def _read_text(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as handle:
            return handle.read()
    except OSError:
        return ""


def _vdf_unescape(value: str) -> str:
    return value.replace("\\\\", "\\").replace('\\"', '"')


def get_library_folders(steam_path: str) -> list[str]:
    folders: list[str] = []
    if not steam_path:
        return folders
    steamapps = os.path.join(steam_path, "steamapps")
    if os.path.isdir(steamapps):
        folders.append(steamapps)
    vdf = _read_text(os.path.join(steamapps, "libraryfolders.vdf"))
    for match in re.finditer(r'"path"\s+"((?:\\.|[^"\\])*)"', vdf):
        path = _vdf_unescape(match.group(1))
        candidate = os.path.join(path, "steamapps")
        if os.path.isdir(candidate) and candidate not in folders:
            folders.append(candidate)
    return folders


def _should_skip_steam_app(appid: str, name: str, installdir: str = "") -> bool:
    if str(appid) in STEAM_SKIP_APPIDS:
        return True
    haystack = ("%s %s" % (name or "", installdir or "")).lower()
    return any(part in haystack for part in STEAM_SKIP_NAME_PARTS)


def scan_installed_apps(steam_path: str) -> dict[str, dict]:
    installed: dict[str, dict] = {}
    for steamapps in get_library_folders(steam_path):
        try:
            names = os.listdir(steamapps)
        except OSError:
            continue
        for name in names:
            if not (name.startswith("appmanifest_") and name.endswith(".acf")):
                continue
            content = _read_text(os.path.join(steamapps, name))
            appid = re.search(r'"appid"\s+"(\d+)"', content)
            title = re.search(r'"name"\s+"((?:\\.|[^"\\])*)"', content)
            if not appid:
                continue
            installed[appid.group(1)] = {
                "name": _vdf_unescape(title.group(1)) if title else "App %s" % appid.group(1),
                "installdir": (re.search(r'"installdir"\s+"((?:\\.|[^"\\])*)"', content) or [None, ""])[1],
            }
    return installed


def _load_app_cache() -> dict:
    if not os.path.isfile(APP_CACHE_PATH):
        return {}
    try:
        with open(APP_CACHE_PATH, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {}


def _save_app_cache(cache: dict) -> None:
    try:
        os.makedirs(BASE_PATH, exist_ok=True)
        with open(APP_CACHE_PATH, "w", encoding="utf-8") as handle:
            json.dump(cache, handle, indent=1)
    except OSError as err:
        log("Cache apps non enregistre: %s" % err)


def fetch_app_metadata(appid: str, cache: Optional[dict] = None) -> dict:
    cache = cache if cache is not None else _load_app_cache()
    cached = cache.get(str(appid))
    if cached and cached.get("name") and "dlc" in cached:
        return cached
    metadata: dict = {"name": "", "type": "game", "dlc": []}
    try:
        import requests
        response = requests.get(
            STORE_API, params={"appids": appid, "filters": "basic,dlc", "l": "french", "cc": "fr"},
            timeout=15,
        )
        payload = response.json()
        data = (payload.get(str(appid)) or {}).get("data") or {}
        metadata["name"] = data.get("name", "")
        metadata["type"] = data.get("type", "game")
        metadata["dlc"] = [str(d) for d in data.get("dlc", [])]
    except Exception as err:  # network unavailable: keep empty metadata
        log("Metadonnees Steam indisponibles pour %s: %s" % (appid, err))
    cache[str(appid)] = metadata
    _save_app_cache(cache)
    return metadata


def fetch_game_dlcs(appid: str, game_name: str = "", cache: Optional[dict] = None) -> list[Game]:
    cache = cache if cache is not None else _load_app_cache()
    metadata = fetch_app_metadata(appid, cache)
    dlcs: list[Game] = []
    for dlc_id in metadata.get("dlc", []):
        dlc_meta = fetch_app_metadata(dlc_id, cache)
        name = dlc_meta.get("name") or "DLC %s" % dlc_id
        dlcs.append(Game(str(dlc_id), name, "DLC"))
    _save_app_cache(cache)
    return dlcs


def add_installed_games(profile: Profile, steam_path: str) -> int:
    cache = _load_app_cache()
    added = 0
    for appid, info in scan_installed_apps(steam_path).items():
        if _should_skip_steam_app(appid, info.get("name", ""), info.get("installdir", "")):
            continue
        metadata = fetch_app_metadata(appid, cache)
        if str(metadata.get("type") or "").lower() not in STEAM_GAME_TYPES:
            continue
        if profile.add_game(Game(appid, info["name"], "Game")):
            added += 1
    profile.export()
    return added


def launch_steam_normal(steam_path: str) -> subprocess.Popen:
    """Launch Steam without the stealth wrapper (restore on quit)."""
    binary = get_steam_binary(steam_path)
    if not binary:
        raise RuntimeError("Steam introuvable")
    env = os.environ.copy()
    env.pop("LD_AUDIT", None)
    env.pop("LD_PRELOAD", None)
    process = subprocess.Popen(
        _host_argv([binary]), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True, env=env if not IN_FLATPAK else None,
    )
    log("Steam relance normalement via %s (pid %s)" % (binary, process.pid))
    return process


def session_active() -> bool:
    return os.path.isfile(SESSION_MARKER)


# --------------------------------------------------------------------------
# Steam accounts, family mode, linked and installed game profiles
# --------------------------------------------------------------------------

def _parse_vdf_quoted_value(block: str, key: str) -> str:
    match = re.search(r'"{0}"\s+"((?:\\.|[^"\\])*)"'.format(re.escape(key)), block)
    if not match:
        return ""
    return _vdf_unescape(match.group(1))


def get_steam_saved_accounts(steam_path: str) -> list[dict]:
    """Saved Steam accounts (persona + id) read from config/loginusers.vdf."""
    if not is_valid_steam_path(steam_path):
        return []
    content = _read_text(os.path.join(steam_path, "config", "loginusers.vdf"))
    if not content:
        return []
    accounts: list[dict] = []
    seen: set[str] = set()
    for match in re.finditer(r'"(\d{17})"\s*\{', content):
        steam_id = match.group(1)
        if steam_id in seen:
            continue
        start = match.end()
        depth = 1
        index = start
        while index < len(content) and depth > 0:
            char = content[index]
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
            index += 1
        block = content[start:index - 1]
        account_name = _parse_vdf_quoted_value(block, "AccountName")
        persona = _parse_vdf_quoted_value(block, "PersonaName")
        accounts.append({
            "steam_id": steam_id,
            "account_name": account_name,
            "persona_name": persona or account_name or steam_id,
            "most_recent": _parse_vdf_quoted_value(block, "MostRecent") == "1",
        })
        seen.add(steam_id)
    accounts.sort(key=lambda item: item["persona_name"].lower())
    log("%d compte(s) Steam detecte(s)" % len(accounts))
    return accounts


def is_steam_account_profile(profile: Optional[Profile]) -> bool:
    return bool(profile and profile.steam_id)


def is_game_profile(profile: Optional[Profile]) -> bool:
    return bool(profile) and not profile.steam_id


def get_game_profiles_for_selector(manager: ProfileManager) -> list[Profile]:
    return sorted((p for p in manager.profiles.values() if is_game_profile(p)),
                  key=lambda item: item.name.lower())


def get_default_steam_profile_name(manager: ProfileManager, steam_path: str) -> str:
    accounts = get_steam_saved_accounts(steam_path)
    ordered = [a for a in accounts if a.get("most_recent")] + [
        a for a in accounts if not a.get("most_recent")]
    for account in ordered:
        persona = account["persona_name"]
        profile = manager.profiles.get(persona)
        if profile and is_steam_account_profile(profile):
            return persona
        for item in manager.profiles.values():
            if item.steam_id == account["steam_id"]:
                return item.name
    for profile in sorted(manager.profiles.values(), key=lambda item: item.name.lower()):
        if is_steam_account_profile(profile):
            return profile.name
    return ""


def get_ordered_profile_names(manager: ProfileManager, steam_path: str = "") -> list[str]:
    steam_profiles = [p for p in manager.profiles.values() if is_steam_account_profile(p)]
    game_profiles = [p for p in manager.profiles.values() if not is_steam_account_profile(p)]
    default = get_default_steam_profile_name(manager, steam_path)
    steam_profiles.sort(key=lambda item: (item.name != default, item.name.lower()))
    game_profiles.sort(key=lambda item: item.name.lower())
    return [p.name for p in steam_profiles + game_profiles]


def remove_empty_default_profile(manager: ProfileManager) -> bool:
    """Drop the legacy auto-created 'default' profile when it holds nothing."""
    profile = manager.profiles.get("default")
    if not profile or is_steam_account_profile(profile) or profile.source_app_id or profile.games:
        return False
    manager.delete("default")
    remove_game_profile_from_steam_links(manager, "default")
    return True


def sync_profiles_from_steam(manager: ProfileManager, steam_path: str,
                             last_profile: str = "") -> tuple[bool, dict]:
    remove_empty_default_profile(manager)
    accounts = get_steam_saved_accounts(steam_path)
    if not accounts:
        return False, {}
    renamed: dict[str, str] = {}
    by_id = {p.steam_id: p for p in manager.profiles.values() if p.steam_id}
    active_ids: set[str] = set()
    for account in accounts:
        steam_id = account["steam_id"]
        persona = account["persona_name"]
        active_ids.add(steam_id)
        if steam_id in by_id:
            profile = by_id[steam_id]
            if profile.name != persona:
                old_name = profile.name
                if manager.rename_profile(old_name, persona):
                    renamed[old_name] = persona
                    profile = manager.profiles[persona]
                else:
                    target = manager.unique_profile_name(persona)
                    manager.rename_profile(old_name, target)
                    renamed[old_name] = target
                    profile = manager.profiles[target]
            profile.steam_id = steam_id
            profile.export()
            continue
        existing = manager.profiles.get(persona)
        if existing and not existing.steam_id:
            existing.steam_id = steam_id
            existing.export()
        else:
            name = persona if persona not in manager.profiles else manager.unique_profile_name(persona)
            profile = manager.create_profile(name, steam_id=steam_id)
            if profile:
                profile.export()
    for profile in list(manager.profiles.values()):
        if profile.steam_id and profile.steam_id not in active_ids:
            manager.delete(profile.name)
    log("Comptes Steam synchronises: %d" % len(accounts))
    return True, renamed


def ensure_steam_profile_links(manager: ProfileManager, steam_path: str) -> bool:
    remove_empty_default_profile(manager)
    steam_name = get_default_steam_profile_name(manager, steam_path)
    if not steam_name or steam_name not in manager.profiles:
        return False
    steam_profile = manager.profiles[steam_name]
    if not is_steam_account_profile(steam_profile):
        return False
    valid = {child.name for child in get_game_profiles_for_selector(manager)}
    changed = False
    pruned_link = [n for n in steam_profile.linked_game_profiles if n in valid]
    if pruned_link != steam_profile.linked_game_profiles:
        steam_profile.linked_game_profiles = pruned_link
        changed = True
    pruned_excl = [n for n in steam_profile.excluded_game_profiles if n in valid]
    if pruned_excl != steam_profile.excluded_game_profiles:
        steam_profile.excluded_game_profiles = pruned_excl
        changed = True
    excluded = set(steam_profile.excluded_game_profiles)
    for child in get_game_profiles_for_selector(manager):
        if child.name in excluded or child.name in steam_profile.linked_game_profiles:
            continue
        steam_profile.linked_game_profiles.append(child.name)
        changed = True
    steam_profile.linked_game_profiles.sort(key=str.lower)
    if changed:
        steam_profile.export()
    return changed


def merge_linked_profile_games(steam_profile: Profile, manager: ProfileManager) -> list[Game]:
    games: list[Game] = []
    seen: set[str] = set()
    for linked_name in steam_profile.linked_game_profiles:
        child = manager.profiles.get(linked_name)
        if not child or not is_game_profile(child):
            continue
        for game in child.games:
            if game.id in seen:
                continue
            seen.add(game.id)
            games.append(game)
            if len(games) >= APPLIST_MAX_ENTRIES:
                return games
    return games


def get_launch_games_for_profile(profile: Profile, manager: ProfileManager) -> list[Game]:
    if is_steam_account_profile(profile):
        return merge_linked_profile_games(profile, manager)
    return list(profile.games)


def exclude_game_profile_from_steam(steam_profile: Profile, game_profile_name: str) -> None:
    if game_profile_name not in steam_profile.excluded_game_profiles:
        steam_profile.excluded_game_profiles.append(game_profile_name)
    if game_profile_name in steam_profile.linked_game_profiles:
        steam_profile.linked_game_profiles.remove(game_profile_name)


def include_game_profile_in_steam(steam_profile: Profile, game_profile_name: str) -> None:
    if game_profile_name in steam_profile.excluded_game_profiles:
        steam_profile.excluded_game_profiles.remove(game_profile_name)


def remove_game_profile_from_steam_links(manager: ProfileManager, game_profile_name: str) -> bool:
    changed = False
    for profile in manager.profiles.values():
        if not is_steam_account_profile(profile):
            continue
        if game_profile_name in profile.linked_game_profiles:
            profile.linked_game_profiles.remove(game_profile_name)
            profile.export()
            changed = True
        if game_profile_name in profile.excluded_game_profiles:
            profile.excluded_game_profiles.remove(game_profile_name)
            profile.export()
            changed = True
    return changed


def find_game_profile(manager: ProfileManager, game: Game) -> Optional[Profile]:
    if not game:
        return None
    for profile in manager.profiles.values():
        if is_steam_account_profile(profile):
            continue
        if profile.source_app_id and profile.source_app_id == str(game.id):
            return profile
        if profile.name == game.name:
            return profile
    return None


def get_profile_main_game(profile: Optional[Profile], steam_path: str = "") -> Optional[Game]:
    if not profile:
        return None
    for game in profile.games:
        if game.type == "Game":
            return game
    if profile.source_app_id:
        return Game(profile.source_app_id, profile.name, "Game")
    if steam_path and is_valid_steam_path(steam_path):
        for appid, info in scan_installed_apps(steam_path).items():
            if info.get("name") == profile.name:
                return Game(appid, info["name"], "Game")
    return None


def is_installed_game_profile(profile: Optional[Profile], steam_path: Optional[str] = None) -> bool:
    if not profile or not profile.source_app_id:
        return False
    path = steam_path or ""
    if is_valid_steam_path(path):
        return str(profile.source_app_id) in scan_installed_apps(path)
    return True


def can_delete_profile(profile: Optional[Profile], steam_path: Optional[str] = None) -> bool:
    if not is_game_profile(profile):
        return False
    return not is_installed_game_profile(profile, steam_path)


def get_installed_base_games(steam_path: str) -> list[Game]:
    if not is_valid_steam_path(steam_path):
        return []
    cache = _load_app_cache()
    games: list[Game] = []
    for appid, info in scan_installed_apps(steam_path).items():
        name = info.get("name") or ""
        if _should_skip_steam_app(appid, name, info.get("installdir", "")):
            continue
        metadata = fetch_app_metadata(appid, cache)
        if str(metadata.get("type") or "").lower() not in STEAM_GAME_TYPES:
            continue
        games.append(Game(appid, name or metadata.get("name") or "App %s" % appid, "Game"))
    games.sort(key=lambda item: item.name.lower())
    return games


def _resolve_dlc_name(dlc_id: str, cache: dict, installed: dict) -> str:
    dlc_id = str(dlc_id)
    if dlc_id in installed and installed[dlc_id].get("name"):
        return installed[dlc_id]["name"]
    cached = cache.get(dlc_id) or {}
    if cached.get("name"):
        return cached["name"]
    metadata = fetch_app_metadata(dlc_id, cache)
    return metadata.get("name") or "DLC %s" % dlc_id


def build_game_configuration(steam_path: str, app_id: str, game_name: str) -> list[Game]:
    """Game + DLC configuration for an installed title (one metadata call)."""
    cache = _load_app_cache()
    installed = scan_installed_apps(steam_path)
    main_game = Game(str(app_id), game_name, "Game")
    result = [main_game]
    seen = {main_game.id}
    metadata = fetch_app_metadata(app_id, cache)
    for dlc_id in metadata.get("dlc", []):
        dlc_id = str(dlc_id)
        if dlc_id in seen:
            continue
        dlc_name = _resolve_dlc_name(dlc_id, cache, installed)
        result.append(Game(dlc_id, dlc_name, "DLC"))
        seen.add(dlc_id)
        if len(result) >= APPLIST_MAX_ENTRIES:
            break
    _save_app_cache(cache)
    return result


def refresh_profile_dlc_names(manager: ProfileManager) -> int:
    """Fill DLC names left as `DLC <appid>` or empty in existing profiles."""
    cache = _load_app_cache()
    changed = 0
    for profile in manager.profiles.values():
        dirty = False
        for game in profile.games:
            if game.type != "DLC":
                continue
            name = (game.name or "").strip()
            if name and name != "DLC %s" % game.id:
                continue
            cached = cache.get(game.id) or {}
            if not cached.get("name"):
                fetch_app_metadata(game.id, cache)
                cached = cache.get(game.id) or {}
            resolved = cached.get("name") or ""
            if resolved and resolved != game.name:
                game.name = resolved
                dirty = True
                changed += 1
        if dirty:
            profile.export()
    if changed:
        _save_app_cache(cache)
    return changed


def apply_game_configuration(profile: Profile, configuration: list[Game]) -> tuple[int, int]:
    total = len(configuration)
    profile.games = configuration[:APPLIST_MAX_ENTRIES]
    profile.export()
    return total, len(profile.games)


def remove_uninstalled_game_profiles(manager: ProfileManager, steam_path: str) -> list[str]:
    if not is_valid_steam_path(steam_path):
        return []
    installed = scan_installed_apps(steam_path)
    cache = _load_app_cache()
    removed: list[str] = []
    for profile in list(manager.profiles.values()):
        if is_steam_account_profile(profile) or not profile.source_app_id:
            continue
        appid = str(profile.source_app_id)
        info = installed.get(appid)
        drop = info is None
        if info is not None:
            if _should_skip_steam_app(appid, info.get("name", ""), info.get("installdir", "")):
                drop = True
            else:
                metadata = cache.get(appid) or {}
                app_type = str(metadata.get("type") or "").lower()
                if app_type and app_type not in STEAM_GAME_TYPES:
                    drop = True
        if not drop:
            continue
        manager.delete(profile.name)
        remove_game_profile_from_steam_links(manager, profile.name)
        removed.append(profile.name)
    removed.sort(key=str.lower)
    return removed


def sync_installed_game_profiles(manager: ProfileManager, steam_path: str,
                                 load_dlc: bool = False) -> dict:
    if not is_valid_steam_path(steam_path):
        return {"created": [], "removed": []}
    remove_empty_default_profile(manager)
    removed = remove_uninstalled_game_profiles(manager, steam_path)
    created: list[Game] = []
    existing_sources = {p.source_app_id for p in manager.profiles.values()
                        if not is_steam_account_profile(p) and p.source_app_id}
    for game in get_installed_base_games(steam_path):
        if game.id in existing_sources or manager.profile_exists(game.name):
            continue
        if not manager.create_profile(game.name, games=[game], source_app_id=game.id):
            continue
        created.append(game)
        if load_dlc:
            try:
                profile = manager.profiles[game.name]
                apply_game_configuration(profile, build_game_configuration(steam_path, game.id, game.name))
            except Exception as err:  # network unavailable: keep base game only
                log("DLC non charges pour %s: %s" % (game.name, err))
    ensure_steam_profile_links(manager, steam_path)
    return {"created": created, "removed": removed}


def refresh_steam_launch_profiles(manager: ProfileManager, steam_path: str,
                                  steam_profile: Profile) -> dict:
    if not is_valid_steam_path(steam_path) or not is_steam_account_profile(steam_profile):
        return {"linked": 0, "reloaded": 0, "errors": []}
    steam_profile.excluded_game_profiles = []
    ensure_steam_profile_links(manager, steam_path)
    reloaded = 0
    errors: list[str] = []
    for linked_name in list(steam_profile.linked_game_profiles):
        child = manager.profiles.get(linked_name)
        if not child:
            continue
        main_game = get_profile_main_game(child, steam_path)
        if not main_game:
            continue
        try:
            apply_game_configuration(child, build_game_configuration(
                steam_path, main_game.id, main_game.name))
            reloaded += 1
        except Exception as err:  # reported per profile
            log("Rechargement impossible %s: %s" % (linked_name, err))
            errors.append(linked_name)
    steam_profile.export()
    return {"linked": len(steam_profile.linked_game_profiles),
            "reloaded": reloaded, "errors": errors}


def file_digest(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()

"""SteamCMD integration for the PC agent: install / update / validate games.

SteamCMD must be installed. Set its path in pc_agent_config.json:
  "steamcmd_path": "C:\\\\steamcmd\\\\steamcmd.exe"

Free / anonymous-accessible apps work with anonymous login.
Owned games require Steam login (set steam_username in config; password is prompted
interactively in the SteamCMD window the first time, then cached by Steam).
"""
import os
import subprocess

from steam_control import STEAM_GAMES


def _resolve_appid(name: str) -> str | None:
    low = name.lower().strip()
    if low.isdigit():
        return low
    return STEAM_GAMES.get(low)


def _steamcmd(cfg: dict) -> str | None:
    path = cfg.get("steamcmd_path", "")
    if path and os.path.isfile(path):
        return path
    # Common default location
    default = r"C:\steamcmd\steamcmd.exe"
    return default if os.path.isfile(default) else None


def update_game(name: str, cfg: dict, validate: bool = False) -> str:
    appid = _resolve_appid(name)
    if not appid:
        return f"Unknown game '{name}'. Use the Steam AppID number, e.g. 'update 730'."
    exe = _steamcmd(cfg)
    if not exe:
        return ("SteamCMD not found. Install it and set steamcmd_path in config. "
                "Download: https://developer.valvesoftware.com/wiki/SteamCMD")

    user = cfg.get("steam_username", "")
    login = ["+login", user] if user else ["+login", "anonymous"]
    cmd = [exe] + login + ["+app_update", appid]
    if validate:
        cmd.append("validate")
    cmd.append("+quit")

    try:
        # Launch in a visible console so login prompts (if any) are usable
        subprocess.Popen(["cmd", "/c", "start", "cmd", "/k"] + cmd)
        action = "Validating" if validate else "Updating"
        return f"{action} {name} (AppID {appid}) via SteamCMD. Watch the console window for progress."
    except Exception as e:
        return f"Failed to launch SteamCMD: {e}"


def install_game(name: str, cfg: dict) -> str:
    # In SteamCMD, install and update are the same command
    return update_game(name, cfg, validate=False)


def validate_game(name: str, cfg: dict) -> str:
    return update_game(name, cfg, validate=True)

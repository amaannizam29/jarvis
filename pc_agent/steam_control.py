"""Steam and Epic Games launcher for the PC agent."""
import os
import subprocess
import re

# Common Steam app IDs
STEAM_GAMES = {
    "cs2": "730", "counter strike": "730", "csgo": "730",
    "dota": "570", "dota 2": "570",
    "gta5": "271590", "gta v": "271590",
    "minecraft": None,  # not on Steam
    "fortnite": None,   # Epic only
    "apex": "1172470", "apex legends": "1172470",
    "rust": "252490",
    "pubg": "578080",
    "valheim": "892970",
    "terraria": "105600",
    "stardew": "413150", "stardew valley": "413150",
    "hollow knight": "367520",
    "elden ring": "1245620",
    "cyberpunk": "1091500", "cyberpunk 2077": "1091500",
    "witcher 3": "292030", "the witcher 3": "292030",
    "rimworld": "294100",
    "satisfactory": "526870",
    "factorio": "427520",
    "rocket league": "252950",
    "rainbow six siege": "359550", "r6": "359550",
}


def launch_steam_game(name: str) -> str:
    low = name.lower().strip()
    app_id = STEAM_GAMES.get(low)

    # If we have an app ID, launch directly
    if app_id:
        try:
            subprocess.Popen(f'start "" "steam://rungameid/{app_id}"', shell=True)
            return f"Launching {name} on Steam (AppID {app_id})."
        except Exception as e:
            return f"Failed: {e}"

    # Try the Steam search URL
    try:
        subprocess.Popen(f'start "" "steam://search/{name.replace(" ", "%20")}"', shell=True)
        return f"Opened Steam search for: {name}"
    except Exception as e:
        return f"Failed: {e}"


def launch_epic_game(name: str) -> str:
    try:
        subprocess.Popen(f'start "" "com.epicgames.launcher://apps/{name}?action=launch"', shell=True)
        return f"Attempting to launch {name} on Epic Games."
    except Exception as e:
        return f"Failed: {e}"


def open_steam() -> str:
    try:
        subprocess.Popen('start "" "steam://"', shell=True)
        return "Opening Steam."
    except Exception as e:
        return f"Failed: {e}"


def open_epic() -> str:
    try:
        subprocess.Popen('start "" "com.epicgames.launcher://apps"', shell=True)
        return "Opening Epic Games Launcher."
    except Exception as e:
        return f"Failed: {e}"


def steam_status() -> str:
    """Check if Steam is running."""
    import psutil
    for p in psutil.process_iter(["name"]):
        if "steam" in (p.info["name"] or "").lower():
            return "Steam is running."
    return "Steam is not running. Start it first."

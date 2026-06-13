"""Parse Telegram messages into PC control intents. Pure, no I/O, testable."""
import re

# App aliases
ALIASES = {
    "chrome": "chrome", "google chrome": "chrome",
    "firefox": "firefox", "edge": "msedge",
    "browser": "chrome",
    "notepad": "notepad", "notes": "notepad",
    "calculator": "calc", "calc": "calc",
    "explorer": "explorer", "file explorer": "explorer", "files": "explorer",
    "word": "winword", "excel": "excel", "powerpoint": "powerpnt",
    "vscode": "code", "vs code": "code", "visual studio code": "code",
    "terminal": "wt", "windows terminal": "wt",
    "powershell": "powershell", "cmd": "cmd",
    "task manager": "taskmgr",
    "settings": "ms-settings:",
    "paint": "mspaint",
    "spotify": "spotify",
    "discord": "discord", "steam": "steam",
    "vlc": "vlc", "obs": "obs64",
    "whatsapp": "whatsapp", "zoom": "zoom",
    "teams": "teams", "outlook": "outlook",
    "snipping tool": "SnippingTool",
    "epic": "EpicGamesLauncher", "epic games": "EpicGamesLauncher",
    # Folders via shell:
    "downloads": "shell:Downloads",
    "documents": "shell:Personal",
    "desktop": "shell:Desktop",
    "pictures": "shell:My Pictures",
    "music": "shell:My Music",
    "videos": "shell:My Videos",
    "onedrive": "shell:OneDrive",
    "recycle bin": "shell:RecycleBinFolder",
}

HOTKEYS = {
    "go to desktop": ("win", "d"), "show desktop": ("win", "d"),
    "minimize all": ("win", "m"), "minimize all windows": ("win", "m"),
    "task view": ("win", "tab"), "switch windows": ("alt", "tab"),
    "lock": ("win", "l"), "lock pc": ("win", "l"), "lock screen": ("win", "l"),
    "run": ("win", "r"), "open run": ("win", "r"),
    "windows search": ("win",),
    "settings": ("win", "i"), "open settings": ("win", "i"),
    "action center": ("win", "a"),
    "clipboard": ("win", "v"),
    "snap left": ("win", "left"), "snap right": ("win", "right"),
    "maximize": ("win", "up"), "minimize": ("win", "down"),
    "volume up": ("volumeup",), "vol up": ("volumeup",), "louder": ("volumeup",),
    "volume down": ("volumedown",), "vol down": ("volumedown",), "quieter": ("volumedown",),
    "mute": ("volumemute",), "unmute": ("volumemute",),
    "play pause": ("playpause",), "pause": ("playpause",),
    "copy": ("ctrl", "c"), "paste": ("ctrl", "v"),
    "undo": ("ctrl", "z"), "redo": ("ctrl", "y"),
    "select all": ("ctrl", "a"), "save": ("ctrl", "s"),
    "close tab": ("ctrl", "w"), "close window": ("alt", "f4"),
    "new tab": ("ctrl", "t"), "refresh": ("f5",),
    "full screen": ("f11",), "escape": ("escape",), "esc": ("escape",),
    "back": ("alt", "left"), "forward": ("alt", "right"),
    "task manager": ("ctrl", "shift", "esc"),
    **{f"f{i}": (f"f{i}",) for i in range(1, 13)},
}


def parse(text: str) -> tuple[str, str]:
    raw = (text or "").strip()
    t   = raw.lower().strip(".,!?")

    # Help
    if t in ("/help", "help", "/commands", "commands", "/start", "start", "?"):
        return ("help", "")

    # Screenshot
    if any(w in t for w in ["screenshot", "screen shot", "capture screen", "take screenshot", "take a screenshot"]):
        return ("screenshot", "")

    # Screen analysis (describe what's on screen)
    if any(p in t for p in ["what's on my screen", "what is on my screen", "analyze my screen",
                             "describe my screen", "what do you see on screen", "look at my screen"]):
        return ("screen_analyze", "")

    # Continuous screen awareness
    m = re.match(r"(?i)^watch (?:my )?screen(?: every)? ?(\d+)?", raw)
    if m:
        secs = int(m.group(1)) if m.group(1) else 60
        return ("awareness_start", str(secs))
    if t in ("stop watching", "stop watching screen", "stop screen watch", "unwatch screen"):
        return ("awareness_stop", "")
    if t in ("watching status", "awareness status", "are you watching"):
        return ("awareness_status", "")
    if t in ("what am i doing", "what am i working on"):
        return ("awareness_now", "")
    if t in ("my activity", "recent activity", "what have i been doing", "activity log"):
        return ("awareness_activity", "")

    # System stats
    if t in ("cpu", "cpu usage") or ("cpu" in t and "usage" in t):
        return ("cpu", "")
    if t in ("ram", "memory", "ram usage") or ("ram" in t or "memory" in t) and any(w in t for w in ["usage", "how much", "status"]):
        return ("ram", "")
    if "disk" in t or ("storage" in t and "status" in t):
        return ("disk", "")
    if t in ("gpu",) or "gpu" in t or "graphics card" in t:
        return ("gpu", "")
    if "battery" in t:
        return ("battery", "")
    if t in ("network", "network info", "network status", "my network", "ip", "my ip") or "ip address" in t:
        return ("network", "")
    if "running" in t and any(w in t for w in ["apps", "processes", "programs"]):
        return ("list_procs", "")
    if t in ("sysinfo", "system info", "system status", "system specs") or ("system" in t and any(w in t for w in ["info", "status", "specs"])):
        return ("sysinfo", "")

    # Named hotkeys
    for shortcut, keys in HOTKEYS.items():
        if t == shortcut or t.startswith(shortcut + " "):
            return ("hotkey", " ".join(keys))

    # --- File controller ---
    # Create file
    m = re.match(r"(?i)^create (?:file|a file) ['\"]?(.+?)['\"]?(?: with content| containing)?\s*(.*)$", raw)
    if m: return ("file_create", f"{m.group(1).strip()}|||{m.group(2).strip()}")

    # Create folder
    m = re.match(r"(?i)^(?:create|make) (?:folder|directory) ['\"]?(.+)['\"]?$", raw)
    if m: return ("file_mkdir", m.group(1).strip())

    # Delete file
    m = re.match(r"(?i)^(?:delete|remove) (?:file|folder)? ?['\"]?(.+)['\"]?$", raw)
    if m: return ("file_delete", m.group(1).strip())

    # Move file
    m = re.match(r"(?i)^move ['\"]?(.+?)['\"]? to ['\"]?(.+)['\"]?$", raw)
    if m: return ("file_move", f"{m.group(1).strip()}|||{m.group(2).strip()}")

    # Copy file
    m = re.match(r"(?i)^copy ['\"]?(.+?)['\"]? to ['\"]?(.+)['\"]?$", raw)
    if m: return ("file_copy", f"{m.group(1).strip()}|||{m.group(2).strip()}")

    # Rename file
    m = re.match(r"(?i)^rename ['\"]?(.+?)['\"]? to ['\"]?(.+)['\"]?$", raw)
    if m: return ("file_rename", f"{m.group(1).strip()}|||{m.group(2).strip()}")

    # Read file
    m = re.match(r"(?i)^(?:read|show|open|display|print) (?:file|contents of)? ?['\"]?(.+\.\w+)['\"]?$", raw)
    if m: return ("file_read", m.group(1).strip())

    # List directory
    m = re.match(r"(?i)^(?:list|show|what(?:'s| is) in) (?:the )?(?:folder|directory|path)? ?['\"]?(.+)['\"]?$", raw)
    if m:
        p = m.group(1).strip()
        if p.lower() in ("desktop", "downloads", "documents", "pictures", "music", "videos"):
            return ("file_list", p)

    # Disk usage
    if "disk usage" in t or "storage usage" in t or "how much space" in t:
        return ("disk_full", "")

    # List desktop
    if "list desktop" in t or "what's on my desktop" in t or "desktop files" in t:
        return ("file_list", "desktop")

    # Organize desktop
    if "organize desktop" in t or "clean desktop" in t or "sort desktop" in t:
        return ("desktop_organize", "")

    # Wallpaper
    m = re.match(r"(?i)^(?:set|change) (?:the )?wallpaper(?: to)? (.+)$", raw)
    if m: return ("desktop_wallpaper", m.group(1).strip())

    # Reminder
    m = re.match(r"(?i)^(?:remind me|set (?:a )?reminder)(?: at| on| for)? (.+)$", raw)
    if m: return ("reminder", m.group(1).strip())

    # YouTube (but not "play X on steam/epic" — those are game launches handled below)
    m = re.match(r"(?i)^(?:play|open youtube and play|youtube play) (.+)$", raw)
    if m and not re.search(r"(?i)\bon (steam|epic)\b", raw):
        return ("youtube_play", m.group(1).strip())
    if t in ("youtube", "open youtube", "youtube trending"):
        return ("youtube_trending", "")
    m = re.match(r"(?i)^youtube (.+)$", raw)
    if m: return ("youtube_play", m.group(1).strip())

    # WhatsApp/Telegram message
    m = re.match(r"(?i)^(?:send|message|text) (.+?) (?:on|via|through) (whatsapp|telegram): (.+)$", raw)
    if m: return ("send_message", f"{m.group(1).strip()}|||{m.group(3).strip()}|||{m.group(2).strip()}")

    # Write/run code
    m = re.match(r"(?i)^(?:write|create) (?:a )?(?:python |js |javascript |bash )?(?:script|code|program|file) (?:that |to )?(.+)$", raw)
    if m: return ("code_write", m.group(1).strip())

    # Run code file
    m = re.match(r"(?i)^run (?:file |script )?['\"]?(.+\.\w+)['\"]?$", raw)
    if m: return ("code_run", m.group(1).strip())

    # ── Browser (visible Chrome) ──────────────────────────────────────────────
    if t.startswith("browse to ") or (t.startswith("go to ") and ("." in t or "http" in t)):
        return ("browser_go", raw.split(" ", 2)[-1].strip())
    m = re.match(r"(?i)^(?:browser |web )?search(?: for)? (.+)$", raw)
    if m and not any(w in t for w in ["find", "where is", "locate"]):
        return ("browser_search", m.group(1).strip())
    if t in ("browser title", "current page", "what page am i on"):
        return ("browser_title", "")
    if t in ("browser back", "go back", "back page"):
        return ("browser_back", "")
    if t in ("browser forward", "go forward"):
        return ("browser_forward", "")
    if t in ("browser refresh", "refresh page", "reload page"):
        return ("browser_refresh", "")
    if "browser screenshot" in t or "screenshot browser" in t:
        return ("browser_screenshot", "")
    if t in ("close browser", "quit browser", "stop browser"):
        return ("browser_close", "")
    if t in ("get page text", "read the page", "what does the page say"):
        return ("browser_text", "")
    if t in ("scroll down", "page down"):
        return ("browser_scroll", "down")
    if t in ("scroll up", "page up"):
        return ("browser_scroll", "up")
    m = re.match(r"(?i)^(?:browser )?click(?: on)? (.+)$", raw)
    if m: return ("browser_click", m.group(1).strip())

    # ── Steam / Epic ──────────────────────────────────────────────────────────
    m = re.match(r"(?i)^update (.+?)(?: on steam| game)?$", raw)
    if m and ("steam" in t or t.startswith("update ")):
        return ("steam_update", m.group(1).strip())
    m = re.match(r"(?i)^(?:install|download) (.+?) (?:on steam|game)$", raw)
    if m: return ("steam_install", m.group(1).strip())
    m = re.match(r"(?i)^validate (.+?)(?: on steam| game)?$", raw)
    if m: return ("steam_validate", m.group(1).strip())
    m = re.match(r"(?i)^(?:play|launch|open|start) (.+?) on steam$", raw)
    if m: return ("steam_game", m.group(1).strip())
    m = re.match(r"(?i)^steam (?:launch|play|open|run) (.+)$", raw)
    if m: return ("steam_game", m.group(1).strip())
    if t in ("open steam", "launch steam", "steam"):
        return ("steam_open", "")
    if t == "steam status":
        return ("steam_status", "")
    m = re.match(r"(?i)^(?:play|launch|open|start) (.+?) on epic$", raw)
    if m: return ("epic_game", m.group(1).strip())
    if t in ("open epic", "epic games", "launch epic"):
        return ("epic_open", "")

    # Open app or folder
    m = re.match(r"(?i)^(open|launch|start|run|show me|go to)\s+(.+)$", raw)
    if m:
        name = m.group(2).strip()
        return ("open_app", ALIASES.get(name.lower(), name))

    # Close app
    m = re.match(r"(?i)^(close|kill|quit|exit|stop|terminate)\s+(.+)$", raw)
    if m: return ("close_app", m.group(2).strip())

    # Type text
    m = re.match(r"(?i)^type\s+(.+)$", raw)
    if m: return ("type_text", m.group(1))

    # Press key combo
    m = re.match(r"(?i)^(press|hit|hotkey)\s+(.+)$", raw)
    if m: return ("hotkey", m.group(2).strip())

    # File send
    m = re.match(r"(?i)^(send me|send|get|fetch|give me|share)\s+(.+?)(\s+(file|document|pdf|notes?))?$", raw)
    if m:
        q = re.sub(r"\b(the|my|a|an)\b", "", m.group(2), flags=re.I).strip()
        return ("file_send", q)

    # File search
    m = re.match(r"(?i)^(find|search for|locate|where is|where'?s)\s+(.+?)(\s+(file|document|pdf))?$", raw)
    if m: return ("file_search", m.group(2).strip())

    # Shutdown PC
    if t in ("shutdown", "shut down", "shutdown pc", "turn off pc", "power off"):
        return ("pc_shutdown", "")

    # Restart PC
    if t in ("restart", "restart pc", "reboot"):
        return ("pc_restart", "")

    # Sleep PC
    if t in ("sleep", "sleep pc", "hibernate"):
        return ("pc_sleep", "")

    return ("unknown", raw)

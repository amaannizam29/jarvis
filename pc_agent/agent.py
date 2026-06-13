"""JarvisOS PC Agent — Full Windows Control
Features: file ops, desktop control, reminders, YouTube, system stats,
screenshots, screen analysis, code writing, process management, PC power.
"""
import json, os, platform, re, subprocess, sys, tempfile, time

import requests

from commands import parse
from security import is_authorized, is_path_allowed
import browser_control as bc
import steam_control as sc
import whatsapp_control as wc
import steamcmd_control as scmd
import awareness
import authority

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "pc_agent_config.json")


def load_config() -> dict:
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"[pc-agent] config not found at {CONFIG_PATH}")
        print("[pc-agent] copy pc_agent_config.example.json -> pc_agent_config.json")
        sys.exit(1)


def api(token, method): return f"https://api.telegram.org/bot{token}/{method}"

def send(token, chat_id, text):
    try: requests.post(api(token,"sendMessage"), json={"chat_id":chat_id,"text":text[:4000]}, timeout=20)
    except Exception as e: print("send failed:", e)

def send_doc(token, chat_id, path):
    try:
        with open(path,"rb") as f:
            requests.post(api(token,"sendDocument"), data={"chat_id":chat_id}, files={"document":(os.path.basename(path),f)}, timeout=120)
    except Exception as e: print("send_doc failed:", e)

def send_photo(token, chat_id, path):
    try:
        with open(path,"rb") as f:
            requests.post(api(token,"sendPhoto"), data={"chat_id":chat_id}, files={"photo":(os.path.basename(path),f)}, timeout=60)
    except Exception as e: print("send_photo failed:", e)

# ── System stats ──────────────────────────────────────────────────────────────

def cpu_info():
    import psutil
    p = psutil.cpu_percent(interval=0.5)
    freq = psutil.cpu_freq()
    return f"CPU: {p}% ({psutil.cpu_count()} threads{f' @ {freq.current:.0f}MHz' if freq else ''})"

def ram_info():
    import psutil
    m = psutil.virtual_memory()
    return f"RAM: {m.percent}% used ({m.used//2**20} MB / {m.total//2**20} MB)"

def disk_info():
    import psutil
    parts = []
    for dp in psutil.disk_partitions():
        try:
            u = psutil.disk_usage(dp.mountpoint)
            parts.append(f"{dp.mountpoint}: {u.percent}% ({u.used//2**30}G / {u.total//2**30}G)")
        except Exception: pass
    return "Disk:\n" + "\n".join(parts) if parts else "Disk: unavailable"

def disk_full_info():
    import psutil
    lines = ["Disk usage:"]
    for dp in psutil.disk_partitions():
        try:
            u = psutil.disk_usage(dp.mountpoint)
            bar = "█" * int(u.percent/10) + "░" * (10 - int(u.percent/10))
            lines.append(f"{dp.device} [{bar}] {u.percent}%  {u.used//2**30}G/{u.total//2**30}G free: {u.free//2**30}G")
        except Exception: pass
    return "\n".join(lines)

def gpu_info():
    try:
        import pynvml; pynvml.nvmlInit()
        h = pynvml.nvmlDeviceGetHandleByIndex(0)
        name = pynvml.nvmlDeviceGetName(h)
        if isinstance(name, bytes): name = name.decode()
        util = pynvml.nvmlDeviceGetUtilizationRates(h)
        mem = pynvml.nvmlDeviceGetMemoryInfo(h)
        return f"GPU: {name}  {util.gpu}% util  {mem.used//2**20}/{mem.total//2**20}MB"
    except Exception: pass
    try:
        r = subprocess.run(["nvidia-smi","--query-gpu=name,utilization.gpu,memory.used,memory.total","--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5)
        if r.returncode == 0: return "GPU: " + r.stdout.strip()
    except Exception: pass
    return "GPU: no NVIDIA GPU detected"

def battery_info():
    import psutil
    b = psutil.sensors_battery()
    if b is None: return "Battery: not detected (desktop?)"
    status = "charging" if b.power_plugged else "discharging"
    mins = int(b.secsleft/60) if b.secsleft and b.secsleft > 0 else None
    return f"Battery: {b.percent:.0f}% ({status}{f', ~{mins}m left' if mins else ''})"

def network_info():
    import psutil, socket
    lines = []
    try: lines.append(f"Hostname: {socket.gethostname()}")
    except Exception: pass
    for iface, addrs in psutil.net_if_addrs().items():
        for a in addrs:
            if a.family.name == "AF_INET" and not a.address.startswith("127."):
                lines.append(f"{iface}: {a.address}")
    return "\n".join(lines) if lines else "Network: no interfaces found"

def list_procs():
    import psutil
    procs = sorted(
        [(p.info["name"], p.info["cpu_percent"], p.info["memory_info"].rss//2**20)
         for p in psutil.process_iter(["name","cpu_percent","memory_info"])
         if p.info["name"] and p.info["memory_info"]], key=lambda x: x[2], reverse=True)[:15]
    lines = ["Top processes (by RAM):"]
    for name, cpu, mem in procs:
        lines.append(f"  {name:<30} {cpu:5.1f}% CPU  {mem}MB")
    return "\n".join(lines)

def sysinfo():
    import psutil
    u = platform.uname()
    boot = time.strftime("%Y-%m-%d %H:%M", time.localtime(psutil.boot_time()))
    return f"System: {u.system} {u.release}\nMachine: {u.machine}\nProcessor: {u.processor}\nBoot: {boot}"

# ── Screenshot ────────────────────────────────────────────────────────────────

def take_screenshot():
    path = os.path.join(tempfile.gettempdir(), "jarvis_screenshot.png")
    try:
        import pyautogui; img = pyautogui.screenshot(); img.save(path); return path
    except Exception: pass
    try:
        import mss
        with mss.mss() as sct: sct.shot(output=path)
        return path
    except Exception as e:
        print("screenshot failed:", e); return None

def screen_analyze():
    """Take screenshot and return path for analysis."""
    return take_screenshot()

# ── File operations ───────────────────────────────────────────────────────────

FOLDER_SHORTCUTS = {
    "desktop": os.path.join(os.path.expanduser("~"), "Desktop"),
    "downloads": os.path.join(os.path.expanduser("~"), "Downloads"),
    "documents": os.path.join(os.path.expanduser("~"), "Documents"),
    "pictures": os.path.join(os.path.expanduser("~"), "Pictures"),
    "music": os.path.join(os.path.expanduser("~"), "Music"),
    "videos": os.path.join(os.path.expanduser("~"), "Videos"),
}

def resolve_path(p: str) -> str:
    low = p.strip().lower()
    if low in FOLDER_SHORTCUTS:
        return FOLDER_SHORTCUTS[low]
    p = p.replace("%USERPROFILE%", os.path.expanduser("~"))
    p = p.replace("~", os.path.expanduser("~"))
    return p

def file_list(path: str) -> str:
    p = resolve_path(path)
    if not os.path.isdir(p):
        return f"Not a directory: {p}"
    items = os.listdir(p)
    dirs  = sorted([i for i in items if os.path.isdir(os.path.join(p, i))])
    files = sorted([i for i in items if os.path.isfile(os.path.join(p, i))])
    lines = [f"Contents of {p} ({len(items)} items):"]
    for d in dirs[:20]:  lines.append(f"  📁 {d}/")
    for f in files[:30]: lines.append(f"  📄 {f}")
    if len(items) > 50:  lines.append(f"  ... and {len(items)-50} more")
    return "\n".join(lines)

def file_create(name_and_content: str) -> str:
    parts = name_and_content.split("|||", 1)
    name = resolve_path(parts[0].strip())
    content = parts[1].strip() if len(parts) > 1 else ""
    try:
        os.makedirs(os.path.dirname(name) or ".", exist_ok=True)
        with open(name, "w", encoding="utf-8") as f: f.write(content)
        return f"Created: {name}"
    except Exception as e: return f"Failed: {e}"

def file_mkdir(path: str) -> str:
    p = resolve_path(path)
    try: os.makedirs(p, exist_ok=True); return f"Created folder: {p}"
    except Exception as e: return f"Failed: {e}"

def file_delete(path: str) -> str:
    import shutil
    p = resolve_path(path)
    try:
        if os.path.isdir(p): shutil.rmtree(p); return f"Deleted folder: {p}"
        elif os.path.isfile(p): os.remove(p); return f"Deleted: {p}"
        else: return f"Not found: {p}"
    except Exception as e: return f"Failed: {e}"

def file_move(arg: str) -> str:
    import shutil
    parts = arg.split("|||", 1)
    if len(parts) < 2: return "Usage: move <file> to <destination>"
    src, dst = resolve_path(parts[0].strip()), resolve_path(parts[1].strip())
    try: shutil.move(src, dst); return f"Moved {os.path.basename(src)} -> {dst}"
    except Exception as e: return f"Failed: {e}"

def file_copy(arg: str) -> str:
    import shutil
    parts = arg.split("|||", 1)
    if len(parts) < 2: return "Usage: copy <file> to <destination>"
    src, dst = resolve_path(parts[0].strip()), resolve_path(parts[1].strip())
    try:
        if os.path.isdir(src): shutil.copytree(src, dst); return f"Copied folder to {dst}"
        else: shutil.copy2(src, dst); return f"Copied {os.path.basename(src)} -> {dst}"
    except Exception as e: return f"Failed: {e}"

def file_rename(arg: str) -> str:
    parts = arg.split("|||", 1)
    if len(parts) < 2: return "Usage: rename <file> to <new name>"
    src = resolve_path(parts[0].strip())
    new_name = os.path.join(os.path.dirname(src), parts[1].strip())
    try: os.rename(src, new_name); return f"Renamed to {parts[1].strip()}"
    except Exception as e: return f"Failed: {e}"

def file_read(path: str) -> str:
    p = resolve_path(path)
    try:
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            content = f.read(8000)
        return f"📄 {os.path.basename(p)}:\n\n{content}" + ("\n... (truncated)" if len(content) == 8000 else "")
    except Exception as e: return f"Failed to read: {e}"

def find_files(query: str, roots: list) -> list:
    terms = [w.lower() for w in query.split() if len(w) > 1]
    hits = []
    for root in roots:
        if not os.path.isdir(root): continue
        for dp, _dirs, files in os.walk(root):
            for fname in files:
                if all(t in fname.lower() for t in terms):
                    full = os.path.join(dp, fname)
                    if is_path_allowed(full, roots):
                        hits.append(full)
                        if len(hits) >= 20: return hits
    return hits

# ── Desktop control ───────────────────────────────────────────────────────────

def desktop_organize() -> str:
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    if not os.path.isdir(desktop): return "Desktop folder not found."
    categories = {
        "Images": [".jpg",".jpeg",".png",".gif",".bmp",".webp",".svg",".ico"],
        "Documents": [".pdf",".doc",".docx",".txt",".odt",".rtf",".xls",".xlsx",".ppt",".pptx"],
        "Videos": [".mp4",".mkv",".avi",".mov",".wmv",".flv"],
        "Audio": [".mp3",".wav",".flac",".aac",".ogg"],
        "Archives": [".zip",".rar",".7z",".tar",".gz"],
        "Code": [".py",".js",".ts",".html",".css",".json",".xml",".java",".cpp",".c",".cs"],
        "Executables": [".exe",".msi",".bat",".ps1"],
    }
    moved = 0
    for item in os.listdir(desktop):
        src = os.path.join(desktop, item)
        if not os.path.isfile(src): continue
        ext = os.path.splitext(item)[1].lower()
        for cat, exts in categories.items():
            if ext in exts:
                dst_folder = os.path.join(desktop, cat)
                os.makedirs(dst_folder, exist_ok=True)
                try:
                    import shutil; shutil.move(src, os.path.join(dst_folder, item))
                    moved += 1
                except Exception: pass
                break
    return f"Desktop organized. Moved {moved} files into category folders."

def set_wallpaper(path: str) -> str:
    path = resolve_path(path)
    if not os.path.isfile(path): return f"File not found: {path}"
    try:
        import ctypes
        ctypes.windll.user32.SystemParametersInfoW(20, 0, path, 3)
        return f"Wallpaper set to {os.path.basename(path)}"
    except Exception as e: return f"Failed: {e}"

# ── Reminders ─────────────────────────────────────────────────────────────────

def set_reminder(arg: str) -> str:
    """Parse 'at HH:MM message' or 'in Xm message' and schedule a Windows notification."""
    try:
        # Try "in X minutes/seconds message"
        m = re.match(r"(?i)^in (\d+)\s*(m|min|minute|minutes|s|sec|second|seconds|h|hour|hours)\s+(.+)$", arg)
        if m:
            n, unit, msg = int(m.group(1)), m.group(2).lower(), m.group(3)
            secs = n * (3600 if unit.startswith("h") else 60 if unit.startswith("m") else 1)
            _schedule_notification(secs, msg)
            return f"Reminder set for {n} {'hour(s)' if unit.startswith('h') else 'minute(s)' if unit.startswith('m') else 'second(s)'}: {msg}"

        # Try "at HH:MM message"
        m = re.match(r"(?i)^(?:at )?(\d{1,2}):(\d{2})(?:\s*(?:am|pm))?\s+(.+)$", arg)
        if m:
            import datetime
            h, mn, msg = int(m.group(1)), int(m.group(2)), m.group(3)
            now = datetime.datetime.now()
            target = now.replace(hour=h, minute=mn, second=0)
            if target <= now: target = target + datetime.timedelta(days=1)
            secs = int((target - now).total_seconds())
            _schedule_notification(secs, msg)
            return f"Reminder set for {target.strftime('%H:%M')}: {msg}"

        return f"Could not parse reminder: '{arg}'. Try: 'remind me in 30 minutes check the oven'"
    except Exception as e:
        return f"Reminder failed: {e}"


def _schedule_notification(delay_seconds: int, message: str):
    """Background thread to show a Windows 10 toast notification after delay."""
    import threading
    def _show():
        time.sleep(delay_seconds)
        try:
            from win10toast import ToastNotifier
            ToastNotifier().show_toast("Jarvis Reminder", message, duration=10, threaded=True)
        except ImportError:
            # Fallback: PowerShell notification
            ps = f'Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.MessageBox]::Show("{message}", "Jarvis Reminder")'
            subprocess.Popen(["powershell", "-Command", ps])
    threading.Thread(target=_show, daemon=True).start()

# ── YouTube ───────────────────────────────────────────────────────────────────

def youtube_play(query: str) -> str:
    url = f"https://www.youtube.com/results?search_query={query.replace(' ', '+')}"
    subprocess.Popen(f'start "" "{url}"', shell=True)
    return f"Opening YouTube search for: {query}"

def youtube_trending() -> str:
    subprocess.Popen('start "" "https://www.youtube.com/feed/trending"', shell=True)
    return "Opening YouTube trending."

# ── Code ──────────────────────────────────────────────────────────────────────

def code_write(description: str) -> str:
    """Write a simple Python script matching the description and save to Desktop."""
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    # Use the NVIDIA API to generate the code
    try:
        cfg = load_config()
        token_api = cfg.get("nvidia_api_key", "")
        if not token_api:
            return "NVIDIA_API_KEY not set in config. Cannot generate code."
        import requests as req
        resp = req.post(
            "https://integrate.api.nvidia.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {token_api}", "Content-Type": "application/json"},
            json={
                "model": "meta/llama-3.1-70b-instruct",
                "messages": [{"role": "user", "content":
                    f"Write a clean Python script that: {description}\n"
                    "Return ONLY the Python code, no explanation, no markdown fences."}],
                "max_tokens": 1024, "temperature": 0.2
            }, timeout=30
        )
        code = resp.json()["choices"][0]["message"]["content"].strip()
        # Strip markdown fences if model added them anyway
        if code.startswith("```"):
            code = "\n".join(code.split("\n")[1:])
            if code.endswith("```"): code = code[:-3]
        name = re.sub(r"[^a-z0-9_]", "_", description[:30].lower()).strip("_") + ".py"
        path = os.path.join(desktop, name)
        with open(path, "w", encoding="utf-8") as f: f.write(code.strip())
        return f"Code written to Desktop/{name}\n\nPreview:\n{code[:300]}{'...' if len(code)>300 else ''}"
    except Exception as e:
        return f"Code generation failed: {e}"

def code_run(path: str) -> str:
    p = resolve_path(path)
    if not os.path.isfile(p): return f"File not found: {p}"
    try:
        r = subprocess.run(["python", p], capture_output=True, text=True, timeout=30)
        out = (r.stdout + r.stderr).strip()[:2000]
        return f"Output:\n{out}" if out else "Ran successfully (no output)."
    except subprocess.TimeoutExpired: return "Script timed out (30s)."
    except Exception as e: return f"Run failed: {e}"

# ── App / process control ─────────────────────────────────────────────────────

def open_app(name: str) -> str:
    name = name.strip()
    if name.startswith("ms-"):
        try: os.startfile(name); return f"Opening {name}."
        except Exception as e: return f"Could not open: {e}"
    if name.startswith("shell:"):
        try: os.startfile(name); return "Opening folder."
        except Exception as e: return f"Could not open folder: {e}"
    if os.path.isdir(name):
        try: subprocess.Popen(["explorer.exe", name]); return f"Opening: {name}"
        except Exception as e: return f"Could not open: {e}"
    try: subprocess.Popen(f'start "" "{name}"', shell=True); return f"Opening {name}."
    except Exception: pass
    try: os.startfile(name); return f"Opening {name}."
    except Exception as e: return f"Could not open '{name}': {e}"

def close_app(name: str) -> str:
    exe = name if name.endswith(".exe") else name + ".exe"
    r = subprocess.run(["taskkill","/IM",exe,"/F"], capture_output=True, text=True, timeout=10)
    if r.returncode == 0: return f"Closed {name}."
    r2 = subprocess.run(["taskkill","/IM",name,"/F"], capture_output=True, text=True, timeout=10)
    if r2.returncode == 0: return f"Closed {name}."
    return f"Could not close '{name}'. Is it running?"

# ── Keyboard / Mouse ──────────────────────────────────────────────────────────

KEY_MAP = {
    "win": "win", "windows": "win", "ctrl": "ctrl", "control": "ctrl",
    "alt": "alt", "shift": "shift", "enter": "enter", "return": "enter",
    "tab": "tab", "esc": "escape", "escape": "escape", "backspace": "backspace",
    "delete": "delete", "del": "delete", "space": "space",
    "left": "left", "right": "right", "up": "up", "down": "down",
    "home": "home", "end": "end", "pageup": "pageup", "pagedown": "pagedown",
    "printscreen": "printscreen", "prtsc": "printscreen",
    "volumeup": "volumeup", "volumedown": "volumedown", "volumemute": "volumemute",
    "playpause": "playpause",
    **{f"f{i}": f"f{i}" for i in range(1, 13)},
}

def do_hotkey(keys_str: str) -> str:
    import pyautogui
    parts = re.split(r"[\s+]+", keys_str.strip())
    mapped = [KEY_MAP.get(p.lower(), p.lower()) for p in parts if p]
    if not mapped: return "No keys specified."
    pyautogui.hotkey(*mapped)
    return f"Pressed: {' + '.join(mapped)}"

def type_text(text: str) -> str:
    import pyautogui, time
    time.sleep(0.3)
    pyautogui.typewrite(text, interval=0.04)
    return f"Typed: {text[:50]}{'...' if len(text)>50 else ''}"

# ── WhatsApp / message ────────────────────────────────────────────────────────

def send_message_whatsapp(arg: str) -> str:
    parts = arg.split("|||")
    if len(parts) < 3: return "Format: send <contact> on whatsapp: <message>"
    contact, message, platform = parts[0], parts[1], parts[2].lower()
    if "whatsapp" in platform:
        url = f"https://web.whatsapp.com/send?phone=&text={message.replace(' ', '%20')}"
        subprocess.Popen(f'start "" "{url}"', shell=True)
        return f"Opened WhatsApp Web to send: '{message}'. Find {contact} manually."
    return f"Platform '{platform}' not supported via PC agent."

# ── PC power ──────────────────────────────────────────────────────────────────

def pc_shutdown() -> str:
    subprocess.Popen(["shutdown", "/s", "/t", "30"])
    return "PC will shut down in 30 seconds. To cancel: run 'shutdown /a' in terminal."

def pc_restart() -> str:
    subprocess.Popen(["shutdown", "/r", "/t", "30"])
    return "PC will restart in 30 seconds. To cancel: run 'shutdown /a'"

def pc_sleep() -> str:
    subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
    return "Putting PC to sleep."

# ── Main handler ──────────────────────────────────────────────────────────────

HELP_TEXT = (
    "JarvisOS PC Agent Commands:\n"
    "SYSTEM: cpu ram disk gpu battery network sysinfo running-apps\n"
    "FILES: list-desktop, send-me-X, find-X, create-file-X, delete-file-X\n"
    "       move-X-to-Y, copy-X-to-Y, rename-X-to-Y, read-X, organize-desktop\n"
    "OPEN: open chrome/steam/downloads/any-app\n"
    "CLOSE: close chrome/notepad\n"
    "KEYS: press win d, lock pc, minimize all, mute, type Hello\n"
    "REMIND: remind me in 30 minutes check oven / remind me at 14:30 call prof\n"
    "YOUTUBE: play lofi on youtube / youtube trending\n"
    "BROWSER: browse to github.com / search for tutorials / click Subscribe\n"
    "         scroll down / get page text / browser screenshot / close browser\n"
    "STEAM: open steam / play CS2 on steam / steam status\n"
    "EPIC: open epic / play Fortnite on epic\n"
    "WHATSAPP: send John on whatsapp: Hey running late\n"
    "CODE: write a script that parses CSV / run Desktop/script.py\n"
    "POWER: shutdown / restart / sleep (these ask for confirmation)\n"
    "WATCH: watch my screen / stop watching / what am i doing\n"
    "AUDIT: audit log (see confirmed actions)"
)

def handle(token: str, chat_id, text: str, cfg: dict) -> None:
    intent, arg = parse(text)
    roots = cfg.get("search_roots", [])
    chat_id = str(chat_id)
    low = text.strip().lower()

    # ── Authority controls ────────────────────────────────────────────────────
    if low in ("pause", "emergency pause", "stop everything", "halt"):
        send(token, chat_id, authority.pause()); return
    if low in ("resume", "unpause", "continue"):
        send(token, chat_id, authority.resume()); return
    m_auto = None
    if low.startswith("auto approve ") or low.startswith("auto-approve "):
        intent_name = low.split(" ", 2)[-1].strip().replace(" ", "_")
        send(token, chat_id, authority.enable_auto(intent_name)); return
    if low.startswith("revoke "):
        intent_name = low.split(" ", 1)[-1].strip().replace(" ", "_")
        send(token, chat_id, authority.revoke_auto(intent_name)); return

    # ── Authority gating ──────────────────────────────────────────────────────
    # If a confirmation is pending for this chat, interpret yes/no first.
    if authority.has_pending(chat_id):
        decision = authority.is_confirmation(text)
        if decision:
            resolved = authority.resolve(chat_id, decision)
            if not resolved or resolved.get("cancelled"):
                send(token, chat_id, "Cancelled.")
                return
            if resolved.get("expired"):
                send(token, chat_id, "That confirmation expired. Send the command again.")
                return
            # run the confirmed action by overriding intent/arg
            intent, arg = resolved["intent"], resolved["arg"]
            if resolved.get("suggest_auto"):
                send(token, chat_id, f"You've approved '{intent}' a few times. Say 'auto approve {intent}' to stop being asked.")
        else:
            send(token, chat_id, "You have a pending action. Reply 'yes' to confirm or 'no' to cancel.")
            return
    # Stage gated intents for confirmation instead of running immediately.
    elif authority.needs_confirm(intent):
        if authority.is_paused():
            send(token, chat_id, "I'm paused. Say 'resume' to allow actions again."); return
        if authority.is_auto(intent):
            pass  # auto-approved: fall through and run
        else:
            send(token, chat_id, authority.stage(chat_id, intent, arg))
            return

    # Audit log command
    if text.strip().lower() in ("audit", "audit log", "what did you do"):
        send(token, chat_id, authority.audit_log())
        return

    if intent == "help":
        send(token, chat_id, HELP_TEXT)
    elif intent == "screenshot":
        shot = take_screenshot()
        if shot: send_photo(token, chat_id, shot)
        else: send(token, chat_id, "Screenshot failed.")
    elif intent == "awareness_start":
        secs = int(arg) if arg.isdigit() else 60
        send(token, chat_id, awareness.start(token, chat_id, cfg.get("nvidia_api_key",""), secs))
    elif intent == "awareness_stop":
        send(token, chat_id, awareness.stop())
    elif intent == "awareness_status":
        send(token, chat_id, awareness.status())
    elif intent == "awareness_now":
        send(token, chat_id, "Looking at your screen...")
        send(token, chat_id, awareness.analyze_now(cfg.get("nvidia_api_key","")))
    elif intent == "awareness_activity":
        send(token, chat_id, awareness.recent_activity())
    elif intent == "screen_analyze":
        shot = screen_analyze()
        if shot:
            send(token, chat_id, "Screenshot taken. Send it to Jarvis HUD for analysis (vision tool).")
            send_photo(token, chat_id, shot)
        else: send(token, chat_id, "Screen capture failed.")
    elif intent == "cpu":        send(token, chat_id, cpu_info())
    elif intent == "ram":        send(token, chat_id, ram_info())
    elif intent == "disk":       send(token, chat_id, disk_info())
    elif intent == "disk_full":  send(token, chat_id, disk_full_info())
    elif intent == "gpu":        send(token, chat_id, gpu_info())
    elif intent == "battery":    send(token, chat_id, battery_info())
    elif intent == "network":    send(token, chat_id, network_info())
    elif intent == "list_procs": send(token, chat_id, list_procs())
    elif intent == "sysinfo":    send(token, chat_id, sysinfo())
    elif intent == "open_app":   send(token, chat_id, open_app(arg))
    elif intent == "close_app":  send(token, chat_id, close_app(arg))
    elif intent == "hotkey":     send(token, chat_id, do_hotkey(arg))
    elif intent == "type_text":  send(token, chat_id, type_text(arg))
    elif intent == "file_list":  send(token, chat_id, file_list(arg))
    elif intent == "file_create": send(token, chat_id, file_create(arg))
    elif intent == "file_mkdir": send(token, chat_id, file_mkdir(arg))
    elif intent == "file_delete": send(token, chat_id, file_delete(arg))
    elif intent == "file_move":  send(token, chat_id, file_move(arg))
    elif intent == "file_copy":  send(token, chat_id, file_copy(arg))
    elif intent == "file_rename": send(token, chat_id, file_rename(arg))
    elif intent == "file_read":  send(token, chat_id, file_read(arg))
    elif intent == "desktop_organize": send(token, chat_id, desktop_organize())
    elif intent == "desktop_wallpaper": send(token, chat_id, set_wallpaper(arg))
    elif intent == "reminder":   send(token, chat_id, set_reminder(arg))
    elif intent == "youtube_play": send(token, chat_id, youtube_play(arg))
    elif intent == "youtube_trending": send(token, chat_id, youtube_trending())
    elif intent == "code_write": send(token, chat_id, code_write(arg))
    elif intent == "code_run":   send(token, chat_id, code_run(arg))
    elif intent == "send_message": send(token, chat_id, send_message_whatsapp(arg))
    elif intent == "pc_shutdown": send(token, chat_id, pc_shutdown())
    elif intent == "pc_restart": send(token, chat_id, pc_restart())
    elif intent == "pc_sleep":   send(token, chat_id, pc_sleep())
    elif intent in ("file_send", ):
        hits = find_files(arg, roots)
        if not hits: send(token, chat_id, f"No files matching '{arg}'.")
        else:
            if len(hits) > 1:
                names = "\n".join(os.path.basename(h) for h in hits[:10])
                send(token, chat_id, f"Found {len(hits)}. Sending first: {os.path.basename(hits[0])}\n\nOthers:\n{names}")
            else:
                send(token, chat_id, f"Sending: {os.path.basename(hits[0])}")
            send_doc(token, chat_id, hits[0])
    elif intent == "file_search":
        hits = find_files(arg, roots)
        if not hits: send(token, chat_id, f"No files matching '{arg}'.")
        else:
            names = "\n".join(os.path.relpath(h, roots[0]) if roots else h for h in hits[:15])
            send(token, chat_id, f"Found {len(hits)}:\n{names}")
    # ── Browser ──────────────────────────────────────────────────────────────
    elif intent == "browser_go":
        result = bc.run("go_to", url=arg)
        send(token, chat_id, result)
    elif intent == "browser_search":
        result = bc.run("search", query=arg)
        send(token, chat_id, result)
    elif intent == "browser_click":
        result = bc.run("click", text=arg)
        send(token, chat_id, result)
    elif intent == "browser_type":
        result = bc.run("type", text=arg)
        send(token, chat_id, result)
    elif intent == "browser_scroll":
        result = bc.run("scroll", direction=arg)
        send(token, chat_id, result)
    elif intent == "browser_text":
        result = bc.run("get_text")
        send(token, chat_id, result[:3000])
    elif intent == "browser_title":
        result = bc.run("title")
        send(token, chat_id, result)
    elif intent == "browser_back":
        result = bc.run("back")
        send(token, chat_id, result)
    elif intent == "browser_forward":
        result = bc.run("forward")
        send(token, chat_id, result)
    elif intent == "browser_refresh":
        result = bc.run("refresh")
        send(token, chat_id, result)
    elif intent == "browser_close":
        result = bc.run("close")
        send(token, chat_id, result)
    elif intent == "browser_screenshot":
        result = bc.run("screenshot")
        if result.startswith("__SCREENSHOT__"):
            send_photo(token, chat_id, result[14:])
        else:
            send(token, chat_id, result)
    # ── Steam / Epic ──────────────────────────────────────────────────────────
    elif intent == "steam_game":
        send(token, chat_id, sc.launch_steam_game(arg))
    elif intent == "steam_open":
        send(token, chat_id, sc.open_steam())
    elif intent == "steam_status":
        send(token, chat_id, sc.steam_status())
    elif intent == "steam_update":
        send(token, chat_id, "Starting update...")
        send(token, chat_id, scmd.update_game(arg, cfg))
    elif intent == "steam_install":
        send(token, chat_id, "Starting install...")
        send(token, chat_id, scmd.install_game(arg, cfg))
    elif intent == "steam_validate":
        send(token, chat_id, scmd.validate_game(arg, cfg))
    elif intent == "epic_open":
        send(token, chat_id, sc.open_epic())
    elif intent == "epic_game":
        send(token, chat_id, sc.launch_epic_game(arg))
    # ── WhatsApp ──────────────────────────────────────────────────────────────
    elif intent == "send_message":
        parts = arg.split("|||")
        if len(parts) >= 2:
            contact, message = parts[0], parts[1]
            send(token, chat_id, wc.send_whatsapp_message(contact, message))
        else:
            send(token, chat_id, "Format: send <contact> on whatsapp: <message>")
    else:
        send(token, chat_id, f"Unknown command. Send 'help' for all commands.\n\nYou said: {text[:100]}")


def _heartbeat_loop(cfg):
    """Register this machine with the backend every 60s (sidecar model)."""
    import socket, threading, time as _t
    backend = cfg.get("backend_url", "http://localhost:8000")
    machine = cfg.get("machine_name") or socket.gethostname()
    chat_ids = cfg.get("allowed_chat_ids", [])
    caps = ["files", "apps", "browser", "screenshot", "steam", "whatsapp", "awareness"]
    def loop():
        while True:
            try:
                requests.post(f"{backend}/sidecar/heartbeat",
                              json={"machine": machine, "capabilities": caps,
                                    "chat_id": chat_ids[0] if chat_ids else None},
                              timeout=10)
            except Exception:
                pass
            _t.sleep(60)
    threading.Thread(target=loop, daemon=True).start()
    print(f"[pc-agent] heartbeat -> {backend} as '{machine}'")


def main():
    print("[pc-agent] starting...")
    try:
        _heartbeat_loop(load_config())
    except Exception as e:
        print(f"[pc-agent] heartbeat init failed: {e}")
    offset = 0
    while True:
        try:
            cfg   = load_config()
            token = cfg.get("bot_token", "")
            wl    = cfg.get("allowed_chat_ids", [])
            if not token:
                print("[pc-agent] no bot_token in config; waiting 10s...")
                time.sleep(10); continue
            r = requests.get(api(token, "getUpdates"),
                             params={"offset": offset, "timeout": 50}, timeout=60)
            for upd in r.json().get("result", []):
                offset = upd["update_id"] + 1
                msg    = upd.get("message") or {}
                chat_id = str((msg.get("chat") or {}).get("id", ""))
                text    = (msg.get("text") or "").strip()
                if not text: continue
                if not is_authorized(chat_id, wl):
                    print(f"[pc-agent] rejected: {chat_id}")
                    send(token, chat_id, "Not authorised.")
                    continue
                print(f"[pc-agent] {chat_id}: {text}")
                handle(token, chat_id, text, cfg)
        except Exception as e:
            print("[pc-agent] loop error:", e)
            time.sleep(5)


if __name__ == "__main__":
    main()

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from commands import parse


def test_original_examples():
    assert parse("Send me Digital Electronics notes")[0] == "file_send"
    assert parse("Send screenshot")[0] == "screenshot"
    assert parse("What's my CPU usage?")[0] == "cpu"


def test_open_close():
    assert parse("open chrome") == ("open_app", "chrome")
    assert parse("open Spotify") == ("open_app", "spotify")
    assert parse("close chrome")[0] == "close_app"
    assert parse("kill notepad")[0] == "close_app"


def test_desktop_shortcuts():
    assert parse("lock pc")[1] == "win l"
    assert parse("minimize all")[1] == "win m"
    assert parse("mute")[0] == "hotkey"


def test_type_and_hotkey():
    assert parse("type Hello world") == ("type_text", "Hello world")
    assert parse("press ctrl c")[0] == "hotkey"


def test_file_ops():
    assert parse("find UAV report")[0] == "file_search"
    assert parse("send me thesis")[0] == "file_send"
    assert parse("list desktop")[0] == "file_list"
    assert parse("delete file notes.txt")[0] == "file_delete"
    assert parse("organize desktop")[0] == "desktop_organize"


def test_new_features():
    assert parse("remind me in 30 minutes check oven")[0] == "reminder"
    assert parse("play lofi music on youtube")[0] == "youtube_play"
    assert parse("youtube trending")[0] == "youtube_trending"
    assert parse("shutdown")[0] == "pc_shutdown"
    assert parse("restart pc")[0] == "pc_restart"
    assert parse("sleep")[0] == "pc_sleep"
    assert parse("write a script that downloads images")[0] == "code_write"


def test_system_stats():
    for t in ["ram", "disk", "gpu", "battery", "running apps", "sysinfo"]:
        assert parse(t)[0] != "unknown", f"failed: {t}"


def test_unknown_safe():
    assert parse("rm -rf /")[0] == "unknown"

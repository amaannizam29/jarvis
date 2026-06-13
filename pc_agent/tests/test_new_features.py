import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from commands import parse
import authority


def test_browser_commands():
    assert parse("browse to github.com")[0] == "browser_go"
    assert parse("search for python")[0] == "browser_search"
    assert parse("click Subscribe")[0] == "browser_click"
    assert parse("scroll down") == ("browser_scroll", "down")
    assert parse("close browser")[0] == "browser_close"


def test_steam_commands():
    assert parse("play CS2 on steam")[0] == "steam_game"
    assert parse("open steam")[0] == "steam_open"
    assert parse("update CS2")[0] == "steam_update"
    assert parse("validate Rust on steam")[0] == "steam_validate"
    assert parse("play Fortnite on epic")[0] == "epic_game"


def test_youtube_not_shadowed_by_steam():
    assert parse("play lofi music on youtube")[0] == "youtube_play"
    assert parse("play relaxing jazz")[0] == "youtube_play"


def test_awareness_commands():
    assert parse("watch my screen")[0] == "awareness_start"
    assert parse("watch my screen 30")[0] == "awareness_start"
    assert parse("stop watching")[0] == "awareness_stop"
    assert parse("what am i doing")[0] == "awareness_now"


def test_authority_gating():
    assert authority.needs_confirm("file_delete") is True
    assert authority.needs_confirm("pc_shutdown") is True
    assert authority.needs_confirm("cpu") is False
    authority.stage("t1", "file_delete", "x.txt")
    assert authority.has_pending("t1") is True
    assert authority.is_confirmation("yes") == "yes"
    assert authority.is_confirmation("no") == "no"
    assert authority.is_confirmation("foo") is None
    res = authority.resolve("t1", "yes")
    assert res["intent"] == "file_delete"
    assert authority.has_pending("t1") is False


def test_authority_cancel():
    authority.stage("t2", "pc_restart", "")
    res = authority.resolve("t2", "no")
    assert res.get("cancelled") is True


def test_existing_still_work():
    assert parse("cpu")[0] == "cpu"
    assert parse("screenshot")[0] == "screenshot"
    assert parse("open chrome")[0] == "open_app"
    assert parse("list desktop")[0] == "file_list"


def test_authority_pause_resume():
    assert authority.is_paused() is False
    authority.pause()
    assert authority.is_paused() is True
    authority.resume()
    assert authority.is_paused() is False


def test_authority_auto_approve():
    authority.revoke_auto("file_delete")
    assert authority.is_auto("file_delete") is False
    authority.enable_auto("file_delete")
    assert authority.is_auto("file_delete") is True
    authority.revoke_auto("file_delete")
    assert authority.is_auto("file_delete") is False


def test_awareness_activity_command():
    assert parse("my activity")[0] == "awareness_activity"
    assert parse("what have i been doing")[0] == "awareness_activity"


def test_pause_does_not_break_normal():
    # normal commands still parse while not paused
    assert parse("cpu")[0] == "cpu"

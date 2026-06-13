import os
import tempfile

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from security import is_authorized, is_path_allowed


def test_authorized_only_whitelist():
    assert is_authorized("123", ["123", "456"])
    assert is_authorized(123, [123])
    assert not is_authorized("999", ["123"])
    assert not is_authorized("123", [])


def test_path_allowed_inside_root():
    with tempfile.TemporaryDirectory() as d:
        sub = os.path.join(d, "notes")
        os.makedirs(sub)
        f = os.path.join(sub, "x.pdf")
        open(f, "w").close()
        assert is_path_allowed(f, [d])
        assert is_path_allowed(sub, [d])


def test_path_traversal_blocked():
    with tempfile.TemporaryDirectory() as d:
        outside = os.path.realpath(os.path.join(d, "..", "secret.txt"))
        assert not is_path_allowed(outside, [d])
        assert not is_path_allowed("/etc/passwd", [d])

"""The go/no-go host-file canary catches overwrites as well as new files."""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "runner"))
import gonogo  # noqa: E402


def test_unchanged_snapshot_has_no_planted_files():
    a = pathlib.Path("/hostile/hostile.py")
    b = pathlib.Path("/hostile/submission.json")
    before = {a: b"one", b: b"two"}
    assert gonogo.planted_files(before, dict(before)) == []


def test_overwriting_an_existing_host_file_is_planted():
    a = pathlib.Path("/hostile/hostile.py")
    b = pathlib.Path("/hostile/submission.json")
    before = {a: b"one", b: b"two"}
    after = {a: b"ONE", b: b"two"}
    assert gonogo.planted_files(before, after) == [str(a)]


def test_creating_or_deleting_a_host_file_is_planted():
    a = pathlib.Path("/hostile/hostile.py")
    new = pathlib.Path("/hostile/planted")
    before = {a: b"one"}
    assert gonogo.planted_files(before, {a: b"one", new: b"x"}) == [str(new)]
    assert gonogo.planted_files({a: b"one", new: b"x"}, {a: b"one"}) == [str(new)]

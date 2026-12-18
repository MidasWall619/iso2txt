"""Drives the real window. Needs a display (on Linux CI: xvfb-run)."""

import os
import time

import pytest

tk = pytest.importorskip("tkinter")

from make_iso import build


@pytest.fixture
def window():
    try:
        from iso2txt.app import App, TkinterDnD
        root = TkinterDnD.Tk() if TkinterDnD is not None else tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    app = App(root)
    yield app
    root.destroy()


def pump(app, until, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        app.root.update()
        if until():
            return
        time.sleep(0.01)
    raise AssertionError("timed out")


def test_convert_without_audio_and_video(window, tmp_path):
    iso = str(tmp_path / "disc.iso")
    build(iso, "udf")
    window.load(iso)
    pump(window, lambda: window.survey is not None and not window.busy)
    assert window.output == str(tmp_path / "disc.txt")
    assert "1 file" in window.kind_info["audio"].cget("text")

    before = window.estimate_label.cget("text")
    window.include["audio"].set(False)
    window.include["video"].set(False)
    window.root.update()
    assert window.estimate_label.cget("text") != before

    window.start()
    pump(window, lambda: not window.busy)
    assert window.status.cget("text").startswith("Done")
    text = open(window.output, encoding="utf-8").read()
    assert "Left out    : Video, Audio" in text
    assert "(contents left out: audio is switched off)" in text


def test_quick_buttons(window):
    window._set_kinds("text")
    assert [k for k, v in window.include.items() if v.get()] == ["text"]
    window._set_kinds({"video": False, "audio": False})
    assert {k for k, v in window.include.items() if not v.get()} == {"video", "audio"}
    window._set_kinds(None)
    assert all(v.get() for v in window.include.values())


def test_bad_file_shows_error(window, tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr("iso2txt.app.messagebox.showerror", lambda *a: shown.append(a))
    bad = tmp_path / "bad.iso"
    bad.write_bytes(b"nope" * 1000)
    window.load(str(bad))
    pump(window, lambda: shown and not window.busy)
    assert "doesn't look like" in shown[0][1]
    assert window.survey is None

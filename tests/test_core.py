import re

import pytest

from iso2txt.core import ALL_KINDS, Survey, convert, Cancelled, NotAnIso
from make_iso import SAMPLE, build


@pytest.fixture(params=["udf", "joliet", "plain"])
def disc(request, tmp_path):
    path = str(tmp_path / ("%s.iso" % request.param))
    build(path, request.param)
    return path


def section(text, name):
    """The body of one FILE: section, matched case-insensitively."""
    m = re.search(r"FILE: (?i:%s)\n(.*?)(?=\n={78}\n)" % re.escape(name), text, re.S)
    assert m, name
    return m.group(1)


def bits_back(body):
    lines = [l for l in body.splitlines() if re.match(r"^[0-9a-f]{10}  ", l)]
    return bytes(int(b, 2) for l in lines for b in l[12:].split())


def test_kinds_are_detected(disc):
    s = Survey(disc)
    kinds = {p.lower().split(";")[0].rstrip("."): k for p, _, k, _, _ in s.files}
    assert kinds["/readme.txt"] == "text"
    assert kinds["/code/main.c"] == "text"
    assert kinds["/media/tone.wav"] == "audio"
    assert kinds["/media/clip.mp4"] == "video"
    assert kinds["/media/logo.png"] == "image"
    assert kinds["/bin/tool.exe"] == "program"
    assert kinds["/bin/data.zip"] == "other"


def test_everything_round_trips(disc, tmp_path):
    out = str(tmp_path / "out.txt")
    convert(Survey(disc), out)
    text = open(out, encoding="utf-8").read()
    assert "#include <stdio.h>\nint main(){puts(\"hi\");}\n" in section(text, "/code/main.c")
    assert "Read me\nsecond line" in section(text, "/README.TXT")
    for rel in ("media/tone.wav", "media/clip.mp4", "media/logo.png", "bin/tool.exe"):
        assert bits_back(section(text, "/" + rel)) == SAMPLE[rel], rel


def test_leaving_out_audio_and_video(disc, tmp_path):
    out = str(tmp_path / "out.txt")
    convert(Survey(disc), out, include=ALL_KINDS - {"audio", "video"})
    text = open(out, encoding="utf-8").read()
    assert "Left out    : Video, Audio" in text
    for rel in ("media/tone.wav", "media/clip.mp4"):
        body = section(text, "/" + rel)
        assert "contents left out" in body
        assert bits_back(body) == b""
    assert bits_back(section(text, "/media/logo.png")) == SAMPLE["media/logo.png"]
    assert "tone.wav" in text.split("DIRECTORY TREE")[1].split("FILE:")[0].lower()


def test_hex_and_limit(disc, tmp_path):
    out = str(tmp_path / "out.txt")
    convert(Survey(disc), out, style="hex", limit=16)
    body = section(open(out, encoding="utf-8").read(), "/media/tone.wav")
    assert "0000000000  52 49 46 46" in body
    assert "more bytes not shown" in body


def test_estimate_shrinks_when_leaving_things_out(disc):
    s = Survey(disc)
    assert s.estimate(include={"text"}) < s.estimate(include=ALL_KINDS)
    assert s.estimate(style="hex") < s.estimate(style="binary")


def test_cancel_deletes_partial_output(disc, tmp_path):
    import threading
    out = tmp_path / "out.txt"
    stop = threading.Event()
    stop.set()
    with pytest.raises(Cancelled):
        convert(Survey(disc), str(out), cancel=stop)
    assert not out.exists()


def test_not_an_iso(tmp_path):
    bad = tmp_path / "bad.iso"
    bad.write_bytes(b"not a disc" * 100)
    with pytest.raises(NotAnIso):
        Survey(str(bad))

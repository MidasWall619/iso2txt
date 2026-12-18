"""Build small sample discs for the tests: python tests/make_iso.py out.iso [udf|joliet|plain]"""

import io
import math
import struct
import sys

import pycdlib


def wav(seconds=0.05, rate=8000):
    n = int(seconds * rate)
    samples = b"".join(struct.pack("<h", int(8000 * math.sin(i / 5))) for i in range(n))
    return (b"RIFF" + struct.pack("<I", 36 + len(samples)) + b"WAVEfmt "
            + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
            + b"data" + struct.pack("<I", len(samples)) + samples)


def mp4():
    return struct.pack(">I", 24) + b"ftypisom" + b"\x00" * 12 + bytes(range(256)) * 4


SAMPLE = {
    "README.TXT": b"Read me\r\nsecond line",
    "code/main.c": b'#include <stdio.h>\nint main(){puts("hi");}\n',
    "code/app.py": 'print("h\u00e9llo")\n'.encode("utf-8"),
    "media/tone.wav": wav(),
    "media/clip.mp4": mp4(),
    "media/logo.png": b"\x89PNG\r\n\x1a\n" + bytes(range(64)),
    "bin/tool.exe": b"MZ" + bytes(200),
    "bin/data.zip": b"PK\x03\x04" + bytes(100),
}


def iso_name(rel):
    stem, dot, ext = rel.upper().rpartition(".")
    base = (stem.replace(".", "_") + "." + ext) if dot else rel.upper() + "."
    return "/" + base + ";1"


def build(path, kind="udf", files=SAMPLE):
    iso = pycdlib.PyCdlib()
    extra = {"udf": {"udf": "2.60"}, "joliet": {"joliet": 3, "rock_ridge": "1.09"}, "plain": {}}[kind]
    iso.new(interchange_level=3, vol_ident="TESTDISC", **extra)
    dirs = sorted({rel.rsplit("/", 1)[0] for rel in files if "/" in rel})
    for d in dirs:
        args = {"iso_path": "/" + d.upper()}
        if kind == "udf":
            args["udf_path"] = "/" + d
        if kind == "joliet":
            args.update(joliet_path="/" + d, rr_name=d.rsplit("/", 1)[-1])
        iso.add_directory(**args)
    for rel, data in files.items():
        args = {"iso_path": iso_name(rel)}
        if kind == "udf":
            args["udf_path"] = "/" + rel
        if kind == "joliet":
            args.update(joliet_path="/" + rel, rr_name=rel.rsplit("/", 1)[-1])
        iso.add_fp(io.BytesIO(data), len(data), **args)
    iso.write(path)
    iso.close()


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "udf")

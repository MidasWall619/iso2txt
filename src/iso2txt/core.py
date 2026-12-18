"""
The conversion engine: reads an .iso disc image and writes one readable .txt.

    - text and source code     -> written out as plain text
    - video / audio / images   -> written out as binary (1s and 0s) or hex
    - programs, archives, data -> binary or hex too
Any kind can be left out; its files are still listed, with a note.
"""

import codecs
import os
import time

import pycdlib

CHUNK = 1024 * 1024          # read files 1 MB at a time, so huge ISOs are fine
SNIFF = 64 * 1024            # bytes looked at to decide what a file is
RULE = "=" * 78

# The kinds of file the app tells apart, in the order the window shows them.
KINDS = [
    ("text", "Text and source code"),
    ("video", "Video"),
    ("audio", "Audio"),
    ("image", "Images"),
    ("program", "Programs"),
    ("other", "Archives, documents and other data"),
]
ALL_KINDS = {k for k, _ in KINDS}


class Cancelled(Exception):
    pass


class NotAnIso(Exception):
    pass


# ----------------------------------------------------------------------------
# File type detection
# ----------------------------------------------------------------------------

CODE_EXT = {
    ".c", ".h", ".cpp", ".cc", ".cxx", ".hpp", ".hh", ".m", ".mm", ".cs", ".java",
    ".kt", ".swift", ".go", ".rs", ".py", ".pyw", ".rb", ".pl", ".pm", ".php",
    ".js", ".mjs", ".ts", ".tsx", ".jsx", ".lua", ".sh", ".bash", ".zsh", ".bat",
    ".cmd", ".ps1", ".vbs", ".asm", ".s", ".inc", ".pas", ".bas", ".f", ".f90",
    ".r", ".scala", ".sql", ".tcl", ".awk", ".mak", ".mk", ".cmake", ".gradle",
    ".txt", ".md", ".rst", ".nfo", ".diz", ".log", ".ini", ".cfg", ".conf",
    ".inf", ".xml", ".html", ".htm", ".css", ".json", ".yaml", ".yml", ".toml",
    ".csv", ".tsv", ".svg", ".plist", ".rtf", ".tex", ".srt", ".cue", ".m3u",
    ".reg", ".desktop", ".manifest", ".sfv", ".md5", ".sha1", ".sha256",
}

# (magic bytes at offset 0, label, kind)
MAGIC = [
    (b"\x1a\x45\xdf\xa3", "Matroska/WebM video", "video"),
    (b"\x00\x00\x01\xba", "MPEG program stream video (DVD VOB/MPG)", "video"),
    (b"\x00\x00\x01\xb3", "MPEG-1/2 video", "video"),
    (b"FLV",              "Flash video", "video"),
    (b"\x30\x26\xb2\x75", "Windows Media (ASF/WMV/WMA)", "video"),
    (b"ID3",              "MP3 audio", "audio"),
    (b"fLaC",             "FLAC audio", "audio"),
    (b"OggS",             "Ogg audio/video", "audio"),
    (b"MThd",             "MIDI", "audio"),
    (b"#!AMR",            "AMR audio", "audio"),
    (b"\x89PNG\r\n\x1a\n", "PNG image", "image"),
    (b"\xff\xd8\xff",     "JPEG image", "image"),
    (b"GIF87a",           "GIF image", "image"),
    (b"GIF89a",           "GIF image", "image"),
    (b"BM",               "BMP image", "image"),
    (b"II*\x00",          "TIFF image", "image"),
    (b"MM\x00*",          "TIFF image", "image"),
    (b"\x7fELF",          "Linux/Unix program (ELF)", "program"),
    (b"MZ",               "Windows program (EXE/DLL)", "program"),
    (b"\xcf\xfa\xed\xfe", "macOS program (Mach-O 64)", "program"),
    (b"\xce\xfa\xed\xfe", "macOS program (Mach-O 32)", "program"),
    (b"\xca\xfe\xba\xbe", "macOS universal program / Java class", "program"),
    (b"PK\x03\x04",       "ZIP archive (or JAR/APK/DOCX)", "other"),
    (b"Rar!",             "RAR archive", "other"),
    (b"7z\xbc\xaf\x27\x1c", "7-Zip archive", "other"),
    (b"\x1f\x8b",         "gzip archive", "other"),
    (b"BZh",              "bzip2 archive", "other"),
    (b"\xfd7zXZ\x00",     "xz archive", "other"),
    (b"MSCF",             "Windows cabinet (CAB)", "other"),
    (b"%PDF",             "PDF document", "other"),
    (b"\xd0\xcf\x11\xe0", "old Microsoft Office document", "other"),
]

MEDIA_EXT = {
    ".mp4": "video", ".m4v": "video", ".mov": "video", ".avi": "video",
    ".mkv": "video", ".webm": "video", ".vob": "video", ".mpg": "video",
    ".mpeg": "video", ".m2ts": "video", ".mts": "video", ".ts": "video",
    ".wmv": "video", ".flv": "video", ".3gp": "video", ".ifo": "video",
    ".bup": "video",
    ".wav": "audio", ".mp3": "audio", ".flac": "audio", ".ogg": "audio",
    ".aac": "audio", ".m4a": "audio", ".aif": "audio", ".aiff": "audio",
    ".wma": "audio", ".opus": "audio", ".mid": "audio", ".midi": "audio",
    ".cda": "audio", ".ac3": "audio", ".dts": "audio",
}


def looks_like_text(head):
    """Decide whether these bytes are human-readable text. Returns (bool, encoding)."""
    if not head:
        return True, "utf-8"
    if head.startswith(b"\xef\xbb\xbf"):
        return True, "utf-8-sig"
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):
        return True, "utf-16"
    if b"\x00" in head:
        return False, ""
    for trim in range(4):   # a UTF-8 character may be cut in half at the end
        try:
            head[: len(head) - trim].decode("utf-8")
            return True, "utf-8"
        except UnicodeDecodeError:
            continue
    printable = sum(1 for b in head if b in (9, 10, 13) or 32 <= b < 127 or b >= 160)
    if printable / len(head) > 0.95:
        return True, "cp1252"
    return False, ""


def sniff_type(name, head):
    """Return (kind, label, encoding). kind is one of the KINDS keys."""
    ext = os.path.splitext(name)[1].lower()

    if head[:4] == b"RIFF" and len(head) >= 12:
        sub = head[8:12]
        if sub == b"WAVE":
            return "audio", "WAV audio", ""
        if sub == b"AVI ":
            return "video", "AVI video", ""
        if sub == b"WEBP":
            return "image", "WebP image", ""
        return "other", "RIFF container", ""
    if head[:4] == b"FORM" and head[8:12] in (b"AIFF", b"AIFC"):
        return "audio", "AIFF audio", ""
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"M4A ", b"M4B ", b"M4P "):
            return "audio", "MPEG-4 audio (M4A)", ""
        if brand.startswith(b"qt"):
            return "video", "QuickTime video (MOV)", ""
        if brand in (b"heic", b"heix", b"mif1", b"avif"):
            return "image", "HEIF/AVIF image", ""
        return "video", "MPEG-4 video (MP4)", ""
    if len(head) >= 2 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0 \
            and ext in (".mp3", ".mp2", ".aac", ""):
        return "audio", "MPEG audio (MP3/AAC)", ""
    if len(head) >= 189 and head[0] == 0x47 and head[188] == 0x47:
        return "video", "MPEG transport stream video", ""

    for magic, label, kind in MAGIC:
        if head.startswith(magic):
            # "BM" and "MZ" are short; don't let them claim real text files
            if magic in (b"BM", b"MZ") and ext in CODE_EXT and looks_like_text(head)[0]:
                break
            return kind, label, ""

    is_text, enc = looks_like_text(head)
    if is_text:
        return "text", "text (%s)" % enc, enc

    if ext in MEDIA_EXT:
        kind = MEDIA_EXT[ext]
        return kind, "%s (%s)" % (kind, ext[1:].upper()), ""
    return "other", "binary data", ""


# ----------------------------------------------------------------------------
# Reading the ISO
# ----------------------------------------------------------------------------

class Disc:
    """Wraps pycdlib and uses the best file names the disc offers
    (UDF > Joliet > Rock Ridge > plain ISO 9660)."""

    def __init__(self, path):
        self.iso = pycdlib.PyCdlib()
        try:
            self.iso.open(path)
        except pycdlib.pycdlibexception.PyCdlibException as e:
            raise NotAnIso(str(e)) from None
        if self.iso.has_udf():
            self.kind, self.facade = "UDF", self.iso.get_udf_facade()
        elif self.iso.has_joliet():
            self.kind, self.facade = "Joliet", self.iso.get_joliet_facade()
        elif self.iso.has_rock_ridge():
            self.kind, self.facade = "Rock Ridge", self.iso.get_rock_ridge_facade()
        else:
            self.kind, self.facade = "ISO 9660", self.iso.get_iso9660_facade()
        self._key = {"UDF": "udf_path", "Joliet": "joliet_path",
                     "Rock Ridge": "rr_path", "ISO 9660": "iso_path"}[self.kind]

    def volume_name(self):
        try:
            return self.iso.pvds[0].volume_identifier.decode("ascii", "replace").strip()
        except Exception:
            return "(unknown)"

    def walk(self, d="/"):
        """Yield (path, is_dir, size), each folder followed by its contents."""
        try:
            children = list(self.facade.list_children(**{self._key: d}))
        except Exception as e:
            yield d + "  [could not read folder: %s]" % e, True, 0
            return
        entries = []
        for child in children:
            if child is None:
                continue
            name = self._name(child)
            if name in (".", "..", "", "\x00", "\x01"):
                continue
            full = d.rstrip("/") + "/" + name
            if child.is_dir():
                entries.append((full, True, 0))
            else:
                size = child.get_data_length() if hasattr(child, "get_data_length") else child.data_length
                entries.append((full, False, size))
        entries.sort(key=lambda e: e[0].lower())
        for full, is_dir, size in entries:
            yield full, is_dir, size
            if is_dir:
                yield from self.walk(full)

    def open_file(self, path):
        return self.facade.open_file_from_iso(**{self._key: path})

    def _name(self, rec):
        if self.kind == "UDF":
            n = rec.file_identifier()
            return n.decode("utf-8", "replace") if isinstance(n, bytes) else n
        if self.kind == "Rock Ridge":
            try:
                return rec.rock_ridge.name().decode("utf-8", "replace")
            except Exception:
                pass
        raw = rec.file_identifier()
        if self.kind == "Joliet":
            return raw.decode("utf-16-be", "replace")
        return raw.decode("ascii", "replace")   # keeps ";1", needed to open the file

    def close(self):
        self.iso.close()


def pretty(path):
    """Display form of a path: FILE.TXT;1 -> FILE.TXT"""
    parts = []
    for part in path.split("/"):
        if ";" in part:
            part = part.split(";")[0]
            if part.endswith("."):
                part = part[:-1]
        parts.append(part)
    return "/".join(parts)


def human(n):
    for unit in ("bytes", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return ("%d %s" % (n, unit)) if unit == "bytes" else ("%.1f %s" % (n, unit))
        n /= 1024.0


class Survey:
    """What's on a disc: its files, and how many bytes of each kind."""

    def __init__(self, iso_path, cancel=None):
        self.iso_path = iso_path
        disc = Disc(iso_path)
        try:
            self.volume = disc.volume_name()
            self.filesystem = disc.kind
            self.items = list(disc.walk())
            self.files = []            # (path, size, kind, label, encoding)
            self.bytes_by_kind = {k: 0 for k in ALL_KINDS}
            self.count_by_kind = {k: 0 for k in ALL_KINDS}
            for p, is_dir, size in self.items:
                if is_dir:
                    continue
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                try:
                    with disc.open_file(p) as f:
                        head = f.read(min(SNIFF, size))
                    kind, label, enc = sniff_type(pretty(p), head)
                except Exception as e:
                    kind, label, enc = "other", "unreadable (%s)" % e, ""
                self.files.append((p, size, kind, label, enc))
                self.bytes_by_kind[kind] += size
                self.count_by_kind[kind] += 1
        finally:
            disc.close()
        self.total = sum(f[1] for f in self.files)
        self.folders = len(self.items) - len(self.files)

    def estimate(self, style="binary", per_line=8, limit=None, include=ALL_KINDS, tree_only=False):
        """Rough size of the .txt these settings would produce."""
        est = len(self.items) * 40 + 600
        if tree_only:
            return est
        factor = (9 if style == "binary" else 3) + 12.0 / per_line
        for p, size, kind, _, _ in self.files:
            est += 200
            if kind not in include:
                continue
            if kind == "text":
                est += size
            else:
                est += int((size if limit is None else min(size, limit)) * factor)
        return est


# ----------------------------------------------------------------------------
# Writing
# ----------------------------------------------------------------------------

BITS = [format(i, "08b") for i in range(256)]
HEXS = [format(i, "02x") for i in range(256)]


def _dump_binary(src, out, size, style, per_line, limit, tick):
    table = BITS if style == "binary" else HEXS
    to_write = size if limit is None else min(size, limit)
    step = max(per_line, CHUNK - CHUNK % per_line)   # whole lines per read
    offset = 0
    while offset < to_write:
        data = src.read(min(step, to_write - offset))
        if not data:
            break
        out.write("".join(
            "%010x  %s\n" % (offset + i, " ".join(table[b] for b in data[i:i + per_line]))
            for i in range(0, len(data), per_line)))
        offset += len(data)
        tick(len(data))
    if limit is not None and size > limit:
        out.write("... (%s more bytes not shown: the size limit is on)\n" % format(size - limit, ","))


def _dump_text(src, out, size, encoding, tick):
    decoder = codecs.getincrementaldecoder(encoding or "utf-8")(errors="replace")
    remaining, last = size, "\n"
    while remaining > 0:
        data = src.read(min(CHUNK, remaining))
        if not data:
            break
        remaining -= len(data)
        text = decoder.decode(data).replace("\r\n", "\n").replace("\r", "\n")
        if text:
            out.write(text)
            last = text[-1]
        tick(len(data))
    tail = decoder.decode(b"", final=True)
    if tail:
        out.write(tail)
        last = tail[-1]
    if last != "\n":
        out.write("\n")


def convert(survey, out_path, style="binary", per_line=8, limit=None,
            include=ALL_KINDS, tree_only=False, progress=None, cancel=None):
    """Write the .txt. progress(done_bytes, total_bytes, path) is called as it goes.
    Setting the cancel Event stops it, and the partial .txt is deleted.
    Returns {kind: files written in full or part}."""
    include = set(include)
    work = 0 if tree_only else sum(
        (s if k == "text" or limit is None else min(s, limit))
        for _, s, k, _, _ in survey.files if k in include)
    done = [0]
    current = [""]
    last_report = [0.0]

    def tick(n):
        done[0] += n
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        now = time.monotonic()
        if progress and now - last_report[0] > 0.05:
            last_report[0] = now
            progress(done[0], work, current[0])

    names = dict(KINDS)
    written = {}
    disc = Disc(survey.iso_path)
    try:
        with open(out_path, "w", encoding="utf-8", newline="\n") as out:
            out.write(RULE + "\nISO CONTENTS: %s\n" % os.path.basename(survey.iso_path) + RULE + "\n")
            out.write("Volume name : %s\n" % survey.volume)
            out.write("File system : %s\n" % survey.filesystem)
            out.write("Image size  : %s\n" % human(os.path.getsize(survey.iso_path)))
            out.write("Files       : %d (%s)\n" % (len(survey.files), human(survey.total)))
            out.write("Folders     : %d\n" % survey.folders)
            if not tree_only:
                out.write("Binary style: %s, %d bytes per line, left column = byte offset (hex)\n"
                          % ("1s and 0s (8 bits per byte)" if style == "binary" else "hexadecimal",
                             per_line))
                left_out = [names[k] for k, _ in KINDS if k not in include]
                out.write("Left out    : %s\n" % (", ".join(left_out) if left_out else "nothing"))

            out.write("\n" + RULE + "\nDIRECTORY TREE\n" + RULE + "\n")
            for p, is_dir, size in survey.items:
                depth = p.count("/") - 1
                name = pretty(p).rsplit("/", 1)[-1]
                out.write("  " * depth + (name + "/" if is_dir else "%s  (%s)" % (name, human(size))) + "\n")

            if not tree_only:
                for p, size, kind, label, enc in survey.files:
                    current[0] = pretty(p)
                    out.write("\n" + RULE + "\nFILE: %s\nType: %s   Size: %s\n" % (pretty(p), label, human(size)))
                    if kind not in include:
                        out.write("(contents left out: %s is switched off)\n" % names[kind].lower())
                        continue
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    try:
                        with disc.open_file(p) as src:
                            if kind == "text":
                                out.write("-" * 78 + "\n")
                                _dump_text(src, out, size, enc, tick)
                            else:
                                out.write("Shown as: %s\n" % ("binary (1s and 0s)" if style == "binary" else "hex"))
                                out.write("-" * 78 + "\n")
                                _dump_binary(src, out, size, style, per_line, limit, tick)
                        written[kind] = written.get(kind, 0) + 1
                    except Cancelled:
                        raise
                    except Exception as e:
                        out.write("[could not read this file: %s]\n" % e)

            out.write("\n" + RULE + "\nEND OF ISO\n" + RULE + "\n")
    except Cancelled:
        disc.close()
        try:
            os.remove(out_path)
        except OSError:
            pass
        raise
    disc.close()
    if progress:
        progress(work, work, "")
    return written

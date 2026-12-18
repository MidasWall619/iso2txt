"""Build the app for the system this runs on and put the download in out/.

    python packaging/build.py
"""

import os
import platform
import shutil
import subprocess
import sys
import tarfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from iso2txt import __version__  # noqa: E402


def run(*cmd):
    print("+", " ".join(cmd), flush=True)
    subprocess.check_call(cmd, cwd=ROOT)


def main():
    for d in ("build", "dist", "out"):
        shutil.rmtree(os.path.join(ROOT, d), ignore_errors=True)
    os.makedirs(os.path.join(ROOT, "out"))

    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
            "--name", "iso2txt", "--specpath", "build", "--paths", os.path.join(ROOT, "src"), "--collect-all", "tkinterdnd2",
            "--windowed"]
    if sys.platform == "darwin":
        args += ["--onedir", "--osx-bundle-identifier", "io.github.midaswall619.iso2txt"]
    else:
        args += ["--onefile"]
    run(*args, os.path.join(ROOT, "packaging", "launch.py"))

    dist = os.path.join(ROOT, "dist")
    out = os.path.join(ROOT, "out")
    if sys.platform == "darwin":
        arch = "apple-silicon" if platform.machine() == "arm64" else "intel"
        target = os.path.join(out, "iso2txt-%s-mac-%s.zip" % (__version__, arch))
        # ditto keeps the app bundle's links and permissions intact
        run("ditto", "-c", "-k", "--keepParent", os.path.join(dist, "iso2txt.app"), target)
    elif os.name == "nt":
        target = os.path.join(out, "iso2txt-%s-windows.zip" % __version__)
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(os.path.join(dist, "iso2txt.exe"), "iso2txt.exe")
    else:
        target = os.path.join(out, "iso2txt-%s-linux-x86_64.tar.gz" % __version__)
        with tarfile.open(target, "w:gz") as t:
            t.add(os.path.join(dist, "iso2txt"), "iso2txt/iso2txt")
    print("Built", target)


if __name__ == "__main__":
    main()

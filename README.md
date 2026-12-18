# iso2txt

Turns any `.iso` disc image into one readable `.txt` file, on Mac, Windows and Linux.

- **Disc info:** the disc's name, file system (UDF, Joliet, Rock Ridge or plain ISO 9660), size and file count.
- **File list:** every folder and file on the disc, indented, with sizes.
- **Text and source code:** written out as plain text.
- **Video, audio, images, programs and other data:** written out as binary (1s and 0s) or hex, with the byte position at the start of each line. File types are recognised from their contents, not just their names.
- **Include in the .txt:** a checkbox for each kind of file. Untick video and audio (or anything else) and those files still appear in the file list, marked as left out, but their data isn't written.

Drag an `.iso` onto the window, choose what to include, and press Convert. The window shows how big the `.txt` will be before you start.

## Size

Binary takes about 10 characters for every byte, so the `.txt` is about 10 times the size of the data it shows. A full 4.7 GB DVD would make a `.txt` of nearly 50 GB. To keep it smaller:

- leave out video and audio (usually most of a disc)
- choose Hex, which is about 3 times smaller than binary
- tick "Only the first … of each file"

iso2txt asks before writing anything over 2 GB.

Compiled programs can only be shown as their machine code. Source code that is on the disc comes out as readable text.

## Status

| | App |
|---|---|
| Mac (Apple silicon) | built and tested by GitHub, not opened by hand yet |
| Windows (64-bit) | built and tested by GitHub, not opened by hand yet |
| Linux (x86-64) | works |

For every change, GitHub runs the tests, builds the app on all three systems, and converts a sample disc with each built app.

## Download

Downloads are on the [Releases](../../releases) page, or at the bottom of any run on the [Actions](../../actions) page.

**Mac:** the app isn't signed yet, so the first time you open it, macOS will refuse. Go to System Settings, then Privacy & Security, and click Open Anyway next to iso2txt.

**Windows:** SmartScreen may warn about an unknown app. Click More info, then Run anyway.

## Run from the source

With Python 3.9 or newer, which needs to include Tk (python.org's installers do):

```
pip install -r requirements.txt
python3 run.py
```

## Build it yourself

- Mac: double-click `build-mac.command`
- Windows: right-click `build-windows.ps1`, then Run with PowerShell
- Linux: `./build-linux.sh`

The download ends up in `out/`.

## Tests

```
pip install -r requirements.txt -r requirements-dev.txt
python3 -m pytest tests
```

On Linux without a screen, use `xvfb-run -a python3 -m pytest tests` so the window tests run too.

## Licence

[AGPL-3.0](LICENSE)

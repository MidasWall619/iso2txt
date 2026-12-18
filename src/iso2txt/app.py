"""The iso2txt window."""

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .core import KINDS, Cancelled, NotAnIso, Survey, convert, human

try:                                   # drag and drop is a bonus, not a requirement
    from tkinterdnd2 import DND_FILES, TkinterDnD
except Exception:                      # pragma: no cover
    TkinterDnD = None

LIMITS = ["64 KB", "1 MB", "10 MB", "100 MB"]
BIG = 2 * 1024 ** 3                    # ask before writing a .txt bigger than this


def _parse_size(s):
    num, unit = s.split()
    return int(float(num) * {"KB": 1024, "MB": 1024 ** 2, "GB": 1024 ** 3}[unit])


def open_path(path):
    if sys.platform == "darwin":
        subprocess.Popen(["open", path])
    elif os.name == "nt":
        os.startfile(path)             # noqa
    else:
        subprocess.Popen(["xdg-open", path])


def show_in_folder(path):
    if sys.platform == "darwin":
        subprocess.Popen(["open", "-R", path])
    elif os.name == "nt":
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    else:
        subprocess.Popen(["xdg-open", os.path.dirname(path) or "."])


class App:
    def __init__(self, root):
        self.root = root
        self.survey = None
        self.cancel = None
        self.events = queue.Queue()
        self.output = None
        self.busy = False

        root.title("iso2txt")
        root.minsize(560, 0)
        pad = {"padx": 14, "pady": (10, 0)}
        frame = ttk.Frame(root, padding=(0, 0, 0, 14))
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)

        # --- Disc ---------------------------------------------------------
        disc = ttk.LabelFrame(frame, text="Disc image", padding=10)
        disc.grid(row=0, column=0, sticky="ew", **pad)
        disc.columnconfigure(0, weight=1)
        self.drop = tk.Label(disc, text=self._drop_hint(), relief="groove", bd=2,
                             height=3, cursor="hand2", fg="#555")
        self.drop.grid(row=0, column=0, sticky="ew")
        self.drop.bind("<Button-1>", lambda e: self.choose_iso())
        self.disc_info = ttk.Label(disc, text="", justify="left")
        self.disc_info.grid(row=1, column=0, sticky="w", pady=(8, 0))
        if TkinterDnD is not None:
            for w in (root, self.drop):
                try:
                    w.drop_target_register(DND_FILES)
                    w.dnd_bind("<<Drop>>", self._on_drop)
                except Exception:
                    pass

        # --- Include ------------------------------------------------------
        inc = ttk.LabelFrame(frame, text="Include in the .txt", padding=10)
        inc.grid(row=1, column=0, sticky="ew", **pad)
        inc.columnconfigure(1, weight=1)
        self.include = {}
        self.kind_info = {}
        for i, (key, name) in enumerate(KINDS):
            var = tk.BooleanVar(value=True)
            var.trace_add("write", lambda *a: self.update_estimate())
            ttk.Checkbutton(inc, text=name, variable=var).grid(row=i, column=0, sticky="w")
            info = ttk.Label(inc, text="", foreground="#666")
            info.grid(row=i, column=1, sticky="e")
            self.include[key] = var
            self.kind_info[key] = info
        quick = ttk.Frame(inc)
        quick.grid(row=len(KINDS), column=0, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Button(quick, text="Everything", command=lambda: self._set_kinds(None)).pack(side="left")
        ttk.Button(quick, text="No audio or video",
                   command=lambda: self._set_kinds({"video": False, "audio": False})).pack(side="left", padx=6)
        ttk.Button(quick, text="Text and code only",
                   command=lambda: self._set_kinds("text")).pack(side="left")
        ttk.Label(inc, text="Left-out files still appear in the file list, marked as left out.",
                  foreground="#666").grid(row=len(KINDS) + 1, column=0, columnspan=2, sticky="w", pady=(6, 0))

        # --- Format -------------------------------------------------------
        fmt = ttk.LabelFrame(frame, text="How non-text data is written", padding=10)
        fmt.grid(row=2, column=0, sticky="ew", **pad)
        self.style = tk.StringVar(value="binary")
        self.style.trace_add("write", lambda *a: self.update_estimate())
        ttk.Radiobutton(fmt, text="Binary (1s and 0s)", value="binary",
                        variable=self.style).grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(fmt, text="Hex (3x smaller)", value="hex",
                        variable=self.style).grid(row=0, column=1, sticky="w", padx=(16, 0))
        self.use_limit = tk.BooleanVar(value=False)
        self.use_limit.trace_add("write", lambda *a: self.update_estimate())
        ttk.Checkbutton(fmt, text="Only the first", variable=self.use_limit).grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.limit = tk.StringVar(value="1 MB")
        self.limit.trace_add("write", lambda *a: self.update_estimate())
        lim = ttk.Frame(fmt)
        lim.grid(row=1, column=1, sticky="w", padx=(16, 0), pady=(6, 0))
        ttk.Combobox(lim, textvariable=self.limit, values=LIMITS, width=8, state="readonly").pack(side="left")
        ttk.Label(lim, text=" of each file").pack(side="left")

        # --- Save ---------------------------------------------------------
        save = ttk.LabelFrame(frame, text="Save as", padding=10)
        save.grid(row=3, column=0, sticky="ew", **pad)
        save.columnconfigure(0, weight=1)
        self.out_label = ttk.Label(save, text="(choose a disc first)", foreground="#666")
        self.out_label.grid(row=0, column=0, sticky="w")
        self.change_btn = ttk.Button(save, text="Change…", command=self.choose_output, state="disabled")
        self.change_btn.grid(row=0, column=1)

        # --- Go -----------------------------------------------------------
        go = ttk.Frame(frame)
        go.grid(row=4, column=0, sticky="ew", padx=14, pady=(14, 0))
        go.columnconfigure(0, weight=1)
        self.estimate_label = ttk.Label(go, text="")
        self.estimate_label.grid(row=0, column=0, sticky="w")
        self.go_btn = ttk.Button(go, text="Convert", command=self.start, state="disabled")
        self.go_btn.grid(row=0, column=1)
        self.bar = ttk.Progressbar(go, mode="determinate", maximum=1000)
        self.bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self.status = ttk.Label(go, text="", foreground="#555")
        self.status.grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))
        done = ttk.Frame(go)
        done.grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.open_btn = ttk.Button(done, text="Open .txt", command=lambda: open_path(self.output))
        self.folder_btn = ttk.Button(done, text="Show in folder", command=lambda: show_in_folder(self.output))

        root.after(50, self._pump)

    # --- choosing files ---------------------------------------------------

    def _drop_hint(self):
        if TkinterDnD is not None:
            return "Drop an .iso file here, or click to choose one"
        return "Click to choose an .iso file"

    def _on_drop(self, event):
        paths = self.root.tk.splitlist(event.data)
        if paths:
            self.load(paths[0])

    def choose_iso(self):
        if self.busy:
            return
        path = filedialog.askopenfilename(
            title="Choose a disc image",
            filetypes=[("Disc images", "*.iso *.ISO"), ("All files", "*")])
        if path:
            self.load(path)

    def choose_output(self):
        if not self.survey:
            return
        path = filedialog.asksaveasfilename(
            title="Save the .txt as", defaultextension=".txt",
            initialdir=os.path.dirname(self.output), initialfile=os.path.basename(self.output),
            filetypes=[("Text files", "*.txt")])
        if path:
            self._set_output(path)

    def _set_output(self, path):
        self.output = path
        self.out_label.config(text=path, foreground="")

    def load(self, path):
        if self.busy or not os.path.isfile(path):
            return
        self.survey = None
        self._hide_done()
        self.drop.config(text=os.path.basename(path), fg="#000")
        self.disc_info.config(text="Reading the disc…")
        self.go_btn.config(state="disabled")
        self.estimate_label.config(text="")
        self._set_busy(True, cancellable=False)

        def work():
            try:
                self.events.put(("surveyed", path, Survey(path)))
            except NotAnIso as e:
                self.events.put(("error", "This doesn't look like a readable ISO image.\n\n%s" % e))
            except Exception as e:
                self.events.put(("error", "Couldn't read this disc image.\n\n%s" % e))
        threading.Thread(target=work, daemon=True).start()

    # --- settings ---------------------------------------------------------

    def _set_kinds(self, which):
        for key, var in self.include.items():
            if which is None:
                var.set(True)
            elif which == "text":
                var.set(key == "text")
            else:
                var.set(which.get(key, True))

    def _settings(self):
        return dict(
            style=self.style.get(),
            limit=_parse_size(self.limit.get()) if self.use_limit.get() else None,
            include={k for k, v in self.include.items() if v.get()},
        )

    def update_estimate(self):
        if not self.survey:
            return
        est = self.survey.estimate(**self._settings())
        self.estimate_label.config(text="The .txt will be about %s" % human(est))

    # --- converting -------------------------------------------------------

    def start(self):
        if not self.survey or self.busy:
            return
        settings = self._settings()
        est = self.survey.estimate(**settings)
        if est > BIG and not messagebox.askyesno(
                "Large file",
                "The .txt will be about %s.\n\nTo make it smaller, choose Hex, limit each file, "
                "or leave out audio and video.\n\nConvert anyway?" % human(est)):
            return
        self._hide_done()
        self.cancel = threading.Event()
        self._set_busy(True, cancellable=True)
        survey, out, cancel = self.survey, self.output, self.cancel

        def progress(done, total, path):
            self.events.put(("progress", done, total, path))

        def work():
            try:
                written = convert(survey, out, progress=progress, cancel=cancel, **settings)
                self.events.put(("done", written))
            except Cancelled:
                self.events.put(("cancelled",))
            except Exception as e:
                self.events.put(("error", "Conversion failed.\n\n%s" % e))
        threading.Thread(target=work, daemon=True).start()

    def _set_busy(self, busy, cancellable=False):
        self.busy = busy
        if busy:
            self.change_btn.config(state="disabled")
            if cancellable:
                self.go_btn.config(text="Cancel", command=self.cancel.set, state="normal")
                self.bar.config(mode="determinate", value=0)
            else:
                self.go_btn.config(state="disabled")
                self.bar.config(mode="indeterminate")
                self.bar.start(15)
        else:
            self.bar.stop()
            self.bar.config(mode="determinate")
            self.go_btn.config(text="Convert", command=self.start,
                               state="normal" if self.survey else "disabled")
            self.change_btn.config(state="normal" if self.survey else "disabled")

    def _hide_done(self):
        self.open_btn.pack_forget()
        self.folder_btn.pack_forget()
        self.status.config(text="")

    def _pump(self):
        try:
            while True:
                ev = self.events.get_nowait()
                kind = ev[0]
                if kind == "surveyed":
                    _, path, survey = ev
                    self.survey = survey
                    self._set_output(os.path.splitext(path)[0] + ".txt")
                    self.disc_info.config(text="%s  ·  %s  ·  %d files, %d folders  ·  %s" % (
                        survey.volume or "(no name)", survey.filesystem, len(survey.files),
                        survey.folders, human(survey.total)))
                    for key, label in self.kind_info.items():
                        n = survey.count_by_kind[key]
                        label.config(text=("%d file%s, %s" % (n, "" if n == 1 else "s",
                                                             human(survey.bytes_by_kind[key]))) if n else "none")
                    self._set_busy(False)
                    self.update_estimate()
                elif kind == "progress":
                    _, done, total, path = ev
                    self.bar.config(value=1000 * done / total if total else 1000)
                    self.status.config(text=path[-70:])
                elif kind == "done":
                    written = ev[1]
                    self._set_busy(False)
                    self.bar.config(value=1000)
                    self.status.config(text="Done: %s" % human(os.path.getsize(self.output)))
                    self.open_btn.pack(side="left")
                    self.folder_btn.pack(side="left", padx=6)
                elif kind == "cancelled":
                    self._set_busy(False)
                    self.bar.config(value=0)
                    self.status.config(text="Cancelled. The unfinished .txt was deleted.")
                elif kind == "error":
                    if not self.survey:
                        self.drop.config(text=self._drop_hint(), fg="#555")
                        self.disc_info.config(text="")
                    self._set_busy(False)
                    messagebox.showerror("iso2txt", ev[1])
        except queue.Empty:
            pass
        self.root.after(50, self._pump)


def main(argv=None):
    root = TkinterDnD.Tk() if TkinterDnD is not None else tk.Tk()
    app = App(root)
    args = sys.argv[1:] if argv is None else argv
    if args and os.path.isfile(args[0]):        # "Open with" on Windows/Linux
        app.load(args[0])
    if sys.platform == "darwin":                 # "Open with" / dropping on the Dock icon
        root.createcommand("::tk::mac::OpenDocument", lambda *paths: paths and app.load(paths[0]))
    root.mainloop()

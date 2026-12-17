"""Ordnerauswahl-Dialog (läuft lokal auf dem PC, auf dem das Tool gestartet wurde)."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import PureWindowsPath

_TK = (
    "import sys, tkinter as tk\n"
    "from tkinter import filedialog\n"
    "r = tk.Tk(); r.withdraw(); r.attributes('-topmost', True)\n"
    "p = filedialog.askdirectory(initialdir=sys.argv[1] or None, title='Zielordner wählen', mustexist=True)\n"
    "print(p or '')\n"
)
_PS = (
    "Add-Type -AssemblyName System.Windows.Forms;"
    "$d = New-Object System.Windows.Forms.FolderBrowserDialog;"
    "$d.Description = 'Zielordner wählen'; $d.ShowNewFolderButton = $true;"
    "if ($env:HK_INITIAL) { $d.SelectedPath = $env:HK_INITIAL };"
    "if ($d.ShowDialog() -eq 'OK') { $d.SelectedPath }"
)


def pick_folder(initial: str = "", run=subprocess.run) -> str | None:
    """Öffnet einen Ordner-Dialog und gibt den gewählten Pfad zurück (None bei Abbruch/kein Dialog)."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    attempts = [
        ([sys.executable, "-c", _TK, initial or ""], {}),
        (["powershell", "-NoProfile", "-STA", "-Command", _PS], {"env": {**os.environ, "HK_INITIAL": initial or ""}}),
    ]
    for cmd, extra in attempts:
        try:
            res = run(cmd, capture_output=True, text=True, timeout=600, creationflags=flags, **extra)
        except (OSError, subprocess.SubprocessError):
            continue
        if res.returncode != 0:
            continue
        path = (res.stdout or "").strip()
        return str(PureWindowsPath(path)) if path else None
    return None

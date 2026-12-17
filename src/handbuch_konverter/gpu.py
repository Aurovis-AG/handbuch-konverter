"""GPU-Unterstützung: CUDA-PyTorch nachinstallieren und anzeigen, worauf gerechnet wird.

Unter Windows installiert pip von PyPI ein PyTorch ohne CUDA. Docling rechnet dann
auf der CPU, auch wenn eine NVIDIA-Karte vorhanden ist. ``python -m handbuch_konverter.gpu``
ersetzt torch/torchvision durch die gleiche Version mit CUDA (von download.pytorch.org).
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from importlib import metadata

INDEXES = ("cu130", "cu128", "cu126")
INDEX_URL = "https://download.pytorch.org/whl/{}"
CHECK = "import sys, torch; sys.exit(0 if torch.cuda.is_available() else 3)"


def has_nvidia(which=shutil.which) -> bool:
    return which("nvidia-smi") is not None


def available_versions(package: str, index_url: str, run=subprocess.run) -> list[str]:
    """Versionen eines Pakets im Index, neueste zuerst (leer, wenn nicht abrufbar)."""
    res = run([sys.executable, "-m", "pip", "index", "versions", package, "--index-url", index_url],
              capture_output=True, text=True)
    for line in (res.stdout or "").splitlines():
        if line.strip().startswith("Available versions:"):
            return [v.strip() for v in line.split(":", 1)[1].split(",") if v.strip()]
    return []


def choose_torch(versions: list[str], installed: str) -> str | None:
    """Gleiche Version wie installiert, sonst die neueste CUDA-Version, die es gibt."""
    from packaging.version import InvalidVersion, Version

    def key(v: str):
        try:
            return Version(v)
        except InvalidVersion:
            return Version("0")

    if not versions:
        return None
    same = [v for v in versions if v.split("+")[0] == installed]
    return same[0] if same else max(versions, key=key)


def install_cuda_torch(run=subprocess.run, version=metadata.version, log=print) -> bool:
    """Installiert torch/torchvision mit CUDA. True, wenn die GPU danach nutzbar ist."""
    installed = version("torch").split("+")[0]
    for tag in INDEXES:
        url = INDEX_URL.format(tag)
        torch_v = choose_torch(available_versions("torch", url, run), installed)
        if not torch_v:
            log(f"{tag}: keine Versionen abrufbar.")
            continue
        log(f"Installiere torch {torch_v} mit passendem torchvision ({tag}) ...")
        cmd = [sys.executable, "-m", "pip", "install", f"torch=={torch_v}", "torchvision", "--index-url", url]
        if run(cmd).returncode != 0:
            continue
        if run([sys.executable, "-c", CHECK]).returncode == 0:
            log(f"GPU-Unterstützung aktiv ({tag}).")
            return True
        log("Installiert, aber die GPU ist nicht nutzbar (Grafiktreiber zu alt?).")
        return False
    log("Keine passende CUDA-Version gefunden.")
    return False


def device_label() -> str:
    """Kurzer Text für die Oberfläche: worauf Docling rechnet."""
    try:
        import torch
    except Exception:  # noqa: BLE001 - torch fehlt oder ist defekt
        return "CPU"
    try:
        if torch.cuda.is_available():
            return f"GPU ({torch.cuda.get_device_name(0)})"
    except Exception:  # noqa: BLE001
        pass
    return "CPU"


def main() -> int:
    if not has_nvidia():
        print("Keine NVIDIA-Grafikkarte gefunden, das Tool rechnet auf der CPU.")
        return 0
    return 0 if install_cuda_torch() else 1


if __name__ == "__main__":
    sys.exit(main())

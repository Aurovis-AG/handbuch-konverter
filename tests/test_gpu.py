from types import SimpleNamespace

from handbuch_konverter import gpu


def _version(name):
    return {"torch": "2.15.0", "torchvision": "0.29.2"}[name]


def _index(versions_by_tag, install_ok=True, check_ok=True, calls=None):
    def run(cmd, **kw):
        if calls is not None:
            calls.append(cmd)
        if "index" in cmd and "versions" in cmd:
            tag = cmd[-1].rsplit("/", 1)[1]
            vs = versions_by_tag.get(tag)
            out = f"torch ({vs[0]})\nAvailable versions: {', '.join(vs)}\n" if vs else ""
            return SimpleNamespace(returncode=0 if vs else 1, stdout=out)
        if "install" in cmd:
            return SimpleNamespace(returncode=0 if install_ok else 1)
        return SimpleNamespace(returncode=0 if check_ok else 3)
    return run


def test_has_nvidia():
    assert gpu.has_nvidia(lambda n: "C:/x/nvidia-smi.exe")
    assert not gpu.has_nvidia(lambda n: None)


def test_choose_torch_prefers_same_else_newest():
    vs = ["2.9.0+cu130", "2.14.1+cu130", "2.14.0+cu130", "2.10.0+cu130"]
    assert gpu.choose_torch(vs, "2.14.0") == "2.14.0+cu130"
    assert gpu.choose_torch(vs, "2.15.0") == "2.14.1+cu130"
    assert gpu.choose_torch([], "2.15.0") is None


def test_install_uses_newest_available_when_exact_missing():
    calls = []
    run = _index({"cu130": ["2.14.1+cu130", "2.14.0+cu130", "2.9.0+cu130"]}, calls=calls)
    assert gpu.install_cuda_torch(run=run, version=_version, log=lambda m: None)
    install = next(c for c in calls if "install" in c)
    assert "torch==2.14.1+cu130" in install and "torchvision" in install
    assert "--no-deps" not in install and "--force-reinstall" not in install


def test_install_falls_back_to_next_index():
    calls = []
    run = _index({"cu128": ["2.11.0+cu128"]}, calls=calls)
    assert gpu.install_cuda_torch(run=run, version=_version, log=lambda m: None)
    assert any("torch==2.11.0+cu128" in c for c in calls)


def test_install_reports_unusable_gpu():
    run = _index({"cu130": ["2.14.1+cu130"]}, check_ok=False)
    assert not gpu.install_cuda_torch(run=run, version=_version, log=lambda m: None)


def test_install_fails_when_nothing_available():
    assert not gpu.install_cuda_torch(run=_index({}), version=_version, log=lambda m: None)


def test_device_label_is_text():
    assert gpu.device_label().startswith(("CPU", "GPU"))

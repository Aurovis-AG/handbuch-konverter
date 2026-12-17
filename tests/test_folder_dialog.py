import subprocess

from handbuch_konverter.folder_dialog import pick_folder


def fake_run(outputs):
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        out = outputs[len(calls) - 1]
        if isinstance(out, Exception):
            raise out
        return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")
    return run, calls


def test_returns_chosen_folder_from_tk_dialog():
    run, calls = fake_run(["C:/Vault\n"])
    assert pick_folder("C:/Start", run=run) == "C:\\Vault"
    assert "askdirectory" in " ".join(calls[0])


def test_cancel_returns_none():
    run, _ = fake_run(["\n"])
    assert pick_folder("", run=run) is None


def test_falls_back_to_powershell_when_tk_missing():
    run, calls = fake_run([FileNotFoundError("tk"), "C:\\Daten\\Vault\r\n"])
    assert pick_folder("", run=run) == "C:\\Daten\\Vault"
    assert calls[1][0].lower().startswith("powershell")


def test_no_dialog_available_returns_none():
    run, _ = fake_run([OSError("x"), OSError("y")])
    assert pick_folder("", run=run) is None

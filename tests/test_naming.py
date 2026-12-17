from pathlib import Path
from handbuch_konverter.models import DocMeta
from handbuch_konverter.naming import safe, chapter_filename, prefix, version_dir, index_filename


def meta(**kw):
    base = dict(device="XP200", manufacturer="Siemens", manual_type="Bedienungsanleitung",
                language="DE", version="v2.1", status="Aktiv", source_pdf="a.pdf")
    base.update(kw)
    return DocMeta(**base)


def test_safe_transliterates_and_strips():
    assert safe("Wartung/Pflege: Übersicht?") == "Wartung_Pflege_Uebersicht"


def test_safe_windows_forbidden_chars():
    assert safe('a<b>c"d|e*f') == "a_b_c_d_e_f"
    assert safe("Größe ß") == "Groesse_ss"


def test_chapter_filename():
    m = meta()
    assert chapter_filename(m, "4.2", "Filterwechsel") == "XP200_Bedienungsanleitung_DE_v2.1_04-2_Filterwechsel.md"
    assert chapter_filename(m, "1", "Sicherheit") == "XP200_Bedienungsanleitung_DE_v2.1_01_Sicherheit.md"


def test_long_title_truncated():
    m = meta(manufacturer="S")
    name = chapter_filename(m, "3", "A" * 120)
    assert len(name) <= len(prefix(m)) + 50


def test_version_dir(tmp_path):
    m = meta(device="XP 200", manual_type="Service Anleitung", language="EN", version="2026-03")
    assert version_dir(tmp_path, m) == tmp_path / "Handbuecher" / "XP_200" / "Service_Anleitung_EN" / "2026-03"


def test_index_filename():
    assert index_filename(meta()) == "XP200_Bedienungsanleitung_DE_v2.1_00_Index.md"


def test_meta_key():
    assert meta().key == ("XP200", "Bedienungsanleitung", "DE", "v2.1")


def test_full_path_stays_under_windows_limit():
    from handbuch_konverter.naming import longest_path_len
    vault = Path(r"C:\Users\roman.mueller\OneDrive - Musterfirma AG\Technik - Dokumente\Wissensdatenbank")
    m = meta(device="Kompaktpumpe XP200-HD Edelstahl", manual_type="Serviceanleitung", version="2026-03 Rev B")
    assert longest_path_len(vault, m) <= 240
    name = chapter_filename(m, "12.3.4.T2", "B" * 120)
    assert len(str(version_dir(vault, m) / name)) <= 240


def test_long_device_name_shortened():
    m = meta(device="D" * 120)
    assert len(prefix(m)) <= 80

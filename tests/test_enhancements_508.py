"""Squibild 5.0.8 tests: Quick Access strip collapse/expand handle, Windows
Real-ESRGAN detection next to sys.executable, incremental upscaling progress +
cancel, and hidden Windows subprocess kwargs."""
from __future__ import annotations

import sys
import types
from pathlib import Path
from unittest import mock

import pytest

import squibild
from squibild import effects
from squibild.library import Library
from squibild.config import Settings
from squibild.main_window import MainWindow
from squibild.qt import QColor, QImage


def test_version_508():
    assert squibild.__version__ == "5.0.9"


def test_tray_collapse_expand_handle(qapp, tmp_path):
    lib = Library(tmp_path / "lib")
    settings = Settings()
    win = MainWindow(library=lib, settings=settings)
    win.resize(1200, 800)
    win.show()
    qapp.processEvents()

    ed = win.editor
    assert hasattr(ed, "btn_toggle_tray")
    assert ed.btn_toggle_tray.objectName() == "TrayEdgeHandle"
    assert not ed.tray_collapsed
    assert ed.tray.isVisible()
    assert ed.btn_toggle_tray.text() == "▾"

    # Collapse
    ed.btn_toggle_tray.click()
    qapp.processEvents()
    assert ed.tray_collapsed
    assert not ed.tray.isVisible()
    assert ed.btn_toggle_tray.text() == "▴"

    # Expand
    ed.btn_toggle_tray.click()
    qapp.processEvents()
    assert not ed.tray_collapsed
    assert ed.tray.isVisible()
    assert ed.btn_toggle_tray.text() == "▾"
    win.close()


def test_find_realesrgan_checks_sys_executable_parent_on_windows(tmp_path, monkeypatch):
    app_dir = tmp_path / "Squibild"
    esr_dir = app_dir / "realesrgan"
    esr_dir.mkdir(parents=True)
    fake_exe = app_dir / "Squibild.exe"
    fake_exe.write_bytes(b"MZ")
    fake_esr = esr_dir / "realesrgan-ncnn-vulkan.exe"
    fake_esr.write_bytes(b"MZ")

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "executable", str(fake_exe))
    monkeypatch.delenv("SQUIBILD_REALESRGAN_DIR", raising=False)
    monkeypatch.delenv("SNAP", raising=False)
    monkeypatch.delenv("APPDIR", raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(app_dir / "_internal"), raising=False)

    found = effects.find_realesrgan("")
    assert found is not None
    assert Path(found) == fake_esr


def test_parse_realesrgan_progress():
    assert effects.parse_realesrgan_progress("0.00%") == 0.0
    assert effects.parse_realesrgan_progress("12.50%\r37.50%") == 37.5
    assert effects.parse_realesrgan_progress("100.00%\n") == 100.0
    assert effects.parse_realesrgan_progress("no progress here") is None


def test_enhance_upscale_detailed_reports_progress_fast_mode(qapp):
    img = QImage(32, 24, QImage.Format.Format_ARGB32)
    img.fill(QColor(80, 120, 200))
    events: list[tuple[int, str]] = []
    out, _off, info = effects.enhance_upscale_detailed(
        img,
        scale=2,
        strength=50,
        mode="fast",
        progress_cb=lambda pct, msg: events.append((pct, msg)),
    )
    assert out.width() == 64 and out.height() == 48
    assert not info["cancelled"]
    assert len(events) >= 3
    assert events[0][0] >= 0
    assert events[-1][0] == 100


def test_hidden_subprocess_kwargs_windows(monkeypatch):
    import subprocess as sp
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sp, "CREATE_NO_WINDOW", 0x08000000, raising=False)
    monkeypatch.setattr(sp, "STARTF_USESHOWWINDOW", 1, raising=False)
    monkeypatch.setattr(sp, "SW_HIDE", 0, raising=False)

    class _FakeSI:
        dwFlags = 0
        wShowWindow = 5

    monkeypatch.setattr(sp, "STARTUPINFO", _FakeSI, raising=False)
    kw = effects.hidden_subprocess_kwargs()
    assert kw["creationflags"] == 0x08000000
    assert isinstance(kw["startupinfo"], _FakeSI)
    assert kw["startupinfo"].dwFlags & 1
    assert kw["startupinfo"].wShowWindow == 0

"""Regression tests: repeated Enhance / Upscale must never crash the app.

Root cause (public Squibild 5.0.8 on Windows): 5.0.8 added a function-local
import of QMessageBox inside the "result is empty" branch of
EditorWidget._enhance_effect. Python then treats QMessageBox as a local
variable for the whole function, so the later QMessageBox.information(...)
that reports an AI fallback raised UnboundLocalError. The fallback notice is
shown whenever Real-ESRGAN does not produce the result (for example the GPU
run fails), and an unhandled exception in a Qt slot aborts PyQt5/PyQt6 apps.
"""
from __future__ import annotations

import stat
import sys

import pytest

from squibild.qt import QColor, QDialog, QImage, QMessageBox, QApplication
from squibild import effects
from squibild.config import Settings
from squibild.editor import EditorWidget, EnhanceDialog
from squibild.library import Library


def _img(w=320, h=200, color="#3366aa") -> QImage:
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(color))
    return img


@pytest.fixture
def editor(tmp_path, monkeypatch):
    monkeypatch.setenv("SQUIBILD_DATA_DIR", str(tmp_path))
    lib = Library(tmp_path / "lib")
    cid = lib.add_capture(_img())
    ed = EditorWidget(lib, Settings())
    ed.resize(1200, 800)
    ed.show()
    ed.open_capture(cid)
    QApplication.processEvents()
    yield ed
    ed.shutdown()
    ed.close()
    QApplication.processEvents()
    lib.close()


@pytest.fixture
def boxes(monkeypatch):
    shown: list[tuple[str, str]] = []
    for kind in ("warning", "information", "critical"):
        monkeypatch.setattr(
            QMessageBox, kind,
            staticmethod(lambda *a, _k=kind, **kw: shown.append((_k, a[2] if len(a) > 2 else ""))
                         or QMessageBox.StandardButton.Ok),
        )
    return shown


def _auto_dialog(monkeypatch, mode: str, scale: int = 2, keep: bool = True):
    def fake_exec(self):
        self.scale_combo.setCurrentIndex(self.scale_combo.findData(scale))
        idx = self.mode_combo.findData(mode)
        if idx >= 0:
            self.mode_combo.setCurrentIndex(idx)
        self.keep_size_check.setChecked(keep)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(EnhanceDialog, "exec", fake_exec, raising=False)
    if hasattr(EnhanceDialog, "exec_"):
        monkeypatch.setattr(EnhanceDialog, "exec_", fake_exec, raising=False)


def _fake_realesrgan(tmp_path, succeed: bool) -> str:
    """Mock realesrgan-ncnn-vulkan: lists a GPU on probe; upscales or fails."""
    d = tmp_path / ("esrgan_ok" if succeed else "esrgan_fail")
    d.mkdir()
    exe = d / "realesrgan-ncnn-vulkan"
    head = (
        "#!" + sys.executable + "\n"
        "import sys, os\n"
        "args = sys.argv[1:]\n"
        "def opt(k, default=None):\n"
        "    return args[args.index(k) + 1] if k in args else default\n"
        "inp, out, s = opt('-i'), opt('-o'), int(opt('-s', '4'))\n"
        "if not inp or not os.path.exists(inp):\n"
        "    sys.stderr.write('[0 Mock GPU] queueC=1\\n')\n"
        "    sys.exit(1)\n"
    )
    if succeed:
        tail = (
            "from PIL import Image\n"
            "im = Image.open(inp).convert('RGBA')\n"
            "sys.stderr.write('50%\\n100%\\n')\n"
            "im.resize((im.width * s, im.height * s)).save(out)\n"
        )
    else:
        tail = "sys.stderr.write('vkQueueSubmit failed\\n')\nsys.exit(1)\n"
    exe.write_text(head + tail)
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    return str(exe)


def test_ai_fallback_notice_does_not_crash(editor, boxes, monkeypatch, tmp_path):
    """AI run that falls back to Lanczos shows the notice instead of aborting."""
    exe = _fake_realesrgan(tmp_path, succeed=False)
    effects.clear_vulkan_probe_cache()
    monkeypatch.setattr(effects, "find_realesrgan", lambda configured="": exe)
    _auto_dialog(monkeypatch, "ai", keep=True)
    before = (editor.scene.base_image.width(), editor.scene.base_image.height())
    editor._enhance_effect()
    QApplication.processEvents()
    assert (editor.scene.base_image.width(), editor.scene.base_image.height()) == before
    assert any(k == "information" and "fell back" in t for k, t in boxes), boxes


def test_repeated_upscale_keep_size_ai_and_lanczos(editor, boxes, monkeypatch, tmp_path):
    exe = _fake_realesrgan(tmp_path, succeed=True)
    effects.clear_vulkan_probe_cache()
    monkeypatch.setattr(effects, "find_realesrgan", lambda configured="": exe)
    size = (editor.scene.base_image.width(), editor.scene.base_image.height())
    for mode in ("ai", "ai", "lanczos", "lanczos", "ai"):
        _auto_dialog(monkeypatch, mode, keep=True)
        editor._enhance_effect()
        QApplication.processEvents()
        assert (editor.scene.base_image.width(), editor.scene.base_image.height()) == size
    assert not any(k in ("warning", "critical") for k, _ in boxes), boxes


def test_exception_during_enhance_becomes_message(editor, boxes, monkeypatch):
    _auto_dialog(monkeypatch, "lanczos", keep=True)

    def boom(*a, **k):
        raise RuntimeError("simulated upscaler failure")

    monkeypatch.setattr(effects, "enhance_upscale", boom)
    monkeypatch.setattr(editor.scene, "apply_effect", boom)
    monkeypatch.setattr(effects, "find_realesrgan", lambda configured="": None)
    size = (editor.scene.base_image.width(), editor.scene.base_image.height())
    editor._enhance_effect()  # must not raise
    assert (editor.scene.base_image.width(), editor.scene.base_image.height()) == size
    assert any(k == "warning" and "simulated upscaler failure" in t for k, t in boxes), boxes


def test_size_cap_limits_repeated_growth():
    w, h = 3000, 2000
    for _ in range(3):
        tw, th = effects._capped_target_size(w, h, 4)
        assert max(tw, th) <= effects.MAX_ENHANCE_DIM
        assert tw * th <= effects.MAX_ENHANCE_PIXELS
        w, h = tw, th


def test_empty_source_returns_null_without_raising():
    out, _off, info = effects.enhance_upscale_detailed(QImage(), scale=2, mode="lanczos")
    assert out.isNull()
    assert info.get("fallback_reason")

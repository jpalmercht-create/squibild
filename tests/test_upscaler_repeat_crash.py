"""Regression tests: repeated Enhance / Upscale must never crash or show error/notice popups.

Failures and AI-to-Lanczos fallbacks are logged quietly to upscaler.log.
"""
from __future__ import annotations

import re
import subprocess

import pytest

from squibild.qt import QColor, QDialog, QImage, QMessageBox, QApplication, QPoint, QProgressDialog, QPushButton, QTimer
from squibild import effects
from squibild.config import Settings
from squibild.editor import EditorWidget, EnhanceDialog
from squibild.items import ImageItem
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


@pytest.fixture(autouse=True)
def boxes(monkeypatch):
    """Record (and fail on) any message box; yield the list for assertions."""
    shown: list[tuple[str, str]] = []
    for kind in ("warning", "information", "critical", "question"):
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


class _FakeProc:
    """Cross-platform stand-in for the realesrgan-ncnn-vulkan subprocess."""

    def __init__(self, cmd, behavior, **kw):
        import io
        import threading
        self.cmd = cmd
        self.behavior = behavior
        self.returncode = None
        self.stdout = io.BytesIO(b"")
        self._done = threading.Event()
        inp = cmd[cmd.index("-i") + 1]
        out = cmd[cmd.index("-o") + 1]
        scale = int(cmd[cmd.index("-s") + 1])
        if behavior == "ok":
            from PIL import Image
            with Image.open(inp) as im:
                im.convert("RGBA").resize((im.width * scale, im.height * scale)).save(out)
            self.stderr = io.BytesIO(b"50%\n100%\n")
            self.returncode = 0
        elif behavior in ("fail",):
            self.stderr = io.BytesIO(b"vkQueueSubmit failed\n")
            self.returncode = 1
        else:
            self.stderr = io.BytesIO(b"")
        self.targets = (inp, out)

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        if self.returncode is None:
            raise subprocess.TimeoutExpired(self.cmd, timeout or 0)
        return self.returncode

    def terminate(self):
        self.returncode = -15

    def kill(self):
        self.returncode = -9


def _mock_ai(monkeypatch, behavior="ok"):
    procs = []
    monkeypatch.setattr(effects, "find_realesrgan", lambda configured="": "/mock/realesrgan-ncnn-vulkan")
    monkeypatch.setattr(effects, "realesrgan_models_dir", lambda exe: None)
    monkeypatch.setattr(
        effects, "probe_vulkan_devices",
        lambda *a, **k: {"gpu_id": 0, "gpu_name": "Mock GPU", "is_cpu_only": False, "devices": []},
    )
    real_popen = subprocess.Popen

    def fake_popen(cmd, **kw):
        if isinstance(cmd, (list, tuple)) and cmd and cmd[0] == "/mock/realesrgan-ncnn-vulkan":
            p = _FakeProc(list(cmd), behavior, **kw)
            procs.append(p)
            return p
        return real_popen(cmd, **kw)

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    return procs


def _log() -> str:
    p = Settings.config_dir() / "upscaler.log"
    return p.read_text(encoding="utf-8") if p.exists() else ""


def _assert_log(*parts):
    text = _log()
    assert text, "upscaler.log was not written"
    assert re.search(r"\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} [+-]\d{4}\]", text), text
    for part in parts:
        assert part in text, text
    return text


def _watch(ed):
    status = []
    ed.status.connect(status.append)
    return status


def _assert_silent(editor, boxes, status):
    QApplication.processEvents()
    assert boxes == [], boxes
    assert not any("fail" in s.lower() or "fell back" in s.lower() or "cancel" in s.lower()
                   for s in status), status
    assert not [w for w in QApplication.topLevelWidgets()
                if isinstance(w, QProgressDialog) and w.isVisible()]


def test_ai_fallback_uses_lanczos_silently(editor, boxes, monkeypatch):
    _mock_ai(monkeypatch, "fail")
    _auto_dialog(monkeypatch, "ai", keep=True)
    status = _watch(editor)
    count = editor.scene.undo_stack.count()
    editor._enhance_effect()
    assert editor.scene.undo_stack.count() == count + 1
    _assert_silent(editor, boxes, status)
    _assert_log("AI Enhance failed (vkQueueSubmit failed)", "fell back")


def test_ai_exception_fallback_logs_traceback(editor, boxes, monkeypatch):
    _mock_ai(monkeypatch, "ok")

    def boom(*a, **k):
        raise OSError("could not launch AI")

    monkeypatch.setattr(effects, "build_realesrgan_cmd", boom)
    _auto_dialog(monkeypatch, "ai", keep=True)
    status = _watch(editor)
    count = editor.scene.undo_stack.count()
    editor._enhance_effect()
    assert editor.scene.undo_stack.count() == count + 1
    _assert_silent(editor, boxes, status)
    _assert_log("could not launch AI", "Traceback", "OSError")


def test_repeated_upscale_keep_size_ai_and_lanczos(editor, boxes, monkeypatch):
    procs = _mock_ai(monkeypatch, "ok")
    size = (editor.scene.base_image.width(), editor.scene.base_image.height())
    for mode in ("ai", "ai", "lanczos", "lanczos", "ai"):
        _auto_dialog(monkeypatch, mode, keep=True)
        editor._enhance_effect()
        QApplication.processEvents()
        assert (editor.scene.base_image.width(), editor.scene.base_image.height()) == size
    assert len(procs) == 3
    assert boxes == []
    assert _log() == ""


def test_exception_during_enhance_is_logged_silently(editor, boxes, monkeypatch):
    _auto_dialog(monkeypatch, "lanczos", keep=True)

    def boom(*a, **k):
        raise RuntimeError("simulated upscaler failure")

    monkeypatch.setitem(effects.EFFECTS, "enhance", boom)
    monkeypatch.setattr(effects, "find_realesrgan", lambda configured="": None)
    status = _watch(editor)
    before = QImage(editor.scene.base_image)
    for _ in range(2):
        editor._enhance_effect()  # must not raise; repeated presses stay silent
    assert editor.scene.base_image == before
    assert status == []
    _assert_silent(editor, boxes, status)
    text = _assert_log("simulated upscaler failure", "Traceback", "RuntimeError")
    assert text.count("simulated upscaler failure") >= 2


@pytest.mark.parametrize("failure", ["exception", "null"])
def test_ai_worker_failure_leaves_image_unchanged(editor, boxes, monkeypatch, failure):
    _mock_ai(monkeypatch, "ok")
    _auto_dialog(monkeypatch, "ai", keep=False)

    def fake(img, **kw):
        if failure == "exception":
            raise MemoryError("simulated worker out of memory")
        return QImage(), QPoint(0, 0), {"used_ai": False, "cancelled": False, "fallback_reason": ""}

    monkeypatch.setattr(effects, "enhance_upscale_detailed", fake)
    status = _watch(editor)
    before = QImage(editor.scene.base_image)
    idx = editor.scene.undo_stack.index()
    editor._enhance_effect()
    assert editor.scene.base_image == before
    assert editor.scene.undo_stack.index() == idx
    assert status == []
    _assert_silent(editor, boxes, status)
    if failure == "exception":
        _assert_log("simulated worker out of memory", "Traceback")
    else:
        _assert_log("empty image")


def _select_item(editor):
    it = ImageItem(_img(60, 40, "#e53935"))
    it.setPos(20, 20)
    uid = editor.scene.add_items([it.to_dict()], "Add")[0]
    editor.scene.clearSelection()
    editor.scene.item_by_uid(uid).setSelected(True)
    return uid


@pytest.mark.parametrize("selected", [False, True])
def test_empty_lanczos_result_is_silent(editor, boxes, monkeypatch, selected):
    if selected:
        _select_item(editor)
    _auto_dialog(monkeypatch, "lanczos", keep=True)
    monkeypatch.setattr(effects, "find_realesrgan", lambda configured="": None)
    empty = lambda *a, **k: (QImage(), QPoint(0, 0))
    monkeypatch.setattr(effects, "enhance_upscale", empty)
    monkeypatch.setitem(effects.EFFECTS, "enhance", empty)
    status = _watch(editor)
    before = QImage(editor.scene.base_image)
    items = editor.scene.elements()
    editor._enhance_effect()
    assert editor.scene.base_image == before
    assert editor.scene.elements() == items
    assert status == []
    _assert_silent(editor, boxes, status)
    _assert_log("empty image")


def test_failure_after_applying_restores_image(editor, boxes, monkeypatch):
    _auto_dialog(monkeypatch, "lanczos", keep=False)
    monkeypatch.setattr(effects, "find_realesrgan", lambda configured="": None)

    def boom():
        raise RuntimeError("fit failed")

    monkeypatch.setattr(editor.view, "fit", boom)
    status = _watch(editor)
    before = QImage(editor.scene.base_image)
    editor._enhance_effect()
    assert editor.scene.base_image == before
    assert status == []
    _assert_silent(editor, boxes, status)
    _assert_log("fit failed", "Traceback")


def test_cancel_is_silent(editor, boxes, monkeypatch):
    procs = _mock_ai(monkeypatch, "wait")
    _auto_dialog(monkeypatch, "ai", keep=True)
    status = _watch(editor)
    before = QImage(editor.scene.base_image)
    cancelled = []

    def press_cancel():
        for w in QApplication.topLevelWidgets():
            if isinstance(w, QProgressDialog) and w.isVisible():
                button = w.findChild(QPushButton)
                assert button is not None
                button.click()
                cancelled.append(True)
                return
        QTimer.singleShot(20, press_cancel)

    QTimer.singleShot(50, press_cancel)
    editor._enhance_effect()
    assert cancelled
    assert editor.scene.base_image == before
    assert status == []
    _assert_silent(editor, boxes, status)
    assert _log() == ""
    assert all(p.returncode is not None for p in procs)


def test_upscaler_log_is_capped(tmp_path, monkeypatch):
    monkeypatch.setenv("SQUIBILD_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(effects, "UPSCALER_LOG_MAX_BYTES", 2000)
    for i in range(100):
        effects.log_upscaler(f"entry {i} " + "x" * 80)
    p = tmp_path / "upscaler.log"
    assert p.stat().st_size <= 2000
    assert "entry 99 " in p.read_text(encoding="utf-8")
    assert "entry 0 " not in p.read_text(encoding="utf-8")

    # A logging failure must itself stay silent.
    def bad_path():
        raise OSError("read-only")
    monkeypatch.setattr(effects, "upscaler_log_path", bad_path)
    effects.log_upscaler("ignored")


def test_size_cap_limits_repeated_growth():
    w, h = 3000, 2000
    for _ in range(3):
        tw, th = effects._capped_target_size(w, h, 4)
        assert max(tw, th) <= effects.MAX_ENHANCE_DIM
        assert tw * th <= effects.MAX_ENHANCE_PIXELS
        w, h = tw, th


def test_empty_source_returns_null_without_raising(tmp_path, monkeypatch):
    monkeypatch.setenv("SQUIBILD_DATA_DIR", str(tmp_path))
    out, _off, info = effects.enhance_upscale_detailed(QImage(), scale=2, mode="lanczos")
    assert out.isNull()
    assert info.get("fallback_reason")
    _assert_log("source image is empty")

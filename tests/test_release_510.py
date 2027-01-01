"""Tests for public Squibild 5.1.0 features (all 8 Image features + public hygiene)."""
from __future__ import annotations

from pathlib import Path
from unittest import mock

import pytest

import squibild
from squibild.config import Settings
from squibild.library import Library, LibraryUndoStack
from squibild.library_view import (
    DEFAULT_THUMB_SIZE, THUMB_SIZE_STEPS, LibrarySidebarPanel, LibraryView,
)
from squibild.main_window import MainWindow
from squibild.qt import QApplication, QColor, QImage, QPoint, QPointF, QRect, Qt
from squibild.window_state import STATE_MAXIMIZED, STATE_NORMAL, normal_rect_for


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def _make_img(w=320, h=200, color="#ffffff") -> QImage:
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor(color))
    return img


def _make_window(tmp_path: Path, monkeypatch) -> MainWindow:
    monkeypatch.setenv("SQUIBILD_DATA_DIR", str(tmp_path))
    lib = Library(root=tmp_path)
    s = Settings()
    s.check_updates = False
    w = MainWindow(library=lib, settings=s)
    return w


# ---- Feature 1: Remembered editor window size & maximized state ----
def test_feature1_window_state_persists_and_reopens_after_capture(qapp, tmp_path, monkeypatch):
    w = _make_window(tmp_path, monkeypatch)
    try:
        w._window_state.placement = {"state": STATE_MAXIMIZED, "normal_geometry": {"x": 50, "y": 50, "w": 1100, "h": 720}}
        w._pre_capture_state = {"visible": True, "minimized": False, "active": True, "display_state": STATE_MAXIMIZED}
        w._present_after_capture()
        qapp.processEvents()
        assert w.isVisible()
        assert w.isMaximized() or bool(w.windowState() & Qt.WindowState.WindowMaximized)

        # Normal rect rescaling & off-screen fallback
        rect = normal_rect_for({"x": 99999, "y": 99999, "w": 900, "h": 600}, w)
        assert rect is not None
        assert rect.width() >= 320 and rect.height() >= 240
    finally:
        w.close()


# ---- Feature 2: Centered zoom & Ctrl+wheel pointer anchor ----
def test_feature2_centered_zoom_keeps_viewport_center_fixed(qapp, tmp_path, monkeypatch):
    w = _make_window(tmp_path, monkeypatch)
    try:
        cid = w.library.add_capture(_make_img(1600, 1200))
        w.editor.open_capture(cid)
        w.resize(1200, 800)
        w.show()
        qapp.processEvents()
        view = w.editor.view
        view.set_zoom(1.0)
        view.centerOn(800, 600)
        qapp.processEvents()
        vp_center = view.viewport().rect().center()
        before_scene = view.mapToScene(vp_center)

        view.zoom_by(1.5)
        qapp.processEvents()
        after_scene = view.mapToScene(vp_center)
        assert abs(after_scene.x() - before_scene.x()) <= 3.0
        assert abs(after_scene.y() - before_scene.y()) <= 3.0

        # Explicit anchor point (as used by Ctrl+wheel) stays anchored
        anchor = QPoint(vp_center.x() // 2, vp_center.y() // 2)
        before_ptr = view.mapToScene(anchor)
        view.set_zoom(view.zoom() * 1.25, anchor_view_pos=anchor)
        qapp.processEvents()
        after_ptr = view.mapToScene(anchor)
        assert abs(after_ptr.x() - before_ptr.x()) <= 3.0
        assert abs(after_ptr.y() - before_ptr.y()) <= 3.0
    finally:
        w.close()


# ---- Feature 3: Windows Print Screen elevated helper & installer ----
def test_feature3_win_printscreen_helper_and_installer():
    from squibild import win_printscreen_helper as helper

    assert helper.TASK_NAME == "Squibild Print Screen Helper"
    assert helper.MUTEX_NAME == "Local\\SquibildPrintScreenHelper"
    assert helper.HELPER_ARG == "--printscreen-helper"
    # Default public Print Screen setting is preserved
    s = Settings()
    assert s.capture_shortcut == "Print"

    iss = (Path(__file__).resolve().parents[1] / "packaging" / "windows" / "squibild.iss").read_text(encoding="utf-8")
    assert "PrivilegesRequired=admin" in iss
    assert "Squibild Print Screen Helper" in iss
    assert "--printscreen-helper" in iss
    assert "schtasks.exe" in iss
    assert "/RL HIGHEST" in iss
    assert "/Delete /F /TN" in iss
    assert "taskkill.exe" in iss
    assert "runasoriginaluser" in iss


# ---- Feature 4: Library right-click menus with Cut/Copy/Paste/Delete/Undo ----
def test_feature4_library_menus_cut_copy_paste_delete_undo(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("SQUIBILD_DATA_DIR", str(tmp_path))
    lib = Library(root=tmp_path)
    c1 = lib.add_capture(_make_img(), title="Shot One")
    f1 = lib.create_folder("Work")
    f2 = lib.create_folder("Archive")
    lib.create_tag("urgent")
    lib.add_tags([c1], ["urgent"])

    lv = LibraryView(lib)
    try:
        # Grid context menu has Cut, Copy, Paste, Delete, Undo
        m_grid = lv.build_grid_context_menu([c1])
        labels = [a.text() for a in m_grid.actions() if not a.isSeparator()]
        for expected in ("Cut", "Copy", "Paste", "Delete", "Undo"):
            assert any(l == expected or l.startswith(expected) for l in labels), labels

        # Sidebar folder context menu has Cut, Copy, Paste, Delete Folder, Undo
        m_fld = lv.sidebar_panel.build_context_menu(("folder", f1))
        flabels = [a.text() for a in m_fld.actions() if not a.isSeparator()]
        for expected in ("Cut", "Copy", "Paste", "Delete Folder", "Undo"):
            assert any(l == expected or l.startswith(expected) for l in flabels), flabels

        # Copy + Paste capture into f1, then Undo
        lv.copy_selected_captures([c1])
        assert lv.sidebar_panel.paste_into_folder(f1)
        assert len(lib.query(folder=f1)) == 1
        assert lv.undo_last_action()
        assert len(lib.query(folder=f1)) == 0

        # Cut + Paste capture into f2, then Undo
        lv.cut_selected_captures([c1])
        assert lv.sidebar_panel.paste_into_folder(f2)
        assert lib.get(c1)["folder_id"] == f2
        assert lv.undo_last_action()
        assert lib.get(c1)["folder_id"] is None

        # Delete capture + Undo restores it
        lv.delete_captures_undoable([c1])
        assert not lib.exists(c1)
        assert lv.undo_last_action()
        assert lib.exists(c1)

        # Delete folder + Undo restores it
        lv.sidebar_panel.delete_folder_undoable(f1)
        assert not any(f["id"] == f1 for f in lib.folders())
        assert lv.sidebar_panel.undo_last_action()
        assert any(f["id"] == f1 for f in lib.folders())

        # Delete tag + Undo restores tag & association
        lv.sidebar_panel.delete_tag_undoable("urgent")
        assert not any(t["name"] == "urgent" for t in lib.tags())
        assert lv.sidebar_panel.undo_last_action()
        assert any(t["name"] == "urgent" for t in lib.tags())
        assert "urgent" in lib.tags_for(c1)
    finally:
        lv.close()


# ---- Feature 5: Clear Folder + Undo using system Trash ----
def test_feature5_clear_folder_and_undo_via_system_trash(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("SQUIBILD_DATA_DIR", str(tmp_path))
    trash_dir = tmp_path / "fake_os_trash"
    trash_dir.mkdir()

    def fake_move(path: Path):
        dst = trash_dir / path.name
        path.rename(dst)
        return str(dst)

    def fake_restore(trashed: str | None, orig: Path):
        assert trashed is not None
        p = Path(trashed)
        orig.parent.mkdir(parents=True, exist_ok=True)
        p.rename(orig)
        return True

    monkeypatch.setattr("squibild.library_view.move_to_system_trash", fake_move)
    monkeypatch.setattr("squibild.library_view.restore_from_system_trash", fake_restore)

    lib = Library(root=tmp_path)
    f1 = lib.create_folder("Temp")
    c1 = lib.add_capture(_make_img(), title="A", folder_id=f1)
    c2 = lib.add_capture(_make_img(), title="B", folder_id=f1)

    panel = LibrarySidebarPanel(lib)
    try:
        panel.refresh(("folder", f1))
        assert panel.btn_clear_folder.isEnabled()
        assert not panel.btn_undo_clear.isEnabled()

        removed = panel.clear_selected_folder(confirm=False)
        assert removed == 2
        assert len(lib.query(folder=f1)) == 0
        assert panel.btn_undo_clear.isEnabled()

        restored = panel.undo_last_clear()
        assert restored == 2
        assert len(lib.query(folder=f1)) == 2
        assert lib.exists(c1) and lib.exists(c2)
        assert not panel.btn_undo_clear.isEnabled()
    finally:
        panel.close()


# ---- Feature 6: Library thumbnail - / + buttons & persistence ----
def test_feature6_thumbnail_size_buttons_and_persistence(qapp, tmp_path, monkeypatch):
    w = _make_window(tmp_path, monkeypatch)
    try:
        lv = w.library_view
        assert lv.thumb_size == DEFAULT_THUMB_SIZE
        lv.increase_thumb_size()
        assert lv.thumb_size == THUMB_SIZE_STEPS[THUMB_SIZE_STEPS.index(DEFAULT_THUMB_SIZE) + 1]
        assert w.settings.library_thumb_size == lv.thumb_size

        lv.decrease_thumb_size()
        assert lv.thumb_size == DEFAULT_THUMB_SIZE
        assert w.settings.library_thumb_size == DEFAULT_THUMB_SIZE
    finally:
        w.close()


# ---- Feature 7: Flatten text while inline editor is open + draw over it + Undo ----
def test_feature7_flatten_open_inline_text_and_draw_over_and_undo(qapp, tmp_path, monkeypatch):
    w = _make_window(tmp_path, monkeypatch)
    try:
        cid = w.library.add_capture(_make_img(400, 300, "#ffffff"))
        w.editor.open_capture(cid)
        w.show()
        qapp.processEvents()
        sc = w.editor.scene
        view = w.editor.view

        # Add a text item and open its inline editor
        from squibild.items import item_from_dict
        item = item_from_dict({"kind": "text", "text": "Hello 5.1.0", "x": 80.0, "y": 80.0, "font_size": 24, "stroke": "#111111"})
        sc.addItem(item)
        assert view.start_inline_edit(item.uid) is True
        assert view._inline_editor is not None
        view._inline_editor.setPlainText("Burned Text")

        # Flatten while inline editor is still open: must not crash, must close editor & burn text
        assert sc.flatten() is True
        assert view._inline_editor is None
        assert len(sc.annotation_items()) == 0

        # Pixels should now contain non-white text pixels
        img = sc.base_image
        non_white = 0
        for x in range(60, 260, 2):
            for y in range(60, 140, 2):
                if img.pixelColor(x, y) != QColor("#ffffff"):
                    non_white += 1
        assert non_white > 10, "Flattened text should be burned into the base image"

        # Drawing over the flattened result works like any other image
        sc.set_tool("draw")
        d = item_from_dict({"kind": "freehand", "points": [[80.0, 80.0], [140.0, 110.0]], "stroke": "#ff0000", "width": 4.0})
        sc.addItem(d)
        assert len(sc.annotation_items()) == 1

        # Undo removes the draw item (or undo flatten restores editable text)
        sc.removeItem(d)
        sc.undo_stack.undo()
        assert len(sc.annotation_items()) == 1
        assert sc.annotation_items()[0].text == "Burned Text"
    finally:
        w.close()


# ---- Feature 8: Restyled top bar & Library sidebar ----
def test_feature8_top_bar_sidebar_and_public_hygiene(qapp, tmp_path, monkeypatch):
    w = _make_window(tmp_path, monkeypatch)
    try:
        assert w.top_bar is not None
        assert w.context_scroll is not None
        assert w.sidebar_panel.brand_name.text() == "Squibild"
        assert w.sidebar_panel.btn_new_folder.text() == "New Folder"
        assert w.sidebar_panel.btn_new_tag.text() == "New Tag"
        assert w.sidebar_panel.btn_clear_folder.text() == "Clear Folder"
        assert w.sidebar_panel.btn_undo_clear.text() == "Undo"
        # No app switcher exists on public Squibild
        assert not hasattr(w, "app_switcher")
        assert not hasattr(w.top_bar, "switcher")

        # 5.0.7-5.0.9 features still present
        assert hasattr(w, "sidebar_edge_rail")
        assert hasattr(w.sidebar_panel, "btn_collapse")
        assert hasattr(w.sidebar_panel, "back_to_editor_btn")
        assert hasattr(w.editor, "tray_edge_rail")

        # Public hygiene: keep unrelated product references out of squibild/*.py
        import hashlib
        pkg_dir = Path(squibild.__file__).resolve().parent
        forbidden = [
            (12, 'Sq', 'cdeddd178bb6c56c3651ef4d4e1f9177f8967bf377f5ba7036cbb38c64069204'),
            (9, 'Pr', '3e19b3da197f5a3d39e3ba87ac08faa62b841bc9fa9b136ba516442b561c2d31'),
            (11, 'Ap', 'fb0808a34100fb36a3004e4a446d163ae9a4f0aca9e08507d31a1d54e4c662f8'),
            (13, 'vi', 'e2c2e10be47b6142a6d253d3c3150bd9ce23f6c8b76b6e2655d3783ccc4181b0'),
            (22, 'Cl', '8fd83d67d1cd8c7964170af473b9d033a793defbf070dccfd8c62fef8bfe6359'),
            (7, 'Ab', '7d752a76e4beb495ccbf3f4d7adaa8eebe5d6736a95ddc65e98fd396df173a16'),
        ]
        prefixes = {entry[1] for entry in forbidden}
        for pyf in sorted(pkg_dir.glob('*.py')):
            txt = pyf.read_text(encoding='utf-8')
            positions = {prefix: [] for prefix in prefixes}
            for i in range(len(txt) - 1):
                pair = txt[i:i + 2]
                if pair in positions:
                    positions[pair].append(i)
            for size, prefix, digest in forbidden:
                for i in positions[prefix]:
                    candidate = txt[i:i + size].encode('utf-8')
                    assert hashlib.sha256(candidate).hexdigest() != digest, 'Unexpected product reference in ' + pyf.name
    finally:
        w.close()

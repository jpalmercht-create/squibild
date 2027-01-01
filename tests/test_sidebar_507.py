"""Squibild 5.0.7: centered collapse/expand handle for the Library sidebar, the
'Open Library' <-> 'Back to Editor' top button toggle, and the larger-camera teal icon."""
from __future__ import annotations

from pathlib import Path

from squibild.qt import QColor, QImage
from squibild.library import Library
from squibild.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[1]


def _img(w=240, h=160, color="#28599f") -> QImage:
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor(color))
    return img


def _window(library):
    w = MainWindow(library, None)
    w.resize(1200, 800)
    w.show()
    return w


# ------------------------------------------------------------------ top button toggle
def test_top_button_reads_open_library_in_editor_and_back_to_editor_in_library(qapp, data_dir):
    lib = Library()
    lib.add_capture(_img())
    w = _window(lib)
    try:
        btn = w.sidebar_panel.back_to_editor_btn
        qapp.processEvents()
        assert w.stack.currentWidget() is w.editor
        assert btn.text() == "Open Library"
        assert btn.isVisible()

        btn.click()
        qapp.processEvents()
        assert w.stack.currentWidget() is w.library_view
        assert w.act_library.isChecked()
        assert btn.text() == "Back to Editor"

        btn.click()
        qapp.processEvents()
        assert w.stack.currentWidget() is w.editor
        assert w.act_editor.isChecked()
        assert btn.text() == "Open Library"
    finally:
        w.close()
        lib.close()


def test_open_library_shows_all_captures(qapp, data_dir):
    lib = Library()
    a = lib.add_capture(_img())
    b = lib.add_capture(_img(color="#aa3355"))
    fid = lib.create_folder("Shots")
    lib.set_folder([a], fid)
    w = _window(lib)
    try:
        # Browse a folder first, go back to the Editor, then use Open Library
        w._on_sidebar_filter(("folder", fid))
        qapp.processEvents()
        assert w.library_view.filter == ("folder", fid)
        w.sidebar_panel.back_to_editor_btn.click()
        qapp.processEvents()
        assert w.stack.currentWidget() is w.editor
        assert w.sidebar_panel.back_to_editor_btn.text() == "Open Library"

        w.sidebar_panel.back_to_editor_btn.click()
        qapp.processEvents()
        assert w.stack.currentWidget() is w.library_view
        assert w.library_view.filter == ("date", "all")
        assert w.library_view.grid.count() == 2
        assert "All Captures" in w.library_view.heading.text()
        assert w.sidebar_panel.back_to_editor_btn.text() == "Back to Editor"
        assert a != b
    finally:
        w.close()
        lib.close()


def test_view_menu_switches_keep_top_button_in_sync(qapp, data_dir):
    lib = Library()
    lib.add_capture(_img())
    w = _window(lib)
    try:
        btn = w.sidebar_panel.back_to_editor_btn
        w.act_library.trigger()
        qapp.processEvents()
        assert w.stack.currentWidget() is w.library_view
        assert btn.text() == "Back to Editor"
        w.act_editor.trigger()
        qapp.processEvents()
        assert w.stack.currentWidget() is w.editor
        assert btn.text() == "Open Library"
        # Opening a capture from the Library grid returns to the Editor
        w.show_library()
        w.open_in_editor(lib.recent(1)[0]["id"])
        qapp.processEvents()
        assert btn.text() == "Open Library"
    finally:
        w.close()
        lib.close()


# ------------------------------------------------------------------ collapse / expand handle
def test_centered_collapse_handle_on_sidebar_edge(qapp, data_dir):
    lib = Library()
    w = _window(lib)
    try:
        sp = w.sidebar_panel
        h = sp.btn_collapse
        qapp.processEvents()
        assert not w.sidebar_collapsed
        assert sp.isVisible()
        assert h.isVisible()
        assert h.parentWidget() is sp
        # On the edge facing the workspace (left edge of the right-hand sidebar)
        assert h.geometry().left() == 0
        assert h.geometry().right() < sp.width() / 2
        # Vertically centered on the sidebar
        center = h.geometry().center().y()
        assert abs(center - sp.height() / 2) <= 2, (center, sp.height())
        assert h.height() > h.width() * 2          # tall, narrow vertical handle
        # Still centered after the window is resized
        w.resize(1100, 640)
        qapp.processEvents()
        assert abs(h.geometry().center().y() - sp.height() / 2) <= 2
        assert not w.sidebar_edge_rail.isVisible()
    finally:
        w.close()
        lib.close()


def test_collapse_and_expand_sidebar_with_edge_handles(qapp, data_dir):
    lib = Library()
    w = _window(lib)
    try:
        qapp.processEvents()
        before = w.splitter.sizes()
        w.sidebar_panel.btn_collapse.click()
        qapp.processEvents()
        assert w.sidebar_collapsed
        assert not w.sidebar_panel.isVisible()
        assert w.sidebar_edge_rail.isVisible()
        ex = w.btn_expand_sidebar
        assert ex.isVisible()
        rail = w.sidebar_edge_rail
        assert abs(ex.geometry().center().y() - rail.height() / 2) <= 2
        # Workspace grows when the sidebar is collapsed
        assert w.stack.width() > before[0]

        ex.click()
        qapp.processEvents()
        assert not w.sidebar_collapsed
        assert w.sidebar_panel.isVisible()
        assert not w.sidebar_edge_rail.isVisible()
        assert w.sidebar_panel.btn_collapse.isVisible()
        assert abs(w.splitter.sizes()[1] - before[1]) <= 4

        # Works the same from the Library view, and the top button keeps its state
        w.show_library()
        qapp.processEvents()
        w.toggle_sidebar()
        qapp.processEvents()
        assert w.sidebar_collapsed and w.sidebar_edge_rail.isVisible()
        w.toggle_sidebar()
        qapp.processEvents()
        assert not w.sidebar_collapsed and w.sidebar_panel.isVisible()
        assert w.sidebar_panel.back_to_editor_btn.text() == "Back to Editor"
    finally:
        w.close()
        lib.close()


def test_open_library_expands_collapsed_sidebar(qapp, data_dir):
    lib = Library()
    lib.add_capture(_img())
    w = _window(lib)
    try:
        w.set_sidebar_collapsed(True)
        qapp.processEvents()
        assert w.sidebar_collapsed
        # Collapsed: the rail's expand handle is still reachable; expand, then Open Library
        w.btn_expand_sidebar.click()
        qapp.processEvents()
        w.sidebar_panel.back_to_editor_btn.click()
        qapp.processEvents()
        assert w.stack.currentWidget() is w.library_view
        assert w.sidebar_panel.isVisible()
    finally:
        w.close()
        lib.close()


# ------------------------------------------------------------------ icon
def test_larger_camera_teal_icon_is_transparent_and_keeps_white_eye():
    for name in ["squibild/logo.png", "snap/gui/icon.png"] + [
            f"assets/squibild-{s}.png" for s in (16, 24, 32, 48, 64, 128, 256, 512)]:
        img = QImage(str(ROOT / name)).convertToFormat(QImage.Format.Format_ARGB32)
        assert not img.isNull(), name
        for x, y in ((0, 0), (img.width() - 1, 0), (0, img.height() - 1), (img.width() - 1, img.height() - 1)):
            assert img.pixelColor(x, y).alpha() <= 4, (name, x, y)
    logo = QImage(str(ROOT / "squibild" / "logo.png")).convertToFormat(QImage.Format.Format_ARGB32)
    # White eye (upper-right face) stays opaque white
    eye = [logo.pixelColor(x, y) for x in range(370, 410, 2) for y in range(160, 180, 2)]
    assert any(c.alpha() == 255 and c.red() > 235 and c.green() > 235 and c.blue() > 235 for c in eye)
    # Pocket between the tail and the ear is transparent (background removed there too)
    assert logo.pixelColor(260, 200).alpha() <= 8, logo.pixelColor(260, 200).alpha()
    assert (ROOT / "assets" / "squibild.svg").read_text() == (ROOT / "data" / "squibild.svg").read_text()


def test_version_is_5_0_7():
    import squibild
    assert squibild.__version__ == "5.1.0"

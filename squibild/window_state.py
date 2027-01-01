"""Remember the capture editor's window size, position and maximized state.

The editor preserves the last placement chosen by the user (maximized, full
screen, or a normal size and position) across captures and app restarts.
Placements are stored in Qt logical pixels along with the screen name and
logical dimensions so normal sizes rescale when monitor scaling changes and fall
back cleanly when a monitor is disconnected.
"""
from __future__ import annotations

import sys
import weakref

from .qt import (
    QApplication, QCursor, QDockWidget, QEvent, QObject, QRect,
    QStatusBar, Qt, QTimer, QToolBar, is_deleted,
)

STATE_MAXIMIZED = "maximized"
STATE_FULLSCREEN = "fullscreen"
STATE_NORMAL = "normal"


def _screens():
    app = QApplication.instance()
    return list(app.screens()) if app is not None else []


def _screen_by_name(name: str):
    for s in _screens():
        if s.name() == name:
            return s
    return None


def _fallback_screen(win=None):
    try:
        s = QApplication.screenAt(QCursor.pos())
    except Exception:
        s = None
    if s is None and win is not None:
        try:
            s = win.screen()
        except Exception:
            s = None
    if s is None:
        s = QApplication.primaryScreen()
    return s


def _visible_enough(rect: QRect) -> bool:
    for s in _screens():
        inter = s.availableGeometry().intersected(rect)
        if inter.width() >= 120 and inter.height() >= 60:
            return True
    return False


def normal_rect_for(data: dict, win=None) -> QRect | None:
    """Return a saved normal geometry adjusted for screen/DPI changes, or None."""
    if not isinstance(data, dict):
        return None
    if isinstance(data.get("normal_geometry"), dict):
        data = data["normal_geometry"]
    try:
        x, y = int(data["x"]), int(data["y"])
        w, h = int(data["w"]), int(data["h"])
    except (KeyError, TypeError, ValueError):
        return None
    if w < 200 or h < 150:
        return None
    rect = QRect(x, y, w, h)
    saved_screen = _screen_by_name(str(data.get("screen") or ""))
    if saved_screen is not None:
        sg = saved_screen.geometry()
        try:
            old_w = int(data.get("screen_w") or sg.width())
            old_h = int(data.get("screen_h") or sg.height())
        except (TypeError, ValueError):
            old_w, old_h = sg.width(), sg.height()
        if old_w > 0 and old_h > 0 and (old_w != sg.width() or old_h != sg.height()):
            fx, fy = sg.width() / old_w, sg.height() / old_h
            rect = QRect(
                sg.x() + int(round((x - sg.x()) * fx)),
                sg.y() + int(round((y - sg.y()) * fy)),
                int(round(w * fx)),
                int(round(h * fy)),
            )
    if _visible_enough(rect):
        scr = QApplication.screenAt(rect.center()) or saved_screen
        if scr is not None:
            avail = scr.availableGeometry()
            nw = min(rect.width(), avail.width())
            nh = min(rect.height(), avail.height())
            nx = min(max(rect.x(), avail.left()), avail.right() - nw + 1)
            ny = min(max(rect.y(), avail.top()), avail.bottom() - nh + 1)
            rect = QRect(nx, ny, nw, nh)
        return rect
    scr = _fallback_screen(win)
    if scr is None:
        return rect
    avail = scr.availableGeometry()
    nw = min(rect.width(), max(320, avail.width() - 40))
    nh = min(rect.height(), max(240, avail.height() - 40))
    return QRect(
        avail.left() + max(0, (avail.width() - nw) // 2),
        avail.top() + max(0, (avail.height() - nh) // 2),
        nw,
        nh,
    )


def _windows_is_zoomed(win) -> bool:
    if sys.platform != "win32" or win.windowHandle() is None:
        return False
    try:
        import ctypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.IsZoomed.argtypes = [ctypes.c_void_p]
        user32.IsZoomed.restype = ctypes.c_int
        return bool(user32.IsZoomed(int(win.winId())))
    except Exception:
        return False


def current_display_state(win) -> str:
    """Return STATE_FULLSCREEN, STATE_MAXIMIZED, or STATE_NORMAL for *win*."""
    if win.isFullScreen():
        return STATE_FULLSCREEN
    if win.isMaximized() or _windows_is_zoomed(win):
        return STATE_MAXIMIZED
    return STATE_NORMAL


def _capture_normal_geometry(win) -> dict | None:
    try:
        g = win.normalGeometry()
    except Exception:
        g = win.geometry()
    if g.width() < 200 or g.height() < 150:
        g = win.geometry()
    if g.width() < 200 or g.height() < 150:
        return None
    scr = None
    try:
        scr = win.screen()
    except Exception:
        pass
    if scr is None:
        scr = QApplication.screenAt(g.center()) or QApplication.primaryScreen()
    entry = {"x": int(g.x()), "y": int(g.y()), "w": int(g.width()), "h": int(g.height())}
    if scr is not None:
        sg = scr.geometry()
        entry["screen"] = scr.name()
        entry["screen_w"] = int(sg.width())
        entry["screen_h"] = int(sg.height())
    return entry


def _force_layout_fill(win) -> None:
    """Ensure central widgets and layouts refill a newly maximized window."""
    if is_deleted(win):
        return
    try:
        cw = win.centralWidget()
        if cw is not None:
            cw.updateGeometry()
            if cw.layout() is not None:
                cw.layout().invalidate()
                cw.layout().activate()
        if win.layout() is not None:
            win.layout().invalidate()
            win.layout().activate()
        win.updateGeometry()
        top_bar = getattr(win, "top_bar", None)
        if top_bar is not None and hasattr(top_bar, "sync"):
            top_bar.sync()
    except Exception:
        pass


def _apply_state_after_show(win, state: str) -> None:
    """Apply maximized/fullscreen state *after* show() so contents fill the window."""
    if is_deleted(win):
        return
    if state == STATE_FULLSCREEN:
        win.showFullScreen()
        QTimer.singleShot(0, lambda w=win: _force_layout_fill(w))
    elif state == STATE_MAXIMIZED:
        # Never call showNormal() first; maximize directly on the visible window.
        win.setWindowState((win.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowMaximized)
        win.showMaximized()
        QTimer.singleShot(0, lambda w=win: _force_layout_fill(w))
        QTimer.singleShot(50, lambda w=win: _force_layout_fill(w))
    else:
        if win.isMinimized():
            win.setWindowState(win.windowState() & ~Qt.WindowState.WindowMinimized)
        win.show()
        QTimer.singleShot(0, lambda w=win: _force_layout_fill(w))


class EditorWindowStateTracker(QObject):
    """Tracks and persists a MainWindow's placement without interfering with captures."""

    def __init__(self, win, settings):
        super().__init__(win)
        self._win_ref = weakref.ref(win)
        self.settings = settings
        self.placement: dict = dict(getattr(settings, "editor_window_state", None) or {})
        self._restoring = False
        self._in_capture = False
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(250)
        self._save_timer.timeout.connect(self.flush)
        win.installEventFilter(self)

    @property
    def win(self):
        return self._win_ref()

    def cleanup(self) -> None:
        self._save_timer.stop()
        w = self.win
        if w is not None and not is_deleted(w):
            try:
                w.removeEventFilter(self)
            except Exception:
                pass

    def begin_capture(self) -> str:
        """Record the window's display state right before hiding for a capture."""
        state = current_display_state(self.win)
        self._record_from_window(explicit_state=state)
        self._in_capture = True
        return state

    def end_capture(self) -> None:
        self._in_capture = False

    def _record_from_window(self, explicit_state: str | None = None) -> None:
        if self._restoring or self._in_capture or is_deleted(self.win):
            return
        if not self.win.isVisible() or self.win.isMinimized():
            return
        state = explicit_state or current_display_state(self.win)
        self.placement["state"] = state
        if state == STATE_NORMAL:
            ng = _capture_normal_geometry(self.win)
            if ng is not None:
                self.placement["normal_geometry"] = ng
        elif "normal_geometry" not in self.placement:
            ng = _capture_normal_geometry(self.win)
            if ng is not None:
                self.placement["normal_geometry"] = ng
        self.settings.editor_window_state = dict(self.placement)
        self._save_timer.start()

    def flush(self) -> None:
        if is_deleted(self.win):
            return
        self.settings.editor_window_state = dict(self.placement)
        try:
            self.settings.save()
        except Exception:
            pass

    def eventFilter(self, obj, ev):
        if obj is self.win and not self._restoring and not self._in_capture:
            t = ev.type()
            if t in (QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.WindowStateChange):
                self._record_from_window()
        return False

    def show_initial(self) -> None:
        """Show the window on startup using the saved placement (if any)."""
        self._restoring = True
        try:
            state = self.placement.get("state") or STATE_NORMAL
            rect = normal_rect_for(self.placement, self.win)
            if rect is not None:
                self.win.setGeometry(rect)
            self.win.show()
            if state in (STATE_MAXIMIZED, STATE_FULLSCREEN):
                _apply_state_after_show(self.win, state)
        finally:
            QTimer.singleShot(80, self._clear_restoring)

    def reopen_after_capture(self, display_state: str | None, *, wayland_remap: bool = False) -> None:
        """Restore the window after a capture or cancel without shrinking maximized contents."""
        self._restoring = True
        self._in_capture = False
        try:
            state = display_state or self.placement.get("state") or STATE_NORMAL
            if wayland_remap and self.win.isVisible():
                self.win.hide()
            if state in (STATE_MAXIMIZED, STATE_FULLSCREEN):
                if not self.win.isVisible():
                    self.win.show()
                _apply_state_after_show(self.win, state)
            else:
                if self.win.isMinimized():
                    self.win.setWindowState(self.win.windowState() & ~Qt.WindowState.WindowMinimized)
                self.win.show()
                QTimer.singleShot(0, lambda w=self.win: _force_layout_fill(w))
        finally:
            QTimer.singleShot(80, self._clear_restoring)

    def _clear_restoring(self) -> None:
        self._restoring = False

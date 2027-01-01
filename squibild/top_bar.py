"""Full-width top bar (editor tools + Squibild brand left of sidebar) and scrolling option bar."""
from __future__ import annotations

import weakref

from .qt import (
    QEvent, QFrame, QHBoxLayout, QScrollArea, QSize, QSizePolicy,
    Qt, QTimer, QToolButton, is_deleted,
)


class TopBar(QFrame):
    """Full-width top bar placing the logo and 'Squibild' brand left of the Library sidebar."""

    def __init__(self, window):
        super().__init__()
        self._win_ref = weakref.ref(window)
        self.setObjectName("TopBar")
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.ribbon = window.editor.ribbon
        window.editor.layout().removeWidget(self.ribbon)
        self.ribbon.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        pol = self.ribbon.sizePolicy()
        pol.setRetainSizeWhenHidden(True)
        self.ribbon.setSizePolicy(pol)
        lay.addWidget(self.ribbon, 1)

        sp = window.sidebar_panel
        self.brand = sp.brand_header
        sp.layout().removeWidget(self.brand)
        self.brand.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        self.brand.layout().setContentsMargins(4, 0, 12, 0)
        if self.brand.layout().count() > 2:
            item = self.brand.layout().takeAt(2)
            del item
        sp.brand_name.setWordWrap(False)
        sp.brand_name.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        lay.addWidget(self.brand, 0, Qt.AlignmentFlag.AlignVCenter)

        # Spacer matching the open Library sidebar width so the brand sits just to its left.
        self.sidebar_spacer = QFrame()
        self.sidebar_spacer.setObjectName("TopBarSidebarSpacer")
        self.sidebar_spacer.setFixedWidth(0)
        lay.addWidget(self.sidebar_spacer)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self.sync)
        self._watched = [weakref.ref(o) for o in (window, window.splitter, sp, sp.brand_name, self.ribbon)]
        for obj in (window, window.splitter, sp, sp.brand_name, self.ribbon):
            obj.installEventFilter(self)
        window.splitter.splitterMoved.connect(self._on_splitter_moved)
        self.sync()

    @property
    def win(self):
        return self._win_ref()

    def cleanup(self):
        self._timer.stop()
        for ref in getattr(self, "_watched", ()):
            o = ref()
            if o is not None and not is_deleted(o):
                try:
                    o.removeEventFilter(self)
                except Exception:
                    pass

    def _on_splitter_moved(self, *_):
        self.schedule()

    def schedule(self):
        if not is_deleted(self) and not is_deleted(self._timer):
            self._timer.start()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.schedule()

    def eventFilter(self, obj, ev):
        if is_deleted(self):
            return False
        if ev.type() in (
            QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.Show,
            QEvent.Type.Hide, QEvent.Type.LayoutRequest,
            QEvent.Type.FontChange, QEvent.Type.StyleChange,
        ):
            self.schedule()
        return False

    def sync(self):
        if is_deleted(self):
            return
        w = self.win
        if w is None or is_deleted(w):
            return
        sp = w.sidebar_panel
        if is_deleted(sp):
            return
        name = sp.brand_name
        logo = sp.brand_logo
        name.ensurePolished()
        text_w = max(name.sizeHint().width(), name.fontMetrics().horizontalAdvance(name.text()))
        name.setFixedWidth(text_w + 6)
        bl = self.brand.layout()
        m = bl.contentsMargins()
        self.brand.setFixedWidth(m.left() + logo.width() + bl.spacing() + name.width() + m.right())

        dpr = float(logo.devicePixelRatioF() or 1.0)
        pm = logo.pixmap()
        if pm is not None and not pm.isNull() and abs(pm.devicePixelRatio() - dpr) > 0.01:
            from .icons import app_logo_pixmap
            pm = app_logo_pixmap(int(round(logo.width() * dpr)))
            pm.setDevicePixelRatio(dpr)
            logo.setPixmap(pm)

        spacer_w = 0
        if not w.sidebar_collapsed and sp.isVisible() and w.isAncestorOf(self):
            left = (
                sp.mapTo(w, sp.rect().topLeft()).x()
                - self.mapTo(w, self.rect().topLeft()).x()
            )
            if 0 < left < self.width():
                spacer_w = max(0, self.width() - left)
        if self.sidebar_spacer.width() != spacer_w:
            self.sidebar_spacer.setFixedWidth(spacer_w)

        for action in self.ribbon.actions():
            btn = self.ribbon.widgetForAction(action)
            if isinstance(btn, QToolButton):
                btn.ensurePolished()
                full = btn.sizeHint().width()
                if full > 0 and btn.minimumWidth() != full:
                    btn.setMinimumWidth(full)

        h = max(self.ribbon.sizeHint().height(), self.brand.sizeHint().height() + 6)
        if self.height() != h or self.minimumHeight() != h:
            self.setFixedHeight(h)

    def set_tools_visible(self, visible: bool):
        if not is_deleted(self.ribbon):
            self.ribbon.setVisible(visible)


class ContextOptionsScroll(QScrollArea):
    """Wrap contextual tool option rows so they scroll horizontally in narrow windows."""

    def __init__(self, editor):
        super().__init__()
        self.stack = editor.context_stack
        self.setObjectName("ContextOptionsScroll")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.viewport().setAutoFillBackground(False)
        self.setStyleSheet("QScrollArea#ContextOptionsScroll { background: transparent; border: 0; }")
        lay = editor.context_frame.layout()
        lay.removeWidget(self.stack)
        self.setWidget(self.stack)
        self.stack.setAutoFillBackground(False)
        lay.addWidget(self)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.stack.currentChanged.connect(self.update_height)
        self.horizontalScrollBar().rangeChanged.connect(self.update_height)
        self.update_height()

    def minimumSizeHint(self):
        return QSize(0, self.height() if self.height() > 0 else 32)

    def sizeHint(self):
        return QSize(0, self._desired_height())

    def _needed_width(self):
        cur = self.stack.currentWidget()
        return cur.minimumSizeHint().width() if cur is not None else 0

    def _desired_height(self):
        h = self.stack.sizeHint().height()
        if self.width() > 0 and self._needed_width() > self.width():
            h += self.horizontalScrollBar().sizeHint().height()
        return h

    def update_height(self, *_):
        if is_deleted(self) or is_deleted(self.stack):
            return
        cur = self.stack.currentWidget()
        if cur is not None:
            self.stack.setMinimumWidth(max(0, cur.minimumSizeHint().width()))
        h = self._desired_height()
        if self.minimumHeight() != h or self.maximumHeight() != h:
            self.setFixedHeight(h)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.update_height()

    def showEvent(self, ev):
        super().showEvent(ev)
        self.update_height()

"""Library sidebar (Dates / Folders / Tags) + searchable thumbnail grid + inspector."""
from __future__ import annotations

import calendar
import json
import shutil
import uuid
from pathlib import Path

from .qt import qt_exec, event_point, QMimeData, QSize, Qt, pyqtSignal
from .qt import QIcon, QPixmap
from .qt import (
    QAbstractItemView, QComboBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem,
    QMenu, QMessageBox, QPushButton, QSplitter, QToolButton, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from .canvas import copy_image_to_clipboard
from .icons import app_logo_pixmap, icon
from .library import LibraryUndoStack
from .system_trash import move_to_system_trash, restore_from_system_trash

BRAND_LOGO_SIZE = 44

MIME = "application/x-snagpak-capture-ids"
ROLE = Qt.ItemDataRole.UserRole

THUMB_SIZE_STEPS = (120, 160, 200, 260, 320)
DEFAULT_THUMB_SIZE = 200


def clamp_thumb_size(width: int) -> int:
    try:
        w = int(width)
    except (TypeError, ValueError):
        return DEFAULT_THUMB_SIZE
    return min(THUMB_SIZE_STEPS, key=lambda s: abs(s - w))


def thumb_dimensions(width: int) -> tuple[int, int]:
    w = clamp_thumb_size(width)
    h = int(round(w * 130 / 200))
    return w, h


class CaptureGrid(QListWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setViewMode(QListView.ViewMode.IconMode)
        self._thumb_width = DEFAULT_THUMB_SIZE
        self.set_thumbnail_size(DEFAULT_THUMB_SIZE)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMovement(QListView.Movement.Static)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.setWordWrap(True)
        self.setSpacing(6)
        self.setObjectName("LibraryGrid")

    def mimeData(self, items):
        md = QMimeData()
        md.setData(MIME, json.dumps([i.data(ROLE) for i in items]).encode())
        return md

    def set_thumbnail_size(self, width: int) -> int:
        w, h = thumb_dimensions(width)
        self._thumb_width = w
        self.setIconSize(QSize(w, h))
        self.setGridSize(QSize(w + 24, h + 48))
        return w

    @property
    def thumbnail_size(self) -> int:
        return self._thumb_width

    def mimeTypes(self):
        return [MIME]


class Sidebar(QTreeWidget):
    dropped = pyqtSignal(list, object)   # capture ids, folder id (None = unfiled)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)
        self.setIndentation(14)
        self.setObjectName("LibrarySidebar")

    def dragEnterEvent(self, e):
        e.acceptProposedAction() if e.mimeData().hasFormat(MIME) else e.ignore()

    def dragMoveEvent(self, e):
        it = self.itemAt(event_point(e))
        d = it.data(0, ROLE) if it else None
        if d and d[0] == "folder":
            e.acceptProposedAction()
        else:
            e.ignore()

    def dropEvent(self, e):
        it = self.itemAt(event_point(e))
        d = it.data(0, ROLE) if it else None
        if d and d[0] == "folder" and e.mimeData().hasFormat(MIME):
            ids = json.loads(bytes(e.mimeData().data(MIME)).decode())
            self.dropped.emit(ids, None if d[1] == "unfiled" else d[1])
            e.acceptProposedAction()


class LibrarySidebarPanel(QFrame):
    """Persistent right Library sidebar with Dates, Folders (nested) and Tags."""

    filter_selected = pyqtSignal(object)   # ("date"|"folder"|"tag", value)
    changed = pyqtSignal()
    status = pyqtSignal(str)
    editor_requested = pyqtSignal()        # "Back to Editor" button at the top of the sidebar
    open_library_requested = pyqtSignal()  # same button reads "Open Library" while in the Editor
    collapse_requested = pyqtSignal()      # centered edge handle collapses the sidebar

    def __init__(self, library, parent=None, *, undo_stack: LibraryUndoStack | None = None,
                 clipboard: dict | None = None):
        super().__init__(parent)
        self.setObjectName("MediaSidebar")
        self.library = library
        self.undo_stack = undo_stack if undo_stack is not None else LibraryUndoStack()
        self.clipboard = clipboard if clipboard is not None else {"kind": None, "mode": None, "ids": []}
        self.current_filter = ("date", "all")
        self.setMinimumWidth(190)
        self.setMaximumWidth(320)

        # Compact brand header (squirrel logo + "Squibild"); MainWindow lifts it onto TopBar
        brand = QWidget()
        brand.setObjectName("SidebarBrand")
        bl = QHBoxLayout(brand)
        bl.setContentsMargins(4, 0, 12, 0)
        bl.setSpacing(8)
        self.brand_logo = QLabel()
        self.brand_logo.setObjectName("SidebarBrandLogo")
        self.brand_logo.setFixedSize(BRAND_LOGO_SIZE, BRAND_LOGO_SIZE)
        self.brand_logo.setScaledContents(False)
        self.brand_logo.setPixmap(app_logo_pixmap(BRAND_LOGO_SIZE))
        bl.addWidget(self.brand_logo)
        self.brand_name = QLabel("Squibild")
        self.brand_name.setObjectName("SidebarBrandName")
        bl.addWidget(self.brand_name)
        bl.addStretch(1)
        self.brand_header = brand

        col = QVBoxLayout(self)
        col.setContentsMargins(10, 6, 8, 6)
        col.setSpacing(5)
        col.addWidget(brand)

        # Top mode toggle button: "Open Library" in Editor, "Back to Editor" in Library
        self._in_library_mode = False
        self.back_to_editor_btn = QPushButton(icon("library"), "Open Library")
        self.back_to_editor_btn.setObjectName("BackToEditorButton")
        self.back_to_editor_btn.setToolTip("Open All Captures in the Library")
        self.back_to_editor_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back_to_editor_btn.clicked.connect(self._on_top_toggle_clicked)
        col.addWidget(self.back_to_editor_btn)

        # Compact header: Library label + New Folder / New Tag / Refresh buttons
        hdr = QHBoxLayout()
        hdr.setContentsMargins(0, 2, 0, 0)
        hdr.setSpacing(4)
        self.title_lbl = QLabel("Library")
        self.title_lbl.setObjectName("PanelSectionTitle")
        hdr.addWidget(self.title_lbl)
        hdr.addStretch(1)

        self.btn_new_folder = QToolButton()
        self.btn_new_folder.setObjectName("SidebarHeaderBtn")
        self.btn_new_folder.setText("New Folder")
        self.btn_new_folder.setToolTip("Create a new folder")
        self.btn_new_folder.clicked.connect(self._on_new_folder_clicked)
        hdr.addWidget(self.btn_new_folder)

        self.btn_new_tag = QToolButton()
        self.btn_new_tag.setObjectName("SidebarHeaderBtn")
        self.btn_new_tag.setText("New Tag")
        self.btn_new_tag.setToolTip("Create a new tag")
        self.btn_new_tag.clicked.connect(self.new_tag)
        hdr.addWidget(self.btn_new_tag)

        self.btn_refresh = QToolButton()
        self.btn_refresh.setObjectName("SidebarHeaderBtn")
        self.btn_refresh.setText("↻")
        self.btn_refresh.setToolTip("Refresh library")
        self.btn_refresh.clicked.connect(self._on_refresh_clicked)
        hdr.addWidget(self.btn_refresh)
        col.addLayout(hdr)

        self.tree = Sidebar()
        self.tree.itemClicked.connect(self._on_item_clicked)
        self.tree.dropped.connect(self._on_drop)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        col.addWidget(self.tree, 1)

        # Bottom action row: Clear Folder + Undo (moves shown items to system Trash)
        bottom = QHBoxLayout()
        bottom.setContentsMargins(2, 2, 2, 2)
        bottom.setSpacing(4)
        self.btn_clear_folder = QToolButton()
        self.btn_clear_folder.setObjectName("SidebarActionBtn")
        self.btn_clear_folder.setText("Clear Folder")
        self.btn_clear_folder.setToolTip("Move the items shown for the selected date, folder, or tag to the system Trash")
        self.btn_clear_folder.setEnabled(False)
        self.btn_clear_folder.clicked.connect(self.clear_selected_folder)
        bottom.addWidget(self.btn_clear_folder, 1)

        self.btn_undo_clear = QToolButton()
        self.btn_undo_clear.setObjectName("SidebarActionBtn")
        self.btn_undo_clear.setText("Undo")
        self.btn_undo_clear.setToolTip("Restore the last Clear Folder from the system Trash")
        self.btn_undo_clear.setEnabled(False)
        self.btn_undo_clear.clicked.connect(self.undo_last_clear)
        bottom.addWidget(self.btn_undo_clear, 1)
        col.addLayout(bottom)

        self._last_clear: dict | None = None
        self._user_selected = False

        # Centered edge collapse handle (5.0.7)
        self.btn_collapse = QToolButton(self)
        self.btn_collapse.setObjectName("SidebarEdgeHandle")
        self.btn_collapse.setText("›")
        self.btn_collapse.setToolTip("Hide Library sidebar")
        self.btn_collapse.setFixedSize(16, 56)
        self.btn_collapse.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_collapse.clicked.connect(self.collapse_requested.emit)
        self.refresh()

    def in_library_mode(self) -> bool:
        return self._in_library_mode

    def set_library_mode(self, in_library: bool) -> None:
        self._in_library_mode = bool(in_library)
        if self._in_library_mode:
            self.back_to_editor_btn.setIcon(icon("editor"))
            self.back_to_editor_btn.setText("Back to Editor")
            self.back_to_editor_btn.setToolTip("Return to the Editor")
        else:
            self.back_to_editor_btn.setIcon(icon("library"))
            self.back_to_editor_btn.setText("Open Library")
            self.back_to_editor_btn.setToolTip("Open All Captures in the Library")

    def _on_new_folder_clicked(self) -> None:
        self.new_folder()

    def _on_refresh_clicked(self) -> None:
        self.refresh()
        self.changed.emit()

    def _on_top_toggle_clicked(self) -> None:
        if self._in_library_mode:
            self.editor_requested.emit()
        else:
            self.open_library_requested.emit()

    def _place_collapse_handle(self) -> None:
        b = self.btn_collapse
        b.move(0, max(0, (self.height() - b.height()) // 2))
        b.raise_()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place_collapse_handle()

    def showEvent(self, e):
        super().showEvent(e)
        self._place_collapse_handle()

    def refresh(self, active_filter=None):
        if active_filter is not None:
            self.current_filter = active_filter
        lib = self.library
        cur = self.current_filter
        self.tree.blockSignals(True)
        self.tree.clear()
        counts = lib.date_counts()
        dates = QTreeWidgetItem(["Dates"])
        dates.setIcon(0, icon("calendar"))
        dates.setFlags(Qt.ItemFlag.ItemIsEnabled)
        self.tree.addTopLevelItem(dates)
        sel = None

        def add(parent, text, key, ico=None):
            nonlocal sel
            it = QTreeWidgetItem(parent, [text])
            it.setData(0, ROLE, key)
            if ico:
                it.setIcon(0, icon(ico))
            if key == cur:
                sel = it
            return it

        add(dates, f"All Captures ({counts['all']})", ("date", "all"))
        add(dates, f"Today ({counts['today']})", ("date", "today"))
        add(dates, f"Last 7 Days ({counts['last7']})", ("date", "last7"))
        for y, info in counts["years"].items():
            yi = add(dates, f"{y} ({info['count']})", ("date", (y,)))
            for m, n in info["months"].items():
                add(yi, f"{calendar.month_name[m]} ({n})", ("date", (y, m)))

        folders = QTreeWidgetItem(["Folders"])
        folders.setIcon(0, icon("folder"))
        folders.setFlags(Qt.ItemFlag.ItemIsEnabled)
        self.tree.addTopLevelItem(folders)
        add(folders, f"Unfiled ({lib.unfiled_count()})", ("folder", "unfiled"), "folder")

        folder_items: dict[int, QTreeWidgetItem] = {}
        all_folders = lib.folders()
        pending = list(all_folders)
        for _ in range(10):
            if not pending:
                break
            nxt = []
            for fo in pending:
                pid = fo.get("parent_id")
                if pid is None:
                    folder_items[fo["id"]] = add(folders, f"{fo['name']} ({fo['count']})", ("folder", fo["id"]), "folder")
                elif pid in folder_items:
                    folder_items[fo["id"]] = add(folder_items[pid], f"{fo['name']} ({fo['count']})", ("folder", fo["id"]), "folder")
                else:
                    nxt.append(fo)
            pending = nxt

        tags = QTreeWidgetItem(["Tags"])
        tags.setIcon(0, icon("tag"))
        tags.setFlags(Qt.ItemFlag.ItemIsEnabled)
        self.tree.addTopLevelItem(tags)
        for t in lib.tags():
            add(tags, f"{t['name']} ({t['count']})", ("tag", t["name"]), "tag")

        self.tree.expandAll()
        if sel:
            self.tree.setCurrentItem(sel)
        self.tree.blockSignals(False)
        self._update_clear_buttons()

    def _on_item_clicked(self, item, _col):
        if item is None:
            return
        key = item.data(0, ROLE)
        if key:
            self._user_selected = True
            self.current_filter = key
            self._update_clear_buttons()
            self.filter_selected.emit(key)

    def _on_drop(self, ids, folder_id):
        prev = [(cid, self.library.get(cid)["folder_id"]) for cid in ids if self.library.exists(cid)]
        self.library.set_folder(ids, folder_id)
        if prev:
            def _undo(p=prev):
                for cid, old_fid in p:
                    if self.library.exists(cid):
                        self.library.set_folder([cid], old_fid)
            self.undo_stack.push(f"Move {len(prev)} capture(s)", _undo)
        self.status.emit(f"Moved {len(ids)} capture(s)")
        self.refresh()
        self.changed.emit()

    # ------------------------------------------------------------ Clear Folder + Undo
    def _selected_clear_rows(self) -> tuple[str, list[dict]] | None:
        key = self.current_filter
        if not key or not isinstance(key, tuple) or len(key) != 2:
            return None
        kind, val = key
        if kind == "date":
            rows = self.library.query(date=val)
            if val == "all":
                label = "All Captures"
            elif val == "today":
                label = "Today"
            elif val == "last7":
                label = "Last 7 Days"
            elif isinstance(val, tuple) and len(val) == 2:
                label = f"{calendar.month_name[val[1]]} {val[0]}"
            elif isinstance(val, tuple) and len(val) == 1:
                label = str(val[0])
            else:
                label = str(val)
            return label, rows
        if kind == "folder":
            rows = self.library.query(folder=val)
            if val == "unfiled":
                label = "Unfiled"
            else:
                fo = next((f for f in self.library.folders() if f["id"] == val), None)
                label = fo["name"] if fo else "Folder"
            return label, rows
        if kind == "tag":
            rows = self.library.query(tag=val)
            return f"Tag '{val}'", rows
        return None

    def _update_clear_buttons(self) -> None:
        if not hasattr(self, "btn_clear_folder"):
            return
        target = self._selected_clear_rows()
        self.btn_clear_folder.setEnabled(bool(target and target[1]))
        self.btn_undo_clear.setEnabled(self._last_clear is not None)

    def clear_selected_folder(self, *, confirm: bool = True) -> int:
        """Move all items shown for the selected date/folder/tag to the system Trash."""
        target = self._selected_clear_rows()
        if not target or not target[1]:
            return 0
        label, rows = target
        count = len(rows)
        if confirm:
            ans = QMessageBox.question(
                self,
                "Clear Folder",
                f"Move {count} item(s) from {label} to the system Trash / Recycle Bin?\n\n"
                "You can click Undo to restore them.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return 0

        # Flush pending editor saves for any open capture being cleared.
        owner = self.window()
        ed = getattr(owner, "editor", None)
        cleared_ids = {int(r["id"]) for r in rows}
        if ed is not None and getattr(ed, "library", None) is self.library:
            if getattr(ed, "current_id", None) in cleared_ids:
                ed.save_current(sync=True)
            if hasattr(ed, "wait_for_saves"):
                ed.wait_for_saves()

        batch_dir = self.library.trash_dir() / f"clear_{uuid.uuid4().hex}"
        batch_dir.mkdir(parents=True, exist_ok=True)
        records: list[dict] = []
        failed = 0
        for row in rows:
            cid = int(row["id"])
            try:
                full = dict(self.library._row(cid))
            except KeyError:
                continue
            tags = self.library.tags_for(cid)
            img_p = Path(full["image_path"])
            trashed = None
            if img_p.exists():
                trashed = move_to_system_trash(img_p)
                if trashed is None:
                    failed += 1
                    continue
            rec = {
                "row": full,
                "tags": tags,
                "trashed_image": trashed,
                "trashed_thumb": None,
                "trashed_history": None,
            }
            th_p = Path(full["thumb_path"])
            if th_p.exists():
                dst = batch_dir / f"{cid}_thumb{th_p.suffix or '.png'}"
                shutil.move(str(th_p), str(dst))
                rec["trashed_thumb"] = str(dst)
            hp = self.library.history_path(cid)
            if hp.exists():
                dst = batch_dir / f"{cid}_history.json"
                shutil.move(str(hp), str(dst))
                rec["trashed_history"] = str(dst)
            self.library.db.execute("DELETE FROM captures WHERE id = ?", (cid,))
            records.append(rec)
        self.library.db.commit()

        if records:
            self._last_clear = {"label": label, "batch_dir": str(batch_dir), "records": records}
            self.status.emit(f"Moved {len(records)} item(s) from {label} to Trash")
        else:
            shutil.rmtree(batch_dir, ignore_errors=True)
            if failed:
                self.status.emit(f"Could not move {failed} item(s) to Trash")
        self.refresh()
        self.changed.emit()
        return len(records)

    def undo_last_clear(self) -> int:
        """Restore items from the most recent Clear Folder from the system Trash."""
        tok = self._last_clear
        if not tok:
            return 0
        restored = 0
        for rec in tok.get("records", []):
            row = rec["row"]
            cid = int(row["id"])
            img_dst = Path(row["image_path"])
            if rec.get("trashed_image") is not None:
                restore_from_system_trash(rec.get("trashed_image"), img_dst)
            th_dst = Path(row["thumb_path"])
            th_dst.parent.mkdir(parents=True, exist_ok=True)
            if rec.get("trashed_thumb") and Path(rec["trashed_thumb"]).exists():
                shutil.move(rec["trashed_thumb"], str(th_dst))
            if rec.get("trashed_history") and Path(rec["trashed_history"]).exists():
                hp = self.library.history_path(cid)
                hp.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(rec["trashed_history"], str(hp))
            fid = row.get("folder_id")
            if fid is not None:
                if not self.library.db.execute("SELECT 1 FROM folders WHERE id = ?", (fid,)).fetchone():
                    fid = None
            self.library.db.execute(
                "INSERT OR REPLACE INTO captures(id, title, created_at, updated_at, image_path, thumb_path, "
                "width, height, elements_json, folder_id, source) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    cid, row["title"], row["created_at"], row["updated_at"],
                    row["image_path"], row["thumb_path"], row["width"], row["height"],
                    row["elements_json"], fid, row.get("source", ""),
                ),
            )
            if rec.get("tags"):
                self.library.add_tags([cid], rec["tags"])
            restored += 1
        self.library.db.commit()
        bdir = Path(tok.get("batch_dir", ""))
        if bdir.exists():
            shutil.rmtree(bdir, ignore_errors=True)
        self._last_clear = None
        self.status.emit(f"Restored {restored} item(s) from Trash")
        self.refresh()
        self.changed.emit()
        return restored

    # ------------------------------------------------------------ Undo / Clipboard / Folders / Tags
    def undo_last_action(self) -> bool:
        label = self.undo_stack.undo()
        if label is None:
            return False
        self.status.emit(f"Undid {label}")
        self.refresh()
        self.changed.emit()
        return True

    def new_folder(self, parent_id: int | None = None):
        name, ok = QInputDialog.getText(self, "New Folder", "Folder name:")
        if ok and name.strip():
            fid = self.library.create_folder(name, parent_id=parent_id)
            self.undo_stack.push(f"New Folder '{name.strip()}'", lambda f=fid: self.library.delete_folder(f))
            self.refresh()
            self.changed.emit()

    def new_tag(self):
        name, ok = QInputDialog.getText(self, "New Tag", "Tag name:")
        if ok and name.strip():
            tname = name.strip()
            existed = any(t["name"].lower() == tname.lower() for t in self.library.tags())
            self.library.create_tag(tname)
            if not existed:
                self.undo_stack.push(f"New Tag '{tname}'", lambda n=tname: self.library.delete_tag(n))
            self.refresh()
            self.changed.emit()

    def copy_folder_to_clipboard(self, fid: int) -> None:
        self.clipboard.clear()
        self.clipboard.update({"kind": "folder", "mode": "copy", "ids": [int(fid)]})
        self.status.emit("Copied folder")

    def cut_folder_to_clipboard(self, fid: int) -> None:
        self.clipboard.clear()
        self.clipboard.update({"kind": "folder", "mode": "cut", "ids": [int(fid)]})
        self.status.emit("Cut folder")

    def paste_into_folder(self, target_fid: int | None) -> bool:
        kind = self.clipboard.get("kind")
        mode = self.clipboard.get("mode")
        ids = list(self.clipboard.get("ids") or [])
        if not kind or not ids:
            return False
        if kind == "captures":
            if mode == "cut":
                prev = [(cid, self.library.get(cid)["folder_id"]) for cid in ids if self.library.exists(cid)]
                if not prev:
                    return False
                self.library.set_folder([c for c, _ in prev], target_fid)
                self.clipboard.update({"kind": None, "mode": None, "ids": []})
                def _undo_cut(p=prev):
                    for cid, old_fid in p:
                        if self.library.exists(cid):
                            self.library.set_folder([cid], old_fid)
                self.undo_stack.push(f"Move {len(prev)} capture(s)", _undo_cut)
                self.status.emit(f"Moved {len(prev)} capture(s)")
            else:
                new_ids = self.library.duplicate_captures(ids, folder_id=target_fid)
                if not new_ids:
                    return False
                self.undo_stack.push(f"Paste {len(new_ids)} capture(s)", lambda nids=new_ids: self.library.delete(nids))
                self.status.emit(f"Pasted {len(new_ids)} capture(s)")
            self.refresh()
            self.changed.emit()
            return True
        if kind == "folder":
            src_fid = int(ids[0])
            if mode == "cut":
                info = self.library.move_folder(src_fid, target_fid)
                if not info:
                    return False
                self.clipboard.update({"kind": None, "mode": None, "ids": []})
                self.undo_stack.push(
                    "Move Folder",
                    lambda f=info["fid"], op=info["old_parent_id"]: self.library.move_folder(f, op),
                )
                self.status.emit("Moved folder")
            else:
                new_fid = self.library.copy_folder(src_fid, target_fid)
                if new_fid is None:
                    return False
                self.undo_stack.push("Paste Folder", lambda f=new_fid: self.library.delete_folder(f))
                self.status.emit("Pasted folder")
            self.refresh()
            self.changed.emit()
            return True
        return False

    def delete_folder_undoable(self, fid: int) -> None:
        tok = self.library.trash_folder(fid)
        if tok:
            self.undo_stack.push("Delete Folder", lambda t=tok: self.library.restore_folder(t))
        self.refresh(("date", "all"))
        self.filter_selected.emit(("date", "all"))
        self.changed.emit()

    def delete_tag_undoable(self, tag_name: str) -> None:
        snap = self.library.snapshot_tag(tag_name)
        self.library.delete_tag(tag_name)
        if snap:
            self.undo_stack.push(f"Delete Tag '{tag_name}'", lambda s=snap: self.library.restore_tag(s))
        self.refresh(("date", "all"))
        self.filter_selected.emit(("date", "all"))
        self.changed.emit()

    def build_context_menu(self, key) -> QMenu:
        m = QMenu(self)
        has_cap_cb = self.clipboard.get("kind") == "captures" and bool(self.clipboard.get("ids"))
        has_fld_cb = self.clipboard.get("kind") == "folder" and bool(self.clipboard.get("ids"))

        if key and key[0] == "folder" and key[1] != "unfiled":
            fid = int(key[1])
            m.addAction("New Subfolder...", lambda f=fid: self.new_folder(f))
            m.addSeparator()
            m.addAction("Cut", lambda f=fid: self.cut_folder_to_clipboard(f))
            m.addAction("Copy", lambda f=fid: self.copy_folder_to_clipboard(f))
            act_paste = m.addAction("Paste", lambda f=fid: self.paste_into_folder(f))
            act_paste.setEnabled(has_cap_cb or has_fld_cb)
            m.addSeparator()

            def ren(f=fid):
                cur_name = next((x["name"] for x in self.library.folders() if x["id"] == f), "")
                n, ok = QInputDialog.getText(self, "Rename Folder", "New name:", text=cur_name)
                if ok and n.strip():
                    self.library.rename_folder(f, n)
                    if cur_name:
                        self.undo_stack.push("Rename Folder", lambda ff=f, old=cur_name: self.library.rename_folder(ff, old))
                    self.refresh()
                    self.changed.emit()

            m.addAction("Rename Folder...", ren)
            m.addAction("Delete Folder", lambda f=fid: self.delete_folder_undoable(f))
        elif key and key[0] == "folder" and key[1] == "unfiled":
            m.addAction("New Folder...", lambda: self.new_folder())
            act_paste = m.addAction("Paste", lambda: self.paste_into_folder(None))
            act_paste.setEnabled(has_cap_cb or has_fld_cb)
        elif key and key[0] == "tag":
            tname = key[1]
            m.addAction("New Tag...", self.new_tag)
            m.addAction("Delete Tag", lambda t=tname: self.delete_tag_undoable(t))
        else:
            m.addAction("New Folder...", lambda: self.new_folder())
            m.addAction("New Tag...", self.new_tag)
            if has_cap_cb or has_fld_cb:
                m.addAction("Paste into Unfiled", lambda: self.paste_into_folder(None))

        m.addSeparator()
        can_u = self.undo_stack.can_undo()
        act_u = m.addAction(
            f"Undo {self.undo_stack.undo_label()}" if can_u else "Undo",
            self.undo_last_action,
        )
        act_u.setEnabled(can_u)
        return m

    def _menu(self, pos):
        it = self.tree.itemAt(pos)
        key = it.data(0, ROLE) if it else None
        m = self.build_context_menu(key)
        qt_exec(m, self.tree.mapToGlobal(pos))


class LibraryView(QWidget):
    """Searchable thumbnail grid + inspector (uses shared or embedded sidebar)."""

    open_requested = pyqtSignal(int)
    changed = pyqtSignal()
    status = pyqtSignal(str)
    thumb_size_changed = pyqtSignal(int)

    def __init__(self, library, sidebar_panel: LibrarySidebarPanel | None = None, parent=None,
                 *, undo_stack: LibraryUndoStack | None = None):
        super().__init__(parent)
        self.library = library
        self.filter = ("date", "all")
        self._own_sidebar = sidebar_panel is None
        self.sidebar_panel = sidebar_panel
        self._thumb_size = DEFAULT_THUMB_SIZE

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        split = QSplitter()
        lay.addWidget(split)

        if self._own_sidebar:
            self.undo_stack = undo_stack if undo_stack is not None else LibraryUndoStack()
            self.sidebar_panel = LibrarySidebarPanel(library, undo_stack=self.undo_stack)
            self.sidebar_panel.filter_selected.connect(self.set_filter)
            self.sidebar_panel.changed.connect(self._emit)
            self.sidebar_panel.status.connect(self.status.emit)
            split.addWidget(self.sidebar_panel)
        else:
            self.undo_stack = undo_stack if undo_stack is not None else self.sidebar_panel.undo_stack
            self.sidebar_panel.undo_stack = self.undo_stack
        self.clipboard = self.sidebar_panel.clipboard
        self.sidebar = self.sidebar_panel.tree

        # centre grid
        mid = QWidget()
        ml = QVBoxLayout(mid)
        ml.setContentsMargins(6, 8, 4, 8)
        top = QHBoxLayout()
        self.heading = QLabel("All Captures")
        self.heading.setObjectName("LibraryHeading")
        top.addWidget(self.heading)
        top.addStretch(1)

        # Feature 6: thumbnail size - / + buttons next to search field
        self.btn_thumb_smaller = QToolButton()
        self.btn_thumb_smaller.setObjectName("ThumbSizeBtn")
        self.btn_thumb_smaller.setText("-")
        self.btn_thumb_smaller.setToolTip("Smaller thumbnails")
        self.btn_thumb_smaller.setFixedSize(26, 26)
        self.btn_thumb_smaller.clicked.connect(self.decrease_thumb_size)
        top.addWidget(self.btn_thumb_smaller)

        self.btn_thumb_larger = QToolButton()
        self.btn_thumb_larger.setObjectName("ThumbSizeBtn")
        self.btn_thumb_larger.setText("+")
        self.btn_thumb_larger.setToolTip("Larger thumbnails")
        self.btn_thumb_larger.setFixedSize(26, 26)
        self.btn_thumb_larger.clicked.connect(self.increase_thumb_size)
        top.addWidget(self.btn_thumb_larger)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search title, tag, folder or date...")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(260)
        self.search.textChanged.connect(self._on_search_changed)
        top.addWidget(self.search)
        ml.addLayout(top)

        self.grid = CaptureGrid()
        self.grid.set_thumbnail_size(self._thumb_size)
        self._sync_thumb_buttons()
        self.grid.itemDoubleClicked.connect(self._on_grid_double_clicked)
        self.grid.itemSelectionChanged.connect(self._update_inspector)
        self.grid.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self._grid_menu)
        ml.addWidget(self.grid)
        split.addWidget(mid)

        # inspector
        right = QWidget()
        right.setObjectName("Inspector")
        right.setMinimumWidth(240)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 8, 8, 8)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(80)
        self.preview.setObjectName("InspectorPreview")
        rl.addWidget(self.preview)
        form = QFormLayout()
        self.title_edit = QLineEdit()
        self.title_edit.editingFinished.connect(self._rename_from_inspector)
        form.addRow("Title", self.title_edit)
        self.date_label = QLabel("-")
        form.addRow("Captured", self.date_label)
        self.size_label = QLabel("-")
        form.addRow("Size", self.size_label)
        self.layers_label = QLabel("-")
        form.addRow("Editable", self.layers_label)
        self.folder_combo = QComboBox()
        self.folder_combo.activated.connect(self._folder_from_inspector)
        form.addRow("Folder", self.folder_combo)
        self.tags_edit = QLineEdit()
        self.tags_edit.setPlaceholderText("comma, separated, tags")
        self.tags_edit.editingFinished.connect(self._tags_from_inspector)
        form.addRow("Tags", self.tags_edit)
        rl.addLayout(form)
        self.add_tag_edit = QLineEdit()
        self.add_tag_edit.setPlaceholderText("Add tag to all selected + Enter")
        self.add_tag_edit.returnPressed.connect(self._batch_add_tag)
        rl.addWidget(self.add_tag_edit)
        btns = QHBoxLayout()
        self.open_btn = QPushButton(icon("editor"), "Open")
        self.open_btn.clicked.connect(self._open_selected)
        self.export_btn = QPushButton(icon("save"), "Export")
        self.export_btn.clicked.connect(self._export_selected)
        self.delete_btn = QPushButton(icon("delete"), "Delete")
        self.delete_btn.clicked.connect(self._delete_selected)
        for b in (self.open_btn, self.export_btn, self.delete_btn):
            btns.addWidget(b)
        rl.addLayout(btns)
        rl.addStretch(1)
        split.addWidget(right)
        if self._own_sidebar:
            split.setSizes([230, 760, 290])
            split.setStretchFactor(1, 1)
        else:
            split.setSizes([820, 290])
            split.setStretchFactor(0, 1)
        self._inspector_cid: int | None = None
        self.refresh()

    # ------------------------------------------------------------ thumbnail size (Feature 6)
    @property
    def thumb_size(self) -> int:
        return self._thumb_size

    def _sync_thumb_buttons(self) -> None:
        idx = THUMB_SIZE_STEPS.index(self._thumb_size)
        self.btn_thumb_smaller.setEnabled(idx > 0)
        self.btn_thumb_larger.setEnabled(idx < len(THUMB_SIZE_STEPS) - 1)

    def set_thumbnail_size(self, width: int, *, emit: bool = False) -> int:
        clamped = clamp_thumb_size(width)
        changed = clamped != self._thumb_size
        self._thumb_size = clamped
        w = self.grid.set_thumbnail_size(clamped)
        self._sync_thumb_buttons()
        self.refresh_grid()
        if emit and changed:
            self.thumb_size_changed.emit(w)
        return w

    def increase_thumb_size(self) -> int:
        idx = THUMB_SIZE_STEPS.index(self._thumb_size)
        if idx < len(THUMB_SIZE_STEPS) - 1:
            return self.set_thumbnail_size(THUMB_SIZE_STEPS[idx + 1], emit=True)
        return self._thumb_size

    def decrease_thumb_size(self) -> int:
        idx = THUMB_SIZE_STEPS.index(self._thumb_size)
        if idx > 0:
            return self.set_thumbnail_size(THUMB_SIZE_STEPS[idx - 1], emit=True)
        return self._thumb_size

    # ------------------------------------------------------------ build / query
    def _on_search_changed(self, _text: str) -> None:
        self.refresh_grid()

    def _on_grid_double_clicked(self, it) -> None:
        self.open_requested.emit(it.data(ROLE))

    def refresh(self):
        self.refresh_sidebar()
        self.refresh_grid()

    def refresh_sidebar(self):
        self.sidebar_panel.refresh(self.filter)
        self.folder_combo.blockSignals(True)
        self.folder_combo.clear()
        self.folder_combo.addItem("(Unfiled)", None)
        for fo in self.library.folders():
            self.folder_combo.addItem(fo["rel_path"], fo["id"])
        self.folder_combo.blockSignals(False)

    def query_rows(self):
        kind, val = self.filter
        kw = {"search": self.search.text().strip() or None}
        if kind == "date":
            kw["date"] = val
        elif kind == "folder":
            kw["folder"] = val
        elif kind == "tag":
            kw["tag"] = val
        return self.library.query(**kw)

    def refresh_grid(self):
        rows = self.query_rows()
        kind, val = self.filter
        if kind == "date":
            if val == "all":
                hdr = "All Captures"
            elif val == "today":
                hdr = "Today"
            elif val == "last7":
                hdr = "Last 7 Days"
            elif isinstance(val, tuple) and len(val) == 2:
                hdr = f"{calendar.month_name[val[1]]} {val[0]}"
            elif isinstance(val, tuple):
                hdr = str(val[0])
            else:
                hdr = str(val)
        elif kind == "folder":
            if val == "unfiled":
                hdr = "Unfiled"
            else:
                fo = next((f for f in self.library.folders() if f["id"] == val), None)
                hdr = fo["rel_path"] if fo else "Folder"
        else:
            hdr = f"Tag: {val}"
        self.heading.setText(f"{hdr} ({len(rows)})")

        sel_ids = set(self.selected_ids())
        tw, th = thumb_dimensions(self._thumb_size)
        self.grid.blockSignals(True)
        self.grid.clear()
        for r in rows:
            it = QListWidgetItem(r["title"])
            it.setData(ROLE, r["id"])
            img = self.library.load_thumbnail(r["id"])
            if not img.isNull():
                pm = QPixmap.fromImage(img).scaled(
                    tw, th, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
                it.setIcon(QIcon(pm))
            it.setToolTip(f"{r['title']}\n{r['created_at']}\n{r['width']}x{r['height']}\nTags: {', '.join(r['tags']) or '-'}")
            self.grid.addItem(it)
            if r["id"] in sel_ids:
                it.setSelected(True)
        self.grid.blockSignals(False)
        self._update_inspector()

    def set_filter(self, key):
        self.filter = key
        self.sidebar_panel.current_filter = key
        self.sidebar_panel._update_clear_buttons()
        self.refresh_grid()

    def select_ids(self, ids):
        for i in range(self.grid.count()):
            it = self.grid.item(i)
            it.setSelected(it.data(ROLE) in ids)

    def _on_drop(self, ids, folder_id):
        self.sidebar_panel._on_drop(ids, folder_id)

    def _prompt_tag(self, ids):
        n, ok = QInputDialog.getText(self, "Add Tag", "Tag(s), comma separated:")
        if ok:
            tags = [t.strip() for t in n.split(",") if t.strip()]
            self.library.add_tags(ids, tags)
            if tags:
                self.undo_stack.push("Add Tag", lambda cids=list(ids), ts=list(tags): self.library.remove_tags(cids, ts))
            self._emit()

    def selected_ids(self) -> list[int]:
        return [it.data(ROLE) for it in self.grid.selectedItems()]

    def _emit(self):
        self.refresh()
        self.changed.emit()

    # ------------------------------------------------------------ clipboard / undo (Feature 4)
    def copy_selected_captures(self, ids: list[int] | None = None) -> None:
        cids = list(ids if ids is not None else self.selected_ids())
        if not cids:
            return
        self.clipboard.clear()
        self.clipboard.update({"kind": "captures", "mode": "copy", "ids": cids})
        self.status.emit(f"Copied {len(cids)} capture(s)")

    def cut_selected_captures(self, ids: list[int] | None = None) -> None:
        cids = list(ids if ids is not None else self.selected_ids())
        if not cids:
            return
        self.clipboard.clear()
        self.clipboard.update({"kind": "captures", "mode": "cut", "ids": cids})
        self.status.emit(f"Cut {len(cids)} capture(s)")

    def _current_paste_folder_id(self) -> int | None:
        kind, val = self.filter
        if kind == "folder" and val != "unfiled":
            return int(val)
        return None

    def paste_into_current_view(self) -> bool:
        target = self._current_paste_folder_id()
        ok = self.sidebar_panel.paste_into_folder(target)
        if ok:
            self.refresh()
        return ok

    def delete_captures_undoable(self, ids: list[int]) -> None:
        if not ids:
            return
        tok = self.library.trash_captures(ids)
        if tok.get("records"):
            n = len(tok["records"])
            self.undo_stack.push(f"Delete {n} capture(s)", lambda t=tok: self.library.restore_captures(t))
            self.status.emit(f"Deleted {n} capture(s)")
        self._emit()

    def undo_last_action(self) -> bool:
        ok = self.sidebar_panel.undo_last_action()
        if ok:
            self.refresh()
        return ok

    # ------------------------------------------------------------ inspector
    def _update_inspector(self):
        ids = self.selected_ids()
        has = bool(ids)
        for b in (self.open_btn, self.export_btn, self.delete_btn):
            b.setEnabled(has)
        if not ids:
            self._inspector_cid = None
            self.preview.setPixmap(QPixmap())
            self.preview.setText("No selection")
            self.title_edit.setText("")
            self.date_label.setText("-")
            self.size_label.setText("-")
            self.layers_label.setText("-")
            self.tags_edit.setText("")
            return
        cid = ids[0]
        if not self.library.exists(cid):
            return
        self._inspector_cid = cid
        r = self.library.get(cid)
        img = self.library.load_thumbnail(cid)
        if not img.isNull():
            self.preview.setPixmap(
                QPixmap.fromImage(img).scaled(
                    240, 150, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
            )
        self.title_edit.setText(r["title"])
        self.date_label.setText(r["created_at"])
        self.size_label.setText(f"{r['width']} x {r['height']} px")
        n_el = len(r["elements"])
        self.layers_label.setText(f"{n_el} editable object(s)" if n_el else "Flat image")
        idx = self.folder_combo.findData(r["folder_id"])
        self.folder_combo.blockSignals(True)
        self.folder_combo.setCurrentIndex(max(0, idx))
        self.folder_combo.blockSignals(False)
        self.tags_edit.setText(", ".join(r["tags"]))

    def _rename_from_inspector(self):
        cid = self._inspector_cid
        if cid is None or not self.library.exists(cid):
            return
        new_t = self.title_edit.text().strip()
        old_t = self.library.get(cid)["title"]
        if new_t and new_t != old_t:
            self.library.rename(cid, new_t)
            self.undo_stack.push("Rename", lambda c=cid, o=old_t: self.library.rename(c, o) if self.library.exists(c) else None)
            self._emit()

    def _folder_from_inspector(self):
        ids = self.selected_ids()
        if not ids:
            return
        fid = self.folder_combo.currentData()
        prev = [(c, self.library.get(c)["folder_id"]) for c in ids if self.library.exists(c)]
        self.library.set_folder(ids, fid)
        if prev:
            def _undo(p=prev):
                for c, old_f in p:
                    if self.library.exists(c):
                        self.library.set_folder([c], old_f)
            self.undo_stack.push(f"Move {len(prev)} capture(s)", _undo)
        self._emit()

    def _tags_from_inspector(self):
        cid = self._inspector_cid
        if cid is None or not self.library.exists(cid):
            return
        old_tags = list(self.library.tags_for(cid))
        new_tags = [t.strip() for t in self.tags_edit.text().split(",") if t.strip()]
        if new_tags != old_tags:
            self.library.set_tags(cid, new_tags)
            self.undo_stack.push("Edit Tags", lambda c=cid, ot=old_tags: self.library.set_tags(c, ot) if self.library.exists(c) else None)
            self._emit()

    def _batch_add_tag(self):
        ids = self.selected_ids()
        txt = self.add_tag_edit.text().strip()
        if ids and txt:
            tags = [t.strip() for t in txt.split(",") if t.strip()]
            self.library.add_tags(ids, tags)
            self.undo_stack.push("Add Tag", lambda cids=list(ids), ts=list(tags): self.library.remove_tags(cids, ts))
            self.add_tag_edit.clear()
            self._emit()

    def _open_selected(self):
        ids = self.selected_ids()
        if ids:
            self.open_requested.emit(ids[0])

    def _export_selected(self):
        ids = self.selected_ids()
        if not ids:
            return
        if len(ids) == 1:
            r = self.library.get(ids[0])
            path, _ = QFileDialog.getSaveFileName(self, "Export Image", f"{r['title']}.png", "PNG (*.png);;JPEG (*.jpg);;WebP (*.webp)")
            if path:
                self.library.load_image(ids[0]).save(path)
                self.status.emit(f"Exported to {path}")
        else:
            d = QFileDialog.getExistingDirectory(self, "Export Folder")
            if d:
                for cid in ids:
                    r = self.library.get(cid)
                    self.library.load_image(cid).save(str(Path(d) / f"{r['title']}.png"))
                self.status.emit(f"Exported {len(ids)} captures to {d}")

    def _delete_selected(self):
        ids = self.selected_ids()
        if not ids:
            return
        self.delete_captures_undoable(ids)

    def build_grid_context_menu(self, ids: list[int]) -> QMenu:
        m = QMenu(self)
        has_cb = self.clipboard.get("kind") == "captures" and bool(self.clipboard.get("ids"))
        if ids:
            m.addAction("Open in Editor", lambda: self.open_requested.emit(ids[0]))
            m.addSeparator()
            m.addAction("Cut", lambda: self.cut_selected_captures(ids))
            m.addAction("Copy", lambda: self.copy_selected_captures(ids))
            act_paste = m.addAction("Paste", self.paste_into_current_view)
            act_paste.setEnabled(has_cb)
            m.addSeparator()

            def ren():
                if not self.library.exists(ids[0]):
                    return
                cur = self.library.get(ids[0])["title"]
                n, ok = QInputDialog.getText(self, "Rename", "New title:", text=cur)
                if ok and n.strip() and n.strip() != cur:
                    self.library.rename(ids[0], n.strip())
                    self.undo_stack.push("Rename", lambda c=ids[0], o=cur: self.library.rename(c, o) if self.library.exists(c) else None)
                    self._emit()

            m.addAction("Rename...", ren)
            m.addAction("Copy Image to Clipboard", lambda: copy_image_to_clipboard(self.library.load_image(ids[0])))
            m.addAction("Export...", self._export_selected)

            mf = m.addMenu("Move to Folder")
            mf.addAction("(Unfiled)", lambda: self._move_captures_undoable(ids, None))
            for fo in self.library.folders():
                mf.addAction(fo["rel_path"], lambda f=fo["id"]: self._move_captures_undoable(ids, f))

            m.addAction("Delete", lambda: self.delete_captures_undoable(ids))
        else:
            act_paste = m.addAction("Paste", self.paste_into_current_view)
            act_paste.setEnabled(has_cb)

        m.addSeparator()
        can_u = self.undo_stack.can_undo()
        act_u = m.addAction(
            f"Undo {self.undo_stack.undo_label()}" if can_u else "Undo",
            self.undo_last_action,
        )
        act_u.setEnabled(can_u)
        return m

    def _move_captures_undoable(self, ids: list[int], target_fid: int | None) -> None:
        prev = [(c, self.library.get(c)["folder_id"]) for c in ids if self.library.exists(c)]
        if not prev:
            return
        self.library.set_folder([c for c, _ in prev], target_fid)
        def _undo(p=prev):
            for c, old_f in p:
                if self.library.exists(c):
                    self.library.set_folder([c], old_f)
        self.undo_stack.push(f"Move {len(prev)} capture(s)", _undo)
        self._emit()

    def _grid_menu(self, pos):
        it = self.grid.itemAt(pos)
        if it is not None and not it.isSelected():
            self.grid.clearSelection()
            it.setSelected(True)
        ids = self.selected_ids() if it is not None else []
        m = self.build_grid_context_menu(ids)
        qt_exec(m, self.grid.mapToGlobal(pos))

"""Move files to the OS Trash / Recycle Bin and restore them on Undo.

Supports Linux FreeDesktop Trash (with gio fallback) and Windows Recycle Bin
($I/$R metadata). Never falls back to permanent deletion.
"""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import unquote

from .qt import QFile


def _exists(p: Path) -> bool:
    return p.exists() or p.is_symlink()


def _linux_trash_dirs() -> list[tuple[Path, Path]]:
    xdg = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
    home_trash = xdg / "Trash"
    return [(home_trash, Path("/"))]


def _parse_trashinfo_path(info_file: Path, mount_root: Path) -> Path | None:
    try:
        for line in info_file.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("Path="):
                raw = unquote(line[5:].strip())
                p = Path(raw)
                if not p.is_absolute():
                    p = mount_root / p
                return p
    except OSError:
        return None
    return None


def _parse_windows_recycle_i(i_file: Path) -> Path | None:
    try:
        data = i_file.read_bytes()
        if len(data) < 28:
            return None
        version = struct.unpack_from("<Q", data, 0)[0]
        if version == 1:
            raw = data[24:544]
        elif version == 2:
            char_len = struct.unpack_from("<I", data, 24)[0]
            raw = data[28:28 + char_len * 2]
        else:
            return None
        text = raw.decode("utf-16-le", errors="ignore").split("\x00", 1)[0]
        return Path(text) if text else None
    except OSError:
        return None


def find_trashed_paths(original: Path) -> list[Path]:
    """Return candidate paths in the OS Trash / Recycle Bin matching *original*."""
    orig = Path(original)
    try:
        orig_resolved = orig.resolve()
    except OSError:
        orig_resolved = orig.absolute()
    out: list[Path] = []
    if sys.platform == "win32":
        drive = orig_resolved.drive
        if not drive:
            return out
        rb = Path(drive + "\\$Recycle.Bin")
        if not rb.exists():
            return out
        try:
            subdirs = [d for d in rb.iterdir() if d.is_dir()]
        except OSError:
            return out
        for sd in subdirs:
            try:
                entries = list(sd.glob("$I*"))
            except OSError:
                continue
            entries.sort(key=lambda p: p.stat().st_mtime if p.exists() else 0.0)
            for i_file in entries:
                parsed = _parse_windows_recycle_i(i_file)
                if parsed is None:
                    continue
                if str(parsed).lower() == str(orig_resolved).lower() or str(parsed).lower() == str(orig).lower():
                    r_file = i_file.with_name("$R" + i_file.name[2:])
                    if _exists(r_file):
                        out.append(r_file)
        return out

    for tdir, mroot in _linux_trash_dirs():
        info_dir = tdir / "info"
        files_dir = tdir / "files"
        if not info_dir.is_dir() or not files_dir.is_dir():
            continue
        try:
            infos = sorted(info_dir.glob("*.trashinfo"), key=lambda p: p.stat().st_mtime if p.exists() else 0.0)
        except OSError:
            continue
        for info_file in infos:
            parsed = _parse_trashinfo_path(info_file, mroot)
            if parsed is None:
                continue
            if parsed == orig_resolved or parsed == orig:
                stem = info_file.name[:-len(".trashinfo")]
                candidate = files_dir / stem
                if _exists(candidate):
                    out.append(candidate)
    return out


def move_to_system_trash(path: Path) -> str | None:
    """Move *path* to the system Trash / Recycle Bin.

    Returns the trashed path string, "" if trashed but location not recovered,
    or None if the file could not be moved. Never permanently deletes.
    """
    src = Path(path)
    if not _exists(src):
        return None
    if sys.platform != "win32":
        home_trash = _linux_trash_dirs()[0][0]
        try:
            home_trash.parent.mkdir(parents=True, exist_ok=True)
            for d in (home_trash, home_trash / "files", home_trash / "info"):
                if not d.exists():
                    d.mkdir(mode=0o700, exist_ok=True)
        except OSError:
            pass
    before = {str(p) for p in find_trashed_paths(src)}
    ok = False
    qt_trashed = ""
    if hasattr(QFile, "moveToTrash"):
        try:
            res = QFile.moveToTrash(str(src))
            if isinstance(res, tuple):
                ok = bool(res[0])
                qt_trashed = str(res[1] or "")
            else:
                ok = bool(res)
        except Exception:
            ok = False
    if not ok and _exists(src) and sys.platform != "win32":
        gio = shutil.which("gio")
        if gio:
            try:
                res = subprocess.run(
                    [gio, "trash", "--", str(src.absolute())],
                    capture_output=True,
                    timeout=30,
                )
                ok = res.returncode == 0
            except (OSError, subprocess.SubprocessError):
                ok = False
    if _exists(src):
        return None
    if qt_trashed and _exists(Path(qt_trashed)):
        return qt_trashed
    for _ in range(3):
        after = [p for p in find_trashed_paths(src) if str(p) not in before]
        if after:
            return str(after[-1])
        time.sleep(0.02)
    return "" if ok else None


def restore_from_system_trash(trashed_path: str | None, original_path: Path) -> bool:
    """Restore *trashed_path* (or matching Trash entry) back to *original_path*."""
    orig = Path(original_path)
    src = Path(trashed_path) if trashed_path else None
    if src is None or not _exists(src):
        matches = find_trashed_paths(orig)
        src = matches[-1] if matches else None
    if src is None or not _exists(src):
        return False
    orig.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.move(str(src), str(orig))
    except OSError:
        return False
    # Clean up accompanying metadata file (.trashinfo on Linux, $I on Windows).
    try:
        if sys.platform == "win32" and src.name.startswith("$R"):
            i_file = src.with_name("$I" + src.name[2:])
            if i_file.exists():
                i_file.unlink()
        elif sys.platform != "win32" and src.parent.name == "files":
            info = src.parent.parent / "info" / f"{src.name}.trashinfo"
            if info.exists():
                info.unlink()
    except OSError:
        pass
    return _exists(orig)

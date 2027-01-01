<p align="center">
  <img src="assets/squibild-256.png" alt="Squibild logo" width="128">
</p>

# Squibild

**Capture, annotate and organize screenshots on Linux and Windows.** Squibild 5.1.0 is a free, open-source (MIT) screen capture tool with a full annotation editor and a built-in capture library, all under a redesigned full-width top bar beside a Library sidebar. The editor remembers its window size and zooms around the center of your view, and the Library lets you organize captures with right-click menus, adjustable thumbnails and Undo. It is written in Python with Qt (PyQt6 on Linux, PyQt5 on Windows) and Pillow, and works on **Linux (Wayland and X11)** and on **Windows 8.1, 10 and 11**.

### Main window

![Squibild 5.1.0 main window with the full-width top bar, annotated capture and Library sidebar](screenshots/squibild_editor_hotkeys.png)

### Editor

| Text editing | Flatten, then draw on the image |
| --- | --- |
| ![Text box selected with the edit popup to its right](screenshots/squibild_text_popup.png) | ![Flattened annotations with a new drawing on top](screenshots/squibild_flattened.png) |

| Built-in stamp library | Vertical Cut Out |
| --- | --- |
| ![Stamp library](screenshots/insert_library_dialog.png) | ![Vertical Cut Out](screenshots/cutout_vertical_view.png) |

| Clarity live preview | Enhance (Upscale) with offline AI |
| --- | --- |
| ![Clarity effect with live slider preview](screenshots/squibild_clarity_effect.png) | ![Enhance dialog showing offline AI super-resolution ready](screenshots/squibild_enhance_dialog.png) |

| Pixel grid at 3200% zoom | Edit Canvas options |
| --- | --- |
| ![Pixel grid at 3200% zoom with high-contrast scrollbars](screenshots/squibild_pixel_grid_zoom.png) | ![Edit Canvas options: Crop to Content, Expand and custom size](screenshots/squibild_edit_canvas.png) |

### Library

![Squibild 5.1.0 Library with thumbnail size buttons, Clear Folder and Undo](screenshots/library_view.png)

![Library right-click menu with Cut, Copy, Paste and Undo](screenshots/squibild_library_context_menu.png)

## What's new in 5.1.0

- **Remembered editor window.** The editor remembers whether it was maximized, full screen, or at a normal size and position, and reopens that way after every capture and on the next launch.
- **Centered zoom.** The zoom buttons, zoom percentage box, View menu zoom actions and Actual Size keep the center of the visible area fixed. <kbd>Ctrl</kbd>+wheel still zooms toward the pointer.
- **Windows Print Screen over administrator windows.** The Windows installer sets up a helper so <kbd>Print Screen</kbd> starts a capture even when an administrator window is in front, while Squibild is running.
- **Library right-click menus.** Right-click thumbnails and sidebar folders to Cut, Copy, Paste, Delete and Undo. Undo is available on every right-click menu, including the Quick Access tray.
- **Clear Folder with Undo.** The **Clear Folder** button at the bottom of the Library sidebar moves the items shown for the selected date, folder or tag to the system Trash / Recycle Bin after confirmation. The adjacent **Undo** button restores them.
- **Thumbnail size buttons.** The <kbd>-</kbd> and <kbd>+</kbd> buttons next to the Library search field make thumbnails smaller or larger, and Squibild remembers your choice.
- **Flatten fix.** Flattening a text box while you are still typing in it now commits the text and burns it into the image without crashing, so you can draw on it like any other image. Undo restores the editable text.
- **Restyled top bar and sidebar.** A full-width top bar shows the Squibild logo and name to the left of the Library sidebar. The sidebar header has compact New Folder, New Tag and Refresh controls, and tool option rows scroll horizontally in narrow windows.

See the [changelog](CHANGELOG.md) for more details.

## Features

- **Instant region capture.** Press <kbd>Print Screen</kbd>, click and drag a box, and release: the region is captured as soon as you let go of the mouse. No extra Capture button. Press <kbd>Esc</kbd> or right-click to cancel.
- **Print Screen by default.** <kbd>Print Screen</kbd> is the capture key inside Squibild, and on GNOME you can bind it globally with one command or from Settings.
- **Wayland-native capture** through the XDG Desktop Portal, with fallbacks to `gnome-screenshot`, `grim`, `spectacle` and Qt.
- **Transparent canvas.** Expanding the canvas adds transparent space (shown over a checkerboard), and copying to the clipboard keeps the alpha channel, so transparency survives when you paste into documents.
- **Floating objects with hover edit boxes.** Hover over or click any object you drew to select it and open its edit box. The toolbar and the editor bar switch to that object's tool. The first click on empty canvas deselects.
- **Arrows and lines.** Color, thickness, shadow, start and end caps (None, Open Arrow, Filled, Stealth, Circle, Diamond, Square), solid, dashed or dotted lines, and curved arrows shaped with two draggable control points.
- **Shapes and ellipses.** Stroke color, fill or transparent center, thickness, solid/dashed/dotted borders, shadow, and switching the shape in place.
- **Callouts.** Rectangle, rounded, circle and oval callouts with a draggable tail. Double-click to edit the text while the font edit box stays open beside it.
- **Steps.** Numbered or lettered badges in several shapes. Double-click to change the label, and edit the text from the editor bar's **Text** field too.
- **Text** with font family, size, color, bold, italic, underline, outline color and thickness, and shadow.
- **Flatten** selected objects or everything into the image, then continue drawing on the flattened result; Undo restores editable objects.
- **Free Draw** in two modes: *Float Draw* (an editable, movable object) and *Flat Draw* (painted straight onto the image), with Smooth, Chalk/Pencil, Spray Paint (Fine) and Spray Paint (Heavy) textures.
- **Eraser** with circle or square shape and adjustable size. It erases to transparency by default, or to a color you choose, and only affects flattened pixels.
- **Highlighter** (color and opacity), **Blur** (Gaussian, Pixelate, Box Blur) and **Fill** (flood fill, including transparent areas, with custom colors).
- **Cut Out** instead of crop: make a horizontal or vertical cut with two clicks to remove a band across the whole image, with Smooth, Blurred Edges, Saw Tooth, Wave Edge or Torn Paper edges, and a **With gap** / **No gap** toggle.
- **Effects** for the whole image or a single selected item: color filters, greyscale, invert, rotate, drop shadow, border and torn edge, plus **Brightness**, **Contrast**, **Clarity** (a two-way slider from soften to sharpen) and **Opacity** (down to 0%). Hovering an effect previews it, and adjustable effects use live sliders with Apply and Cancel. **Flip** mirrors a selection horizontally or vertically.
- **Enhance (Upscale)** enlarges small images 2x or 4x with a strength slider and a live before/after preview. It uses the bundled offline AI super-resolution (Real-ESRGAN, no internet needed) and falls back to high-quality Lanczos resampling when no Vulkan GPU is available.
- **Insert**: 55 original built-in transparent stamps in six categories, or import your own PNG, SVG, WebP or JPG. Inserted images can be resized, recolored and made more or less opaque.
- **Select box.** Drag a persistent selection box, resize it by its handles, then right-click to copy the flattened area and right-click to paste it elsewhere as a movable layer. Press <kbd>Delete</kbd> to clear the highlighted area, or drag it to pick it up and move it (the vacated spot is cleared). Select stays active through copy, paste and delete until you choose another tool.
- **Canvas.** **Edit Canvas** offers Crop to content, Expand (+100 px per side, repeatable) and a custom width and height; **New Blank Canvas** works as before. Pasting an image larger than the canvas asks whether to expand the canvas to fit.
- **Zoom up to 6400%** with centered zoom controls, a pixel grid at high zoom, and high-contrast scrollbars.
- **Persistent editor window** size, position and maximized state.
- **Single-key tool hotkeys** shown under each toolbar button (for example <kbd>S</kbd> for Select and <kbd>D</kbd> for Draw), reassignable in Settings > Hotkeys.
- **Saved undo history.** Each image keeps its undo history, even after you close and reopen Squibild.
- **Library sidebar on the right**, open by default, organized by Dates, Folders and Tags. Captures are saved as real PNG files in `~/Pictures/Squibild`, with subfolders that mirror the folders in the app. Organize captures with right-click Cut, Copy and Paste, clear a folder into the Trash, resize thumbnails, and undo changes.
- **Sticky settings.** Each tool remembers the settings you last used.

## Install

### Windows 8.1 / 10 / 11 (installer or portable)

Download one of these from the [Releases](https://github.com/jpalmercht-create/squibild/releases) page:

- `Squibild-5.1.0-windows-x64-setup.exe`: the Windows installer. **Administrator rights are required to install it**, because it registers the helper that lets Print Screen work over administrator windows. Run it, approve the administrator prompt and follow the prompts. It replaces an earlier per-user installation of Squibild 5.0.x. Start Squibild normally (without running it as administrator) from the Start menu or the desktop shortcut.
- `Squibild-5.1.0-windows-x64-portable.zip`: a portable build. Extract the zip anywhere and run `Squibild\Squibild.exe`.

On Windows, <kbd>Print Screen</kbd> (or <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>Print Screen</kbd>) starts a region capture globally, including over administrator windows when Squibild was installed with the Windows installer. Captures are saved in `%USERPROFILE%\Pictures\Squibild`.

### Debian / Ubuntu / Linux Mint / Pop!_OS (.deb)

Download `squibild_5.1.0_amd64.deb` from the [Releases](https://github.com/jpalmercht-create/squibild/releases) page, then:

```bash
sudo apt install ./squibild_5.1.0_amd64.deb
squibild
```

To remove it: `sudo apt remove squibild`

### AppImage (portable, any distribution, no installation)

Download `Squibild-5.1.0-x86_64.AppImage` from the [Releases](https://github.com/jpalmercht-create/squibild/releases) page. It bundles Python, PyQt6 and Pillow, so nothing else needs to be installed. Then:

```bash
chmod +x Squibild-5.1.0-x86_64.AppImage
./Squibild-5.1.0-x86_64.AppImage
```

If it does not start and complains about `libfuse.so.2` (newer Ubuntu releases no longer install FUSE 2 by default), either install it with `sudo apt install libfuse2t64` (or `libfuse2` on older releases) or run the AppImage without FUSE:

```bash
./Squibild-5.1.0-x86_64.AppImage --appimage-extract-and-run
```

Keep the `.AppImage` file in a permanent place (for example `~/Applications`), because the **Bind in GNOME (Wayland)** button in Settings points the Print Screen shortcut at the AppImage file itself. To remove it, just delete the file.

To build the AppImage yourself: `python3 scripts/build_appimage.py` (writes `Squibild-<version>-x86_64.AppImage` and updates `SHA256SUMS.txt` in `an output folder (default `/workspace/squibild-release`), or pass `--out DIR`).

### Universal installer (Ubuntu, Fedora, Arch, openSUSE and others)

Download and extract `squibild-5.1.0-linux.tar.gz` from the [Releases](https://github.com/jpalmercht-create/squibild/releases) page, then:

```bash
tar -xzf squibild-5.1.0-linux.tar.gz
cd squibild
./install.sh --venv
~/.local/bin/squibild
```

`--venv` installs PyQt6 and Pillow into a private virtualenv inside the extracted folder, so it works the same on every distribution. If you prefer your distribution's packages, install them and run `./install.sh` without `--venv`:

| Distribution | Dependencies |
| --- | --- |
| Debian / Ubuntu / Mint / Pop!_OS | `sudo apt install python3 python3-venv python3-pyqt6 python3-pyqt6.qtdbus python3-pil` |
| Fedora | `sudo dnf install python3 python3-pyqt6 python3-pillow` |
| Arch Linux / Manjaro | `sudo pacman -S python python-pyqt6 python-pillow` |
| openSUSE | `sudo zypper install python3 python313-PyQt6 python313-Pillow` (names may carry your Python version) |

The installer adds `~/.local/bin/squibild`, an app-grid entry, the app icon and AppStream metadata, and creates `~/Pictures/Squibild`. Keep the extracted folder where it is, because the launcher runs the code from it.

### Run from source

```bash
git clone https://github.com/jpalmercht-create/squibild.git
cd squibild
python3 -m venv .venv
.venv/bin/pip install .
.venv/bin/squibild
```

Or, with the system packages installed: `python3 -m squibild`

### Bind Print Screen globally (GNOME Wayland)

```bash
./install.sh --bind-print
```

This registers a GNOME custom shortcut so <kbd>Print Screen</kbd> starts a Squibild region capture. You can also click **Bind in GNOME (Wayland)** in Squibild's Settings. On other desktops, add a custom shortcut that runs `squibild --capture region`.

### Uninstall the per-user install

```bash
./install.sh --uninstall
```

This removes the launcher, desktop entry and icons. Your captures in `~/Pictures/Squibild` are kept.

## Wayland and X11

- **Wayland:** Wayland does not let applications read the screen directly, so Squibild asks the XDG Desktop Portal for a silent full-screen grab and then shows its own selection overlay. Install `xdg-desktop-portal` and the portal backend for your desktop (`xdg-desktop-portal-gnome`, `-kde`, `-wlr`, ...). If the portal is unavailable, Squibild falls back to `gnome-screenshot`, `grim` (wlroots compositors such as Sway) or `spectacle` (KDE).
- **X11:** Squibild uses the portal when available and otherwise grabs the screen directly through Qt, or uses `gnome-screenshot` / `spectacle`.
- Window capture uses the desktop's own window picker through the portal where supported.

## Keyboard shortcuts

Tool hotkeys are single keys and can be reassigned in Settings > Hotkeys. They are inactive while you type in a text box.

| Shortcut | Action |
| --- | --- |
| <kbd>Print Screen</kbd> | Capture a region (configurable in Settings) |
| <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>W</kbd> | Capture a window |
| <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>F</kbd> | Capture the full screen |
| <kbd>S</kbd> | Select |
| <kbd>D</kbd> | Draw |
| <kbd>E</kbd> | Erase |
| <kbd>A</kbd> | Arrow |
| <kbd>L</kbd> | Line |
| <kbd>R</kbd> | Rectangle |
| <kbd>O</kbd> | Ellipse |
| <kbd>C</kbd> | Callout |
| <kbd>T</kbd> | Text |
| <kbd>H</kbd> | Highlight |
| <kbd>B</kbd> | Blur |
| <kbd>N</kbd> | Step |
| <kbd>F</kbd> | Fill |
| <kbd>X</kbd> | Cut Out |
| <kbd>K</kbd> | Crop |
| <kbd>I</kbd> | Insert |
| <kbd>G</kbd> | Effects |
| <kbd>Ctrl</kbd>+<kbd>Z</kbd> / <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>Z</kbd> | Undo / Redo |
| <kbd>Ctrl</kbd>+<kbd>C</kbd> / <kbd>Ctrl</kbd>+<kbd>V</kbd> | Copy / paste the selection |
| <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>C</kbd> | Copy the image to the clipboard |
| <kbd>Ctrl</kbd>+<kbd>S</kbd> | Save / export |
| <kbd>Delete</kbd> | Delete the selected object, or clear the highlighted area of the image |
| <kbd>Esc</kbd> | Cancel the current action or capture |

## Command line

```bash
squibild                       # open the editor
squibild --capture region      # start a region capture
squibild --capture window
squibild --capture fullscreen
squibild --library             # open the Library view
squibild --version
```

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md). To run the tests:

```bash
QT_QPA_PLATFORM=offscreen python -m pytest -q tests
```

## License

Squibild's code and built-in stamps are released under the [MIT License](LICENSE). Copyright (c) 2026 Joseph Palmer.

The Squibild squirrel icon and logo are the original artwork of Joseph Palmer. Copyright (c) 2026 Joseph Palmer, all rights reserved. They are not covered by the MIT License and may not be reused without permission. See [ICON-LICENSE.md](ICON-LICENSE.md).

#!/usr/bin/env python3
"""bastille-files — File manager with age/GPG encryption and archive support."""
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
import sys, os, subprocess, shutil, stat
from pathlib import Path
from gi.repository import Gtk, Adw, Gio, GLib

for _p in ("/usr/local/lib/bastille-shell",
           os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "lib", "bastille-shell")):
    if os.path.isdir(_p):
        sys.path.insert(0, _p)
try:
    import appstyle      # shared Bastille app look
except Exception:        # the app must still start without it
    appstyle = None

APP_ID = "org.bastilleos.Files"
HOME = Path.home()

MIME_ICONS = {
    "dir":  "folder-symbolic",
    ".py":  "text-x-script-symbolic",
    ".sh":  "text-x-script-symbolic",
    ".md":  "text-x-generic-symbolic",
    ".txt": "text-x-generic-symbolic",
    ".pdf": "x-office-document-symbolic",
    ".png": "image-x-generic-symbolic",
    ".jpg": "image-x-generic-symbolic",
    ".jpeg":"image-x-generic-symbolic",
    ".mp3": "audio-x-generic-symbolic",
    ".flac":"audio-x-generic-symbolic",
    ".ogg": "audio-x-generic-symbolic",
    ".mp4": "video-x-generic-symbolic",
    ".mkv": "video-x-generic-symbolic",
    ".zip": "package-x-generic-symbolic",
    ".tar": "package-x-generic-symbolic",
    ".gz":  "package-x-generic-symbolic",
    ".age": "channel-secure-symbolic",
    ".gpg": "channel-secure-symbolic",
    ".asc": "channel-secure-symbolic",
}

def icon_for(path: Path) -> str:
    if path.is_dir():
        return "folder-symbolic"
    return MIME_ICONS.get(path.suffix.lower(), "text-x-generic-symbolic")

def fmt_size(n: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if n < 1024:
            return f"{n:.0f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


class FileRow(Gtk.FlowBoxChild):
    def __init__(self, path: Path):
        super().__init__()
        self.path = path
        tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        tile.set_halign(Gtk.Align.CENTER)
        tile.set_valign(Gtk.Align.CENTER)
        tile.set_size_request(104, 100)
        tile.set_margin_top(10); tile.set_margin_bottom(10)
        tile.add_css_class("b2-file-tile")
        icon = Gtk.Image.new_from_icon_name(icon_for(path))
        icon.set_pixel_size(42)
        tile.append(icon)
        name = Gtk.Label(label=path.name, xalign=0.5, wrap=True, ellipsize=3)
        name.set_max_width_chars(14)
        name.add_css_class("b2-file-name")
        tile.append(name)

        if path.is_file():
            try:
                size = path.stat().st_size
                detail = fmt_size(size)
            except Exception:
                detail = "File"
        elif path.is_dir():
            detail = "Folder"
        else:
            detail = "File"
        meta = Gtk.Label(label=detail)
        meta.add_css_class("caption")
        meta.add_css_class("dim-label")
        tile.append(meta)

        if path.suffix.lower() in (".age", ".gpg", ".asc"):
            lock = Gtk.Image.new_from_icon_name("changes-prevent-symbolic")
            lock.set_tooltip_text("Encrypted file")
            tile.append(lock)
        self.set_child(tile)


class FilesWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        try:    # Match the supplied 3-pane Files reference and app styling.
            import sys as _sys
            _sys.path.insert(0, "/usr/local/lib/bastille-shell")
            import bdesign as _bdesign
            _bdesign.apply(self)
        except Exception:  # noqa: BLE001
            pass
        self.add_css_class("bapp")
        self.set_title("Files")
        self.set_default_size(1024, 680)
        self._cwd = HOME
        self._history = [HOME]
        self._hist_pos = 0

        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        # Header
        hdr = Adw.HeaderBar()
        self._path_entry = Adw.EntryRow()
        self._path_entry.set_title("Path")
        self._path_entry.set_text(str(HOME))
        self._path_entry.connect("apply", self._on_path_enter)
        path_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        path_bar.set_hexpand(True)

        self._back_btn = Gtk.Button.new_from_icon_name("go-previous-symbolic")
        self._back_btn.connect("clicked", self._go_back)
        self._back_btn.set_sensitive(False)
        self._fwd_btn = Gtk.Button.new_from_icon_name("go-next-symbolic")
        self._fwd_btn.connect("clicked", self._go_forward)
        self._fwd_btn.set_sensitive(False)
        up_btn = Gtk.Button.new_from_icon_name("go-up-symbolic")
        up_btn.connect("clicked", self._go_up)
        home_btn = Gtk.Button.new_from_icon_name("user-home-symbolic")
        home_btn.connect("clicked", lambda _: self._navigate(HOME))

        hdr.pack_start(self._back_btn)
        hdr.pack_start(self._fwd_btn)
        hdr.pack_start(up_btn)
        hdr.pack_start(home_btn)

        # Action menu
        menu_btn = Gtk.MenuButton()
        menu_btn.set_icon_name("open-menu-symbolic")
        menu = Gio.Menu()
        menu.append("New folder", "win.new_folder")
        menu.append("Encrypt selected (age)", "win.encrypt_age")
        menu.append("Decrypt selected", "win.decrypt")
        menu.append("Encrypt selected (GPG)", "win.encrypt_gpg")
        menu.append("Delete selected", "win.delete")
        menu_btn.set_menu_model(menu)
        hdr.pack_end(menu_btn)
        hdr.set_title_widget(Adw.WindowTitle.new("Files", ""))
        main_box.append(hdr)

        # Breadcrumb / path
        self._breadcrumb = Gtk.Label()
        self._breadcrumb.set_halign(Gtk.Align.START)
        self._breadcrumb.set_margin_start(16)
        self._breadcrumb.set_margin_top(6)
        self._breadcrumb.set_margin_bottom(4)
        self._breadcrumb.add_css_class("caption")
        self._breadcrumb.add_css_class("dim-label")
        main_box.append(self._breadcrumb)

        # File list
        self._file_list = Gtk.FlowBox()
        self._file_list.set_selection_mode(Gtk.SelectionMode.MULTIPLE)
        self._file_list.set_min_children_per_line(3)
        self._file_list.set_max_children_per_line(7)
        self._file_list.set_column_spacing(8)
        self._file_list.set_row_spacing(8)
        self._file_list.set_homogeneous(True)
        self._file_list.add_css_class("b2-files-grid")
        self._file_list.set_filter_func(self._filter_file_row)
        self._file_list.set_margin_start(12); self._file_list.set_margin_end(12)
        self._file_list.set_margin_bottom(8)
        self._file_list.connect("child-activated", self._on_row_activated)
        self._file_list.connect("selected-children-changed", self._on_selection_changed)

        # Right-click menu
        gesture = Gtk.GestureClick()
        gesture.set_button(3)
        gesture.connect("pressed", self._on_right_click)
        self._file_list.add_controller(gesture)

        scroll = Gtk.ScrolledWindow()
        scroll.set_child(self._file_list)
        scroll.set_vexpand(True)
        scroll.set_hexpand(True)

        center = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        center_head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        center_head.set_margin_start(12); center_head.set_margin_end(12)
        center_head.set_margin_top(8); center_head.set_margin_bottom(4)
        self._search_entry = Gtk.SearchEntry(hexpand=True)
        self._search_entry.set_placeholder_text("Search this folder")
        self._search_entry.connect("search-changed", lambda *_: self._apply_file_filter())
        center_head.append(self._search_entry)
        self._encrypted_toggle = Gtk.ToggleButton(label="Encrypted")
        self._encrypted_toggle.connect("toggled", lambda b: self._apply_file_filter())
        center_head.append(self._encrypted_toggle)
        center.append(center_head)
        center.append(scroll)

        # Places and file inspector mirror the three-column reference layout.
        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        places = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        places.set_size_request(160, -1)
        places.add_css_class("bsidebar")
        places.add_css_class("sidebar-pane")
        places_title = Gtk.Label(label="PLACES", xalign=0)
        places_title.add_css_class("bsection")
        places.append(places_title)
        for name, folder, icon in (
            ("Home", HOME, "user-home-symbolic"),
            ("Documents", HOME / "Documents", "folder-documents-symbolic"),
            ("Downloads", HOME / "Downloads", "folder-download-symbolic"),
            ("Music", HOME / "Music", "folder-music-symbolic"),
            ("Pictures", HOME / "Pictures", "folder-pictures-symbolic"),
            ("Videos", HOME / "Videos", "folder-videos-symbolic"),
        ):
            place = Gtk.Button()
            place.add_css_class("flat")
            place.set_halign(Gtk.Align.FILL)
            line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            line.set_margin_start(8); line.set_margin_end(8)
            line.append(Gtk.Image.new_from_icon_name(icon))
            line.append(Gtk.Label(label=name, xalign=0, hexpand=True))
            place.set_child(line)
            place.connect("clicked", lambda _b, p=folder: self._navigate(p))
            places.append(place)
        body.append(places)
        body.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        body.append(center)

        self._inspector = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._inspector.set_size_request(210, -1)
        self._inspector.set_margin_start(14); self._inspector.set_margin_end(14)
        self._inspector.set_margin_top(16)
        self._inspector_title = Gtk.Label(label="No selection", xalign=0, wrap=True)
        self._inspector_title.add_css_class("heading")
        self._inspector_icon = Gtk.Image.new_from_icon_name("text-x-generic-symbolic")
        self._inspector_icon.set_pixel_size(48)
        self._inspector_icon.set_halign(Gtk.Align.START)
        self._inspector_meta = Gtk.Label(label="Select a file to see its details.", xalign=0, wrap=True)
        self._inspector_meta.add_css_class("dim-label")
        self._inspector_path = Gtk.Label(label="", xalign=0, wrap=True, selectable=True)
        self._inspector_path.add_css_class("caption")
        for widget in (self._inspector_icon, self._inspector_title, self._inspector_meta,
                       Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), self._inspector_path):
            self._inspector.append(widget)
        body.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        body.append(self._inspector)
        main_box.append(body)

        # Status bar
        self._status = Gtk.Label()
        self._status.add_css_class("caption")
        self._status.add_css_class("dim-label")
        self._status.set_halign(Gtk.Align.START)
        self._status.set_margin_start(16)
        self._status.set_margin_bottom(8)
        main_box.append(self._status)

        self.set_content(main_box)

        # Actions
        for name, cb in [
            ("new_folder", self._new_folder),
            ("encrypt_age", self._encrypt_age),
            ("decrypt", self._decrypt),
            ("encrypt_gpg", self._encrypt_gpg),
            ("delete", self._delete_selected),
        ]:
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", cb)
            self.add_action(a)

        self._navigate(HOME)

    def _navigate(self, path: Path):
        if not path.is_dir():
            return
        self._cwd = path
        # Update history
        if self._hist_pos < len(self._history) - 1:
            self._history = self._history[:self._hist_pos + 1]
        if not self._history or self._history[-1] != path:
            self._history.append(path)
            self._hist_pos = len(self._history) - 1
        self._refresh()

    def _refresh(self):
        while self._file_list.get_first_child():
            self._file_list.remove(self._file_list.get_first_child())

        self._breadcrumb.set_label(str(self._cwd))
        self._back_btn.set_sensitive(self._hist_pos > 0)
        self._fwd_btn.set_sensitive(self._hist_pos < len(self._history) - 1)

        try:
            entries = sorted(self._cwd.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except PermissionError:
            self._file_list.append(Gtk.Label(label="Permission denied", margin_top=20, margin_bottom=20))
            return

        for entry in entries:
            if entry.name.startswith("."):
                continue
            self._file_list.append(FileRow(entry))

        self._apply_file_filter()

    def _filter_file_row(self, row):
        if not isinstance(row, FileRow):
            return True
        query = self._search_entry.get_text().strip().casefold()
        name_matches = not query or query in row.path.name.casefold()
        encrypted = row.path.suffix.lower() in (".age", ".gpg", ".asc")
        return name_matches and (not self._encrypted_toggle.get_active() or encrypted)

    def _apply_file_filter(self):
        if not hasattr(self, "_file_list"):
            return
        self._file_list.invalidate_filter()
        visible = 0
        row = self._file_list.get_first_child()
        while row:
            if isinstance(row, FileRow) and self._filter_file_row(row):
                visible += 1
            row = row.get_next_sibling()
        self._status.set_label(f"{visible} items")

    def _on_selection_changed(self, flowbox):
        rows = [child for child in flowbox.get_selected_children() if isinstance(child, FileRow)]
        row = rows[0] if rows else None
        if row is None:
            self._inspector_title.set_label("No selection")
            self._inspector_icon.set_from_icon_name("text-x-generic-symbolic")
            self._inspector_meta.set_label("Select a file to see its details.")
            self._inspector_path.set_label("")
            return
        path = row.path
        self._inspector_title.set_label(path.name)
        self._inspector_icon.set_from_icon_name(icon_for(path))
        try:
            info = path.stat()
            kind = "Folder" if path.is_dir() else path.suffix.lstrip(".").upper() or "File"
            detail = kind if path.is_dir() else f"{kind} · {fmt_size(info.st_size)}"
            detail += "\nModified " + __import__("datetime").datetime.fromtimestamp(info.st_mtime).strftime("%b %d, %Y %H:%M")
        except OSError:
            detail = "Item details unavailable"
        self._inspector_meta.set_label(detail)
        self._inspector_path.set_label(str(path))

    def _on_row_activated(self, lb, row):
        if isinstance(row, FileRow):
            if row.path.is_dir():
                self._navigate(row.path)
            else:
                self._open_file(row.path)

    def _open_file(self, path: Path):
        if path.suffix.lower() in (".age", ".gpg"):
            self._decrypt_file(path)
            return
        try:
            subprocess.Popen(["xdg-open", str(path)])
        except Exception:
            pass

    def _go_back(self, *_):
        if self._hist_pos > 0:
            self._hist_pos -= 1
            self._cwd = self._history[self._hist_pos]
            self._refresh()

    def _go_forward(self, *_):
        if self._hist_pos < len(self._history) - 1:
            self._hist_pos += 1
            self._cwd = self._history[self._hist_pos]
            self._refresh()

    def _go_up(self, *_):
        parent = self._cwd.parent
        if parent != self._cwd:
            self._navigate(parent)

    def _on_path_enter(self, entry):
        p = Path(entry.get_text())
        if p.is_dir():
            self._navigate(p)

    def _selected_paths(self):
        return [row.path for row in self._file_list.get_selected_children()
                if isinstance(row, FileRow)]

    def _on_right_click(self, gesture, n, x, y):
        row = self._file_list.get_child_at_pos(int(x), int(y))
        if row and isinstance(row, FileRow):
            self._file_list.select_child(row)

    def _new_folder(self, *_):
        dlg = Adw.MessageDialog.new(self)
        dlg.set_heading("New folder")
        entry = Gtk.Entry(); entry.set_placeholder_text("Folder name")
        entry.set_margin_start(16); entry.set_margin_end(16)
        dlg.set_extra_child(entry)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("ok", "Create")
        dlg.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        def resp(d, r):
            if r == "ok" and entry.get_text():
                (self._cwd / entry.get_text()).mkdir(exist_ok=True)
                self._refresh()
        dlg.connect("response", resp)
        dlg.present()

    def _encrypt_age(self, *_):
        paths = self._selected_paths()
        if not paths:
            return
        dlg = Adw.MessageDialog.new(self)
        dlg.set_heading("Encrypt with age")
        entry = Gtk.PasswordEntry()
        entry.set_show_peek_icon(True)
        entry.set_placeholder_text("Passphrase")
        entry.set_margin_start(16); entry.set_margin_end(16)
        dlg.set_extra_child(entry)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("ok", "Encrypt")
        dlg.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        def resp(d, r):
            if r == "ok" and entry.get_text():
                for p in paths:
                    out = p.with_suffix(p.suffix + ".age")
                    try:
                        subprocess.run(
                            ["age", "-p", "-o", str(out)],
                            input=entry.get_text() + "\n" + entry.get_text() + "\n",
                            stdin=subprocess.PIPE, text=True, timeout=30)
                    except Exception as e:
                        print(f"[bastille-files] age encrypt error: {e}")
                self._refresh()
        dlg.connect("response", resp)
        dlg.present()

    def _decrypt_file(self, path: Path):
        dlg = Adw.MessageDialog.new(self)
        dlg.set_heading("Decrypt file")
        dlg.set_body(f"Enter passphrase to decrypt {path.name}")
        entry = Gtk.PasswordEntry()
        entry.set_show_peek_icon(True)
        entry.set_placeholder_text("Passphrase")
        entry.set_margin_start(16); entry.set_margin_end(16)
        dlg.set_extra_child(entry)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("ok", "Decrypt")
        dlg.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        def resp(d, r):
            if r == "ok":
                out = path.with_suffix("")
                try:
                    if path.suffix == ".age":
                        subprocess.run(
                            ["age", "-d", "-o", str(out), str(path)],
                            input=entry.get_text(), text=True, timeout=30)
                    else:
                        subprocess.run(
                            ["gpg", "--batch", "--yes", "--passphrase", entry.get_text(),
                             "-o", str(out), "--decrypt", str(path)],
                            text=True, timeout=30)
                    self._refresh()
                except Exception as e:
                    print(f"[bastille-files] decrypt error: {e}")
        dlg.connect("response", resp)
        dlg.present()

    def _decrypt(self, *_):
        paths = self._selected_paths()
        for p in paths:
            if p.suffix.lower() in (".age", ".gpg"):
                self._decrypt_file(p)

    def _encrypt_gpg(self, *_):
        paths = self._selected_paths()
        if not paths:
            return
        dlg = Adw.MessageDialog.new(self)
        dlg.set_heading("Encrypt with GPG")
        entry = Gtk.Entry(); entry.set_placeholder_text("Recipient key ID or email")
        entry.set_margin_start(16); entry.set_margin_end(16)
        dlg.set_extra_child(entry)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("ok", "Encrypt")
        dlg.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        def resp(d, r):
            if r == "ok" and entry.get_text():
                for p in paths:
                    try:
                        subprocess.run(
                            ["gpg", "--batch", "--yes", "--encrypt",
                             "-r", entry.get_text(), str(p)],
                            text=True, timeout=30)
                    except Exception as e:
                        print(f"[bastille-files] gpg encrypt error: {e}")
                self._refresh()
        dlg.connect("response", resp)
        dlg.present()

    def _delete_selected(self, *_):
        paths = self._selected_paths()
        if not paths:
            return
        dlg = Adw.MessageDialog.new(self)
        dlg.set_heading("Delete files?")
        dlg.set_body(f"Permanently delete {len(paths)} item(s)?")
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("delete", "Delete")
        dlg.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        def resp(d, r):
            if r == "delete":
                for p in paths:
                    try:
                        if p.is_dir():
                            shutil.rmtree(p)
                        else:
                            p.unlink()
                    except Exception as e:
                        print(f"[bastille-files] delete error: {e}")
                self._refresh()
        dlg.connect("response", resp)
        dlg.present()


class FilesApp(Adw.Application):
    """Opens a window on activate, and on `bastille-files <folder>` / xdg-open of a directory."""

    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)
        self.connect("activate", lambda a: self._window(None))
        self.connect("open", self._on_open)

    def _window(self, path):
        if appstyle:
            appstyle.install()
        win = FilesWindow(self)
        if path is not None and path.is_dir():
            win._navigate(path)
        win.present()

    def _on_open(self, app, files, _n, _hint):
        for f in files:
            p = Path(f.get_path() or "")
            self._window(p if p.is_dir() else p.parent)


if __name__ == "__main__":
    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
    sys.exit(FilesApp().run(sys.argv))

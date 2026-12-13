#!/usr/bin/env python3
"""bastille-music — GStreamer music player with library management."""
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gst', '1.0')
import sys, os, json, threading
from pathlib import Path
from gi.repository import Gtk, Adw, Gio, GLib, Gst

APP_ID = "org.bastilleos.Music"
MUSIC_DIRS = [Path.home() / "Music", Path("/media")]
SUPPORTED = {".mp3", ".flac", ".ogg", ".opus", ".m4a", ".wav", ".aac"}
STATE_FILE = Path.home() / ".local/share/bastille-music/state.json"

Gst.init(None)


def scan_library(dirs):
    tracks = []
    for d in dirs:
        if not d.exists():
            continue
        for p in d.rglob("*"):
            if p.suffix.lower() in SUPPORTED:
                tracks.append(str(p))
    return sorted(tracks)


def track_name(path: str) -> str:
    return Path(path).stem

def track_artist(path: str) -> str:
    parts = Path(path).parts
    if len(parts) >= 2:
        return parts[-2]
    return "Unknown Artist"

def fmt_time(secs: int) -> str:
    m, s = divmod(int(secs), 60)
    return f"{m}:{s:02d}"


class TrackRow(Gtk.ListBoxRow):
    def __init__(self, path: str, idx: int, favourite=False, on_favourite=None):
        super().__init__()
        self.path = path
        self.idx = idx
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        box.set_margin_start(12); box.set_margin_end(12)
        box.set_margin_top(8); box.set_margin_bottom(8)

        num = Gtk.Label(label=str(idx + 1))
        num.set_width_chars(3)
        num.add_css_class("dim-label")
        num.add_css_class("caption")
        num.set_xalign(1)

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title_lbl = Gtk.Label(label=track_name(path))
        title_lbl.set_halign(Gtk.Align.START)
        title_lbl.set_ellipsize(3)  # PANGO_ELLIPSIZE_END
        artist_lbl = Gtk.Label(label=track_artist(path))
        artist_lbl.set_halign(Gtk.Align.START)
        artist_lbl.add_css_class("caption")
        artist_lbl.add_css_class("dim-label")
        info.append(title_lbl); info.append(artist_lbl)
        info.set_hexpand(True)

        box.append(num); box.append(info)
        self._favourite = Gtk.Button.new_from_icon_name(
            "starred-symbolic" if favourite else "non-starred-symbolic")
        self._favourite.add_css_class("flat")
        self._favourite.set_tooltip_text("Remove from favourites" if favourite else "Add to favourites")
        self._favourite.connect("clicked", lambda *_: on_favourite(path) if on_favourite else None)
        box.append(self._favourite)
        self.append(box)
        self._title_lbl = title_lbl


class MusicWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        try:    # Bastille design kit: same look as Settings
            import sys as _sys
            _sys.path.insert(0, "/usr/local/lib/bastille-shell")
            import bdesign as _bd
            _bd.apply(self)
        except Exception:  # noqa: BLE001
            pass
        self.set_title("Music")
        self.set_default_size(1024, 680)
        self._tracks = []
        try:
            self._state = json.loads(STATE_FILE.read_text())
        except Exception:
            self._state = {"favourites": [], "folders": [str(p) for p in MUSIC_DIRS]}
        for folder in self._state.get("folders", []):
            path = Path(folder)
            if path not in MUSIC_DIRS:
                MUSIC_DIRS.append(path)
        self._favourites = set(self._state.get("favourites", []))
        self._mode = "Library"
        self._album_filter = None
        self._current = -1
        self._playing = False
        self._duration = 0
        self._seek_update = True

        # GStreamer playbin
        self._player = Gst.ElementFactory.make("playbin", "player")
        if self._player:
            bus = self._player.get_bus()
            bus.add_signal_watch()
            bus.connect("message", self._on_gst_message)

        # Layout
        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        hdr = Adw.HeaderBar()
        hdr.set_title_widget(Adw.WindowTitle.new("Music", ""))
        add_btn = Gtk.Button()
        add_btn.set_icon_name("folder-music-symbolic")
        add_btn.set_tooltip_text("Add folder")
        add_btn.connect("clicked", self._add_folder)
        scan_btn = Gtk.Button()
        scan_btn.set_icon_name("view-refresh-symbolic")
        scan_btn.set_tooltip_text("Scan library")
        scan_btn.connect("clicked", self._scan)
        hdr.pack_end(add_btn)
        hdr.pack_end(scan_btn)
        main_box.append(hdr)

        # Now playing bar
        now_playing = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        now_playing.set_margin_start(16); now_playing.set_margin_end(16)
        now_playing.set_margin_top(8); now_playing.set_margin_bottom(8)
        now_playing.set_size_request(-1, 84)

        self._art_icon = Gtk.Image.new_from_icon_name("audio-x-generic-symbolic")
        self._art_icon.set_pixel_size(64)
        self._title_lbl = Gtk.Label(label="Nothing playing")
        self._title_lbl.add_css_class("title-2")
        self._artist_lbl = Gtk.Label(label="")
        self._artist_lbl.add_css_class("dim-label")

        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        top_row.set_halign(Gtk.Align.START)
        top_row.set_hexpand(True)
        top_row.append(self._art_icon)
        meta_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        meta_box.set_valign(Gtk.Align.CENTER)
        meta_box.append(self._title_lbl); meta_box.append(self._artist_lbl)
        top_row.append(meta_box)

        # Progress
        time_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._pos_lbl = Gtk.Label(label="0:00"); self._pos_lbl.add_css_class("caption")
        self._dur_lbl = Gtk.Label(label="0:00"); self._dur_lbl.add_css_class("caption")
        self._seek = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL)
        self._seek.set_hexpand(True)
        self._seek.set_draw_value(False)
        self._seek.set_range(0, 100)
        self._seek.connect("change-value", self._on_seek)
        time_row.append(self._pos_lbl); time_row.append(self._seek); time_row.append(self._dur_lbl)
        time_row.set_size_request(240, -1)

        # Controls
        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        controls.set_halign(Gtk.Align.CENTER)
        self._prev_btn = Gtk.Button.new_from_icon_name("media-skip-backward-symbolic")
        self._prev_btn.connect("clicked", self._prev)
        self._play_btn = Gtk.Button.new_from_icon_name("media-playback-start-symbolic")
        self._play_btn.add_css_class("suggested-action")
        self._play_btn.set_size_request(54, 54)
        self._play_btn.connect("clicked", self._play_pause)
        self._next_btn = Gtk.Button.new_from_icon_name("media-skip-forward-symbolic")
        self._next_btn.connect("clicked", self._next)
        self._vol = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL)
        self._vol.set_size_request(100, -1)
        self._vol.set_range(0, 1)
        self._vol.set_value(0.8)
        self._vol.connect("value-changed", self._on_volume)
        vol_icon = Gtk.Image.new_from_icon_name("audio-volume-medium-symbolic")
        controls.append(self._prev_btn)
        controls.append(self._play_btn)
        controls.append(self._next_btn)
        controls.append(vol_icon)
        controls.append(self._vol)

        # Library workspace: navigation and album collection above the song list.
        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        sidebar.set_size_request(190, -1)
        sidebar.add_css_class("sidebar-pane")
        self._search_entry = Gtk.SearchEntry()
        self._search_entry.set_placeholder_text("Search library…")
        self._search_entry.set_margin_start(10); self._search_entry.set_margin_end(10)
        self._search_entry.set_margin_top(10); self._search_entry.set_margin_bottom(10)
        self._search_entry.connect("search-changed", lambda *_: self._apply_filter())
        sidebar.append(self._search_entry)
        self._mode_buttons = {}
        for mode, icon in (("Library", "view-grid-symbolic"), ("Albums", "media-optical-symbolic"),
                            ("Songs", "audio-x-generic-symbolic"), ("Artists", "avatar-default-symbolic"),
                            ("Favourites", "starred-symbolic")):
            button = Gtk.ToggleButton()
            button.add_css_class("flat")
            button.set_halign(Gtk.Align.FILL)
            line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            line.set_margin_start(8); line.set_margin_end(8)
            line.append(Gtk.Image.new_from_icon_name(icon))
            line.append(Gtk.Label(label=mode, xalign=0, hexpand=True))
            button.set_child(line)
            button.connect("clicked", lambda _b, m=mode: self._set_mode(m))
            self._mode_buttons[mode] = button
            sidebar.append(button)
        body.append(sidebar)
        body.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))

        library = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        library.set_hexpand(True); library.set_vexpand(True)
        library.set_margin_start(18); library.set_margin_end(18)
        self._library_heading = Gtk.Label(label="Albums", xalign=0)
        self._library_heading.add_css_class("title-2")
        library.append(self._library_heading)
        self._album_flow = Gtk.FlowBox()
        self._album_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self._album_flow.set_min_children_per_line(2)
        self._album_flow.set_max_children_per_line(5)
        self._album_flow.set_column_spacing(12); self._album_flow.set_row_spacing(12)
        self._album_flow.set_homogeneous(True)
        self._album_scroll = Gtk.ScrolledWindow()
        self._album_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER)
        self._album_scroll.set_min_content_height(150)
        self._album_scroll.set_child(self._album_flow)
        library.append(self._album_scroll)

        self._track_heading = Gtk.Label(label="All songs", xalign=0)
        self._track_heading.add_css_class("heading")
        library.append(self._track_heading)

        # Track list
        self._track_list = Gtk.ListBox()
        self._track_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._track_list.add_css_class("boxed-list")
        self._track_list.set_filter_func(self._filter_track)
        self._track_list.connect("row-activated", self._on_track_activated)
        scroll = Gtk.ScrolledWindow()
        scroll.set_child(self._track_list)
        scroll.set_vexpand(True)
        library.append(scroll)
        body.append(library)
        main_box.append(body)

        main_box.append(Gtk.Separator())
        now_playing.add_css_class("b2-panel")
        now_playing.set_margin_start(18); now_playing.set_margin_end(18)
        now_playing.set_margin_bottom(8)
        now_playing.append(top_row)
        now_playing.append(controls)
        now_playing.append(time_row)
        main_box.append(now_playing)

        self.set_content(main_box)

        # Position update timer
        GLib.timeout_add(500, self._update_position)
        self._scan(None)

    def _scan(self, *_):
        if getattr(self, "_scan_running", False):
            return
        self._scan_running = True
        threading.Thread(target=self._scan_worker, daemon=True).start()

    def _scan_worker(self):
        tracks = scan_library(MUSIC_DIRS)
        GLib.idle_add(self._finish_scan, tracks)

    def _finish_scan(self, tracks):
        self._tracks = tracks
        self._track_indices = {path: idx for idx, path in enumerate(tracks)}
        self._scan_running = False
        self._render_library()
        self._track_heading.set_label(f"{len(tracks)} songs" if tracks else "No music found")
        return False

    def _set_mode(self, mode):
        self._mode = mode
        for name, button in self._mode_buttons.items():
            button.set_active(name == mode)
        self._album_filter = None
        self._library_heading.set_label("Albums" if mode in ("Library", "Albums") else mode)
        self._album_scroll.set_visible(mode in ("Library", "Albums"))
        self._track_heading.set_label("Favourites" if mode == "Favourites" else "All songs")
        self._render_library()

    def _filter_track(self, row):
        if not isinstance(row, TrackRow):
            return True
        query = self._search_entry.get_text().strip().casefold()
        path = Path(row.path)
        if query and query not in track_name(row.path).casefold() and query not in track_artist(row.path).casefold():
            return False
        if self._mode == "Favourites" and row.path not in self._favourites:
            return False
        if self._album_filter and path.parent != self._album_filter:
            return False
        return True

    def _apply_filter(self):
        self._track_list.invalidate_filter()

    def _render_library(self):
        while self._track_list.get_first_child():
            self._track_list.remove(self._track_list.get_first_child())
        ordered = list(self._tracks)
        if self._mode == "Artists":
            ordered.sort(key=lambda p: (track_artist(p).casefold(), track_name(p).casefold()))
        elif self._mode == "Albums":
            ordered.sort(key=lambda p: (Path(p).parent.name.casefold(), track_name(p).casefold()))
        else:
            ordered.sort(key=lambda p: track_name(p).casefold())
        for idx, path in enumerate(ordered):
            self._track_list.append(TrackRow(path, self._track_indices[path], path in self._favourites,
                                             self._toggle_favourite))
        while self._album_flow.get_first_child():
            self._album_flow.remove(self._album_flow.get_first_child())
        albums = {}
        for path in self._tracks:
            albums.setdefault(Path(path).parent, []).append(path)
        for folder, tracks in sorted(albums.items(), key=lambda item: item[0].name.casefold())[:15]:
            tile = Gtk.Button()
            tile.add_css_class("flat")
            tile.add_css_class("b2-card")
            stack = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            cover = Gtk.Image.new_from_icon_name("audio-x-generic-symbolic")
            cover.set_pixel_size(42)
            stack.append(cover)
            title = Gtk.Label(label=folder.name, xalign=0, ellipsize=3)
            title.add_css_class("heading")
            artist = Gtk.Label(label=track_artist(tracks[0]), xalign=0, ellipsize=3)
            artist.add_css_class("caption"); artist.add_css_class("dim-label")
            stack.append(title); stack.append(artist)
            tile.set_child(stack)
            tile.connect("clicked", lambda _b, f=folder: self._select_album(f))
            self._album_flow.append(tile)
        self._apply_filter()

    def _select_album(self, folder):
        self._mode = "Albums"
        for name, button in self._mode_buttons.items():
            button.set_active(name == "Albums")
        self._album_filter = folder
        self._track_heading.set_label(folder.name)
        self._apply_filter()

    def _toggle_favourite(self, path):
        if path in self._favourites:
            self._favourites.remove(path)
        else:
            self._favourites.add(path)
        self._state["favourites"] = sorted(self._favourites)
        self._state["folders"] = [str(p) for p in MUSIC_DIRS]
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(self._state, indent=2))
        self._render_library()

    def _add_folder(self, *_):
        dialog = Gtk.FileDialog()
        dialog.select_folder(self, None, self._on_folder_chosen)

    def _on_folder_chosen(self, dialog, result):
        try:
            folder = dialog.select_folder_finish(result)
            if folder:
                MUSIC_DIRS.append(Path(folder.get_path()))
                self._state["folders"] = [str(p) for p in MUSIC_DIRS]
                self._state["favourites"] = sorted(self._favourites)
                STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
                STATE_FILE.write_text(json.dumps(self._state, indent=2))
                self._scan(None)
        except Exception:
            pass

    def _on_track_activated(self, lb, row):
        if isinstance(row, TrackRow):
            self._play_track(row.idx)

    def _play_track(self, idx):
        if idx < 0 or idx >= len(self._tracks):
            return
        self._current = idx
        path = self._tracks[idx]
        if self._player:
            self._player.set_state(Gst.State.NULL)
            self._player.set_property("uri", f"file://{path}")
            self._player.set_state(Gst.State.PLAYING)
        self._playing = True
        self._play_btn.set_icon_name("media-playback-pause-symbolic")
        self._title_lbl.set_label(track_name(path))
        self._artist_lbl.set_label(track_artist(path))

    def _play_pause(self, *_):
        if not self._tracks:
            return
        if self._current == -1:
            self._play_track(0)
            return
        if self._playing:
            if self._player:
                self._player.set_state(Gst.State.PAUSED)
            self._playing = False
            self._play_btn.set_icon_name("media-playback-start-symbolic")
        else:
            if self._player:
                self._player.set_state(Gst.State.PLAYING)
            self._playing = True
            self._play_btn.set_icon_name("media-playback-pause-symbolic")

    def _prev(self, *_):
        if self._current > 0:
            self._play_track(self._current - 1)

    def _next(self, *_):
        if self._current < len(self._tracks) - 1:
            self._play_track(self._current + 1)

    def _on_seek(self, scale, scroll_type, value):
        if self._player and self._duration > 0:
            pos = int(value / 100 * self._duration * Gst.SECOND)
            self._player.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH, pos)

    def _on_volume(self, scale):
        if self._player:
            self._player.set_property("volume", scale.get_value())

    def _update_position(self):
        if self._player and self._playing:
            ok, pos = self._player.query_position(Gst.Format.TIME)
            ok2, dur = self._player.query_duration(Gst.Format.TIME)
            if ok and ok2 and dur > 0:
                secs = pos / Gst.SECOND
                total = dur / Gst.SECOND
                self._duration = total
                self._pos_lbl.set_label(fmt_time(secs))
                self._dur_lbl.set_label(fmt_time(total))
                self._seek.set_value(secs / total * 100)
        return True

    def _on_gst_message(self, bus, message):
        if message.type == Gst.MessageType.EOS:
            GLib.idle_add(self._next)
        elif message.type == Gst.MessageType.ERROR:
            err, _ = message.parse_error()
            print(f"[bastille-music] GStreamer error: {err}")


class MusicApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.connect("activate", lambda a: MusicWindow(a).present())

if __name__ == "__main__":
    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
    sys.exit(MusicApp().run(sys.argv))

#!/usr/bin/env python3
"""bastille-presentations — Presentation launcher (LibreOffice Impress) with recent files."""
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
import sys, os, subprocess, json
from pathlib import Path
from gi.repository import Gtk, Adw, Gio, GLib, Pango

APP_ID = "org.bastilleos.Presentations"
STATE_FILE = Path.home() / ".local/share/bastille-presentations/state.json"
RECENTS_MAX = 20
PRES_EXTS = {".odp", ".ppt", ".pptx", ".fodp"}

def load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except Exception:
        return {"recents": []}

def save_state(state):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)

def add_recent(path: str):
    state = load_state()
    recents = state.get("recents", [])
    if path in recents:
        recents.remove(path)
    recents.insert(0, path)
    state["recents"] = recents[:RECENTS_MAX]
    save_state(state)

def open_impress(path: str | None = None):
    cmd = ["libreoffice", "--impress"]
    if path:
        cmd.append(path)
        add_recent(path)
    try:
        subprocess.Popen(cmd)
        return True, ""
    except FileNotFoundError:
        try:
            subprocess.Popen(["soffice", "--impress"] + ([path] if path else []))
            return True, ""
        except FileNotFoundError:
            return False, "LibreOffice Impress is not installed"


class RecentRow(Adw.ActionRow):
    def __init__(self, path: str):
        super().__init__()
        self.path = path
        p = Path(path)
        self.set_title(p.name)
        self.set_subtitle(str(p.parent))
        self.set_activatable(True)
        icon = Gtk.Image.new_from_icon_name("x-office-presentation-symbolic")
        self.add_prefix(icon)
        if not p.exists():
            self.add_css_class("dim-label")


class PresentationsWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        try:    # Bastille design kit: same look as Settings
            import sys as _sys
            _sys.path.insert(0, "/usr/local/lib/bastille-shell")
            import bdesign as _bd
            _bd.apply(self)
        except Exception:  # noqa: BLE001
            pass
        self.set_title("Presentations")
        self.set_default_size(1024, 680)
        self._state = load_state()
        self._slides = self._state.get("slides") or [
            {"title": "Threat Landscape Q4 2026", "subtitle": "Bastille OS · Security Review",
             "bullets": "State-level adversaries: firmware implants, cold-boot attacks\n"
                        "Network-layer: BGP hijack, DNS spoofing, MITM at ISP level\n"
                        "Physical: evil-maid, USB drop, DMA attacks via Thunderbolt"},
            {"title": "Attack Surface", "subtitle": "Physical · Network · Supply Chain",
             "bullets": "Firmware and boot chain\nNetwork services\nLocal applications"},
            {"title": "Mitigations", "subtitle": "Defence in depth",
             "bullets": "Verified boot\nDefault-deny networking\nSandboxed applications"},
            {"title": "Key Rotation Schedule", "subtitle": "Key management",
             "bullets": "Rotate recovery keys\nVerify offline backups\nRecord audit events"},
            {"title": "Next Steps", "subtitle": "Q4 security plan",
             "bullets": "Complete the review\nAssign owners\nSchedule follow-up"},
        ]
        self._slide_index = 0
        self._loading = False
        self._theme = 0
        self._shapes = list(self._slides[0].get("shapes", []))
        self._image_path = self._slides[0].get("image", "")

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        hdr = Adw.HeaderBar()
        self._title = Adw.WindowTitle.new(self._slides[0]["title"], "")
        hdr.set_title_widget(self._title)
        open_btn = Gtk.Button()
        open_btn.set_icon_name("document-open-symbolic")
        open_btn.set_tooltip_text("Open file…")
        open_btn.connect("clicked", self._open_file)
        hdr.pack_end(open_btn)
        present_btn = Gtk.Button.new_with_label("Present")
        present_btn.set_icon_name("media-playback-start-symbolic")
        present_btn.add_css_class("suggested-action")
        present_btn.connect("clicked", self._new_pres)
        hdr.pack_end(present_btn)
        box.append(hdr)

        toolbar = Gtk.Box(spacing=4, margin_start=10, margin_end=10, margin_top=5, margin_bottom=5)
        toolbar.add_css_class("b2-editor-toolbar")
        for glyph, label, action in (("insert-text-symbolic", "Text", self._focus_slide_text),
                                     ("object-select-symbolic", "Shape", self._insert_shape),
                                     ("image-x-generic-symbolic", "Image", self._insert_image)):
            btn = Gtk.Button(); btn.set_icon_name(glyph); btn.set_tooltip_text(label)
            btn.add_css_class("b2-tool-button")
            btn.connect("clicked", action)
            toolbar.append(btn)
        toolbar.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        for label, style in (("B", "bold"), ("I", "italic"), ("U", "underline")):
            btn = Gtk.ToggleButton(label=label)
            btn.add_css_class("b2-tool-button")
            btn.connect("toggled", self._apply_slide_format, style)
            toolbar.append(btn)
        toolbar.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        layout_btn = Gtk.Button.new_with_label("Layout")
        layout_btn.set_icon_name("view-grid-symbolic")
        layout_btn.add_css_class("b2-tool-button")
        layout_btn.connect("clicked", self._cycle_layout)
        toolbar.append(layout_btn)
        theme_btn = Gtk.Button.new_with_label("Theme")
        theme_btn.set_icon_name("applications-graphics-symbolic")
        theme_btn.add_css_class("b2-tool-button")
        theme_btn.connect("clicked", self._cycle_theme)
        toolbar.append(theme_btn)
        toolbar.append(Gtk.Box(hexpand=True))
        share_btn = Gtk.Button.new_with_label("Share")
        share_btn.set_icon_name("emblem-shared-symbolic")
        share_btn.add_css_class("b2-tool-button")
        share_btn.connect("clicked", self._share)
        toolbar.append(share_btn)
        box.append(toolbar)

        slides_panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        slides_panel.set_size_request(168, -1)
        slides_panel.add_css_class("b2-slides-panel")
        self._slides_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        slides_scroll = Gtk.ScrolledWindow(vexpand=True)
        slides_scroll.set_child(self._slides_list)
        slides_panel.append(slides_scroll)
        add_slide = Gtk.Button.new_with_label("+  Add slide")
        add_slide.connect("clicked", self._add_slide)
        slides_panel.append(add_slide)

        canvas_area = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, vexpand=True,
                              halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        canvas_area.add_css_class("b2-slide-area")
        self._canvas = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self._canvas.set_size_request(580, 326)
        self._canvas.add_css_class("b2-slide-canvas")
        self._canvas.set_margin_start(20); self._canvas.set_margin_end(20)
        self._canvas.set_margin_top(20); self._canvas.set_margin_bottom(20)
        self._slide_label = Gtk.Label(label="BASTILLE OS · SECURITY REVIEW", xalign=0)
        self._slide_label.add_css_class("b2-slide-label")
        self._slide_title = Gtk.Entry()
        self._slide_title.add_css_class("b2-slide-title")
        self._slide_title.connect("changed", self._update_slide)
        self._slide_subtitle = Gtk.Entry()
        self._slide_subtitle.add_css_class("b2-slide-subtitle")
        self._slide_subtitle.connect("changed", self._update_slide)
        self._shapes_view = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._slide_image = Gtk.Picture()
        self._slide_image.set_size_request(120, 80)
        self._slide_image.set_can_shrink(True)
        self._slide_image.set_content_fit(Gtk.ContentFit.CONTAIN)
        self._slide_image.set_halign(Gtk.Align.START)
        self._slide_image.set_visible(False)
        self._slide_bullets = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self._slide_bullets.add_css_class("b2-slide-bullets")
        self._slide_bullets.set_vexpand(True)
        self._install_text_tags()
        self._slide_bullets.get_buffer().connect("changed", self._update_slide)
        self._canvas.append(self._slide_label)
        self._canvas.append(self._slide_title)
        self._canvas.append(self._slide_subtitle)
        self._canvas.append(self._shapes_view)
        self._canvas.append(self._slide_image)
        self._canvas.append(self._slide_bullets)
        canvas_area.append(self._canvas)

        props = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        props.set_size_request(210, -1)
        props.add_css_class("b2-slide-properties")
        props.append(Gtk.Label(label="Slide", xalign=0, css_classes=["b2-section-title"]))
        self._layout_value = Gtk.Label(label="Title + Bullets", xalign=0)
        self._property_row(props, "Layout", self._layout_value)
        self._property_row(props, "Background", self._swatch("#0d1117"))
        self._property_row(props, "Accent", self._swatch("#2a78d6"))
        props.append(Gtk.Separator())
        props.append(Gtk.Label(label="Text", xalign=0, css_classes=["b2-section-title"]))
        self._property_row(props, "Heading", Gtk.Label(label="28px · Bold"))
        self._property_row(props, "Body", Gtk.Label(label="12px · Regular"))
        self._property_row(props, "Font", Gtk.Label(label="System UI"))
        props.append(Gtk.Separator())
        props.append(Gtk.Label(label="Document", xalign=0, css_classes=["b2-section-title"]))
        self._slide_count = Gtk.Label(label="5", xalign=1)
        self._property_row(props, "Slides", self._slide_count)
        self._property_row(props, "Encryption", Gtk.Label(label="age · local"))
        self._property_row(props, "Saved", Gtk.Label(label="Local"))

        right_split = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        right_split.set_start_child(canvas_area)
        right_split.set_end_child(props)
        right_split.set_position(610)
        right_split.set_resize_start_child(True)
        right_split.set_resize_end_child(False)
        body = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        body.set_start_child(slides_panel)
        body.set_end_child(right_split)
        body.set_position(172)
        body.set_resize_start_child(False)
        body.set_resize_end_child(True)
        body.set_vexpand(True)
        box.append(body)
        self.set_content(box)
        self._build_slide_list()
        self._show_slide()

    def _property_row(self, parent, name, value):
        row = Gtk.Box(spacing=8)
        row.add_css_class("b2-property-row")
        row.append(Gtk.Label(label=name, xalign=0, hexpand=True))
        row.append(value)
        parent.append(row)

    @staticmethod
    def _swatch(color):
        swatch = Gtk.Box()
        swatch.set_size_request(18, 18)
        swatch.add_css_class("b2-color-swatch")
        swatch.set_tooltip_text(color)
        return swatch

    def _build_slide_list(self):
        while child := self._slides_list.get_first_child():
            self._slides_list.remove(child)
        for i, slide in enumerate(self._slides):
            thumb = Gtk.Button()
            thumb.add_css_class("b2-slide-thumb")
            if i == self._slide_index:
                thumb.add_css_class("active")
            content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            content.append(Gtk.Label(label="BASTILLE OS" if i == 0 else slide["title"],
                                     xalign=0, wrap=True, css_classes=["b2-slide-thumb-title"]))
            content.append(Gtk.Label(label=f"{i + 1}", xalign=1, css_classes=["b2-slide-number"]))
            thumb.set_child(content)
            thumb.connect("clicked", lambda _b, index=i: self._select_slide(index))
            self._slides_list.append(thumb)

    def _select_slide(self, index):
        self._save_slide()
        self._slide_index = index
        self._build_slide_list()
        self._show_slide()

    def _show_slide(self):
        slide = self._slides[self._slide_index]
        self._loading = True
        self._title.set_title(slide["title"])
        self._slide_title.set_text(slide["title"])
        self._slide_subtitle.set_text(slide["subtitle"])
        buffer = self._slide_bullets.get_buffer()
        buffer.set_text(slide["bullets"])
        for span in slide.get("formatting", []):
            try:
                start = buffer.get_iter_at_offset(int(span["start"]))
                end = buffer.get_iter_at_offset(int(span["end"]))
                tag = buffer.get_tag_table().lookup(span["style"])
                if tag and start.compare(end) < 0:
                    buffer.apply_tag(tag, start, end)
            except (KeyError, TypeError, ValueError):
                continue
        self._shapes = list(slide.get("shapes", []))
        self._render_shapes()
        self._image_path = slide.get("image", "")
        if self._image_path and Path(self._image_path).is_file():
            self._slide_image.set_filename(self._image_path)
            self._slide_image.set_visible(True)
        else:
            self._slide_image.set_visible(False)
        self._slide_count.set_text(str(len(self._slides)))
        self._loading = False

    def _update_slide(self, *_):
        if not self._loading:
            self._title.set_title(self._slide_title.get_text())
            self._save_slide()

    def _save_slide(self):
        if not hasattr(self, "_slide_title"):
            return
        start, end = self._slide_bullets.get_buffer().get_bounds()
        self._slides[self._slide_index] = {
            "title": self._slide_title.get_text(),
            "subtitle": self._slide_subtitle.get_text(),
            "bullets": self._slide_bullets.get_buffer().get_text(start, end, False),
            "shapes": self._shapes,
            "image": self._image_path,
            "formatting": self._formatting_ranges(),
        }
        self._state["slides"] = self._slides
        save_state(self._state)

    def _add_slide(self, *_):
        self._save_slide()
        self._slides.append({"title": "New slide", "subtitle": "Bastille OS", "bullets": "Add key points here",
                             "shapes": [], "image": ""})
        self._slide_index = len(self._slides) - 1
        self._build_slide_list()
        self._show_slide()

    def _focus_slide_text(self, *_):
        self._slide_title.grab_focus()

    def _install_text_tags(self):
        table = self._slide_bullets.get_buffer().get_tag_table()
        for name, props in (("bold", {"weight": Pango.Weight.BOLD}),
                            ("italic", {"style": Pango.Style.ITALIC}),
                            ("underline", {"underline": Pango.Underline.SINGLE})):
            tag = Gtk.TextTag.new(name)
            for key, value in props.items():
                tag.set_property(key, value)
            table.add(tag)

    def _apply_slide_format(self, button, style):
        bounds = self._slide_bullets.get_buffer().get_selection_bounds()
        if not bounds:
            return
        tag = self._slide_bullets.get_buffer().get_tag_table().lookup(style)
        start, end = bounds
        if button.get_active():
            self._slide_bullets.get_buffer().apply_tag(tag, start, end)
        else:
            self._slide_bullets.get_buffer().remove_tag(tag, start, end)
        self._save_slide()

    def _formatting_ranges(self):
        buffer = self._slide_bullets.get_buffer()
        table = buffer.get_tag_table()
        start, _end = buffer.get_bounds()
        ranges = []
        for style in ("bold", "italic", "underline"):
            tag = table.lookup(style)
            cursor = start.copy()
            range_start = cursor.get_offset() if cursor.has_tag(tag) else None
            while cursor.forward_to_tag_toggle(tag):
                offset = cursor.get_offset()
                if cursor.has_tag(tag):
                    range_start = offset
                elif range_start is not None:
                    ranges.append({"start": range_start, "end": offset, "style": style})
                    range_start = None
            if range_start is not None:
                ranges.append({"start": range_start, "end": buffer.get_char_count(), "style": style})
        return ranges

    def _insert_shape(self, *_):
        self._shapes.append("rectangle")
        self._render_shapes()
        self._save_slide()

    def _render_shapes(self):
        while child := self._shapes_view.get_first_child():
            self._shapes_view.remove(child)
        for _shape in self._shapes:
            shape = Gtk.Box()
            shape.set_size_request(78, 34)
            shape.add_css_class("b2-slide-shape")
            self._shapes_view.append(shape)

    def _insert_image(self, *_):
        dialog = Gtk.FileDialog()
        dialog.open(self, None, self._on_image_chosen)

    def _on_image_chosen(self, dialog, result):
        try:
            file = dialog.open_finish(result)
            if file and file.get_path():
                self._image_path = file.get_path()
                self._slide_image.set_filename(self._image_path)
                self._slide_image.set_visible(True)
                self._save_slide()
        except Exception:  # noqa: BLE001
            pass

    def _cycle_layout(self, *_):
        current = self._layout_value.get_text()
        self._layout_value.set_text("Title only" if current == "Title + Bullets" else "Title + Bullets")
        self._slide_bullets.set_visible(self._layout_value.get_text() != "Title only")

    def _cycle_theme(self, *_):
        colors = (("#0d1117", "#2a78d6"), ("#101820", "#3fb950"), ("#1b1524", "#a78bfa"))
        self._theme = (self._theme + 1) % len(colors)
        bg, accent = colors[self._theme]
        self._canvas.remove_css_class("theme-green")
        self._canvas.remove_css_class("theme-purple")
        if self._theme == 1:
            self._canvas.add_css_class("theme-green")
        elif self._theme == 2:
            self._canvas.add_css_class("theme-purple")
        self._canvas.set_tooltip_text(f"Theme · {bg} · accent {accent}")

    def _share(self, *_):
        dlg = Adw.MessageDialog.new(self)
        dlg.set_heading("Share presentation")
        dlg.set_body("Export this deck from LibreOffice Impress to share it as PPTX or PDF.")
        dlg.add_response("ok", "OK")
        dlg.present()

    def _refresh_recents(self):
        self._state = load_state()

    def _new_pres(self, *_):
        ok, err = open_impress()
        if not ok:
            self._show_err(err)

    def _open_file(self, *_):
        dialog = Gtk.FileDialog()
        dialog.open(self, None, self._on_file_chosen)

    def _on_file_chosen(self, dialog, result):
        try:
            file = dialog.open_finish(result)
            if file:
                self._open_path(file.get_path())
        except Exception:
            pass

    def _open_path(self, path: str):
        ok, err = open_impress(path)
        if not ok:
            self._show_err(err)
        else:
            self._state = load_state()
            self._refresh_recents()

    def _show_err(self, msg):
        dlg = Adw.MessageDialog.new(self)
        dlg.set_heading("Cannot open LibreOffice Impress")
        dlg.set_body(msg + "\n\nInstall with: apt install libreoffice-impress")
        dlg.add_response("ok", "OK")
        dlg.present()


class PresentationsApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.connect("activate", lambda a: PresentationsWindow(a).present())

if __name__ == "__main__":
    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
    sys.exit(PresentationsApp().run(sys.argv))

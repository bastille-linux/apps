#!/usr/bin/env python3
"""bastille-documents — Document launcher (LibreOffice Writer) with recent files."""
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
import sys, os, subprocess, json
from pathlib import Path
from gi.repository import Gtk, Adw, Gio, GLib, Pango

APP_ID = "org.bastilleos.Documents"
STATE_FILE = Path.home() / ".local/share/bastille-documents/state.json"
RECENTS_MAX = 20
DOC_EXTS = {".odt", ".doc", ".docx", ".rtf", ".txt", ".fodt"}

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

def open_writer(path: str | None = None):
    cmd = ["libreoffice", "--writer"]
    if path:
        cmd.append(path)
        add_recent(path)
    try:
        subprocess.Popen(cmd)
        return True, ""
    except FileNotFoundError:
        try:
            subprocess.Popen(["soffice", "--writer"] + ([path] if path else []))
            return True, ""
        except FileNotFoundError:
            return False, "LibreOffice is not installed"


class RecentRow(Adw.ActionRow):
    def __init__(self, path: str):
        super().__init__()
        self.path = path
        p = Path(path)
        self.set_title(p.name)
        self.set_subtitle(str(p.parent))
        self.set_activatable(True)
        icon = Gtk.Image.new_from_icon_name("x-office-document-symbolic")
        self.add_prefix(icon)
        if not p.exists():
            self.add_css_class("dim-label")


class DocumentsWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        try:    # Bastille design kit: same look as Settings
            import sys as _sys
            _sys.path.insert(0, "/usr/local/lib/bastille-shell")
            import bdesign as _bd
            _bd.apply(self)
        except Exception:  # noqa: BLE001
            pass
        self.set_title("Documents")
        self.set_default_size(1024, 680)
        self._state = load_state()
        self._path = None
        self._doc_title = self._state.get("draft_title", "Bastille OS — Security Policy v2.1")
        self._draft_save_source = None
        self._sample = (
            "Bastille OS — Security Policy v2.1\n\n"
            "Version 2.1     31 October 2026     Classification: Confidential\n\n"
            "2. Threat Model\n"
            "The primary threat model for Bastille OS covers state-level adversaries, "
            "supply-chain compromise, physical-access attacks, and persistent firmware implants. "
            "The design assumes a hostile network at all times and treats disk encryption as "
            "the last line of defence against physical seizure.\n\n"
            "Adversary capability assumption: targeted surveillance with physical access potential. "
            "Budget and timeline are not constraints for the threat actor.\n\n"
            "3. Disk Encryption\n"
            "All persistent storage must use LUKS2 with the following configuration:\n"
            "• KDF: argon2id with time=4, memory=1GiB, threads=4\n"
            "• Cipher: aes-xts-plain64 with 512-bit key\n"
            "• Passphrase rotation: every 30 days minimum\n"
            "• Header backup: stored offline on air-gapped media only\n\n"
            "cryptsetup luksFormat --type luks2 --cipher aes-xts-plain64 \\\n"
            "  --key-size 512 --hash sha3-512 \\\n"
            "  --pbkdf argon2id --iter-time 4000 /dev/sda2\n"
        )

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        hdr = Adw.HeaderBar()
        self._title_widget = Adw.WindowTitle.new(self._doc_title, "")
        hdr.set_title_widget(self._title_widget)
        self._saved = Gtk.Label(label="●  Saved · local")
        self._saved.add_css_class("b2-doc-saved")
        hdr.pack_end(self._saved)
        export_btn = Gtk.Button.new_with_label("Export")
        export_btn.connect("clicked", self._save_doc)
        hdr.pack_end(export_btn)
        open_btn = Gtk.Button.new_with_label("Open in Writer")
        open_btn.connect("clicked", lambda *_: self._launch_writer())
        hdr.pack_end(open_btn)
        box.append(hdr)

        toolbar = Gtk.Box(spacing=4, margin_start=10, margin_end=10, margin_top=5, margin_bottom=5)
        toolbar.add_css_class("b2-editor-toolbar")
        style = Gtk.DropDown.new_from_strings(["Body", "Heading 1", "Heading 2", "Code"])
        style.set_tooltip_text("Paragraph style")
        style.connect("notify::selected", self._apply_paragraph_style)
        toolbar.append(style)
        toolbar.append(self._tool_separator())
        for label, tag in (("B", "bold"), ("I", "italic"), ("U", "underline"), ("S", "strike")):
            btn = Gtk.Button(label=label)
            btn.add_css_class("b2-tool-button")
            btn.connect("clicked", self._apply_format, tag)
            toolbar.append(btn)
        toolbar.append(self._tool_separator())
        for glyph, label, marker in (("list-add-symbolic", "Bulleted list", "• "),
                                     ("format-justify-left-symbolic", "Numbered list", "1. "),
                                     ("text-x-generic-symbolic", "Code block", "`"),
                                     ("insert-text-symbolic", "Quote", "> ")):
            btn = Gtk.Button()
            btn.set_icon_name(glyph)
            btn.set_tooltip_text(label)
            btn.add_css_class("b2-tool-button")
            btn.connect("clicked", self._insert_markup, marker)
            toolbar.append(btn)
        toolbar.append(self._tool_separator())
        for glyph, label, action in (("insert-link-symbolic", "Insert link", self._insert_link),
                                     ("insert-image-symbolic", "Insert image", self._insert_image)):
            btn = Gtk.Button()
            btn.set_icon_name(glyph)
            btn.set_tooltip_text(label)
            btn.add_css_class("b2-tool-button")
            btn.connect("clicked", action)
            toolbar.append(btn)
        toolbar.append(self._tool_separator())
        toolbar.append(Gtk.Box(hexpand=True))
        new_btn = Gtk.Button.new_with_label("New")
        new_btn.connect("clicked", self._new_doc)
        toolbar.append(new_btn)
        save_btn = Gtk.Button.new_with_label("Save")
        save_btn.add_css_class("suggested-action")
        save_btn.connect("clicked", self._save_doc)
        toolbar.append(save_btn)
        box.append(toolbar)

        body = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        body.add_css_class("b2-editor-body")
        body.set_position(205)
        outline = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        outline.set_size_request(205, -1)
        outline.add_css_class("b2-editor-sidebar")
        outline.append(Gtk.Label(label="Outline", xalign=0, margin_start=14, margin_top=14))
        self._outline_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self._outline_list.add_css_class("b2-outline")
        for label, indent in (("Security Policy v2.1", 0), ("1. Scope", 1), ("2. Threat Model", 1),
                              ("3. Disk Encryption", 1), ("4. Network Security", 1),
                              ("5. Key Management", 1), ("6. Audit Logging", 1),
                              ("7. Incident Response", 1)):
            row = Gtk.ListBoxRow()
            row.set_child(Gtk.Label(label=label, xalign=0, margin_start=14 + indent * 12,
                                    margin_end=8, margin_top=7, margin_bottom=7))
            self._outline_list.append(row)
        outline.append(self._outline_list)
        outline.append(Gtk.Separator())
        outline.append(Gtk.Label(label="Recent files", xalign=0, margin_start=14, margin_top=8))
        self._recent_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self._recent_box.set_margin_start(8); self._recent_box.set_margin_end(8)
        outline.append(self._recent_box)
        body.set_start_child(outline)

        canvas = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, halign=Gtk.Align.CENTER)
        canvas.add_css_class("b2-doc-canvas")
        canvas.set_hexpand(True)
        enc = Gtk.Label(label="Local document · changes auto-saved on this device", xalign=0)
        enc.add_css_class("b2-doc-encryption")
        canvas.append(enc)
        self._page_title = Gtk.Entry(text=self._doc_title)
        self._page_title.add_css_class("b2-doc-title")
        self._page_title.connect("changed", self._on_title_changed)
        canvas.append(self._page_title)
        canvas.append(Gtk.Label(label="Version 2.1     31 October 2026     Classification: Confidential",
                                xalign=0, css_classes=["b2-doc-meta"]))
        editor_frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        editor_frame.add_css_class("b2-doc-page")
        editor_scroll = Gtk.ScrolledWindow(vexpand=True)
        self._editor = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=28, right_margin=28,
                                    top_margin=20, bottom_margin=20)
        self._editor.add_css_class("b2-doc-editor")
        self._buffer = self._editor.get_buffer()
        self._buffer.set_text(self._state.get("draft", self._sample))
        self._install_text_tags()
        self._buffer.connect("changed", self._mark_unsaved)
        editor_scroll.set_child(self._editor)
        editor_frame.append(editor_scroll)
        canvas.append(editor_frame)
        body.set_end_child(canvas)
        body.set_resize_start_child(False)
        body.set_shrink_start_child(False)
        body.set_shrink_end_child(False)
        box.append(body)
        self.set_content(box)
        self._refresh_recents()

    @staticmethod
    def _tool_separator():
        sep = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
        sep.set_margin_start(4); sep.set_margin_end(4)
        return sep

    def _install_text_tags(self):
        table = self._buffer.get_tag_table()
        for name, props in (("bold", {"weight": Pango.Weight.BOLD}),
                            ("italic", {"style": Pango.Style.ITALIC}),
                            ("underline", {"underline": Pango.Underline.SINGLE}),
                            ("strike", {"strikethrough": True}),
                            ("heading-1", {"weight": Pango.Weight.BOLD, "scale": 1.6}),
                            ("heading-2", {"weight": Pango.Weight.BOLD, "scale": 1.25}),
                            ("code", {"family": "monospace", "background": "#1a1a19"})):
            tag = Gtk.TextTag.new(name)
            for key, value in props.items():
                tag.set_property(key, value)
            table.add(tag)

    def _apply_format(self, _button, name):
        start, end = self._text_range()
        tag = self._buffer.get_tag_table().lookup(name)
        self._buffer.apply_tag(tag, start, end)

    def _text_range(self):
        bounds = self._buffer.get_selection_bounds()
        if bounds:
            return bounds
        start = self._buffer.get_iter_at_mark(self._buffer.get_insert())
        start.set_line_offset(0)
        end = start.copy()
        end.forward_to_line_end()
        return start, end

    def _selection_or_cursor(self):
        bounds = self._buffer.get_selection_bounds()
        if bounds:
            return bounds
        cursor = self._buffer.get_iter_at_mark(self._buffer.get_insert())
        return cursor, cursor.copy()

    def _apply_paragraph_style(self, dropdown, _pspec):
        tag_name = {1: "heading-1", 2: "heading-2", 3: "code"}.get(dropdown.get_selected())
        if tag_name:
            start, end = self._text_range()
            self._buffer.apply_tag(self._buffer.get_tag_table().lookup(tag_name), start, end)

    def _insert_link(self, *_):
        dlg = Adw.MessageDialog.new(self)
        dlg.set_heading("Insert link")
        fields = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_start=16, margin_end=16)
        label = Gtk.Entry(placeholder_text="Link text")
        url = Gtk.Entry(placeholder_text="https://…")
        fields.append(label); fields.append(url)
        bounds = self._buffer.get_selection_bounds()
        if bounds:
            label.set_text(self._buffer.get_text(bounds[0], bounds[1], False))
        dlg.set_extra_child(fields)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("insert", "Insert")
        dlg.set_response_appearance("insert", Adw.ResponseAppearance.SUGGESTED)
        def response(_dialog, value):
            if value == "insert" and url.get_text().strip():
                start, end = self._selection_or_cursor()
                self._buffer.delete(start, end)
                self._buffer.insert(start, f"[{label.get_text() or url.get_text()}]({url.get_text()})")
        dlg.connect("response", response)
        dlg.present()

    def _insert_image(self, *_):
        dialog = Gtk.FileDialog()
        dialog.open(self, None, self._on_image_chosen)

    def _on_image_chosen(self, dialog, result):
        try:
            image = dialog.open_finish(result)
            if image:
                start, end = self._selection_or_cursor()
                self._buffer.delete(start, end)
                self._buffer.insert(start, f"![{Path(image.get_path()).name}]({image.get_uri()})")
        except Exception:  # noqa: BLE001
            pass

    def _mark_unsaved(self, *_):
        self._saved.set_text("●  Saving locally…")
        self._saved.remove_css_class("saved")
        if self._draft_save_source is not None:
            GLib.source_remove(self._draft_save_source)
        self._draft_save_source = GLib.timeout_add(650, self._save_draft)

    def _on_title_changed(self, entry):
        self._doc_title = entry.get_text()
        self._title_widget.set_title(self._doc_title)
        self._mark_unsaved()

    def _save_draft(self):
        start, end = self._buffer.get_bounds()
        self._state["draft"] = self._buffer.get_text(start, end, False)
        self._state["draft_title"] = self._doc_title
        save_state(self._state)
        self._draft_save_source = None
        self._saved.set_text("●  Auto-saved · local")
        self._saved.add_css_class("saved")
        return GLib.SOURCE_REMOVE

    def _insert_markup(self, _button, marker):
        bounds = self._buffer.get_selection_bounds()
        if bounds:
            start, end = bounds
        else:
            start = self._buffer.get_iter_at_mark(self._buffer.get_insert())
            end = start.copy()
        selected = self._buffer.get_text(start, end, False)
        if marker == "`":
            replacement = f"`{selected or 'code'}`"
        elif selected:
            replacement = "\n".join(marker + line if line else marker.rstrip()
                                      for line in selected.split("\n"))
        else:
            replacement = marker
        self._buffer.delete(start, end)
        self._buffer.insert(start, replacement)

    def _refresh_recents(self):
        while child := self._recent_box.get_first_child():
            self._recent_box.remove(child)
        for path in self._state.get("recents", [])[:4]:
            item = Gtk.Button(label=Path(path).name, halign=Gtk.Align.FILL)
            item.add_css_class("flat")
            item.connect("clicked", lambda _b, p=path: self._open_path(p))
            self._recent_box.append(item)

    def _new_doc(self, *_):
        self._path = None
        self._doc_title = "Untitled Document"
        self._title_widget.set_title(self._doc_title)
        self._page_title.set_text(self._doc_title)
        self._buffer.set_text("")
        self._saved.set_text("●  New local document")

    def _launch_writer(self):
        ok, err = open_writer(self._path)
        if not ok:
            self._show_err(err)
        elif self._path:
            self._state = load_state()
            self._refresh_recents()

    def _open_file(self, *_):
        dialog = Gtk.FileDialog()
        f = Gio.File.new_for_path(str(Path.home()))
        dialog.set_initial_folder(f)
        dialog.open(self, None, self._on_file_chosen)

    def _on_file_chosen(self, dialog, result):
        try:
            file = dialog.open_finish(result)
            if file:
                self._open_path(file.get_path())
        except Exception:
            pass

    def _open_path(self, path: str):
        if Path(path).suffix.lower() in {".txt", ".md"}:
            try:
                self._buffer.set_text(Path(path).read_text())
                self._path = path
                self._doc_title = Path(path).stem
                self._title_widget.set_title(self._doc_title)
                self._page_title.set_text(self._doc_title)
                add_recent(path)
                self._state = load_state()
                self._saved.set_text("●  Saved · local")
                return
            except OSError as exc:
                self._show_err(str(exc))
                return
        ok, err = open_writer(path)
        if not ok:
            self._show_err(err)
        else:
            self._state = load_state()
            self._refresh_recents()

    def _save_doc(self, *_):
        if self._path:
            self._write_doc(self._path)
            return
        dialog = Gtk.FileDialog()
        dialog.set_initial_name((self._doc_title or "Untitled Document") + ".txt")
        dialog.save(self, None, self._on_save_chosen)

    def _on_save_chosen(self, dialog, result):
        try:
            file = dialog.save_finish(result)
            if file:
                self._write_doc(file.get_path())
        except Exception as exc:  # noqa: BLE001
            self._show_err(str(exc))

    def _write_doc(self, path):
        start, end = self._buffer.get_bounds()
        try:
            Path(path).write_text(self._buffer.get_text(start, end, True))
            self._path = path
            self._state["draft"] = self._buffer.get_text(start, end, False)
            self._state["draft_title"] = self._doc_title
            save_state(self._state)
            add_recent(path)
            self._state = load_state()
            self._saved.set_text("●  Saved · local")
            self._saved.add_css_class("saved")
            self._refresh_recents()
        except OSError as exc:
            self._show_err(str(exc))

    def _show_err(self, msg):
        dlg = Adw.MessageDialog.new(self)
        dlg.set_heading("Cannot open LibreOffice")
        dlg.set_body(msg + "\n\nInstall with: apt install libreoffice-writer")
        dlg.add_response("ok", "OK")
        dlg.present()


class DocumentsApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.connect("activate", lambda a: DocumentsWindow(a).present())

if __name__ == "__main__":
    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
    sys.exit(DocumentsApp().run(sys.argv))

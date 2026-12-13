#!/usr/bin/env python3
"""bastille-sheets — Spreadsheet launcher (LibreOffice Calc) with recent files."""
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
import sys, os, subprocess, json
import csv
from pathlib import Path
from gi.repository import Gtk, Adw, Gio, GLib

APP_ID = "org.bastilleos.Sheets"
STATE_FILE = Path.home() / ".local/share/bastille-sheets/state.json"
RECENTS_MAX = 20
SHEET_EXTS = {".ods", ".xls", ".xlsx", ".csv", ".fods"}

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

def open_calc(path: str | None = None):
    cmd = ["libreoffice", "--calc"]
    if path:
        cmd.append(path)
        add_recent(path)
    try:
        subprocess.Popen(cmd)
        return True, ""
    except FileNotFoundError:
        try:
            subprocess.Popen(["soffice", "--calc"] + ([path] if path else []))
            return True, ""
        except FileNotFoundError:
            return False, "LibreOffice Calc is not installed"


class RecentRow(Adw.ActionRow):
    def __init__(self, path: str):
        super().__init__()
        self.path = path
        p = Path(path)
        self.set_title(p.name)
        self.set_subtitle(str(p.parent))
        self.set_activatable(True)
        icon = Gtk.Image.new_from_icon_name("x-office-spreadsheet-symbolic")
        self.add_prefix(icon)
        if not p.exists():
            self.add_css_class("dim-label")


class SheetsWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        try:    # Bastille design kit: same look as Settings
            import sys as _sys
            _sys.path.insert(0, "/usr/local/lib/bastille-shell")
            import bdesign as _bd
            _bd.apply(self)
        except Exception:  # noqa: BLE001
            pass
        self.set_title("Sheets")
        self.set_default_size(1024, 680)
        self._state = load_state()
        self._columns = ["CVE ID", "Package", "Status", "Auto", "CVSS", "Severity", "Published", "Notes"]
        self._sheets = self._state.get("sheets") or [
            [self._columns[:],
             ["CVE-2026-1337", "openssl", "Patched", "✅", "9.8", "CRITICAL", "2026-10-28", "Heap overflow in X.509"],
             ["CVE-2026-4422", "linux-kernel", "Open", "⚠️", "7.8", "HIGH", "2026-10-30", "eBPF privilege escalation"],
             ["CVE-2026-2891", "curl", "Patched", "✅", "6.5", "MEDIUM", "2026-10-15", "Cookie injection via redirect"],
             ["CVE-2026-5519", "sudo", "Patched", "✅", "8.2", "HIGH", "2026-10-29", "Bypass via locale override"],
             ["CVE-2026-3107", "openssh", "Open", "⚠️", "3.7", "LOW", "2026-10-10", "Timing side-channel in auth"],
             ["CVE-2026-7701", "glibc", "Open", "⚠️", "9.1", "CRITICAL", "2026-10-31", "Buffer overflow in printf"]],
            [["Key", "Purpose", "Created", "Expires", "Status"]],
            [["Time", "Action", "Actor", "Result", "Notes"]],
        ]
        self._sheet_names = ["CVE Tracker", "Key Expiry", "Audit Log"]
        self._sheet_index = 0
        self._entries = []

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        hdr = Adw.HeaderBar()
        hdr.set_title_widget(Adw.WindowTitle.new("CVE Tracker 2026", ""))
        new_btn = Gtk.Button.new_with_label("New")
        new_btn.connect("clicked", self._new_sheet)
        hdr.pack_end(new_btn)
        open_btn = Gtk.Button()
        open_btn.set_icon_name("document-open-symbolic")
        open_btn.set_tooltip_text("Open file…")
        open_btn.connect("clicked", self._open_file)
        hdr.pack_end(open_btn)
        export_btn = Gtk.Button.new_with_label("Export CSV")
        export_btn.connect("clicked", self._export_csv)
        hdr.pack_end(export_btn)
        box.append(hdr)

        toolbar = Gtk.Box(spacing=4, margin_start=10, margin_end=10, margin_top=5, margin_bottom=5)
        toolbar.add_css_class("b2-editor-toolbar")
        for label in ("B", "I", "U"):
            btn = Gtk.Button(label=label)
            btn.add_css_class("b2-tool-button")
            toolbar.append(btn)
        toolbar.append(self._tool_separator())
        for glyph, name in (("format-justify-left-symbolic", "Align left"),
                            ("format-justify-center-symbolic", "Align center"),
                            ("format-justify-right-symbolic", "Align right")):
            btn = Gtk.Button(); btn.set_icon_name(glyph); btn.set_tooltip_text(name)
            btn.add_css_class("b2-tool-button")
            toolbar.append(btn)
        toolbar.append(self._tool_separator())
        for glyph, name in (("applications-graphics-symbolic", "Fill"),
                            ("view-grid-symbolic", "Border")):
            btn = Gtk.Button(); btn.set_icon_name(glyph); btn.set_tooltip_text(name)
            btn.add_css_class("b2-tool-button")
            toolbar.append(btn)
        toolbar.append(self._tool_separator())
        toolbar.append(Gtk.Box(hexpand=True))
        filter_btn = Gtk.ToggleButton(label="Filter")
        filter_btn.set_icon_name("view-list-symbolic")
        filter_btn.add_css_class("b2-tool-button")
        filter_btn.connect("toggled", self._toggle_filter)
        toolbar.append(filter_btn)
        chart_btn = Gtk.Button(label="Chart")
        chart_btn.set_icon_name("x-office-chart-bar-symbolic")
        chart_btn.add_css_class("b2-tool-button")
        chart_btn.connect("clicked", self._show_chart)
        toolbar.append(chart_btn)
        calc_btn = Gtk.Button(label="Open in Calc")
        calc_btn.connect("clicked", lambda *_: self._launch_calc())
        toolbar.append(calc_btn)
        box.append(toolbar)

        formula = Gtk.Box(spacing=8, margin_start=10, margin_end=10, margin_top=4, margin_bottom=4)
        formula.add_css_class("b2-formula-bar")
        self._cell_ref = Gtk.Label(label="D5")
        self._cell_ref.set_size_request(60, -1)
        self._cell_ref.add_css_class("b2-cell-ref")
        formula.append(self._cell_ref)
        formula.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        self._formula = Gtk.Entry(hexpand=True)
        self._formula.set_placeholder_text("Cell value or formula")
        self._formula.set_text('=IF(C5="Patched","✅","⚠️")')
        self._formula.connect("activate", self._apply_formula)
        formula.append(self._formula)
        box.append(formula)

        self._grid = Gtk.Grid(column_spacing=0, row_spacing=0)
        self._grid.add_css_class("b2-sheet-grid")
        grid_scroll = Gtk.ScrolledWindow(hexpand=True, vexpand=True)
        grid_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        grid_scroll.set_child(self._grid)
        box.append(grid_scroll)

        self._tabs = Gtk.Box(spacing=3, margin_start=8, margin_end=8, margin_top=5, margin_bottom=5)
        self._tabs.add_css_class("b2-sheet-tabs")
        box.append(self._tabs)
        self._build_sheet_tabs()
        self._render_sheet()
        self.set_content(box)

    @staticmethod
    def _tool_separator():
        sep = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
        sep.set_margin_start(3); sep.set_margin_end(3)
        return sep

    def _build_sheet_tabs(self):
        while child := self._tabs.get_first_child():
            self._tabs.remove(child)
        for i, name in enumerate(self._sheet_names):
            tab = Gtk.ToggleButton(label=name)
            if i:
                tab.set_group(self._tabs.get_first_child())
            tab.add_css_class("b2-sheet-tab")
            tab.set_active(i == self._sheet_index)
            tab.connect("toggled", lambda b, index=i: self._select_sheet(index) if b.get_active() else None)
            self._tabs.append(tab)
        add = Gtk.Button(); add.set_icon_name("list-add-symbolic"); add.set_tooltip_text("Add sheet")
        add.connect("clicked", self._add_sheet)
        self._tabs.append(add)

    def _select_sheet(self, index):
        self._sheet_index = index
        self._render_sheet()

    def _add_sheet(self, *_):
        self._sheet_names.append(f"Sheet {len(self._sheet_names) + 1}")
        self._sheets.append([[""] * len(self._columns)])
        self._sheet_index = len(self._sheet_names) - 1
        self._build_sheet_tabs()
        self._render_sheet()

    def _render_sheet(self):
        while child := self._grid.get_first_child():
            self._grid.remove(child)
        rows = self._sheets[self._sheet_index]
        header = Gtk.Label(label="", width_chars=4)
        header.add_css_class("b2-grid-header")
        self._grid.attach(header, 0, 0, 1, 1)
        for col, name in enumerate(self._columns, 1):
            label = Gtk.Label(label=f"{chr(64 + col)} · {name}")
            label.add_css_class("b2-grid-header")
            self._grid.attach(label, col, 0, 1, 1)
        self._entries = []
        row_count = max(18, len(rows))
        while len(rows) < row_count:
            rows.append([""] * len(self._columns))
        for row_idx, values in enumerate(rows, 1):
            number = Gtk.Label(label=str(row_idx))
            number.add_css_class("b2-row-number")
            self._grid.attach(number, 0, row_idx, 1, 1)
            entries = []
            while len(values) < len(self._columns):
                values.append("")
            for col_idx, value in enumerate(values, 1):
                entry = Gtk.Entry(text=str(value), width_chars=13)
                entry.add_css_class("b2-grid-cell")
                self._style_cell(entry, col_idx, str(value))
                if col_idx == 4:
                    entry.add_css_class("b2-selected-column")
                if row_idx == 4 and col_idx == 4:
                    entry.add_css_class("b2-selected-cell")
                entry.connect("changed", self._cell_changed, row_idx - 1, col_idx - 1)
                focus = Gtk.EventControllerFocus()
                focus.connect("enter", self._cell_focus, row_idx - 1, col_idx - 1)
                entry.add_controller(focus)
                self._grid.attach(entry, col_idx, row_idx, 1, 1)
                entries.append(entry)
            self._entries.append(entries)

    def _cell_changed(self, entry, row, col):
        rows = self._sheets[self._sheet_index]
        rows[row][col] = entry.get_text()
        self._style_cell(entry, col + 1, entry.get_text())
        self._state["sheets"] = self._sheets
        save_state(self._state)

    @staticmethod
    def _style_cell(entry, col, value):
        style_classes = ("b2-cve-id", "b2-status-patched", "b2-status-open", "b2-auto-ok",
                         "b2-auto-warn", "b2-severity-critical", "b2-severity-high",
                         "b2-severity-medium", "b2-severity-low")
        for css_class in style_classes:
            entry.remove_css_class(css_class)
        folded = value.strip().casefold()
        if col == 1 and folded.startswith("cve-"):
            entry.add_css_class("b2-cve-id")
        elif col == 3 and folded == "patched":
            entry.add_css_class("b2-status-patched")
        elif col == 3 and folded == "open":
            entry.add_css_class("b2-status-open")
        elif col == 4 and folded in {"✅", "yes", "true"}:
            entry.add_css_class("b2-auto-ok")
        elif col == 4 and folded in {"⚠️", "⚠", "no", "false"}:
            entry.add_css_class("b2-auto-warn")
        elif col == 6 and folded in {"critical", "high", "medium", "low"}:
            entry.add_css_class("b2-severity-" + folded)

    def _cell_focus(self, _controller, row, col):
        self._cell_ref.set_text(f"{chr(65 + col)}{row + 1}")
        text = self._sheets[self._sheet_index][row][col]
        self._formula.set_text(text)

    def _apply_formula(self, entry):
        try:
            row, col = int(''.join(c for c in self._cell_ref.get_text() if c.isdigit())) - 1, \
                       ord(''.join(c for c in self._cell_ref.get_text() if c.isalpha()).upper()) - 65
            self._entries[row][col].set_text(entry.get_text())
        except (ValueError, IndexError):
            pass

    def _toggle_filter(self, button):
        if not self._entries:
            return
        for row_idx, cells in enumerate(self._entries):
            status = cells[2].get_text().casefold()
            hidden = button.get_active() and status != "open"
            for cell in cells:
                cell.set_visible(not hidden)
            self._grid.get_child_at(0, row_idx + 1).set_visible(not hidden)

    def _show_chart(self, *_):
        data = self._sheets[self._sheet_index]
        counts = {}
        for row in data[1:]:
            if len(row) > 5 and row[5]:
                counts[row[5]] = counts.get(row[5], 0) + 1
        dlg = Adw.MessageDialog.new(self)
        dlg.set_heading("Severity overview")
        dlg.set_body("\n".join(f"{key}: {value}" for key, value in sorted(counts.items())) or "No chart data")
        dlg.add_response("ok", "Close")
        dlg.present()

    def _launch_calc(self):
        ok, err = open_calc()
        if not ok:
            self._show_err(err)

    def _export_csv(self, *_):
        dialog = Gtk.FileDialog()
        dialog.set_initial_name(self._sheet_names[self._sheet_index].replace(" ", "_") + ".csv")
        dialog.save(self, None, self._on_export_chosen)

    def _on_export_chosen(self, dialog, result):
        try:
            file = dialog.save_finish(result)
            if file:
                with open(file.get_path(), "w", newline="", encoding="utf-8") as out:
                    csv.writer(out).writerows(self._sheets[self._sheet_index])
                add_recent(file.get_path())
        except Exception as exc:  # noqa: BLE001
            self._show_err(str(exc))

    def _refresh_recents(self):
        return

    def _new_sheet(self, *_):
        self._sheet_index = 0
        self._sheets[0] = [[""] * len(self._columns)]
        self._build_sheet_tabs()
        self._render_sheet()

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
        ok, err = open_calc(path)
        if not ok:
            self._show_err(err)
        else:
            self._state = load_state()
            self._refresh_recents()

    def _show_err(self, msg):
        dlg = Adw.MessageDialog.new(self)
        dlg.set_heading("Cannot open LibreOffice Calc")
        dlg.set_body(msg + "\n\nInstall with: apt install libreoffice-calc")
        dlg.add_response("ok", "OK")
        dlg.present()


class SheetsApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.connect("activate", lambda a: SheetsWindow(a).present())

if __name__ == "__main__":
    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
    sys.exit(SheetsApp().run(sys.argv))

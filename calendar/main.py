#!/usr/bin/env python3
"""bastille-calendar — Local calendar with event detail panel and week view."""
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
import sys, json, os
from datetime import date, datetime, timedelta
from pathlib import Path
from gi.repository import Gtk, Adw, Gio, GLib

APP_ID = "org.bastilleos.Calendar"
DATA_FILE = Path.home() / ".local/share/bastille-calendar/events.json"

EVENT_TYPES = ["Meeting", "Call", "Appointment", "Task", "Reminder", "Event", "Detected"]
TYPE_COLORS = {
    "Meeting": "#2a78d6", "Call": "#009300", "Appointment": "#fab219",
    "Task": "#7c3aed", "Reminder": "#d03b3b", "Event": "#2a78d6", "Detected": "#fab219",
}

def load_events():
    try:
        with open(DATA_FILE) as f:
            return json.load(f)
    except Exception:
        return {}

def save_events(events):
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(DATA_FILE, "w") as f:
        json.dump(events, f, indent=2)

def date_key(y, m, d):
    return f"{y}-{m:02d}-{d:02d}"


class EventRow(Adw.ActionRow):
    def __init__(self, ev: dict, day_key: str, day_label: str = ""):
        super().__init__()
        self.ev = ev
        self.day_key = day_key
        self.set_title((day_label + " · " if day_label else "") + ev.get("title", ""))
        parts = []
        if ev.get("time"):
            parts.append(ev["time"])
        if ev.get("type"):
            parts.append(ev["type"])
        if parts:
            self.set_subtitle(" · ".join(parts))
        self.set_activatable(True)
        color = TYPE_COLORS.get(ev.get("type", ""), "#2a78d6")
        dot = Gtk.Label(label="●")
        dot.add_css_class("caption")
        self.add_prefix(dot)


class CalendarWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        try:    # Bastille design kit: same look as Settings
            import sys as _sys
            _sys.path.insert(0, "/usr/local/lib/bastille-shell")
            import bdesign as _bd
            _bd.apply(self)
        except Exception:  # noqa: BLE001
            pass
        self.set_title("Calendar")
        self.set_default_size(1024, 680)
        self._events = load_events()
        self._selected_event = None

        # 3-pane: calendar | event list | event detail
        outer_split = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        outer_split.set_resize_start_child(False)
        outer_split.set_shrink_start_child(True)
        outer_split.set_shrink_end_child(True)

        # ── Left: calendar widget ──
        cal_nav = Adw.NavigationPage()
        cal_nav.set_title("Calendar")
        cal_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        hdr = Adw.HeaderBar()
        hdr.set_title_widget(Adw.WindowTitle.new("Calendar", ""))
        new_btn = Gtk.Button()
        new_btn.set_icon_name("list-add-symbolic")
        new_btn.set_tooltip_text("New event")
        new_btn.connect("clicked", self._new_event)
        hdr.pack_end(new_btn)
        cal_box.append(hdr)

        self._cal = Gtk.Calendar()
        self._cal.set_size_request(190, -1)
        cal_box.set_size_request(220, -1)
        self._cal.set_margin_start(8); self._cal.set_margin_end(8)
        self._cal.set_margin_top(12); self._cal.set_margin_bottom(8)
        self._cal.connect("day-selected", self._on_day_selected)
        cal_box.append(self._cal)

        # ── Center: event list for selected day ──
        list_nav = Adw.NavigationPage()
        list_nav.set_title("Events")
        list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        list_hdr = Adw.HeaderBar()
        self._date_title = Adw.WindowTitle.new("Events", "")
        list_hdr.set_title_widget(self._date_title)
        views = Gtk.Box(spacing=2)
        self._day_toggle = Gtk.ToggleButton(label="Day")
        self._week_toggle = Gtk.ToggleButton(label="Week")
        self._month_toggle = Gtk.ToggleButton(label="Month")
        self._week_toggle.set_group(self._day_toggle)
        self._month_toggle.set_group(self._day_toggle)
        self._week_toggle.set_active(True)
        self._view_mode = "week"
        for mode, toggle in (("day", self._day_toggle), ("week", self._week_toggle),
                             ("month", self._month_toggle)):
            toggle.add_css_class("b2-view-toggle")
            toggle.connect("toggled", self._on_view_toggled, mode)
            views.append(toggle)
        self._week_toggle.set_tooltip_text("Show this week’s events")
        list_hdr.pack_end(views)
        list_box.append(list_hdr)

        self._events_list = Gtk.ListBox()
        self._events_list.add_css_class("boxed-list")
        self._events_list.set_margin_start(12); self._events_list.set_margin_end(12)
        self._events_list.set_margin_top(8)
        self._events_list.connect("row-selected", self._on_event_selected)
        ev_scroll = Gtk.ScrolledWindow()
        ev_scroll.set_child(self._events_list)
        ev_scroll.set_vexpand(True)
        self._week_grid = Gtk.Grid(column_spacing=1, row_spacing=0)
        self._week_grid.set_hexpand(True)
        self._week_grid.set_column_spacing(1)
        week_scroll = Gtk.ScrolledWindow()
        week_scroll.set_child(self._week_grid)
        week_scroll.set_vexpand(True)
        self._calendar_stack = Gtk.Stack()
        self._calendar_stack.add_named(ev_scroll, "events")
        self._calendar_stack.add_named(week_scroll, "week")
        list_box.append(self._calendar_stack)

        # ── Right: event detail / edit ──
        self._detail_nav = Adw.NavigationPage()
        self._detail_nav.set_title("Event Detail")
        detail_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        detail_hdr = Adw.HeaderBar()
        self._edit_btn = Gtk.Button.new_with_label("Edit")
        self._edit_btn.connect("clicked", self._edit_event)
        self._del_btn = Gtk.Button()
        self._del_btn.set_icon_name("user-trash-symbolic")
        self._del_btn.add_css_class("destructive-action")
        self._del_btn.connect("clicked", self._delete_event)
        detail_hdr.pack_end(self._edit_btn)
        detail_hdr.pack_end(self._del_btn)
        detail_box.append(detail_hdr)

        self._detail_grp = Adw.PreferencesGroup()
        self._detail_grp.set_margin_start(16); self._detail_grp.set_margin_end(16)
        self._detail_grp.set_margin_top(16)

        self._no_event_page = Adw.StatusPage()
        self._no_event_page.set_icon_name("x-office-calendar-symbolic")
        self._no_event_page.set_title("No event selected")
        self._no_event_page.set_description("Select an event from the list to see details.")
        self._no_event_page.set_vexpand(True)

        detail_scroll = Gtk.ScrolledWindow()
        detail_scroll.set_vexpand(True)
        self._detail_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self._detail_inner.append(self._no_event_page)
        self._detail_inner.append(self._detail_grp)
        detail_scroll.set_child(self._detail_inner)
        detail_box.append(detail_scroll)

        # Inner split: event list | event detail
        inner_split = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        inner_split.set_start_child(list_box)
        inner_split.set_end_child(detail_box)
        inner_split.set_position(520)
        inner_split.set_resize_start_child(True)
        inner_split.set_resize_end_child(True)
        inner_split.set_shrink_start_child(True)
        inner_split.set_shrink_end_child(True)

        # Outer split: calendar | (list + detail)
        outer_split.set_start_child(cal_box)
        outer_split.set_end_child(inner_split)
        detail_box.set_size_request(280, -1)
        outer_split.set_position(220)

        self.set_content(outer_split)
        self._refresh_markers()
        self._load_day()

    def _key(self, d=None):
        if d is None:
            d = self._cal.get_date()
        return date_key(d.get_year(), d.get_month(), d.get_day_of_month())

    def _on_day_selected(self, cal):
        self._load_day()

    def _on_view_toggled(self, button, mode):
        if button.get_active():
            self._view_mode = mode
            self._load_day()

    def _load_day(self):
        while self._events_list.get_first_child():
            self._events_list.remove(self._events_list.get_first_child())
        d = self._cal.get_date()
        selected = date(d.get_year(), d.get_month(), d.get_day_of_month())
        if self._view_mode == "week":
            start = selected - timedelta(days=(selected.weekday() + 1) % 7)
            days = [start + timedelta(days=i) for i in range(7)]
            self._date_title.set_title(f"{start:%b %d} – {(start + timedelta(days=6)):%b %d}")
            self._date_title.set_subtitle(str(start.year))
            self._calendar_stack.set_visible_child_name("week")
            self._build_week_grid(days)
            self._show_no_event_page()
            return
        self._calendar_stack.set_visible_child_name("events")
        if self._view_mode == "month":
            month_start = selected.replace(day=1)
            next_month = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
            month_days = (next_month - month_start).days
            self._date_title.set_title(f"{month_start:%B %Y}")
            self._date_title.set_subtitle("Month agenda")
            dated_events = [(date_key(day.year, day.month, day.day), day,
                             ev) for day in (month_start + timedelta(days=i) for i in range(month_days))
                            for ev in self._events.get(date_key(day.year, day.month, day.day), [])]
        else:
            key = self._key()
            self._date_title.set_title(f"{d.get_day_of_month()} {self._month_name(d.get_month())}")
            self._date_title.set_subtitle(str(d.get_year()))
            dated_events = [(key, selected, ev) for ev in self._events.get(key, [])]
        if not dated_events:
            row = Adw.ActionRow()
            row.set_title("No events this month" if self._view_mode == "month" else "No events")
            row.set_subtitle("Select a day or add an event with +")
            self._events_list.append(row)
        else:
            for key, day, ev in dated_events:
                day_label = day.strftime("%a %d") if self._view_mode == "month" else ""
                self._events_list.append(EventRow(ev, key, day_label))
        self._show_no_event_page()

    def _build_week_grid(self, days):
        while child := self._week_grid.get_first_child():
            self._week_grid.remove(child)
        self._week_grid.attach(Gtk.Label(label="", width_chars=6), 0, 0, 1, 1)
        for col, day in enumerate(days, 1):
            header = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2,
                             halign=Gtk.Align.CENTER, margin_top=8, margin_bottom=8)
            header.add_css_class("b2-calendar-day")
            header.append(Gtk.Label(label=day.strftime("%d")))
            header.append(Gtk.Label(label=day.strftime("%a")))
            self._week_grid.attach(header, col, 0, 1, 1)

        events_by_day = [self._events.get(date_key(d.year, d.month, d.day), []) for d in days]
        for hour in range(9, 18):
            row = hour - 8
            label = Gtk.Label(label=f"{hour % 12 or 12} {'AM' if hour < 12 else 'PM'}")
            label.add_css_class("b2-calendar-time")
            label.set_valign(Gtk.Align.START)
            self._week_grid.attach(label, 0, row, 1, 1)
            for col, (day, events) in enumerate(zip(days, events_by_day), 1):
                cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2,
                               valign=Gtk.Align.FILL, hexpand=True)
                cell.add_css_class("b2-calendar-hour")
                if day == date.today():
                    cell.add_css_class("today")
                for ev in events:
                    time_text = str(ev.get("time", ""))
                    try:
                        event_hour = int(time_text.split(":", 1)[0].strip())
                    except (TypeError, ValueError):
                        event_hour = 9
                    if event_hour == hour:
                        label_text = ev.get("title", "Event")
                        if time_text:
                            label_text += f"\n{time_text}"
                        event = Gtk.Button(label=label_text)
                        event.add_css_class("b2-calendar-event")
                        event.set_tooltip_text(label_text.replace("\n", " · "))
                        key = date_key(day.year, day.month, day.day)
                        event.connect("clicked", lambda _b, item=ev, event_key=key:
                                      self._select_week_event(item, event_key))
                        cell.append(event)
                cell.set_size_request(-1, 46)
                self._week_grid.attach(cell, col, row, 1, 1)

    def _select_week_event(self, event, key):
        self._selected_event = (key, event)
        self._show_event_detail(event, key)

    def _month_name(self, m: int) -> str:
        return ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"][m - 1]

    def _on_event_selected(self, lb, row):
        if row is None or not isinstance(row, EventRow):
            self._show_no_event_page()
            return
        self._selected_event = (row.day_key, row.ev)
        self._show_event_detail(row.ev, row.day_key)

    def _show_no_event_page(self):
        self._no_event_page.set_visible(True)
        self._detail_grp.set_visible(False)
        self._edit_btn.set_sensitive(False)
        self._del_btn.set_sensitive(False)

    def _show_event_detail(self, ev: dict, event_key=None):
        self._no_event_page.set_visible(False)
        self._detail_grp.set_visible(True)
        self._edit_btn.set_sensitive(True)
        self._del_btn.set_sensitive(True)

        # Rebuild detail group
        child = self._detail_grp.get_first_child()
        while child:
            following = child.get_next_sibling()
            self._detail_grp.remove(child)
            child = following

        for field, value in [
            ("Title", ev.get("title", "")),
            ("Date", event_key or self._key()),
            ("Time", ev.get("time", "All day")),
            ("Type", ev.get("type", "Event")),
            ("Notes", ev.get("notes", "")),
            ("Source", ev.get("source", "Manual")),
        ]:
            if value:
                r = Adw.ActionRow()
                r.set_title(field)
                r.set_subtitle(value)
                self._detail_grp.add(r)

    def _new_event(self, *_):
        self._event_dialog(None)

    def _edit_event(self, *_):
        if self._selected_event:
            _, ev = self._selected_event
            self._event_dialog(ev)

    def _event_dialog(self, existing=None):
        dlg = Adw.MessageDialog.new(self)
        dlg.set_heading("Edit event" if existing else "New event")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_start(16); box.set_margin_end(16)

        title_e = Gtk.Entry(); title_e.set_placeholder_text("Event title")
        time_e = Gtk.Entry(); time_e.set_placeholder_text("Time (e.g. 14:00)")
        notes_e = Gtk.Entry(); notes_e.set_placeholder_text("Notes (optional)")
        type_combo = Gtk.DropDown.new_from_strings(EVENT_TYPES)

        if existing:
            title_e.set_text(existing.get("title", ""))
            time_e.set_text(existing.get("time", ""))
            notes_e.set_text(existing.get("notes", ""))
            if existing.get("type") in EVENT_TYPES:
                type_combo.set_selected(EVENT_TYPES.index(existing["type"]))

        for w in [title_e, time_e, notes_e, type_combo]:
            box.append(w)
        dlg.set_extra_child(box)
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("save", "Save")
        dlg.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)

        def resp(d, r):
            if r == "save" and title_e.get_text():
                key = self._selected_event[0] if existing and self._selected_event else self._key()
                ev = {
                    "title": title_e.get_text(),
                    "time": time_e.get_text(),
                    "notes": notes_e.get_text(),
                    "type": EVENT_TYPES[type_combo.get_selected()],
                    "source": "Manual",
                }
                if existing:
                    evs = self._events.get(key, [])
                    for i, e in enumerate(evs):
                        if e is existing:
                            evs[i] = ev
                            break
                else:
                    self._events.setdefault(key, []).append(ev)
                save_events(self._events)
                self._load_day()
                self._refresh_markers()
        dlg.connect("response", resp)
        dlg.present()

    def _delete_event(self, *_):
        if not self._selected_event:
            return
        key, ev = self._selected_event
        evs = self._events.get(key, [])
        if ev in evs:
            evs.remove(ev)
        if not evs:
            self._events.pop(key, None)
        save_events(self._events)
        self._selected_event = None
        self._load_day()
        self._refresh_markers()
        self._show_no_event_page()

    def _refresh_markers(self):
        self._cal.clear_marks()
        for key in self._events:
            try:
                parts = key.split("-")
                y, m, d = int(parts[0]), int(parts[1]), int(parts[2])
                d_obj = self._cal.get_date()
                if d_obj.get_year() == y and d_obj.get_month() == m:
                    self._cal.mark_day(d)
            except Exception:
                pass

    def add_detected_event(self, title: str, date_hint: str = "", source: str = "Mail"):
        """Called by Bastille Communications when it detects a calendar event."""
        key = self._key()
        ev = {"title": title, "time": date_hint, "type": "Detected", "source": source, "notes": ""}
        self._events.setdefault(key, []).append(ev)
        save_events(self._events)
        self._load_day()
        self._refresh_markers()


class CalApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.connect("activate", lambda a: CalendarWindow(a).present())

if __name__ == "__main__":
    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
    sys.exit(CalApp().run(sys.argv))

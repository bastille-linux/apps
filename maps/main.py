#!/usr/bin/env python3
"""bastille-maps — Privacy-respecting maps via OpenStreetMap (WebKitGTK)."""
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('WebKit', '6.0')
import sys, json, threading, urllib.parse, urllib.request
from pathlib import Path
from gi.repository import Gtk, Adw, Gio, WebKit, GLib

APP_ID = "org.bastilleos.Maps"

OSM_HTML = """<!DOCTYPE html>
<html><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
  body { margin: 0; background: #0b0c10; }
  #map { height: 100vh; width: 100%; }
</style>
</head><body>
<div id="map"></div>
<script>
var map = L.map('map').setView([51.505, -0.09], 13);
L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
  attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  maxZoom: 19
}).addTo(map);
</script>
</body></html>"""


class MapsWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        try:    # Bastille design kit: same look as Settings
            import sys as _sys
            _sys.path.insert(0, "/usr/local/lib/bastille-shell")
            import bdesign as _bd
            _bd.apply(self)
        except Exception:  # noqa: BLE001
            pass
        self.set_title("Maps")
        self.set_default_size(1024, 680)

        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()

        self._search = Gtk.Entry()
        self._search.set_placeholder_text("Search location…")
        self._search.set_hexpand(True)
        self._search.connect("activate", self._search_location)
        header.set_title_widget(self._search)

        self._status = Gtk.Label.new("OpenStreetMap · no account required")
        self._status.add_css_class("caption")
        self._status.add_css_class("dim-label")
        notice = self._status
        header.pack_end(notice)
        toolbar.add_top_bar(header)

        settings = WebKit.Settings()
        settings.set_enable_javascript(True)
        settings.set_enable_webgl(False)
        settings.set_enable_media(False)
        settings.set_enable_media_capabilities(False)
        try:
            settings.set_property("hardware-acceleration-policy", WebKit.HardwareAccelerationPolicy.NEVER)
        except Exception:
            pass
        # Disable sensors, geolocation for privacy
        settings.set_enable_mock_capture_devices(False)

        self._wv = WebKit.WebView()
        self._wv.set_settings(settings)
        self._wv.load_html(OSM_HTML, "about:blank")

        split = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        split.set_position(700)
        split.set_start_child(self._wv)
        self._result = None
        details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        details.set_size_request(250, -1)
        details.set_margin_start(16); details.set_margin_end(16)
        details.set_margin_top(18); details.set_margin_bottom(16)
        self._place_title = Gtk.Label(label="Explore", xalign=0, wrap=True)
        self._place_title.add_css_class("title-2")
        self._place_type = Gtk.Label(label="Search for a place to see its details.", xalign=0, wrap=True)
        self._place_type.add_css_class("dim-label")
        details.append(self._place_title)
        details.append(self._place_type)
        details.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        self._place_location = Gtk.Label(label="Map tiles are provided by OpenStreetMap.", xalign=0, wrap=True)
        self._place_location.add_css_class("caption")
        details.append(self._place_location)
        self._save_place = Gtk.Button.new_with_label("Save place")
        self._save_place.set_sensitive(False)
        self._save_place.connect("clicked", self._save_current_place)
        details.append(self._save_place)
        self._share_place = Gtk.Button.new_with_label("Copy map link")
        self._share_place.set_sensitive(False)
        self._share_place.connect("clicked", self._copy_map_link)
        details.append(self._share_place)
        details.append(Gtk.Box(vexpand=True))
        source = Gtk.Label(label="© OpenStreetMap contributors", xalign=0, wrap=True)
        source.add_css_class("caption"); source.add_css_class("dim-label")
        details.append(source)
        split.set_end_child(details)
        toolbar.set_content(split)
        self.set_content(toolbar)

    def _search_location(self, entry):
        query = entry.get_text().strip()
        if not query:
            return
        self._status.set_label("Searching OpenStreetMap…")
        threading.Thread(target=self._lookup_location, args=(query,), daemon=True).start()

    def _lookup_location(self, query):
        url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
            {"q": query, "format": "jsonv2", "limit": 1})
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bastille-maps/1.0"})
            with urllib.request.urlopen(req, timeout=8) as response:
                result = json.loads(response.read())
            GLib.idle_add(self._show_location, result[0] if result else None)
        except Exception as error:
            GLib.idle_add(self._show_lookup_error, str(error))

    def _show_location(self, result):
        if not result:
            self._status.set_label("No matching place found")
            self._place_title.set_label("No result")
            self._place_type.set_label("Try a nearby town, street or landmark.")
            self._place_location.set_label("")
            return False
        try:
            lat, lon = float(result["lat"]), float(result["lon"])
        except (KeyError, TypeError, ValueError):
            self._show_lookup_error("The map service returned invalid coordinates.")
            return False
        self._result = {"name": result.get("name") or result.get("display_name", "Place").split(",")[0],
                        "display_name": result.get("display_name", ""), "lat": lat, "lon": lon,
                        "category": result.get("category", "place"), "type": result.get("type", "")}
        self._wv.run_javascript(f"map.setView([{lat:.6f},{lon:.6f}], 15);", None, None)
        self._place_title.set_label(self._result["name"])
        self._place_type.set_label(f"{self._result['category'].replace('_', ' ').title()} · {self._result['type'].replace('_', ' ')}")
        self._place_location.set_label(self._result["display_name"] or f"{lat:.5f}, {lon:.5f}")
        self._status.set_label("OpenStreetMap result")
        self._save_place.set_sensitive(True)
        self._share_place.set_sensitive(True)
        return False

    def _show_lookup_error(self, error):
        self._status.set_label("Place search failed")
        self._place_type.set_label(f"Could not search OpenStreetMap: {error}")
        return False

    def _save_current_place(self, *_):
        if not self._result:
            return
        path = Path.home() / ".local/share/bastille-maps/saved.json"
        try:
            saved = json.loads(path.read_text())
        except Exception:
            saved = []
        item = dict(self._result)
        if not any(p.get("lat") == item["lat"] and p.get("lon") == item["lon"] for p in saved):
            saved.append(item)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(saved, indent=2))
        self._status.set_label("Place saved on this device")

    def _copy_map_link(self, *_):
        if self._result:
            url = f"https://www.openstreetmap.org/?mlat={self._result['lat']:.6f}&mlon={self._result['lon']:.6f}#map=15/{self._result['lat']:.6f}/{self._result['lon']:.6f}"
            self.get_display().get_clipboard().set(url)
            self._status.set_label("Map link copied")


class MapsApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.connect("activate", lambda a: MapsWindow(a).present())

if __name__ == "__main__":
    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
    sys.exit(MapsApp().run(sys.argv))

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango, PangoCairo

# ── Bastille design tokens (from the Claude app designs) ─────────────────────
B_TOK = {
    "s0": "#0b0b0b", "s1": "#151515", "s2": "#1a1a19", "s3": "#1e1e1d",
    "b": "rgba(255,255,255,0.10)", "tp": "#f0efec", "ts": "#c3c2b7",
    "tm": "#898781", "ac": "#2a78d6", "gr": "#009300", "re": "#d03b3b",
    "am": "#fab219",
}
B_HEX = {"tp": "#f0efec", "ts": "#c3c2b7", "tm": "#898781", "ac": "#2a78d6",
         "gr": "#3fb950", "re": "#f87171", "am": "#fab219", "ac2": "#7ab8f5",
         "pu": "#a78bfa", "w": "#ffffff"}

B_CSS = """
window.b-win { background: @s0; color: @tp; font-family: system-ui, "Inter", "Segoe UI", sans-serif; font-size: 13px; }
window.b-win.b-rounded { border-radius: 10px; }
.b-win * { text-shadow: none; }
.b-titlebar { min-height: 40px; background: @s1; border-bottom: 1px solid @b; padding: 0 16px; }
.b-title { font-size: 13px; font-weight: 500; color: @tm; }
.b-dot { min-width: 12px; min-height: 12px; border-radius: 6px; padding: 0; border: none; box-shadow: none; background-image: none; }
.b-dot.close { background: #ff5f57; } .b-dot.min { background: #febc2e; } .b-dot.max { background: #28c840; }
.b-dot:hover { filter: brightness(1.15); }
.b-sidebar { background: @s1; border-right: 1px solid @b; padding: 10px 8px; }
.b-sb-label { font-size: 10px; font-weight: 600; color: @tm; letter-spacing: 0.06em; padding: 6px 8px 4px; }
.b-sb-item, .b-sb-item label { font-weight: 400; }
.b-sb-item { padding: 6px 10px; border-radius: 8px; color: @ts; font-size: 12px; margin-bottom: 1px; background: transparent; border: none; box-shadow: none; min-height: 0; }
.b-sb-item:hover { background: @s2; }
.b-sb-item.active { background: alpha(@ac, 0.12); color: @tp; }
.b-sb-count { font-size: 10px; color: @tm; }
.b-pane { background: @s0; }
.b-list { border-right: 1px solid @b; background: @s0; }
.b-list-head { padding: 10px 12px; border-bottom: 1px solid @b; }
.b-row { padding: 10px 12px; border-bottom: 1px solid @b; background: transparent; }
.b-row:hover { background: @s2; }
.b-row.active { background: alpha(@ac, 0.10); border-left: 2px solid @ac; padding-left: 10px; }
.b-row-title { font-size: 13px; font-weight: 500; color: @tp; }
.b-row-sub { font-size: 11px; color: @tm; }
.b-dim { color: @tm; } .b-sec { color: @ts; } .b-pri { color: @tp; }
.b-s10 { font-size: 10px; } .b-s11 { font-size: 11px; } .b-s12 { font-size: 12px; } .b-s13 { font-size: 13px; }
.b-bold { font-weight: 600; }
.b-toolbar { min-height: 38px; background: @s1; border-bottom: 1px solid @b; padding: 0 12px; }
.b-tbbtn { padding: 4px 8px; border-radius: 4px; background: transparent; border: none; box-shadow: none; color: @tm; min-height: 0; min-width: 0; font-size: 12px; }
.b-tbbtn, .b-tbbtn label { font-weight: 400; }
.b-tbbtn:hover { background: @s2; }
.b-tbbtn.on { background: alpha(@ac, 0.15); }
.b-sep { min-width: 1px; background: @b; margin: 11px 2px; }
.b-iconbtn { min-width: 28px; min-height: 28px; padding: 0; border-radius: 6px; background: transparent; border: 1px solid @b; box-shadow: none; background-image: none; color: @tm; }
.b-iconbtn:hover { background: @s2; }
.b-sb-item.lg { padding: 7px 8px; font-size: 13px; }
.b-sb-item.lg label { font-size: 13px; }
.b-btn-primary { padding: 4px 12px; border-radius: 6px; font-size: 11px; font-weight: 600; background: @ac; color: #fff; border: none; box-shadow: none; background-image: none; min-height: 0; }
.b-btn-primary:hover { background: shade(@ac, 1.12); }
.b-btn { padding: 4px 12px; border-radius: 6px; font-size: 11px; font-weight: 500; background: @s2; color: @ts; border: 1px solid @b; box-shadow: none; background-image: none; min-height: 0; }
.b-btn:hover { background: @s3; color: @tp; }
.b-btn-danger { color: #f87171; }
.b-search { background: @s2; border: 1px solid @b; border-radius: 6px; padding: 5px 8px; min-height: 0; box-shadow: none; color: @tp; }
.b-search text { color: @tp; font-size: 12px; }
.b-search placeholder, .b-search text placeholder { color: @tm; }
.b-search:focus-within { border-color: alpha(@ac, 0.6); }
.b-tag { font-size: 9px; font-weight: 600; padding: 1px 5px; border-radius: 3px; }
.b-tag.md { background: alpha(@ac, 0.12); color: #7ab8f5; border: 1px solid alpha(@ac, 0.2); }
.b-tag.pin { background: alpha(@am, 0.14); color: @am; border: 1px solid alpha(@am, 0.25); }
.b-tag.age { background: alpha(@gr, 0.10); color: #3fb950; border: 1px solid alpha(@gr, 0.2); }
.b-tag.locked { background: alpha(@re, 0.12); color: #f87171; border: 1px solid alpha(@re, 0.2); }
.b-tag.pu { background: rgba(124,58,237,.12); color: #a78bfa; border: 1px solid rgba(124,58,237,.2); }
.b-card { background: @s1; border: 1px solid @b; border-radius: 8px; }
.b-card2 { background: @s2; border: 1px solid @b; border-radius: 8px; }
.b-code { background: @s2; border: 1px solid @b; border-radius: 6px; padding: 12px 14px; font-family: "IBM Plex Mono", monospace; font-size: 12px; color: #7ab8f5; }
.b-quote { border-left: 3px solid @ac; padding: 8px 12px; background: alpha(@ac, 0.07); border-radius: 0 4px 4px 0; color: @ts; }
.b-win entry, .b-win textview, .b-win text { background: transparent; color: @tp; caret-color: @ac; }
.b-win textview text { background: transparent; }
.b-win entry { border: none; box-shadow: none; outline: none; min-height: 0; }
.b-win scrollbar { background: transparent; }
.b-win scrollbar slider { min-width: 4px; min-height: 4px; background: alpha(white, 0.14); border-radius: 2px; }
.b-win scrollbar.vertical slider { min-width: 4px; } .b-win scrollbar.horizontal slider { min-height: 4px; }
.b-win scrolledwindow, .b-win viewport, .b-win list, .b-win listview, .b-win row { background: transparent; }
.b-win separator { background: @b; min-width: 1px; min-height: 1px; }
.b-win popover > contents { background: @s2; border: 1px solid @b; border-radius: 8px; color: @tp; box-shadow: 0 8px 24px rgba(0,0,0,.5); }
.b-win popover modelbutton { color: @ts; padding: 5px 10px; border-radius: 5px; }
.b-win popover modelbutton:hover { background: alpha(@ac, 0.15); color: @tp; }
.b-win tooltip { background: @s3; color: @tp; border-radius: 6px; }
.b-win switch { background: @s3; border: 1px solid @b; border-radius: 12px; }
.b-win switch:checked { background: @ac; }
.b-win switch slider { background: #fff; border-radius: 10px; }
.b-win scale trough { background: @s3; min-height: 4px; border-radius: 2px; }
.b-win scale highlight { background: @ac; border-radius: 2px; }
.b-win scale slider { min-width: 12px; min-height: 12px; background: #fff; border-radius: 6px; border: none; box-shadow: none; }
.b-win check, .b-win radio { background: @s2; border: 1px solid @b; }
.b-win check:checked, .b-win radio:checked { background: @ac; border-color: @ac; }
.b-win button.flat { color: @ts; }
.b-win dropdown > button, .b-win combobox button { background: @s2; border: 1px solid @b; border-radius: 6px; color: @ts; box-shadow: none; background-image: none; min-height: 0; }
.b-win spinbutton { background: @s2; border: 1px solid @b; border-radius: 6px; }
.b-win notebook > header { background: @s1; border-color: @b; }
.b-win calendar { background: @s1; color: @tp; border: 1px solid @b; border-radius: 8px; }
.pin-key { min-width: 52px; min-height: 52px; border-radius: 26px; background: rgba(255,255,255,.07); border: 1px solid @b; font-size: 18px; font-weight: 500; color: @tp; box-shadow: none; background-image: none; padding: 0; }
.pin-key:hover { background: rgba(255,255,255,.12); }
.pin-dot { min-width: 10px; min-height: 10px; border-radius: 7px; border: 2px solid @am; }
.pin-dot.filled { background: @am; }
.pin-entry { border: 1px solid @b; background: @s2; border-radius: 8px; padding: 8px 12px; min-width: 220px; }
.lock-screen { background: rgba(0,0,0,.55); }
.b-ctx { padding: 4px; min-width: 200px; }
.b-ctx-item { padding: 7px 10px; border-radius: 6px; background: transparent; border: none; box-shadow: none; background-image: none; min-height: 0; color: @ts; font-size: 12px; font-weight: 400; }
.b-ctx-item:hover { background: rgba(255,255,255,.08); }
.b-ctx-item.danger label { color: #d03b3b; }
.b-ctx-item.accent label { color: @am; }
.b-ctx-sep { background: @b; min-height: 1px; margin: 2px 0; }
.b-avatar { border-radius: 20px; font-weight: 600; color: #fff; }
.b-win menubutton > button { min-height: 0; min-width: 0; box-shadow: none; background-image: none; }
menubutton.b-btn, menubutton.b-iconbtn, menubutton.b-tbbtn, menubutton.ml-rbtn { background: none; border: none; box-shadow: none; padding: 0; min-height: 0; }
menubutton.b-btn > button { padding: 4px 12px; border-radius: 6px; font-size: 11px; font-weight: 500; background: @s2; color: @ts; border: 1px solid @b; }
menubutton.b-btn > button:hover { background: @s3; color: @tp; }
menubutton.b-iconbtn > button { min-width: 28px; min-height: 28px; padding: 0; border-radius: 6px; background: transparent; border: 1px solid @b; color: @tm; }
menubutton.b-iconbtn > button:hover { background: @s2; }
menubutton.b-tbbtn > button { padding: 4px 8px; border-radius: 4px; background: transparent; border: none; color: @tm; font-weight: 400; }
menubutton.b-tbbtn > button:hover { background: @s2; }
menubutton.ml-rbtn > button { padding: 4px 10px; border-radius: 6px; font-size: 11px; border: 1px solid @b; background: transparent; color: @tm; }
.b-dialog { background: @s1; color: @tp; border: 1px solid @b; border-radius: 12px; }
.b-dialog-title { font-size: 15px; font-weight: 600; }
"""

_b_icon_cache = {}


def b_install_theme():
    """Force dark, define colour tokens, install the Bastille CSS globally."""
    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
    defs = "\n".join("@define-color %s %s;" % (k, v) for k, v in B_TOK.items()
                     if not v.startswith("rgba"))
    defs += "\n@define-color b rgba(255,255,255,0.10);\n"
    prov = Gtk.CssProvider()
    prov.load_from_string(defs + B_CSS)
    Gtk.StyleContext.add_provider_for_display(
        Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_USER)


def b_css(extra):
    """Install app-specific CSS (same token names available)."""
    prov = Gtk.CssProvider()
    prov.load_from_string(extra)
    Gtk.StyleContext.add_provider_for_display(
        Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)


def b_texture(name, size=14, color="#898781"):
    key = (name, size, color)
    if key in _b_icon_cache:
        return _b_icon_cache[key]
    kind, inner = B_ICONS.get(name, B_ICONS["square"])
    px = size * 2
    if kind == "filled":
        attrs = 'fill="%s"' % color
    else:
        attrs = ('fill="none" stroke="%s" stroke-width="2" stroke-linecap="round" '
                 'stroke-linejoin="round"' % color)
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 24 24" %s>%s</svg>'
           % (px, px, attrs, inner))
    try:
        tex = Gdk.Texture.new_from_bytes(GLib.Bytes.new(svg.encode()))
    except GLib.Error:
        tex = None
    _b_icon_cache[key] = tex
    return tex


def b_icon(name, size=14, color="tm"):
    """Tabler icon as a Gtk.Image. `color` is a token name or a #hex."""
    col = B_HEX.get(color, color)
    if color == "tm":
        col = B_TOK["tm"]
    img = Gtk.Image.new_from_paintable(b_texture(name, size, col))
    img.set_pixel_size(size)
    img.set_valign(Gtk.Align.CENTER)
    return img


def b_set_icon(img, name, size=14, color="tm"):
    """Swap the glyph of a Gtk.Image — or of the first icon inside a button / box."""
    while not isinstance(img, Gtk.Image):
        img = img.get_child() if isinstance(img, Gtk.Button) else img.get_first_child()
    col = B_HEX.get(color, color)
    if color == "tm":
        col = B_TOK["tm"]
    img.set_from_paintable(b_texture(name, size, col))


def b_label(text="", css=(), xalign=0.0, wrap=False, ellipsize=False, markup=False, lines=0, hexpand=False):
    lb = Gtk.Label()
    lb.set_hexpand(hexpand)
    if markup:
        lb.set_markup(text)
    else:
        lb.set_text(text)
    lb.set_xalign(xalign)
    lb.set_wrap(wrap)
    if ellipsize:
        lb.set_ellipsize(Pango.EllipsizeMode.END)
    if lines:
        lb.set_lines(lines)
    for c in ([css] if isinstance(css, str) else css):
        lb.add_css_class(c)
    return lb


def b_box(orient="v", spacing=0, css=(), hexpand=None, vexpand=None):
    bx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if orient == "v" else Gtk.Orientation.HORIZONTAL,
                 spacing=spacing)
    for c in ([css] if isinstance(css, str) else css):
        bx.add_css_class(c)
    if hexpand is not None:
        bx.set_hexpand(hexpand)
    if vexpand is not None:
        bx.set_vexpand(vexpand)
    return bx


def b_margins(w, top=0, right=None, bottom=None, left=None):
    right = top if right is None else right
    bottom = top if bottom is None else bottom
    left = right if left is None else left
    w.set_margin_top(top); w.set_margin_end(right)
    w.set_margin_bottom(bottom); w.set_margin_start(left)
    return w


def b_button(label=None, icon=None, kind="btn", on_click=None, tooltip=None, icon_color="tm", size=14):
    """kind: btn | primary | tb (toolbar icon) | icon (28px bordered) | danger"""
    btn = Gtk.Button()
    btn.set_has_frame(False)
    inner = b_box("h", 6)
    if icon:
        col = "#ffffff" if kind == "primary" else icon_color
        inner.append(b_icon(icon, size, col))
    if label:
        inner.append(Gtk.Label(label=label))
    btn.set_child(inner)
    btn.add_css_class({"primary": "b-btn-primary", "tb": "b-tbbtn", "btn": "b-btn",
                       "icon": "b-iconbtn", "danger": "b-btn"}[kind])
    if kind == "danger":
        btn.add_css_class("b-btn-danger")
    if tooltip:
        btn.set_tooltip_text(tooltip)
    if on_click:
        btn.connect("clicked", lambda *_: on_click())
    btn.set_valign(Gtk.Align.CENTER)
    return btn


def b_search(placeholder="Search…", on_change=None, on_activate=None, icon="search"):
    wrap = b_box("h", 6, "b-search")
    wrap.append(b_icon(icon, 12, "tm"))
    ent = Gtk.Entry()
    ent.set_placeholder_text(placeholder)
    ent.set_hexpand(True)
    ent.set_has_frame(False)
    if on_change:
        ent.connect("changed", lambda e: on_change(e.get_text()))
    if on_activate:
        ent.connect("activate", lambda e: on_activate(e.get_text()))
    wrap.append(ent)
    wrap.entry = ent
    return wrap


def b_tag(text, kind="md"):
    lb = Gtk.Label(label=text)
    lb.add_css_class("b-tag")
    lb.add_css_class(kind)
    lb.set_valign(Gtk.Align.CENTER)
    return lb


def b_sb_label(text):
    return b_label(text.upper(), "b-sb-label")


class BSidebarItem(Gtk.Button):
    """Sidebar entry: icon · text · optional count. Matches .sb-item."""

    def __init__(self, icon, text, count=None, icon_color="tm", on_click=None, large=False):
        super().__init__()
        if large:
            self.add_css_class("lg")
        self.set_has_frame(False)
        self.add_css_class("b-sb-item")
        self._icon_name, self._icon_color = icon, icon_color
        row = b_box("h", 8)
        self._img = b_icon(icon, 15 if large else 14, icon_color)
        self._isz = 15 if large else 14
        row.append(self._img)
        self._lbl = Gtk.Label(label=text, xalign=0)
        self._lbl.set_hexpand(True)
        row.append(self._lbl)
        self._count = b_label("" if count is None else str(count), "b-sb-count", xalign=1)
        row.append(self._count)
        self.set_child(row)
        if on_click:
            self.connect("clicked", lambda *_: on_click(self))

    def set_count(self, n):
        self._count.set_text("" if n is None else str(n))

    def set_active(self, on):
        if on:
            self.add_css_class("active")
            b_set_icon(self._img, self._icon_name, self._isz, "ac")
        else:
            self.remove_css_class("active")
            b_set_icon(self._img, self._icon_name, self._isz, self._icon_color)


def b_titlebar(win, title, end_widgets=(), start_widgets=()):
    """40px custom titlebar: traffic lights · centred title · actions."""
    bar = Gtk.CenterBox()
    bar.add_css_class("b-titlebar")
    bar.set_size_request(-1, 40)
    left = b_box("h", 7)
    for kind, fn in (("close", win.close), ("min", win.minimize),
                     ("max", lambda: win.unmaximize() if win.is_maximized() else win.maximize())):
        d = Gtk.Button()
        d.add_css_class("b-dot"); d.add_css_class(kind)
        d.set_valign(Gtk.Align.CENTER)
        d.set_size_request(12, 12)
        d.connect("clicked", lambda *_a, f=fn: f())
        left.append(d)
    for w in start_widgets:
        left.append(w)
    left.set_margin_end(14)
    bar.set_start_widget(left)
    t = b_label(title, ["b-title"], xalign=0.5)
    bar.set_center_widget(t)
    right = b_box("h", 6)
    for w in end_widgets:
        right.append(w)
    bar.set_end_widget(right)
    bar.title_label = t
    handle = Gtk.WindowHandle()
    handle.set_child(bar)
    handle.title_label = t
    return handle


def b_window(app, title, width=1024, height=680):
    """Undecorated Bastille window shell. Returns the window; fill with win.body."""
    win = Adw.ApplicationWindow(application=app)
    win.add_css_class("b-win")
    win.set_title(title)
    win.set_default_size(width, height)
    win.set_decorated(False)
    win.body = b_box("v", 0)
    win.set_content(win.body)
    return win


def b_dialog(parent, heading, body=None, extra=None, ok="OK", cancel="Cancel", on_ok=None,
             destructive=False):
    parent = getattr(parent, "_host", parent)
    dlg = Adw.MessageDialog.new(parent, heading, body)
    dlg.add_css_class("b-dialog")
    if extra is not None:
        dlg.set_extra_child(extra)
    if cancel:
        dlg.add_response("cancel", cancel)
    dlg.add_response("ok", ok)
    dlg.set_response_appearance("ok", Adw.ResponseAppearance.DESTRUCTIVE if destructive
                                else Adw.ResponseAppearance.SUGGESTED)
    dlg.set_default_response("ok")

    def _resp(d, r):
        if r == "ok" and on_ok:
            on_ok()
    dlg.connect("response", _resp)
    dlg.present()
    return dlg


def b_toast(win, text):
    """Transient message pinned to the bottom-centre of the window (never steals focus)."""
    win = getattr(win, "_host", win)
    anchor = win.get_content() if hasattr(win, "get_content") and win.get_content() is not None else win
    lb = Gtk.Label(label=text)
    lb.add_css_class("b-card2")
    b_margins(lb, 8, 14)
    pop = Gtk.Popover()
    pop.set_child(lb)
    pop.set_has_arrow(False)
    pop.set_autohide(False)
    pop.set_parent(anchor)
    r = Gdk.Rectangle()
    r.x, r.y, r.width, r.height = anchor.get_width() // 2, max(0, anchor.get_height() - 28), 1, 1
    pop.set_pointing_to(r)
    pop.set_position(Gtk.PositionType.TOP)
    pop.popup()
    GLib.timeout_add(2400, lambda: (pop.popdown(), pop.unparent(), False)[2])


class PinPad(Gtk.Box):
    """Lock screen matching the design's .pin-screen (icon · title · dots · keypad)."""

    def __init__(self, title, sub, on_submit, on_cancel=None, keypad=True, submit_label="Unlock"):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.add_css_class("lock-screen")
        self.set_halign(Gtk.Align.FILL); self.set_valign(Gtk.Align.FILL)
        self.set_hexpand(True); self.set_vexpand(True)
        inner = b_box("v", 14)
        inner.set_halign(Gtk.Align.CENTER); inner.set_valign(Gtk.Align.CENTER)
        inner.set_vexpand(True)
        self._on_submit = on_submit
        ic = b_icon("lock", 40, "am"); ic.set_halign(Gtk.Align.CENTER)
        inner.append(ic)
        self._title = b_label(title, ["b-pri", "b-bold"], xalign=0.5); self._title.add_css_class("b-s13")
        self._title.set_markup(f'<span size="15000" weight="600">{GLib.markup_escape_text(title)}</span>')
        inner.append(self._title)
        self._sub = b_label(sub, ["b-dim", "b-s12"], xalign=0.5, wrap=True)
        self._sub.set_max_width_chars(36)
        inner.append(self._sub)
        self._dots = b_box("h", 10); self._dots.set_halign(Gtk.Align.CENTER)
        inner.append(self._dots)
        self._entry = Gtk.PasswordEntry()
        self._entry.set_show_peek_icon(False)
        self._entry.add_css_class("pin-entry")
        self._entry.set_halign(Gtk.Align.CENTER)
        self._entry.connect("activate", lambda *_: self._submit())
        self._entry.connect("changed", lambda *_: self._sync_dots())
        self._keypad = keypad
        if keypad:
            self._entry.set_size_request(1, 1); self._entry.set_opacity(0)
            inner.append(self._entry)
            grid = Gtk.Grid(column_spacing=8, row_spacing=8); grid.set_halign(Gtk.Align.CENTER)
            for n, label in enumerate(["1", "2", "3", "4", "5", "6", "7", "8", "9", "✓", "0", "⌫"]):
                btn = Gtk.Button(label=label); btn.add_css_class("pin-key")
                btn.connect("clicked", self._key, label)
                grid.attach(btn, n % 3, n // 3, 1, 1)
            inner.append(grid)
        else:
            inner.append(self._entry)
            go = b_button(submit_label, kind="primary", on_click=self._submit)
            go.set_halign(Gtk.Align.CENTER)
            inner.append(go)
        self.err = b_label("", ["b-s11"], xalign=0.5)
        self.err.add_css_class("b-btn-danger")
        inner.append(self.err)
        if on_cancel:
            c = b_button("Cancel", kind="tb", on_click=on_cancel); c.set_halign(Gtk.Align.CENTER)
            inner.append(c)
        self.append(inner)
        self._sync_dots()

    def focus_entry(self):
        self._entry.grab_focus()

    def reset(self, error=""):
        self._entry.set_text("")
        self.err.set_text(error)
        self._sync_dots()
        self.focus_entry()

    def _sync_dots(self):
        n = len(self._entry.get_text())
        while self._dots.get_first_child():
            self._dots.remove(self._dots.get_first_child())
        for k in range(max(4, min(n, 12))):
            d = Gtk.Box(); d.add_css_class("pin-dot")
            if k < n:
                d.add_css_class("filled")
            self._dots.append(d)

    def _key(self, _b, label):
        t = self._entry.get_text()
        if label == "⌫":
            self._entry.set_text(t[:-1])
        elif label == "✓":
            self._submit()
        else:
            self._entry.set_text(t + label)

    def _submit(self):
        self._on_submit(self._entry.get_text())


def b_context_menu(parent, items, x=None, y=None):
    """items: (icon, label, callback, kind) tuples; None = separator. kind: ''|'danger'|'accent'."""
    pop = Gtk.Popover()
    pop.set_has_arrow(False)
    pop.add_css_class("b-ctx-pop")
    box = b_box("v", 0, "b-ctx")
    for it in items:
        if it is None:
            sep = Gtk.Box(); sep.add_css_class("b-ctx-sep"); box.append(sep)
            continue
        icon, label, cb, kind = (list(it) + [""])[:4]
        btn = Gtk.Button(); btn.set_has_frame(False); btn.add_css_class("b-ctx-item")
        if kind:
            btn.add_css_class(kind)
        row = b_box("h", 8)
        col = {"danger": "#d03b3b", "accent": "am"}.get(kind, "tm")
        row.append(b_icon(icon, 14, col))
        row.append(Gtk.Label(label=label, xalign=0, hexpand=True))
        btn.set_child(row)
        btn.connect("clicked", lambda *_a, c=cb: (pop.popdown(), c()))
        box.append(btn)
    pop.set_child(box)
    pop.set_parent(parent)
    if x is not None:
        r = Gdk.Rectangle(); r.x, r.y, r.width, r.height = int(x), int(y), 1, 1
        pop.set_pointing_to(r)
    pop.connect("closed", lambda p: GLib.idle_add(p.unparent))
    pop.popup()
    return pop


B_GRADS = [("#1a3a6b", "#0d2244"), ("#0d331a", "#1a4d26"), ("#1a0d33", "#2d1a4d"),
           ("#331a0d", "#4d2a1a"), ("#331a28", "#4d2640"), ("#0d2a33", "#1a4050")]
_b_grad_done = set()


def b_avatar(name, size=40, badge=None, online=False, font_px=15):
    """Round gradient avatar with initials, optional protocol badge (text, bg) and online dot."""
    import hashlib as _h
    idx = int(_h.md5(name.encode()).hexdigest(), 16) % len(B_GRADS)
    cls = "b-grad%d" % idx
    if cls not in _b_grad_done:
        _b_grad_done.add(cls)
        a, b = B_GRADS[idx]
        b_css(".%s { background: linear-gradient(135deg, %s, %s); }" % (cls, a, b))
    parts = [w for w in name.replace("@", " ").replace(".", " ").split() if w]
    ini = (parts[0][0] + (parts[1][0] if len(parts) > 1 else "")).upper() if parts else "?"
    ov = Gtk.Overlay()
    ov.set_size_request(size, size)
    ov.set_valign(Gtk.Align.CENTER)
    bg = Gtk.Box(); bg.add_css_class("b-avatar"); bg.add_css_class(cls)
    bg.set_size_request(size, size)
    bg.set_overflow(Gtk.Overflow.HIDDEN)
    css = ".b-avatar-r%d { border-radius: %dpx; }" % (size, size // 2)
    b_css(css); bg.add_css_class("b-avatar-r%d" % size)
    ov.set_child(bg)
    lb = Gtk.Label(); lb.set_markup('<span size="%d" weight="600" foreground="#fff">%s</span>' % (font_px * 1024 * 3 // 4, GLib.markup_escape_text(ini)))
    lb.set_halign(Gtk.Align.CENTER); lb.set_valign(Gtk.Align.CENTER)
    ov.add_overlay(lb)
    if online:
        dot = Gtk.Box(); dot.set_size_request(9, 9)
        b_css(".b-online { background: #3fb950; border-radius: 5px; border: 2px solid #151515; min-width: 9px; min-height: 9px; }")
        dot.add_css_class("b-online")
        dot.set_halign(Gtk.Align.END); dot.set_valign(Gtk.Align.END)
        dot.set_margin_end(1); dot.set_margin_bottom(1)
        ov.add_overlay(dot)
    if badge:
        text, color = badge
        bd = Gtk.Label(); bd.set_markup('<span size="5500" weight="bold" foreground="#fff">%s</span>' % text)
        bcls = "b-badge-" + color.strip("#")
        b_css(".%s { background: %s; border-radius: 7px; min-width: 14px; min-height: 14px; border: 1.5px solid #151515; }" % (bcls, color))
        bd.add_css_class(bcls)
        bd.set_halign(Gtk.Align.END); bd.set_valign(Gtk.Align.END)
        ov.add_overlay(bd)
    return ov

def b_age_run(args, passphrase, encrypt):
    """Run `age` with a passphrase (age reads it from /dev/tty, so drive it through a pty)."""
    import fcntl, os, pty, select, subprocess, termios
    master, slave = pty.openpty()

    def pre():
        os.setsid()
        fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
    try:
        proc = subprocess.Popen(["age"] + args, stdin=slave, stdout=slave, stderr=slave, preexec_fn=pre, close_fds=True)
    except FileNotFoundError:
        os.close(master); os.close(slave)
        return False, "age is not installed"
    os.close(slave)
    buf, sent = b"", 0
    while proc.poll() is None:
        r, _, _ = select.select([master], [], [], 0.2)
        if r:
            try:
                chunk = os.read(master, 1024)
            except OSError:
                break
            buf += chunk
            low = buf.lower()
            if (b"passphrase" in low or b"confirm" in low) and sent < (2 if encrypt else 1) and buf.rstrip().endswith(b":"):
                os.write(master, (passphrase + "\n").encode())
                sent += 1
                buf = b""
    try:
        rest = os.read(master, 4096).decode(errors="ignore")
    except OSError:
        rest = ""
    os.close(master)
    return proc.returncode == 0, rest.strip()


def b_swatch(color, size=20, radius=4):
    """Small colour square."""
    bx = Gtk.Box()
    bx.set_size_request(size, size)
    cid = "bsw" + color.lstrip("#")
    b_css(".%s { background: %s; border-radius: %dpx; border: 1px solid rgba(255,255,255,.10); }" % (cid, color, radius))
    bx.add_css_class(cid)
    return bx


def b_font(size, bold=False, italic=False, family="system-ui, Sans"):
    fd = Pango.FontDescription()
    fd.set_family(family)
    fd.set_absolute_size(size * Pango.SCALE)
    fd.set_weight(Pango.Weight.BOLD if bold else Pango.Weight.NORMAL)
    fd.set_style(Pango.Style.ITALIC if italic else Pango.Style.NORMAL)
    return fd


def b_ptext(cr, s, x, y, width=None, size=12, bold=False, italic=False, align="l", spacing=0, lines=None):
    """Draw (wrapped) text at x,y — top-left anchored. Returns (w, h) in px. Emoji-safe via Pango."""
    lay = PangoCairo.create_layout(cr)
    lay.set_font_description(b_font(size, bold, italic))
    lay.set_text(s, -1)
    if width is not None:
        lay.set_width(int(width * Pango.SCALE))
        lay.set_wrap(Pango.WrapMode.WORD_CHAR)
    if spacing:
        lay.set_spacing(int(spacing * Pango.SCALE))
    lay.set_alignment({"l": Pango.Alignment.LEFT, "c": Pango.Alignment.CENTER, "r": Pango.Alignment.RIGHT}[align])
    w, h = lay.get_pixel_size()
    cr.move_to(x, y)
    PangoCairo.show_layout(cr, lay)
    return w, h
